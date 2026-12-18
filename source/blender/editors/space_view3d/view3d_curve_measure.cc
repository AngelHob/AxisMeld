/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <algorithm>
#include <cstring>

#include "MEM_guardedalloc.h"

#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_view3d_types.h"

#include "BLI_math_vector_types.hh"
#include "BLI_rect.hh"
#include "BLI_string_utf8.hh"

#include "BKE_context.hh"
#include "BKE_report.hh"
#include "BKE_screen.hh"
#include "BKE_unit.hh"

#include "BLF_api.hh"
#include "BLT_translation.hh"

#include "ED_screen.hh"
#include "ED_space_api.hh"
#include "ED_transform_snap_object_context.hh"
#include "ED_view3d.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "UI_interface.hh"
#include "UI_resources.hh"

#include "WM_api.hh"
#include "WM_event_types.hh"
#include "WM_types.hh"

#include "view3d_intern.hh"

namespace blender {
namespace {

struct CurveMeasure {
  ARegion *region;
  ARegionType *type;
  void *draw;
  unsigned int scene_uid;
  ViewLayer *layer;
  bool length;
  bool dragging = false;
  bool hit = false;
  float3 position;
  char text[160];
};

static void measure_draw(const bContext *C, ARegion *region, void *arg)
{
  const auto &reading = *static_cast<CurveMeasure *>(arg);
  if (!reading.hit || reading.region != region || CTX_data_view_layer(C) != reading.layer ||
      !CTX_data_scene(C) || CTX_data_scene(C)->id.session_uid != reading.scene_uid)
  {
    return;
  }
  float2 screen;
  if (ED_view3d_project_float_global(
          region, reading.position, screen,
          eV3DProjTest(V3D_PROJ_TEST_CLIP_NEAR | V3D_PROJ_TEST_CLIP_FAR)) != V3D_PROJ_RET_OK)
  {
    return;
  }
  const float scale = UI_SCALE_FAC;
  const float x = std::max(2.0f, std::min(screen.x + 14 * scale, region->winx - 190 * scale));
  const float y = screen.y < region->winy - 35 * scale ? screen.y + 15 * scale :
                                                        screen.y - 22 * scale;
  const int font = BLF_default();
  auto draw = [&](const float offset) {
    BLF_draw_default(screen.x - 4 * scale + offset, screen.y - 4 * scale - offset, 0, "+", 1);
    BLF_draw_default(x + offset, y - offset, 0, reading.text, std::strlen(reading.text));
  };
  BLF_color4f(font, 0, 0, 0, 1);
  draw(scale);
  BLF_color4f(font, 1, 1, 1, 1);
  draw(0);
}

static bool measure_poll(bContext *C)
{
  const View3D *view = CTX_wm_view3d(C);
  const ARegion *region = CTX_wm_region(C);
  return ED_operator_objectmode(C) && view && region && region->regiontype == RGN_TYPE_WINDOW &&
         CTX_wm_region_view3d(C) && !(view->object_type_exclude_viewport & (1 << OB_CURVES_LEGACY));
}

static void measure_update(bContext *C, CurveMeasure &reading, const wmEvent *event)
{
  reading.hit = false;
  ARegion *region = reading.region;
  ED_region_tag_redraw(region);
  if (!BLI_rcti_isect_pt_v(&region->winrct, event->xy)) {
    return;
  }
  const float2 mouse(float(event->mval[0]), float(event->mval[1]));
  double value = 0;
  /* No pointer into an evaluated object survives this input event. */
  ed::transform::SnapObjectContext *snap = ed::transform::snap_object_context_create();
  reading.hit = ed::transform::snap_curve_measure(snap,
                                                 CTX_data_ensure_evaluated_depsgraph(C),
                                                 region,
                                                 CTX_wm_view3d(C),
                                                 mouse,
                                                 14 * UI_SCALE_FAC,
                                                 reading.length,
                                                 reading.position,
                                                 value);
  ed::transform::snap_object_context_destroy(snap);
  if (!reading.hit) {
    return;
  }
  if (!reading.length) {
    BLI_snprintf_utf8(reading.text, sizeof(reading.text), "U = %.8g", value);
    return;
  }
  char distance[100];
  const UnitSettings &unit = CTX_data_scene(C)->unit;
  if (unit.system == USER_UNIT_NONE) {
    BLI_snprintf_utf8(distance, sizeof(distance), "%.6g", value);
  }
  else {
    BKE_unit_value_as_string_scaled(
        distance, sizeof(distance), value, 6, B_UNIT_LENGTH, unit, false, true);
  }
  BLI_snprintf_utf8(reading.text, sizeof(reading.text), "%s ≈ %s", IFACE_("Arc Length"), distance);
}

static void measure_cancel(bContext *C, wmOperator *op)
{
  auto *reading = static_cast<CurveMeasure *>(op->customdata);
  if (reading) {
    ED_region_draw_cb_exit(reading->type, reading->draw);
    if (CTX_wm_region(C) == reading->region) {
      ED_region_tag_redraw(reading->region);
    }
    MEM_delete(reading);
    op->customdata = nullptr;
  }
}

static wmOperatorStatus measure_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  auto *reading = MEM_new<CurveMeasure>(__func__);
  reading->region = CTX_wm_region(C);
  reading->type = reading->region->runtime->type;
  reading->scene_uid = CTX_data_scene(C)->id.session_uid;
  reading->layer = CTX_data_view_layer(C);
  reading->length = RNA_boolean_get(op->ptr, "arc_length");
  reading->draw = ED_region_draw_cb_activate(
      reading->type, measure_draw, reading, REGION_DRAW_POST_PIXEL);
  op->customdata = reading;
  WM_event_add_modal_handler(C, op);
  measure_update(C, *reading, event);
  return OPERATOR_RUNNING_MODAL;
}

static wmOperatorStatus measure_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  auto &reading = *static_cast<CurveMeasure *>(op->customdata);
  if (!measure_poll(C) || reading.region != CTX_wm_region(C) ||
      CTX_data_scene(C)->id.session_uid != reading.scene_uid ||
      reading.layer != CTX_data_view_layer(C) || event->type == WINDEACTIVATE ||
      (event->type == EVT_ESCKEY && event->val == KM_PRESS))
  {
    measure_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  if (event->type == MIDDLEMOUSE || ISMOUSE_WHEEL(event->type) || ISNDOF(event->type) ||
      ELEM(event->type, MOUSEPAN, MOUSEROTATE, MOUSEZOOM, MOUSESMARTZOOM) ||
      ((event->modifier & KM_ALT) && (ISMOUSE_BUTTON(event->type) || ISMOUSE_MOTION(event->type))))
  {
    reading.dragging = reading.hit = false;
    ED_region_tag_redraw(reading.region);
    return OPERATOR_PASS_THROUGH;
  }
  if (ISKEYMODIFIER(event->type)) {
    return OPERATOR_PASS_THROUGH;
  }
  if (event->val == KM_PRESS && (ISKEYBOARD(event->type) || event->type == RIGHTMOUSE)) {
    /* Leave the actual shortcut to the user's keymaps. No scene edit to commit. */
    measure_cancel(C, op);
    return OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH;
  }
  if (event->type == MOUSEMOVE) {
    measure_update(C, reading, event);
  }
  else if (event->type == LEFTMOUSE && event->val == KM_PRESS) {
    measure_update(C, reading, event);
    reading.dragging = reading.hit;
  }
  else if (event->type == LEFTMOUSE && event->val == KM_RELEASE && reading.dragging) {
    measure_update(C, reading, event);
    reading.dragging = false;
    if (reading.hit) {
      BKE_report(op->reports, RPT_INFO, reading.text);
      measure_cancel(C, op);
      return OPERATOR_FINISHED;
    }
  }
  return OPERATOR_RUNNING_MODAL;
}

}  // namespace

void VIEW3D_OT_axismeld_curve_measure(wmOperatorType *ot)
{
  ot->name = "Measure Curve";
  ot->idname = "VIEW3D_OT_axismeld_curve_measure";
  ot->description = "Drag on a curve for a temporary reading and release to report it";
  ot->poll = measure_poll;
  ot->invoke = measure_invoke;
  ot->modal = measure_modal;
  ot->cancel = measure_cancel;
  ot->flag = OPTYPE_INTERNAL;
  RNA_def_boolean(ot->srna, "arc_length", true, "Arc Length", "Read world length from the start instead of U");
}

}  // namespace blender
