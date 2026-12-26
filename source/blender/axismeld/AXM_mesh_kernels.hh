/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-FileCopyrightText: Brandon Gutowski
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * Quad Draw boundary behavior adapted from quad_geometry.py; see its source attribution.
 */
#pragma once

#include "BLI_kdopbvh.hh"
#include "BLI_kdtree.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_rotation_c.hh"
#include <algorithm>
#include <cfloat>
#include <cmath>
#include <numbers>
#include <tuple>

#include "BLI_map.hh"
#include "BLI_math_geom.hh"
#include "BLI_math_matrix.hh"
#include "BLI_math_rotation.hh"
#include "BLI_math_vector.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_set.hh"
#include "BLI_vector.hh"

#include "bmesh.hh"

namespace blender::axismeld {

using Positions = Map<BMVert *, float3>;

inline bool hidden(const auto *elem)
{
  return BM_elem_flag_test(elem, BM_ELEM_HIDDEN);
}

inline Positions quad_relax(const Map<BMVert *, float> &weights,
                            float strength,
                            const Positions &positions)
{
  Positions result;
  for (auto item : weights.items()) {
    BMVert *v = item.key;
    if (hidden(v) || !v->e) {
      continue;
    }
    const bool border = BM_vert_is_boundary(v) || BM_vert_is_wire(v);
    bool visible = true;
    BMIter iter;
    BMFace *f;
    BM_ITER_ELEM (f, &iter, v, BM_FACES_OF_VERT) {
      visible &= !hidden(f);
    }
    BMEdge *e;
    Vector<BMVert *, 8> neighbors;
    BM_ITER_ELEM (e, &iter, v, BM_EDGES_OF_VERT) {
      visible &= !hidden(e);
      if (!border || BM_edge_is_boundary(e) || !e->l) {
        neighbors.append(BM_edge_other_vert(e, v));
      }
    }
    if (!visible || neighbors.is_empty()) {
      continue;
    }
    if (border && (neighbors.size() != 2 || len_v3v3(neighbors.first()->co, v->co) < 1e-12f ||
                   len_v3v3(neighbors.last()->co, v->co) < 1e-12f ||
                   angle_v3v3v3(neighbors.first()->co, v->co, neighbors.last()->co) <
                       std::numbers::pi_v<float> * 0.75f))
    {
      continue;
    }
    float3 avg(0);
    for (BMVert *n : neighbors) {
      avg += positions.lookup_default(n, float3(n->co));
    }
    result.add(v,
               math::interpolate(positions.lookup_default(v, float3(v->co)),
                                 avg / float(neighbors.size()),
                                 std::min(1.0f, item.value * strength)));
  }
  return result;
}

inline bool regular(BMVert *v, bool end, bool boundary)
{
  if (hidden(v) || !BM_vert_is_manifold(v) || BM_vert_is_boundary(v) != (boundary || end) ||
      BM_vert_edge_count(v) != 4 - int(end) - int(boundary))
  {
    return false;
  }
  BMIter iter;
  BMFace *f;
  BM_ITER_ELEM (f, &iter, v, BM_FACES_OF_VERT) {
    if (hidden(f) || f->len != 4) {
      return false;
    }
  }
  BMEdge *e;
  BM_ITER_ELEM (e, &iter, v, BM_EDGES_OF_VERT) {
    if (hidden(e) || !(BM_edge_is_boundary(e) || BM_edge_is_contiguous(e))) {
      return false;
    }
  }
  return true;
}

using Incident = Map<BMVert *, Vector<BMEdge *, 2>>;
inline bool chain(Span<BMEdge *> edges, Vector<BMVert *> &path, bool walk)
{
  if (edges.is_empty()) {
    return false;
  }
  Incident incident;
  const bool boundary = BM_edge_is_boundary(edges.first());
  Vector<BMVert *> order;
  for (BMEdge *e : edges) {
    if (hidden(e) || BM_edge_is_boundary(e) != boundary) {
      return false;
    }
    for (BMVert *v : {e->v1, e->v2}) {
      auto &list = incident.lookup_or_add_default(v);
      if (list.is_empty()) {
        order.append(v);
      }
      list.append(e);
    }
  }
  BMVert *start = nullptr;
  for (BMVert *v : order) {
    const auto &list = incident.lookup(v);
    if (list.size() > 2 || (walk && !regular(v, list.size() == 1, boundary))) {
      return false;
    }
    if (!start && list.size() == 1) {
      start = v;
    }
  }
  BMVert *v = start ? start : order.first();
  path.append(v);
  BMEdge *prev = nullptr;
  for (int i = 0; i < edges.size(); i++) {
    const auto &list = incident.lookup(v);
    BMEdge *next = list.first() == prev ? list.last() : list.first();
    if (next == prev) {
      return false;
    }
    v = BM_edge_other_vert(next, v);
    path.append(v);
    if (v == path.first() && i + 1 < edges.size()) {
      return false;
    }
    prev = next;
  }
  return true;
}

inline Vector<BMEdge *> adjacent_loop(BMesh *bm, Span<BMEdge *> edges, bool right)
{
  Vector<BMVert *> path;
  if (!chain(edges, path, true)) {
    return {};
  }
  BMEditSelection *last = bm->selected.last();
  if (last && last->prev && last->htype == BM_EDGE && last->prev->htype == BM_EDGE) {
    BMEdge *a = reinterpret_cast<BMEdge *>(last->prev->ele);
    BMEdge *b = reinterpret_cast<BMEdge *>(last->ele);
    BMVert *joint = BM_edge_share_vert(a, b);
    if (joint && edges.contains(a) && edges.contains(b)) {
      const int64_t index = path.first_index_of(joint);
      if (index + 1 < path.size() && path[index + 1] != BM_edge_other_vert(b, joint)) {
        std::reverse(path.begin(), path.end());
      }
    }
  }
  Vector<BMEdge *> target;
  Map<BMVert *, BMVert *> mapping;
  Set<BMVert *> destinations;
  Set<BMEdge *> unique;
  for (int i = 0; i < edges.size(); i++) {
    BMEdge *e = BM_edge_exists(path[i], path[i + 1]);
    if (!e || !e->l) {
      return {};
    }
    BMLoop *l = e->l;
    if ((l->v == path[i]) != right) {
      l = l->radial_next;
    }
    if ((l->v == path[i]) != right || !unique.add(l->next->next->e)) {
      return {};
    }
    for (auto [from, to] : {std::pair(l->v, l->prev->v), std::pair(l->next->v, l->next->next->v)})
    {
      if (mapping.lookup_or_add(from, to) != to) {
        return {};
      }
      destinations.add(to);
    }
    target.append(l->next->next->e);
  }
  if (destinations.size() != mapping.size()) {
    return {};
  }
  for (BMVert *v : path) {
    if (destinations.contains(v)) {
      return {};
    }
  }
  path.clear();
  if (!chain(target, path, true)) {
    return {};
  }
  return target;
}

inline bool face_check(const Positions &changes, bool flow)
{
  Set<BMFace *> checked;
  for (BMVert *v : changes.keys()) {
    BMIter it;
    BMFace *f;
    BM_ITER_ELEM (f, &it, v, BM_FACES_OF_VERT) {
      if (!checked.add(f)) {
        continue;
      }
      if ((f->len != 4 && (flow || f->len != 3)) || hidden(f)) {
        return false;
      }
      float3 before[4], after[4];
      BMLoop *l = BM_FACE_FIRST_LOOP(f);
      for (int i = 0; i < f->len; i++, l = l->next) {
        before[i] = float3(l->v->co);
        after[i] = changes.lookup_default(l->v, before[i]);
      }
      const float3 normal = flow ? math::normalize(
                                       math::cross(before[2] - before[0], before[3] - before[1])) :
                                   float3(0);
      float3 old_ref, new_ref;
      for (int i = 0; i < f->len; i++) {
        const int j = (i + 1) % f->len, k = (i + f->len - 1) % f->len;
        const float3 a = before[j] - before[i], b = before[k] - before[i], c = after[j] - after[i],
                     d = after[k] - after[i];
        const float3 old = math::cross(a, b), next = math::cross(c, d);
        if (flow) {
          if (!(math::dot(old, normal) > 1e-6f * math::length(a) * math::length(b) &&
                math::dot(next, normal) > 1e-6f * math::length(c) * math::length(d)))
          {
            return false;
          }
        }
        else {
          if (i == 0) {
            old_ref = old;
            new_ref = next;
          }
          for (float dot :
               {math::dot(old, old_ref), math::dot(next, new_ref), math::dot(old, next)})
          {
            if (!(dot > 0 && std::isfinite(dot))) {
              return false;
            }
          }
        }
      }
    }
  }
  return true;
}

inline bool flow_support(BMVert *v)
{
  if (!regular(v, BM_vert_is_boundary(v), false) ||
      BM_vert_face_count(v) != (BM_vert_is_boundary(v) ? 2 : 4))
  {
    return false;
  }
  BMIter iter;
  BMFace *f;
  BM_ITER_ELEM (f, &iter, v, BM_FACES_OF_VERT) {
    BMLoop *l = BM_FACE_FIRST_LOOP(f);
    for (int i = 0; i < 4; i++, l = l->next) {
      if (hidden(l->v)) {
        return false;
      }
    }
  }
  return true;
}

inline const char *edge_flow(Span<BMEdge *> edges, float strength, Positions &result)
{
  constexpr const char *strip = "Select one continuous edge loop in a visible regular quad strip";
  constexpr const char *support =
      "Edge Flow needs an unambiguous continuation on at least one side of every cross-section";
  constexpr const char *invalid =
      "Edge Flow would fold or collapse a face, or the source strip is degenerate";
  Vector<BMVert *> path;
  if (edges.size() < 2 || !(strength >= 0 && strength <= 1) || !chain(edges, path, false)) {
    return strip;
  }
  Incident incident;
  for (BMEdge *e : edges) {
    if (!BM_edge_is_contiguous(e)) {
      return strip;
    }
    incident.lookup_or_add_default(e->v1).append(e);
    incident.lookup_or_add_default(e->v2).append(e);
  }
  for (auto item : incident.items()) {
    BMVert *v = item.key;
    if (!flow_support(v)) {
      return strip;
    }
    BMVert *side[2] = {}, *outer[2] = {};
    BMIter it;
    BMEdge *cross;
    int count = 0;
    BM_ITER_ELEM (cross, &it, v, BM_EDGES_OF_VERT) {
      if (item.value.contains(cross)) {
        continue;
      }
      if (!BM_edge_share_face_check(item.value.first(), cross) ||
          !BM_edge_share_face_check(item.value.last(), cross))
      {
        continue;
      }
      if (count >= 2) {
        return strip;
      }
      const int i = count++;
      BMVert *s = side[i] = BM_edge_other_vert(cross, v);
      if (incident.contains(s)) {
        return strip;
      }
      if (!hidden(s) && BM_edge_is_boundary(cross) && BM_vert_is_boundary(s) &&
          BM_vert_is_manifold(s) && BM_vert_edge_count(s) == 2 && BM_vert_face_count(s) == 1)
      {
        continue;
      }
      if (!flow_support(s)) {
        return strip;
      }
      BMIter other;
      BMEdge *e;
      BM_ITER_ELEM (e, &other, s, BM_EDGES_OF_VERT) {
        if (e != cross && !BM_edge_share_face_check(e, cross)) {
          BMVert *out = BM_edge_other_vert(e, s);
          if (outer[i] || hidden(out) || incident.contains(out)) {
            return support;
          }
          outer[i] = out;
        }
      }
      if (!outer[i] && !(BM_vert_is_boundary(s) && !BM_edge_is_boundary(cross))) {
        return support;
      }
    }
    if (count != 2) {
      return strip;
    }
    if (outer[0] == outer[1] || side[0] == outer[1] || side[1] == outer[0]) {
      return support;
    }
    const float3 a(side[0]->co), b(side[1]->co), center(v->co);
    const float length = math::distance(a, b);
    if (!(length > 0 && std::isfinite(length))) {
      return invalid;
    }
    const float3 axis = (b - a) / length;
    const float t = math::dot(center - a, axis) / length;
    if (!(1e-5f < t && t < 1.0f - 1e-5f)) {
      return invalid;
    }
    float3 h[2];
    for (int i = 0; i < 2; i++) {
      const float3 direction = i ? -axis : axis;
      const float3 p(side[i]->co);
      const float3 tangent = outer[i] ? p - float3(outer[i]->co) : direction;
      const float projected = math::dot(tangent, direction);
      if (!(projected > math::length(tangent) * 0.35f && std::isfinite(projected))) {
        return support;
      }
      h[i] = p + tangent * (length / (3 * projected));
    }
    const float3 mid = math::interpolate(h[0], h[1], t);
    const float3 first = math::interpolate(math::interpolate(a, h[0], t), mid, t);
    const float3 last = math::interpolate(mid, math::interpolate(h[1], b, t), t);
    const float3 target = math::interpolate(center, math::interpolate(first, last, t), strength);
    if (!is_finite_v3(target)) {
      return invalid;
    }
    result.add(v, math::distance(target, center) > length * 1e-6f ? target : center);
  }
  return face_check(result, true) ? nullptr : invalid;
}

inline const char *flip_mesh(BMesh *bm, int axis, Positions &changes)
{
  constexpr const char *bad = "Topology does not match across this seam";
  if (bm->totvert > 100000 || bm->totedge > 400000 || bm->totface > 133333 || bm->totloop > 400000)
  {
    return "Limit: 100,000 vertices and 400,000 corners";
  }
  const auto side = [&](BMVert *v) { return (v->co[axis] > 0) - (v->co[axis] < 0); };
  BMIter it;
  BMVert *v;
  BM_ITER_MESH (v, &it, bm, BM_VERTS_OF_MESH) {
    if (hidden(v) || !BM_vert_is_manifold(v) || !is_finite_v3(v->co)) {
      return "Use a visible manifold mesh";
    }
  }
  BMLoop *seed = nullptr;
  BMEdge *edge;
  BM_ITER_MESH (edge, &it, bm, BM_EDGES_OF_MESH) {
    if (hidden(edge) || !(BM_edge_is_boundary(edge) || BM_edge_is_contiguous(edge))) {
      return "Check hidden edges and winding";
    }
    if (!side(edge->v1) && !side(edge->v2)) {
      if (!BM_edge_is_contiguous(edge)) {
        return "The center seam must have faces on both sides";
      }
      seed = edge->l;
    }
  }
  if (!seed) {
    return "No shared seam on the local zero plane";
  }
  /* Pair opposite half-edges across the seam, walking both face graphs in reverse
   * winding. Revisited faces must agree on the full vertex correspondence. */
  Map<BMVert *, BMVert *> match;
  Map<BMFace *, BMFace *> visited;
  Vector<std::pair<BMLoop *, BMLoop *>> stack;
  stack.append({seed, seed->radial_next});
  while (!stack.is_empty()) {
    auto [a, b] = stack.pop_last();
    if (visited.contains(a->f)) {
      if (visited.lookup(a->f) != b->f || match.lookup(a->v) != b->next->v ||
          match.lookup(a->next->v) != b->v)
      {
        return bad;
      }
      continue;
    }
    if (a->f->len != b->f->len || hidden(a->f)) {
      return bad;
    }
    visited.add(a->f, b->f);
    int sign = 0;
    for (int i = 0; i < a->f->len; i++, a = a->next, b = b->prev) {
      BMVert *p = a->v, *q = b->next->v;
      if (side(p)) {
        if (sign && sign != side(p)) {
          return "Faces must be visible and lie on one side of the seam";
        }
        sign = side(p);
      }
      if (side(p) != -side(q) || (!side(p) && p != q) || match.lookup_or_add(p, q) != q) {
        return bad;
      }
      if ((a->radial_next == a) != (b->radial_next == b)) {
        return bad;
      }
      if (a->radial_next != a) {
        stack.append({a->radial_next, b->radial_next});
      }
    }
    if (!sign) {
      return bad;
    }
  }
  if (visited.size() != bm->totface || match.size() != bm->totvert) {
    return bad;
  }
  for (auto pair : match.items()) {
    BMVert *p = pair.key, *q = pair.value;
    if (match.lookup(q) != p) {
      return bad;
    }
    if (p != q && (BM_elem_flag_test(p, BM_ELEM_SELECT) || BM_elem_flag_test(q, BM_ELEM_SELECT))) {
      float3 co(q->co);
      co[axis] = -co[axis];
      if (co != float3(p->co)) {
        changes.add(p, co);
      }
    }
  }
  if (changes.is_empty()) {
    return "No unequal selected pairs to flip";
  }
  return face_check(changes, false) ? nullptr : "Flip would fold or collapse a face";
}

using Directions = Map<BMLoop *, float3>;
struct MirrorCorner {
  float3 point, center;
  bool source;
};

inline const char *mirror_normals(Span<MirrorCorner> corners,
                                  int axis,
                                  bool reverse,
                                  Map<int, int> &pairs)
{
  if (corners.is_empty()) {
    return "No valid mesh corners";
  }
  float tolerance = 1.0e-8f;
  Vector<float3> probes;
  probes.reserve(corners.size());
  for (const MirrorCorner &c : corners) {
    if (!is_finite_v3(c.point) || !is_finite_v3(c.center)) {
      return "No valid mesh corners";
    }
    tolerance = std::max(tolerance, math::length(c.point) * 1.0e-6f);
    probes.append(math::interpolate(c.point, c.center, .25f));
  }
  int sides = 0;
  Vector<int> sources;
  for (const int i : corners.index_range()) {
    if (corners[i].source && std::abs(probes[i][axis]) > tolerance) {
      sides |= probes[i][axis] > 0 ? 1 : 2;
      sources.append(i);
    }
  }
  if (sources.is_empty()) {
    return "Select locked corners away from the mirror plane";
  }
  auto *tree = kdtree_new<float3>(int(corners.size()));
  for (const int i : probes.index_range()) {
    kdtree_insert<float3>(tree, i, probes[i]);
  }
  kdtree_balance<float3>(tree);
  auto reflect = [&](float3 p) {
    p[axis] = -p[axis];
    return p;
  };
  for (const int i : sources) {
    if (sides == 3 && (probes[i][axis] > 0) == reverse) {
      continue;
    }
    const float3 p = reflect(corners[i].point), center = reflect(corners[i].center);
    int match = -1;
    kdtree_range_search_cb<float3>(
        tree, reflect(probes[i]), tolerance, [&](int j, const float3 &, float) {
          if (math::distance(corners[j].point, p) <= tolerance &&
              math::distance(corners[j].center, center) <= tolerance)
          {
            if (match >= 0) {
              match = -1;
              return false;
            }
            match = j;
          }
          return true;
        });
    if (match >= 0 && !pairs.add(match, i)) {
      kdtree_free<float3>(tree);
      return "Ambiguous mirrored face corners";
    }
  }
  kdtree_free<float3>(tree);
  return pairs.is_empty() ? "No matching face corners across the selected mirror plane" : nullptr;
}

inline bool edge_directions(BMesh *bm, bool small, Directions &result)
{
  BMIter iter;
  BMEdge *edge;
  BM_mesh_elem_index_ensure(bm, BM_FACE);
  BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
    if (hidden(edge) || !BM_elem_flag_test(edge, BM_ELEM_SELECT)) {
      continue;
    }
    BMIter faces;
    BMFace *f;
    Vector<BMFace *, 2> visible;
    BM_ITER_ELEM (f, &faces, edge, BM_FACES_OF_EDGE) {
      if (!hidden(f)) {
        visible.append(f);
      }
    }
    if (visible.size() != 2) {
      continue;
    }
    auto rank = [](BMFace *face) {
      return std::pair(BM_face_calc_area(face), BM_elem_index_get(face));
    };
    const bool ascending = rank(visible.first()) < rank(visible.last());
    const float3 normal((ascending == small ? visible.first() : visible.last())->no);
    for (BMFace *face : visible) {
      for (BMVert *v : {edge->v1, edge->v2}) {
        BMLoop *l = BM_face_vert_share_loop(face, v);
        result.lookup_or_add(l, float3(0)) += normal;
      }
    }
  }
  for (float3 &direction : result.values()) {
    if (!(math::length_squared(direction) >= 1e-24f)) {
      return false;
    }
    direction = math::normalize(direction);
  }
  return true;
}

inline bool face_directions(BMesh *bm, StringRef action, Directions &directions)
{
  Vector<BMLoop *> loops;
  Set<BMVert *> verts;
  float3 center(0);
  BMIter it;
  BMFace *f;
  BM_ITER_MESH (f, &it, bm, BM_FACES_OF_MESH) {
    if (!hidden(f) && BM_elem_flag_test(f, BM_ELEM_SELECT)) {
      BMLoop *l = BM_FACE_FIRST_LOOP(f);
      for (int i = 0; i < f->len; i++, l = l->next) {
        loops.append(l);
        if (verts.add(l->v)) {
          center += float3(l->v->co);
        }
      }
    }
  }
  if (verts.is_empty()) {
    return true;
  }
  center /= float(verts.size());
  Positions normals;
  if (action == "BEVEL" || action == "SMOOTH") {
    for (BMVert *v : verts) {
      float3 all(0), sides(0);
      bool has_side = false;
      BMLoop *l;
      BM_ITER_ELEM (l, &it, v, BM_LOOPS_OF_VERT) {
        if (!hidden(l->f)) {
          const float3 weighted = float3(l->f->no) * BM_loop_calc_face_angle(l);
          all += weighted;
          if (!BM_elem_flag_test(l->f, BM_ELEM_SELECT)) {
            sides += weighted;
            has_side = true;
          }
        }
      }
      const float3 n = (action == "BEVEL" && has_side) ? sides : all;
      if (!(math::length_squared(n) >= 1e-24f)) {
        return false;
      }
      normals.add(v, math::normalize(n));
    }
  }
  for (BMLoop *l : loops) {
    directions.add(l,
                   action == "FLAT"    ? float3(l->f->no) :
                   action == "INFLATE" ? float3(l->v->co) - center :
                                         normals.lookup(l->v));
  }
  return true;
}


struct ComponentDelta {
  float3 co;
  float3 accumulated = float3(0);
  int count = 0;
};

struct ComponentTransform {
  float3x3 matrix;
  float3 origin;
  float3 delta;
  float factor;
  bool rotate;
};

inline ComponentTransform transform_components(const float3x3 &linear,
                                               const float3x3 &inverse,
                                               const float3x3 &axes,
                                               const float3 &origin,
                                               const float3 &offset,
                                               float angle,
                                               float factor,
                                               int axis)
{
  ComponentTransform op;
  op.origin = origin;
  op.delta = inverse * (axes * offset);
  op.factor = factor;
  op.rotate = angle != 0 || factor != 1;
  if (op.rotate) {
    float3x3 rotation;
    axis_angle_to_mat3(rotation.ptr(), axes[axis], angle);
    op.matrix = inverse * rotation * linear;
  }
  return op;
}

inline void accumulate_component(const ComponentTransform &op,
                                 const float3 &point,
                                 ComponentDelta &out)
{
  const float3 relative = point - op.origin;
  out.co = point;
  float3 delta = op.delta;
  if (op.rotate) {
    delta += op.matrix * (relative * op.factor) - relative;
  }
  out.accumulated += delta;
  out.count++;
}

struct Marker {
  float3 position;
  float3 pixel;
  float2 tail;
};

inline bool project_corner(const float4x4 &proj,
                           const float3 &origin,
                           const float3 &guide,
                           float width,
                           float height,
                           float scale,
                           Marker &marker)
{
  const float4 base = proj * float4(origin, 1.0f);
  const float4 target = proj * float4(guide, 1.0f);
  if (base.w <= 0 || target.w <= 0) {
    return false;
  }
  const float2 delta = (base.xy() / base.w - target.xy() / target.w) * float2(width, height) *
                       0.5f;
  const float length = math::length(delta);
  if (length < 0.5f) {
    return false;
  }
  const float ratio = std::min(1.0f, 18.0f * scale / length);
  const float weight = ratio * base.w / ((1 - ratio) * target.w + ratio * base.w);
  marker.position = math::interpolate(origin, guide, weight);
  const float4 co = proj * float4(marker.position, 1);
  if (co.w <= 0 || math::reduce_max(math::abs(co.xyz())) > co.w) {
    return false;
  }
  marker.pixel = float3(
      (co.x / co.w + 1) * 0.5f * width, (co.y / co.w + 1) * 0.5f * height, co.z / co.w);
  marker.tail = delta * std::min(0.8f * ratio, 11 * scale / length);
  return is_finite_v3(marker.pixel);
}

struct TransferSource {
  Vector<float3> coords;
  Vector<int3> triangles;
  Vector<float3> normals;
};

inline void sample_cb(void *userdata, int index, const float co[3], BVHTreeNearest *nearest)
{
  const auto &source = *static_cast<TransferSource *>(userdata);
  const int3 tri = source.triangles[index];
  float3 p;
  closest_on_tri_to_point_v3(
      p, co, source.coords[tri.x], source.coords[tri.y], source.coords[tri.z]);
  const float d = len_squared_v3v3(co, p);
  if (d < nearest->dist_sq) {
    nearest->dist_sq = d;
    nearest->index = index;
  }
}

inline Map<int, float3> sample_normals(TransferSource &source,
                                       Span<float3> coords,
                                       Span<int3> triangles,
                                       bool uv)
{
  BVHTree *tree = BLI_bvhtree_new(int(source.triangles.size()), 0.0f, 4, 6);
  for (const int i : source.triangles.index_range()) {
    const int3 t = source.triangles[i];
    const float3 p[3] = {source.coords[t.x], source.coords[t.y], source.coords[t.z]};
    BLI_bvhtree_insert(tree, i, p[0], 3);
  }
  BLI_bvhtree_balance(tree);
  Set<int> handled;
  Map<int, float3> result;
  for (const int3 &t : triangles) {
    const float3 center = (coords[t.x] + coords[t.y] + coords[t.z]) / 3.0f;
    for (int i : {t.x, t.y, t.z}) {
      if (!handled.add(i)) {
        continue;
      }
      const float3 point = coords[i];
      const float3 probe = math::interpolate(point, center, 1.0e-4f);
      BVHTreeNearest nearest{};
      nearest.dist_sq = FLT_MAX;
      nearest.index = -1;
      BLI_bvhtree_find_nearest(tree, probe, &nearest, sample_cb, &source);
      if (nearest.index < 0) {
        continue;
      }
      const int3 ids = source.triangles[nearest.index];
      const auto &p = source.coords;
      const auto &n = source.normals;
      float3 location, direction;
      closest_on_tri_to_point_v3(location, point, p[ids.x], p[ids.y], p[ids.z]);
      if (uv && math::distance(location, point) > 2.0e-6f) {
        continue;
      }
      transform_point_by_tri_v3(
          direction, location, n[ids.x], n[ids.y], n[ids.z], p[ids.x], p[ids.y], p[ids.z]);
      if (math::length_squared(direction) >= 1e-12f) {
        result.add(i, direction);
      }
    }
  }
  BLI_bvhtree_free(tree);
  return result;
}
}  // namespace blender::axismeld
