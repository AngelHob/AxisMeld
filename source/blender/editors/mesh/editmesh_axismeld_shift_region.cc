/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <algorithm>
#include <cmath>

#include "BLI_math_geom_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_vector.hh"

#include "DNA_scene_types.h"
#include "bmesh.hh"

#include "editmesh_axismeld_shift_region.hh"

namespace blender {
namespace {

template<typename T> bool selected(const T *elem)
{
  return BM_elem_flag_test(elem, BM_ELEM_SELECT);
}

template<typename T> bool visible(const T *elem)
{
  return !BM_elem_flag_test(elem, BM_ELEM_HIDDEN);
}

/* The source cap can be concave. Its topology is unchanged by the transform. Side quads must
 * also have a positive turn at every corner; an area test alone misses a collapsed half. */
static bool polygon(const BMFace *face, const float eps, const bool side, float3 &normal)
{
  if (!visible(face) || face->len < 3 || (side && face->len != 4) ||
      !BM_face_calc_normal(face, normal) || !is_finite_v3(normal))
  {
    return false;
  }
  const BMLoop *l = BM_FACE_FIRST_LOOP(face);
  float longest = 0.0f;
  for (int i = 0; i < face->len; i++, l = l->next) {
    const float length = len_v3v3(l->v->co, l->next->v->co);
    if (!visible(l->v) || !visible(l->e) || !std::isfinite(length) || length <= eps) {
      return false;
    }
    longest = std::max(longest, length);
    if (side) {
      float3 corner;
      if (normal_tri_v3(corner, l->prev->v->co, l->v->co, l->next->v->co) <= eps * length ||
          !is_finite_v3(corner) || dot_v3v3(corner, normal) <= 0.0f)
      {
        return false;
      }
    }
  }
  const float area = BM_face_calc_area(face);
  return std::isfinite(area) && area > longest * eps;
}

static bool same_selection(const BMesh *bm, const AxisMeldShiftRegion &region)
{
  return bm->totfacesel == region.faces && bm->totedgesel == region.edges &&
         bm->totvertsel == region.verts;
}

static float side_distance(const float *point, const float *origin, const float3 &normal)
{
  float3 delta;
  sub_v3_v3v3(delta, point, origin);
  return dot_v3v3(delta, normal);
}

}  // namespace

bool axismeld_shift_region_prepare(BMesh *bm, AxisMeldShiftRegion &region)
{
  if (!bm->totfacesel || bm->totvertsel < 3) {
    return false;
  }
  BMIter iter;
  BMFace *face, *start = nullptr;
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    if (selected(face)) {
      start = face;
      break;
    }
  }
  if (!start) {
    return false;
  }

  /* Traverse by shared edges only. Reject disjoint fans touching at a single vertex. */
  Vector<BMFace *> faces;
  Set<BMFace *> seen;
  Set<BMEdge *> edges;
  Set<BMVert *> verts;
  Map<BMVert *, int> boundary;
  seen.add(start);
  faces.append(start);
  float longest = 0.0f;
  for (int i = 0; i < faces.size(); i++) {
    BMFace *f = faces[i];
    if (!visible(f)) {
      return false;
    }
    BMLoop *l = BM_FACE_FIRST_LOOP(f);
    for (int j = 0; j < f->len; j++, l = l->next) {
      if (!selected(l->v) || !selected(l->e) || !visible(l->v) || !visible(l->e)) {
        return false;
      }
      if (verts.add(l->v) && !BM_vert_is_manifold(l->v)) {
        return false;
      }
      if (!edges.add(l->e)) {
        continue;
      }
      const bool outer = BM_edge_is_boundary(l->e);
      BMFace *other = l->radial_next->f;
      if ((!outer && !BM_edge_is_contiguous(l->e)) || !visible(other)) {
        return false;
      }
      longest = std::max(longest, len_v3v3(l->v->co, l->next->v->co));
      if (outer || !selected(other)) {
        boundary.lookup_or_add(l->v, 0)++;
        boundary.lookup_or_add(l->next->v, 0)++;
        region.removed |= !outer;
      }
      else if (seen.add(other)) {
        faces.append(other);
      }
    }
  }
  if (boundary.size() < 3 || longest <= 0.0f || !std::isfinite(longest)) {
    return false;
  }
  for (const int degree : boundary.values()) {
    if (degree != 2) {
      return false;
    }
  }
  region.faces = int(faces.size());
  region.edges = int(edges.size());
  region.verts = int(verts.size());
  region.boundary = int(boundary.size());
  region.eps = longest * 1e-6f;
  if (!same_selection(bm, region)) {
    return false;
  }
  for (BMFace *f : faces) {
    float3 normal;
    if (!polygon(f, region.eps, false, normal)) {
      return false;
    }
  }
  return true;
}

bool axismeld_shift_region_capture(BMesh *bm, const BMesh *before, AxisMeldShiftRegion &region)
{
  /* extrude_face_region deletes the source when it touches any unselected face. Otherwise it
   * keeps a flipped base. In both cases there is one new side quad per boundary edge. */
  const int extra_v = region.removed ? region.boundary : region.verts;
  const int extra_e = region.boundary + (region.removed ? region.boundary : region.edges);
  const int extra_f = region.boundary + (region.removed ? 0 : region.faces);
  if (!same_selection(bm, region) || bm->totvert != before->totvert + extra_v ||
      bm->totedge != before->totedge + extra_e || bm->totface != before->totface + extra_f)
  {
    return false;
  }

  BMIter iter;
  BMFace *face;
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    if (!selected(face)) {
      continue;
    }
    float3 normal;
    if (!polygon(face, region.eps, false, normal)) {
      return false;
    }
    region.normals.add(face, normal);
    const BMLoop *l = BM_FACE_FIRST_LOOP(face);
    for (int i = 0; i < face->len; i++, l = l->next) {
      if (!selected(l->v) || !selected(l->e) || !BM_edge_is_contiguous(l->e)) {
        return false;
      }
      region.starts.add(l->v, float3(l->v->co));
      const BMFace *other = l->radial_next->f;
      if (!selected(other) &&
          (other->len != 4 || !visible(other) || !region.sides.add(other)))
      {
        return false;
      }
    }
  }
  return region.normals.size() == region.faces && region.starts.size() == region.verts &&
         region.sides.size() == region.boundary;
}

bool axismeld_shift_region_valid(BMesh *bm, const AxisMeldShiftRegion &region, bool allow_inset)
{
  if (bm->selectmode != SCE_SELECT_FACE || !same_selection(bm, region)) {
    return false;
  }
  const float eps = region.eps;
  int count = 0;
  bool above = true, below = true, flat = true;
  allow_inset &= region.removed;
  Vector<const BMLoop *> border;
  float3 plane(0.0f), origin(0.0f);
  BMIter iter;
  BMFace *face;
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    if (!selected(face)) {
      continue;
    }
    const float3 *normal = region.normals.lookup_ptr(face);
    float3 current;
    if (!normal || !polygon(face, eps, false, current) || dot_v3v3(current, *normal) <= 0.0f) {
      return false;
    }
    const BMLoop *l = BM_FACE_FIRST_LOOP(face);
    for (int i = 0; i < face->len; i++, l = l->next) {
      const float3 *start = region.starts.lookup_ptr(l->v);
      if (!start || !selected(l->v) || !selected(l->e) || !BM_edge_is_contiguous(l->e)) {
        return false;
      }
      if (!count++) {
        plane = *normal;
        origin = *start;
      }
      const float d = side_distance(l->v->co, *start, *normal);
      above &= d > eps;
      below &= d < -eps;
      flat &= std::abs(d) <= eps && dot_v3v3(plane, *normal) > 0.99999f &&
              std::abs(side_distance(*start, origin, plane)) <= eps;
      const BMFace *side = l->radial_next->f;
      if (selected(side)) {
        continue;
      }
      float3 wall;
      if (!region.sides.contains(side) || !polygon(side, eps, true, wall)) {
        return false;
      }
      allow_inset &= dot_v3v3(wall, *normal) > 0.0f;
      border.append(l);
    }
  }
  if (border.size() != region.boundary) {
    return false;
  }
  if (above || below) {
    return true;
  }
  if (!flat || !allow_inset) {
    return false;
  }
  /* A planar inset must be strictly inside every original boundary half-plane. An inner
   * contour has reversed winding, so a patch with holes cannot pass this special case. */
  for (const BMLoop *edge : border) {
    const float3 &a = region.starts.lookup(edge->v);
    const float3 &b = region.starts.lookup(edge->next->v);
    const float min_area = eps * len_v3v3(a, b);
    for (const BMLoop *corner : border) {
      float3 direction;
      if (normal_tri_v3(direction, a, b, corner->v->co) <= min_area ||
          dot_v3v3(direction, plane) <= 0.0f)
      {
        return false;
      }
    }
  }
  return true;
}

}  // namespace blender
