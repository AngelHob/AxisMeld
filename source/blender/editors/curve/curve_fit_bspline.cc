/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edcurve
 */

#include <algorithm>
#include <cmath>

#include "eigen_capi.h"

#include "MEM_guardedalloc.h"

#include "DNA_collection_types.h"
#include "DNA_curve_types.h"
#include "DNA_curves_types.h"
#include "DNA_layer_types.h"
#include "DNA_material_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_view3d_types.h"

#include "BLI_array.hh"
#include "BLI_math_vector.hh"

/* The vector distance overload must be visible when the template is defined. */
#include "BLI_length_parameterize.hh"
#include "BLI_vector.hh"
#include "BLI_listbase.hh"
#include "BLI_math_vector_c.hh"

#include "BKE_attribute.hh"
#include "BKE_collection.hh"
#include "BKE_context.hh"
#include "BKE_curve.hh"
#include "BKE_curves.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_main.hh"
#include "BKE_material.hh"
#include "BKE_object.hh"
#include "BKE_report.hh"

#include "DEG_depsgraph.hh"

#include "GEO_fit_curves.hh"
#include "GEO_set_curve_type.hh"

#include "ED_object.hh"
#include "ED_screen.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"
#include "WM_api.hh"
#include "WM_types.hh"

#include "curve_intern.hh"

namespace blender {

static bool fit_bspline_poll(bContext *C)
{
  Object *ob = CTX_data_active_object(C);
  if (!ob || ob->type != OB_CURVES_LEGACY || !ED_operator_objectmode(C)) {
    return false;
  }
  const View3D *view = CTX_wm_view3d(C);
  Scene *scene = CTX_data_scene(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  Main *bmain = CTX_data_main(C);
  if ((view && (view->localvd || (view->flag & V3D_LOCAL_COLLECTIONS) ||
                ((view->object_type_exclude_viewport | view->object_type_exclude_select) &
                 (1 << OB_CURVES_LEGACY)))) ||
      !scene || !layer || !bmain || !BKE_id_is_editable(bmain, &scene->id) ||
      !BKE_view_layer_synced_ensure(*bmain, scene, layer))
  {
    return false;
  }
  LayerCollection *lc = BKE_layer_collection_get_active(layer);
  if (!lc || !lc->collection || lc != CTX_data_layer_collection(C) ||
      lc->collection != CTX_data_collection(C) || ID_IS_OVERRIDE_LIBRARY(lc->collection) ||
      !BKE_collection_is_content_editable(lc->collection) ||
      (lc->collection != scene->master_collection &&
       !(lc->runtime_flag & LAYER_COLLECTION_VISIBLE_VIEW_LAYER)) ||
      (lc->collection->flag & (COLLECTION_HIDE_SELECT | COLLECTION_HIDE_VIEWPORT)))
  {
    return false;
  }
  Vector<PointerRNA> selected;
  CTX_data_selected_objects(C, &selected);
  return selected.size() == 1 && selected.first().data == ob;
}

static bool fit_bspline_input(const Object &ob, const Curve &cu, const bool rebuild = false)
{
  if (ID_IS_LINKED(&ob) || ID_IS_LINKED(&cu) || ID_IS_OVERRIDE_LIBRARY(&ob) ||
      ID_IS_OVERRIDE_LIBRARY(&cu) || ob.parent || ob.adt || !ob.modifiers.is_empty() ||
      !ob.constraints.is_empty() || cu.adt || cu.key || cu.editnurb || cu.bevobj || cu.taperobj ||
      cu.bevel_radius != 0 || cu.extrude != 0 || cu.offset != 1.0f || cu.bevfac1 != 0 ||
      cu.bevfac2 != 1 || (cu.flag & CU_PATH) || !cu.nurb.is_single())
  {
    return false;
  }

  float matrix[4][4];
  BKE_object_to_mat4(&ob, matrix);
  for (const auto &row : matrix) {
    if (!is_finite_v4(row)) {
      return false;
    }
  }

  const Nurb &nu = *cu.nurb.first();
  if ((nu.type == CU_BEZIER ? (!rebuild || !nu.bezt) : (!ELEM(nu.type, CU_POLY, CU_NURBS) || !nu.bp)) ||
      nu.hide || nu.pntsv != 1 || nu.pntsu < (rebuild ? 2 : 3) || nu.pntsu > 512 || (nu.flagu & CU_NURB_CYCLIC) ||
      ob.totcol != cu.totcol || cu.totcol < 0 || cu.totcol > MAXMAT || nu.mat_nr < 0 ||
      (cu.totcol ? (!cu.mat || !ob.matbits || !ob.mat || nu.mat_nr >= cu.totcol) :
                   nu.mat_nr != 0))
  {
    return false;
  }
  if (rebuild) {
    return !(ob.transflag & OB_DUPLI);
  }
  const BPoint &first = nu.bp[0];
  if (nu.type == CU_NURBS) {
    /* Only uniform, degree-one splines are treated as a linear control polygon. */
    if (nu.orderu != 2 || !nu.knotsu || (nu.flagu & CU_NURB_BEZIER) ||
        !BKE_nurb_check_valid_u(&nu) || !std::isfinite(first.vec[3]) || first.vec[3] <= 0)
    {
      return false;
    }
    const float step = nu.knotsu[2] - nu.knotsu[1];
    if (!std::isfinite(step) || step <= 0) {
      return false;
    }
    for (int i = 1; i < nu.pntsu; i++) {
      if (nu.knotsu[i + 1] - nu.knotsu[i] != step || nu.bp[i].vec[3] != first.vec[3]) {
        return false;
      }
    }
  }
  if (!std::isfinite(first.radius) || !std::isfinite(first.weight) || !std::isfinite(first.tilt)) {
    return false;
  }
  for (const int i : IndexRange(nu.pntsu)) {
    const BPoint &bp = nu.bp[i];
    const float *prev = nu.bp[i == 0 ? nu.pntsu - 1 : i - 1].vec;
    const float d2 = len_squared_v3v3(bp.vec, prev);
    if (bp.hide || !is_finite_v3(bp.vec) || !std::isfinite(d2) || d2 == 0 ||
        bp.radius != first.radius || bp.tilt != first.tilt || bp.weight != first.weight)
    {
      return false;
    }
  }
  return true;
}

static Nurb *fit_bspline_build(const Nurb &src, const float tolerance)
{
  bke::CurvesGeometry poly(src.pntsu, 1);
  poly.fill_curve_types(CURVE_TYPE_POLY);
  poly.offsets_for_write()[0] = 0;
  poly.offsets_for_write()[1] = src.pntsu;
  MutableSpan<float3> positions = poly.positions_for_write();
  for (const int i : positions.index_range()) {
    positions[i] = float3(src.bp[i].vec);
  }
  const IndexMask selection = IndexRange::from_single(0);
  const bke::CurvesGeometry fit = geometry::fit_poly_to_bezier_curves(
      poly,
      selection,
      VArray<float>::from_single(tolerance, 1),
      VArray<bool>::from_single(false, src.pntsu),
      geometry::FitMethod::Refit,
      {});
  if (fit.curves_num() != 1 || fit.points_num() < 2 || fit.curve_types()[0] != CURVE_TYPE_BEZIER) {
    return nullptr;
  }
  const bke::CurvesGeometry nurbs = geometry::convert_curves(
      fit, selection, CURVE_TYPE_NURBS, {}, {});
  if (nurbs.curves_num() != 1 || nurbs.points_num() != fit.points_num() * 3 ||
      nurbs.curve_types()[0] != CURVE_TYPE_NURBS || nurbs.cyclic()[0] ||
      nurbs.nurbs_orders()[0] != 4 || nurbs.nurbs_knots_modes()[0] != NURBS_KNOT_MODE_BEZIER)
  {
    return nullptr;
  }

  /* Each anchor is stored as (left, center, right). Clamp the open spline by dropping
   * the two unused outside handles. The remaining 3 * spans + 1 CVs stay in source order. */
  const Span<float3> cvs = nurbs.positions().slice(1, nurbs.points_num() - 2);
  if (cvs.first() != positions.first() || cvs.last() != positions.last()) {
    return nullptr;
  }
  for (const float3 &cv : cvs) {
    if (!is_finite_v3(cv)) {
      return nullptr;
    }
  }
  Nurb *out = MEM_new<Nurb>(__func__);
  out->type = CU_NURBS;
  out->orderu = 4;
  out->orderv = 1;
  out->pntsv = 1;
  out->flagu = CU_NURB_ENDPOINT | CU_NURB_BEZIER;
  out->pntsu = int(cvs.size());
  out->resolu = 12;
  out->resolv = 1;
  out->flag = src.flag;
  out->mat_nr = src.mat_nr;
  out->bp = MEM_new_array_zeroed<BPoint>(out->pntsu, __func__);
  for (const int i : cvs.index_range()) {
    BPoint &bp = out->bp[i];
    copy_v3_v3(bp.vec, cvs[i]);
    bp.vec[3] = src.type == CU_NURBS ? src.bp[0].vec[3] : 1.0f;
    bp.radius = src.bp[0].radius;
    bp.tilt = src.bp[0].tilt;
    bp.weight = src.bp[0].weight;
  }
  BKE_nurb_knot_calc_u(out);
  if (!out->knotsu || !BKE_nurb_check_valid_u(out)) {
    BKE_nurb_free(out);
    return nullptr;
  }
  Array<float3> samples(SEGMENTSU(out), float3(0.0f));
  BKE_nurb_makeCurve(out, samples[0], nullptr, nullptr, nullptr, 1, sizeof(float3));
  for (const float3 &point : samples) {
    if (!is_finite_v3(point)) {
      BKE_nurb_free(out);
      return nullptr;
    }
  }
  return out;
}

static bool rebuild_samples(const Nurb &nu, Vector<float3> &path, BPoint &style)
{
  constexpr int steps = 32;
  if (nu.type == CU_BEZIER) {
    const BezTriple &first = nu.bezt[0];
    style.radius = first.radius;
    style.weight = first.weight;
    style.tilt = first.tilt;
    for (const int i : IndexRange(nu.pntsu)) {
      const BezTriple &p = nu.bezt[i];
      if (p.hide || p.radius != first.radius || p.weight != first.weight || p.tilt != first.tilt ||
          !is_finite_v3(p.vec[0]) || !is_finite_v3(p.vec[1]) || !is_finite_v3(p.vec[2]))
      {
        return false;
      }
    }
    path.resize(BKE_curve_calc_coords_axis_len(nu.pntsu, steps, false, false));
    for (const int axis : IndexRange(3)) {
      BKE_curve_calc_coords_axis(
          nu.bezt, nu.pntsu, steps, false, false, axis, sizeof(float3), &path[0][axis]);
    }
  }
  else {
    style = nu.bp[0];
    for (const int i : IndexRange(nu.pntsu)) {
      const BPoint &p = nu.bp[i];
      if (p.hide || !is_finite_v3(p.vec) || p.radius != style.radius ||
          p.weight != style.weight || p.tilt != style.tilt)
      {
        return false;
      }
      if (nu.type == CU_POLY) {
        path.append(float3(p.vec));
      }
      else if (!std::isfinite(p.vec[3]) || p.vec[3] <= 0.0f) {
        return false;
      }
    }
    if (nu.type == CU_NURBS) {
      if (!nu.knotsu || nu.orderu < 2 || nu.orderu > 6 || nu.orderu > nu.pntsu ||
          !BKE_nurb_check_valid_u(&nu))
      {
        return false;
      }
      const Span<float> knots(nu.knotsu, KNOTSU(&nu));
      for (const int i : knots.index_range()) {
        if (!std::isfinite(knots[i]) || (i && knots[i] < knots[i - 1]) ||
            (i >= nu.orderu && knots[i] == knots[i - nu.orderu]))
        {
          return false;
        }
      }
      const int degree = nu.orderu - 1;
      for (int k = degree; k < nu.pntsu; k++) {
        if (knots[k] == knots[k + 1]) {
          continue;
        }
        for (int i = path.is_empty() ? 0 : 1; i <= steps; i++) {
          const float u = math::interpolate(knots[k], knots[k + 1], float(i) / steps);
          float weights[6];
          int start;
          bke::curves::nurbs::calculate_basis_for_point(
              knots, degree, u, k, MutableSpan<float>(weights, nu.orderu), start);
          double3 position(0.0);
          double total = 0.0;
          for (int j = 0; j < nu.orderu; j++) {
            const BPoint &p = nu.bp[start + j];
            const double w = double(p.vec[3]) * weights[j];
            position += double3(float3(p.vec)) * w;
            total += w;
          }
          if (!(total > 0.0)) {
            return false;
          }
          path.append(float3(position / total));
        }
      }
    }
  }
  return path.size() >= 2 && std::isfinite(style.radius) && std::isfinite(style.tilt) &&
         std::isfinite(style.weight);
}

static Nurb *rebuild_uniform(const Nurb &src, const int spans, const int degree, float &error)
{
  Vector<float3> path;
  BPoint style{};
  if (!rebuild_samples(src, path, style)) {
    return nullptr;
  }
  Array<float> lengths(path.size() - 1);
  length_parameterize::accumulate_lengths<float3>(path, false, lengths);
  float previous = 0;
  for (const float length : lengths) {
    if (!std::isfinite(length) || length <= previous) {
      return nullptr;
    }
    previous = length;
  }
  const float total = lengths.last();
  if (math::distance(path.first(), path.last()) <= total * 1e-6f) {
    return nullptr;
  }
  const int count = spans + degree;
  const int rows = std::max({128, spans * 16, int(path.size()) - 1}) + 1;
  Array<int> indices(rows);
  Array<float> factors(rows);
  Array<float3> samples(rows);
  length_parameterize::sample_uniform(lengths, true, indices, factors);
  length_parameterize::interpolate<float3>(path, indices, factors, samples);
  samples.first() = path.first();
  samples.last() = path.last();

  Nurb *out = MEM_new<Nurb>(__func__);
  out->type = CU_NURBS;
  out->orderu = degree + 1;
  out->orderv = 1;
  out->pntsv = 1;
  out->pntsu = count;
  out->flagu = CU_NURB_ENDPOINT;
  out->resolu = 12;
  out->resolv = 1;
  out->flag = src.flag;
  out->mat_nr = src.mat_nr;
  out->bp = MEM_new_array_zeroed<BPoint>(count, __func__);
  BKE_nurb_knot_calc_u(out);
  if (!out->knotsu || !BKE_nurb_check_valid_u(out)) {
    BKE_nurb_free(out);
    return nullptr;
  }
  const Span<float> knots(out->knotsu, KNOTSU(out));
  for (int k = degree; k < count; k++) {
    if (!(knots[k + 1] > knots[k])) {
      BKE_nurb_free(out);
      return nullptr;
    }
  }
  auto basis = [&](const int i, MutableSpan<float> weights) {
    const float step = float(i) * spans / float(rows - 1);
    const int span = std::min(int(step), spans - 1);
    const float u = math::interpolate(knots[degree + span], knots[degree + span + 1], step - span);
    int start;
    bke::curves::nurbs::calculate_basis_for_point(knots, degree, u, degree + span, weights, start);
    return start;
  };
  Array<float3> controls(count);
  controls.first() = path.first();
  controls.last() = path.last();
  if (count > 2) {
    /* Solve only for the free interior controls, centered on the first endpoint. */
    LinearSolver *solver = EIG_linear_least_squares_solver_new(rows - 2, count - 2, 3);
    for (int i = 1; i < rows - 1; i++) {
      float w[4];
      const int first = basis(i, MutableSpan<float>(w, degree + 1));
      double3 rhs = double3(samples[i]) - double3(path.first());
      for (int j = 0; j <= degree; j++) {
        const int col = first + j;
        if (col == count - 1) {
          rhs -= (double3(path.last()) - double3(path.first())) * double(w[j]);
        }
        else if (col != 0) {
          EIG_linear_solver_matrix_add(solver, i - 1, col - 1, w[j]);
        }
      }
      for (const int a : IndexRange(3)) {
        EIG_linear_solver_right_hand_side_add(solver, a, i - 1, rhs[a]);
      }
    }
    const bool solved = EIG_linear_solver_solve(solver);
    if (solved) {
      for (int i = 1; i < count - 1; i++) {
        for (const int a : IndexRange(3)) {
          controls[i][a] = float(EIG_linear_solver_variable_get(solver, a, i - 1) + path.first()[a]);
        }
      }
    }
    EIG_linear_solver_delete(solver);
    if (!solved) {
      BKE_nurb_free(out);
      return nullptr;
    }
  }
  for (const int i : controls.index_range()) {
    if (!is_finite_v3(controls[i]) || (i && controls[i] == controls[i - 1])) {
      BKE_nurb_free(out);
      return nullptr;
    }
    BPoint &bp = out->bp[i];
    copy_v3_v3(bp.vec, controls[i]);
    bp.vec[3] = 1.0f;
    bp.tilt = style.tilt;
    bp.radius = style.radius;
    bp.weight = style.weight;
  }
  error = 0;
  for (const int i : samples.index_range()) {
    float w[4];
    const int first = basis(i, MutableSpan<float>(w, degree + 1));
    float3 position(0.0f);
    for (int j = 0; j <= degree; j++) {
      position += controls[first + j] * w[j];
    }
    const float deviation = math::distance(position, samples[i]);
    if (!std::isfinite(deviation)) {
      BKE_nurb_free(out);
      return nullptr;
    }
    error = std::max(error, deviation);
  }
  return out;
}

static wmOperatorStatus fitted_curve_exec(bContext *C, wmOperator *op, const bool rebuild)
{
  const Object *source = CTX_data_active_object(C);
  const Curve *cu = id_cast<Curve *>(source->data);
  const float tolerance = rebuild ? 0.0f : RNA_float_get(op->ptr, "tolerance");
  if ((!rebuild && (!std::isfinite(tolerance) || tolerance <= 0)) ||
      !fit_bspline_input(*source, *cu, rebuild))
  {
    BKE_report(op->reports,
               RPT_WARNING,
               rebuild ? "Select one static open Poly, Bezier or NURBS curve" :
                         "Select one static open Poly or uniform linear NURBS curve");
    return OPERATOR_CANCELLED;
  }
  for (Scene &other : CTX_data_main(C)->scenes) {
    if (&other != CTX_data_scene(C) &&
        BKE_collection_from_session_uid(&other, CTX_data_collection(C)->id.session_uid))
    {
      BKE_report(op->reports, RPT_WARNING, "The active collection is shared by multiple scenes");
      return OPERATOR_CANCELLED;
    }
  }
  Nurb *spline = nullptr;
  if (rebuild) {
    const int spans = RNA_int_get(op->ptr, "spans");
    const int degree = RNA_int_get(op->ptr, "degree");
    if (spans < 1 || spans > 64 || !ELEM(degree, 1, 3)) {
      return OPERATOR_CANCELLED;
    }
    float error = 0;
    spline = rebuild_uniform(*cu->nurb.first(), spans, degree, error);
    if (!spline) {
      BKE_report(op->reports, RPT_WARNING, "Cannot rebuild this curve with the requested spans");
      return OPERATOR_CANCELLED;
    }
    BKE_reportf(op->reports, RPT_INFO, "Maximum sampled deviation (local): %.6g", double(error));
  }
  else {
    spline = fit_bspline_build(*cu->nurb.first(), tolerance);
  }
  if (!spline) {
    BKE_report(op->reports, RPT_WARNING, "Could not fit a valid cubic NURBS curve");
    return OPERATOR_CANCELLED;
  }

  Main *bmain = CTX_data_main(C);
  Object *result = ed::object::add_type(
      C, OB_CURVES_LEGACY, rebuild ? "Rebuilt Curve" : "Fit B-Spline", source->loc, nullptr, false, 0);
  result->rotmode = source->rotmode;
  BKE_object_tfm_copy(result, source);
  Curve *data = id_cast<Curve *>(result->data);
  data->flag = (data->flag & ~CU_3D) | (cu->flag & CU_3D);
  BLI_addtail(&data->nurb, spline);
  for (int i = 0; i < cu->totcol; i++) {
    BKE_object_material_assign_single_obdata(bmain, result, cu->mat[i], i + 1);
    if (source->matbits[i]) {
      BKE_object_material_assign(bmain, result, source->mat[i], i + 1, BKE_MAT_ASSIGN_OBJECT);
    }
  }
  result->actcol = source->actcol;
  DEG_id_tag_update(&data->id, ID_RECALC_GEOMETRY);
  DEG_id_tag_update(&result->id, ID_RECALC_TRANSFORM | ID_RECALC_GEOMETRY);
  WM_event_add_notifier(C, NC_GEOM | ND_DATA, data);
  return OPERATOR_FINISHED;
}

static wmOperatorStatus fit_bspline_exec(bContext *C, wmOperator *op)
{
  return fitted_curve_exec(C, op, false);
}

static wmOperatorStatus rebuild_curve_exec(bContext *C, wmOperator *op)
{
  return fitted_curve_exec(C, op, true);
}

void CURVE_OT_axismeld_rebuild(wmOperatorType *ot)
{
  ot->name = "Rebuild Curve";
  ot->idname = "CURVE_OT_axismeld_rebuild";
  ot->description = "Rebuild a static open curve as a separate uniform NURBS spline";
  ot->poll = fit_bspline_poll;
  ot->exec = rebuild_curve_exec;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;
  RNA_def_int(ot->srna, "spans", 4, 1, 64, "Spans", "Number of uniform knot spans", 1, 64);
  RNA_def_int(ot->srna, "degree", 3, 1, 3, "Degree", "Linear (1) or cubic (3)", 1, 3);
}

void CURVE_OT_axismeld_fit_bspline(wmOperatorType *ot)
{
  ot->name = "Fit B-Spline";
  ot->idname = "CURVE_OT_axismeld_fit_bspline";
  ot->description = "Fit a new cubic NURBS curve to one open linear spline";
  ot->poll = fit_bspline_poll;
  ot->exec = fit_bspline_exec;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;

  RNA_def_float(ot->srna,
                "tolerance",
                0.01f,
                1.0e-6f,
                1.0e6f,
                "Tolerance",
                "Fitting tolerance in object-local coordinates",
                0.0001f,
                1.0f);
}

}  // namespace blender
