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
                           Vector<SourceFace> &origins)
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

static bool extract_active(BMesh *bm, int first_count, MutableSpan<SourceFace> origins)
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
  return closed_surface(bm);
}

}  // namespace

Mesh *axismeld_split_edges_geometry(const Mesh &active, const Mesh &other, const float to_active[4][4])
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
  if (!append_operand(bm, active, identity, origins) ||
      !append_operand(bm, other, to_active, origins) || !closed_surface(bm))
  {
    return nullptr;
  }
  Array<std::array<BMLoop *, 3>> triangles(bm->totloop - 2 * bm->totface);
  BM_mesh_calc_tessellation(bm, triangles);
  int first_count = active.faces_num;
  if (!BM_mesh_boolean_knife(bm, triangles, side_of_face, &first_count, 2, false, false, false, false) ||
      !extract_active(bm, first_count, origins))
  {
    return nullptr;
  }
  Mesh *result = BKE_id_new_nomain<Mesh>(nullptr);
  BM_mesh_bm_to_me_only_select_and_hide(*bm, *result);
  return result;
}

}  // namespace blender
