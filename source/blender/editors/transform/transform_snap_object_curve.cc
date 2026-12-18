/* SPDX-FileCopyrightText: 2023 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edtransform
 */

#include <algorithm>
#include <cfloat>
#include <cmath>

#include "DNA_curve_types.h"

#include "BLI_math_vector.hh"

/* The vector distance overload must be visible when the template is defined. */
#include "BLI_length_parameterize.hh"
#include "BLI_listbase.hh"
#include "BLI_math_matrix.hh"

#include "BKE_curve.hh"
#include "BKE_curves.hh"
#include "BKE_object.hh"

#include "ED_transform_snap_object_context.hh"

#include "transform_snap_object.hh"

namespace blender::ed::transform {

/* Use evaluated positions, never handles or the line chords of a tessellated curve.
 * A span can have several screen-space minima, especially in perspective. */
template<typename Evaluate>
static bool snap_projected_span(SnapData &query,
                                const int samples,
                                float &r_fraction,
                                const Evaluate &evaluate)
{
  const auto distance_sq = [&](const float t) {
    return query.projected_point_distance_sq(evaluate(t));
  };

  const auto submit = [&](const float t) {
    if (!query.snap_point(evaluate(t))) {
      return false;
    }
    r_fraction = t;
    return true;
  };

  const float step = 1.0f / samples;
  float previous = FLT_MAX;
  float current = distance_sq(0.0f);
  bool hit = false;
  for (int i = 0; i <= samples; i++) {
    const float next = i < samples ? distance_sq(float(i + 1) / samples) : FLT_MAX;
    if (current < FLT_MAX && current <= previous && current <= next &&
        (current < previous || current < next))
    {
      const float center = float(i) / samples;
      /* Keep endpoints and samples on a clipping boundary as candidates in their own right. */
      hit |= submit(center);
      float lo = std::max(0.0f, center - step);
      float hi = std::min(1.0f, center + step);
      constexpr float factor = 0.38196601f;
      float left = lo + (hi - lo) * factor;
      float right = hi - (hi - lo) * factor;
      float dl = distance_sq(left);
      float dr = distance_sq(right);
      for (int pass = 0; pass < 21; pass++) {
        if (dl <= dr) {
          hi = right;
          right = left;
          dr = dl;
          left = lo + (hi - lo) * factor;
          dl = distance_sq(left);
        }
        else {
          lo = left;
          left = right;
          dl = dr;
          right = hi - (hi - lo) * factor;
          dr = distance_sq(right);
        }
      }
      hit |= submit(dl < dr ? left : right);
    }
    previous = current;
    current = next;
  }
  return hit;
}

using CurveLocation = SnapObjectContext::Output::CurveLocation;

static float3 nurbs_path_point(const Nurb &nu, const Span<float> knots, const int k, const float t)
{
  const int degree = nu.orderu - 1;
  float basis[6];
  int first;
  bke::curves::nurbs::calculate_basis_for_point(knots,
                                                degree,
                                                math::interpolate(knots[k], knots[k + 1], t),
                                                k,
                                                MutableSpan<float>(basis, nu.orderu),
                                                first);
  double3 position(0.0);
  double total = 0.0;
  for (int j = 0; j <= degree; j++) {
    const BPoint &point = nu.bp[(first + j) % nu.pntsu];
    const double weight = double(point.vec[3]) * basis[j];
    position += double3(float3(point.vec)) * weight;
    total += weight;
  }
  return float3(position / total);
}

static bool snap_nurbs_path(SnapData &query, const Nurb &nu, CurveLocation &location)
{
  if (!nu.bp || !nu.knotsu || nu.orderu < 2 || nu.orderu > 6 || !BKE_nurb_check_valid_u(&nu)) {
    return false;
  }
  const int degree = nu.orderu - 1;
  const Span<float> knots(nu.knotsu, KNOTSU(&nu));
  if (!std::is_sorted(knots.begin(), knots.end()) ||
      !std::all_of(knots.begin(), knots.end(), [](float value) { return std::isfinite(value); }))
  {
    return false;
  }
  /* A positive rational basis keeps the curve inside the hull used for culling. */
  for (const int i : IndexRange(nu.pntsu)) {
    const float weight = nu.bp[i].vec[3];
    if (!(weight > 0.0f) || !std::isfinite(weight)) {
      return false;
    }
  }

  bool hit = false;
  const int end = nu.pntsu + ((nu.flagu & CU_NURB_CYCLIC) ? degree : 0);
  for (int k = degree; k < end; k++) {
    if (knots[k] == knots[k + 1]) {
      continue;
    }
    float3 low(nu.bp[k - degree].vec);
    float3 high = low;
    for (int j = k - degree + 1; j <= k; j++) {
      const float3 point(nu.bp[j % nu.pntsu].vec);
      low = math::min(low, point);
      high = math::max(high, point);
    }
    if (!query.snap_boundbox(low, high)) {
      continue;
    }

    if (snap_projected_span(query, std::max(12, 4 * degree), location.fraction, [&](const float t) {
          return nurbs_path_point(nu, knots, k, t);
        }))
    {
      location.span = k;
      hit = true;
    }

  }
  return hit;
}

static bool snap_curve_paths(SnapData &query, const Curve &curve, CurveLocation &location)
{
  bool hit = false;
  int index = -1;
  for (const Nurb &nu : curve.nurb) {
    index++;
    if (nu.pntsv != 1 || nu.pntsu < 2) {
      continue;
    }
    if (nu.type == CU_NURBS) {
      if (snap_nurbs_path(query, nu, location)) {
        location.spline = index;
        hit = true;
      }
      continue;
    }
    for (const int i : IndexRange(SEGMENTSU(&nu))) {
      const int next = (i + 1) % nu.pntsu;
      if (nu.type == CU_POLY && nu.bp) {
        const float3 a(nu.bp[i].vec);
        const float3 b(nu.bp[next].vec);
        if (query.snap_boundbox(math::min(a, b), math::max(a, b))) {
          float3 point;
          closest_ray_to_segment_v3(
              query.nearest_precalc.ray_origin, query.nearest_precalc.ray_direction, a, b, point);
          if (query.snap_point(point)) {
            const float3 edge = b - a;
            const float squared = math::dot(edge, edge);
            const float fraction = squared > 0 ? math::dot(point - a, edge) / squared : 0;
            location = {index, i, std::clamp(fraction, 0.0f, 1.0f)};
            hit = true;
          }
        }
      }
      else if (nu.type == CU_BEZIER && nu.bezt) {
        const float3 a(nu.bezt[i].vec[1]);
        const float3 b(nu.bezt[i].vec[2]);
        const float3 c(nu.bezt[next].vec[0]);
        const float3 d(nu.bezt[next].vec[1]);
        if (query.snap_boundbox(math::min(math::min(a, b), math::min(c, d)),
                                math::max(math::max(a, b), math::max(c, d))))
        {
          if (snap_projected_span(query, 16, location.fraction, [&](float t) {
                return bke::curves::bezier::insert(a, b, c, d, t).position;
              }))
          {
            location.spline = index;
            location.span = i;
            hit = true;
          }
        }
      }
    }
  }
  return hit;
}

/* BKE_nurb_calc_length measures an entire local spline. A cursor reading needs
 * the prefix of one path in world units, including non-uniform object scale. */
static bool path_reading(const Nurb &nu,
                         const CurveLocation &location,
                         const float3x3 &linear,
                         const bool arc_length,
                         double &value)
{
  const int last = location.span;
  const float t = location.fraction;
  const bool rational = nu.type == CU_NURBS;
  const int first = rational ? nu.orderu - 1 : 0;
  const Span<float> knots = rational ? Span<float>(nu.knotsu, KNOTSU(&nu)) : Span<float>();
  if (last < first || !(t >= 0 && t <= 1) ||
      (rational ? last + 1 >= knots.size() : last >= SEGMENTSU(&nu)))
  {
    return false;
  }
  if (!arc_length) {
    value = rational ? math::interpolate(knots[last], knots[last + 1], t) : last + t;
    return std::isfinite(value);
  }

  value = 0.0;
  int budget = 262144;
  for (int i = first; i <= last; i++) {
    const float end = i == last ? t : 1.0f;
    if (end == 0 || (rational && knots[i] == knots[i + 1])) {
      continue;
    }
    const int next = (i + 1) % nu.pntsu;
    if (nu.type == CU_POLY) {
      const float3 delta = float3(nu.bp[next].vec) - float3(nu.bp[i].vec);
      value += math::length(linear * delta) * end;
      continue;
    }
    const auto evaluate = [&](float fraction) {
      if (rational) {
        return nurbs_path_point(nu, knots, i, fraction);
      }
      const BezTriple &a = nu.bezt[i], &b = nu.bezt[next];
      return bke::curves::bezier::insert(float3(a.vec[1]),
                                         float3(a.vec[2]),
                                         float3(b.vec[0]),
                                         float3(b.vec[1]),
                                         fraction).position;
    };
    /* Refine a span independently, so tiny high-curvature spans are not lost
     * in a large total. Stop with no reading if refinement fails to settle. */
    float3 samples[257];
    float lengths[256];
    float previous = -1;
    const float3 origin = evaluate(0);
    for (int count = 8; ; count *= 2) {
      budget -= count + 1;
      if (budget < 0 || count > 256) {
        return false;
      }
      samples[0] = float3(0.0f);
      for (int j = 1; j <= count; j++) {
        samples[j] = linear * (evaluate(end * (float(j) / count)) - origin);
      }
      length_parameterize::accumulate_lengths<float3>(
          Span<float3>(samples, count + 1), false, MutableSpan<float>(lengths, count));
      const float length = lengths[count - 1];
      if (!std::isfinite(length)) {
        return false;
      }
      if (previous >= 0 && std::abs(length - previous) <= 1e-4f * length) {
        value += length;
        break;
      }
      previous = length;
    }
  }
  return std::isfinite(value);
}

bool snap_curve_measure(SnapObjectContext *sctx,
                        Depsgraph *depsgraph,
                        const ARegion *region,
                        const View3D *v3d,
                        const float mouse[2],
                        float max_pixels,
                        const bool arc_length,
                        float r_position[3],
                        double &r_value)
{
  SnapObjectParams params{};
  params.axismeld_curve_only = true;
  params.snap_target_select = SCE_SNAP_TARGET_ALL;
  params.occlusion_test = SNAP_OCCLUSION_AS_SEEM;
  sctx->ret.curve = {-1, -1, 0};
  const eSnapMode hit = snap_object_project_view3d(sctx,
                                                    depsgraph,
                                                    region,
                                                    v3d,
                                                    SCE_SNAP_TO_POINT,
                                                    &params,
                                                    nullptr,
                                                    mouse,
                                                    nullptr,
                                                    &max_pixels,
                                                    r_position,
                                                    nullptr);
  const auto &result = sctx->ret;
  if (hit != SCE_SNAP_TO_POINT || !result.ob || result.ob->type != OB_CURVES_LEGACY ||
      result.curve.spline < 0)
  {
    return false;
  }
  const Curve &curve = *id_cast<Curve *>(result.ob->data);
  int index = 0;
  for (const Nurb &nu : curve.nurb) {
    if (index++ == result.curve.spline) {
      return path_reading(nu, result.curve, float3x3(result.obmat), arc_length, r_value);
    }
  }
  return false;
}

eSnapMode snapCurve(SnapObjectContext *sctx, const Object *ob_eval, const float4x4 &obmat)
{
  bool has_snap = false;

  /* Control points, handles and temporary curve targets all return a point. */
  if ((sctx->runtime.snap_to_flag & SCE_SNAP_TO_POINT) == 0) {
    return SCE_SNAP_TO_NONE;
  }

  Curve *cu = id_cast<Curve *>(ob_eval->data);

  SnapData nearest2d(sctx, obmat);
  if (sctx->runtime.params.axismeld_curve_only) {
    nearest2d.clip_planes_enable(sctx, ob_eval);
    CurveLocation location{};
    if (cu->key || !snap_curve_paths(nearest2d, *cu, location)) {
      return SCE_SNAP_TO_NONE;
    }
    nearest2d.register_result(sctx, ob_eval, &cu->id);
    sctx->ret.curve = location;
    return SCE_SNAP_TO_POINT;
  }

  const bool use_obedit = BKE_object_is_in_editmode(ob_eval);

  if (use_obedit == false) {
    /* Test BoundBox. */
    std::optional<Bounds<float3>> bounds = BKE_curve_minmax(cu, true);
    if (bounds && !nearest2d.snap_boundbox(bounds->min, bounds->max)) {
      return SCE_SNAP_TO_NONE;
    }
  }

  nearest2d.clip_planes_enable(sctx, ob_eval, true);

  bool skip_selected = (sctx->runtime.params.snap_target_select & SCE_SNAP_TARGET_NOT_SELECTED) !=
                       0;

  for (Nurb &nu : use_obedit ? cu->editnurb->nurbs : cu->nurb) {
    if (nu.bezt) {
      for (int u : IndexRange(nu.pntsu)) {
        if (use_obedit) {
          if (nu.bezt[u].hide) {
            /* Skip hidden. */
            continue;
          }

          bool is_selected = (nu.bezt[u].f2 & SELECT) != 0;
          if (is_selected && skip_selected) {
            continue;
          }

          /* Don't snap if handle is selected (moving),
           * or if it is aligning to a moving handle. */
          bool is_selected_h1 = (nu.bezt[u].f1 & SELECT) != 0;
          bool is_selected_h2 = (nu.bezt[u].f3 & SELECT) != 0;
          bool is_autoalign_h1 = (nu.bezt[u].h1 & HD_ALIGN) != 0;
          bool is_autoalign_h2 = (nu.bezt[u].h2 & HD_ALIGN) != 0;
          if (!skip_selected || !(is_selected_h1 || (is_autoalign_h1 && is_selected_h2))) {
            has_snap |= nearest2d.snap_point(nu.bezt[u].vec[0]);
          }

          if (!skip_selected || !(is_selected_h2 || (is_autoalign_h2 && is_selected_h1))) {
            has_snap |= nearest2d.snap_point(nu.bezt[u].vec[2]);
          }
        }
        has_snap |= nearest2d.snap_point(nu.bezt[u].vec[1]);
      }
    }
    else if (nu.bp) {
      for (int u : IndexRange(nu.pntsu * nu.pntsv)) {
        if (use_obedit) {
          if (nu.bp[u].hide) {
            /* Skip hidden. */
            continue;
          }

          bool is_selected = (nu.bp[u].f1 & SELECT) != 0;
          if (is_selected && skip_selected) {
            continue;
          }
        }
        has_snap |= nearest2d.snap_point(nu.bp[u].vec);
      }
    }
  }
  if (has_snap) {
    nearest2d.register_result(sctx, ob_eval, &cu->id);
    return SCE_SNAP_TO_POINT;
  }
  return SCE_SNAP_TO_NONE;
}

}  // namespace blender::ed::transform
