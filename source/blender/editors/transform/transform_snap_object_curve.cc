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

#include "BLI_listbase.hh"
#include "BLI_math_vector.hh"

#include "BKE_curve.hh"
#include "BKE_curves.hh"
#include "BKE_object.hh"

#include "ED_transform_snap_object_context.hh"

#include "transform_snap_object.hh"

namespace blender::ed::transform {

/* Use evaluated positions, never handles or the line chords of a tessellated curve.
 * A span can have several screen-space minima, especially in perspective. */
template<typename Evaluate>
static bool snap_projected_span(SnapData &query, const int samples, const Evaluate &evaluate)
{
  const auto distance_sq = [&](const float t) {
    return query.projected_point_distance_sq(evaluate(t));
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
      hit |= query.snap_point(evaluate(center));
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
      hit |= query.snap_point(evaluate(dl < dr ? left : right));
    }
    previous = current;
    current = next;
  }
  return hit;
}

static bool snap_nurbs_path(SnapData &query, const Nurb &nu)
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

    hit |= snap_projected_span(query, std::max(12, 4 * degree), [&](const float t) {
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
    });
  }
  return hit;
}

static bool snap_curve_paths(SnapData &query, const Curve &curve)
{
  bool hit = false;
  for (const Nurb &nu : curve.nurb) {
    if (nu.pntsv != 1 || nu.pntsu < 2) {
      continue;
    }
    if (nu.type == CU_NURBS) {
      hit |= snap_nurbs_path(query, nu);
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
          hit |= query.snap_point(point);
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
          hit |= snap_projected_span(query, 16, [&](float t) {
            return bke::curves::bezier::insert(a, b, c, d, t).position;
          });
        }
      }
    }
  }
  return hit;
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
    if (cu->key || !snap_curve_paths(nearest2d, *cu)) {
      return SCE_SNAP_TO_NONE;
    }
    nearest2d.register_result(sctx, ob_eval, &cu->id);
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
