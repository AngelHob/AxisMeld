/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edcurve
 */

#include <algorithm>
#include <cfloat>
#include <cmath>

#include "eigen_capi.h"

#include "MEM_guardedalloc.h"

#include "DNA_collection_types.h"
#include "DNA_curve_types.h"
#include "DNA_curves_types.h"
#include "DNA_layer_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_view3d_types.h"

#include "BLI_array.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector.hh"
#include "BLI_vector.hh"
#include "BLI_listbase.hh"
#include "BLI_math_vector_c.hh"

#include "BKE_collection.hh"
#include "BKE_context.hh"
#include "BKE_curve.hh"
#include "BKE_curves.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_main.hh"
#include "BKE_object.hh"
#include "BKE_report.hh"

#include "DEG_depsgraph.hh"


#include "ED_object.hh"
#include "ED_screen.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"
#include "WM_api.hh"
#include "WM_types.hh"

#include "curve_intern.hh"

namespace blender {

static bool surface_copy_poll(bContext *C)
{
  Object *ob = CTX_data_active_object(C);
  if (!ob || ob->type != OB_SURF || !ED_operator_objectmode(C)) {
    return false;
  }
  const View3D *view = CTX_wm_view3d(C);
  Scene *scene = CTX_data_scene(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  Main *bmain = CTX_data_main(C);
  if ((view && (view->localvd || (view->flag & V3D_LOCAL_COLLECTIONS) ||
                ((view->object_type_exclude_viewport | view->object_type_exclude_select) &
                 (1 << OB_SURF)))) ||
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


namespace surface_copy {

struct Axis {
  Span<float> knots;
  int count, degree;

  Axis(const Nurb &nu, const bool v)
      : knots(v ? nu.knotsv : nu.knotsu, v ? KNOTSV(&nu) : KNOTSU(&nu)),
        count(v ? nu.pntsv : nu.pntsu),
        degree((v ? nu.orderv : nu.orderu) - 1)
  {
  }

  bool valid() const
  {
    for (int i = 0; i < knots.size(); i++) {
      if (!std::isfinite(knots[i]) || (i && knots[i] < knots[i - 1]) ||
          (i > degree && i <= count && knots[i] <= knots[i - 1]))
      {
        return false;
      }
    }
    return true;
  }

  float greville(const int i) const
  {
    float sum = 0.0f;
    for (int j = 1; j <= degree; j++) {
      sum += knots[i + j];
    }
    return (sum / degree - knots[degree]) / (knots[count] - knots[degree]);
  }

  int basis(const float t, float *weights) const
  {
    const float u = math::interpolate(knots[degree], knots[count], t);
    int k = degree, start;
    while (k < count - 1 && u >= knots[k + 1]) {
      k++;
    }
    bke::curves::nurbs::calculate_basis_for_point(
        knots, degree, u, k, MutableSpan<float>(weights, degree + 1), start);
    return start;
  }
};

static bool valid(const Nurb &nu)
{
  if (nu.type != CU_NURBS || !nu.bp || nu.hide || !nu.knotsu || !nu.knotsv ||
      nu.pntsu < 2 || nu.pntsv < 2 || nu.pntsu > 66 || nu.pntsv > 66 ||
      nu.orderu < 2 || nu.orderu > 6 || nu.orderv < 2 || nu.orderv > 6 ||
      ((nu.flagu | nu.flagv) & (CU_NURB_CYCLIC | CU_NURB_BEZIER)) ||
      !BKE_nurb_check_valid_uv(&nu) || !Axis(nu, false).valid() || !Axis(nu, true).valid())
  {
    return false;
  }
  bool has_area = false;
  for (int i = 0; i < nu.pntsu * nu.pntsv; i++) {
    const BPoint &p = nu.bp[i];
    if (p.hide || !is_finite_v4(p.vec) || p.vec[3] < 1e-6f || p.vec[3] > 1e6f) {
      return false;
    }
    if (i >= nu.pntsu && i % nu.pntsu != 0) {
      const double3 a = double3(float3(p.vec));
      const double3 b = double3(float3(nu.bp[i - 1].vec));
      const double3 c = double3(float3(nu.bp[i - nu.pntsu].vec));
      has_area |= math::length_squared(math::cross(a - b, a - c)) > 0;
    }
  }
  return has_area;
}

static Nurb *make_patch(const Nurb &src, int u, int v, int du, int dv)
{
  Nurb *out = MEM_new<Nurb>(__func__);
  out->type = CU_NURBS;
  out->pntsu = u;
  out->pntsv = v;
  out->orderu = du + 1;
  out->orderv = dv + 1;
  out->flagu = out->flagv = CU_NURB_ENDPOINT;
  out->resolu = out->resolv = 5;
  out->flag = src.flag;
  out->bp = MEM_new_array_zeroed<BPoint>(u * v, __func__);
  BKE_nurb_knot_calc_u(out);
  BKE_nurb_knot_calc_v(out);
  return out;
}

static double3 sample(const Nurb &nu, const float u, const float v)
{
  float wu[6], wv[6];
  const int x = Axis(nu, false).basis(u, wu);
  const int y = Axis(nu, true).basis(v, wv);
  double3 sum(0.0);
  double total = 0.0;
  for (int j = 0; j < nu.orderv; j++) {
    for (int i = 0; i < nu.orderu; i++) {
      const BPoint &p = nu.bp[(y + j) * nu.pntsu + x + i];
      const double w = double(wu[i]) * wv[j] * p.vec[3];
      sum += double3(float3(p.vec)) * w;
      total += w;
    }
  }
  return sum / total;
}

static Nurb *fit(const Nurb &src, int su, int sv, int du, int dv, double &error)
{
  Nurb *out = make_patch(src, su + du, sv + dv, du, dv);
  const Axis u(*out, false), v(*out, true);
  const int n = u.count * v.count;
  LinearSolver *solver = EIG_linear_solver_new(n, n, 3);
  const double3 origin = sample(src, 0, 0);
  for (int row = 0; row < n; row++) {
    const float tu = u.greville(row % u.count), tv = v.greville(row / u.count);
    float wu[6], wv[6];
    const int x = u.basis(tu, wu), y = v.basis(tv, wv);
    for (int j = 0; j <= dv; j++) {
      for (int i = 0; i <= du; i++) {
        EIG_linear_solver_matrix_add(solver, row, (y + j) * u.count + x + i, double(wu[i]) * wv[j]);
      }
    }
    const double3 rhs = sample(src, tu, tv) - origin;
    for (int a = 0; a < 3; a++) {
      EIG_linear_solver_right_hand_side_add(solver, a, row, rhs[a]);
    }
  }
  const bool solved = EIG_linear_solver_solve(solver);
  if (solved) {
    for (int i = 0; i < n; i++) {
      BPoint &p = out->bp[i];
      for (int a = 0; a < 3; a++) {
        p.vec[a] = float(EIG_linear_solver_variable_get(solver, a, i) + origin[a]);
      }
      p.vec[3] = p.radius = 1.0f;
    }
  }
  EIG_linear_solver_delete(solver);
  if (!solved || !valid(*out)) {
    BKE_nurb_free(out);
    return nullptr;
  }
  error = 0;
  for (int j = 0; j <= 2 * v.count; j++) {
    for (int i = 0; i <= 2 * u.count; i++) {
      const float a = float(i) / (2 * u.count), b = float(j) / (2 * v.count);
      const double diff = math::distance(sample(src, a, b), sample(*out, a, b));
      if (!std::isfinite(diff)) {
        BKE_nurb_free(out);
        return nullptr;
      }
      error = std::max(error, diff);
    }
  }
  return out;
}


// Collapse the axial basis in homogeneous coordinates, retaining the transverse weights.
static BPoint boundary(const Nurb &src, bool v, int lane, float t)
{
  const Axis axis(src, v);
  float weights[6];
  const int first = axis.basis(t, weights);
  double3 sum(0.0);
  double total = 0;
  for (int k = 0; k <= axis.degree; k++) {
    const BPoint &p = src.bp[v ? (first + k) * src.pntsu + lane : lane * src.pntsu + first + k];
    const double w = double(weights[k]) * p.vec[3];
    sum += double3(float3(p.vec)) * w;
    total += w;
  }
  BPoint edge{};
  copy_v3_v3(edge.vec, float3(sum / total));
  edge.vec[3] = float(total);
  edge.radius = 1.0f;
  return edge;
}

static Nurb *extend(const Nurb &src, bool v, bool start, bool end, float distance)
{
  const Axis axis(src, v), across(src, !v);
  const bool strip = axis.degree > 1;
  const int length = strip ? 2 : axis.count + int(start) + int(end);
  Nurb *out = v ? make_patch(src, across.count, length, across.degree, 1) :
                  make_patch(src, length, across.count, 1, across.degree);
  if (v) {
    out->flagu = src.flagu;
    std::copy_n(src.knotsu, KNOTSU(&src), out->knotsu);
  }
  else {
    out->flagv = src.flagv;
    std::copy_n(src.knotsv, KNOTSV(&src), out->knotsv);
  }
  const bool clamped = (v ? src.flagv : src.flagu) & CU_NURB_ENDPOINT;
  for (int lane = 0; lane < across.count; lane++) {
    auto at = [&](int i) -> BPoint & {
      return out->bp[v ? i * out->pntsu + lane : lane * out->pntsu + i];
    };
    auto input = [&](int i) -> const BPoint & {
      return src.bp[v ? i * src.pntsu + lane : lane * src.pntsu + i];
    };
    if (!strip) {
      for (int i = 0; i < axis.count; i++) {
        at(i + int(start)) = input(i);
      }
    }
    for (const bool last : {false, true}) {
      if (!(last ? end : start)) {
        continue;
      }
      const int idx = last ? axis.count - 1 : 0;
      BPoint edge = input(idx);
      BPoint inner = input(idx + (last ? -1 : 1));
      if (strip && !clamped) {
        const int k = last ? axis.count - 1 : axis.degree;
        const float step = (axis.knots[k + 1] - axis.knots[k]) /
                           (8 * (axis.knots[axis.count] - axis.knots[axis.degree]));
        edge = boundary(src, v, lane, last ? 1.0f : 0.0f);
        inner = boundary(src, v, lane, last ? 1.0f - step : step);
      }
      const float3 origin(edge.vec);
      const float3 direction = math::normalize(origin - float3(inner.vec));
      const float3 next = origin + direction * distance;
      if (!is_finite_v3(next) || math::dot(next - origin, direction) <= 0) {
        BKE_nurb_free(out);
        return nullptr;
      }
      if (strip) {
        at(last ? 0 : 1) = edge;
      }
      BPoint &tip = at(last ? length - 1 : 0);
      tip = edge;
      copy_v3_v3(tip.vec, next);
    }
  }
  if (!valid(*out)) {
    BKE_nurb_free(out);
    return nullptr;
  }
  return out;
}

static bool isoparm_poll(bContext *C)
{
  const View3D *view = CTX_wm_view3d(C);
  return view && !((view->object_type_exclude_viewport | view->object_type_exclude_select) &
                   (1 << OB_CURVES_LEGACY)) &&
         surface_copy_poll(C);
}

static bool standard_axis(const Axis &axis)
{
  /* Match the knot vector rebuilt by BKE_nurb_knot_calc_u for an open endpoint spline. */
  for (const int i : axis.knots.index_range()) {
    if (axis.knots[i] != float(std::clamp(i - axis.degree, 0, axis.count - axis.degree))) {
      return false;
    }
  }
  return true;
}

static Nurb *isoparm(const Nurb &src, const bool fixed_v, const float t)
{
  const Axis fixed(src, fixed_v), along(src, !fixed_v);
  float basis[6];
  const bool endpoint = t == 0.0f || t == 1.0f;
  const int first = endpoint ? (t == 0.0f ? 0 : fixed.count - 1) : fixed.basis(t, basis);
  Nurb *out = MEM_new<Nurb>(__func__);
  out->type = CU_NURBS;
  out->pntsu = along.count;
  out->pntsv = 1;
  out->orderu = along.degree + 1;
  out->orderv = 1;
  out->flagu = CU_NURB_ENDPOINT;
  out->resolu = 12;
  out->bp = MEM_new_array_zeroed<BPoint>(along.count, __func__);
  BKE_nurb_knot_calc_u(out);
  bool has_length = false;
  for (int i = 0; i < along.count; i++) {
    BPoint &dst = out->bp[i];
    dst.radius = 1.0f;
    auto control = [&](int j) -> const BPoint & {
      return src.bp[fixed_v ? j * src.pntsu + i : i * src.pntsu + j];
    };
    if (endpoint) {
      copy_v4_v4(dst.vec, control(first).vec);
    }
    else {
      /* Contract one axis in homogeneous coordinates, preserving the rational denominator. */
      double3 sum(0.0);
      double total = 0.0;
      for (int j = 0; j <= fixed.degree; j++) {
        const BPoint &p = control(first + j);
        const double weight = double(basis[j]) * p.vec[3];
        sum += double3(float3(p.vec)) * weight;
        total += weight;
      }
      if (!(total > 0.0) || !std::isfinite(total)) {
        BKE_nurb_free(out);
        return nullptr;
      }
      const float3 position = float3(sum / total);
      copy_v3_v3(dst.vec, position);
      dst.vec[3] = float(total);
    }
    if (!is_finite_v4(dst.vec) || !(dst.vec[3] > 0.0f)) {
      BKE_nurb_free(out);
      return nullptr;
    }
    has_length |= !equals_v3v3(dst.vec, out->bp[0].vec);
  }
  if (!has_length || !out->knotsu || !BKE_nurb_check_valid_u(out)) {
    BKE_nurb_free(out);
    return nullptr;
  }
  return out;
}

static wmOperatorStatus extract_curves(bContext *C, wmOperator *op, Object *ob, const Nurb &src)
{
  const bool all = RNA_boolean_get(op->ptr, "boundaries");
  const bool v = RNA_boolean_get(op->ptr, "fixed_v");
  const float t = RNA_float_get(op->ptr, "parameter");
  if (!(src.flagu & CU_NURB_ENDPOINT) || !(src.flagv & CU_NURB_ENDPOINT) ||
      !standard_axis(Axis(src, false)) || !standard_axis(Axis(src, true)) ||
      !(t >= 0.0f && t <= 1.0f))
  {
    BKE_report(op->reports, RPT_WARNING, "Expected a uniform endpoint-clamped NURBS patch");
    return OPERATOR_CANCELLED;
  }
  ListBaseT<Nurb> curves = {nullptr, nullptr};
  for (int n = 0; n < (all ? 4 : 1); n++) {
    Nurb *spline = isoparm(src, all ? n >= 2 : v, all ? float(n % 2) : t);
    if (!spline) {
      BKE_nurbList_free(&curves);
      BKE_report(op->reports, RPT_WARNING, "A requested surface curve is degenerate");
      return OPERATOR_CANCELLED;
    }
    BLI_addtail(&curves, spline);
  }
  Object *result = ed::object::add_type(
      C, OB_CURVES_LEGACY, all ? "Surface Boundaries" : "Isoparm", ob->loc, nullptr, false, 0);
  result->rotmode = ob->rotmode;
  BKE_object_tfm_copy(result, ob);
  Curve *data = id_cast<Curve *>(result->data);
  data->flag |= CU_3D;
  data->nurb = curves;
  DEG_id_tag_update(&data->id, ID_RECALC_GEOMETRY);
  DEG_id_tag_update(&result->id, ID_RECALC_TRANSFORM | ID_RECALC_GEOMETRY);
  WM_event_add_notifier(C, NC_GEOM | ND_DATA, data);
  return OPERATOR_FINISHED;
}

/* Cubic midpoint knot insertion in a single direction. With constant weights along
 * each lane, polynomial subdivision also preserves the rational tensor product. */
static void split_cubic(const double3 p[4], double3 q[7])
{
  const double3 mid = (p[1] + p[2]) * 0.5;
  q[0] = p[0];
  q[1] = (p[0] + p[1]) * 0.5;
  q[2] = (q[1] + mid) * 0.5;
  q[6] = p[3];
  q[5] = (p[2] + p[3]) * 0.5;
  q[4] = (q[5] + mid) * 0.5;
  q[3] = (q[2] + q[4]) * 0.5;
}

static bool tangent_lane(const BPoint *src, int stride, BPoint *dst, int out_stride, bool smooth)
{
  double3 input[7], p[4], q[7];
  for (int i = 0; i < (smooth ? 7 : 4); i++) {
    const BPoint &point = src[i * stride];
    if (point.hide || !is_finite_v4(point.vec) || point.vec[3] < 1e-6f ||
        point.vec[3] > 1e6f || point.vec[3] != src->vec[3] || point.tilt != src->tilt ||
        point.weight != src->weight || point.radius != src->radius ||
        !std::isfinite(point.tilt) || !std::isfinite(point.weight) || !std::isfinite(point.radius))
    {
      return false;
    }
    input[i] = double3(float3(point.vec));
  }
  if (smooth) {
    p[0] = input[0];
    p[1] = input[1] * 2.0 - input[0];
    p[2] = input[5] * 2.0 - input[6];
    p[3] = input[6];
    /* Compare against the actual float controls that the result can store. */
    for (double3 &point : p) {
      for (int axis = 0; axis < 3; axis++) {
        if (std::abs(point[axis]) > FLT_MAX) {
          return false;
        }
      }
      point = double3(float3(point));
    }
  }
  else {
    std::copy_n(input, 4, p);
  }
  split_cubic(p, q);
  if (smooth) {
    for (int axis = 0; axis < 3; axis++) {
      double scale = 0.0, extent = 0.0;
      for (const double3 &point : input) {
        scale = std::max(scale, std::abs(point[axis]));
        extent = std::max(extent, std::abs(point[axis] - input[0][axis]));
      }
      for (int i = 0; i < 7; i++) {
        if (std::abs(q[i][axis] - input[i][axis]) > std::min(4.0 * FLT_EPSILON * scale, 1e-5 * extent)) {
          return false;
        }
      }
    }
  }
  for (int i = 0; i < (smooth ? 4 : 7); i++) {
    BPoint &point = dst[i * out_stride];
    point = *src;
    point.f1 = 0;
    copy_v3_v3(point.vec, float3(smooth ? p[i] : q[i]));
    if (!is_finite_v4(point.vec)) {
      return false;
    }
  }
  return true;
}

static Nurb *tangent_patch(const Nurb &src, const bool v, const bool smooth)
{
  if (src.type != CU_NURBS || !src.bp || src.hide || !src.knotsu || !src.knotsv ||
      src.pntsu < 2 || src.pntsu > 64 || src.pntsv < 2 || src.pntsv > 64 ||
      src.orderu < 2 || src.orderu > 6 || src.orderv < 2 || src.orderv > 6 ||
      (v ? src.flagu : src.flagv) != CU_NURB_ENDPOINT ||
      (v ? src.flagv : src.flagu) != (smooth ? CU_NURB_ENDPOINT | CU_NURB_BEZIER : CU_NURB_ENDPOINT) ||
      !BKE_nurb_check_valid_uv(&src))
  {
    return nullptr;
  }
  const Axis axis(src, v);
  if (axis.degree != 3 || axis.count != (smooth ? 7 : 4) || !standard_axis(Axis(src, !v))) {
    return nullptr;
  }
  for (int i = 0; i < axis.knots.size(); i++) {
    const float wanted = i < 4 ? 0.0f : (smooth && i >= 7 ? 2.0f : 1.0f);
    if (axis.knots[i] != wanted) {
      return nullptr;
    }
  }
  if (!smooth && !valid(src)) {
    return nullptr;
  }
  const int count = smooth ? 4 : 7;
  Nurb *out = make_patch(src, v ? src.pntsu : count, v ? count : src.pntsv,
                         src.orderu - 1, src.orderv - 1);
  out->resolu = src.resolu;
  out->resolv = src.resolv;
  out->radius_interp = src.radius_interp;
  out->tilt_interp = src.tilt_interp;
  if (!smooth) {
    if (v) {
      out->flagv |= CU_NURB_BEZIER;
      BKE_nurb_knot_calc_v(out);
    }
    else {
      out->flagu |= CU_NURB_BEZIER;
      BKE_nurb_knot_calc_u(out);
    }
  }
  for (int lane = 0; lane < (v ? src.pntsu : src.pntsv); lane++) {
    if (!tangent_lane(src.bp + (v ? lane : lane * src.pntsu),
                      v ? src.pntsu : 1,
                      out->bp + (v ? lane : lane * out->pntsu),
                      v ? out->pntsu : 1,
                      smooth))
    {
      BKE_nurb_free(out);
      return nullptr;
    }
  }
  if (!out->knotsu || !out->knotsv || !BKE_nurb_check_valid_uv(out) || (smooth && !valid(*out))) {
    BKE_nurb_free(out);
    return nullptr;
  }
  return out;
}

static wmOperatorStatus execute_copy(bContext *C, wmOperator *op, const bool extract,
                                     const bool tangent = false)
{
  Object *ob = CTX_data_active_object(C);
  const Curve *cu = id_cast<Curve *>(ob->data);
  if (ID_IS_LINKED(ob) || ID_IS_LINKED(cu) || ID_IS_OVERRIDE_LIBRARY(ob) ||
      ID_IS_OVERRIDE_LIBRARY(cu) || ob->parent || ob->adt || !ob->modifiers.is_empty() ||
      !ob->constraints.is_empty() || cu->adt || cu->key || cu->editnurb || cu->bevobj ||
      cu->taperobj || (ob->transflag & OB_DUPLI) || !cu->nurb.is_single())
  {
    BKE_report(op->reports, RPT_WARNING, "Select a single static local NURBS patch");
    return OPERATOR_CANCELLED;
  }
  float matrix[4][4];
  BKE_object_to_mat4(ob, matrix);
  for (const auto &row : matrix) {
    if (!is_finite_v4(row)) {
      return OPERATOR_CANCELLED;
    }
  }
  const Nurb &src = *cu->nurb.first();
  if (tangent) {
    const float determinant = determinant_m4(matrix);
    if (!std::isfinite(determinant) || determinant == 0.0f || cu->totcol || ob->totcol) {
      BKE_report(op->reports, RPT_WARNING, "Use a nonsingular surface without material slots");
      return OPERATOR_CANCELLED;
    }
    const bool smooth = RNA_boolean_get(op->ptr, "smooth");
    Nurb *patch = tangent_patch(src, RNA_boolean_get(op->ptr, "fixed_v"), smooth);
    if (!patch) {
      BKE_report(op->reports, RPT_WARNING, smooth ?
                     "The cubic midpoint knot cannot be removed without changing the surface" :
                     "Use an open clamped cubic span with equal weights along the chosen direction");
      return OPERATOR_CANCELLED;
    }
    Object *result = ed::object::add_type(
        C, OB_SURF, smooth ? "Smooth Midpoint" : "Break Midpoint", ob->loc, nullptr, false, 0);
    result->rotmode = ob->rotmode;
    BKE_object_tfm_copy(result, ob);
    Curve *data = id_cast<Curve *>(result->data);
    data->flag |= CU_3D;
    data->resolu = cu->resolu;
    data->resolv = cu->resolv;
    data->resolu_ren = cu->resolu_ren;
    data->resolv_ren = cu->resolv_ren;
    BLI_addtail(&data->nurb, patch);
    DEG_id_tag_update(&data->id, ID_RECALC_GEOMETRY);
    DEG_id_tag_update(&result->id, ID_RECALC_TRANSFORM | ID_RECALC_GEOMETRY);
    WM_event_add_notifier(C, NC_GEOM | ND_DATA, data);
    return OPERATOR_FINISHED;
  }
  if (src.pntsu > 64 || src.pntsv > 64 || !valid(src)) {
    BKE_report(op->reports, RPT_WARNING, "Expected one open NURBS patch up to 64 by 64 points");
    return OPERATOR_CANCELLED;
  }
  if (extract) {
    const float determinant = determinant_m4(matrix);
    if (!std::isfinite(determinant) || determinant == 0.0f) {
      BKE_report(op->reports, RPT_WARNING, "Expected a non-singular surface transform");
      return OPERATOR_CANCELLED;
    }
    return extract_curves(C, op, ob, src);
  }
  const bool extending = RNA_boolean_get(op->ptr, "extend");
  const bool v = RNA_boolean_get(op->ptr, "along_v");
  const bool strip = extending && (v ? src.orderv : src.orderu) > 2;
  Nurb *first = nullptr, *second = nullptr;
  double error = 0;
  if (extending) {
    const float distance = RNA_float_get(op->ptr, "distance");
    const bool start = RNA_boolean_get(op->ptr, "start");
    const bool end = RNA_boolean_get(op->ptr, "end");
    if ((!start && !end) || !(distance > 0.0f) || !std::isfinite(distance)) {
      return OPERATOR_CANCELLED;
    }
    first = extend(src, v, start, end && !(strip && start), distance);
    if (first && strip && start && end) {
      second = extend(src, v, false, true, distance);
      if (!second) {
        BKE_nurb_free(first);
        first = nullptr;
      }
    }
  }
  else {
    const int du = RNA_int_get(op->ptr, "degree_u"), dv = RNA_int_get(op->ptr, "degree_v");
    if (!ELEM(du, 1, 3) || !ELEM(dv, 1, 3)) {
      return OPERATOR_CANCELLED;
    }
    first = fit(src, RNA_int_get(op->ptr, "spans_u"), RNA_int_get(op->ptr, "spans_v"), du, dv, error);
  }
  if (!first) {
    BKE_report(op->reports, RPT_WARNING, "Could not create a non-degenerate surface result");
    return OPERATOR_CANCELLED;
  }
  const char *name = strip ? "Extension Strip" : extending ? "Extended Surface" : "Fitted Surface";
  Object *result = ed::object::add_type(C, OB_SURF, name, ob->loc, nullptr, false, 0);
  result->rotmode = ob->rotmode;
  BKE_object_tfm_copy(result, ob);
  Curve *data = id_cast<Curve *>(result->data);
  data->flag |= CU_3D;
  BLI_addtail(&data->nurb, first);
  if (second) {
    BLI_addtail(&data->nurb, second);
  }
  DEG_id_tag_update(&data->id, ID_RECALC_GEOMETRY);
  DEG_id_tag_update(&result->id, ID_RECALC_TRANSFORM | ID_RECALC_GEOMETRY);
  WM_event_add_notifier(C, NC_GEOM | ND_DATA, data);
  if (strip) {
    BKE_report(op->reports, RPT_INFO, "Created separate extension strips without joining the original");
  }
  else if (!extending) {
    BKE_reportf(op->reports, RPT_INFO, "Maximum sampled deviation in local space: %.6g", error);
  }
  return OPERATOR_FINISHED;
}

static wmOperatorStatus execute(bContext *C, wmOperator *op)
{
  return execute_copy(C, op, false);
}

static wmOperatorStatus extract_exec(bContext *C, wmOperator *op)
{
  return execute_copy(C, op, true);
}

}  // namespace surface_copy

void CURVE_OT_axismeld_surface_tangent_edit(wmOperatorType *ot)
{
  ot->name = "Cubic Surface Midpoint Tangent Copy";
  ot->idname = "CURVE_OT_axismeld_surface_tangent_edit";
  ot->poll = surface_copy_poll;
  ot->exec = [](bContext *C, wmOperator *op) {
    return surface_copy::execute_copy(C, op, false, true);
  };
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;
  RNA_def_boolean(ot->srna, "smooth", false, "Remove Midpoint Knot", "");
  RNA_def_boolean(ot->srna, "fixed_v", false, "Fixed V", "");
}

void CURVE_OT_axismeld_duplicate_isoparm(wmOperatorType *ot)
{
  ot->name = "Duplicate Surface Curves";
  ot->idname = "CURVE_OT_axismeld_duplicate_isoparm";
  ot->poll = surface_copy::isoparm_poll;
  ot->exec = surface_copy::extract_exec;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;
  RNA_def_boolean(ot->srna, "boundaries", true, "Four Boundaries", "");
  RNA_def_boolean(ot->srna, "fixed_v", false, "Fixed V", "");
  RNA_def_float(ot->srna, "parameter", 0.5f, 0.0f, 1.0f, "Normalized Parameter", "", 0.0f, 1.0f);
}

void CURVE_OT_axismeld_surface_copy(wmOperatorType *ot)
{
  ot->name = "Fit or Extend Surface Copy";
  ot->idname = "CURVE_OT_axismeld_surface_copy";
  ot->poll = surface_copy_poll;
  ot->exec = surface_copy::execute;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;
  RNA_def_boolean(ot->srna, "extend", false, "Extend", "");
  RNA_def_boolean(ot->srna, "along_v", false, "Along V", "");
  RNA_def_boolean(ot->srna, "start", false, "Start", "");
  RNA_def_boolean(ot->srna, "end", true, "End", "");
  RNA_def_float(ot->srna, "distance", 1, 1e-6f, 1e6f, "Local Distance", "", 0.01f, 100);
  RNA_def_int(ot->srna, "degree_u", 3, 1, 3, "U Degree", "", 1, 3);
  RNA_def_int(ot->srna, "degree_v", 3, 1, 3, "V Degree", "", 1, 3);
  RNA_def_int(ot->srna, "spans_u", 4, 1, 32, "U Spans", "", 1, 32);
  RNA_def_int(ot->srna, "spans_v", 4, 1, 32, "V Spans", "", 1, 32);
}

}  // namespace blender
