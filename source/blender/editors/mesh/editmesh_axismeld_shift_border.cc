/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <algorithm>
#include <cfloat>
#include <cmath>

#include "DNA_scene_types.h"

#include "BLI_map.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_math_vector_types.hh"
#include "BLI_set.hh"

#include "bmesh.hh"

#include "editmesh_axismeld_shift_border.hh"

namespace blender {
namespace {

using FaceNormals = Map<BMFace *, float3>;

/* A single large n-gon may support many boundary edges. Never update cached BMesh normals. */
static float3 border_normal(BMFace *face, FaceNormals &normals)
{
  return normals.lookup_or_add_cb(face, [&]() {
    float3 normal;
    const float area = BM_face_calc_normal(face, normal);
    if (!(area > 0.0f) || !std::isfinite(area) || !is_finite_v3(normal)) {
      return float3(0.0f);
    }
    return normal;
  });
}

/* Manifold vertex fans have at most two boundary edges. A subset of these can only
 * form paths and cycles, including multiple disconnected paths in one operation. */
static bool visible_fan(BMVert *vert)
{
  if (BM_elem_flag_test(vert, BM_ELEM_HIDDEN) || !is_finite_v3(vert->co) ||
      !BM_vert_is_manifold(vert))
  {
    return false;
  }
  BMIter iter;
  BMEdge *edge;
  BM_ITER_ELEM (edge, &iter, vert, BM_EDGES_OF_VERT) {
    if (BM_elem_flag_test(edge, BM_ELEM_HIDDEN) ||
        (!BM_edge_is_boundary(edge) && !BM_edge_is_contiguous(edge)) ||
        BM_elem_flag_test(edge->l->f, BM_ELEM_HIDDEN) ||
        BM_elem_flag_test(edge->l->radial_next->f, BM_ELEM_HIDDEN))
    {
      return false;
    }
  }
  return true;
}

static bool valid_wall(BMLoop *base, const float tolerance, FaceNormals &normals)
{
  const float3 normal = border_normal(base->f, normals);
  if (is_zero_v3(normal)) {
    return false;
  }
  BMLoop *loop = base;
  do {
    /* Positive projected height at all four corners excludes bow ties, folded triangles
     * and a collapsed end even when the total quad area is still positive. */
    float a[3], b[3], cross[3];
    sub_v3_v3v3(a, loop->next->v->co, loop->v->co);
    sub_v3_v3v3(b, loop->prev->v->co, loop->v->co);
    cross_v3_v3v3(cross, a, b);
    const float span = std::max(len_v3(a), len_v3(b));
    const float height_area = dot_v3v3(cross, normal);
    if (!std::isfinite(height_area) || !(height_area > tolerance * span)) {
      return false;
    }

    /* A reverse coplanar fold can occur against the source face or the next wall.
     * Negative dot alone is legitimate for a dihedral angle greater than 90 degrees. */
    if (loop->radial_next != loop) {
      const float3 other = border_normal(loop->radial_next->f, normals);
      cross_v3_v3v3(cross, normal, other);
      if (is_zero_v3(other) ||
          (dot_v3v3(normal, other) < 0.0f && len_squared_v3(cross) <= 1.0e-12f))
      {
        return false;
      }
    }
    loop = loop->next;
  } while (loop != base);
  return true;
}

}  // namespace

bool axismeld_shift_border_prepare(BMesh *bm, float &r_tolerance)
{
  r_tolerance = 0.0f;
  if (!bm || bm->selectmode != SCE_SELECT_EDGE || bm->totedgesel < 1) {
    return false;
  }

  Set<BMVert *> ends;
  FaceNormals normals;
  float shortest = FLT_MAX, longest = 0.0f;
  int selected = 0;
  BMIter iter;
  BMEdge *edge;
  BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
    if (!BM_elem_flag_test(edge, BM_ELEM_SELECT)) {
      continue;
    }
    selected++;
    if (!BM_edge_is_boundary(edge) || is_zero_v3(border_normal(edge->l->f, normals))) {
      return false;
    }
    for (BMVert *vert : {edge->v1, edge->v2}) {
      if (ends.add(vert) && (!BM_elem_flag_test(vert, BM_ELEM_SELECT) || !visible_fan(vert))) {
        return false;
      }
    }
    const float length = len_v3v3(edge->v1->co, edge->v2->co);
    if (!std::isfinite(length)) {
      return false;
    }
    shortest = std::min(shortest, length);
    longest = std::max(longest, length);
  }
  const float tolerance = longest * 1.0e-6f;
  if (selected != bm->totedgesel || ends.size() != bm->totvertsel || !(tolerance > 0.0f) ||
      !(shortest > tolerance))
  {
    return false;
  }

  /* Edge-mode selection flush can select an entire polygon bounded by the chosen edges.
   * The caller must still pass only BM_VERT | BM_EDGE to edbm_extrude_ex. */
  if (bm->totfacesel) {
    BMFace *face;
    BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
      if (BM_elem_flag_test(face, BM_ELEM_SELECT)) {
        BMIter face_iter;
        BMEdge *side;
        BM_ITER_ELEM (side, &face_iter, face, BM_EDGES_OF_FACE) {
          if (!BM_elem_flag_test(side, BM_ELEM_SELECT)) {
            return false;
          }
        }
      }
    }
  }
  r_tolerance = tolerance;
  return true;
}

bool axismeld_shift_border_valid(BMesh *bm,
                                 BMesh *before,
                                 const float tolerance,
                                 const bool transformed)
{
  if (!bm || !before || !(tolerance > 0.0f) || !std::isfinite(tolerance) ||
      bm->selectmode != SCE_SELECT_EDGE || before->selectmode != SCE_SELECT_EDGE ||
      before->totedgesel < 1 || bm->totfacesel || bm->totedgesel != before->totedgesel ||
      bm->totvertsel != before->totvertsel || bm->totvert - before->totvert != before->totvertsel ||
      bm->totedge - before->totedge != int64_t(before->totedgesel) + before->totvertsel ||
      bm->totface - before->totface != before->totedgesel ||
      bm->totloop - before->totloop != 4LL * before->totedgesel)
  {
    return false;
  }

  /* BM_mesh_copy stores edges in source iteration order. Edge-only region extrusion
   * preserves every original edge. Skip the copies and bridges, which may occupy
   * holes in the original pool, instead of relying on indices or an appended tail. */
  BMIter backup_iter, iter;
  BM_iter_init(&backup_iter, before, BM_EDGES_OF_MESH, NULL);
  Map<BMVert *, BMVert *> bridges;
  Set<BMVert *> tips;
  Set<BMEdge *> rims;
  FaceNormals normals;
  BMEdge *edge;
  BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
    if (BM_elem_flag_test(edge->v1, BM_ELEM_SELECT) ||
        BM_elem_flag_test(edge->v2, BM_ELEM_SELECT))
    {
      continue;
    }
    BMEdge *old = static_cast<BMEdge *>(BM_iter_step(&backup_iter));
    if (!old || BM_elem_flag_test(edge, BM_ELEM_SELECT)) {
      return false;
    }
    if (!BM_elem_flag_test(old, BM_ELEM_SELECT)) {
      continue;
    }
    if (!BM_edge_is_boundary(old) || !BM_edge_is_contiguous(edge)) {
      return false;
    }
    BMLoop *base = edge->l;
    if (!BM_elem_flag_test(base->prev->v, BM_ELEM_SELECT)) {
      base = base->radial_next;
    }
    BMLoop *source = base->radial_next;
    BMLoop *rim = base->next->next;
    if (base->f->len != 4 || !equals_v3v3(source->v->co, old->l->v->co) ||
        !equals_v3v3(source->next->v->co, old->l->next->v->co) ||
        !BM_edge_is_boundary(rim->e) || !BM_elem_flag_test(rim->e, BM_ELEM_SELECT) ||
        !rims.add(rim->e))
    {
      return false;
    }

    for (BMLoop *side : {base->prev, base->next}) {
      BMVert *root = side == base->prev ? base->v : base->next->v;
      BMVert *tip = BM_edge_other_vert(side->e, root);
      if (!BM_elem_flag_test(tip, BM_ELEM_SELECT) || BM_elem_flag_test(side->e, BM_ELEM_SELECT)) {
        return false;
      }
      if (bridges.add(root, tip)) {
        if (!tips.add(tip) || !visible_fan(root) || !visible_fan(tip)) {
          return false;
        }
        const float distance = len_v3v3(root->co, tip->co);
        if (!std::isfinite(distance) || (transformed ? distance <= tolerance : distance != 0.0f)) {
          return false;
        }
      }
      else if (bridges.lookup(root) != tip) {
        return false;
      }
    }
    if (transformed && !valid_wall(base, tolerance, normals)) {
      return false;
    }
  }
  return !BM_iter_step(&backup_iter) && rims.size() == before->totedgesel &&
         tips.size() == before->totvertsel;
}

}  // namespace blender
