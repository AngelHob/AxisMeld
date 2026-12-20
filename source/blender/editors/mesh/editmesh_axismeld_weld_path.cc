/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <array>
#include <cmath>
#include <utility>

#include "BLI_array.hh"
#include "BLI_map.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_set.hh"

#include "bmesh.hh"
#include "editmesh_axismeld_weld_path.hh"

namespace blender {
namespace {

struct WeldPath {
  Vector<AxisMeldWeldPair> pairs;
  Vector<std::pair<BMEdge *, BMEdge *>> edges;
  Set<BMEdge *> seam;
  Map<BMVert *, float3> positions;
};

/* At a boundary vertex there must be exactly one exit, with consistent face winding.
 * A hidden exit is not an open end. Neither are loose edges or disjoint face fans. */
static BMEdge *boundary_step(BMEdge *edge, const bool forward)
{
  BMVert *v = forward ? edge->l->next->v : edge->l->v;
  if (BM_elem_flag_test(v, BM_ELEM_HIDDEN) || !BM_vert_is_manifold(v)) {
    return nullptr;
  }
  BMEdge *exit = nullptr;
  BMIter iter;
  BMEdge *other;
  BM_ITER_ELEM (other, &iter, v, BM_EDGES_OF_VERT) {
    if (BM_elem_flag_test(other, BM_ELEM_HIDDEN)) {
      return nullptr;
    }
    if (!BM_edge_is_boundary(other)) {
      if (!BM_edge_is_contiguous(other)) {
        return nullptr;
      }
      continue;
    }
    if (other != edge) {
      if (exit || (forward ? other->l->v : other->l->next->v) != v) {
        return nullptr;
      }
      exit = other;
    }
  }
  return exit;
}

static bool add_pair(WeldPath &path, BMVert *a, BMVert *b, const bool center)
{
  if (a == b || path.positions.contains(a) || path.positions.contains(b) ||
      BM_elem_flag_test(b, BM_ELEM_SELECT) || !is_finite_v3(a->co) || !is_finite_v3(b->co))
  {
    return false;
  }
  float3 position;
  if (center) {
    mid_v3_v3v3(position, a->co, b->co);
  }
  else {
    copy_v3_v3(position, b->co);
  }
  if (!is_finite_v3(position)) {
    return false;
  }
  path.positions.add_new(a, position);
  path.positions.add_new(b, position);
  path.pairs.append({a, b});
  return true;
}

static bool collect_pairs(BMEdge *source,
                          BMEdge *target,
                          const int count,
                          const bool center,
                          WeldPath &path)
{
  BMEdge *a = source, *b = target;
  bool closed = false;
  /* Rewind both anchors by exactly the number of selected source edges on this side. */
  for (int i = 0; i < count; i++) {
    BMEdge *prev = boundary_step(a, false);
    if (!prev) {
      return false;
    }
    if (!BM_elem_flag_test(prev, BM_ELEM_SELECT)) {
      break;
    }
    a = prev;
    b = boundary_step(b, true);
    if (!b || BM_elem_flag_test(b, BM_ELEM_SELECT)) {
      return false;
    }
    if (a == source || b == target) {
      if (i + 1 != count || a != source || b != target) {
        return false;
      }
      closed = true;
      break;
    }
    if (i + 1 == count) {
      return false;
    }
  }

  /* The forward walk checks the far end of each edge. Also validate the target start. */
  if (!boundary_step(b, true)) {
    return false;
  }
  for (int i = 0; i < count; i++) {
    if (!BM_elem_flag_test(a, BM_ELEM_SELECT) || BM_elem_flag_test(b, BM_ELEM_SELECT) ||
        !path.seam.add(a) || !path.seam.add(b))
    {
      return false;
    }
    BMVert *a0 = a->l->v, *a1 = a->l->next->v;
    BMVert *b0 = b->l->next->v, *b1 = b->l->v;
    float da[3], db[3];
    sub_v3_v3v3(da, a1->co, a0->co);
    sub_v3_v3v3(db, b1->co, b0->co);
    if (!(dot_v3v3(da, db) > 0.0f) || !add_pair(path, a0, b0, center)) {
      return false;
    }
    path.edges.append({a, b});
    a = boundary_step(a, true);
    b = boundary_step(b, false);
    if (!a || !b) {
      return false;
    }
    if (i + 1 == count) {
      if (closed) {
        return a == source && b == target;
      }
      return !BM_elem_flag_test(a, BM_ELEM_SELECT) && add_pair(path, a1, b1, center);
    }
  }
  return false;
}

static const float *moved(const WeldPath &path, BMVert *v)
{
  if (const float3 *position = path.positions.lookup_ptr(v)) {
    return &position->x;
  }
  return v->co;
}

/* Newell alone can miss a flipped corner of an otherwise correctly oriented quad.
 * Keep the original tessellation fixed while moving every affected vertex together. */
static bool predict_face(const WeldPath &path, BMFace *face, float3 &normal)
{
  if (BM_elem_flag_test(face, BM_ELEM_HIDDEN) || face->len < 3 || face->len > 4096) {
    return false;
  }
  float before[3]{};
  zero_v3(normal);
  bool outside = false;
  BMLoop *loop = BM_FACE_FIRST_LOOP(face);
  do {
    BMVert *a = loop->v, *b = loop->next->v;
    const float *p = moved(path, a), *q = moved(path, b);
    if (!is_finite_v3(p) || equals_v3v3(p, q)) {
      return false;
    }
    outside |= !path.positions.contains(a);
    add_newell_cross_v3_v3v3(before, a->co, b->co);
    add_newell_cross_v3_v3v3(normal, p, q);
  } while ((loop = loop->next) != BM_FACE_FIRST_LOOP(face));

  if (!outside || !is_finite_v3(before) || !is_finite_v3(normal) ||
      !(normalize_v3(before) > 0.0f) || !(normalize_v3(normal) > 0.0f) ||
      !(dot_v3v3(before, normal) > 0.0f))
  {
    return false;
  }
  if (face->len == 3) {
    return true;
  }
  if (!is_finite_v3(face->no) || std::abs(len_squared_v3(face->no) - 1.0f) > 1.0e-4f) {
    return false;
  }
  Array<BMLoop *, BM_DEFAULT_NGON_STACK_SIZE> loops(face->len);
  Array<std::array<uint, 3>, BM_DEFAULT_NGON_STACK_SIZE> tris(face->len - 2);
  BM_face_calc_tessellation(face, false, loops.data(), reinterpret_cast<uint(*)[3]>(tris.data()));
  for (const auto &tri : tris) {
    BMVert *a = loops[tri[0]]->v, *b = loops[tri[1]]->v, *c = loops[tri[2]]->v;
    float old_tri[3], new_tri[3];
    cross_tri_v3(old_tri, a->co, b->co, c->co);
    cross_tri_v3(new_tri, moved(path, a), moved(path, b), moved(path, c));
    if (!(dot_v3v3(old_tri, before) > 0.0f) || !(dot_v3v3(new_tri, normal) > 0.0f) ||
        !(dot_v3v3(old_tri, new_tri) > 0.0f))
    {
      return false;
    }
  }
  return true;
}

static bool path_compatible(const WeldPath &path)
{
  Set<BMVert *> source_neighbors;
  Map<BMFace *, float3> normals;
  Set<BMFace *> source_faces;
  /* Collect the source one-ring first. Never compare every source to every target. */
  for (const bool source : {true, false}) {
    for (const AxisMeldWeldPair &pair : path.pairs) {
      BMVert *v = source ? pair.source : pair.target;
      BMIter iter;
      BMEdge *edge;
      BM_ITER_ELEM (edge, &iter, v, BM_EDGES_OF_VERT) {
        BMVert *other = BM_edge_other_vert(edge, v);
        if (path.positions.contains(other)) {
          if (!path.seam.contains(edge)) {
            return false;
          }
        }
        else if (source) {
          source_neighbors.add(other);
        }
        else if (source_neighbors.contains(other)) {
          return false;
        }
      }
      BMFace *face;
      BM_ITER_ELEM (face, &iter, v, BM_FACES_OF_VERT) {
        if (!source && source_faces.contains(face)) {
          return false;
        }
        if (normals.contains(face)) {
          continue;
        }
        float3 normal;
        if (!predict_face(path, face, normal)) {
          return false;
        }
        normals.add_new(face, normal);
        if (source) {
          source_faces.add(face);
        }
      }
    }
  }
  for (const auto &[a, b] : path.edges) {
    const float3 &na = normals.lookup(a->l->f);
    const float3 &nb = normals.lookup(b->l->f);
    if (dot_v3v3(na, nb) <= -0.999999f) {
      return false;
    }
  }
  return true;
}

}  // namespace

bool axismeld_weld_path(BMesh *bm,
                        BMEdge *source,
                        BMEdge *target,
                        const bool center,
                        Vector<AxisMeldWeldPair> &r_pairs)
{
  r_pairs.clear();
  if (!bm || bm->totedgesel < 2 || !source || !target || !BM_edge_is_boundary(source) ||
      !BM_edge_is_boundary(target) || !BM_elem_flag_test(source, BM_ELEM_SELECT) ||
      BM_elem_flag_test(target, BM_ELEM_SELECT))
  {
    return false;
  }
  WeldPath path;
  if (!collect_pairs(source, target, bm->totedgesel, center, path) || !path_compatible(path)) {
    return false;
  }
  r_pairs = std::move(path.pairs);
  return true;
}

}  // namespace blender
