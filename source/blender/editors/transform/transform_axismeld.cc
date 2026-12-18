/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include "BKE_context.hh"
#include "BKE_global.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_wm_runtime.hh"
#include "BLI_utildefines.hh"
#include "DNA_object_types.h"
#include "DNA_screen_types.h"
#include "DNA_workspace_types.h"
#include "ED_transform.hh"
#include "ED_view3d.hh"
#include "RNA_access.hh"
#include "WM_api.hh"
#include "WM_types.hh"
#include "transform_gizmo.hh"

namespace blender::ed::transform {

static bool axis_select_poll(bContext *C)
{
  return axismeld_gizmo_highlight_axis(C) != -1;
}

static bool axis_selected_poll(bContext *C)
{
  return axismeld_gizmo_selected_axis(C) != -1;
}

static wmOperatorStatus axis_select_invoke(bContext *C, wmOperator *, const wmEvent *)
{
  return axismeld_gizmo_select_axis(C) ? OPERATOR_FINISHED : OPERATOR_PASS_THROUGH;
}

static wmOperatorStatus axis_clear_invoke(bContext *C, wmOperator *, const wmEvent *)
{
  axismeld_gizmo_clear_axis(C);
  return OPERATOR_FINISHED;
}

static wmOperatorStatus axis_drag_invoke(bContext *C, wmOperator *, const wmEvent *event)
{
  // The nested native transform owns modal events, cancel and undo, including MMB release.
  return axismeld_gizmo_drag_axis(C, event) ? OPERATOR_FINISHED : OPERATOR_PASS_THROUGH;
}

static void AXISMELD_OT_axis_select(wmOperatorType *ot)
{
  ot->name = "Select Transform Axis";
  ot->idname = "AXISMELD_OT_axis_select";
  ot->description = "Keep the clicked transform axis for subsequent middle-mouse drags";
  ot->poll = axis_select_poll;
  ot->invoke = axis_select_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

static void AXISMELD_OT_axis_clear(wmOperatorType *ot)
{
  ot->name = "Clear Transform Axis";
  ot->idname = "AXISMELD_OT_axis_clear";
  ot->description = "Clear the persistent transform axis without changing geometry";
  ot->poll = axis_selected_poll;
  ot->invoke = axis_clear_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

static void AXISMELD_OT_axis_drag(wmOperatorType *ot)
{
  ot->name = "Drag Selected Transform Axis";
  ot->idname = "AXISMELD_OT_axis_drag";
  ot->description = "Use the selected transform axis from anywhere in this viewport";
  ot->poll = axis_selected_poll;
  ot->invoke = axis_drag_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

/* A momentary tool override, not a modal owner. W/E/R already have native middle-drag
 * keymaps. Only Q needs an explicit temporary Move binding. */
static bool tweak_poll(bContext *C)
{
  const ScrArea *area = CTX_wm_area(C);
  if (!STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || G.moving || !CTX_wm_window(C) ||
      !area || area->spacetype != SPACE_VIEW3D || !area->runtime.tool || !CTX_wm_region_view3d(C))
  {
    return false;
  }
  const Object *object = CTX_data_active_object(C);
  return object && object->type == OB_MESH && (object->base_flag & BASE_SELECTED) &&
         ELEM(object->mode, OB_MODE_OBJECT, OB_MODE_EDIT) &&
         BKE_id_is_editable(CTX_data_main(C), &object->id) &&
         BKE_id_is_editable(CTX_data_main(C), static_cast<const ID *>(object->data));
}

static bool tweak_select_tool(bContext *C)
{
  const char *tool = CTX_wm_area(C)->runtime.tool->idname;
  return STR_ELEM(tool, "builtin.select", "builtin.select_box", "builtin.select_circle",
                  "builtin.select_lasso");
}

static wmOperatorStatus tweak_hold_invoke(bContext *C, wmOperator *, const wmEvent *event)
{
  if (event->type != EVT_ACCENTGRAVEKEY || event->val != KM_PRESS || event->modifier ||
      (!tweak_select_tool(C) && !STR_ELEM(CTX_wm_area(C)->runtime.tool->idname,
                                          "builtin.move", "builtin.rotate", "builtin.scale")))
  {
    return OPERATOR_PASS_THROUGH;
  }
  wmWindow *win = CTX_wm_window(C);
  if (win->runtime->axismeld_tweak_held) {
    return OPERATOR_FINISHED;
  }
  if (event->flag & WM_EVENT_IS_REPEAT) {
    return OPERATOR_PASS_THROUGH;
  }
  Object *active = CTX_data_active_object(C);
  if (active->mode == OB_MODE_EDIT) {
    Base *hit = ED_view3d_give_base_under_cursor(C, event->mval);
    if (hit && hit->object != active) {
      return OPERATOR_PASS_THROUGH;
    }
  }
  win->runtime->axismeld_tweak_held = true;
  WM_event_add_notifier(C, NC_SPACE | ND_SPACE_VIEW3D, nullptr);
  return OPERATOR_FINISHED;
}

static wmOperatorStatus tweak_move_invoke(bContext *C, wmOperator *, const wmEvent *event)
{
  if (event->type != MIDDLEMOUSE || event->val != KM_CLICK_DRAG || event->modifier ||
      !CTX_wm_window(C)->runtime->axismeld_tweak_held || !tweak_select_tool(C))
  {
    return OPERATOR_PASS_THROUGH;
  }
  PointerRNA props = WM_operator_properties_create("TRANSFORM_OT_translate");
  RNA_boolean_set(&props, "release_confirm", true);
  const wmOperatorStatus result = WM_operator_name_call(
      C, "TRANSFORM_OT_translate", wm::OpCallContext::InvokeDefault, &props, event);
  WM_operator_properties_free(&props);
  return (result & (OPERATOR_RUNNING_MODAL | OPERATOR_FINISHED)) ? OPERATOR_FINISHED :
                                                                  OPERATOR_PASS_THROUGH;
}

static void AXISMELD_OT_tweak_hold(wmOperatorType *ot)
{
  ot->name = "Hold Tweak Mode";
  ot->idname = "AXISMELD_OT_tweak_hold";
  ot->description = "Use middle-drag without handles while holding the backtick key";
  ot->poll = tweak_poll;
  ot->invoke = tweak_hold_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

static void AXISMELD_OT_tweak_move(wmOperatorType *ot)
{
  ot->name = "Temporarily Move Selection";
  ot->idname = "AXISMELD_OT_tweak_move";
  ot->description = "Move the current selection without switching away from Select";
  ot->poll = tweak_poll;
  ot->invoke = tweak_move_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

void axismeld_transform_operatortypes()
{
  WM_operatortype_append(AXISMELD_OT_tweak_hold);
  WM_operatortype_append(AXISMELD_OT_tweak_move);
  WM_operatortype_append(AXISMELD_OT_axis_select);
  WM_operatortype_append(AXISMELD_OT_axis_clear);
  WM_operatortype_append(AXISMELD_OT_axis_drag);
}

}  // namespace blender::ed::transform

namespace blender {
int ED_transform_axismeld_pivot_axis(const bContext *C, const bool middle_mouse)
{
  return middle_mouse ? ed::transform::axismeld_gizmo_selected_axis(C) :
                        ed::transform::axismeld_gizmo_highlight_axis(C);
}
}  // namespace blender
