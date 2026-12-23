/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-FileCopyrightText: Brandon Gutowski
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * Quad Draw boundary behavior adapted from quad_geometry.py; see its source attribution.
 */
#include <Python.h>

#include "BLI_kdopbvh.hh"
#include "BLI_kdtree.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_rotation_c.hh"
#include <algorithm>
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

#include "../mathutils/mathutils.hh"
#include "bmesh.hh"
#include "bmesh_py_types.hh"

#include "bmesh_py_axismeld_kernels.hh"

namespace blender::axismeld {

using Positions = Map<BMVert *, float3>;

static bool hidden(const auto *elem)
{
  return BM_elem_flag_test(elem, BM_ELEM_HIDDEN);
}

static Positions quad_relax(const Map<BMVert *, float> &weights,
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

static bool regular(BMVert *v, bool end, bool boundary)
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
static bool chain(Span<BMEdge *> edges, Vector<BMVert *> &path, bool walk)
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

static Vector<BMEdge *> adjacent_loop(BMesh *bm, Span<BMEdge *> edges, bool right)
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

static bool face_check(const Positions &changes, bool flow)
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

static bool flow_support(BMVert *v)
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

static const char *edge_flow(Span<BMEdge *> edges, float strength, Positions &result)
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

static const char *flip_mesh(BMesh *bm, int axis, Positions &changes)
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

static const char *mirror_normals(Span<MirrorCorner> corners,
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

static bool edge_directions(BMesh *bm, bool small, Directions &result)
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

static bool face_directions(BMesh *bm, StringRef action, Directions &directions)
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

}  // namespace blender::axismeld

namespace blender {
namespace {

static PyObject *error(const char *message)
{
  if (!PyErr_Occurred()) {
    PyErr_SetString(PyExc_ValueError, message);
  }
  return nullptr;
}

static BMesh *mesh_from(PyObject *obj)
{
  return BPy_BMesh_Check(obj) ? reinterpret_cast<BPy_BMesh *>(obj)->bm : nullptr;
}

static bool vectors_to_dict(PyObject *out, PyObject *key, const float3 &value)
{
  if (!key) {
    return false;
  }
  PyObject *point = Vector_CreatePyObject(value, 3, nullptr);
  const bool ok = point && PyDict_SetItem(out, key, point) == 0;
  Py_DECREF(key);
  Py_XDECREF(point);
  return ok;
}

static PyObject *points_to_py(BMesh *bm, const axismeld::Positions &positions)
{
  PyObject *out = PyDict_New();
  if (!out) {
    return nullptr;
  }
  for (auto item : positions.items()) {
    if (!vectors_to_dict(out, BPy_BMVert_CreatePyObject(bm, item.key), item.value)) {
      Py_DECREF(out);
      return nullptr;
    }
  }
  return out;
}

static PyObject *py_relax(PyObject *, PyObject *args)
{
  PyObject *weights, *positions;
  float strength;
  if (!PyArg_ParseTuple(
          args, "O!fO!", &PyDict_Type, &weights, &strength, &PyDict_Type, &positions))
  {
    return nullptr;
  }
  BMesh *bm = nullptr;
  if (!std::isfinite(strength)) {
    return error("Invalid relax strength");
  }
  Map<BMVert *, float> factors;
  axismeld::Positions coords;
  for (PyObject *dict : {positions, weights}) {
    Py_ssize_t pos = 0;
    PyObject *key, *value;
    while (PyDict_Next(dict, &pos, &key, &value)) {
      if (!BPy_BMVert_Check(key)) {
        return error("Expected BMVert keys");
      }
      auto *item = reinterpret_cast<BPy_BMVert *>(key);
      if (!item->bm || !item->v || (bm && item->bm != bm)) {
        return error("Expected live vertices of one mesh");
      }
      bm = item->bm;
      if (dict == weights) {
        const float w = float(PyFloat_AsDouble(value));
        if (PyErr_Occurred()) {
          return nullptr;
        }
        if (!std::isfinite(w)) {
          return error("Invalid relax weight");
        }
        factors.add(item->v, w);
      }
      else {
        float3 p;
        if (mathutils_array_parse(p, 3, 3, value, "position") < 0) {
          return nullptr;
        }
        if (!is_finite_v3(p)) {
          return error("Invalid relax position");
        }
        coords.add(item->v, p);
      }
    }
  }
  return points_to_py(bm, axismeld::quad_relax(factors, strength, coords));
}

static bool read_edges(BMesh *bm, PyObject *items, Vector<BMEdge *> &edges)
{
  Set<BMEdge *> seen;
  for (Py_ssize_t i = 0; i < PyTuple_GET_SIZE(items); i++) {
    PyObject *item = PyTuple_GET_ITEM(items, i);
    if (!BPy_BMEdge_Check(item)) {
      return false;
    }
    auto *edge = reinterpret_cast<BPy_BMEdge *>(item);
    if (!edge->bm || edge->bm != bm || !edge->e) {
      return false;
    }
    if (seen.add(edge->e)) {
      edges.append(edge->e);
    }
  }
  return true;
}

static PyObject *py_flow(PyObject *, PyObject *args)
{
  PyObject *obj, *items;
  float strength;
  if (!PyArg_ParseTuple(args, "OO!f", &obj, &PyTuple_Type, &items, &strength)) {
    return nullptr;
  }
  BMesh *bm = mesh_from(obj);
  Vector<BMEdge *> edges;
  if (!bm || !read_edges(bm, items, edges)) {
    return error("Expected live edges on the given mesh");
  }
  axismeld::Positions changes;
  if (const char *issue = axismeld::edge_flow(edges, strength, changes)) {
    return error(issue);
  }
  return points_to_py(bm, changes);
}

static PyObject *py_adjacent(PyObject *, PyObject *args)
{
  PyObject *obj, *items;
  int right;
  if (!PyArg_ParseTuple(args, "OO!p", &obj, &PyTuple_Type, &items, &right)) {
    return nullptr;
  }
  BMesh *bm = mesh_from(obj);
  Vector<BMEdge *> edges;
  if (!bm || !read_edges(bm, items, edges)) {
    return error("Expected live edges on the given mesh");
  }
  auto target = axismeld::adjacent_loop(bm, edges, right);
  if (target.is_empty()) {
    Py_RETURN_NONE;
  }
  PyObject *out = PyList_New(target.size());
  if (!out) {
    return nullptr;
  }
  for (const int i : target.index_range()) {
    PyObject *edge = BPy_BMEdge_CreatePyObject(bm, target[i]);
    if (!edge) {
      Py_DECREF(out);
      return nullptr;
    }
    PyList_SET_ITEM(out, i, edge);
  }
  return out;
}

static PyObject *py_flip(PyObject *, PyObject *args)
{
  PyObject *obj;
  int axis;
  if (!PyArg_ParseTuple(args, "Oi", &obj, &axis)) {
    return nullptr;
  }
  BMesh *bm = mesh_from(obj);
  if (!bm || axis < 0 || axis > 2) {
    return error("Expected a live mesh and axis 0, 1 or 2");
  }
  axismeld::Positions changes;
  if (const char *issue = axismeld::flip_mesh(bm, axis, changes)) {
    return error(issue);
  }
  return points_to_py(bm, changes);
}

static PyObject *py_mirror(PyObject *, PyObject *args)
{
  PyObject *items, *locked;
  int axis, reverse;
  if (!PyArg_ParseTuple(args, "O!Oip", &PyList_Type, &items, &locked, &axis, &reverse)) {
    return nullptr;
  }
  if (!PyAnySet_Check(locked) || axis < 0 || axis > 2 || PyList_GET_SIZE(items) > INT_MAX) {
    return error("Invalid mirror inputs");
  }
  Vector<axismeld::MirrorCorner> corners;
  corners.reserve(PyList_GET_SIZE(items));
  for (Py_ssize_t i = 0; i < PyList_GET_SIZE(items); i++) {
    PyObject *row = PyList_GET_ITEM(items, i);
    axismeld::MirrorCorner corner;
    if (!PyTuple_Check(row) || PyTuple_GET_SIZE(row) != 4 ||
        mathutils_array_parse(corner.point, 3, 3, PyTuple_GET_ITEM(row, 1), "point") < 0 ||
        mathutils_array_parse(corner.center, 3, 3, PyTuple_GET_ITEM(row, 2), "center") < 0)
    {
      return error("Invalid mirror corner");
    }
    const int selected = PyObject_IsTrue(PyTuple_GET_ITEM(row, 3));
    const int stored = PySet_Contains(locked, PyTuple_GET_ITEM(row, 0));
    if (selected < 0 || stored < 0) {
      return nullptr;
    }
    corner.source = selected && stored;
    corners.append(corner);
  }
  Map<int, int> pairs;
  if (const char *issue = axismeld::mirror_normals(corners, axis, reverse, pairs)) {
    return error(issue);
  }
  PyObject *out = PyList_New(pairs.size());
  if (!out) {
    return nullptr;
  }
  int index = 0;
  for (auto pair : pairs.items()) {
    PyObject *row = Py_BuildValue("(ii)", pair.key, pair.value);
    if (!row) {
      Py_DECREF(out);
      return nullptr;
    }
    PyList_SET_ITEM(out, index++, row);
  }
  return out;
}

static PyObject *py_box(PyObject *, PyObject *args)
{
  PyObject *visible;
  double a, b, x, y;
  if (!PyArg_ParseTuple(args, "O!dddd", &PyDict_Type, &visible, &a, &b, &x, &y)) {
    return nullptr;
  }
  if (!(std::isfinite(a) && std::isfinite(b) && std::isfinite(x) && std::isfinite(y))) {
    return error("Invalid box corners");
  }
  PyObject *out = PySet_New(nullptr);
  if (!out) {
    return nullptr;
  }
  const auto xx = std::minmax(a, x), yy = std::minmax(b, y);
  Py_ssize_t pos = 0;
  PyObject *key, *pixel;
  while (PyDict_Next(visible, &pos, &key, &pixel)) {
    double px, py, z;
    if (!PyTuple_Check(pixel) || !PyArg_ParseTuple(pixel, "ddd", &px, &py, &z) ||
        !(std::isfinite(px) && std::isfinite(py) && std::isfinite(z)))
    {
      Py_DECREF(out);
      return error("Invalid projected corner");
    }
    if (xx.first <= px && px <= xx.second && yy.first <= py && py <= yy.second &&
        PySet_Add(out, key) < 0)
    {
      Py_DECREF(out);
      return nullptr;
    }
  }
  return out;
}

static PyObject *py_normals(PyObject *, PyObject *args)
{
  PyObject *obj;
  const char *mode;
  if (!PyArg_ParseTuple(args, "Os", &obj, &mode)) {
    return nullptr;
  }
  BMesh *bm = mesh_from(obj);
  if (BPy_BMLoop_Check(obj)) {
    bm = reinterpret_cast<BPy_BMLoop *>(obj)->bm;
  }
  StringRef action(mode);
  const bool edge = ELEM(action, "SMALL_FACE", "LARGE_FACE");
  if (!bm || (!edge && !ELEM(action, "SMOOTH", "BEVEL", "INFLATE", "FLAT"))) {
    return error("Invalid normal operation");
  }
  axismeld::Directions directions;
  if (!(edge ? axismeld::edge_directions(bm, action == "SMALL_FACE", directions) :
               axismeld::face_directions(bm, action, directions)))
  {
    return error("The selected geometry has no unique normal direction");
  }
  PyObject *out = PyDict_New();
  if (!out) {
    return nullptr;
  }
  for (auto item : directions.items()) {
    if (!vectors_to_dict(out, BPy_BMLoop_CreatePyObject(bm, item.key), item.value)) {
      Py_DECREF(out);
      return nullptr;
    }
  }
  return out;
}

}  // namespace

namespace axismeld {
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

static ComponentTransform transform_components(const float3x3 &linear,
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

static void accumulate_component(const ComponentTransform &op,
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

static bool project_corner(const float4x4 &proj,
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

static void sample_cb(void *userdata, int index, const float co[3], BVHTreeNearest *nearest)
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

static Map<int, float3> sample_normals(TransferSource &source,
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
}  // namespace axismeld

namespace {
template<int N>
static bool read_matrix(PyObject *rows, MatBase<float, N, N> &out, bool transpose = false)
{
  if (!PyTuple_Check(rows) || PyTuple_GET_SIZE(rows) != N) {
    return false;
  }
  for (int i = 0; i < N; i++) {
    if (mathutils_array_parse(out[i], N, N, PyTuple_GET_ITEM(rows, i), "matrix") < 0) {
      return false;
    }
    for (int j = 0; j < N; j++) {
      if (!std::isfinite(out[i][j])) {
        return false;
      }
    }
  }
  if (!transpose) {
    out = math::transpose(out);
  }
  return true;
}

static PyObject *py_transform(PyObject *, PyObject *args)
{
  PyObject *rows, *matrix, *offset;
  float angle, factor;
  int axis, pivot;
  if (!PyArg_ParseTuple(args,
                        "O!OOffii",
                        &PyTuple_Type,
                        &rows,
                        &matrix,
                        &offset,
                        &angle,
                        &factor,
                        &axis,
                        &pivot))
  {
    return nullptr;
  }
  float3x3 linear, inverse;
  float3 delta;
  if (!std::isfinite(angle) || !std::isfinite(factor) || axis < 0 || axis > 2 || pivot < -1 ||
      pivot > 1 || !read_matrix(matrix, linear) || !invert_m3_m3(inverse.ptr(), linear.ptr()) ||
      mathutils_array_parse(delta, 3, 3, offset, "offset") < 0 || !is_finite_v3(delta))
  {
    return error("Invalid component transformation");
  }
  Map<PyObject *, axismeld::ComponentDelta> results;
  BMesh *bm = nullptr;
  for (Py_ssize_t i = 0; i < PyTuple_GET_SIZE(rows); i++) {
    PyObject *row = PyTuple_GET_ITEM(rows, i);
    if (!PyTuple_Check(row) || PyTuple_GET_SIZE(row) != 5) {
      return error("Invalid component row");
    }
    PyObject *verts = PyTuple_GET_ITEM(row, 1), *coords = PyTuple_GET_ITEM(row, 2);
    if (!PyTuple_Check(verts) || !PyTuple_Check(coords) ||
        PyTuple_GET_SIZE(verts) != PyTuple_GET_SIZE(coords) || pivot >= PyTuple_GET_SIZE(coords))
    {
      return error("Invalid component coordinates");
    }
    float3 origin;
    float3x3 axes;
    PyObject *center = pivot < 0 ? PyTuple_GET_ITEM(row, 3) : PyTuple_GET_ITEM(coords, pivot);
    if (mathutils_array_parse(origin, 3, 3, center, "origin") < 0 ||
        !read_matrix(PyTuple_GET_ITEM(row, 4), axes, true))
    {
      return error("Invalid component frame");
    }
    const auto op = axismeld::transform_components(
        linear, inverse, axes, origin, delta, angle, factor, axis);
    for (Py_ssize_t j = 0; j < PyTuple_GET_SIZE(verts); j++) {
      PyObject *vert = PyTuple_GET_ITEM(verts, j);
      if (!BPy_BMVert_Check(vert)) {
        return error("Expected a vertex");
      }
      auto *wrapper = reinterpret_cast<BPy_BMVert *>(vert);
      if (!wrapper->bm || !wrapper->v || (bm && bm != wrapper->bm)) {
        return error("Expected live vertices of one mesh");
      }
      bm = wrapper->bm;
      float3 p;
      if (mathutils_array_parse(p, 3, 3, PyTuple_GET_ITEM(coords, j), "point") < 0) {
        return nullptr;
      }
      axismeld::accumulate_component(op, p, results.lookup_or_add_default(vert));
    }
  }
  PyObject *out = PyList_New(0);
  if (!out) {
    return nullptr;
  }
  for (auto item : results.items()) {
    const auto &value = item.value;
    const float3 point = value.co + value.accumulated / float(value.count);
    if (!is_finite_v3(point)) {
      Py_DECREF(out);
      return error("Invalid transformed coordinate");
    }
    if (point != value.co) {
      PyObject *row = Py_BuildValue("(O(fff)(fff))",
                                    item.key,
                                    value.co.x,
                                    value.co.y,
                                    value.co.z,
                                    point.x,
                                    point.y,
                                    point.z);
      if (!row || PyList_Append(out, row) < 0) {
        Py_XDECREF(row);
        Py_DECREF(out);
        return nullptr;
      }
      Py_DECREF(row);
    }
  }
  return out;
}

static PyObject *py_project(PyObject *, PyObject *args)
{
  PyObject *markers, *matrix;
  float w, h, scale;
  if (!PyArg_ParseTuple(args, "O!Offf", &PyDict_Type, &markers, &matrix, &w, &h, &scale)) {
    return nullptr;
  }
  float4x4 proj;
  if (!(w > 0 && h > 0 && scale > 0 && std::isfinite(w) && std::isfinite(h) &&
        std::isfinite(scale)) ||
      !read_matrix(matrix, proj))
  {
    return error("Invalid view matrix");
  }
  PyObject *out = PyList_New(0);
  if (!out) {
    return nullptr;
  }
  Py_ssize_t pos = 0;
  PyObject *key, *value;
  while (PyDict_Next(markers, &pos, &key, &value)) {
    float3 origin, guide;
    if (!PyTuple_Check(value) || PyTuple_GET_SIZE(value) != 3 ||
        mathutils_array_parse(guide, 3, 3, PyTuple_GET_ITEM(value, 0), "guide") < 0 ||
        mathutils_array_parse(origin, 3, 3, PyTuple_GET_ITEM(value, 2), "origin") < 0)
    {
      Py_DECREF(out);
      return error("Invalid marker coordinates");
    }
    axismeld::Marker marker;
    if (!axismeld::project_corner(proj, origin, guide, w, h, scale, marker)) {
      continue;
    }
    PyObject *row = Py_BuildValue("(OON(fff)(ff))",
                                  key,
                                  PyTuple_GET_ITEM(value, 1),
                                  Vector_CreatePyObject(marker.position, 3, nullptr),
                                  marker.pixel.x,
                                  marker.pixel.y,
                                  marker.pixel.z,
                                  marker.tail.x,
                                  marker.tail.y);
    if (!row || PyList_Append(out, row) < 0) {
      Py_XDECREF(row);
      Py_DECREF(out);
      return nullptr;
    }
    Py_DECREF(row);
  }
  return out;
}

static PyObject *py_pick(PyObject *, PyObject *args)
{
  PyObject *visible, *grid;
  double x, y, radius;
  if (!PyArg_ParseTuple(
          args, "O!O!ddd", &PyDict_Type, &visible, &PyDict_Type, &grid, &x, &y, &radius))
  {
    return nullptr;
  }
  if (!(radius > 0 && std::isfinite(radius) && std::abs(x / radius) < INT_MAX - 2 &&
        std::abs(y / radius) < INT_MAX - 2))
  {
    return error("Invalid pick position");
  }
  const int col = int(std::floor(x / radius)), row = int(std::floor(y / radius));
  PyObject *best = nullptr;
  double best_d = radius * radius, best_z = FLT_MAX;
  for (int i = col - 1; i <= col + 1; i++) {
    for (int j = row - 1; j <= row + 1; j++) {
      PyObject *cell = Py_BuildValue("(ii)", i, j);
      if (!cell) {
        return nullptr;
      }
      PyObject *keys = PyDict_GetItem(grid, cell);
      Py_DECREF(cell);
      if (!keys || !PyList_Check(keys)) {
        continue;
      }
      for (Py_ssize_t k = 0; k < PyList_GET_SIZE(keys); k++) {
        PyObject *key = PyList_GET_ITEM(keys, k);
        PyObject *pixel = PyDict_GetItem(visible, key);
        double px, py, z;
        if (!pixel || !PyTuple_Check(pixel) || !PyArg_ParseTuple(pixel, "ddd", &px, &py, &z) ||
            !(std::isfinite(px) && std::isfinite(py) && std::isfinite(z)))
        {
          return error("Invalid projected corner");
        }
        const double d = (px - x) * (px - x) + (py - y) * (py - y);
        if (d < best_d ||
            (d == best_d && (!best || z < best_z ||
                             (z == best_z && PyObject_RichCompareBool(key, best, Py_LT) > 0))))
        {
          best = key;
          best_d = d;
          best_z = z;
        }
      }
    }
  }
  if (PyErr_Occurred()) {
    return nullptr;
  }
  return Py_NewRef(best ? best : Py_None);
}

static bool read_points(PyObject *items, Vector<float3> &points)
{
  if (!PyList_Check(items)) {
    return false;
  }
  points.reserve(PyList_GET_SIZE(items));
  for (Py_ssize_t i = 0; i < PyList_GET_SIZE(items); i++) {
    float3 p;
    if (mathutils_array_parse(p, 3, 3, PyList_GET_ITEM(items, i), "coordinates") < 0 ||
        !is_finite_v3(p))
    {
      return false;
    }
    points.append(p);
  }
  return true;
}

static bool read_triangles(PyObject *items, Vector<int3> &triangles, int64_t size)
{
  if (!PyList_Check(items) || PyList_GET_SIZE(items) > INT_MAX) {
    return false;
  }
  for (Py_ssize_t i = 0; i < PyList_GET_SIZE(items); i++) {
    int3 t;
    PyObject *tri = PyList_GET_ITEM(items, i);
    if (!PyTuple_Check(tri) || !PyArg_ParseTuple(tri, "iii", &t.x, &t.y, &t.z) ||
        math::reduce_min(t) < 0 || math::reduce_max(t) >= size)
    {
      return false;
    }
    triangles.append(t);
  }
  return true;
}

static PyObject *py_transfer(PyObject *, PyObject *args)
{
  PyObject *src, *src_tris, *normals, *dst, *dst_tris;
  int uv;
  if (!PyArg_ParseTuple(args, "OOOOOp", &src, &src_tris, &normals, &dst, &dst_tris, &uv)) {
    return nullptr;
  }
  axismeld::TransferSource source;
  Vector<float3> coords;
  Vector<int3> triangles;
  if (!read_points(src, source.coords) || !read_points(normals, source.normals) ||
      source.coords.size() != source.normals.size() || !read_points(dst, coords) ||
      !read_triangles(src_tris, source.triangles, source.coords.size()) ||
      source.triangles.is_empty() || !read_triangles(dst_tris, triangles, coords.size()))
  {
    return error("Invalid normal sampling geometry");
  }
  auto result = axismeld::sample_normals(source, coords, triangles, uv);
  PyObject *out = PyDict_New();
  if (!out) {
    return nullptr;
  }
  for (auto item : result.items()) {
    if (!vectors_to_dict(out, PyLong_FromLong(item.key), item.value)) {
      Py_DECREF(out);
      return nullptr;
    }
  }
  return out;
}
}  // namespace

int BPy_axismeld_add_kernels(PyObject *module)
{
  static PyMethodDef methods[] = {
      {"axismeld_transform_components",
       py_transform,
       METH_VARARGS,
       "Plan component transformations."},
      {"axismeld_mirror_corners",
       py_mirror,
       METH_VARARGS,
       "Find unique reflected face-corner pairs."},
      {"axismeld_box_corners", py_box, METH_VARARGS, "Box select visible corner markers."},
      {"axismeld_project_corners", py_project, METH_VARARGS, "Project vertex-face markers."},
      {"axismeld_pick_corner", py_pick, METH_VARARGS, "Pick the nearest visible corner."},
      {"axismeld_sample_normals",
       py_transfer,
       METH_VARARGS,
       "Sample normals on the nearest triangles."},
      {"axismeld_quad_relax",
       py_relax,
       METH_VARARGS,
       "Plan weighted Quad Draw relaxation without changing the mesh."},
      {"axismeld_edge_flow", py_flow, METH_VARARGS, "Plan edge flow on one regular strip."},
      {"axismeld_pick_walk_loop",
       py_adjacent,
       METH_VARARGS,
       "Return adjacent loop edges or None."},
      {"axismeld_flip_mesh", py_flip, METH_VARARGS, "Plan a symmetric topology flip."},
      {"axismeld_face_directions", py_normals, METH_VARARGS, "Compute per-loop face normals."},
      {nullptr, nullptr, 0, nullptr}};
  return PyModule_AddFunctions(module, methods);
}
}  // namespace blender
