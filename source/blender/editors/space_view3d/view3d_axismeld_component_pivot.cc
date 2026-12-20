/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <cstring>

#include "MEM_guardedalloc.h"

#include "BKE_context.hh"
#include "BKE_global.hh"
#include "BKE_screen.hh"
#include "BLF_api.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"
#include "BLT_lang.hh"
#include "BLT_translation.hh"
#include "DEG_depsgraph.hh"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_view3d_types.h"
#include "DNA_workspace_types.h"
#include "ED_axismeld_snap_keys.hh"
#include "ED_screen.hh"
#include "ED_space_api.hh"
#include "ED_transform.hh"
#include "ED_transform_snap_object_context.hh"
#include "ED_view3d.hh"
#include "RNA_access.hh"
#include "RNA_define.hh"
#include "UI_axismeld_dock.hh"
#include "UI_interface.hh"
#include "UI_resources.hh"
#include "WM_api.hh"
#include "WM_event_types.hh"
#include "WM_tool_handoff.hh"
#include "WM_types.hh"

#include "view3d_axismeld.hh"
#include "view3d_axismeld_hotbox_internal.hh"

namespace blender {
namespace {

struct ComponentPivotDrag {
  wmWindow *window;
  ScrArea *area;
  ARegion *region;
  ARegionType *type;
  void *draw;
  View3D *view, *local;
  RegionView3D *rv;
  const Object *camera;
  const ViewLayer *layer;
  uint scene, workspace, object, mesh;
  uint64_t stamp;
  AxisMeldPivotTarget target;
  rcti rect;
  float projection[4][4];

  wmEventType trigger;
  wmEventModifierFlag modifier;
  bool toggle;
  bool down = true;
  bool dragged = false;
  bool valid = false;
  bool shift = false;
  bool ctrl = false;
  bool orient = false;
  bool has_axes = false;
  float axes[3][3], preview_axes[3][3];
  wmEventType button = EVENT_NONE;
  ed::transform::AxisMeldSnapKeys keys{};
  int start[2];
  float center[3], preview[3];
  const char *status;
  ed::transform::SnapObjectContext *targets = nullptr;
  Depsgraph *graph = nullptr;
  uint64_t update = 0;
};

static bool component_poll(bContext *C)
{
  return CTX_wm_window(C) && CTX_wm_workspace(C) && axismeld_view_context_poll(C) &&
         CTX_data_mode_enum(C) == CTX_MODE_EDIT_MESH && CTX_wm_region_view3d(C) &&
         screen_maya_layout(CTX_wm_window(C));
}

/* The expensive selection check is reserved for entry and commit. */
static bool same_source(const bContext *C, const ComponentPivotDrag &d)
{
  const Object *ob = CTX_data_edit_object(C);
  return CTX_wm_window(C) == d.window && CTX_wm_area(C) == d.area &&
         CTX_wm_region(C) == d.region && CTX_wm_view3d(C) == d.view &&
         CTX_wm_region_view3d(C) == d.rv && CTX_data_view_layer(C) == d.layer &&
         CTX_wm_workspace(C) && CTX_wm_workspace(C)->id.session_uid == d.workspace &&
         CTX_data_scene(C) && CTX_data_scene(C)->id.session_uid == d.scene && ob &&
         ob->id.session_uid == d.object && ob->data &&
         static_cast<const ID *>(ob->data)->session_uid == d.mesh &&
         d.view->camera == d.camera && d.view->localvd == d.local &&
         std::memcmp(&d.rect, &d.region->winrct, sizeof(d.rect)) == 0 &&
         std::memcmp(d.projection, d.rv->persmat, sizeof(d.projection)) == 0;
}

static void component_draw(const bContext *C, ARegion *region, void *arg)
{
  const auto &d = *static_cast<const ComponentPivotDrag *>(arg);
  float xy[2];
  if (region != d.region || !same_source(C, d) ||
      ED_view3d_project_float_global(
          region, d.valid ? d.preview : d.center, xy, V3D_PROJ_TEST_CLIP_NEAR) != V3D_PROJ_RET_OK)
  {
    return;
  }
  const int font = BLF_default();
  const bool preview_axes = d.valid && d.orient;
  if (preview_axes || d.has_axes) {
    const float *origin = d.valid ? d.preview : d.center;
    const float (*axes)[3] = preview_axes ? d.preview_axes : d.axes;
    const float radius = 36 * UI_SCALE_FAC * ED_view3d_pixel_size_no_ui_scale(d.rv, origin);
    for (int i = 0; i < 3; i++) {
      float tip[3], pixel[2];
      madd_v3_v3v3fl(tip, origin, axes[i], radius);
      if (ED_view3d_project_float_global(region, tip, pixel, V3D_PROJ_TEST_CLIP_NEAR) !=
              V3D_PROJ_RET_OK ||
          len_v2v2(pixel, xy) < 9 * UI_SCALE_FAC)
      {
        continue;
      }
      const float x = pixel[0] - 4 * UI_SCALE_FAC, y = pixel[1] - 4 * UI_SCALE_FAC;
      const char *label = &"XYZ"[i];
      BLF_color4f(font, 0, 0, 0, 1);
      BLF_draw_default(x + UI_SCALE_FAC, y - UI_SCALE_FAC, 0, label, 1);
      BLF_color4f(font, i == 0 ? 1.0f : 0.35f, i == 1 ? 1.0f : 0.4f, i == 2 ? 1.0f : 0.35f, 1);
      BLF_draw_default(x, y, 0, label, 1);
    }
  }
  const float x = xy[0] - 4 * UI_SCALE_FAC, y = xy[1] - 4 * UI_SCALE_FAC;
  BLF_color4f(font, 0, 0, 0, 1);
  BLF_draw_default(x + UI_SCALE_FAC, y - UI_SCALE_FAC, 0, "+", 1);
  BLF_color4f(font, 1, d.valid ? 0.7f : 1.0f, d.valid ? 0.1f : 1.0f, 1);
  BLF_draw_default(x, y, 0, "+", 1);
}

static void component_cancel(bContext *C, wmOperator *op)
{
  if (auto *d = static_cast<ComponentPivotDrag *>(op->customdata)) {
    ED_region_draw_cb_exit(d->type, d->draw);
    if (d->targets) {
      ed::transform::snap_object_context_destroy(d->targets);
    }
    axismeld_clear_gesture_prompt(C, d->workspace, d->status);
    if (CTX_wm_region(C) == d->region) {
      ED_region_tag_redraw(d->region);
    }
    MEM_delete(d);
    op->customdata = nullptr;
  }
}

static wmOperatorStatus component_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  const bool from_menu = RNA_boolean_get(op->ptr, "from_menu");
  const wmOperatorStatus rejected = from_menu ? OPERATOR_CANCELLED : OPERATOR_PASS_THROUGH;
  if (!(from_menu ? axismeld_adjust_menu_ready(C, event) :
                    axismeld_adjust_gesture_ready(C, event)))
  {
    return rejected;
  }
  const auto target = from_menu ? AxisMeldPivotTarget(RNA_enum_get(op->ptr, "pivot_target")) :
                                  AxisMeldPivotTarget::Shared;
  const uint64_t stamp = ED_view3d_axismeld_component_pivot_stamp(C);
  const Object *ob = CTX_data_edit_object(C);
  float center[3];
  if (!stamp || !ob || !ob->data ||
      (!ED_view3d_axismeld_component_pivot_get(C, center, target) &&
       !ed::transform::calc_pivot_pos(C, V3D_AROUND_CENTER_MEDIAN, center)) ||
      !is_finite_v3(center))
  {
    return rejected;
  }
  auto *d = MEM_new<ComponentPivotDrag>(__func__);
  d->target = target;
  d->window = CTX_wm_window(C);
  d->area = CTX_wm_area(C);
  d->region = CTX_wm_region(C);
  d->type = d->region->runtime->type;
  d->view = CTX_wm_view3d(C);
  d->local = d->view->localvd;
  d->rv = CTX_wm_region_view3d(C);
  d->camera = d->view->camera;
  d->layer = CTX_data_view_layer(C);
  d->scene = CTX_data_scene(C)->id.session_uid;
  d->workspace = CTX_wm_workspace(C)->id.session_uid;
  d->object = ob->id.session_uid;
  d->mesh = static_cast<const ID *>(ob->data)->session_uid;
  d->stamp = stamp;
  d->keys.fallback = ed::transform::axismeld_view_snap_target(C);
  d->rect = d->region->winrct;
  std::memcpy(d->projection, d->rv->persmat, sizeof(d->projection));
  copy_v3_v3(d->center, center);
  d->has_axes = ED_view3d_axismeld_component_pivot_axes_get(C, d->axes);
  /* The hotbox owns its trigger and mouse release, even if invocation came from a key. */
  d->trigger = from_menu ? EVENT_NONE : event->type;
  d->down = !from_menu;
  d->modifier = from_menu ? wmEventModifierFlag(0) : event->modifier;
  d->toggle = from_menu || RNA_boolean_get(op->ptr, "toggle");
  const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
  d->status = zh ?
                  (d->toggle ?
                       "左键定位定向  Shift 位置  Ctrl 方向  Ctrl+Shift 指向  V/C/X 点/边/网格  右键重置  回车退出  Esc 取消" :
                       "左键定位定向  Shift 位置  Ctrl 方向  Ctrl+Shift 指向  V/C/X 点/边/网格  右键重置  松键退出  Esc 取消") :
                  (d->toggle ?
                       "LMB Align  Shift Move  Ctrl Orient  Ctrl+Shift Aim  V/C/X Vertex/Edge/Grid  RMB Reset  Enter Exit  Esc Cancel" :
                       "LMB Align  Shift Move  Ctrl Orient  Ctrl+Shift Aim  V/C/X Vertex/Edge/Grid  RMB Reset  Release to Exit  Esc Cancel");
  if (target != AxisMeldPivotTarget::Shared) {
    const bool rotate = target == AxisMeldPivotTarget::Rotate;
    d->status = zh ?
                    (rotate ? "旋转中心  左键定位  拖动移动  V/C/X 吸附  右键重置全部  回车退出" :
                              "缩放中心  左键定位  拖动移动  V/C/X 吸附  右键重置全部  回车退出") :
                    (rotate ? "Rotate Pivot  LMB Place  Drag Move  V/C/X Snap  RMB Reset All  Enter Exit" :
                              "Scale Pivot  LMB Place  Drag Move  V/C/X Snap  RMB Reset All  Enter Exit");
  }
  else if (from_menu) {
    d->status = zh ?
                    "旋转与缩放共用枢轴  左键对齐  Shift 移动  Ctrl 定向  Ctrl+Shift 指向  V/C/X 点/边/网格  右键重置  回车退出  Esc 取消" :
                    "Rotate/Scale Pivot  LMB Align  Shift Move  Ctrl Orient  Ctrl+Shift Aim  V/C/X Vertex/Edge/Grid  RMB Reset  Enter Exit  Esc Cancel";
  }
  ED_workspace_status_text(C, d->status);
  d->draw = ED_region_draw_cb_activate(d->type, component_draw, d, REGION_DRAW_POST_PIXEL);
  op->customdata = d;
  WM_modal_tool_handoff_set(WM_event_add_modal_handler(C, op),
                            [](wmOperator *, int) { return wmToolHandoff::Discard; });
  ED_region_tag_redraw(d->region);
  return OPERATOR_RUNNING_MODAL;
}

static ed::transform::AxisMeldSnapKey component_snap_key(const wmEventType type)
{
  using ed::transform::AxisMeldSnapKey;
  switch (type) {
    case EVT_XKEY:
      return AxisMeldSnapKey::Grid;
    case EVT_CKEY:
      return AxisMeldSnapKey::Curve;
    case EVT_VKEY:
      return AxisMeldSnapKey::Vertex;
    default:
      return AxisMeldSnapKey::None;
  }
}

static bool component_preview(bContext *C, ComponentPivotDrag &d, const wmEvent *event)
{
  using namespace ed::transform;
  const float mouse[2] = {float(event->xy[0] - d.rect.xmin), float(event->xy[1] - d.rect.ymin)};
  d.orient = false;
  /* Ctrl orientation and aim clicks must not become moves because of the status line.
   * Physical keys retain the component tool's explicit position-only gesture. */
  const AxisMeldSnapKey snap = d.ctrl && !d.keys.size ? AxisMeldSnapKey::None : d.keys.active();
  const bool locked = !d.keys.size && snap != AxisMeldSnapKey::None;
  float plane[3];
  copy_v3_v3(plane, d.center);
  if (d.dragged) {
    const float delta[2] = {float(event->xy[0] - d.start[0]), float(event->xy[1] - d.start[1])};
    bool flip = false;
    const float depth = ED_view3d_calc_zfac_ex(d.rv, d.center, &flip);
    if (flip) {
      return false;
    }
    float offset[3];
    ED_view3d_win_to_delta(d.region, delta, depth, offset);
    add_v3_v3(plane, offset);
    if (!is_finite_v3(plane)) {
      return false;
    }
    if (snap == AxisMeldSnapKey::None) {
      copy_v3_v3(d.preview, plane);
      return true;
    }
  }

  Depsgraph *graph = CTX_data_ensure_evaluated_depsgraph(C);
  const uint64_t update = DEG_get_update_count(graph);
  if (!d.targets || graph != d.graph || d.update != update) {
    if (d.targets) {
      snap_object_context_destroy(d.targets);
    }
    d.graph = graph;
    d.update = update;
    d.targets = snap_object_context_create();
    snap_object_context_set_editmesh_target(d.targets, SnapEditMeshTarget::Visible);
  }
  const bool grid = snap == AxisMeldSnapKey::Grid;
  /* The existing held C is an edge picker. A persistent Curve target must instead
   * query the same curve paths as native AxisMeld transforms. */
  const bool curve = locked && snap == AxisMeldSnapKey::Curve;
  const bool click = !d.dragged && d.button == LEFTMOUSE && snap == AxisMeldSnapKey::None;
  const bool aim = click && d.ctrl && d.shift;
  const eSnapMode mode = grid ? SCE_SNAP_TO_GRID :
                         curve ? SCE_SNAP_TO_POINT :
                         snap == AxisMeldSnapKey::Curve ? SCE_SNAP_TO_EDGE :
                         snap == AxisMeldSnapKey::Vertex ? SCE_SNAP_TO_VERTEX :
                             (SCE_SNAP_TO_VERTEX | SCE_SNAP_TO_EDGE | SCE_SNAP_TO_FACE_MIDPOINT |
                              (aim ? SCE_SNAP_TO_FACE : SCE_SNAP_TO_NONE));
  SnapObjectParams params{};
  params.axismeld_curve_only = curve;
  params.snap_target_select = SCE_SNAP_TARGET_ALL;
  params.edit_mode_type = SNAP_GEOM_EDIT;
  params.occlusion_test = grid ? SNAP_OCCLUSION_NEVER : SNAP_OCCLUSION_ALWAYS;
  float distance = 12.0f * UI_SCALE_FAC;
  const Object *target = nullptr;
  float normal[3] = {}, obmat[4][4] = {};
  /* Grid rounds init_co when supplied. A click without dragging uses the mouse ray. */
  const eSnapMode hit = snap_object_project_view3d_ex(d.targets,
                                                     graph,
                                                     d.region,
                                                     d.view,
                                                     mode,
                                                     &params,
                                                     grid && d.dragged ? plane : nullptr,
                                                     mouse,
                                                     plane,
                                                     &distance,
                                                     d.preview,
                                                     normal,
                                                     nullptr,
                                                     &target,
                                                     obmat,
                                                     nullptr);
  if (locked && d.dragged && hit == SCE_SNAP_TO_NONE) {
    copy_v3_v3(d.preview, plane);
    return true;
  }
  if ((click || (locked && !d.dragged && d.button == LEFTMOUSE)) && d.shift && !d.ctrl &&
      hit == SCE_SNAP_TO_NONE)
  {
    bool flip = false;
    ED_view3d_calc_zfac_ex(d.rv, d.center, &flip);
    if (flip) {
      return false;
    }
    ED_view3d_win_to_3d(d.view, d.region, d.center, mouse, d.preview);
    return is_finite_v3(d.preview);
  }
  const int target_type = curve ? OB_CURVES_LEGACY : OB_MESH;
  if (!(hit & mode) || (!grid && (!target || target->type != target_type)) ||
      !is_finite_v3(d.preview))
  {
    return false;
  }
  if (d.target != AxisMeldPivotTarget::Shared || !click || (d.shift && !d.ctrl)) {
    return true;
  }
  if (!axismeld_component_pivot_axes(
          C, aim, hit, d.center, d.preview, normal, obmat, d.preview_axes))
  {
    /* A loose vertex can still supply its position, but never invent a normal. */
    return !d.ctrl && (hit & SCE_SNAP_TO_VERTEX);
  }
  d.orient = true;
  if (d.ctrl) {
    copy_v3_v3(d.preview, d.center);
  }
  return true;
}

static wmOperatorStatus component_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  auto &d = *static_cast<ComponentPivotDrag *>(op->customdata);
  const bool press = event->val == KM_PRESS;
  const bool release = event->val == KM_RELEASE;
  if (event->type == WINDEACTIVATE || !component_poll(C) || !same_source(C, d)) {
    component_cancel(C, op);
    return OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH;
  }
  auto stop = [&](const wmOperatorStatus result) {
    const auto key = d.trigger;
    const auto mouse = d.button;
    const bool owned_key = d.down && !(event->type == key && release);
    const bool owned_mouse = mouse != EVENT_NONE && !(event->type == mouse && release);
    component_cancel(C, op);
    if (key == EVENT_NONE && owned_mouse) {
      /* A mouse-only guard needs a real trigger. Reset may interrupt an active drag. */
      const bool reset_drag = press && event->type == RIGHTMOUSE && mouse != RIGHTMOUSE;
      axismeld_hotbox_guard_begin(
          C, mouse, reset_drag ? RIGHTMOUSE : EVENT_NONE, true, reset_drag);
    }
    else if (owned_key || owned_mouse) {
      axismeld_hotbox_guard_begin(
          C, key, mouse == EVENT_NONE ? LEFTMOUSE : mouse, owned_key, owned_mouse);
    }
    return result;
  };
  if ((event->type == EVT_MODAL_MAP && event->val == WM_TOOL_DISCARD) ||
      (press && event->type == EVT_ESCKEY))
  {
    return stop(OPERATOR_CANCELLED);
  }
  const bool key_up = release && event->type == d.trigger && !d.toggle;
  if (d.trigger != EVENT_NONE && event->type == d.trigger && !key_up) {
    if (release) {
      d.down = false;
    }
    if (press && !(event->flag & WM_EVENT_IS_REPEAT) && d.toggle) {
      if (event->modifier != d.modifier) {
        return stop(OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH);
      }
      d.down = true;
      return stop(OPERATOR_FINISHED);
    }
    return OPERATOR_RUNNING_MODAL;
  }
  if (d.toggle && press && !event->modifier && ELEM(event->type, EVT_RETKEY, EVT_PADENTER) &&
      d.button == EVENT_NONE)
  {
    return stop(OPERATOR_FINISHED);
  }
  if ((press && ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE, RIGHTMOUSE)) ||
      (d.button != EVENT_NONE && (ISMOUSE_MOTION(event->type) || release)))
  {
    if (BKE_area_find_region_xy(d.area, RGN_TYPE_ANY, event->xy) != d.region ||
        (press && ((event->modifier & (KM_ALT | KM_OSKEY)) ||
                   (event->type != LEFTMOUSE && (event->modifier & KM_CTRL)))))
    {
      return stop(d.button == EVENT_NONE ? OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH :
                                           OPERATOR_CANCELLED);
    }
  }
  if (press && event->type == RIGHTMOUSE) {
    if (d.button == EVENT_NONE) {
      d.button = RIGHTMOUSE;
    }
    if (ED_view3d_axismeld_component_pivot_stamp(C) == d.stamp) {
      ED_view3d_axismeld_component_pivot_clear(C);
    }
    return stop(OPERATOR_FINISHED);
  }
  const auto key = component_snap_key(event->type);
  if (key != ed::transform::AxisMeldSnapKey::None &&
      ((release && d.keys.held(key)) || !(event->modifier & (KM_ALT | KM_OSKEY | KM_CTRL))))
  {
    if (press && !(event->flag & WM_EVENT_IS_REPEAT)) {
      d.keys.press(key);
    }
    else if (release) {
      d.keys.release(key);
    }
    if (d.button == EVENT_NONE) {
      return OPERATOR_RUNNING_MODAL;
    }
  }
  else if (press && ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE)) {
    if (d.button != EVENT_NONE) {
      return OPERATOR_RUNNING_MODAL;
    }
    d.button = event->type;
    /* Freeze click semantics even if a modifier is released before the mouse button. */
    d.ctrl = d.target == AxisMeldPivotTarget::Shared && (event->modifier & KM_CTRL) != 0;
    d.shift = (event->modifier & KM_SHIFT) != 0;
    d.start[0] = event->xy[0];
    d.start[1] = event->xy[1];
    if (!d.keys.size && event->keymodifier != d.trigger) {
      d.keys.press(component_snap_key(event->keymodifier));
    }
  }
  else if (key_up && d.button == EVENT_NONE) {
    return stop(OPERATOR_FINISHED);
  }
  else if (d.button == EVENT_NONE ||
           !(ISMOUSE_MOTION(event->type) || key_up || (release && event->type == d.button)))
  {
    if ((press && !ISKEYMODIFIER(event->type)) || ISMOUSE_WHEEL(event->type) ||
        ISMOUSE_GESTURE(event->type))
    {
      return stop(OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH);
    }
    return OPERATOR_PASS_THROUGH;
  }

  d.dragged |= WM_event_drag_test(event, d.start);
  d.valid = component_preview(C, d, event);
  ED_region_tag_redraw(d.region);
  if (key_up || (release && event->type == d.button)) {
    if (d.valid && (!key_up || d.dragged)) {
      if (!ED_view3d_axismeld_component_pivot_set(
              C, d.preview, d.stamp, d.orient ? d.preview_axes : nullptr, d.target))
      {
        return stop(OPERATOR_CANCELLED);
      }
      copy_v3_v3(d.center, d.preview);
      if (d.orient) {
        std::memcpy(d.axes, d.preview_axes, sizeof(d.axes));
        d.has_axes = true;
      }
    }
    if (key_up) {
      return stop(OPERATOR_FINISHED);
    }
    d.valid = d.dragged = false;
    d.button = EVENT_NONE;
  }
  return OPERATOR_RUNNING_MODAL;
}

static bool component_reset_poll(bContext *C)
{
  return ED_view3d_axismeld_component_pivot_get(C, nullptr) ||
         ED_view3d_axismeld_component_pivot_pinned(C);
}

static wmOperatorStatus component_reset(bContext *C, wmOperator * /*op*/)
{
  return ED_view3d_axismeld_component_pivot_clear(C) ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

}  // namespace

void VIEW3D_OT_axismeld_component_pivot(wmOperatorType *ot)
{
  ot->idname = "VIEW3D_OT_axismeld_component_pivot";
  ot->name = "Edit Component Pivot";
  ot->description = "Place the temporary pivot of the mesh selection in this viewport";
  ot->poll = component_poll;
  ot->invoke = component_invoke;
  ot->modal = component_modal;
  ot->cancel = component_cancel;
  ot->flag = OPTYPE_INTERNAL;
  PropertyRNA *toggle = RNA_def_boolean(
      ot->srna, "toggle", false, "Toggle Edit Pivot", "Stay active across successive placements");
  RNA_def_property_flag(toggle, PROP_HIDDEN | PROP_SKIP_SAVE);
  PropertyRNA *from_menu = RNA_def_boolean(ot->srna,
                                           "from_menu",
                                           false,
                                           "From Menu",
                                           "Edit the shared rotation and scale pivot until exit");
  RNA_def_property_flag(from_menu, PROP_HIDDEN | PROP_SKIP_SAVE);
  static const EnumPropertyItem targets[] = {
      {int(AxisMeldPivotTarget::Shared), "SHARED", 0, "Shared", ""},
      {int(AxisMeldPivotTarget::Rotate), "ROTATE", 0, "Rotate", ""},
      {int(AxisMeldPivotTarget::Scale), "SCALE", 0, "Scale", ""},
      {0, nullptr, 0, nullptr, nullptr},
  };
  PropertyRNA *target = RNA_def_enum(
      ot->srna, "pivot_target", targets, int(AxisMeldPivotTarget::Shared), "Pivot Target", "");
  RNA_def_property_flag(target, PROP_HIDDEN | PROP_SKIP_SAVE);
}

void VIEW3D_OT_axismeld_reset_component_pivot(wmOperatorType *ot)
{
  ot->idname = "VIEW3D_OT_axismeld_reset_component_pivot";
  ot->name = "Reset Component Pivot";
  ot->description = "Remove the temporary mesh pivot from this viewport";
  ot->poll = component_reset_poll;
  ot->exec = component_reset;
  ot->flag = OPTYPE_INTERNAL;
}

}  // namespace blender
