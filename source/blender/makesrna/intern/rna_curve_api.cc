/* SPDX-FileCopyrightText: 2009 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup RNA
 */

#include <cstdlib>

#include "RNA_define.hh"

#include "rna_internal.hh" /* own include */

namespace blender {

enum AxisMeldSampleMode {
  AXM_SAMPLE_GRID,
  AXM_SAMPLE_KNOTS,
  AXM_SAMPLE_POINT,
  AXM_SAMPLE_FIXED_U,
  AXM_SAMPLE_FIXED_V,
};

}  // namespace blender

#ifdef RNA_RUNTIME
#  include "../../axismeld/AXM_curve_geometry.hh"
#  include "../../axismeld/AXM_curve_hull.hh"
#  include <cfloat>
#  include <cmath>

#  include "MEM_guardedalloc.h"

#  include "DNA_curve_types.h"
#  include "DNA_curves_types.h"

#  include "BLI_math_vector.hh"
#  include "BLI_math_vector_c.hh"
#  include "BLI_vector.hh"
#  include "BKE_curves.hh"

#  include "BLI_string.hh"

#  include "BKE_curve.hh"

#  include "DEG_depsgraph.hh"

namespace blender {

static void rna_Curve_axismeld_hull_candidates(Curve *curve,
                                                const float world[16],
                                                const float projection[16],
                                                const float size[2],
                                                const float mouse[2],
                                                const float radius,
                                                float **r_data,
                                                int *r_size)
{
  const auto data = axismeld::hull_candidates(*curve,
      float4x4(reinterpret_cast<const float (*)[4]>(world)),
      float4x4(reinterpret_cast<const float (*)[4]>(projection)),
      float2(size), float2(mouse), radius);
  *r_size = int(data.size());
  *r_data = data.empty() ? nullptr : MEM_new_array_uninitialized<float>(data.size(), __func__);
  if (!data.empty()) {
    std::copy(data.begin(), data.end(), *r_data);
  }
}

static void rna_Curve_axismeld_poly_crossing(Curve * /*self*/,
    const float *first,
    const int first_num,
    const float *second,
    const int second_num,
    float **r_data,
    int *r_size)
{
  const auto data = axismeld::poly_crossing({first, first_num}, {second, second_num});
  *r_size = int(data.size());
  *r_data = data.empty() ? nullptr : MEM_new_array_uninitialized<float>(data.size(), __func__);
  if (!data.empty()) {
    std::copy(data.begin(), data.end(), *r_data);
  }
}

static void rna_Curve_axismeld_fillet_segments(Curve * /*self*/,
    const float *first,
    const float *second,
    const float radius,
    float **r_data,
    int *r_size)
{
  const auto data = axismeld::fillet_segments(float3(first), float3(second), radius);
  *r_size = int(data.size());
  *r_data = data.empty() ? nullptr : MEM_new_array_uninitialized<float>(data.size(), __func__);
  if (!data.empty()) {
    std::copy(data.begin(), data.end(), *r_data);
  }
}

static void rna_Curve_axismeld_blend_net(Curve * /*self*/,
    const float *controls,
    const int controls_num,
    const float strength,
    const float bias,
    float **r_data,
    int *r_size)
{
  const auto data = axismeld::blend_net({controls, controls_num}, strength, bias);
  *r_size = int(data.size());
  *r_data = data.empty() ? nullptr : MEM_new_array_uninitialized<float>(data.size(), __func__);
  if (!data.empty()) {
    std::copy(data.begin(), data.end(), *r_data);
  }
}

static void rna_Curve_transform(Curve *cu, const float mat[16], bool shape_keys)
{
  BKE_curve_transform(cu, reinterpret_cast<const float (*)[4]>(mat), shape_keys, true);

  DEG_id_tag_update(&cu->id, 0);
}

static void rna_Curve_update_gpu_tag(Curve *cu)
{
  BKE_curve_batch_cache_dirty_tag(cu, BKE_CURVE_BATCH_DIRTY_ALL);
}

struct AxisMeldSurfaceBasis {
  float parameter;
  int start;
  float weights[6];
};

static bool rna_sample_knots_valid(const Span<float> knots, const int count, const int order)
{
  const int degree = order - 1;
  int repeated = 1;
  for (const int i : knots.index_range()) {
    if (!std::isfinite(knots[i]) || (i && knots[i] < knots[i - 1])) {
      return false;
    }
    repeated = i && knots[i] == knots[i - 1] ? repeated + 1 : 1;
    if (repeated > order ||
        (repeated == order && knots[i] > knots[degree] && knots[i] < knots[count]))
    {
      return false;
    }
  }
  return true;
}

static bool rna_surface_basis(const Span<float> knots,
                              const int count,
                              const int order,
                              const bool centers,
                              Vector<AxisMeldSurfaceBasis> &result)
{
  if (!rna_sample_knots_valid(knots, count, order)) {
    return false;
  }
  const int degree = order - 1;
  auto append = [&](const int span, const float t) {
    AxisMeldSurfaceBasis sample{};
    sample.parameter = t;
    bke::curves::nurbs::calculate_basis_for_point(
        knots, degree, t, span, MutableSpan<float>(sample.weights, order), sample.start);
    result.append(sample);
  };
  for (int i = degree; i < count; i++) {
    const float a = knots[i], b = knots[i + 1];
    if (a == b) {
      continue;
    }
    if (centers) {
      const float middle = float((double(a) + double(b)) * 0.5);
      if (!(a < middle && middle < b)) {
        return false;
      }
      append(i, middle);
    }
    else {
      if (result.is_empty()) {
        append(i, a);
      }
      append(i, b);
    }
  }
  return !result.is_empty();
}

static void rna_write_nurb_samples(const Nurb *nu,
                                   const Span<AxisMeldSurfaceBasis> us,
                                   const Span<AxisMeldSurfaceBasis> vs,
                                   float **r_samples,
                                   int *r_samples_len)
{
  const int order_v = nu->pntsv == 1 ? 1 : nu->orderv;
  const int length = int(us.size() * vs.size()) * 5;
  float *samples = MEM_new_array_uninitialized<float>(length, __func__);
  float *out = samples;
  for (const AxisMeldSurfaceBasis &v : vs) {
    for (const AxisMeldSurfaceBasis &u : us) {
      double3 sum(0.0);
      double total = 0.0;
      for (int j = 0; j < order_v; j++) {
        for (int i = 0; i < nu->orderu; i++) {
          const BPoint &point = nu->bp[(v.start + j) * nu->pntsu + u.start + i];
          const double weight = double(u.weights[i]) * v.weights[j] * point.vec[3];
          sum += double3(float3(point.vec)) * weight;
          total += weight;
        }
      }
      if (!(total > 0.0) || !std::isfinite(total)) {
        MEM_delete(samples);
        return;
      }
      for (int axis = 0; axis < 3; axis++) {
        const float value = float(sum[axis] / total);
        if (!std::isfinite(value)) {
          MEM_delete(samples);
          return;
        }
        *out++ = value;
      }
      *out++ = u.parameter;
      *out++ = v.parameter;
    }
  }
  *r_samples = samples;
  *r_samples_len = length;
}

static void rna_Nurb_axismeld_surface_samples(Nurb *nu,
                                              bool patch_centers,
                                              float **r_samples,
                                              int *r_samples_len)
{
  *r_samples = nullptr;
  *r_samples_len = 0;
  if (nu->type != CU_NURBS || !nu->bp || !nu->knotsu || !nu->knotsv || nu->hide ||
      nu->pntsu < 2 || nu->pntsv < 2 || nu->pntsu > 256 || nu->pntsv > 256 ||
      nu->pntsu * nu->pntsv > 4096 || nu->orderu < 2 || nu->orderu > 6 ||
      nu->orderv < 2 || nu->orderv > 6 || nu->orderu > nu->pntsu || nu->orderv > nu->pntsv ||
      ((nu->flagu | nu->flagv) & (CU_NURB_CYCLIC | CU_NURB_BEZIER)) ||
      !BKE_nurb_check_valid_uv(nu))
  {
    return;
  }
  for (const BPoint &point : Span<BPoint>(nu->bp, nu->pntsu * nu->pntsv)) {
    if (point.hide || !is_finite_v4(point.vec) || point.vec[3] < 1e-6f || point.vec[3] > 1e6f) {
      return;
    }
  }

  Vector<AxisMeldSurfaceBasis> us, vs;
  if (!rna_surface_basis({nu->knotsu, KNOTSU(nu)}, nu->pntsu, nu->orderu, patch_centers, us) ||
      !rna_surface_basis({nu->knotsv, KNOTSV(nu)}, nu->pntsv, nu->orderv, patch_centers, vs))
  {
    return;
  }

  rna_write_nurb_samples(nu, us, vs, r_samples, r_samples_len);
}

static bool rna_parameter_basis(const Span<float> knots,
                                const int count,
                                const int order,
                                const int mode,
                                const int steps,
                                const float fixed,
                                Vector<AxisMeldSurfaceBasis> &result)
{
  const int degree = order - 1;
  const double first = knots[degree], last = knots[count];
  if (!(first < last)) {
    return false;
  }
  if (mode == AXM_SAMPLE_KNOTS) {
    if (!rna_surface_basis(knots, count, order, false, result)) {
      return false;
    }
    float previous = -1.0f;
    for (AxisMeldSurfaceBasis &item : result) {
      item.parameter = float((double(item.parameter) - first) / (last - first));
      if (!(item.parameter > previous)) {
        return false;
      }
      previous = item.parameter;
    }
  }
  else {
    if (!rna_sample_knots_valid(knots, count, order)) {
      return false;
    }
    /* All queries are ordered. Stay on the preceding non-empty span at a knot,
     * including the last endpoint, as in rna_surface_basis. */
    int span = degree;
    float previous = 0.0f;
    const int size = mode == AXM_SAMPLE_POINT ? 1 : steps + 1;
    for (int i = 0; i < size; i++) {
      AxisMeldSurfaceBasis item{};
      item.parameter = size == 1 ? fixed : float(i) / float(steps);
      const float t = float(first * (1.0 - item.parameter) + last * item.parameter);
      if ((i && !(t > previous)) ||
          (item.parameter > 0.0f && item.parameter < 1.0f && !(first < t && t < last)))
      {
        return false;
      }
      previous = t;
      while (span < count && (knots[span] == knots[span + 1] || t > knots[span + 1])) {
        span++;
      }
      if (span == count || t < knots[span]) {
        return false;
      }
      bke::curves::nurbs::calculate_basis_for_point(
          knots, degree, t, span, MutableSpan<float>(item.weights, order), item.start);
      result.append(item);
    }
  }
  for (const AxisMeldSurfaceBasis &item : result) {
    double sum = 0.0;
    for (int i = 0; i < order; i++) {
      if (!std::isfinite(item.weights[i]) || item.weights[i] < 0.0f) {
        return false;
      }
      sum += item.weights[i];
    }
    if (std::abs(sum - 1.0) > 1e-5) {
      return false;
    }
  }
  return true;
}

static void rna_Nurb_axismeld_parameter_samples(ID *id,
                                                Nurb *nu,
                                                int mode,
                                                int steps,
                                                float u,
                                                float v,
                                                float **r_samples,
                                                int *r_samples_len)
{
  *r_samples = nullptr;
  *r_samples_len = 0;
  const Curve *cu = reinterpret_cast<const Curve *>(id);
  if (!cu || cu->adt || cu->key || mode < AXM_SAMPLE_GRID || mode > AXM_SAMPLE_FIXED_V ||
      steps < 1 || steps > 128 || !(u >= 0 && u <= 1 && v >= 0 && v <= 1))
  {
    return;
  }
  const ListBaseT<Nurb> *splines = BKE_curve_nurbs_get_for_read(cu);
  const bool surface = nu->pntsv > 1;
  if (!splines || splines->first() != nu || splines->last() != nu || nu->type != CU_NURBS ||
      nu->hide || !nu->bp || !nu->knotsu || nu->pntsu < 2 || nu->pntsv < 1 ||
      nu->pntsu > (surface ? 256 : 4096) || nu->pntsv > 256 || nu->pntsu * nu->pntsv > 4096 ||
      nu->orderu < 2 || nu->orderu > 6 || nu->orderu > nu->pntsu ||
      (nu->flagu & (CU_NURB_CYCLIC | CU_NURB_BEZIER)) || !BKE_nurb_check_valid_u(nu))
  {
    return;
  }
  if (surface) {
    if (!nu->knotsv || nu->orderv < 2 || nu->orderv > 6 || nu->orderv > nu->pntsv ||
        (nu->flagv & (CU_NURB_CYCLIC | CU_NURB_BEZIER)) || !BKE_nurb_check_valid_v(nu))
    {
      return;
    }
  }
  else if (mode == AXM_SAMPLE_FIXED_U || mode == AXM_SAMPLE_FIXED_V) {
    return;
  }
  for (const BPoint &point : Span<BPoint>(nu->bp, nu->pntsu * nu->pntsv)) {
    if (point.hide || !is_finite_v4(point.vec) || point.vec[3] < 1e-6f || point.vec[3] > 1e6f) {
      return;
    }
  }
  Vector<AxisMeldSurfaceBasis> us, vs;
  if (!rna_parameter_basis({nu->knotsu, KNOTSU(nu)},
                           nu->pntsu,
                           nu->orderu,
                           mode == AXM_SAMPLE_FIXED_U ? AXM_SAMPLE_POINT : mode,
                           steps,
                           u,
                           us))
  {
    return;
  }
  if (surface) {
    if (!rna_parameter_basis({nu->knotsv, KNOTSV(nu)},
                             nu->pntsv,
                             nu->orderv,
                             mode == AXM_SAMPLE_FIXED_V ? AXM_SAMPLE_POINT : mode,
                             steps,
                             v,
                             vs))
    {
      return;
    }
  }
  else {
    vs.append(AxisMeldSurfaceBasis{0.0f, 0, {1.0f}});
  }
  rna_write_nurb_samples(nu, us, vs, r_samples, r_samples_len);
}

struct AxisMeldInfluenceBasis {
  AxisMeldSurfaceBasis basis;
  double derivative[6] = {};
};

static bool rna_influence_basis(const Span<float> knots,
                                const int count,
                                const int order,
                                const float parameter,
                                AxisMeldInfluenceBasis &result)
{
  Vector<AxisMeldSurfaceBasis> samples;
  if (!rna_parameter_basis(knots, count, order, AXM_SAMPLE_POINT, 1, parameter, samples)) {
    return false;
  }
  result.basis = samples[0];
  const int degree = order - 1;
  const int span = result.basis.start + degree;
  const double first = knots[degree], last = knots[count];
  const float t = float(first * (1.0 - parameter) + last * parameter);
  /* Reject C0 interior joins, including a rounded parameter returned by KNOTS. */
  if (parameter > 0.0f && parameter < 1.0f) {
    for (int i = degree + 1; i + degree <= count; i++) {
      const float knot = knots[i];
      if (knot > first && knot < last && knot == knots[i + degree - 1] &&
          (knot == t || float((double(knot) - first) / (last - first)) == parameter))
      {
        return false;
      }
    }
  }

  /* The degree-zero basis is one on the selected non-empty span. */
  float lower[6] = {1.0f};
  if (degree > 1) {
    int start;
    bke::curves::nurbs::calculate_basis_for_point(
        knots, degree - 1, t, span, MutableSpan<float>(lower, degree), start);
  }
  double sum = 0.0;
  for (int k = 0; k < degree; k++) {
    const int i = result.basis.start + k + 1;
    const double width = double(knots[i + degree]) - knots[i];
    if (!(width > 0.0) || !std::isfinite(lower[k]) || lower[k] < 0.0f) {
      return false;
    }
    sum += lower[k];
    const double delta = degree * (last - first) * lower[k] / width;
    result.derivative[k] -= delta;
    result.derivative[k + 1] += delta;
  }
  return std::abs(sum - 1.0) <= 1e-5;
}

static void rna_Nurb_axismeld_surface_influence(ID *id,
                                                Nurb *nu,
                                                float u,
                                                float v,
                                                float **r_influence,
                                                int *r_influence_len)
{
  *r_influence = nullptr;
  *r_influence_len = 0;
  const Curve *cu = reinterpret_cast<const Curve *>(id);
  if (!cu || cu->adt || cu->key || !(u >= 0 && u <= 1 && v >= 0 && v <= 1)) {
    return;
  }
  const ListBaseT<Nurb> *splines = BKE_curve_nurbs_get_for_read(cu);
  if (!splines || !nu || splines->first() != nu || splines->last() != nu ||
      nu->type != CU_NURBS || nu->hide || !nu->bp || !nu->knotsu || !nu->knotsv ||
      nu->pntsu < 2 || nu->pntsv < 2 || nu->pntsu > 256 || nu->pntsv > 256 ||
      nu->pntsu * nu->pntsv > 4096 || nu->orderu < 2 || nu->orderu > 6 ||
      nu->orderv < 2 || nu->orderv > 6 || nu->orderu > nu->pntsu || nu->orderv > nu->pntsv ||
      ((nu->flagu | nu->flagv) & (CU_NURB_CYCLIC | CU_NURB_BEZIER)) ||
      !BKE_nurb_check_valid_u(nu) || !BKE_nurb_check_valid_v(nu))
  {
    return;
  }
  for (const BPoint &point : Span<BPoint>(nu->bp, nu->pntsu * nu->pntsv)) {
    if (point.hide || !is_finite_v4(point.vec) || point.vec[3] < 1e-6f || point.vec[3] > 1e6f) {
      return;
    }
  }

  AxisMeldInfluenceBasis us, vs;
  if (!rna_influence_basis({nu->knotsu, KNOTSU(nu)}, nu->pntsu, nu->orderu, u, us) ||
      !rna_influence_basis({nu->knotsv, KNOTSV(nu)}, nu->pntsv, nu->orderv, v, vs))
  {
    return;
  }

  struct Term {
    int index;
    double value, du, dv;
  };
  Term terms[36];
  int size = 0;
  double total = 0.0;
  for (int j = 0; j < nu->orderv; j++) {
    for (int i = 0; i < nu->orderu; i++) {
      const int index = (vs.basis.start + j) * nu->pntsu + us.basis.start + i;
      const double weight = nu->bp[index].vec[3];
      const double a = us.basis.weights[i], b = vs.basis.weights[j];
      const Term term = {index, weight * a * b, weight * us.derivative[i] * b,
                         weight * a * vs.derivative[j]};
      if (term.value != 0.0 || term.du != 0.0 || term.dv != 0.0) {
        terms[size++] = term;
        total += term.value;
      }
    }
  }
  if (!(total > 0.0) || !std::isfinite(total)) {
    return;
  }

  /* Expand (n' * sum - n * sum') in pairs. Avoid subtracting the dominant
   * control's own contribution from itself at extreme rational weights. */
  double du[36] = {}, dv[36] = {};
  for (int i = 0; i < size; i++) {
    const Term &a = terms[i];
    for (int j = i + 1; j < size; j++) {
      const Term &b = terms[j];
      const double x = a.du * b.value - b.du * a.value;
      const double y = a.dv * b.value - b.dv * a.value;
      du[i] += x;
      du[j] -= x;
      dv[i] += y;
      dv[j] -= y;
    }
  }
  for (int i = 0; i < size; i++) {
    du[i] /= total * total;
    dv[i] /= total * total;
    if (!(std::abs(du[i]) <= FLT_MAX && std::abs(dv[i]) <= FLT_MAX)) {
      return;
    }
  }
  float *output = MEM_new_array_uninitialized<float>(size * 4, __func__);
  for (int i = 0; i < size; i++) {
    output[4 * i] = float(terms[i].index);
    output[4 * i + 1] = float(terms[i].value / total);
    output[4 * i + 2] = float(du[i]);
    output[4 * i + 3] = float(dv[i]);
  }
  *r_influence = output;
  *r_influence_len = size * 4;
}

static float rna_Nurb_calc_length(Nurb *nu, int resolution_u)
{
  return BKE_nurb_calc_length(nu, resolution_u);
}

static void rna_Nurb_valid_message(Nurb *nu, int direction, const char **r_result, int *result_len)
{
  const bool is_surf = nu->pntsv > 1;
  const short type = nu->type;

  int pnts;
  short order, flag;
  if (direction == 0) {
    pnts = nu->pntsu;
    order = nu->orderu;
    flag = nu->flagu;
  }
  else {
    pnts = nu->pntsv;
    order = nu->orderv;
    flag = nu->flagv;
  }

  char buf[64];
  if (BKE_nurb_valid_message(pnts, order, flag, type, is_surf, direction, buf, sizeof(buf))) {
    const int buf_len = strlen(buf);
    *r_result = BLI_strdupn(buf, buf_len);
    *result_len = buf_len;
  }
  else {
    *r_result = nullptr;
    *result_len = 0;
  }
}

}  // namespace blender

#else

namespace blender {

void RNA_api_curve(StructRNA *srna)
{
  FunctionRNA *func;
  PropertyRNA *parm;

  func = RNA_def_function(srna, "axismeld_hull_candidates", "rna_Curve_axismeld_hull_candidates");
  RNA_def_function_ui_description(func, "Spline and two point indices plus world XYZ per nearby hull segment, nearest first");
  parm = RNA_def_float_matrix(func, "world", 4, 4, nullptr, 0, 0, "", "Object to world", 0, 0);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  parm = RNA_def_float_matrix(func, "projection", 4, 4, nullptr, 0, 0, "", "World to clip", 0, 0);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  parm = RNA_def_float_array(func, "size", 2, nullptr, 0, FLT_MAX, "", "Viewport size", 0, FLT_MAX);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  parm = RNA_def_float_array(func, "mouse", 2, nullptr, -FLT_MAX, FLT_MAX, "", "Region pixels", -FLT_MAX, FLT_MAX);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  parm = RNA_def_float(func, "radius", 10, 0, FLT_MAX, "", "Pixel radius", 0, FLT_MAX);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  parm = RNA_def_float_array(func, "hits", 1, nullptr, -FLT_MAX, FLT_MAX, "", "Packed candidates", -FLT_MAX, FLT_MAX);
  RNA_def_parameter_flags(parm, PROP_DYNAMIC, PARM_OUTPUT);

  func = RNA_def_function(srna, "axismeld_poly_crossing", "rna_Curve_axismeld_poly_crossing");
  RNA_def_function_ui_description(func, "Two packed XYZ polylines to XYZ, segment index and factor per line, tolerance. Minus one means ambiguous");
  parm = RNA_def_float_array(func, "first", 1, nullptr, -FLT_MAX, FLT_MAX, "", "", -FLT_MAX, FLT_MAX);
  RNA_def_parameter_flags(parm, PROP_DYNAMIC, PARM_REQUIRED);
  parm = RNA_def_float_array(func, "second", 1, nullptr, -FLT_MAX, FLT_MAX, "", "", -FLT_MAX, FLT_MAX);
  RNA_def_parameter_flags(parm, PROP_DYNAMIC, PARM_REQUIRED);
  parm = RNA_def_float_array(func, "result", 1, nullptr, -FLT_MAX, FLT_MAX, "", "Packed result or empty if unsupported", -FLT_MAX, FLT_MAX);
  RNA_def_parameter_flags(parm, PROP_DYNAMIC, PARM_OUTPUT);

  func = RNA_def_function(srna, "axismeld_fillet_segments", "rna_Curve_axismeld_fillet_segments");
  RNA_def_function_ui_description(func, "Joint-relative endpoints to two Bezier points with left and right handles");
  parm = RNA_def_float_array(func, "first", 3, nullptr, -FLT_MAX, FLT_MAX, "", "", -FLT_MAX, FLT_MAX);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  parm = RNA_def_float_array(func, "second", 3, nullptr, -FLT_MAX, FLT_MAX, "", "", -FLT_MAX, FLT_MAX);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  parm = RNA_def_float(func, "radius", 0.0f, -FLT_MAX, FLT_MAX, "", "", -FLT_MAX, FLT_MAX);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  parm = RNA_def_float_array(func, "result", 1, nullptr, -FLT_MAX, FLT_MAX, "", "Packed result or empty if unsupported", -FLT_MAX, FLT_MAX);
  RNA_def_parameter_flags(parm, PROP_DYNAMIC, PARM_OUTPUT);

  func = RNA_def_function(srna, "axismeld_blend_net", "rna_Curve_axismeld_blend_net");
  RNA_def_function_ui_description(func, "Packed boundary and tangent rows per side to a four-row XYZ control net");
  parm = RNA_def_float_array(func, "controls", 1, nullptr, -FLT_MAX, FLT_MAX, "", "", -FLT_MAX, FLT_MAX);
  RNA_def_parameter_flags(parm, PROP_DYNAMIC, PARM_REQUIRED);
  parm = RNA_def_float(func, "strength", 0.0f, -FLT_MAX, FLT_MAX, "", "", -FLT_MAX, FLT_MAX);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  parm = RNA_def_float(func, "bias", 0.0f, -FLT_MAX, FLT_MAX, "", "", -FLT_MAX, FLT_MAX);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  parm = RNA_def_float_array(func, "result", 1, nullptr, -FLT_MAX, FLT_MAX, "", "Packed result or empty if unsupported", -FLT_MAX, FLT_MAX);
  RNA_def_parameter_flags(parm, PROP_DYNAMIC, PARM_OUTPUT);

  func = RNA_def_function(srna, "transform", "rna_Curve_transform");
  RNA_def_function_ui_description(func, "Transform curve by a matrix");
  parm = RNA_def_float_matrix(func, "matrix", 4, 4, nullptr, 0.0f, 0.0f, "", "Matrix", 0.0f, 0.0f);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  RNA_def_boolean(func, "shape_keys", false, "", "Transform Shape Keys");

  func = RNA_def_function(srna, "validate_material_indices", "BKE_curve_material_index_validate");
  RNA_def_function_ui_description(
      func,
      "Validate material indices of splines or letters, return True when the curve "
      "has had invalid indices corrected (to default 0)");
  parm = RNA_def_boolean(func, "result", false, "Result", "");
  RNA_def_function_return(func, parm);

  RNA_def_function(srna, "update_gpu_tag", "rna_Curve_update_gpu_tag");
}

void RNA_api_curve_nurb(StructRNA *srna)
{
  FunctionRNA *func;
  PropertyRNA *parm;

  func = RNA_def_function(srna, "axismeld_surface_samples", "rna_Nurb_axismeld_surface_samples");
  RNA_def_function_ui_description(
      func, "Sample the knots or patch centers of a small open NURBS surface without tessellation");
  RNA_def_boolean(func, "patch_centers", false, "", "Use nonzero span midpoints instead of knots");
  parm = RNA_def_float_array(func,
                             "samples",
                             1,
                             nullptr,
                             -FLT_MAX,
                             FLT_MAX,
                             "",
                             "Local XYZ and knot-domain U, V per sample, U fastest, empty if unsupported",
                             -FLT_MAX,
                             FLT_MAX);
  RNA_def_parameter_flags(parm, PROP_DYNAMIC, PARM_OUTPUT);

  static const EnumPropertyItem parameter_modes[] = {
      {AXM_SAMPLE_GRID, "GRID", 0, "Grid", "Uniform samples including both endpoints"},
      {AXM_SAMPLE_KNOTS, "KNOTS", 0, "Knots", "Unique non-empty span endpoints"},
      {AXM_SAMPLE_POINT, "POINT", 0, "Point", "One point at the supplied parameters"},
      {AXM_SAMPLE_FIXED_U, "FIXED_U", 0, "Fixed U", "Sample along V at constant U"},
      {AXM_SAMPLE_FIXED_V, "FIXED_V", 0, "Fixed V", "Sample along U at constant V"},
      {0, nullptr, 0, nullptr, nullptr},
  };
  func = RNA_def_function(srna, "axismeld_parameter_samples", "rna_Nurb_axismeld_parameter_samples");
  RNA_def_function_flag(func, FUNC_USE_SELF_ID);
  RNA_def_function_ui_description(
      func, "Sample one open NURBS curve or surface in its normalized parameter domain");
  RNA_def_enum(func, "mode", parameter_modes, AXM_SAMPLE_GRID, "Mode", "Parameter sampling mode");
  RNA_def_int(func, "steps", 32, 1, 128, "Steps", "Segments per varying axis", 1, 128);
  RNA_def_float(func, "u", 0.5f, 0, 1, "U", "Normalized U parameter", 0, 1);
  RNA_def_float(func, "v", 0.5f, 0, 1, "V", "Normalized V parameter", 0, 1);
  parm = RNA_def_float_array(func,
                             "samples",
                             1,
                             nullptr,
                             -FLT_MAX,
                             FLT_MAX,
                             "",
                             "Local XYZ and normalized U, V per sample, U fastest, empty if unsupported",
                             -FLT_MAX,
                             FLT_MAX);
  RNA_def_parameter_flags(parm, PROP_DYNAMIC, PARM_OUTPUT);

  func = RNA_def_function(srna, "axismeld_surface_influence", "rna_Nurb_axismeld_surface_influence");
  RNA_def_function_flag(func, FUNC_USE_SELF_ID);
  RNA_def_function_ui_description(
      func, "Get rational control weights and first derivatives on one open NURBS surface");
  RNA_def_float(func, "u", 0.5f, 0, 1, "U", "Normalized U parameter", 0, 1);
  RNA_def_float(func, "v", 0.5f, 0, 1, "V", "Normalized V parameter", 0, 1);
  parm = RNA_def_float_array(func,
                             "influence",
                             1,
                             nullptr,
                             -FLT_MAX,
                             FLT_MAX,
                             "",
                             "Control index, weight, dW/dU and dW/dV, empty if unsupported",
                             -FLT_MAX,
                             FLT_MAX);
  RNA_def_parameter_flags(parm, PROP_DYNAMIC, PARM_OUTPUT);

  func = RNA_def_function(srna, "calc_length", "rna_Nurb_calc_length");
  RNA_def_function_ui_description(func, "Calculate spline length");
  RNA_def_int(func,
              "resolution",
              0,
              0,
              1024,
              "Resolution",
              "Spline resolution to be used, 0 defaults to the resolution_u",
              0,
              64);
  parm = RNA_def_float_distance(func,
                                "length",
                                0.0f,
                                0.0f,
                                FLT_MAX,
                                "Length",
                                "Length of the polygonally approximated spline",
                                0.0f,
                                FLT_MAX);
  RNA_def_function_return(func, parm);

  func = RNA_def_function(srna, "valid_message", "rna_Nurb_valid_message");
  RNA_def_function_ui_description(func, "Return the message");
  parm = RNA_def_int(
      func, "direction", 0, 0, 1, "Direction", "The direction where 0-1 maps to U-V", 0, 1);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  /* return value */
  parm = RNA_def_string(func,
                        "result",
                        "nothing",
                        64,
                        "Return value",
                        "The message or an empty string when there is no error");

  RNA_def_parameter_flags(parm, PROP_DYNAMIC, PARM_OUTPUT);
  RNA_def_property_clear_flag(parm, PROP_NEVER_NULL);
}

}  // namespace blender

#endif
