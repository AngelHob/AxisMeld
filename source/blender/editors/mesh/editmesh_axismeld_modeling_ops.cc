/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <numbers>

#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_object.hh"
#include "BKE_report.hh"

#include "BLI_math_vector.hh"
#include "BLI_math_vector_c.hh"

#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_windowmanager_types.h"

#include "ED_mesh.hh"
#include "ED_screen.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "WM_api.hh"
#include "WM_types.hh"

#include "bmesh.hh"

#include "editmesh_axismeld_modeling.hh"
#include "mesh_intern.hh"

namespace blender {
namespace {
constexpr float full_turn = 2.0f * std::numbers::pi_v<float>;

static wmOperatorStatus invalid(wmOperator *op, const char *reason)
{
  BKE_report(op->reports, RPT_WARNING, reason);
  return OPERATOR_CANCELLED;
}

template<typename Action>
static wmOperatorStatus edit(bContext *C, wmOperator *op, const char *message, Action action)
{
  Object *ob = CTX_data_edit_object(C);
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  const auto points = axismeld::selected_points(bm);
  Vector<float3> before;
  before.reserve(points.size());
  for (const BMVert *v : points) {
    before.append(float3(v->co));
  }
  bool ok = action(bm);
  for (const BMVert *v : points) {
    ok = ok && is_finite_v3(v->co);
  }
  if (!ok) {
    for (const int i : points.index_range()) {
      copy_v3_v3(points[i]->co, before[i]);
    }
  }
  EDBMUpdate_Params params{};
  params.calc_normals = params.calc_looptris = true;
  EDBM_update(id_cast<Mesh *>(ob->data), &params);
  return ok ? OPERATOR_FINISHED : invalid(op, message);
}

static wmOperatorStatus smooth_exec(bContext *C, wmOperator *op)
{
  return edit(C, op, "Select separate edge chains of at least three vertices", [&](BMesh *bm) {
    return axismeld::edge_smooth(bm,
                                 RNA_int_get(op->ptr, "power"),
                                 RNA_int_get(op->ptr, "repeat"),
                                 RNA_boolean_get(op->ptr, "uniform"));
  });
}

static wmOperatorStatus straighten_exec(bContext *C, wmOperator *op)
{
  axismeld::StraightenOptions o{};
  o.mode = axismeld::StraightenOptions::Mode(RNA_enum_get(op->ptr, "mode"));
  o.endpoints = RNA_boolean_get(op->ptr, "endpoints");
  o.uniform = RNA_boolean_get(op->ptr, "equidistant");
  o.axis = RNA_enum_get(op->ptr, "axis");
  o.align = RNA_enum_get(op->ptr, "alignment");
  RNA_boolean_get_array(op->ptr, "lock", o.lock);
  RNA_float_get_array(op->ptr, "pos1", o.reference[0]);
  RNA_float_get_array(op->ptr, "pos2", o.reference[1]);
  RNA_float_get_array(op->ptr, "pos3", o.reference[2]);
  return edit(
      C,
      op,
      "Check reference points and axes. Endpoints and equal spacing require one open edge chain",
      [&](BMesh *bm) { return axismeld::straighten_vertices(bm, o); });
}

static wmOperatorStatus circle_exec(bContext *C, wmOperator *op)
{
  axismeld::CircleOptions o{};
  o.diameter = RNA_float_get(op->ptr, "diameter");
  o.angle = RNA_float_get(op->ptr, "angle");
  o.rotation = RNA_float_get(op->ptr, "rotation");
  o.regular = RNA_boolean_get(op->ptr, "regular");
  o.planar = RNA_boolean_get(op->ptr, "planar");
  o.priority = RNA_int_get(op->ptr, "priority");
  const int expected_count = RNA_int_get(op->ptr, "priority_count");
  BKE_object_get_mirror_axes(CTX_data_edit_object(C), o.mirror);
  return edit(
      C, op, "Select a non-collinear edge chain containing the priority vertex", [&](BMesh *bm) {
        return (o.priority < 0 || !expected_count || bm->totvert == expected_count) &&
               axismeld::circle_vertices(bm, o);
      });
}

static wmOperatorStatus select_exec(bContext *C, wmOperator *op)
{
  Object *ob = CTX_data_edit_object(C);
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  if (!axismeld::select_loop_ring(bm,
                                  RNA_enum_get(op->ptr, "mode") != 0,
                                  RNA_int_get(op->ptr, "repeat"),
                                  RNA_int_get(op->ptr, "jump"),
                                  RNA_boolean_get(op->ptr, "reverse"),
                                  RNA_int_get(op->ptr, "max_count")))
  {
    return invalid(op, "No further edges. Check Edge Select mode, direction, jump and maximum");
  }
  EDBMUpdate_Params params{};
  EDBM_update(id_cast<Mesh *>(ob->data), &params);
  return OPERATOR_FINISHED;
}

enum Capture { Position, First, Second, Third, Ends, Diameter, Angle, Priority };
static wmOperatorStatus capture_exec(bContext *C, wmOperator *op)
{
  PointerRNA wm = RNA_id_pointer_create(&CTX_wm_manager(C)->id);
  if (!RNA_struct_find_property(&wm, "axismeld_modeling")) {
    return invalid(op, "Modeling settings unavailable");
  }
  PointerRNA state = RNA_pointer_get(&wm, "axismeld_modeling");
  Object *ob = CTX_data_edit_object(C);
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  const auto points = axismeld::selected_points(bm);
  if (points.is_empty()) {
    return invalid(op, "Select vertices to capture");
  }
  const Capture target = Capture(RNA_enum_get(op->ptr, "target"));
  const char *keys[] = {"pos1", "pos2", "pos3"};
  if (target == Position) {
    if (points.size() < 2 || points.size() > 3 ||
        (RNA_enum_get(&state, "mode") == 2 && points.size() != 3))
    {
      return invalid(op, "Select two or three reference vertices in order");
    }
    for (const int i : points.index_range()) {
      RNA_float_set_array(&state, keys[i], points[i]->co);
    }
    RNA_boolean_set(&state, "endpoints", false);
  }
  else if (target == Ends) {
    float3 a, b;
    if (!axismeld::capture_endpoints(bm, a, b)) {
      return invalid(op, "Select one open edge chain");
    }
    RNA_float_set_array(&state, "pos1", a);
    RNA_float_set_array(&state, "pos2", b);
    RNA_boolean_set(&state, "endpoints", false);
  }
  else if (target == Diameter || target == Angle) {
    float diameter = 0, angle = 0;
    if (target == Diameter && points.size() == 2) {
      diameter = len_v3v3(points.first()->co, points.last()->co);
    }
    else if (target == Angle && points.size() == 3) {
      if (equals_v3v3(points[0]->co, points[1]->co) || equals_v3v3(points[2]->co, points[1]->co)) {
        return invalid(op, "Degenerate measurement");
      }
      angle = angle_v3v3v3(points[0]->co, points[1]->co, points[2]->co);
    }
    else if (!axismeld::measure_arc(bm, diameter, angle)) {
      return invalid(op, "Select two vertices for diameter, three for angle, or a circular chain");
    }
    const bool length = target == Diameter;
    const float value = length ? diameter : angle;
    if (!(value > 0)) {
      return invalid(op, "Degenerate measurement");
    }
    RNA_float_set(&state, length ? "diameter" : "angle", value);
    RNA_boolean_set(&state, length ? "use_diameter" : "use_angle", true);
  }
  else {
    if (points.size() != 1) {
      return invalid(op, "Select one vertex");
    }
    if (target == Priority) {
      BM_mesh_elem_index_ensure(bm, BM_VERT);
      RNA_int_set(&state, "priority", BM_elem_index_get(points.first()));
      RNA_int_set(&state, "priority_mesh", id_cast<Mesh *>(ob->data)->id.session_uid);
      RNA_int_set(&state, "priority_count", bm->totvert);
    }
    else {
      RNA_float_set_array(&state, keys[target - First], points.first()->co);
      RNA_boolean_set(&state, "endpoints", false);
    }
  }
  WM_event_add_notifier(C, NC_WINDOW, nullptr);
  return OPERATOR_FINISHED;
}

}  // namespace

void MESH_OT_axismeld_edge_smooth(wmOperatorType *ot)
{
  ot->name = "AriEdgeSmooth";
  ot->idname = "MESH_OT_axismeld_edge_smooth";
  ot->description = "Relax selected edge contours using a variable neighborhood";
  ot->poll = ED_operator_editmesh;
  ot->exec = smooth_exec;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;
  RNA_def_int(ot->srna, "power", 1, 1, 100, "Power", "Neighbor range on either side", 1, 10);
  RNA_def_int(ot->srna, "repeat", 1, 1, 100, "Repeat", "Relaxation passes", 1, 10);
  RNA_def_boolean(ot->srna, "uniform", true, "Uniform", "Use even spacing");
}

void MESH_OT_axismeld_straighten_vertices(wmOperatorType *ot)
{
  static const EnumPropertyItem modes[] = {
      {0, "LINE", 0, "Linear 3D", ""},
      {1, "LINE_2D", 0, "Linear 2D", ""},
      {2, "PLANE", 0, "Flatten", "Plane through three reference points"},
      {0, nullptr}};
  static const EnumPropertyItem axes[] = {
      {0, "X", 0, "X", ""}, {1, "Y", 0, "Y", ""}, {2, "Z", 0, "Z", ""}, {0, nullptr}};
  static const EnumPropertyItem alignment[] = {{0, "FREE", 0, "Free", ""},
                                               {2, "HORIZONTAL", 0, "End Horizontal", ""},
                                               {1, "VERTICAL", 0, "End Vertical", ""},
                                               {0, nullptr}};
  ot->name = "AriStraightVertex";
  ot->idname = "MESH_OT_axismeld_straighten_vertices";
  ot->description = "Align vertices to a line or a three-point plane";
  ot->poll = ED_operator_editmesh;
  ot->exec = straighten_exec;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;
  RNA_def_enum(ot->srna, "mode", modes, 0, "Mode", "");
  RNA_def_enum(ot->srna, "axis", axes, 2, "Fixed Axis", "Keep this coordinate in 2D mode");
  RNA_def_enum(
      ot->srna, "alignment", alignment, 0, "Alignment", "2D direction through the first point");
  RNA_def_boolean(ot->srna, "endpoints", true, "Both Ends", "Use endpoints of selected chain");
  RNA_def_boolean(ot->srna,
                  "equidistant",
                  false,
                  "Equidistant",
                  "Distribute selected chain between endpoints");
  RNA_def_boolean_array(ot->srna, "lock", 3, nullptr, "Fix Axis", "Keep local coordinates");
  static const float b[3] = {1, 0, 0}, c[3] = {0, 1, 0};
  RNA_def_float_vector_xyz(
      ot->srna, "pos1", 3, nullptr, -FLT_MAX, FLT_MAX, "Pos1", "First point", -100, 100);
  RNA_def_float_vector_xyz(
      ot->srna, "pos2", 3, b, -FLT_MAX, FLT_MAX, "Pos2", "Second point", -100, 100);
  RNA_def_float_vector_xyz(
      ot->srna, "pos3", 3, c, -FLT_MAX, FLT_MAX, "Pos3", "Third point", -100, 100);
}

void MESH_OT_axismeld_circle_vertices(wmOperatorType *ot)
{
  ot->name = "AriCircleVertex";
  ot->idname = "MESH_OT_axismeld_circle_vertices";
  ot->description = "Fit selected vertices to a circle or arc";
  ot->poll = ED_operator_editmesh;
  ot->exec = circle_exec;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;
  RNA_def_float(
      ot->srna, "diameter", 0, 0, FLT_MAX, "Diameter", "Zero fits the selection", 0, 100);
  RNA_def_property_subtype(
      RNA_def_float(
          ot->srna, "angle", 0, 0, full_turn, "Angle", "Zero fits the selected arc", 0, full_turn),
      PROP_ANGLE);
  RNA_def_property_subtype(RNA_def_float(ot->srna,
                                         "rotation",
                                         0,
                                         -full_turn,
                                         full_turn,
                                         "Rotation",
                                         "Rotate fitted circle",
                                         -full_turn,
                                         full_turn),
                           PROP_ANGLE);
  RNA_def_int(ot->srna,
              "priority",
              -1,
              -1,
              INT_MAX,
              "Priority",
              "Fixed vertex index, -1 disables",
              -1,
              100);
  RNA_def_property_flag(RNA_def_int(ot->srna,
                                    "priority_count",
                                    0,
                                    0,
                                    INT_MAX,
                                    "Captured vertex count",
                                    "Validate a captured priority after topology changes",
                                    0,
                                    INT_MAX),
                        PROP_HIDDEN);
  RNA_def_boolean(ot->srna, "regular", true, "Regular", "Use equal angular intervals");
  RNA_def_boolean(ot->srna, "planar", true, "Planarization", "Flatten onto the fitting plane");
}

void MESH_OT_axismeld_select_loop_ring(wmOperatorType *ot)
{
  static const EnumPropertyItem modes[] = {
      {0, "LOOP", 0, "Edge Loop", ""}, {1, "RING", 0, "Edge Ring", ""}, {0, nullptr}};
  ot->name = "AriSelectLoopRing";
  ot->idname = "MESH_OT_axismeld_select_loop_ring";
  ot->description = "Extend the selected edges along a loop or ring";
  ot->poll = ED_operator_editmesh;
  ot->exec = select_exec;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;
  RNA_def_enum(ot->srna, "mode", modes, 0, "Mode", "");
  RNA_def_int(ot->srna, "repeat", 1, 1, 100000, "Repeat", "Edges to add per seed", 1, 100);
  RNA_def_int(ot->srna, "jump", 0, 0, 100000, "Jump", "Edges skipped between steps", 0, 10);
  RNA_def_boolean(ot->srna, "reverse", false, "Reversal", "Walk in the opposite direction");
  RNA_def_int(
      ot->srna, "max_count", 500, 1, INT_MAX, "Max", "Maximum total selected edges", 1, 500);
}

void MESH_OT_axismeld_modeling_capture(wmOperatorType *ot)
{
  static const EnumPropertyItem items[] = {{Position, "POSITION", 0, "Get Source Position", ""},
                                           {First, "POS1", 0, "Pos1", ""},
                                           {Second, "POS2", 0, "Pos2", ""},
                                           {Third, "POS3", 0, "Pos3", ""},
                                           {Ends, "ENDS", 0, "Both Ends", ""},
                                           {Diameter, "DIAMETER", 0, "Diameter", ""},
                                           {Angle, "ANGLE", 0, "Angle", ""},
                                           {Priority, "PRIORITY", 0, "Priority", ""},
                                           {0, nullptr}};
  ot->name = "Capture Modeling Reference";
  ot->idname = "MESH_OT_axismeld_modeling_capture";
  ot->description = "Capture local reference values for the Modeling Toolkit";
  ot->poll = ED_operator_editmesh;
  ot->exec = capture_exec;
  RNA_def_enum(ot->srna, "target", items, Position, "Target", "");
}

}  // namespace blender
