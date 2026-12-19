/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include "editmesh_axismeld_slice.hh"

#include <cfloat>
#include <cmath>

#include "DNA_object_types.h"

#include "BLI_map.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_set.hh"
#include "BLI_vector.hh"

#include "bmesh.hh"
#include "tools/bmesh_separate.hh"

namespace blender {

namespace {

/* Classify against the actual projection plane. Use double intermediates so that
 * subtracting the plane origin does not discard the small edit-space distances. */
struct SlicePlane {
  double axis[3];
  double origin;
  double error;

  double distance(const BMVert *v) const
  {
    return origin + axis[0] * v->co[0] + axis[1] * v->co[1] + axis[2] * v->co[2];
  }

  double uncertainty(const BMVert *v) const
  {
    return 8.0 * FLT_EPSILON *
           (error + std::abs(axis[0] * v->co[0]) + std::abs(axis[1] * v->co[1]) +
            std::abs(axis[2] * v->co[2]));
  }
};

/* Reject offsets that would round a short edge away or materially distort its vector. */
static bool slice_can_translate(const BMEdge *edge, const float delta[3])
{
  float a[3], b[3], before[3], after[3];
  add_v3_v3v3(a, edge->v1->co, delta);
  add_v3_v3v3(b, edge->v2->co, delta);
  sub_v3_v3v3(before, edge->v2->co, edge->v1->co);
  sub_v3_v3v3(after, b, a);
  const float length = len_v3(before);
  return length > 0.0f && std::isfinite(length) && is_finite_v3(after) &&
         len_v3v3(before, after) <= 1e-4f * length;
}

}  // namespace

bool axismeld_slice_side(BMesh *bm,
                         const Object *ob,
                         const Span<BMEdge *> cuts,
                         const float world_point[3],
                         const float world_normal[3],
                         const bool extract,
                         const float world_offset[3])
{
  if (!bm || !ob || cuts.is_empty() || !world_point || !world_normal ||
      !is_finite_v3(world_point) || !is_finite_v3(world_normal) ||
      (extract && (!world_offset || !is_finite_v3(world_offset))))
  {
    return false;
  }

  float normal[3];
  const float length = normalize_v3_v3(normal, world_normal);
  const float (*matrix)[4] = ob->object_to_world().ptr();
  float linear[3][3], inverse[3][3], delta[3] = {};
  copy_m3_m4(linear, matrix);
  if (!std::isfinite(length) || length <= 0.0f || !invert_m3_m3(inverse, linear)) {
    return false;
  }
  SlicePlane plane{};
  for (int i = 0; i < 3; i++) {
    if (!is_finite_v3(inverse[i]) || !is_finite_v3(linear[i]) || !std::isfinite(matrix[3][i])) {
      return false;
    }
    plane.origin += (double(matrix[3][i]) - world_point[i]) * normal[i];
    plane.error += (std::abs(double(matrix[3][i])) + std::abs(double(world_point[i]))) *
                   std::abs(normal[i]);
    for (int j = 0; j < 3; j++) {
      plane.axis[i] += double(linear[i][j]) * normal[j];
    }
  }
  if (extract) {
    mul_v3_m3v3(delta, inverse, world_offset);
    float restored[3];
    mul_v3_m3v3(restored, linear, delta);
    if (!is_finite_v3(delta) || !is_finite_v3(restored) ||
        !(len_v3v3(restored, world_offset) <= 1e-4f * len_v3(world_offset)))
    {
      return false;
    }
  }

  Set<BMEdge *> barriers;
  Map<BMVert *, int> degree;
  for (BMEdge *edge : cuts) {
    if (!edge || BM_elem_flag_test(edge, BM_ELEM_HIDDEN) || !BM_edge_is_contiguous(edge)) {
      return false;
    }
    if (!barriers.add(edge)) {
      continue;
    }
    float direction[3];
    sub_v3_v3v3(direction, edge->v2->co, edge->v1->co);
    mul_m3_v3(linear, direction);
    const float span = len_v3(direction);
    if (!std::isfinite(span) || span <= 0.0f) {
      return false;
    }
    for (BMVert *v : {edge->v1, edge->v2}) {
      if (!(std::abs(plane.distance(v)) <= 1e-4 * span) ||
          ++degree.lookup_or_add(v, 0) > 2)
      {
        return false;
      }
    }
  }
  for (const auto item : degree.items()) {
    if (item.value != (BM_vert_is_boundary(item.key) ? 1 : 2)) {
      return false;
    }
  }

  /* Only registered endpoints are neutral. No other contact with the plane is
   * safe to ignore: the stroke may have stopped early or missed the back side. */
  Map<BMVert *, int> signs;
  auto vertex_side = [&](BMVert *v) -> int {
    return signs.lookup_or_add_cb(v, [&]() -> int {
      if (BM_elem_flag_test(v, BM_ELEM_HIDDEN) || !is_finite_v3(v->co) ||
          !BM_vert_is_manifold(v))
      {
        return 0;
      }
      if (degree.contains(v)) {
        return 2; /* A validated seam vertex. */
      }
      const double d = plane.distance(v);
      return std::abs(d) > plane.uncertainty(v) ? (d > 0.0 ? 1 : -1) : 0;
    });
  };

  Vector<BMFace *> queue;
  Map<BMFace *, int> sides;
  auto visit = [&](BMFace *face) -> int {
    if (const int *side = sides.lookup_ptr(face)) {
      return *side;
    }
    const float area = BM_face_calc_area(face);
    if (BM_elem_flag_test(face, BM_ELEM_HIDDEN) || !std::isfinite(area) || area <= 0.0f) {
      return 0;
    }
    int side = 0;
    BMLoop *loop;
    BMIter iter;
    BM_ITER_ELEM (loop, &iter, face, BM_LOOPS_OF_FACE) {
      const int sign = vertex_side(loop->v);
      if (sign == 2) {
        continue;
      }
      if (sign == 0 || (side != 0 && side != sign)) {
        return 0;
      }
      side = sign;
    }
    if (side != 0) {
      sides.add_new(face, side);
      queue.append(face);
    }
    return side;
  };

  for (BMEdge *edge : barriers) {
    BMFace *a, *b;
    if (!BM_edge_face_pair(edge, &a, &b) || a == b) {
      return false;
    }
    const int first_side = visit(a);
    if (!first_side || visit(b) != -first_side) {
      return false;
    }
  }
  /* Grow both sides together. Copy pointers and side values before appending. */
  for (int64_t i = 0; i < queue.size(); i++) {
    BMFace *face = queue[i];
    const int side = sides.lookup(face);
    BMLoop *loop;
    BMIter iter;
    BM_ITER_ELEM (loop, &iter, face, BM_LOOPS_OF_FACE) {
      BMEdge *edge = loop->e;
      if (BM_elem_flag_test(edge, BM_ELEM_HIDDEN) ||
          (extract && side > 0 && !slice_can_translate(edge, delta)))
      {
        return false;
      }
      if (barriers.contains(edge)) {
        continue;
      }
      if (degree.contains(edge->v1) && degree.contains(edge->v2)) {
        return false; /* An unlisted segment of the seam. */
      }
      if (BM_edge_is_boundary(edge)) {
        continue;
      }
      if (!BM_edge_is_contiguous(edge) || loop->radial_next->f == face ||
          visit(loop->radial_next->f) != side)
      {
        return false;
      }
    }
  }

  /* Commit only after every connected region touched by the stroke is unambiguous. */
  BM_mesh_elem_hflag_disable_all(bm, BM_ALL_NOLOOP, BM_ELEM_TAG, false);
  for (BMFace *face : queue) {
    if (sides.lookup(face) > 0) {
      BM_elem_flag_enable(face, BM_ELEM_TAG);
    }
  }
  if (extract) {
    BM_mesh_separate_faces(
        bm, BM_elem_cb_check_hflag_enabled_simple(const BMFace *, BM_ELEM_TAG));
    /* Separate itself borrows vertex tags. Reacquire vertices on the positive faces. */
    BM_mesh_elem_hflag_disable_all(bm, BM_VERT, BM_ELEM_TAG, false);
    for (BMFace *face : queue) {
      if (sides.lookup(face) < 0) {
        continue;
      }
      BMLoop *loop;
      BMIter iter;
      BM_ITER_ELEM (loop, &iter, face, BM_LOOPS_OF_FACE) {
        if (!BM_elem_flag_test(loop->v, BM_ELEM_TAG)) {
          BM_elem_flag_enable(loop->v, BM_ELEM_TAG);
          add_v3_v3(loop->v->co, delta);
        }
      }
    }
  }
  else {
    BM_mesh_delete_hflag_context(bm, BM_ELEM_TAG, DEL_FACES);
  }
  BM_mesh_elem_hflag_disable_all(bm, BM_ALL_NOLOOP, BM_ELEM_TAG, false);
  BM_select_history_validate(bm);
  return true;
}

}  // namespace blender
