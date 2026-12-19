/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include "editmesh_axismeld_loop_path.hh"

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

  bool visible(BMEdge *edge) const
  {
    return !BM_elem_flag_test(edge, BM_ELEM_HIDDEN) &&
           !BM_elem_flag_test(edge->v1, BM_ELEM_HIDDEN) &&
           !BM_elem_flag_test(edge->v2, BM_ELEM_HIDDEN) &&
           (!filter.edge || filter.edge(filter.data, edge));
  }

  bool admissible(BMEdge *edge) const
  {
    return edge && visible(edge) && (BM_edge_is_boundary(edge) || BM_edge_is_manifold(edge)) &&
           BM_vert_is_manifold(edge->v1) && BM_vert_is_manifold(edge->v2);
  }

  bool quad(BMLoop *loop) const
  {
    if (loop->f->len != 4 || BM_elem_flag_test(loop->f, BM_ELEM_HIDDEN) ||
        (filter.face && !filter.face(filter.data, loop->f)))
    {
      return false;
    }
    return visible(loop->e) && visible(loop->next->e) && visible(loop->next->next->e) &&
           visible(loop->prev->e);
  }
};

/* Only one visible quad can own this transition, including at a corner. */
static BMLoop *connecting_loop(const Scope &scope, BMEdge *from, BMEdge *to)
{
  BMIter iter;
  BMLoop *loop;
  BMLoop *found = nullptr;
  BM_ITER_ELEM (loop, &iter, from, BM_LOOPS_OF_EDGE) {
    if (scope.quad(loop) && ELEM(to, loop->next->e, loop->next->next->e, loop->prev->e)) {
      if (found) {
        return nullptr;
      }
      found = loop;
    }
  }
  return found;
}

static bool build_ring(const Scope &scope, const Span<BMEdge *> path, Ring &ring, bool &straight)
{
  Set<BMEdge *> edges;
  Set<BMVert *> vertices;
  Set<BMVert *> turns;
  Set<BMFace *> crossed;
  BMEdge *last = nullptr;
  BMVert *side = nullptr;
  for (BMEdge *edge : path) {
    if (!edge) {
      if (!last) {
        return false;
      }
      last = nullptr;
      straight = false;
      continue;
    }
    if (!scope.admissible(edge) || !edges.add(edge)) {
      return false;
    }
    BMVert *corner = nullptr;
    if (!last) {
      if (!scope.quad(edge->l) && !scope.quad(edge->l->radial_next)) {
        return false;
      }
      side = edge->v1;
    }
    else {
      BMLoop *loop = connecting_loop(scope, last, edge);
      if (!loop || !crossed.add(loop->f)) {
        return false;
      }
      if (edge == loop->next->next->e) {
        side = side == loop->v ? loop->prev->v : loop->next->next->v;
      }
      else {
        corner = BM_edge_share_vert(last, edge);
        if (!corner || !turns.add(corner)) {
          return false;
        }
        side = side == corner ? corner : BM_edge_other_vert(edge, corner);
        straight = false;
      }
      const int index = int(ring.edges.size());
      ring.pairs.append(loop);
      ring.pair_indices.append(int2(index - 1, index));
    }
    for (BMVert *vertex : {edge->v1, edge->v2}) {
      if (vertex != corner && !vertices.add(vertex)) {
        return false;
      }
    }
    ring.edges.append(edge);
    ring.reversed.append(side != edge->v1);
    last = edge;
  }
  if (!last) {
    return false;
  }

  /* A third cut edge would switch the native face pattern and invalidate the preview. */
  for (BMLoop *loop : ring.pairs) {
    const int other_edges = int(edges.contains(loop->next->e)) +
                            int(edges.contains(loop->next->next->e)) +
                            int(edges.contains(loop->prev->e));
    if (other_edges != 1) {
      return false;
    }
  }

  Set<BMFace *> exterior;
  for (BMEdge *edge : ring.edges) {
    BMIter iter;
    BMFace *face;
    BM_ITER_ELEM (face, &iter, edge, BM_FACES_OF_EDGE) {
      if (!crossed.contains(face) && exterior.add(face)) {
        ring.boundary_only_faces.append(face);
      }
    }
  }
  ring.seed = ring.edges.first();
  return true;
}

/* At most two non-branching walks start at the last edge. Advance in lockstep
 * so a nearby hover target never requires walking the entire other direction. */
struct Walk {
  BMLoop *loop = nullptr;
  Vector<BMEdge *> suffix;
  Set<BMEdge *> seen;

  bool advance(const Scope &scope, const Set<BMEdge *> &used, BMEdge *target)
  {
    BMLoop *from = loop;
    loop = nullptr;
    if (!from || !scope.quad(from)) {
      return false;
    }
    BMLoop *across = from->next->next;
    BMEdge *edge = across->e;
    if (used.contains(edge) || !seen.add(edge) || !scope.admissible(edge)) {
      return false;
    }
    suffix.append(edge);
    if (edge == target) {
      return true;
    }
    if (across->radial_next != across) {
      loop = across->radial_next;
    }
    return false;
  }
};

}  // namespace

Result partial(BMesh *bm, const Span<BMEdge *> path, const Mask *mask, Ring &ring)
{
  Scope scope;
  Ring result;
  bool straight = true;
  if (!scope.init(bm, mask) || !build_ring(scope, path, result, straight)) {
    ring = Ring{};
    return Result::Invalid;
  }
  if (straight && !mask && !CustomData_has_layer(&bm->vdata, CD_SHAPEKEY)) {
    result.original_vert_count = bm->totvert;
  }
  ring = std::move(result);
  return Result::Ready;
}

bool extend_path(BMesh *bm, BMEdge *target, const Mask *mask, Vector<BMEdge *> &path)
{
  Scope scope;
  if (path.is_empty() || !scope.init(bm, mask) || !scope.admissible(path.last()) ||
      !scope.admissible(target))
  {
    return false;
  }

  Set<BMEdge *> used;
  for (BMEdge *edge : path) {
    if (edge) {
      used.add(edge);
    }
  }
  if (used.contains(target)) {
    return false;
  }
  auto valid = [&](const Vector<BMEdge *> &candidate) {
    Ring ring;
    bool straight = true;
    return build_ring(scope, candidate.as_span(), ring, straight);
  };
  BMEdge *last = path.last();
  if (BM_edge_share_vert_check(last, target)) {
    Vector<BMEdge *> candidate(path);
    candidate.append(target);
    if (!valid(candidate)) {
      return false;
    }
    path = std::move(candidate);
    return true;
  }

  Walk walks[2];
  walks[0].loop = last->l;
  if (last->l->radial_next != last->l) {
    walks[1].loop = last->l->radial_next;
  }
  while (walks[0].loop || walks[1].loop) {
    Vector<BMEdge *> best;
    for (Walk &walk : walks) {
      if (walk.advance(scope, used, target)) {
        Vector<BMEdge *> candidate(path);
        candidate.extend(walk.suffix.as_span());
        if (valid(candidate)) {
          if (!best.is_empty()) {
            return false;
          }
          best = std::move(candidate);
        }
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
