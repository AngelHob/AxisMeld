/* SPDX-FileCopyrightText: 2009 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup RNA
 */

#include <cstdlib>

#include "RNA_define.hh"

#include "rna_internal.hh" /* own include */

#ifdef RNA_RUNTIME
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

static bool rna_surface_basis(const Span<float> knots,
                              const int count,
                              const int order,
                              const bool centers,
                              Vector<AxisMeldSurfaceBasis> &result)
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

  const int length = int(us.size() * vs.size()) * 5;
  float *samples = MEM_new_array_uninitialized<float>(length, __func__);
  float *out = samples;
  for (const AxisMeldSurfaceBasis &v : vs) {
    for (const AxisMeldSurfaceBasis &u : us) {
      double3 sum(0.0);
      double total = 0.0;
      for (int j = 0; j < nu->orderv; j++) {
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
