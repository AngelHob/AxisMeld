/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <algorithm>
#include <cmath>
#include <numbers>

#include "BLI_listbase.hh"
#include "BLI_listbase_iterator.hh"
#include "BLI_math_vector.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_set.hh"

#include "bmesh.hh"

#include "editmesh_axismeld_modeling.hh"

namespace blender::axismeld {

struct Chain {
  Vector<BMVert *> points;
  bool closed;
};

static Vector<Chain> chains_from_selection(BMesh *bm)
{
  ListBaseT<BMEdgeLoopStore> loops = {nullptr};
  BM_mesh_edgeloops_find(bm, &loops, [&](BMEdge *e) {
    return BM_elem_flag_test(e, BM_ELEM_SELECT) && !BM_elem_flag_test(e, BM_ELEM_HIDDEN);
  });
  Vector<Chain> chains;
  for (BMEdgeLoopStore &loop : loops) {
    Chain chain;
    chain.closed = BM_edgeloop_is_closed(&loop);
    for (LinkData &node : *BM_edgeloop_verts_get(&loop)) {
      chain.points.append(static_cast<BMVert *>(node.data));
    }
    chains.append(std::move(chain));
  }
  BM_mesh_edgeloops_free(&loops);
  return chains;
}

Vector<BMVert *> selected_points(BMesh *bm)
{
  Vector<BMVert *> points;
  Set<BMVert *> seen;
  for (const BMEditSelection &item : bm->selected) {
    if (item.htype == BM_VERT) {
      BMVert *v = reinterpret_cast<BMVert *>(item.ele);
      if (BM_elem_flag_test(v, BM_ELEM_SELECT) && seen.add(v)) {
        points.append(v);
      }
    }
  }
  BMIter iter;
  BMVert *v;
  BM_ITER_MESH (v, &iter, bm, BM_VERTS_OF_MESH) {
    if (BM_elem_flag_test(v, BM_ELEM_SELECT) && !seen.contains(v)) {
      points.append(v);
    }
  }
  return points;
}

bool capture_endpoints(BMesh *bm, float3 &a, float3 &b)
{
  const auto chains = chains_from_selection(bm);
  if (chains.size() != 1 || chains.first().closed ||
      chains.first().points.size() != bm->totvertsel)
  {
    return false;
  }
  a = float3(chains.first().points.first()->co);
  b = float3(chains.first().points.last()->co);
  return true;
}

static bool native_success(BMesh *bm, bool invoked)
{
  if (!invoked || BMO_error_get(bm, nullptr, nullptr, nullptr)) {
    BMO_error_clear(bm);
    return false;
  }
  return true;
}

bool edge_smooth(BMesh *bm, int power, int repeat, bool uniform)
{
  if (bm->totfacesel || bm->totedgesel < 2) {
    return false;
  }
  const auto chains = chains_from_selection(bm);
  int count = 0;
  for (const Chain &chain : chains) {
    if (chain.points.size() < 3) {
      return false;
    }
    count += int(chain.points.size());
  }
  if (count != bm->totvertsel) {
    return false;
  }
  /* A wider stencil precedes native relaxation. Sample each pass simultaneously so that
   * edge direction cannot bias the result. Keep endpoints pinned on open chains. */
  if (power > 1) {
    for (const Chain &chain : chains) {
      const int n = int(chain.points.size());
      Vector<float3> source(n);
      for (int i = 0; i < n; i++) {
        source[i] = float3(chain.points[i]->co);
      }
      for (int i = 0; i < n; i++) {
        const int radius = std::min(power, chain.closed ? (n - 1) / 2 : std::min(i, n - 1 - i));
        float3 sum = source[i];
        for (int k = 1; k <= radius; k++) {
          sum += source[(i + n - k) % n] + source[(i + k) % n];
        }
        /* On short closed contours the stencil may cover the entire loop. A full
         * average would collapse all vertices onto the same centroid. */
        copy_v3_v3(chain.points[i]->co, math::midpoint(source[i], sum / float(2 * radius + 1)));
      }
    }
  }
  return native_success(
      bm,
      BMO_op_callf(bm,
                   BMO_FLAG_DEFAULTS,
                   "relax_edge_loops geom=%he interpolation=%i iterations=%i even_spacing=%b",
                   BM_ELEM_SELECT,
                   RELAX_EDGE_LOOPS_INTERP_CUBIC,
                   repeat,
                   uniform));
}

bool straighten_vertices(BMesh *bm, const StraightenOptions &o)
{
  if (!bm->totvertsel) {
    return false;
  }
  float3 a = o.reference[0], b = o.reference[1];
  if (o.mode != StraightenOptions::Plane && o.endpoints && !capture_endpoints(bm, a, b)) {
    return false;
  }
  const bool plane = o.mode == StraightenOptions::Plane;
  const bool limited = o.mode == StraightenOptions::Line2D;
  float3 direction = b - a;
  if (plane) {
    direction = math::cross(direction, o.reference[2] - a);
  }
  if (limited) {
    direction[o.axis] = 0;
    if (o.align != 0) {
      direction[(o.axis + o.align) % 3] = 0;
    }
  }
  if (math::length_squared(direction) < 1e-20f) {
    return false;
  }
  const bool uniform = o.uniform && !plane;
  Vector<BMVert *> points;
  if (uniform) {
    const auto chains = chains_from_selection(bm);
    if (chains.size() != 1 || chains.first().closed ||
        chains.first().points.size() != bm->totvertsel)
    {
      return false;
    }
    points = chains.first().points;
    if (math::dot(float3(points.last()->co) - float3(points.first()->co), direction) < 0) {
      std::reverse(points.begin(), points.end());
    }
  }
  else {
    points = selected_points(bm);
  }
  const float3 unit = math::normalize(direction);
  const bool native_spacing = uniform && !limited && !o.lock[0] && !o.lock[1] && !o.lock[2];
  /* Preserve the chain's order even on a backtracking contour. The native spacing
   * pass redistributes this initial chord-length parameterization. */
  Vector<float> distances;
  if (native_spacing) {
    distances.append(0.0f);
    for (int i = 1; i < points.size(); i++) {
      distances.append(distances.last() + len_v3v3(points[i - 1]->co, points[i]->co));
    }
    if (!(distances.last() > 0)) {
      return false;
    }
  }
  for (const int i : points.index_range()) {
    const float3 p(points[i]->co);
    const float3 delta = unit * math::dot(p - a, unit);
    float3 q = plane ? p - delta : a + delta;
    if (uniform) {
      const float t = native_spacing ? distances[i] / distances.last() :
                                       float(i) / float(points.size() - 1);
      q = a + direction * t;
    }
    for (int j = 0; j < 3; j++) {
      if (!o.lock[j] && !(limited && j == o.axis)) {
        points[i]->co[j] = q[j];
      }
    }
  }
  if (native_spacing) {
    return native_success(bm,
                          BMO_op_callf(bm,
                                       BMO_FLAG_DEFAULTS,
                                       "space_edge_loops_evenly geom=%he interpolation=%i "
                                       "factor=%f lock_x=%b lock_y=%b lock_z=%b",
                                       BM_ELEM_SELECT,
                                       SPACE_EDGE_LOOPS_EVENLY_INTERP_LINEAR,
                                       1.0f,
                                       false,
                                       false,
                                       false));
  }
  return true;
}

constexpr float tau = 2.0f * std::numbers::pi_v<float>;

static bool arc_frame(const Chain &chain, float3 &center, float3 &normal)
{
  const auto &p = chain.points;
  const int n = int(p.size());
  if (n < 3) {
    return false;
  }
  const float3 a(p.first()->co);
  const float3 u = float3(p[chain.closed ? n / 3 : n / 2]->co) - a;
  const float3 v = float3(p[chain.closed ? 2 * n / 3 : n - 1]->co) - a;
  const float3 w = math::cross(u, v);
  if (math::length_squared(w) <= 1e-12f * math::length_squared(u) * math::length_squared(v)) {
    return false;
  }
  center = a + (math::cross(v, w) * math::length_squared(u) +
                math::cross(w, u) * math::length_squared(v)) /
                   (2.0f * math::length_squared(w));
  normal = math::normalize(w);
  return true;
}

bool measure_arc(BMesh *bm, float &diameter, float &angle)
{
  const auto chains = chains_from_selection(bm);
  if (chains.size() != 1 || chains.first().points.size() != bm->totvertsel) {
    return false;
  }
  const Chain &chain = chains.first();
  float3 center, normal;
  if (!arc_frame(chain, center, normal)) {
    return false;
  }
  const float3 x = float3(chain.points.first()->co) - center;
  const float3 y = float3(chain.points.last()->co) - center;
  diameter = 2.0f * math::length(x);
  angle = chain.closed ? tau : std::atan2(math::dot(normal, math::cross(x, y)), math::dot(x, y));
  if (angle < 0) {
    angle += tau;
  }
  return diameter > 0 && angle > 0;
}

bool circle_vertices(BMesh *bm, const CircleOptions &o)
{
  if (bm->totvertsel < 3 || bm->totedgesel < 2 || o.priority >= bm->totvert) {
    return false;
  }
  const bool custom = o.priority >= 0 || o.angle > 0;
  Vector<Chain> chains;
  BMVert *anchor = nullptr;
  float3 fixed;
  if (custom) {
    chains = chains_from_selection(bm);
    if (chains.size() != 1 || chains.first().points.size() != bm->totvertsel) {
      return false;
    }
    if (o.priority >= 0) {
      anchor = BM_vert_at_index_find_or_table(bm, o.priority);
      if (!chains.first().points.contains(anchor)) {
        return false;
      }
      fixed = float3(anchor->co);
    }
  }
  const bool explicit_arc = o.angle > 0;
  Vector<float3> source;
  if (explicit_arc && !o.planar) {
    for (BMVert *v : chains.first().points) {
      source.append(float3(v->co));
    }
  }
  const bool ok = BMO_op_callf(
      bm,
      BMO_FLAG_DEFAULTS,
      "circularize geom=%hvef factor=%f flatten=%f regular=%b fit_method=%i "
      "custom_radius=%f angle=%f lock_x=%b lock_y=%b lock_z=%b mirror_x=%b mirror_y=%b "
      "mirror_z=%b",
      BM_ELEM_SELECT,
      1.0f,
      (explicit_arc || o.planar) ? 1.0f : 0.0f,
      o.regular,
      0,
      0.5f * o.diameter,
      o.rotation,
      false,
      false,
      false,
      o.mirror[0],
      o.mirror[1],
      o.mirror[2]);
  if (!native_success(bm, ok)) {
    return false;
  }
  if (explicit_arc) {
    const Chain &chain = chains.first();
    float3 center, normal;
    if (!arc_frame(chain, center, normal)) {
      return false;
    }
    const auto &points = chain.points;
    const int n = int(points.size());
    const float3 x = float3(points.first()->co) - center;
    const float3 y = math::cross(normal, x);
    Vector<float> distances(n, 0.0f);
    for (int i = 1; i < n; i++) {
      distances[i] = distances[i - 1] +
                     (o.regular ? 1.0f : len_v3v3(points[i]->co, points[i - 1]->co));
    }
    float total = distances.last();
    if (o.angle >= tau - 1e-6f) {
      total += o.regular ? 1.0f : len_v3v3(points.first()->co, points.last()->co);
    }
    if (total <= 0) {
      return false;
    }
    for (int i = 0; i < n; i++) {
      const float theta = o.angle * distances[i] / total;
      const float height = o.planar ? 0.0f : math::dot(source[i] - center, normal);
      copy_v3_v3(points[i]->co,
                 center + x * std::cos(theta) + y * std::sin(theta) + normal * height);
    }
  }
  if (anchor) {
    const float3 offset = fixed - float3(anchor->co);
    for (BMVert *v : chains.first().points) {
      add_v3_v3(v->co, offset);
    }
    copy_v3_v3(anchor->co, fixed);
  }
  return true;
}

bool select_loop_ring(BMesh *bm, bool ring, int repeat, int jump, bool reverse, int limit)
{
  if (!bm->totedgesel || bm->totedgesel >= limit || !(bm->selectmode & BM_EDGE)) {
    return false;
  }
  BMIter iter;
  BMEdge *seed;
  Set<BMEdge *> add;
  BM_ITER_MESH (seed, &iter, bm, BM_EDGES_OF_MESH) {
    if (!BM_elem_flag_test(seed, BM_ELEM_SELECT) || BM_elem_flag_test(seed, BM_ELEM_HIDDEN)) {
      continue;
    }
    BMWalker walker;
    BMW_init(&walker,
             bm,
             ring ? BMW_EDGERING : BMW_EDGELOOP,
             BMW_MASK_NOP,
             BMW_MASK_NOP,
             BMW_MASK_NOP,
             BMW_FLAG_TEST_HIDDEN,
             BMW_NIL_LAY,
             BMW_DELIMIT_NONE);
    Vector<BMEdge *> path;
    BMEdge *edge;
    int start = -1;
    BMW_ITER (edge, &walker, seed) {
      if (edge == seed) {
        start = int(path.size());
      }
      path.append(edge);
    }
    BMW_end(&walker);
    const int n = int(path.size());
    if (start < 0 || n < 2) {
      continue;
    }
    const bool cyclic = n > 2 && (ring ? BM_edge_share_face_check(path.first(), path.last()) :
                                         BM_edge_share_vert_check(path.first(), path.last()));
    for (int step = jump + 1; step < n && step / (jump + 1) <= repeat; step += jump + 1) {
      int i = start + (reverse ? -step : step);
      if (!cyclic && (i < 0 || i >= n)) {
        break;
      }
      BMEdge *next = path[(i + n) % n];
      if (!BM_elem_flag_test(next, BM_ELEM_SELECT)) {
        add.add(next);
        if (bm->totedgesel + add.size() >= limit) {
          break;
        }
      }
    }
    if (bm->totedgesel + add.size() >= limit) {
      break;
    }
  }
  for (BMEdge *edge : add) {
    BM_edge_select_set(bm, edge, true);
  }
  if (!add.is_empty()) {
    BM_mesh_select_mode_flush(bm);
  }
  return !add.is_empty();
}

}  // namespace blender::axismeld
