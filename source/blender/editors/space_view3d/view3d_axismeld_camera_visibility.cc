/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spview3d
 *
 * Camera visibility is a session view filter. No object flag, ID user or render override.
 */

#include <algorithm>
#include <string>

#include "BKE_context.hh"
#include "BKE_layer.hh"
#include "BKE_report.hh"
#include "BKE_wm_runtime.hh"

#include "BLI_listbase_iterator.hh"
#include "BLI_string.hh"
#include "BLI_vector.hh"

#include "BLT_translation.hh"

#include "DEG_depsgraph_query.hh"

#include "DNA_layer_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_userdef_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"

#include "ED_axismeld_view_targets.hh"
#include "ED_view3d.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "UI_axismeld_dock.hh"
#include "UI_interface.hh"
#include "UI_interface_icons.hh"

#include "WM_api.hh"
#include "WM_types.hh"

#include "view3d_axismeld.hh"

namespace blender {

bool ED_view3d_axismeld_camera_hidden(const bContext *C, const Object *object)
{
  if (!C || !object) {
    return false;
  }
  /* Shared CPU picking gate. The target list also applies outside a camera view. */
  if (ED_view3d_axismeld_target_hidden(C, object)) {
    return true;
  }
  const wmWindowManager *wm = CTX_wm_manager(C);
  if (!wm || !wm->runtime || wm->runtime->axismeld_camera_visibility.is_empty()) {
    return false;
  }
  const View3D *view = CTX_wm_view3d(C);
  const RegionView3D *region = CTX_wm_region_view3d(C);
  const Scene *scene = CTX_data_scene(C);
  const wmWindow *win = CTX_wm_window(C);
  if (!view || !region || !scene || !win || region->persp != RV3D_CAMOB || !view->camera ||
      view->camera->type != OB_CAMERA || !ELEM(view->shading.type, OB_SOLID, OB_WIRE) ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || !screen_maya_layout(win) ||
      CTX_data_mode_enum(C) != CTX_MODE_OBJECT)
  {
    return false;
  }
  const auto *rules = wm->runtime->axismeld_camera_visibility.lookup_ptr(scene->id.session_uid);
  return rules && rules->hides(DEG_get_original(object)->id.session_uid,
                               DEG_get_original(view->camera)->id.session_uid);
}

namespace {

enum VisibilityAction {
  CameraExclusive,
  CameraHide,
  CameraRemoveExclusive,
  CameraRemoveHidden,
  CameraClear,
  CameraClearAll,
};

struct CameraTargets {
  unsigned int scene = 0;
  Vector<unsigned int> cameras;
  Vector<unsigned int> objects;

  std::string stamp(int action, uint64_t revision) const
  {
    std::string key = std::to_string(scene) + ":" + std::to_string(action) + ":" +
                      std::to_string(revision);
    for (const unsigned int id : cameras) {
      key += ":" + std::to_string(id);
    }
    return key;
  }
};

static bool camera_visibility_poll(bContext *C)
{
  const wmWindow *win = CTX_wm_window(C);
  const View3D *view = CTX_wm_view3d(C);
  const ARegion *region = CTX_wm_region(C);
  return win && view && region && region->regiontype == RGN_TYPE_WINDOW &&
         CTX_wm_region_view3d(C) && ELEM(view->shading.type, OB_SOLID, OB_WIRE) &&
         STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") && screen_maya_layout(win) &&
         CTX_data_mode_enum(C) == CTX_MODE_OBJECT;
}

static bool collect_targets(bContext *C, wmOperator *op, int action, CameraTargets &targets)
{
  if (!camera_visibility_poll(C)) {
    return false;
  }
  Scene *scene = CTX_data_scene(C);
  targets.scene = scene->id.session_uid;
  if (action == CameraClearAll) {
    return true;
  }
  ViewLayer *layer = CTX_data_view_layer(C);
  View3D *view = CTX_wm_view3d(C);
  if (!BKE_view_layer_synced_ensure(*CTX_data_main(C), scene, layer)) {
    return false;
  }
  /* Retain the native selection, including a member just hidden by our own filter. */
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    if (!BASE_SELECTED(view, &base)) {
      continue;
    }
    if (base.object->type == OB_CAMERA) {
      targets.cameras.append(base.object->id.session_uid);
    }
    else if (action != CameraClear) {
      targets.objects.append(base.object->id.session_uid);
    }
  }
  if (targets.cameras.is_empty() && CTX_wm_region_view3d(C)->persp == RV3D_CAMOB &&
      view->camera && view->camera->type == OB_CAMERA)
  {
    targets.cameras.append(DEG_get_original(view->camera)->id.session_uid);
  }
  if (targets.cameras.is_empty()) {
    BKE_report(op->reports, RPT_WARNING, "Select a camera or look through a camera");
    return false;
  }
  if (action != CameraClear && targets.objects.is_empty()) {
    BKE_report(op->reports, RPT_WARNING, "Select objects to filter in the camera view");
    return false;
  }
  std::sort(targets.cameras.begin(), targets.cameras.end());
  return true;
}

static bool clear_cameras(bke::AxisMeldCameraVisibility &rules, const CameraTargets &targets)
{
  bool changed = false;
  const auto match = [&](const unsigned int uid) {
    return std::binary_search(targets.cameras.begin(), targets.cameras.end(), uid);
  };
  rules.objects.remove_if([&](auto item) {
    changed |= item.value.exclusive.remove_if(match) != 0;
    changed |= item.value.hidden.remove_if(match) != 0;
    return item.value.exclusive.is_empty() && item.value.hidden.is_empty();
  });
  return changed;
}

static bool edit_cameras(bke::AxisMeldCameraVisibility &rules,
                         const CameraTargets &targets,
                         const int action)
{
  bool changed = false;
  for (const unsigned int object : targets.objects) {
    if (ELEM(action, CameraRemoveExclusive, CameraRemoveHidden) && !rules.objects.contains(object)) {
      continue;
    }
    bke::AxisMeldCameraRule &rule = rules.objects.lookup_or_add_default(object);
    for (const unsigned int camera : targets.cameras) {
      switch (action) {
        case CameraExclusive:
          changed |= rule.hidden.remove(camera);
          changed |= rule.exclusive.add(camera);
          break;
        case CameraHide:
          changed |= rule.exclusive.remove(camera);
          changed |= rule.hidden.add(camera);
          break;
        case CameraRemoveExclusive:
          changed |= rule.exclusive.remove(camera);
          break;
        case CameraRemoveHidden:
          changed |= rule.hidden.remove(camera);
          break;
      }
    }
    if (rule.exclusive.is_empty() && rule.hidden.is_empty()) {
      rules.objects.remove_contained(object);
    }
  }
  return changed;
}

static wmOperatorStatus camera_visibility_exec(bContext *C, wmOperator *op)
{
  const int action = RNA_enum_get(op->ptr, "action");
  CameraTargets targets;
  if (!collect_targets(C, op, action, targets)) {
    return OPERATOR_CANCELLED;
  }
  auto &runtime = *CTX_wm_manager(C)->runtime;
  auto &scenes = runtime.axismeld_camera_visibility;
  if (ELEM(action, CameraClear, CameraClearAll) &&
      RNA_string_get(op->ptr, "source") != targets.stamp(action, runtime.axismeld_camera_revision))
  {
    BKE_report(op->reports, RPT_WARNING, "Camera filter scope changed, open the menu again");
    return OPERATOR_CANCELLED;
  }

  bool changed = false;
  if (action == CameraClearAll) {
    changed = scenes.remove(targets.scene);
  }
  else {
    auto &rules = scenes.lookup_or_add_default(targets.scene);
    changed = action == CameraClear ? clear_cameras(rules, targets) :
                                      edit_cameras(rules, targets, action);
    if (rules.objects.is_empty()) {
      scenes.remove_contained(targets.scene);
    }
  }
  if (!changed) {
    BKE_report(op->reports, RPT_INFO, "No camera visibility relationships changed");
    return OPERATOR_CANCELLED;
  }
  ++runtime.axismeld_camera_revision;
  WM_event_add_notifier(C, NC_SPACE | ND_SPACE_VIEW3D, nullptr);
  BKE_report(op->reports, RPT_INFO, "Camera filter updated for this session. Selection unchanged");
  return OPERATOR_FINISHED;
}

static wmOperatorStatus camera_visibility_invoke(bContext *C, wmOperator *op, const wmEvent * /*event*/)
{
  const int action = RNA_enum_get(op->ptr, "action");
  if (!ELEM(action, CameraClear, CameraClearAll)) {
    return camera_visibility_exec(C, op);
  }
  CameraTargets targets;
  if (!collect_targets(C, op, action, targets)) {
    return OPERATOR_CANCELLED;
  }
  const auto &runtime = *CTX_wm_manager(C)->runtime;
  const auto *rules = runtime.axismeld_camera_visibility.lookup_ptr(targets.scene);
  if (!rules) {
    BKE_report(op->reports, RPT_INFO, "No camera filters in this scene");
    return OPERATOR_CANCELLED;
  }
  RNA_string_set(op->ptr, "source", targets.stamp(action, runtime.axismeld_camera_revision).c_str());
  return WM_operator_confirm_ex(
      C,
      op,
      action == CameraClearAll ? IFACE_("Clear every camera filter in this scene?") :
                                 IFACE_("Clear filters for the selected or viewed cameras?"),
      IFACE_("This clears session view filters and cannot be undone"),
      IFACE_("Clear"),
      ui::AlertIcon::None,
      true);
}

}  // namespace

void VIEW3D_OT_axismeld_camera_visibility(wmOperatorType *ot)
{
  static const EnumPropertyItem actions[] = {
      {CameraExclusive, "EXCLUSIVE", 0, "Exclusive to Camera", ""},
      {CameraHide, "HIDE", 0, "Hidden from Camera", ""},
      {CameraRemoveExclusive, "REMOVE_EXCLUSIVE", 0, "Remove from Exclusive", ""},
      {CameraRemoveHidden, "REMOVE_HIDE", 0, "Remove from Hidden", ""},
      {CameraClear, "CLEAR_CAMERA", 0, "Clear Camera Filters", ""},
      {CameraClearAll, "CLEAR_ALL", 0, "Clear All Camera Filters", ""},
      {0, nullptr, 0, nullptr, nullptr},
  };
  ot->name = "Camera Visibility";
  ot->description = "Filter solid and wireframe camera views in this session. Keep the original selection";
  ot->idname = "VIEW3D_OT_axismeld_camera_visibility";
  ot->poll = camera_visibility_poll;
  ot->invoke = camera_visibility_invoke;
  ot->exec = camera_visibility_exec;
  RNA_def_enum(ot->srna, "action", actions, CameraExclusive, "Action", "");
  PropertyRNA *prop = RNA_def_string(ot->srna, "source", nullptr, 0, "Source", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

}  // namespace blender
