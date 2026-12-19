/* SPDX-FileCopyrightText: 2023 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <algorithm>
#include <climits>
#include <cmath>

#include "MEM_guardedalloc.h"

#include "DNA_theme_types.h"
#include "DNA_userdef_types.h"

#include "BKE_customdata.hh"

#include "BLI_map.hh"
#include "BLI_math_vector.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_set.hh"
#include "BLI_stack_c.hh"

#include "GPU_immediate.hh"
#include "GPU_matrix.hh"
#include "GPU_state.hh"

#include "ED_axismeld_isolate.hh"
#include "ED_mesh.hh"
#include "ED_mesh_loopcut_isolate.hh"

#include "UI_resources.hh"

#include "bmesh.hh"

namespace blender {

/* -------------------------------------------------------------------- */
/** \name Mesh Edge Ring Pre-Select
 * Public API:
 *
 * #EDBM_preselect_edgering_create
 * #EDBM_preselect_edgering_destroy
 * #EDBM_preselect_edgering_clear
 * #EDBM_preselect_edgering_draw
 * #EDBM_preselect_edgering_update_from_edge
 *
 * \{ */

static void edgering_vcos_get(BMVert *v[2][2],
                              float r_cos[2][2][3],
                              const Span<float3> vert_positions)
{
  if (!vert_positions.is_empty()) {
    int j, k;
    for (j = 0; j < 2; j++) {
      for (k = 0; k < 2; k++) {
        copy_v3_v3(r_cos[j][k], vert_positions[BM_elem_index_get(v[j][k])]);
      }
    }
  }
  else {
    int j, k;
    for (j = 0; j < 2; j++) {
      for (k = 0; k < 2; k++) {
        copy_v3_v3(r_cos[j][k], v[j][k]->co);
      }
    }
  }
}

static void edgering_vcos_get_pair(BMVert *v[2],
                                   float r_cos[2][3],
                                   const Span<float3> vert_positions)
{
  if (!vert_positions.is_empty()) {
    int j;
    for (j = 0; j < 2; j++) {
      copy_v3_v3(r_cos[j], vert_positions[BM_elem_index_get(v[j])]);
    }
  }
  else {
    int j;
    for (j = 0; j < 2; j++) {
      copy_v3_v3(r_cos[j], v[j]->co);
    }
  }
}

/**
 * Given two opposite edges in a face, finds the ordering of their vertices so
 * that cut preview lines won't cross each other.
 */
static void edgering_find_order(BMEdge *eed_last, BMEdge *eed, BMVert *eve_last, BMVert *v[2][2])
{
  BMLoop *l = eed->l;

  /* find correct order for v[1] */
  if (!(BM_edge_in_face(eed, l->f) && BM_edge_in_face(eed_last, l->f))) {
    BMIter liter;
    BM_ITER_ELEM (l, &liter, l, BM_LOOPS_OF_LOOP) {
      if (BM_edge_in_face(eed, l->f) && BM_edge_in_face(eed_last, l->f)) {
        break;
      }
    }
  }

  /* this should never happen */
  if (!l) {
    v[0][0] = eed->v1;
    v[0][1] = eed->v2;
    v[1][0] = eed_last->v1;
    v[1][1] = eed_last->v2;
    return;
  }

  BMLoop *l_other = BM_loop_other_edge_loop(l, eed->v1);
  const bool rev = (l_other == l->prev);
  while (!ELEM(l_other->v, eed_last->v1, eed_last->v2)) {
    l_other = rev ? l_other->prev : l_other->next;
  }

  if (l_other->v == eve_last) {
    v[0][0] = eed->v1;
    v[0][1] = eed->v2;
  }
  else {
    v[0][0] = eed->v2;
    v[0][1] = eed->v1;
  }
}

struct EditMesh_PreSelEdgeRing {
  float (*edges)[2][3];
  int edges_len;

  float (*verts)[3];
  int verts_len;

  /* Zero for native pre-selection, -1 for positioned cuts without an extra point,
   * otherwise the one-based endpoint in edges that intersects the picked edge. */
  int placement;
};

EditMesh_PreSelEdgeRing *EDBM_preselect_edgering_create()
{
  return MEM_new_zeroed<EditMesh_PreSelEdgeRing>(__func__);
}

void EDBM_preselect_edgering_destroy(EditMesh_PreSelEdgeRing *psel)
{
  EDBM_preselect_edgering_clear(psel);
  MEM_delete(psel);
}

void EDBM_preselect_edgering_clear(EditMesh_PreSelEdgeRing *psel)
{
  MEM_SAFE_DELETE(psel->edges);
  psel->edges_len = 0;

  MEM_SAFE_DELETE(psel->verts);
  psel->verts_len = 0;
  psel->placement = 0;
}

void EDBM_preselect_edgering_draw(EditMesh_PreSelEdgeRing *psel, const float matrix[4][4])
{
  if ((psel->edges_len == 0) && (psel->verts_len == 0)) {
    return;
  }

  const bool positioned = psel->placement != 0;
  const GPUDepthTest depth = positioned ? GPU_depth_test_get() : GPU_DEPTH_LESS_EQUAL;
  const GPUBlend blend = positioned ? GPU_blend_get() : GPU_BLEND_NONE;
  GPU_depth_test(GPU_DEPTH_NONE);
  GPU_blend(GPU_BLEND_ALPHA);

  GPU_matrix_push();
  GPU_matrix_mul(matrix);

  uint pos = GPU_vertformat_attr_add(immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32_32);

  if (psel->edges_len > 0) {
    float viewport[4];
    GPU_viewport_size_get_f(viewport);

    const float width = positioned ? GPU_line_width_get() : 0.0f;
    if (positioned) {
      GPU_line_width(1.0f);
      immBindBuiltinProgram(GPU_SHADER_3D_LINE_DASHED_UNIFORM_COLOR);
      immUniform2fv("viewport_size", &viewport[2]);
      immUniform1i("colors_len", 0);
      immUniform1f("dash_width", std::max(5.0f, 8.0f * UI_SCALE_FAC));
      immUniform1f("udash_factor", 0.62f);
      immUniformColor3f(0.12f, 1.0f, 0.28f);
    }
    else {
      immBindBuiltinProgram(GPU_SHADER_3D_POLYLINE_UNIFORM_COLOR);
      immUniform2fv("viewportSize", &viewport[2]);
      immUniformThemeColor3(TH_GIZMO_PRIMARY);
      immUniform1f("lineWidth", U.pixelsize);
    }
    immBegin(GPU_PRIM_LINES, psel->edges_len * 2);

    for (int i = 0; i < psel->edges_len; i++) {
      immVertex3fv(pos, psel->edges[i][0]);
      immVertex3fv(pos, psel->edges[i][1]);
    }

    immEnd();
    immUnbindProgram();
    if (positioned) {
      /* The getter returns physical pixels, the setter applies pixel size. */
      GPU_line_width(width / U.pixelsize);
    }
  }

  const int point_count = psel->verts_len + int(psel->placement > 0);
  if (point_count > 0) {
    GPU_program_point_size(true);
    immBindBuiltinProgram(GPU_SHADER_3D_POINT_UNIFORM_SIZE_UNIFORM_COLOR_AA);
    if (positioned) {
      immUniformColor3f(0.45f, 1.0f, 0.32f);
      immUniform1f("size", std::max(3.0f, (point_count == 1 ? 7.0f : 4.0f) * UI_SCALE_FAC));
    }
    else {
      immUniformThemeColor3(TH_GIZMO_PRIMARY);
      /* Same size as an edit mode vertex */
      immUniform1f("size",
                   2.0 * U.pixelsize *
                       max_ff(1.0f, ui::theme::get_value_f(TH_VERTEX_SIZE) * float(M_SQRT2) / 2.0f));
    }

    immBegin(GPU_PRIM_POINTS, point_count);
    if (psel->placement > 0) {
      const int endpoint = psel->placement - 1;
      immVertex3fv(pos, psel->edges[endpoint / 2][endpoint % 2]);
    }

    for (int i = 0; i < psel->verts_len; i++) {
      immVertex3fv(pos, psel->verts[i]);
    }

    immEnd();
    immUnbindProgram();
    GPU_program_point_size(false);
  }

  GPU_matrix_pop();

  GPU_depth_test(depth);
  GPU_blend(blend);
}

static void view3d_preselect_mesh_edgering_update_verts_from_edge(
    EditMesh_PreSelEdgeRing *psel,
    BMesh * /*bm*/,
    BMEdge *eed_start,
    int previewlines,
    const Span<float3> vert_positions)
{
  float v_cos[2][3];
  float (*verts)[3];
  int i, tot = 0;

  verts = MEM_new_array_uninitialized<float[3]>(previewlines, __func__);

  edgering_vcos_get_pair(&eed_start->v1, v_cos, vert_positions);

  for (i = 1; i <= previewlines; i++) {
    const float fac = (i / (float(previewlines) + 1));
    interp_v3_v3v3(verts[tot], v_cos[0], v_cos[1], fac);
    tot++;
  }

  psel->verts = verts;
  psel->verts_len = previewlines;
}

static void view3d_preselect_mesh_edgering_update_edges_from_edge(
    EditMesh_PreSelEdgeRing *psel,
    BMesh *bm,
    BMEdge *eed_start,
    int previewlines,
    const Span<float3> vert_positions)
{
  BMWalker walker;
  BMEdge *eed, *eed_last;
  BMVert *v[2][2] = {{nullptr}}, *eve_last;
  float (*edges)[2][3] = nullptr;
  BLI_Stack *edge_stack;

  int i, tot = 0;

  BMW_init(&walker,
           bm,
           BMW_EDGERING,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_FLAG_TEST_HIDDEN,
           BMW_NIL_LAY,
           BMW_DELIMIT_EDGE_RING_NGONS);

  edge_stack = BLI_stack_new(sizeof(BMEdge *), __func__);

  eed_last = nullptr;
  for (eed = eed_last = static_cast<BMEdge *>(BMW_begin(&walker, eed_start)); eed;
       eed = static_cast<BMEdge *>(BMW_step(&walker)))
  {
    BLI_stack_push(edge_stack, &eed);
  }
  BMW_end(&walker);

  eed_start = *static_cast<BMEdge **>(BLI_stack_peek(edge_stack));

  edges = static_cast<float (*)[2][3]>(MEM_new_uninitialized(
      (sizeof(*edges) * (BLI_stack_count(edge_stack) + (eed_last != eed_start))) * previewlines,
      __func__));

  eve_last = nullptr;
  eed_last = nullptr;

  while (!BLI_stack_is_empty(edge_stack)) {
    BLI_stack_pop(edge_stack, &eed);

    if (eed_last) {
      if (eve_last) {
        v[1][0] = v[0][0];
        v[1][1] = v[0][1];
      }
      else {
        v[1][0] = eed_last->v1;
        v[1][1] = eed_last->v2;
        eve_last = eed_last->v1;
      }

      edgering_find_order(eed_last, eed, eve_last, v);
      eve_last = v[0][0];

      for (i = 1; i <= previewlines; i++) {
        const float fac = (i / (float(previewlines) + 1));
        float v_cos[2][2][3];

        edgering_vcos_get(v, v_cos, vert_positions);

        interp_v3_v3v3(edges[tot][0], v_cos[0][0], v_cos[0][1], fac);
        interp_v3_v3v3(edges[tot][1], v_cos[1][0], v_cos[1][1], fac);
        tot++;
      }
    }
    eed_last = eed;
  }

  if ((eed_last != eed_start) &&
#ifdef BMW_EDGERING_NGON
      BM_edge_share_face_check(eed_last, eed_start)
#else
      BM_edge_share_quad_check(eed_last, eed_start)
#endif
  )
  {
    v[1][0] = v[0][0];
    v[1][1] = v[0][1];

    edgering_find_order(eed_last, eed_start, eve_last, v);

    for (i = 1; i <= previewlines; i++) {
      const float fac = (i / (float(previewlines) + 1));
      float v_cos[2][2][3];

      if (!v[0][0] || !v[0][1] || !v[1][0] || !v[1][1]) {
        continue;
      }

      edgering_vcos_get(v, v_cos, vert_positions);

      interp_v3_v3v3(edges[tot][0], v_cos[0][0], v_cos[0][1], fac);
      interp_v3_v3v3(edges[tot][1], v_cos[1][0], v_cos[1][1], fac);
      tot++;
    }
  }

  BLI_stack_free(edge_stack);

  psel->edges = edges;
  psel->edges_len = tot;
}

namespace ed::mesh::isolate::loopcut {

/* Also filter the fallback step of BMW_EDGERING: a visible opposite edge alone
 * does not permit stepping through a hidden face. */
static bool visible_edge(const void *data, const BMEdge *edge)
{
  const auto *scope = static_cast<const BMWalkFilter *>(data);
  return !BM_elem_flag_test(edge, BM_ELEM_HIDDEN) &&
         !BM_elem_flag_test(edge->v1, BM_ELEM_HIDDEN) &&
         !BM_elem_flag_test(edge->v2, BM_ELEM_HIDDEN) &&
         (!scope || scope->edge(scope->data, edge));
}

static bool visible_face(const void *data, const BMFace *face)
{
  const auto *scope = static_cast<const BMWalkFilter *>(data);
  return !BM_elem_flag_test(face, BM_ELEM_HIDDEN) && (!scope || scope->face(scope->data, face));
}

static bool gather_strip(BMesh *bm, BMEdge *seed, const BMWalkFilter &filter, Ring &ring)
{
  if (!visible_edge(filter.data, seed)) {
    return false;
  }

  Map<BMEdge *, int> indices;
  Set<BMVert *> vertices;
  BMWalker walker;
  BMW_init(&walker,
           bm,
           BMW_EDGERING,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_FLAG_TEST_HIDDEN,
           BMW_NIL_LAY,
           BMW_DELIMIT_EDGE_RING_NGONS);
  walker.loop_filter = &filter;
  bool simple = true;
  for (BMEdge *edge = static_cast<BMEdge *>(BMW_begin(&walker, seed)); edge;
       edge = static_cast<BMEdge *>(BMW_step(&walker)))
  {
    if (!indices.add(edge, int(ring.edges.size()))) {
      continue;
    }
    if ((!BM_edge_is_wire(edge) && !BM_edge_is_boundary(edge) && !BM_edge_is_manifold(edge)) ||
        !vertices.add(edge->v1) || !vertices.add(edge->v2))
    {
      simple = false;
      break;
    }
    ring.edges.append(edge);
  }
  BMW_end(&walker);
  const int start = indices.lookup_default(seed, -1);
  if (!simple || start < 0) {
    return false;
  }

  /* Use actual quad corners, never walker order or the face normal. Assign a
   * unique reference endpoint even when the seed is in the middle of an open strip. */
  Vector<BMVert *> origins(ring.edges.size(), nullptr);
  Vector<int> pending;
  pending.append(start);
  origins[start] = seed->v1;
  Set<BMFace *> exterior;
  Set<BMFace *> ends;
  while (!pending.is_empty()) {
    const int i = pending.pop_last();
    BMEdge *edge = ring.edges[i];
    BMIter iter;
    BMLoop *l;
    BM_ITER_ELEM (l, &iter, edge, BM_LOOPS_OF_EDGE) {
      if (!visible_face(filter.data, l->f)) {
        if (exterior.add(l->f)) {
          ring.boundary_only_faces.append(l->f);
        }
        continue;
      }
      if (l->f->len != 4) {
        /* Two ends on the same admitted n-gon could be connected by subdivision. */
        if (!ends.add(l->f)) {
          return false;
        }
        continue;
      }
      BMEdge *opposite = l->next->next->e;
      if (!visible_edge(filter.data, opposite)) {
        if (exterior.add(l->f)) {
          ring.boundary_only_faces.append(l->f);
        }
        continue;
      }
      const int j = indices.lookup_default(opposite, -1);
      if (j < 0 || j == i) {
        return false;
      }
      BMVert *origin = origins[i] == l->v ? l->prev->v : l->next->next->v;
      if (!origins[j]) {
        origins[j] = origin;
        pending.append(j);
      }
      else if (origins[j] != origin) {
        return false;
      }
      if (i < j) {
        ring.pairs.append(l);
        ring.pair_indices.append(int2(i, j));
      }
    }
  }
  for (const int64_t i : ring.edges.index_range()) {
    if (!origins[i]) {
      return false;
    }
    ring.reversed.append(origins[i] != ring.edges[i]->v1);
  }
  ring.seed = seed;
  return true;
}

Result gather(BMesh *bm, BMEdge *seed, const Mask *mask, Ring &ring)
{
  ring = Ring{};
  if (!bm || !seed || (mask && (bm->totedge != mask->edges.size() ||
                               bm->totface != mask->faces.size())))
  {
    return Result::Invalid;
  }
  BMWalkFilter scope{};
  if (mask) {
    BM_mesh_elem_index_ensure(bm, BM_EDGE | BM_FACE);
    scope = walk_filter(mask);
  }
  const BMWalkFilter filter{mask ? &scope : nullptr, visible_edge, visible_face};
  if (!gather_strip(bm, seed, filter, ring)) {
    ring = Ring{};
    return Result::Invalid;
  }
  if (!mask && !CustomData_has_layer(&bm->vdata, CD_SHAPEKEY)) {
    ring.original_vert_count = bm->totvert;
  }
  return Result::Ready;
}

Result position(BMEdge *seed, float factor, const bool equal, const bool flipped, Ring &ring)
{
  ring.fitted.clear();
  ring.endpoints.clear();
  ring.factors.clear();
  if (!seed || seed != ring.seed || !std::isfinite(factor) ||
      ring.reversed.size() != ring.edges.size())
  {
    return Result::Invalid;
  }
  constexpr float margin = 0.0001f;
  factor = std::clamp(factor, margin, 1.0f - margin);
  const bool from_end = equal && ((factor > 0.5f) != flipped);
  float distance = (from_end ? 1.0f - factor : factor) * len_v3v3(seed->v1->co, seed->v2->co);
  if (equal) {
    /* Clamp the common offset, never each transverse edge independently. */
    for (const BMEdge *edge : ring.edges) {
      distance = std::min(distance, (1.0f - margin) * len_v3v3(edge->v1->co, edge->v2->co));
    }
  }
  ring.factors.reserve(ring.edges.size());
  for (const int64_t i : ring.edges.index_range()) {
    BMEdge *edge = ring.edges[i];
    const float length = len_v3v3(edge->v1->co, edge->v2->co);
    if (!(length > 0.0f) || !std::isfinite(length)) {
      ring.factors.clear();
      return Result::Invalid;
    }
    float local = factor;
    if (equal) {
      const float amount = std::clamp(distance / length, margin, 1.0f - margin);
      local = from_end ? 1.0f - amount : amount;
    }
    ring.factors.append(std::clamp(ring.reversed[i] ? 1.0f - local : local, margin, 1.0f - margin));
  }
  return Result::Ready;
}

/* Across the quad strip use the unique continuation which does not turn
 * into either incident face. A boundary may have no outer support. */
static bool flow_support(BMEdge *input, BMVert *v, BMVert *&outer)
{
  outer = nullptr;
  if (BM_elem_flag_test(v, BM_ELEM_HIDDEN) || !BM_vert_is_manifold(v)) {
    return false;
  }
  const bool boundary = BM_vert_is_boundary(v);
  const int edges = BM_vert_edge_count(v);
  const bool corner = boundary && edges == 2 && BM_vert_face_count(v) == 1;
  if (!corner && (edges != (boundary ? 3 : 4) || BM_vert_face_count(v) != (boundary ? 2 : 4))) {
    return false;
  }
  BMIter iter;
  BMFace *face;
  BM_ITER_ELEM (face, &iter, v, BM_FACES_OF_VERT) {
    if (face->len != 4 || BM_elem_flag_test(face, BM_ELEM_HIDDEN)) {
      return false;
    }
  }
  BMEdge *edge;
  BM_ITER_ELEM (edge, &iter, v, BM_EDGES_OF_VERT) {
    if (BM_elem_flag_test(edge, BM_ELEM_HIDDEN) ||
        !(BM_edge_is_boundary(edge) || BM_edge_is_contiguous(edge)))
    {
      return false;
    }
    if (edge != input && !BM_edge_share_face_check(input, edge)) {
      if (outer) {
        return false;
      }
      outer = BM_edge_other_vert(edge, v);
      if (BM_elem_flag_test(outer, BM_ELEM_HIDDEN)) {
        return false;
      }
    }
  }
  return outer || boundary;
}

/* Use the same projected cubic section as Edit Edge Flow, evaluated directly
 * on the uncut mesh. Keep the actual split factor for all mesh attributes. */
bool flow_point(BMEdge *edge,
                const float t,
                const float3 &base,
                const float strength,
                float3 &result)
{
  BMVert *before, *after;
  if (!flow_support(edge, edge->v1, before) ||
      !flow_support(edge, edge->v2, after) || before == after)
  {
    return false;
  }
  const float3 a(edge->v1->co), b(edge->v2->co);
  const float3 chord = b - a;
  const float length = math::length(chord);
  if (!(length > 0.0f) || !std::isfinite(length)) {
    return false;
  }
  const float3 axis = chord / length;
  auto handle = [&](const float3 &side, const float3 &direction, BMVert *outer, float3 &target) {
    const float3 tangent = outer ? side - float3(outer->co) : direction;
    const float forward = math::dot(tangent, direction);
    if (!(forward > 0.35f * math::length(tangent)) || !std::isfinite(forward)) {
      return false;
    }
    target = side + tangent * (length / (3.0f * forward));
    return true;
  };
  float3 p, q;
  if (!handle(a, axis, before, p) || !handle(b, -axis, after, q)) {
    return false;
  }
  const float3 mid = math::interpolate(p, q, t);
  const float3 first = math::interpolate(math::interpolate(a, p, t), mid, t);
  const float3 last = math::interpolate(mid, math::interpolate(q, b, t), t);
  result = math::interpolate(base, math::interpolate(first, last, t), strength);
  if (math::length_squared(result - base) <= 1.0e-12f * length * length) {
    result = base;
  }
  return is_finite_v3(result);
}

static bool flow_quad_safe(const float3 &normal,
                                 const float3 &a,
                                 const float3 &b,
                                 const float3 &c,
                                 const float3 &d)
{
  const float3 corners[] = {a, b, c, d};
  for (int i = 0; i < 4; i++) {
    const float3 next = corners[(i + 1) % 4] - corners[i];
    const float3 prev = corners[(i + 3) % 4] - corners[i];
    const float area = math::dot(math::cross(next, prev), normal);
    if (!std::isfinite(area) || !(area > 1.0e-6f * math::length(next) * math::length(prev))) {
      return false;
    }
  }
  return true;
}

bool flow_quad(BMLoop *loop, const float3 &p, const float3 &q)
{
  float3 normal;
  if (!loop || !(BM_face_calc_normal(loop->f, normal) > 0.0f)) {
    return false;
  }
  const float3 a(loop->v->co), b(loop->next->v->co);
  const float3 c(loop->next->next->v->co), d(loop->prev->v->co);
  return flow_quad_safe(normal, a, b, c, d) && flow_quad_safe(normal, a, p, q, d) &&
         flow_quad_safe(normal, p, b, c, q);
}

bool fit_flow(Ring &ring, const float strength)
{
  ring.fitted.clear();
  ring.endpoints.clear();
  if (!(strength > 0.0f && strength <= 1.0f) || ring.original_vert_count <= 0 ||
      ring.pairs.is_empty() || ring.pairs.size() != ring.pair_indices.size() ||
      !ring.boundary_only_faces.is_empty() ||
      (!ring.factors.is_empty() && ring.factors.size() != ring.edges.size()))
  {
    return false;
  }

  Vector<float3> targets;
  targets.reserve(ring.edges.size());
  for (const int64_t i : ring.edges.index_range()) {
    BMEdge *edge = ring.edges[i];
    const float t = ring.factors.is_empty() ? 0.5f : ring.factors[i];
    if (!(t > 0.0f && t < 1.0f)) {
      return false;
    }
    float3 base, target;
    interp_v3_v3v3(base, edge->v1->co, edge->v2->co, t);
    if (!is_finite_v3(base) || equals_v3v3(base, edge->v1->co) ||
        equals_v3v3(base, edge->v2->co) || !flow_point(edge, t, base, strength, target))
    {
      return false;
    }
    targets.append(target);
  }
  for (const int64_t i : ring.pairs.index_range()) {
    const int2 pair = ring.pair_indices[i];
    if (!flow_quad(ring.pairs[i], targets[pair.x], targets[pair.y])) {
      return false;
    }
  }

  ring.endpoints.reserve(ring.edges.size());
  for (BMEdge *edge : ring.edges) {
    ring.endpoints.append(Ring::Endpoints{edge->v1, edge->v2});
  }
  ring.fitted = std::move(targets);
  return true;
}

bool apply_flow(BMesh *bm, const Ring &ring)
{
  const int64_t count = ring.edges.size();
  if (!bm || !count || ring.original_vert_count <= 0 ||
      bm->totvert != ring.original_vert_count + count ||
      ring.fitted.size() != count || ring.endpoints.size() != count ||
      CustomData_has_layer(&bm->vdata, CD_SHAPEKEY))
  {
    return false;
  }

  /* BM_edge_split(edge, edge->v1, ...) keeps the original edge on the v2 side.
   * Resolve by topology, not selection flags, mesh ordinals or proximity. */
  Vector<BMVert *> splits;
  splits.reserve(count);
  Set<BMVert *> seen;
  for (const int64_t i : ring.edges.index_range()) {
    const Ring::Endpoints &ends = ring.endpoints[i];
    BMVert *split = nullptr;
    BMIter iter;
    BMEdge *edge;
    BM_ITER_ELEM (edge, &iter, ends.second, BM_EDGES_OF_VERT) {
      if (edge == ring.edges[i]) {
        split = BM_edge_other_vert(edge, ends.second);
        break;
      }
    }
    if (!split || split == ends.first || !seen.add(split) ||
        BM_elem_flag_test(split, BM_ELEM_HIDDEN) || !BM_edge_exists(ends.first, split) ||
        BM_edge_exists(ends.first, ends.second) || !is_finite_v3(ring.fitted[i]))
    {
      return false;
    }
    splits.append(split);
  }
  for (const int2 pair : ring.pair_indices) {
    BMEdge *cross = BM_edge_exists(splits[pair.x], splits[pair.y]);
    if (!cross || !BM_edge_is_manifold(cross) || cross->l->f->len != 4 ||
        cross->l->radial_next->f->len != 4)
    {
      return false;
    }
  }

  for (const int64_t i : splits.index_range()) {
    copy_v3_v3(splits[i]->co, ring.fitted[i]);
  }
  BM_mesh_normals_update(bm);
  return true;
}

Result preview_position(EditMesh_PreSelEdgeRing *psel,
                        BMesh *bm,
                        const Ring &ring,
                        const int cuts,
                        const Span<float3> vert_positions)
{
  if (!psel) {
    return Result::Invalid;
  }
  EDBM_preselect_edgering_clear(psel);
  if (!bm || cuts <= 0 || cuts >= INT_MAX || ring.edges.is_empty() ||
      ring.reversed.size() != ring.edges.size() ||
      (!ring.factors.is_empty() && ring.factors.size() != ring.edges.size()) ||
      ring.edges.size() > INT_MAX / 2 / cuts ||
      ring.pair_indices.size() > INT_MAX / 2 / cuts)
  {
    return Result::Invalid;
  }
  if (!vert_positions.is_empty()) {
    if (vert_positions.size() < bm->totvert) {
      return Result::Invalid;
    }
    BM_mesh_elem_index_ensure(bm, BM_VERT);
  }

  auto point = [&](const int edge_index, const int cut, float r_co[3]) {
    if (cuts == 1 && vert_positions.is_empty() && ring.fitted.size() == ring.edges.size()) {
      copy_v3_v3(r_co, ring.fitted[edge_index]);
      return;
    }
    const BMEdge *edge = ring.edges[edge_index];
    BMVert *ends[2] = {edge->v1, edge->v2};
    float coords[2][3];
    edgering_vcos_get_pair(ends, coords, vert_positions);
    float t = 0.5f;
    if (cuts > 1) {
      const int step = ring.reversed[edge_index] ? cuts - cut : cut + 1;
      t = float(step) / (float(cuts) + 1.0f);
    }
    else if (!ring.factors.is_empty()) {
      t = ring.factors[edge_index];
    }
    interp_v3_v3v3(r_co, coords[0], coords[1], t);
  };

  psel->placement = -1;
  /* Ctrl-click can leave unconnected picked edges on either side of a gap. */
  if (ring.pair_indices.size() + 1 < ring.edges.size() || ring.pair_indices.is_empty()) {
    Vector<bool> paired(ring.edges.size(), false);
    for (const int2 pair : ring.pair_indices) {
      paired[pair.x] = paired[pair.y] = true;
    }
    const int64_t count = std::count(paired.begin(), paired.end(), false);
    if (count) {
      psel->verts = MEM_new_array_uninitialized<float[3]>(count * cuts, __func__);
      for (const int64_t i : paired.index_range()) {
        if (!paired[i]) {
          for (int j = 0; j < cuts; ++j) {
            point(int(i), j, psel->verts[psel->verts_len++]);
          }
        }
      }
    }
  }
  if (!ring.pair_indices.is_empty()) {
    psel->edges = MEM_new_array_uninitialized<float[2][3]>(ring.pair_indices.size() * cuts,
                                                           __func__);
    for (const int2 pair : ring.pair_indices) {
      /* Reuse the final preview coordinates, including any cage or flow adjustment.
       * A seed can belong to two adjacent quads. Mark its intersection only once. */
      if (cuts == 1 && psel->placement < 0) {
        if (ring.edges[pair.x] == ring.seed) {
          psel->placement = 2 * psel->edges_len + 1;
        }
        else if (ring.edges[pair.y] == ring.seed) {
          psel->placement = 2 * psel->edges_len + 2;
        }
      }
      for (int i = 0; i < cuts; i++) {
        auto &line = psel->edges[psel->edges_len++];
        point(pair.x, i, line[0]);
        point(pair.y, i, line[1]);
      }
    }
  }
  return Result::Ready;
}

Result gather(BMesh *bm, BMEdge *seed, const Mask &mask, Ring &ring)
{
  if (!seed || bm->totedge != mask.edges.size() || bm->totface != mask.faces.size()) {
    return Result::Invalid;
  }
  BM_mesh_elem_index_ensure(bm, BM_EDGE | BM_FACE);
  const BMWalkFilter filter = walk_filter(&mask);
  if (!filter.edge(&mask, seed)) {
    return Result::Invalid;
  }

  BMWalker walker;
  BMW_init(&walker,
           bm,
           BMW_EDGERING,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_FLAG_TEST_HIDDEN,
           BMW_NIL_LAY,
           BMW_DELIMIT_EDGE_RING_NGONS);
  walker.loop_filter = &filter;
  Set<BMEdge *> members;
  for (BMEdge *e = static_cast<BMEdge *>(BMW_begin(&walker, seed)); e;
       e = static_cast<BMEdge *>(BMW_step(&walker)))
  {
    if (members.add(e)) {
      ring.edges.append(e);
    }
  }
  BMW_end(&walker);
  if (!members.contains(seed)) {
    return Result::Invalid;
  }

  /* A single excluded face can touch both ends of the ring. Keep its boundary
   * conforming without letting subdivision connect those ends through it. */
  Set<BMFace *> exterior;
  for (BMEdge *e : ring.edges) {
    BMIter iter;
    BMLoop *l;
    BM_ITER_ELEM (l, &iter, e, BM_LOOPS_OF_EDGE) {
      if (!filter.face(&mask, l->f)) {
        if (exterior.add(l->f)) {
          ring.boundary_only_faces.append(l->f);
        }
        continue;
      }
      if (l->f->len == 4) {
        BMEdge *opposite = l->next->next->e;
        if (BM_elem_index_get(e) < BM_elem_index_get(opposite) && members.contains(opposite)) {
          ring.pairs.append(l);
        }
      }
    }
  }
  return Result::Ready;
}

Result preview(EditMesh_PreSelEdgeRing *psel,
               BMesh *bm,
               BMEdge *seed,
               const Mask &mask,
               const int cuts)
{
  EDBM_preselect_edgering_clear(psel);
  Ring ring;
  const Result result = gather(bm, seed, mask, ring);
  if (result != Result::Ready || cuts <= 0) {
    return result;
  }
  if (ring.edges.size() == 1) {
    view3d_preselect_mesh_edgering_update_verts_from_edge(psel, bm, seed, cuts, {});
    return result;
  }
  /* Interpolate directly in each admitted quad. Never infer closure from arbitrary
   * shared faces at the ends of the walk. Only original BMesh coordinates are supported. */
  if (ring.pairs.size() > INT_MAX / 2 / cuts) {
    return Result::Invalid;
  }
  psel->edges = MEM_new_array_uninitialized<float[2][3]>(ring.pairs.size() * cuts, __func__);
  for (const BMLoop *l : ring.pairs) {
    for (int i = 0; i < cuts; i++) {
      const float fac = float(i + 1) / (float(cuts) + 1);
      auto &line = psel->edges[psel->edges_len++];
      interp_v3_v3v3(line[0], l->v->co, l->next->v->co, fac);
      interp_v3_v3v3(line[1], l->prev->v->co, l->next->next->v->co, fac);
    }
  }
  return result;
}

}  // namespace ed::mesh::isolate::loopcut

void EDBM_preselect_edgering_update_from_edge(EditMesh_PreSelEdgeRing *psel,
                                              BMesh *bm,
                                              BMEdge *eed_start,
                                              int previewlines,
                                              const Span<float3> vert_positions)
{
  EDBM_preselect_edgering_clear(psel);

  if (!vert_positions.is_empty()) {
    BM_mesh_elem_index_ensure(bm, BM_VERT);
  }

  if (BM_edge_is_any_face_len_test(eed_start, 4)) {
    view3d_preselect_mesh_edgering_update_edges_from_edge(
        psel, bm, eed_start, previewlines, vert_positions);
  }
  else {
    view3d_preselect_mesh_edgering_update_verts_from_edge(
        psel, bm, eed_start, previewlines, vert_positions);
  }
}

/** \} */

}  // namespace blender
