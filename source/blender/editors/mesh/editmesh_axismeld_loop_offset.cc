/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include "editmesh_axismeld_loop_offset.hh"

#include <algorithm>
#include <cmath>

#include "BLI_map.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_set.hh"

#include "BKE_customdata.hh"

#include "ED_axismeld_isolate.hh"

#include "bmesh.hh"

namespace blender::ed::mesh::isolate::loopcut {
namespace {

struct Scope {
  BMWalkFilter filter{};

  bool init(BMesh *bm, const Mask *mask)
  {
    if (!bm) {
      return false;
    }
    if (mask) {
      if (bm->totedge != mask->edges.size() || bm->totface != mask->faces.size()) {
        return false;
      }
      BM_mesh_elem_index_ensure(bm, BM_EDGE | BM_FACE);
      filter = walk_filter(mask);
    }
    return true;
  }

  bool visible(const BMEdge *edge) const
  {
    const float length_sq = len_squared_v3v3(edge->v1->co, edge->v2->co);
    return length_sq > 0.0f && std::isfinite(length_sq) && !BM_elem_flag_test(edge, BM_ELEM_HIDDEN) &&
           !BM_elem_flag_test(edge->v1, BM_ELEM_HIDDEN) &&
           !BM_elem_flag_test(edge->v2, BM_ELEM_HIDDEN) &&
           (!filter.edge || filter.edge(filter.data, edge));
  }

  bool quad(BMLoop *l) const
  {
    if (l->f->len != 4 || BM_elem_flag_test(l->f, BM_ELEM_HIDDEN) ||
        (filter.face && !filter.face(filter.data, l->f)))
    {
      return false;
    }
    const float area = BM_face_calc_area(l->f);
    if (!(area > 0.0f) || !std::isfinite(area)) {
      return false;
    }
    for (BMEdge *e : {l->prev->e, l->next->e, l->next->next->e}) {
      if (!visible(e) || !(BM_edge_is_boundary(e) || BM_edge_is_contiguous(e))) {
        return false;
      }
    }
    return true;
  }

  bool center(BMEdge *edge) const
  {
    return edge && visible(edge) && BM_edge_is_contiguous(edge) &&
           BM_vert_is_manifold(edge->v1) && BM_vert_is_manifold(edge->v2) &&
           quad(edge->l) && quad(edge->l->radial_next);
  }
};

/* Match BMW_EDGELOOP's two fan steps, without its n-gon hub or boundary alternatives. */
static BMEdge *continuation(BMEdge *edge, BMVert *at)
{
  if (BM_vert_is_boundary(at) || !BM_vert_edge_count_is_equal(at, 4)) {
    return nullptr;
  }
  BMLoop *side = BM_loop_other_edge_loop(edge->l, at);
  if (!BM_edge_is_contiguous(side->e)) {
    return nullptr;
  }
  return BM_loop_other_edge_loop(side->radial_next, at)->e;
}

static bool build_strip(const Scope &scope, BMEdge *seed, const Span<BMEdge *> path, Ring &ring)
{
  Set<BMEdge *> centers;
  Set<BMVert *> vertices;
  Set<BMFace *> crossed;
  Map<BMEdge *, int> indices;
  Set<BMVert *> outer;
  BMEdge *previous = nullptr;
  BMVert *joint = nullptr;

  /* One physical transverse edge has exactly one split, even when both adjacent
   * center faces use it. Its outer endpoint cannot belong to another rail. */
  auto rail_index = [&](BMEdge *rail, BMVert *inside) -> int {
    const bool reverse = rail->v2 == inside;
    if (const int *known = indices.lookup_ptr(rail)) {
      return ring.reversed[*known] == reverse ? *known : -1;
    }
    BMVert *outside = BM_edge_other_vert(rail, inside);
    if (!outer.add(outside) || !BM_vert_is_manifold(outside)) {
      return -1;
    }
    const int index = int(ring.edges.size());
    indices.add_new(rail, index);
    ring.edges.append(rail);
    ring.reversed.append(reverse);
    return index;
  };

  for (BMEdge *edge : path) {
    if (!edge) {
      if (!previous) {
        return false;
      }
      previous = nullptr;
      joint = nullptr;
      continue;
    }
    if (!centers.add(edge) || !scope.center(edge)) {
      return false;
    }
    if (previous) {
      BMVert *at = BM_edge_share_vert(previous, edge);
      if (!at || at == joint || continuation(previous, at) != edge) {
        return false;
      }
      joint = at;
    }
    vertices.add(edge->v1);
    vertices.add(edge->v2);
    for (BMLoop *loop : {edge->l, edge->l->radial_next}) {
      if (!crossed.add(loop->f)) {
        return false;
      }
      const int a = rail_index(loop->prev->e, loop->v);
      const int b = rail_index(loop->next->e, loop->next->v);
      if (a < 0 || b < 0 || a == b) {
        return false;
      }
      ring.pairs.append(loop->prev);
      ring.pair_indices.append(int2(a, b));
      if (edge == seed && loop == edge->l) {
        ring.seed = ring.edges[loop->v == edge->v1 ? a : b];
      }
    }
    previous = edge;
  }
  if (!previous || !ring.seed || ring.edges.size() != vertices.size() * 2) {
    return false;
  }

  /* Also check closures and joins across an explicit omission. A regular center
   * vertex owns two rails and no more than two opposite center edges. */
  for (BMVert *vertex : vertices) {
    if (outer.contains(vertex)) {
      return false;
    }
    BMIter iter;
    BMEdge *edge;
    BMEdge *first = nullptr;
    BM_ITER_ELEM (edge, &iter, vertex, BM_EDGES_OF_VERT) {
      if (centers.contains(edge)) {
        if (first && continuation(first, vertex) != edge) {
          return false;
        }
        first = edge;
      }
    }
  }

  Set<BMFace *> exterior;
  for (BMEdge *rail : ring.edges) {
    BMIter iter;
    BMFace *face;
    BM_ITER_ELEM (face, &iter, rail, BM_FACES_OF_EDGE) {
      if (!crossed.contains(face) && exterior.add(face)) {
        ring.boundary_only_faces.append(face);
      }
    }
  }
  return true;
}

struct Arm {
  BMEdge *edge = nullptr;
  BMVert *end = nullptr;
  Vector<BMEdge *> steps;
  Set<BMEdge *> seen;

  void start(BMEdge *seed, BMVert *vertex)
  {
    edge = seed;
    end = vertex;
  }

  bool advance(const Scope &scope, const Set<BMEdge *> &blocked, const Set<BMEdge *> *allowed)
  {
    BMEdge *next = continuation(edge, end);
    if (!next || blocked.contains(next) || (allowed && !allowed->contains(next)) ||
        !seen.add(next) || !scope.center(next))
    {
      edge = nullptr;
      return false;
    }
    steps.append(next);
    end = BM_edge_other_vert(next, end);
    edge = next;
    return true;
  }
};

}  // namespace

Result offset_strip(BMesh *bm,
                    BMEdge *seed,
                    const Span<BMEdge *> path,
                    const Mask *mask,
                    Ring &ring)
{
  Scope scope;
  Ring result;
  if (!seed || !scope.init(bm, mask) || !build_strip(scope, seed, path, result)) {
    ring = Ring{};
    return Result::Invalid;
  }
  if (!mask && !CustomData_has_layer(&bm->vdata, CD_SHAPEKEY)) {
    result.original_vert_count = bm->totvert;
  }
  ring = std::move(result);
  return Result::Ready;
}

Result offset_path(BMesh *bm, BMEdge *seed, const Mask *mask, Vector<BMEdge *> &path)
{
  Scope scope;
  if (!scope.init(bm, mask) || !scope.center(seed)) {
    return Result::Invalid;
  }

  Set<BMEdge *> candidates;
  BMWalker walker;
  BMW_init(&walker,
           bm,
           BMW_EDGELOOP,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_FLAG_TEST_HIDDEN,
           BMW_NIL_LAY,
           BMW_DELIMIT_NONE);
  if (mask) {
    walker.loop_filter = &scope.filter;
  }
  for (BMEdge *edge = static_cast<BMEdge *>(BMW_begin(&walker, seed)); edge;
       edge = static_cast<BMEdge *>(BMW_step(&walker)))
  {
    candidates.add(edge);
  }
  BMW_end(&walker);
  if (!candidates.contains(seed)) {
    return Result::Invalid;
  }

  /* The native walker can rewind. Reconstruct seed order explicitly, cutting
   * off either arm where the second side ceases to be a visible quad strip. */
  Set<BMEdge *> occupied;
  occupied.add(seed);
  Arm left, right;
  left.start(seed, seed->v1);
  right.start(seed, seed->v2);
  while (right.advance(scope, occupied, &candidates)) {
    occupied.add(right.edge);
  }
  while (left.advance(scope, occupied, &candidates)) {
    occupied.add(left.edge);
  }
  std::reverse(left.steps.begin(), left.steps.end());
  left.steps.append(seed);
  left.steps.extend(right.steps.as_span());
  Ring strip;
  if (!build_strip(scope, seed, left.steps.as_span(), strip)) {
    return Result::Invalid;
  }
  path = std::move(left.steps);
  return Result::Ready;
}

bool extend_offset(BMesh *bm, BMEdge *target, const Mask *mask, Vector<BMEdge *> &path)
{
  Scope scope;
  if (path.is_empty() || !scope.init(bm, mask) || !scope.center(target) ||
      !scope.center(path.last()))
  {
    return false;
  }

  Set<BMEdge *> occupied;
  for (BMEdge *edge : path) {
    if (edge) {
      occupied.add(edge);
    }
  }
  if (occupied.contains(target)) {
    return false;
  }

  /* Each direction is non-branching. Test both at the same distance before
   * accepting a candidate, so an antipodal target cannot choose an arbitrary arc. */
  Arm arms[2];
  arms[0].start(path.last(), path.last()->v1);
  arms[1].start(path.last(), path.last()->v2);
  while (arms[0].edge || arms[1].edge) {
    Vector<BMEdge *> best;
    for (Arm &arm : arms) {
      if (!arm.edge || !arm.advance(scope, occupied, nullptr) || arm.edge != target) {
        continue;
      }
      arm.edge = nullptr;
      Vector<BMEdge *> candidate(path);
      candidate.extend(arm.steps.as_span());
      Ring strip;
      if (build_strip(scope, path.first(), candidate.as_span(), strip)) {
        if (!best.is_empty()) {
          return false;
        }
        best = std::move(candidate);
      }
    }
    if (!best.is_empty()) {
      path = std::move(best);
      return true;
    }
  }
  return false;
}

}  // namespace blender::ed::mesh::isolate::loopcut
