/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <array>
#include <cmath>
#include <memory>

#include "BLI_array.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_vector.hh"

#include "BKE_attribute.hh"
#include "BKE_lib_id.hh"
#include "BKE_mesh.hh"
#include "DNA_mesh_types.h"
#include "bmesh.hh"
#include "tools/bmesh_boolean.hh"
#include "tools/bmesh_edgesplit.hh"
#include "MEM_guardedalloc.h"

#include "mesh_intern.hh"

namespace blender {
namespace {

struct SourceFace {
  float3 normal;
  float area;
  double result_area = 0.0;
};

static bool closed_surface(BMesh *bm)
{
  BMIter iter;
  BMEdge *edge;
  BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
    if (!BM_edge_is_contiguous(edge) || !(BM_edge_calc_length_squared(edge) > 0.0f)) {
      return false;
    }
  }
  BMVert *vert;
  BM_ITER_MESH (vert, &iter, bm, BM_VERTS_OF_MESH) {
    if (!is_finite_v3(vert->co) || !BM_vert_is_manifold(vert)) {
      return false;
    }
  }
  return true;
}

static bool append_operand(BMesh *bm,
                           const Mesh &mesh,
                           const float transform[4][4],
                           Vector<SourceFace> &origins,
                           const bool require_convex = false)
{
  for (const char *name : {".hide_vert", ".hide_edge", ".hide_poly"}) {
    const VArray<bool> hidden = *mesh.attributes().lookup<bool>(name);
    if (hidden) {
      for (const int i : hidden.index_range()) {
        if (hidden[i]) {
          return false;
        }
      }
    }
  }
  const int initial_edges = bm->totedge;
  Array<BMVert *> verts(mesh.verts_num);
  const Span<float3> positions = mesh.vert_positions();
  for (const int i : positions.index_range()) {
    float co[3];
    mul_v3_m4v3(co, transform, positions[i]);
    if (!is_finite_v3(co)) {
      return false;
    }
    verts[i] = BM_vert_create(bm, co, nullptr, BM_CREATE_NOP);
  }
  const Span<int> corners = mesh.corner_verts();
  const OffsetIndices faces = mesh.faces();
  for (const int i : faces.index_range()) {
    const Span<int> indices = corners.slice(faces[i]);
    if (indices.size() != 3 && indices.size() != 4) {
      return false;
    }
    BMVert *ring[4];
    for (const int j : indices.index_range()) {
      ring[j] = verts[indices[j]];
      for (int k = 0; k < j; k++) {
        if (ring[k] == ring[j]) {
          return false;
        }
      }
    }
    BMFace *face = BM_face_create_verts(
        bm, ring, int(indices.size()), nullptr, BM_CREATE_NO_DOUBLE, true);
    if (!face || face->mat_nr) {
      return false;
    }
    BM_face_normal_update(face);
    const float area = BM_face_calc_area(face);
    if (!(area > 0.0f) || !std::isfinite(area) || !is_finite_v3(face->no)) {
      return false;
    }
    if (indices.size() == 4) {
      for (int j = 0; j < 4; j++) {
        float normal[3];
        normal_tri_v3(normal, ring[j]->co, ring[(j + 1) % 4]->co, ring[(j + 2) % 4]->co);
        if (!(dot_v3v3(normal, face->no) > 0.999999f)) {
          return false;
        }
      }
    }
    if (require_convex) {
      /* Every outward cutter face is a supporting plane. Do not infer the sign
       * of a shell from its size or the order in which the knife returned it. */
      const float tolerance = std::sqrt(area) * 1e-5f;
      bool has_interior = false;
      for (const BMVert *vert : verts) {
        float offset[3];
        sub_v3_v3v3(offset, vert->co, ring[0]->co);
        const float distance = dot_v3v3(face->no, offset);
        if (!std::isfinite(distance) || distance > tolerance) {
          return false;
        }
        has_interior |= distance < -tolerance;
      }
      if (!has_interior) {
        return false;
      }
    }
    /* No material slots in this temporary mesh. BM_face_create copies this field
     * from the original face, including for each newly cut fragment. Zero is invalid. */
    origins.append(SourceFace{float3(face->no), area});
    face->mat_nr = short(origins.size());
  }
  return bm->totedge - initial_edges == mesh.edges_num;
}

static int side_of_face(BMFace *face, void *data)
{
  return face->mat_nr > *static_cast<const int *>(data) ? 1 : 0;
}

/* The split operation keeps both face loops, but each gets its own edge and vertices. */
struct CutPair {
  BMLoop *a;
  BMLoop *b;
  bool a_inside;
};

static int face_shells(BMesh *bm, MutableSpan<int> shell)
{
  Array<int> indices(bm->totface);
  int (*ranges)[2] = nullptr;
  const int count = BM_mesh_calc_face_groups(
      bm, indices.data(), &ranges, nullptr, nullptr, nullptr, 0, BM_EDGE);
  if (!shell.is_empty()) {
    for (int i = 0; i < count; i++) {
      for (const int face : indices.as_span().slice(ranges[i][0], ranges[i][1])) {
        shell[face] = i;
      }
    }
  }
  MEM_delete(ranges);
  return count;
}

static bool valid_open_surface(BMesh *bm, const int expected_borders)
{
  int borders = 0;
  BMIter iter;
  BMEdge *edge;
  BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
    if (BM_edge_is_boundary(edge)) {
      borders++;
    }
    else if (!BM_edge_is_contiguous(edge)) {
      return false;
    }
  }
  BMVert *vert;
  BM_ITER_MESH (vert, &iter, bm, BM_VERTS_OF_MESH) {
    if (!BM_vert_is_manifold(vert)) {
      return false;
    }
  }
  return borders == expected_borders;
}

static bool separate_cut(BMesh *bm, const Span<CutPair> pairs, const AxisMeldSurfaceCut mode)
{
  const int vertices = bm->totvert;
  const int edges = bm->totedge;
  const int faces = bm->totface;
  BM_mesh_elem_hflag_disable_all(bm, BM_EDGE | BM_VERT, BM_ELEM_TAG, false);
  for (const CutPair &pair : pairs) {
    BM_elem_flag_enable(pair.a->e, BM_ELEM_TAG);
  }
  BM_mesh_edgesplit(bm, false, true, false);
  if (bm->totvert != vertices + pairs.size() || bm->totedge != edges + pairs.size() ||
      bm->totface != faces || !valid_open_surface(bm, int(2 * pairs.size())))
  {
    return false;
  }

  Array<int> shell(faces, -1);
  const int count = face_shells(bm, shell);
  if (count < 2) {
    return false;
  }
  Array<int> side(count, 0);
  for (const CutPair &pair : pairs) {
    BMLoop *a = pair.a;
    BMLoop *b = pair.b;
    const int i = shell[BM_elem_index_get(a->f)];
    const int j = shell[BM_elem_index_get(b->f)];
    if (i < 0 || j < 0 || i == j || a->e == b->e || !BM_edge_is_boundary(a->e) ||
        !BM_edge_is_boundary(b->e) || a->v == b->next->v || a->next->v == b->v ||
        !equals_v3v3(a->v->co, b->next->v->co) || !equals_v3v3(a->next->v->co, b->v->co))
    {
      return false;
    }
    if (mode == AxisMeldSurfaceCut::Slice) {
      side[i] = side[j] = 1;
      continue;
    }
    const int sign = pair.a_inside ? -1 : 1;
    if ((side[i] && side[i] != sign) || (side[j] && side[j] != -sign)) {
      return false;
    }
    side[i] = sign;
    side[j] = -sign;
  }
  if (side.as_span().contains(0)) {
    return false;
  }
  if (mode == AxisMeldSurfaceCut::Slice) {
    return true;
  }

  const int keep = mode == AxisMeldSurfaceCut::HolePunch ? 1 : -1;
  Vector<BMFace *> remove;
  BMIter iter;
  BMFace *face;
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    if (side[shell[BM_elem_index_get(face)]] != keep) {
      remove.append(face);
    }
  }
  for (BMFace *drop : remove) {
    BM_face_kill_loose(bm, drop);
  }
  return valid_open_surface(bm, int(pairs.size()));
}

static bool extract_active(BMesh *bm,
                           int first_count,
                           MutableSpan<SourceFace> origins,
                           const AxisMeldSurfaceCut mode)
{
  BMIter iter;
  BMFace *face;
  Vector<BMFace *> discard;
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    if (face->mat_nr <= 0 || face->mat_nr > origins.size()) {
      return false;
    }
    SourceFace &source = origins[face->mat_nr - 1];
    BM_face_normal_update(face);
    const float area = BM_face_calc_area(face);
    if (!(area > 0.0f) || !std::isfinite(area) || !(dot_v3v3(source.normal, face->no) > 0.99999f))
    {
      return false;
    }
    source.result_area += area;
    if (face->mat_nr > first_count) {
      discard.append(face);
    }
  }
  for (const SourceFace &source : origins) {
    if (std::abs(source.result_area - source.area) > 1e-4 * source.area) {
      return false;
    }
  }

  /* A transverse cut has two incident faces of each operand. Disallow open seams,
   * touching faces, ambiguous branches and non-intersection topology changes. */
  BM_mesh_elem_index_ensure(bm, BM_VERT);
  Array<int> degree(bm->totvert, 0);
  int cuts = 0;
  Vector<CutPair> pairs;
  BMEdge *edge;
  BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
    BMFace *sides[2][2];
    int count[2] = {};
    BMIter radial;
    BMFace *adjacent;
    BM_ITER_ELEM (adjacent, &radial, edge, BM_FACES_OF_EDGE) {
      const int side = side_of_face(adjacent, &first_count);
      if (count[side] >= 2) {
        return false;
      }
      sides[side][count[side]++] = adjacent;
    }
    if ((count[0] == 2 && count[1] == 0) || (count[1] == 2 && count[0] == 0)) {
      if (!BM_edge_is_contiguous(edge)) {
        return false;
      }
      continue;
    }
    if (count[0] != 2 || count[1] != 2 || !BM_elem_flag_test(edge, BM_ELEM_TAG) ||
        sides[0][0]->mat_nr != sides[0][1]->mat_nr ||
        sides[1][0]->mat_nr != sides[1][1]->mat_nr ||
        std::abs(dot_v3v3(sides[0][0]->no, sides[1][0]->no)) > 0.99999f)
    {
      return false;
    }
    if (mode != AxisMeldSurfaceCut::Split) {
      BMLoop *a = BM_face_edge_share_loop(sides[0][0], edge);
      BMLoop *b = BM_face_edge_share_loop(sides[0][1], edge);
      if (a->v != b->next->v || a->next->v != b->v) {
        return false;
      }
      /* The interior of face A lies left of its oriented loop. A negative
       * projection onto B's outward normal points into the cutter. */
      float tangent[3], inward[3];
      sub_v3_v3v3(tangent, a->next->v->co, a->v->co);
      normalize_v3(tangent);
      cross_v3_v3v3(inward, a->f->no, tangent);
      const float sign = dot_v3v3(inward, sides[1][0]->no);
      if (!(std::abs(sign) > 1e-4f)) {
        return false;
      }
      pairs.append(CutPair{a, b, sign < 0.0f});
    }
    degree[BM_elem_index_get(edge->v1)]++;
    degree[BM_elem_index_get(edge->v2)]++;
    cuts++;
  }
  if (!cuts || bm->totface - discard.size() <= first_count) {
    return false;
  }
  for (int users : degree) {
    if (users != 0 && users != 2) {
      return false;
    }
  }
  for (BMFace *remove : discard) {
    BM_face_kill_loose(bm, remove);
  }
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    face->mat_nr = 0;
  }
  return closed_surface(bm) &&
         (mode == AxisMeldSurfaceCut::Split || separate_cut(bm, pairs, mode));
}

}  // namespace

Mesh *axismeld_split_edges_geometry(const Mesh &active,
                                    const Mesh &other,
                                    const float to_active[4][4],
                                    const AxisMeldSurfaceCut mode)
{
  const auto bounded = [](const Mesh &mesh) {
    return mesh.faces_num > 0 && mesh.faces_num <= 4096 && mesh.corners_num <= 16384 &&
           mesh.verts_num <= mesh.corners_num && mesh.edges_num <= mesh.corners_num;
  };
  if (!bounded(active) || !bounded(other) || active.faces_num * other.faces_num > 1000000) {
    return nullptr;
  }
  const BMeshCreateParams params{};
  std::unique_ptr<BMesh, decltype(&BM_mesh_free)> mesh(
      BM_mesh_create(&bm_mesh_allocsize_default, &params), BM_mesh_free);
  BMesh *bm = mesh.get();
  Vector<SourceFace> origins;
  float identity[4][4];
  unit_m4(identity);
  const bool trim = mode == AxisMeldSurfaceCut::HolePunch || mode == AxisMeldSurfaceCut::CutOut;
  if (!append_operand(bm, active, identity, origins) ||
      !append_operand(bm, other, to_active, origins, trim) || !closed_surface(bm) ||
      (mode != AxisMeldSurfaceCut::Split && face_shells(bm, {}) != 2))
  {
    return nullptr;
  }
  Array<std::array<BMLoop *, 3>> triangles(bm->totloop - 2 * bm->totface);
  BM_mesh_calc_tessellation(bm, triangles);
  int first_count = active.faces_num;
  if (!BM_mesh_boolean_knife(bm, triangles, side_of_face, &first_count, 2, false, false, false, false) ||
      !extract_active(bm, first_count, origins, mode))
  {
    return nullptr;
  }
  Mesh *result = BKE_id_new_nomain<Mesh>(nullptr);
  BM_mesh_bm_to_me_only_select_and_hide(*bm, *result);
  return result;
}

}  // namespace blender
