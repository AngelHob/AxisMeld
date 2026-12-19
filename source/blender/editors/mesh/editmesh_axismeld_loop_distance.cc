/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include "editmesh_axismeld_loop_distance.hh"

#include <algorithm>
#include <cmath>

#include "DNA_object_types.h"
#include "DNA_screen_types.h"
#include "DNA_view3d_types.h"

#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"

#include "BKE_object.hh"
#include "ED_view3d.hh"
#include "bmesh.hh"

namespace blender::ed::mesh::isolate::loopcut {
namespace {

constexpr float margin = 0.0001f;

struct Projection {
  double x, y, w;
};

bool project_vertex(const ARegion *region,
                    const Object *ob,
                    const BMVert *vertex,
                    const Span<float3> positions,
                    Projection &point)
{
  const float *co = vertex->co;
  if (!positions.is_empty()) {
    const int index = BM_elem_index_get(vertex);
    if (index < 0 || index >= positions.size()) {
      return false;
    }
    co = positions[index];
  }
  float world[3], screen[2];
  mul_v3_m4v3(world, ob->object_to_world().ptr(), co);
  if (!std::isfinite(world[0]) || !std::isfinite(world[1]) || !std::isfinite(world[2]) ||
      ED_view3d_project_float_global(region, world, screen, V3D_PROJ_TEST_CLIP_NEAR) !=
          V3D_PROJ_RET_OK)
  {
    return false;
  }
  const auto *rv3d = static_cast<const RegionView3D *>(region->regiondata);
  point = {screen[0], screen[1], ED_view3d_calc_zfac(rv3d, world)};
  return point.w > 0.0 && std::isfinite(point.w) && std::isfinite(point.x) && std::isfinite(point.y);
}

/* Convert a projected segment fraction into its affine parameter. */
double unproject_fraction(const double t, const double w0, const double w1)
{
  return t * w0 / ((1.0 - t) * w1 + t * w0);
}

}  // namespace

bool offset_factor(const ARegion *region,
                   const Object *ob,
                   BMEdge *center,
                   const Ring &ring,
                   const Span<float3> vert_positions,
                   const int press_mval[2],
                   const int mval[2],
                   float &factor)
{
  if (!region || !region->regiondata || !ob || !center || !ring.seed || !press_mval || !mval ||
      ring.reversed.size() != ring.edges.size())
  {
    return false;
  }

  Projection a, b;
  if (!project_vertex(region, ob, center->v1, vert_positions, a) ||
      !project_vertex(region, ob, center->v2, vert_positions, b))
  {
    return false;
  }
  const double dx = b.x - a.x, dy = b.y - a.y;
  const double length = std::hypot(dx, dy);
  if (!(length > 1.0e-4)) {
    return false;
  }
  /* Fix the cross-section at the press. Tangential mouse motion never changes it. */
  const double t = std::clamp(((press_mval[0] - a.x) * dx + (press_mval[1] - a.y) * dy) /
                                  (length * length),
                              0.0,
                              1.0);
  const double u = unproject_fraction(t, a.w, b.w);
  const double origin_w = (1.0 - u) * a.w + u * b.w;
  const auto normal = [&](double x, double y) { return (y * dx - x * dy) / length; };
  const double drag = normal(double(mval[0]) - press_mval[0], double(mval[1]) - press_mval[1]);

  int sides = 0;
  double reach = 0.0, outer_w = 0.0;
  bool same_side = false;
  for (const int2 pair : ring.pair_indices) {
    if (pair.x < 0 || pair.y < 0 || pair.x >= ring.edges.size() || pair.y >= ring.edges.size()) {
      return false;
    }
    const BMVert *far_end[2] = {};
    for (const int index : {pair.x, pair.y}) {
      const BMEdge *edge = ring.edges[index];
      if (!edge) {
        return false;
      }
      const BMVert *inner = ring.reversed[index] ? edge->v2 : edge->v1;
      if (inner == center->v1 || inner == center->v2) {
        far_end[inner == center->v2] = ring.reversed[index] ? edge->v1 : edge->v2;
      }
    }
    if (!far_end[0] || !far_end[1]) {
      continue;
    }
    Projection p, q;
    if (++sides > 2 || !project_vertex(region, ob, far_end[0], vert_positions, p) ||
        !project_vertex(region, ob, far_end[1], vert_positions, q))
    {
      return false;
    }
    /* Both near endpoints have zero normal distance. Interpolate the opposite
     * endpoints in homogeneous space, then project the transverse span. */
    const double wp = (1.0 - u) * p.w, wq = u * q.w;
    const double side = (wp * normal(p.x - a.x, p.y - a.y) +
                         wq * normal(q.x - a.x, q.y - a.y)) /
                        (wp + wq);
    if (!std::isfinite(side) || std::abs(side) < 0.5) {
      continue;
    }
    const bool matches = (drag < 0.0) == (side < 0.0);
    if ((matches && !same_side) || (matches == same_side && std::abs(side) > reach)) {
      same_side = matches;
      reach = std::abs(side);
      outer_w = wp + wq;
    }
  }
  if (sides != 2 || reach == 0.0) {
    return false;
  }
  const double ratio = std::min(std::abs(drag) / reach, 1.0);
  const double result = unproject_fraction(ratio, origin_w, outer_w);
  if (!std::isfinite(result)) {
    return false;
  }
  factor = std::abs(drag) < 0.5 ? 0.5f : std::clamp(float(result), margin, 1.0f - margin);
  return true;
}

bool offset_position(Ring &ring, float factor, const bool equal)
{
  ring.factors.clear();
  ring.fitted.clear();
  ring.endpoints.clear();
  if (!ring.seed || !std::isfinite(factor) || ring.edges.is_empty() ||
      ring.reversed.size() != ring.edges.size())
  {
    return false;
  }
  factor = std::clamp(factor, margin, 1.0f - margin);
  float shortest = 0.0f, longest = 0.0f, reference = 0.0f;
  for (const BMEdge *edge : ring.edges) {
    if (!edge) {
      return false;
    }
    const float length = len_v3v3(edge->v1->co, edge->v2->co);
    if (!(length > 0.0f) || !std::isfinite(length)) {
      return false;
    }
    shortest = shortest == 0.0f ? length : std::min(shortest, length);
    longest = std::max(longest, length);
    if (edge == ring.seed) {
      reference = length;
    }
  }
  if (reference == 0.0f) {
    return false;
  }

  double distance = 0.0;
  if (equal) {
    /* Clamp once for the entire strip. Per-edge clamping changes the requested distance. */
    const double lower = double(longest) * margin;
    const double upper = double(shortest) * (1.0f - margin);
    if (lower > upper) {
      return false;
    }
    distance = std::clamp(double(reference) * factor, lower, upper);
  }
  ring.factors.reserve(ring.edges.size());
  for (const int64_t i : ring.edges.index_range()) {
    const BMEdge *edge = ring.edges[i];
    const float t = equal ? float(distance / len_v3v3(edge->v1->co, edge->v2->co)) : factor;
    ring.factors.append(ring.reversed[i] ? 1.0f - t : t);
  }
  return true;
}

}  // namespace blender::ed::mesh::isolate::loopcut
