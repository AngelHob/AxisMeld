/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <algorithm>
#include <cmath>

#include "BLI_array.hh"
#include "BLI_disjoint_set.hh"
#include "BLI_map.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_set.hh"
#include "BLI_vector.hh"

#include "BKE_customdata.hh"

#include "bmesh.hh"
#include "editmesh_axismeld_weld_uv.hh"

namespace blender {
namespace {

struct WeldUVWrite {
  float *destination;
  float2 uv;
};

struct WeldCorner {
  BMLoop *loop;
  float angle;
  float direction;
};

/* The same corner bias as mesh_customdatacorrect_apply_vert. Use the original fan even
 * when the two neighbors will themselves move or disappear in the weld. */
static float corner_direction(const AxisMeldWeldMove &move, const BMLoop *loop)
{
  float normal[3];
  if (!is_finite_v3(move.vertex->no) || normalize_v3_v3(normal, move.vertex->no) == 0.0f) {
    return 0.0f;
  }
  float p[3][3];
  project_plane_normalized_v3_v3v3(p[0], loop->prev->v->co, normal);
  project_plane_normalized_v3_v3v3(p[1], loop->v->co, normal);
  project_plane_normalized_v3_v3v3(p[2], loop->next->v->co, normal);
  constexpr float eps = 1.0e-8f;
  if (len_squared_v3v3(p[0], p[1]) <= eps || len_squared_v3v3(p[1], p[2]) <= eps) {
    return 0.0f;
  }
  const float d = dist_signed_squared_to_corner_v3v3v3(
      move.destination, p[0], p[1], p[2], normal);
  return std::isfinite(d) ? std::clamp(1.0f + d / eps, 0.0f, 1.0f) : 0.0f;
}

/* As in mesh_customdatacorrect_interp, evaluate only public UV layers. Keep all results
 * outside the mesh until every moving corner has read the original values. */
static bool sample_corner(CustomData &data,
                          const Span<int> layers,
                          BMLoop *corner,
                          const float3 &destination,
                          Vector<WeldUVWrite> &writes)
{
  BMFace *face = corner->f;
  const int count = face->len;
  Array<float2, BM_DEFAULT_NGON_STACK_SIZE> coords(count);
  Array<float, BM_DEFAULT_NGON_STACK_SIZE> weights(count);
  Array<const void *, BM_DEFAULT_NGON_STACK_SIZE> values(count);
  float normal[3], axis[3][3], point[2];
  if (!(BM_face_calc_normal(face, normal) > 0.0f) || !is_finite_v3(normal)) {
    return false;
  }
  axis_dominant_v3_to_m3(axis, normal);
  BMLoop *loop = BM_FACE_FIRST_LOOP(face);
  for (int i = 0; i < count; i++, loop = loop->next) {
    mul_v2_m3v3(coords[i], axis, loop->v->co);
    if (!is_finite_v2(coords[i])) {
      return false;
    }
  }
  mul_v2_m3v3(point, axis, destination);
  if (!is_finite_v2(point)) {
    return false;
  }
  interp_weights_poly_v2(
      weights.data(), reinterpret_cast<float (*)[2]>(coords.data()), count, point);
  double total = 0;
  for (const float weight : weights) {
    total += weight;
  }
  /* Far outside a very small polygon, the mean-value sum can collapse to zero. */
  if (!std::isfinite(total) || std::abs(total - 1.0) > 1.0e-3) {
    return false;
  }
  for (const int layer : layers) {
    const int offset = data.layers[layer].offset;
    loop = BM_FACE_FIRST_LOOP(face);
    for (int i = 0; i < count; i++, loop = loop->next) {
      values[i] = BM_ELEM_CD_GET_VOID_P(loop, offset);
    }
    float2 uv;
    CustomData_bmesh_interp_n(&data, values.data(), weights.data(), count, &uv.x, layer);
    if (!is_finite_v2(uv)) {
      return false;
    }
    writes.append({BM_ELEM_CD_GET_FLOAT_P(corner, offset), uv});
  }
  return true;
}

struct WeldUVSum {
  double2 weighted = double2(0);
  double2 fallback = double2(0);
  double weight = 0;
  double angle = 0;
};

/* BM_vert_loop_groups_data_layer_create uses loop indices and internal flags as scratch.
 * Work in a local fan instead, without disturbing the caller's edit mesh. */
static bool join_corners(const Span<WeldCorner> corners,
                         const Map<BMLoop *, int> &indices,
                         const int offset,
                         WeldUVWrite *first,
                         const int stride)
{
  DisjointSet<int> groups(corners.size());
  for (const int i : corners.index_range()) {
    BMLoop *loop = corners[i].loop;
    for (BMLoop *side : {loop, loop->prev}) {
      BMLoop *other = side->radial_next;
      if (other == side || BM_elem_flag_test(side->e, BM_ELEM_SEAM)) {
        continue;
      }
      if (other->radial_next != side) {
        return false;
      }
      if (BM_loop_uv_share_edge_check(side, other, offset)) {
        BMLoop *neighbor = other->v == loop->v ? other : other->next;
        const int j = indices.lookup_default(neighbor, -1);
        if (j < 0) {
          return false;
        }
        groups.join(i, j);
      }
    }
  }

  Array<WeldUVSum, BM_DEFAULT_TOPOLOGY_STACK_SIZE> sums(corners.size(), WeldUVSum{});
  for (const int i : corners.index_range()) {
    WeldUVSum &sum = sums[groups.find_root(i)];
    const double2 uv(first[i * stride].uv);
    const double angle = corners[i].angle;
    const double weight = angle * corners[i].direction;
    sum.weighted += uv * weight;
    sum.weight += weight;
    sum.fallback += uv * angle;
    sum.angle += angle;
  }
  for (const int i : corners.index_range()) {
    const WeldUVSum &sum = sums[groups.find_root(i)];
    const float2 uv(sum.weight > 0 ? sum.weighted / sum.weight : sum.fallback / sum.angle);
    if (!is_finite_v2(uv)) {
      return false;
    }
    first[i * stride].uv = uv;
  }
  return true;
}

}  // namespace

bool axismeld_weld_preserve_uv(BMesh *bm, const Span<AxisMeldWeldMove> moves)
{
  if (!bm) {
    return false;
  }
  Vector<int> layers;
  for (int i = 0; i < bm->ldata.totlayer; i++) {
    const CustomDataLayer &layer = bm->ldata.layers[i];
    if (layer.type == CD_PROP_FLOAT2 && layer.name[0] && layer.name[0] != '.' &&
        !(layer.flag & CD_FLAG_NOCOPY))
    {
      if (layer.offset < 0) {
        return false;
      }
      layers.append(i);
    }
  }
  if (layers.is_empty()) {
    return true;
  }

  /* Bound both staged storage and repeated interpolation on large n-gons. */
  constexpr int max_fan_or_face = 1 << 16;
  constexpr int64_t max_writes = 1 << 20;
  int64_t samples_left = 1 << 24;
  Vector<WeldUVWrite> writes;
  Set<BMVert *> seen;
  for (const AxisMeldWeldMove &move : moves) {
    BMVert *v = move.vertex;
    if (!v || !seen.add(v) || !is_finite_v3(v->co) || !is_finite_v3(move.destination)) {
      return false;
    }
    if (equals_v3v3(v->co, move.destination)) {
      continue;
    }
    if (BM_elem_flag_test(v, BM_ELEM_HIDDEN)) {
      return false;
    }
    const int64_t start = writes.size();
    Vector<WeldCorner, 8> corners;
    Map<BMLoop *, int> indices;
    BMIter iter;
    BMLoop *loop;
    BM_ITER_ELEM (loop, &iter, v, BM_LOOPS_OF_VERT) {
      const int count = loop->f->len;
      if (count < 3 || count > max_fan_or_face || corners.size() >= max_fan_or_face ||
          writes.size() + layers.size() > max_writes || BM_elem_flag_test(loop->f, BM_ELEM_HIDDEN))
      {
        return false;
      }
      samples_left -= int64_t(count) * layers.size();
      if (samples_left < 0 || !sample_corner(bm->ldata, layers, loop, move.destination, writes)) {
        return false;
      }
      const float angle = angle_v3v3v3(loop->prev->v->co, v->co, loop->next->v->co);
      if (!std::isfinite(angle) || angle <= 0.0f) {
        return false;
      }
      indices.add_new(loop, int(corners.size()));
      corners.append({loop, angle, corner_direction(move, loop)});
    }
    if (corners.size() > 1) {
      for (const int i : layers.index_range()) {
        const int offset = bm->ldata.layers[layers[i]].offset;
        if (!join_corners(corners, indices, offset, &writes[start + i], int(layers.size()))) {
          return false;
        }
      }
    }
  }

  for (const WeldUVWrite &write : writes) {
    copy_v2_v2(write.destination, write.uv);
  }
  return true;
}

}  // namespace blender
