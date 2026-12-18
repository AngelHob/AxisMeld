/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <climits>

#include "MEM_guardedalloc.h"

#include "BKE_context.hh"
#include "BKE_report.hh"
#include "BKE_screen.hh"
#include "BLI_string.hh"
#include "BLT_lang.hh"
#include "BLT_translation.hh"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_workspace_types.h"
#include "ED_screen.hh"
#include "ED_transform.hh"
#include "ED_view3d.hh"
#include "RNA_access.hh"
#include "UI_axismeld_dock.hh"
#include "WM_api.hh"
#include "WM_event_types.hh"
#include "WM_tool_handoff.hh"
#include "WM_types.hh"

#include "view3d_axismeld.hh"
#include "view3d_axismeld_hotbox_internal.hh"

namespace blender {
namespace {

/** The gesture owns input only until a real drag. The native transform owns all editing. */
struct PivotGesture {
  wmWindow *window;
  ARegion *region;
  const ViewLayer *layer;
  unsigned int scene_uid, workspace_uid, object_uid;
  wmEventType trigger;
  wmEventType button = EVENT_NONE;
  wmEventType snap = EVENT_NONE;
  int start[2] = {};
  int axis = -1;
  const char *status;
};

static bool pivot_poll(bContext *C)
{
  return CTX_wm_window(C) && CTX_wm_workspace(C) && axismeld_view_context_poll(C) &&
         CTX_data_mode_enum(C) == CTX_MODE_OBJECT && screen_maya_layout(CTX_wm_window(C));
}

static void pivot_cancel(bContext *C, wmOperator *op)
{
  if (auto *data = static_cast<PivotGesture *>(op->customdata)) {
    axismeld_clear_gesture_prompt(C, data->workspace_uid, data->status);
    MEM_delete(data);
    op->customdata = nullptr;
  }
}

static wmOperatorStatus pivot_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  if (!axismeld_adjust_gesture_ready(C, event)) {
    return OPERATOR_PASS_THROUGH;
  }
  const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
  const unsigned int owner = ED_view3d_axismeld_pivot_target(C);
  if (!owner || owner > INT_MAX) {
    BKE_report(op->reports,
               RPT_INFO,
               zh ? "移动枢轴需要单个可编辑、未共享的静态网格，请关闭自动关键帧" :
                    "Use one editable, unshared static mesh with Auto Keying off");
    return OPERATOR_CANCELLED;
  }
  auto *data = MEM_new<PivotGesture>(__func__);
  data->window = CTX_wm_window(C);
  data->region = CTX_wm_region(C);
  data->layer = CTX_data_view_layer(C);
  data->workspace_uid = CTX_wm_workspace(C)->id.session_uid;
  data->scene_uid = CTX_data_scene(C)->id.session_uid;
  data->object_uid = owner;
  data->trigger = event->type;
  data->status = zh ? "移动枢轴    左键拖动原点    中键沿已选轴    保持世界几何位置    Esc 取消" :
                      "Edit Pivot    Drag origin with LMB    MMB along selected axis    Keep world geometry    Esc Cancel";
  ED_workspace_status_text(C, data->status);
  op->customdata = data;
  WM_modal_tool_handoff_set(WM_event_add_modal_handler(C, op),
                            [](wmOperator *, int) { return wmToolHandoff::Discard; });
  return OPERATOR_RUNNING_MODAL;
}

static wmOperatorStatus pivot_drag(bContext *C, wmOperator *op, const wmEvent *event)
{
  const PivotGesture data = *static_cast<PivotGesture *>(op->customdata);
  pivot_cancel(C, op);
  if (ED_view3d_axismeld_pivot_target(C) != data.object_uid) {
    axismeld_hotbox_guard_begin(C, data.trigger, data.button, true, true);
    return OPERATOR_CANCELLED;
  }

  /* Reconstruct the owned gesture. A held snap key can be pressed after the pivot key. */
  wmEvent drag = *event;
  drag.type = data.button;
  drag.val = KM_PRESS_DRAG;
  drag.prev_press_type = data.button;
  drag.prev_press_xy[0] = data.start[0];
  drag.prev_press_xy[1] = data.start[1];
  drag.keymodifier = drag.prev_press_keymodifier = data.snap;

  PointerRNA props = WM_operator_properties_create("TRANSFORM_OT_translate");
  RNA_int_set(&props, "axismeld_pivot_owner", int(data.object_uid));
  RNA_boolean_set(&props, "release_confirm", true);
  RNA_boolean_set(&props, "use_proportional_edit", false);
  RNA_boolean_set(&props, "snap_align", false);
  RNA_enum_set(&props, "snap_target", SCE_SNAP_SOURCE_MEDIAN);
  if (data.axis >= 0 && data.axis < 3) {
    const bool constraint[3] = {data.axis == 0, data.axis == 1, data.axis == 2};
    RNA_boolean_set_array(&props, "constraint_axis", constraint);
  }
  const wmOperatorStatus result = WM_operator_name_call(
      C, "TRANSFORM_OT_translate", wm::OpCallContext::InvokeDefault, &props, &drag);
  WM_operator_properties_free(&props);
  if (result & OPERATOR_RUNNING_MODAL) {
    return OPERATOR_FINISHED;
  }
  axismeld_hotbox_guard_begin(C, data.trigger, data.button, true, true);
  return result;
}

static wmOperatorStatus pivot_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  auto &data = *static_cast<PivotGesture *>(op->customdata);
  const bool press = event->val == KM_PRESS;
  const bool release = event->val == KM_RELEASE;
  if (event->type == WINDEACTIVATE || !pivot_poll(C) || CTX_wm_window(C) != data.window ||
      CTX_wm_region(C) != data.region || CTX_data_view_layer(C) != data.layer ||
      CTX_wm_workspace(C)->id.session_uid != data.workspace_uid ||
      CTX_data_scene(C)->id.session_uid != data.scene_uid)
  {
    pivot_cancel(C, op);
    return OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH;
  }
  auto stop = [&](const wmOperatorStatus result) {
    const auto key = data.trigger;
    const auto mouse = data.button;
    pivot_cancel(C, op);
    const bool owned_key = !(event->type == key && release);
    const bool owned_mouse = mouse != EVENT_NONE && !(event->type == mouse && release);
    if (owned_key || owned_mouse) {
      axismeld_hotbox_guard_begin(
          C, key, mouse == EVENT_NONE ? LEFTMOUSE : mouse, owned_key, owned_mouse);
    }
    return result;
  };
  if ((event->type == EVT_MODAL_MAP && event->val == WM_TOOL_DISCARD) ||
      (ELEM(event->type, EVT_ESCKEY, RIGHTMOUSE) && press) ||
      (release && ELEM(event->type, data.trigger, data.button)))
  {
    return stop(OPERATOR_CANCELLED);
  }
  if (event->type == data.trigger) {
    return OPERATOR_RUNNING_MODAL;
  }
  if (ELEM(event->type, EVT_XKEY, EVT_CKEY, EVT_VKEY, EVT_JKEY) &&
      !(event->modifier & (KM_ALT | KM_OSKEY | KM_CTRL)))
  {
    if (press) {
      data.snap = event->type;
    }
    else if (release && data.snap == event->type) {
      data.snap = EVENT_NONE;
    }
    return OPERATOR_RUNNING_MODAL;
  }
  if (press && ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE) && data.button == EVENT_NONE) {
    if ((event->modifier & (KM_ALT | KM_OSKEY)) ||
        BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event->xy) != data.region)
    {
      return stop(OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH);
    }
    data.button = event->type;
    data.start[0] = event->xy[0];
    data.start[1] = event->xy[1];
    data.axis = ED_transform_axismeld_pivot_axis(C, event->type == MIDDLEMOUSE);
    return OPERATOR_RUNNING_MODAL;
  }
  if (ISMOUSE_MOTION(event->type)) {
    if (data.button == EVENT_NONE) {
      return OPERATOR_PASS_THROUGH;
    }
    if (WM_event_drag_test(event, data.start)) {
      return pivot_drag(C, op, event);
    }
    return OPERATOR_RUNNING_MODAL;
  }
  if ((press && !ISKEYMODIFIER(event->type)) || ISMOUSE_WHEEL(event->type) ||
      ISMOUSE_GESTURE(event->type))
  {
    return stop(OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH);
  }
  return OPERATOR_PASS_THROUGH;
}

}  // namespace

void VIEW3D_OT_axismeld_pivot(wmOperatorType *ot)
{
  ot->idname = "VIEW3D_OT_axismeld_pivot";
  ot->name = "Edit Pivot Position";
  ot->description = "Hold and drag the object origin without moving the mesh in world space";
  ot->poll = pivot_poll;
  ot->invoke = pivot_invoke;
  ot->modal = pivot_modal;
  ot->cancel = pivot_cancel;
  ot->flag = OPTYPE_INTERNAL;
}

}  // namespace blender
