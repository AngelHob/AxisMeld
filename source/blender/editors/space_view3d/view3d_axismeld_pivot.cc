/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <climits>

#include "MEM_guardedalloc.h"

#include "BKE_context.hh"
#include "BKE_global.hh"
#include "BKE_report.hh"
#include "BKE_screen.hh"
#include "BLI_string.hh"
#include "BLT_lang.hh"
#include "BLT_translation.hh"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_workspace_types.h"
#include "ED_screen.hh"
#include "ED_transform.hh"
#include "ED_view3d.hh"
#include "RNA_access.hh"
#include "RNA_define.hh"
#include "UI_axismeld_dock.hh"
#include "WM_api.hh"
#include "WM_event_types.hh"
#include "WM_tool_handoff.hh"
#include "WM_types.hh"

#include "view3d_axismeld.hh"
#include "view3d_axismeld_hotbox_internal.hh"

namespace blender {
namespace {

/** The native transform owns each drag. Only the toggle waits for another one. */
struct PivotGesture {
  wmWindow *window;
  ARegion *region;
  const ViewLayer *layer;
  unsigned int scene_uid, workspace_uid, object_uid;
  wmEventType trigger;
  wmEventModifierFlag modifier;
  unsigned int mesh_uid = 0;
  bool toggle = false;
  bool trigger_down = true;
  bool resume = false;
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
  if (!RNA_boolean_get(op->ptr, "from_menu")) {
    axismeld_pivot_cancel(C, op);
    return;
  }
  if (auto *data = static_cast<PivotGesture *>(op->customdata)) {
    axismeld_clear_gesture_prompt(C, data->workspace_uid, data->status);
    MEM_delete(data);
    op->customdata = nullptr;
  }
}

static wmOperatorStatus pivot_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  const bool from_menu = RNA_boolean_get(op->ptr, "from_menu");
  if (!from_menu) {
    return axismeld_pivot_invoke(C, op, event);
  }
  if (from_menu) {
    if (!axismeld_adjust_menu_ready(C, event)) {
      return OPERATOR_CANCELLED;
    }
  }
  else if (!axismeld_adjust_gesture_ready(C, event)) {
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
  /* The hotbox owns its releases. Arm for a new drag, without adopting the invoke event. */
  data->trigger = from_menu ? EVENT_NONE : event->type;
  data->modifier = from_menu ? wmEventModifierFlag(0) : event->modifier;
  data->trigger_down = !from_menu;
  data->toggle = from_menu || RNA_boolean_get(op->ptr, "toggle");
  data->status = zh ? "移动枢轴    左键拖动原点    中键沿已选轴    保持世界几何位置    Esc 取消" :
                      "Edit Pivot    Drag origin with LMB    MMB along selected axis    Keep world geometry    Esc Cancel";
  if (data->toggle) {
    data->mesh_uid = static_cast<const ID *>(CTX_data_active_object(C)->data)->session_uid;
    data->status = zh ?
                       "移动枢轴    左键拖动    中键沿已选轴    拖动时 Esc 取消本次    松开后再按切换键、回车或 Esc 退出" :
                       "Edit Pivot    LMB Drag    MMB Along Axis    Esc during drag cancels one move    Toggle again, Enter or Esc between drags to exit";
  }
  if (from_menu) {
    data->status = zh ?
                       "编辑物体原点    左键拖动 / 中键沿轴    松开提交    拖动时 Esc 取消本次    空闲回车、Esc 或右键退出" :
                       "Edit Object Origin    LMB Drag / MMB Axis    Release to Apply    Esc Cancels Drag    Idle: Enter, Esc or RMB to Exit";
  }
  ED_workspace_status_text(C, data->status);
  op->customdata = data;
  WM_modal_tool_handoff_set(WM_event_add_modal_handler(C, op),
                            [](wmOperator *, int) { return wmToolHandoff::Discard; });
  return OPERATOR_RUNNING_MODAL;
}

/* Request one wake-up after native confirmation or cancellation, including a stationary
 * mouse release. The waiting operator may already have gone away on deactivation. */
static void pivot_drag_done(bContext *C, void *window, bool /*finished*/)
{
  if (C && CTX_wm_window(C) == window) {
    WM_event_add_mousemove(CTX_wm_window(C));
  }
}

static void pivot_release_guard(bContext *C,
                                const wmEventType trigger,
                                const wmEventType button,
                                const bool trigger_down,
                                const bool button_down)
{
  if (trigger == EVENT_NONE) {
    /* A menu session can only own a real mouse press. Use that single guard slot. */
    if (button_down && button != EVENT_NONE) {
      axismeld_hotbox_guard_begin(C, button, EVENT_NONE, true, false);
    }
    return;
  }
  axismeld_hotbox_guard_begin(
      C, trigger, button == EVENT_NONE ? LEFTMOUSE : button, trigger_down, button_down);
}

static wmOperatorStatus pivot_drag(bContext *C, wmOperator *op, const wmEvent *event)
{
  const PivotGesture data = *static_cast<PivotGesture *>(op->customdata);
  if (!data.toggle) {
    pivot_cancel(C, op);
  }
  if (ED_view3d_axismeld_pivot_target(C) != data.object_uid) {
    pivot_cancel(C, op);
    pivot_release_guard(C, data.trigger, data.button, data.trigger_down, true);
    return OPERATOR_CANCELLED;
  }
  if (data.toggle) {
    axismeld_clear_gesture_prompt(C, data.workspace_uid, data.status);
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
    if (data.toggle && CTX_wm_window(C) == data.window) {
      wmOperator *child = WM_operator_find_modal_by_type(
          data.window, WM_operatortype_find("TRANSFORM_OT_translate", false));
      if (child && RNA_int_get(child->ptr, "axismeld_pivot_owner") == int(data.object_uid) &&
          WM_operator_completion_callback_set(child, pivot_drag_done, data.window, [](void *) {}))
      {
        auto &waiting = *static_cast<PivotGesture *>(op->customdata);
        waiting.button = EVENT_NONE;
        waiting.snap = EVENT_NONE;
        /* The child may consume the original trigger release. Never install a stale guard. */
        waiting.trigger_down = false;
        waiting.resume = true;
        return OPERATOR_RUNNING_MODAL;
      }
    }
    pivot_cancel(C, op);
    return OPERATOR_FINISHED;
  }
  pivot_cancel(C, op);
  pivot_release_guard(C, data.trigger, data.button, data.trigger_down, true);
  return result;
}

static wmOperatorStatus pivot_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  if (!RNA_boolean_get(op->ptr, "from_menu")) {
    return axismeld_pivot_modal(C, op, event);
  }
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
    const bool owned_key = data.trigger_down && !(event->type == key && release);
    const bool owned_mouse = mouse != EVENT_NONE && !(event->type == mouse && release);
    pivot_cancel(C, op);
    if (owned_key || owned_mouse) {
      pivot_release_guard(C, key, mouse, owned_key, owned_mouse);
    }
    return result;
  };
  if (data.toggle) {
    const Object *object = CTX_data_active_object(C);
    if (!object || object->id.session_uid != data.object_uid || !object->data ||
        static_cast<const ID *>(object->data)->session_uid != data.mesh_uid)
    {
      return stop(OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH);
    }
    if (data.resume) {
      /* Timers and other pass-through events may reach us during the native drag. */
      if (G.moving) {
        return OPERATOR_PASS_THROUGH;
      }
      data.resume = false;
      ED_workspace_status_text(C, data.status);
    }
    if (press && data.button == EVENT_NONE &&
        BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event->xy) != data.region)
    {
      return stop(OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH);
    }
    if (data.trigger != EVENT_NONE && event->type == data.trigger) {
      if (release) {
        data.trigger_down = false;
        return OPERATOR_RUNNING_MODAL;
      }
      if (press && event->modifier == data.modifier) {
        if (event->flag & WM_EVENT_IS_REPEAT) {
          return OPERATOR_RUNNING_MODAL;
        }
        data.trigger_down = true;
        return stop(OPERATOR_CANCELLED);
      }
      if (press) {
        return stop(OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH);
      }
    }
    if (press && ELEM(event->type, EVT_RETKEY, EVT_PADENTER) && !event->modifier) {
      return stop(OPERATOR_CANCELLED);
    }
    if (press && event->type == RIGHTMOUSE && data.button == EVENT_NONE) {
      if (data.trigger == EVENT_NONE) {
        data.button = RIGHTMOUSE;
        return stop(OPERATOR_CANCELLED);
      }
      return stop(OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH);
    }
    if (release && event->type == data.button) {
      /* A click without a drag edits nothing and leaves the mode armed. */
      data.button = EVENT_NONE;
      return OPERATOR_RUNNING_MODAL;
    }
    if (press && ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE) && data.button == EVENT_NONE) {
      if (ED_view3d_axismeld_pivot_target(C) != data.object_uid) {
        return stop(OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH);
      }
    }
  }
  if ((event->type == EVT_MODAL_MAP && event->val == WM_TOOL_DISCARD) ||
      (ELEM(event->type, EVT_ESCKEY, RIGHTMOUSE) && press) ||
      (release && ELEM(event->type, data.trigger, data.button)))
  {
    return stop(OPERATOR_CANCELLED);
  }
  if (data.trigger != EVENT_NONE && event->type == data.trigger) {
    return OPERATOR_RUNNING_MODAL;
  }
  /* Ctrl or Shift may change between key-down and release before the drag begins. */
  if (release && data.snap != EVENT_NONE && event->type == data.snap) {
    data.snap = EVENT_NONE;
    return OPERATOR_RUNNING_MODAL;
  }
  if (ELEM(event->type, EVT_XKEY, EVT_CKEY, EVT_VKEY, EVT_JKEY) &&
      !(event->modifier & (KM_ALT | KM_OSKEY | KM_CTRL)))
  {
    if (press && !(event->flag & WM_EVENT_IS_REPEAT)) {
      data.snap = event->type;
    }
    return OPERATOR_RUNNING_MODAL;
  }
  if (press && ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE) && data.button == EVENT_NONE) {
    if ((event->modifier & (KM_ALT | KM_OSKEY)) ||
        BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event->xy) != data.region)
    {
      return stop(OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH);
    }
    /* A physical key may predate D or span successive Insert drags. Do not
     * replace a later explicit key with an older event modifier. The native
     * translation reads the view fallback separately after checking the owner. */
    if (data.snap == EVENT_NONE && event->keymodifier != data.trigger &&
        ELEM(event->keymodifier, EVT_XKEY, EVT_CKEY, EVT_VKEY, EVT_JKEY) &&
        !(event->modifier & KM_CTRL))
    {
      data.snap = event->keymodifier;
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
  ot->description = "Edit a temporary selection pivot, or move the origin from the origin menu";
  ot->poll = pivot_poll;
  ot->invoke = pivot_invoke;
  ot->modal = pivot_modal;
  ot->cancel = pivot_cancel;
  ot->flag = OPTYPE_INTERNAL;
  PropertyRNA *toggle = RNA_def_boolean(ot->srna,
                                       "toggle",
                                       false,
                                       "Toggle Edit Pivot",
                                       "Keep moving the origin across successive drags");
  RNA_def_property_flag(toggle, PROP_HIDDEN | PROP_SKIP_SAVE);
  PropertyRNA *from_menu = RNA_def_boolean(ot->srna,
                                          "from_menu",
                                          false,
                                          "Edit Origin from Menu",
                                          "Wait for successive origin drags without a held key");
  RNA_def_property_flag(from_menu, PROP_HIDDEN | PROP_SKIP_SAVE);
}

}  // namespace blender
