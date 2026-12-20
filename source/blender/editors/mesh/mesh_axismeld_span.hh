/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "BLI_set.hh"
#include "BLI_vector.hh"

#include "ED_axismeld_isolate.hh"

#include "bmesh.hh"

namespace blender::ed::mesh {
namespace span_detail {

template<typename T> inline BMElem *element(T *item)
{
  return reinterpret_cast<BMElem *>(item);
}

inline bool quad_edge(BMEdge *edge)
{
  return edge->l && (BM_edge_is_boundary(edge) || BM_edge_is_contiguous(edge)) &&
         edge->l->f->len == 4 && edge->l->radial_next->f->len == 4;
}

/* As in AxisMeldLoopStep: opposite disk edge inside, straight boundary only at degree 3.
 * A hidden side branch is not a hole in the disk. Check visibility on the actual path. */
inline bool regular(BMVert *vert)
{
  if (BM_elem_flag_test(vert, BM_ELEM_HIDDEN) || BM_vert_edge_count_is_over(vert, 4) ||
      !BM_vert_is_manifold(vert))
  {
    return false;
  }
  int degree = 0, boundary = 0;
  BMIter iter;
  BMEdge *edge;
  BM_ITER_ELEM (edge, &iter, vert, BM_EDGES_OF_VERT) {
    if (!quad_edge(edge)) {
      return false;
    }
    degree++;
    boundary += BM_edge_is_boundary(edge);
  }
  return boundary == 0 ? degree == 4 : (boundary == 2 && (degree == 2 || degree == 3));
}

inline BMEdge *opposite(BMVert *vert, BMEdge *edge)
{
  if (BM_vert_edge_count_is_equal(vert, 4)) {
    return BM_vert_other_disk_edge(vert, edge);
  }
  if (BM_edge_is_boundary(edge) && BM_vert_edge_count_is_equal(vert, 3)) {
    BMIter iter;
    BMEdge *other;
    BM_ITER_ELEM (other, &iter, vert, BM_EDGES_OF_VERT) {
      if (other != edge && BM_edge_is_boundary(other)) {
        return other;
      }
    }
  }
  return nullptr;
}

inline BMEdge *opposite(BMFace *face, BMEdge *edge)
{
  return BM_face_edge_share_loop(face, edge)->next->next->e;
}

inline BMFace *across(BMEdge *edge, BMFace *face)
{
  if (!BM_edge_is_contiguous(edge)) {
    return nullptr;
  }
  return edge->l->f == face ? edge->l->radial_next->f : edge->l->f;
}

inline bool regular(BMEdge *edge)
{
  return !BM_elem_flag_test(edge, BM_ELEM_HIDDEN) && quad_edge(edge) &&
         regular(edge->v1) && regular(edge->v2);
}

inline bool regular(BMFace *face)
{
  if (face->len != 4 || BM_elem_flag_test(face, BM_ELEM_HIDDEN)) {
    return false;
  }
  BMLoop *loop = BM_FACE_FIRST_LOOP(face);
  for (int i = 0; i < 4; i++, loop = loop->next) {
    if (!regular(loop->v) || BM_elem_flag_test(loop->e, BM_ELEM_HIDDEN)) {
      return false;
    }
  }
  return true;
}

/* Each overload crosses one connector. Keep the arrival connector until after the
 * closure check, since hitting the start along another axis is a self-intersection. */
inline BMVert *cross_one(BMVert *vert, BMEdge *edge)
{
  return BM_elem_flag_test(edge, BM_ELEM_HIDDEN) ? nullptr : BM_edge_other_vert(edge, vert);
}

inline BMFace *cross_one(BMFace *face, BMEdge *edge)
{
  return BM_elem_flag_test(edge, BM_ELEM_HIDDEN) ? nullptr : across(edge, face);
}

inline BMEdge *cross_one(BMEdge *edge, BMVert *vert)
{
  return opposite(vert, edge);
}

inline BMEdge *cross_one(BMEdge *edge, BMFace *face)
{
  return BM_elem_flag_test(face, BM_ELEM_HIDDEN) ? nullptr : opposite(face, edge);
}

inline BMVert *opposite(BMEdge *edge, BMVert *vert)
{
  return BM_edge_other_vert(edge, vert);
}

inline BMFace *opposite(BMEdge *edge, BMFace *face)
{
  return across(edge, face);
}

struct Plan {
  BMElem *hit;
  const isolate::Mask *mask;
  Vector<BMElem *> path;

  /* The mask already contains the edge and vertex closure of its faces. Do not
   * filter the topology used by regular() or opposite() on account of side branches. */
  bool visible(const BMElem *item) const
  {
    if (!mask) {
      return true;
    }
    const int index = BM_elem_index_get(item);
    if (index < 0) {
      return false;
    }
    switch (item->head.htype) {
      case BM_VERT:
        return index < mask->verts.size() && mask->verts[index];
      case BM_EDGE:
        return index < mask->edges.size() && mask->edges[index];
      case BM_FACE:
        return index < mask->faces.size() && mask->faces[index];
      default:
        return false;
    }
  }

  /* False rejects the entire gesture. An unrelated axis contributes no result. */
  template<typename T, typename Connector>
  bool axis(T *start, Connector *first, Connector *second)
  {
    Set<T *> seen;
    Vector<BMElem *> sides[2];
    bool closed = false;
    int picked = -1;
    int64_t distance = 0;
    for (int side = 0; side < 2 && !closed; side++) {
      T *current = start;
      Connector *via = side == 0 ? first : second;
      /* The connector itself can be outside even if both endpoints are inside.
       * In particular, check the final connector before closing a loop. */
      while (via && visible(element(via))) {
        T *next = cross_one(current, via);
        if (!next || !visible(element(next))) {
          break;
        }
        if (next == start) {
          if (side != 0 || via != second || sides[0].size() < 2) {
            return false;
          }
          closed = true;
          break;
        }
        if (!regular(next)) {
          break;
        }
        if (!seen.add(next)) {
          return false;
        }
        sides[side].append(element(next));
        if (element(next) == hit) {
          picked = side;
          distance = sides[side].size();
        }
        current = next;
        via = opposite(current, via);
      }
    }
    if (picked < 0) {
      return true;
    }
    if (!path.is_empty()) {
      return false;
    }
    const int64_t count = sides[0].size() + sides[1].size() + 1;
    if (distance == 1 || (closed && distance == count - 1)) {
      for (int64_t i = sides[1].size(); i > 0; i--) {
        path.append(sides[1][i - 1]);
      }
      path.append(element(start));
      path.extend(sides[0].as_span());
      return true;
    }
    if (closed && distance * 2 == count) {
      return false;
    }
    path.append(element(start));
    if (closed && distance * 2 > count) {
      for (int64_t i = count - 1; i >= distance; i--) {
        path.append(sides[0][i - 1]);
      }
    }
    else {
      path.extend(sides[picked].as_span().take_front(distance));
    }
    return true;
  }
};

}  // namespace span_detail

/* The caller owns both live endpoints in one edit mesh and ensures local vertex,
 * edge and face indices only when supplying a mask. The hit need not end a full run. */
inline bool axismeld_plan_span(BMElem *start,
                               BMElem *hit,
                               Vector<BMElem *> &result,
                               const isolate::Mask *mask = nullptr)
{
  result.clear();
  if (!start || !hit || hit == start || start->head.htype != hit->head.htype ||
      BM_elem_flag_test(hit, BM_ELEM_HIDDEN))
  {
    return false;
  }
  span_detail::Plan plan{hit, mask, {}};
  if (!plan.visible(start) || !plan.visible(hit)) {
    return false;
  }
  switch (start->head.htype) {
    case BM_VERT: {
      BMVert *vert = reinterpret_cast<BMVert *>(start);
      if (!span_detail::regular(vert)) {
        return false;
      }
      Vector<BMEdge *, 4> paired;
      BMIter iter;
      BMEdge *edge;
      BM_ITER_ELEM (edge, &iter, vert, BM_EDGES_OF_VERT) {
        if (paired.contains(edge)) {
          continue;
        }
        BMEdge *other = span_detail::opposite(vert, edge);
        if (other) {
          paired.append(other);
        }
        if (!plan.axis(vert, edge, other)) {
          return false;
        }
      }
      break;
    }
    case BM_EDGE: {
      BMEdge *edge = reinterpret_cast<BMEdge *>(start);
      if (!span_detail::regular(edge) || !plan.axis(edge, edge->v1, edge->v2) ||
          !plan.axis(edge, edge->l->f, span_detail::across(edge, edge->l->f)))
      {
        return false;
      }
      break;
    }
    case BM_FACE: {
      BMFace *face = reinterpret_cast<BMFace *>(start);
      if (!span_detail::regular(face)) {
        return false;
      }
      BMLoop *loop = BM_FACE_FIRST_LOOP(face);
      for (int i = 0; i < 2; i++, loop = loop->next) {
        if (!plan.axis(face, loop->e, loop->next->next->e)) {
          return false;
        }
      }
      break;
    }
    default:
      return false;
  }
  result = std::move(plan.path);
  return !result.is_empty();
}

}  // namespace blender::ed::mesh
