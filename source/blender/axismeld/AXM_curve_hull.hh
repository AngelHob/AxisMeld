/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include <algorithm>
#include <vector>

#include "BKE_curve.hh"
#include "BLI_math_matrix.hh"
#include "DNA_curve_types.h"

namespace blender::axismeld {

/* Return nearest candidates first. The caller still has to perform the live
 * viewport occlusion check, and can continue past hidden front candidates. */
inline std::vector<float> hull_candidates(const Curve &curve,
                                          const float4x4 &world,
                                          const float4x4 &projection,
                                          const float2 &size,
                                          const float2 &mouse,
                                          const float radius)
{
  if (!(size.x > 0 && size.y > 0 && radius > 0 && std::isfinite(radius))) {
    return {};
  }
  struct Hit {
    float distance;
    int spline, first, second;
    float3 point;
  };
  struct Projected {
    float3 world;
    float2 pixel;
    bool valid = false;
  };
  std::vector<Hit> hits;
  std::vector<Projected> points;
  int index = -1, total = 0;
  for (const Nurb &nu : *BKE_curve_nurbs_get_for_read(&curve)) {
    ++index;
    if (!nu.bp || nu.hide || nu.pntsu < 1 || nu.pntsv < 1) {
      continue;
    }
    const int u = nu.pntsu, v = nu.pntsv;
    if (int64_t(u) * v > 1048576 - total) {
      return {};
    }
    const int n = u * v;
    total += n;
    points.resize(n);
    for (int i = 0; i < n; i++) {
      Projected &p = points[i];
      p.world = math::transform_point(world, float3(nu.bp[i].vec));
      const float4 clip = projection * float4(p.world, 1.0f);
      p.valid = !nu.bp[i].hide && clip.w > 0;
      if (p.valid) {
        p.pixel = (float2(clip.x, clip.y) / clip.w + float2(1.0f)) * (size * 0.5f);
      }
    }
    for (int i = 0; i < n; i++) {
      if (!points[i].valid) {
        continue;
      }
      const int next_u = i % u + 1 < u ? i + 1 : (nu.flagu & CU_NURB_CYCLIC) ? i - i % u : -1;
      const int next_v = i + u < n ? i + u : (v > 1 && (nu.flagv & CU_NURB_CYCLIC)) ? i % u : -1;
      for (const int j : {next_u, next_v}) {
        if (j < 0 || !points[j].valid) {
          continue;
        }
        const float2 delta = points[j].pixel - points[i].pixel;
        const float2 offset = mouse - points[i].pixel;
        const float t = std::clamp(math::dot(offset, delta) /
                                       std::max(1e-10f, math::dot(delta, delta)),
                                   0.0f, 1.0f);
        const float distance = math::length(offset - delta * t);
        if (distance < radius) {
          hits.push_back({distance, index, i, j,
                          math::interpolate(points[i].world, points[j].world, t)});
        }
      }
    }
  }
  std::stable_sort(hits.begin(), hits.end(),
                   [](const Hit &a, const Hit &b) { return a.distance < b.distance; });
  std::vector<float> out;
  out.reserve(hits.size() * 6);
  for (const Hit &hit : hits) {
    out.insert(out.end(), {float(hit.spline), float(hit.first), float(hit.second),
                           hit.point.x, hit.point.y, hit.point.z});
  }
  return out;
}

}  // namespace blender::axismeld
