/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <algorithm>
#include <cmath>

#include "MEM_guardedalloc.h"

#include "BKE_context.hh"
#include "BKE_global.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_library.hh"
#include "BKE_main.hh"
#include "BKE_screen.hh"
#include "BKE_wm_runtime.hh"
#include "BKE_workspace.hh"
#include "BLI_listbase.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string_utf8.hh"
#include "BLT_lang.hh"
#include "BLT_translation.hh"
#include "DNA_layer_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_userdef_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"
#include "DNA_workspace_types.h"
#include "ED_screen.hh"
#include "ED_space_api.hh"
#include "ED_transform.hh"
#include "ED_view3d.hh"
#include "GPU_immediate.hh"
#include "GPU_immediate_util.hh"
#include "RNA_access.hh"
#include "RNA_prototypes.hh"
#include "UI_axismeld_dock.hh"
#include "DNA_space_types.h"
#include "BLI_string.hh"
#include "UI_interface.hh"
#include "UI_interface_c.hh"
#include "UI_resources.hh"
#include "WM_api.hh"
#include "WM_event_types.hh"
#include "WM_tool_handoff.hh"
#include "WM_types.hh"
#include "wm_cursors.hh"
#include "wm_event_system.hh"

#include "view3d_axismeld.hh"
#include "view3d_axismeld_hotbox_internal.hh"

namespace blender {
namespace {

struct SoftRadius {
  wmWindow *window;
  ARegion *region;
  ARegionType *type;
  const ViewLayer *layer;
  unsigned int scene_uid, workspace_uid;
  int trigger, mode;
  int button = EVENT_NONE;
  bool enabled, moved = false;
  float unit = 0.0f;
  float initial, radius, center[2];
  int start_x = 0;
  void *draw = nullptr;
  char status[192] = {};
};

static bool soft_poll(bContext *C)
{
  const Scene *scene = CTX_data_scene(C);
  /* Extend only this gesture. The mesh picker and pivot shortcut keep their mode gates. */
  const bool controls = ELEM(CTX_data_mode_enum(C),
                             CTX_MODE_EDIT_CURVE,
                             CTX_MODE_EDIT_SURFACE,
                             CTX_MODE_EDIT_LATTICE) &&
                        STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") && CTX_wm_area(C) &&
                        CTX_wm_area(C)->spacetype == SPACE_VIEW3D && CTX_wm_region(C) &&
                        CTX_wm_region(C)->regiontype == RGN_TYPE_WINDOW && CTX_wm_region_view3d(C);
  return (axismeld_view_context_poll(C) || controls) && CTX_wm_window(C) &&
         screen_maya_layout(CTX_wm_window(C)) && CTX_wm_workspace(C) && scene &&
         scene->toolsettings && ID_IS_EDITABLE(scene);
}

static const char *soft_property(const int mode)
{
  return mode == CTX_MODE_OBJECT ? "use_proportional_edit_objects" : "use_proportional_edit";
}

static PointerRNA soft_settings(Scene *scene)
{
  return RNA_pointer_create_discrete(&scene->id, RNA_ToolSettings, scene->toolsettings);
}

static bool soft_inside(bContext *C, const wmEvent *event)
{
  return BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event->xy) == CTX_wm_region(C);
}

static float soft_middle_unit(bContext *C)
{
  const RegionView3D *rv3d = CTX_wm_region_view3d(C);
  const auto projected_unit = [&](const float co[3]) {
    float screen[2];
    if (!is_finite_v3(co) ||
        ED_view3d_project_float_global(CTX_wm_region(C),
                                       co,
                                       screen,
                                       V3D_PROJ_TEST_CLIP_DEFAULT | V3D_PROJ_TEST_CLIP_FAR) !=
            V3D_PROJ_RET_OK)
    {
      return 0.0f;
    }
    const float unit = ED_view3d_pixel_size_no_ui_scale(rv3d, co);
    return std::isfinite(unit) && unit > 0.0f ? unit : 0.0f;
  };

  float center[3];
  if (CTX_data_mode_enum(C) != CTX_MODE_OBJECT &&
      ed::transform::calc_pivot_pos(C, V3D_AROUND_CENTER_MEDIAN, center))
  {
    if (const float unit = projected_unit(center)) {
      return unit;
    }
  }
  const Base *base = CTX_data_active_base(C);
  if (base && BASE_VISIBLE(CTX_wm_view3d(C), base) &&
      !ED_view3d_axismeld_camera_hidden(C, base->object))
  {
    if (const float unit = projected_unit(base->object->object_to_world().location())) {
      return unit;
    }
  }
  negate_v3_v3(center, rv3d->ofs);
  return ED_view3d_pixel_size_no_ui_scale(rv3d, center);
}

static bool soft_has_preview(const SoftRadius &data)
{
  if (data.button == MIDDLEMOUSE) {
    return data.radius > 0.0f && (!data.enabled || data.radius != data.initial);
  }
  return data.button == LEFTMOUSE && data.radius != data.initial;
}

static void soft_draw(const bContext *C, ARegion *region, void *arg)
{
  const auto &data = *static_cast<SoftRadius *>(arg);
  if (data.region != region || data.window != CTX_wm_window(C) || !CTX_wm_region_view3d(C)) {
    return;
  }
  const RegionView3D *rv3d = CTX_wm_region_view3d(C);
  float pivot[3];
  negate_v3_v3(pivot, rv3d->ofs);
  const float unit = data.button == MIDDLEMOUSE ? data.unit :
                                                 ED_view3d_pixel_size_no_ui_scale(rv3d, pivot);
  if (!(unit > 0.0f)) {
    return;
  }
  const float radius = data.radius / unit;
  if (!(radius > 0.0f && radius < region->winx + region->winy)) {
    return;
  }
  const uint pos = GPU_vertformat_attr_add(immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  immUniformColor3f(0.08f, 0.08f, 0.08f);
  imm_draw_circle_wire_2d(pos, data.center[0], data.center[1], radius + 1, 96);
  immUniformColor3f(1.0f, 0.73f, 0.15f);
  imm_draw_circle_wire_2d(pos, data.center[0], data.center[1], radius, 96);
  immUnbindProgram();
}

static void soft_status(bContext *C, SoftRadius &data)
{
  BLI_snprintf_utf8(data.status,
                    sizeof(data.status),
                    BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ?
                        "软选择半径 %.6g    左右拖动调整    松开确认    Esc 取消" :
                        "Soft selection radius %.6g    Drag horizontally    Release to set    Esc Cancel",
                    double(data.radius));
  ED_workspace_status_text(C, data.status);
  ED_region_tag_redraw(data.region);
}

static void soft_cancel(bContext *C, wmOperator *op)
{
  auto *data = static_cast<SoftRadius *>(op->customdata);
  if (!data) {
    return;
  }
  if (data->draw) {
    ED_region_draw_cb_exit(data->type, data->draw);
    if (CTX_wm_region(C) == data->region) {
      ED_region_tag_redraw(data->region);
    }
    if (CTX_wm_window(C) == data->window && data->window->modalcursor == WM_CURSOR_EW_SCROLL) {
      WM_cursor_modal_restore(data->window);
    }
    axismeld_clear_gesture_prompt(C, data->workspace_uid, data->status);
  }
  MEM_delete(data);
  op->customdata = nullptr;
}

static wmOperatorStatus soft_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  wmWindow *win = CTX_wm_window(C);
  if (!axismeld_adjust_gesture_ready(C, event)) {
    return OPERATOR_PASS_THROUGH;
  }
  Scene *scene = CTX_data_scene(C);
  PointerRNA ptr = soft_settings(scene);
  const float initial = RNA_float_get(&ptr, "proportional_size");
  if (!std::isfinite(initial) || initial <= 0.0f) {
    return OPERATOR_PASS_THROUGH;
  }
  auto *data = MEM_new<SoftRadius>(__func__);
  data->window = win;
  data->region = CTX_wm_region(C);
  data->type = data->region->runtime->type;
  data->scene_uid = scene->id.session_uid;
  data->workspace_uid = CTX_wm_workspace(C)->id.session_uid;
  data->layer = CTX_data_view_layer(C);
  data->trigger = event->type;
  data->mode = CTX_data_mode_enum(C);
  data->enabled = RNA_boolean_get(&ptr, soft_property(data->mode));
  data->radius = data->initial = initial;
  op->customdata = data;
  WM_modal_tool_handoff_set(WM_event_add_modal_handler(C, op), [](wmOperator *owner, int) {
    const auto &preview = *static_cast<const SoftRadius *>(owner->customdata);
    return soft_has_preview(preview) ? wmToolHandoff::Confirm : wmToolHandoff::Discard;
  });
  return OPERATOR_RUNNING_MODAL;
}

static wmOperatorStatus soft_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  auto &data = *static_cast<SoftRadius *>(op->customdata);
  const bool key = event->type == data.trigger;
  const bool release = event->val == KM_RELEASE;
  const bool press = event->val == KM_PRESS;
  const bool dragging = data.button != EVENT_NONE;
  const bool button = dragging && event->type == data.button;
  const bool same_window = CTX_wm_window(C) == data.window;
  if (event->type == WINDEACTIVATE || !same_window || !data.window->active) {
    soft_cancel(C, op);
    return OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH;
  }

  auto finish = [&](const wmOperatorStatus status) {
    const int trigger = data.trigger;
    const int mouse = data.button;
    const bool mouse_down = mouse != EVENT_NONE && !(button && release);
    const bool key_down = !(key && release);
    soft_cancel(C, op);
    if (mouse_down || key_down) {
      axismeld_hotbox_guard_begin(C, trigger, mouse, key_down, mouse_down);
    }
    return status;
  };

  const wmOperatorStatus abandon = (key || button) ? OPERATOR_CANCELLED :
                                                    OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH;
  if (!soft_poll(C) || CTX_wm_workspace(C)->id.session_uid != data.workspace_uid ||
      CTX_data_scene(C)->id.session_uid != data.scene_uid || CTX_wm_region(C) != data.region ||
      CTX_data_view_layer(C) != data.layer || CTX_data_mode_enum(C) != data.mode)
  {
    return finish(abandon);
  }
  if ((event->type == EVT_MODAL_MAP && event->val == WM_TOOL_DISCARD) ||
      (ELEM(event->type, EVT_ESCKEY, RIGHTMOUSE) && press))
  {
    return finish(OPERATOR_CANCELLED);
  }
  if (key && press && (event->flag & WM_EVENT_IS_REPEAT)) {
    return OPERATOR_RUNNING_MODAL;
  }
  if (ISTIMER(event->type) || ISKEYMODIFIER(event->type)) {
    return OPERATOR_PASS_THROUGH;
  }
  /* WM sends Return for confirmation without a modal map. Never use the destination
   * toolbar position as an extra drag sample. */
  const bool confirm = soft_has_preview(data) &&
                       ((event->type == EVT_RETKEY && press) ||
                        (event->type == EVT_MODAL_MAP && event->val == WM_TOOL_CONFIRM));
  if (!confirm && !soft_inside(C, event)) {
    return finish(abandon);
  }
  if (ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE) && press && !dragging &&
      WM_cursor_modal_is_set_ok(data.window))
  {
    data.button = event->type;
    if (data.button == MIDDLEMOUSE) {
      data.unit = soft_middle_unit(C);
      if (!std::isfinite(data.unit) || data.unit <= 0.0f) {
        return finish(OPERATOR_CANCELLED);
      }
      data.radius = 0.0f;
    }
    data.start_x = event->xy[0];
    data.center[0] = float(event->xy[0] - data.region->winrct.xmin);
    data.center[1] = float(event->xy[1] - data.region->winrct.ymin);
    data.draw = ED_region_draw_cb_activate(data.type, soft_draw, &data, REGION_DRAW_POST_PIXEL);
    WM_cursor_modal_set(data.window, WM_CURSOR_EW_SCROLL);
    soft_status(C, data);
    return OPERATOR_RUNNING_MODAL;
  }
  const bool done = release && (key || button);
  if (dragging && (ISMOUSE_MOTION(event->type) || done)) {
    const int dx = event->xy[0] - data.start_x;
    const int delta[2] = {dx, 0};
    const bool beyond_threshold = WM_event_drag_test_with_delta(event, delta);
    float radius;
    if (data.button == MIDDLEMOUSE) {
      data.moved |= beyond_threshold;
      radius = data.moved && dx != 0 ?
                   std::clamp(std::abs(float(dx)) * data.unit, 0.00001f, 5000.0f) :
                   0.0f;
    }
    else {
      radius = beyond_threshold ?
                   std::clamp(data.initial * std::exp2(float(dx) / (100.0f * UI_SCALE_FAC)),
                              0.00001f,
                              5000.0f) :
                   data.initial;
    }
    if (data.radius != radius) {
      data.radius = radius;
      soft_status(C, data);
    }
  }
  if (done || confirm) {
    PointerRNA ptr = soft_settings(CTX_data_scene(C));
    PropertyRNA *enable = RNA_struct_find_property(&ptr, soft_property(data.mode));
    PropertyRNA *size = RNA_struct_find_property(&ptr, "proportional_size");
    if (!RNA_property_editable(&ptr, enable) || !RNA_property_editable(&ptr, size) ||
        RNA_property_boolean_get(&ptr, enable) != data.enabled ||
        RNA_property_float_get(&ptr, size) != data.initial ||
        (dragging && !soft_has_preview(data)))
    {
      return finish(OPERATOR_CANCELLED);
    }
    if (dragging) {
      RNA_property_float_set(&ptr, size, data.radius);
    }
    RNA_property_boolean_set(&ptr, enable, dragging || !data.enabled);
    if (dragging) {
      RNA_property_update(C, &ptr, size);
    }
    RNA_property_update(C, &ptr, enable);
    return finish(OPERATOR_FINISHED);
  }
  if (ISMOUSE_MOTION(event->type)) {
    return OPERATOR_RUNNING_MODAL;
  }
  if (press || ISMOUSE_WHEEL(event->type) || ISMOUSE_GESTURE(event->type)) {
    return finish(OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH);
  }
  return OPERATOR_PASS_THROUGH;
}
}  // namespace

static bool adjust_region_ready(bContext *C, const wmEvent *event)
{
  wmWindow *win = CTX_wm_window(C);
  if (!win || !WM_cursor_modal_is_set_ok(win) || !soft_inside(C, event)) {
    return false;
  }
  for (const wmEventHandler &handler : win->runtime->modalhandlers) {
    if (handler.flag & WM_HANDLER_DO_FREE) {
      continue;
    }
    if (handler.type == WM_HANDLER_TYPE_UI &&
        ui::panel_handler_is_animating(reinterpret_cast<const wmEventHandler_UI &>(handler)))
    {
      continue;
    }
    if (ELEM(handler.type, WM_HANDLER_TYPE_OP, WM_HANDLER_TYPE_UI)) {
      return false;
    }
  }
  return true;
}

bool axismeld_adjust_gesture_ready(bContext *C, const wmEvent *event)
{
  return event && ISKEYBOARD(event->type) && !ISKEYMODIFIER(event->type) &&
         event->type != EVT_ESCKEY && event->val == KM_PRESS &&
         !(event->flag & WM_EVENT_IS_REPEAT) && adjust_region_ready(C, event);
}

bool axismeld_adjust_menu_ready(bContext *C, const wmEvent *event)
{
  /* Deferred INVOKE_DEFAULT receives the window's event state. A modifier may still
   * be held, but don't claim a new stroke started while waiting for the release. */
  const wmWindow *win = CTX_wm_window(C);
  const bScreen *screen = CTX_wm_screen(C);
  const ARegion *region = CTX_wm_region(C);
  const RegionView3D *rv = CTX_wm_region_view3d(C);
  if (!event || !win || !win->active || !screen || !region || !rv ||
      (screen->active_region && screen->active_region != region) ||
      !axismeld_view_context_poll(C) || !screen_maya_layout(win) ||
      CTX_wm_manager(C)->runtime->is_interface_locked || G.moving || rv->smooth_timer ||
      (rv->rflag & RV3D_NAVIGATING) || event->type == EVT_ESCKEY ||
      (event->val == KM_PRESS && !ISKEYMODIFIER(event->type)))
  {
    return false;
  }
  return adjust_region_ready(C, event) && !ui::region_block_find_mouse_over(region, event->xy, true);
}

void axismeld_clear_gesture_prompt(bContext *C, unsigned int owner, const char *message)
{
  /* Do not clear the destination workspace's prompt during a layout change. */
  if (Main *main = CTX_data_main(C)) {
    for (WorkSpace &workspace : main->workspaces) {
      if (workspace.id.session_uid != owner || !workspace.runtime) {
        continue;
      }
      const auto &items = workspace.runtime->status;
      if (std::any_of(items.begin(), items.end(), [&](const auto &item) {
            return item.text == message;
          }))
      {
        BKE_workspace_status_clear(&workspace);
        WM_event_add_notifier(C, NC_SPACE | ND_SPACE_INFO, nullptr);
      }
      break;
    }
  }
}

void VIEW3D_OT_axismeld_soft_selection(wmOperatorType *ot)
{
  ot->name = "Soft Selection";
  ot->description = "Tap to toggle proportional editing, left-drag to adjust the radius, or "
                    "middle-drag from zero";
  ot->idname = "VIEW3D_OT_axismeld_soft_selection";
  ot->poll = soft_poll;
  ot->invoke = soft_invoke;
  ot->modal = soft_modal;
  ot->cancel = soft_cancel;
  ot->flag = OPTYPE_INTERNAL;
}

}  // namespace blender
