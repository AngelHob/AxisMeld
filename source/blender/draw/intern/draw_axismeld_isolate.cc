/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup draw
 *
 * The mesh cache is shared by all windows. Request its normal batches, then
 * borrow their VBOs after extraction and replace only the indices in draw-local
 * copies. The face-corner picker also substitutes a draw-local position buffer.
 * Native selection IDs remain in the original, uncompressed domains.
 */

#include <algorithm>
#include <memory>

#include "MEM_guardedalloc.h"

#include "BLI_bit_span_ops.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_vector_types.hh"
#include "BLI_threads.hh"
#include "BLI_vector.hh"

#include "BKE_attribute.hh"
#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_mesh.hh"
#include "BKE_mesh_types.hh"
#include "BKE_wm_runtime.hh"

#include "DEG_depsgraph_query.hh"

#include "DNA_layer_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_windowmanager_types.h"

#include "ED_axismeld_isolate.hh"
#include "ED_axismeld_layout.hh"
#include "ED_axismeld_masked_copy.hh"

#include "GPU_batch.hh"
#include "GPU_index_buffer.hh"
#include "GPU_vertex_buffer.hh"
#include "GPU_vertex_format.hh"

#include "RNA_access.hh"

#include "WM_types.hh"
#include "wm_event_system.hh"

#include "bmesh.hh"
#include "draw_context_private.hh"

#include "draw_axismeld_isolate.hh"

namespace blender::draw {

using ed::mesh::isolate::Mask;

struct AxisMeldIsolateDraw {
  const Mesh *target;
  const BMEditMesh *edit = nullptr;
  Vector<std::unique_ptr<AxisMeldIsolateDraw>, 1> copies;
  AxisMeldIsolateDraw *active_copy = nullptr;
  const Mask *mask = nullptr;
  float corner_scale = 0.0f;
  gpu::VertBufPtr corner_positions;
  bool collecting = true;
  bool complete = false;

  struct Request {
    gpu::Batch *source;
    gpu::Batch *filtered;
    IsolateElements kind;
    int material;
  };
  Vector<Request, 12> pending;
  Vector<gpu::Batch *> per_material;

  gpu::Batch *request(gpu::Batch *source, IsolateElements kind, const int material = -1)
  {
    if (!source) {
      return nullptr;
    }
    for (const Request &previous : pending) {
      if (previous.source == source) {
        return previous.filtered;
      }
    }
    gpu::Batch *filtered = GPU_batch_calloc();
    pending.append({source, filtered, kind, material});
    return filtered;
  }

  ~AxisMeldIsolateDraw()
  {
    for (Request &request : pending) {
      GPU_batch_discard(request.filtered);
    }
  }
};

static AxisMeldIsolateDraw *for_mesh(const Mesh &mesh)
{
  if (!DRWContext::is_active()) {
    return nullptr;
  }
  const DRWContext &ctx = DRWContext::get_active();
  AxisMeldIsolateDraw *state = ctx.data ? ctx.data->axismeld_isolate : nullptr;
  if (state && state->active_copy) {
    state = state->active_copy;
  }
  return state && state->collecting && state->target == &mesh ? state : nullptr;
}

gpu::Batch *axismeld_isolate_batch(Mesh &mesh, gpu::Batch *source, const IsolateElements kind)
{
  AxisMeldIsolateDraw *state = for_mesh(mesh);
  return state ? state->request(source, kind) : source;
}

Span<gpu::Batch *> axismeld_isolate_materials(Mesh &mesh, const Span<gpu::Batch *> source)
{
  AxisMeldIsolateDraw *state = for_mesh(mesh);
  if (!state) {
    return source;
  }
  if (state->per_material.is_empty()) {
    for (const int i : source.index_range()) {
      state->per_material.append(state->request(source[i], IsolateElements::Triangles, i));
    }
  }
  return state->per_material;
}

/* The handler owns the lifetime, region and source ID. There is no display flag to
 * serialize, copy into a second window, or reset after cancellation or file load. */
static float face_corner_scale(const DRWContext &ctx)
{
  if (ctx.mode != DRWContext::VIEWPORT || !ctx.evil_C || !ctx.object_edit ||
      ctx.object_edit->type != OB_MESH || !BLI_thread_is_main())
  {
    return 0.0f;
  }
  const wmWindow *window = CTX_wm_window(ctx.evil_C);
  if (!window || !window->runtime) {
    return 0.0f;
  }
  for (const wmEventHandler &base : window->runtime->modalhandlers) {
    if (base.type != WM_HANDLER_TYPE_OP || (base.flag & WM_HANDLER_DO_FREE)) {
      continue;
    }
    const auto &handler = reinterpret_cast<const wmEventHandler_Op &>(base);
    const wmOperator *op = handler.op;
    if (handler.context.region == ctx.region && op && op->ptr &&
        STREQ(op->type->idname, "MESH_OT_axismeld_face_corners") &&
        uint(RNA_int_get(op->ptr, "display_uid")) == DEG_get_original(ctx.object_edit)->id.session_uid)
    {
      const float scale = RNA_float_get(op->ptr, "display_scale");
      return scale > 0.0f && scale < 1.0f ? scale : 0.0f;
    }
  }
  return 0.0f;
}

bool axismeld_face_corners_active(const DRWContext &ctx)
{
  return ctx.data && ctx.data->axismeld_isolate && ctx.data->axismeld_isolate->corner_scale > 0.0f;
}

int axismeld_isolate_session(const DRWContext &ctx)
{
  if (axismeld_face_corners_active(ctx)) {
    return -2; /* Invalidate Workbench's temporal history on both entry and exit. */
  }
  /* This value only invalidates viewport temporal history. Local sessions are positive,
   * and surface cage display is mutually exclusive with Local View. */
  if (ctx.axismeld_surface_cage) {
    return -1;
  }
  return ctx.data && ctx.data->axismeld_isolate ? ED_axismeld_isolate_session_get(ctx.v3d) : 0;
}

uint64_t axismeld_isolate_copy_revision(const DRWContext &ctx)
{
  return ctx.data && ctx.data->axismeld_isolate ? ed::mesh::isolate::copy_revision(ctx.v3d) : 0;
}

void axismeld_isolate_begin(DRWContext &ctx)
{
  /* Object and material eyedroppers use the ordinary overlay prepass in edit mode. */
  if (!ctx.v3d || !ctx.region ||
      (ELEM(ctx.mode, DRWContext::SELECT_OBJECT, DRWContext::SELECT_OBJECT_MATERIAL) &&
       (!ctx.object_edit || !ed::mesh::isolate::active_session(ctx.v3d))) ||
      !ELEM(ctx.mode,
            DRWContext::VIEWPORT,
            DRWContext::SELECT_EDIT_MESH,
            DRWContext::SELECT_OBJECT,
            DRWContext::SELECT_OBJECT_MATERIAL,
            DRWContext::DEPTH,
            DRWContext::DEPTH_ACTIVE_OBJECT))
  {
    return;
  }
  const Mask *mask = ed::mesh::isolate::drawing_mask(ctx.v3d, ctx.object_edit, ctx.depsgraph);
  const float corner_scale = mask ? 0.0f : face_corner_scale(ctx);
  if ((!mask && !corner_scale) || ctx.data->axismeld_isolate) {
    return;
  }
  const Object &object = *ctx.object_edit;
  const Mesh &mesh = DRW_object_get_data_for_drawing<Mesh>(object);
  const Mesh *orig = id_cast<const Mesh *>(DEG_get_original(&object)->data);
  const BMEditMesh *edit = orig->runtime->edit_mesh.get();
  if (!edit || (corner_scale && !edit->bm->totloop) ||
      &mesh != DRW_object_get_editmesh_cage_for_drawing(object) ||
      edit->looptris.size() != edit->bm->totloop - 2 * edit->bm->totface)
  {
    return;
  }
  auto *state = MEM_new<AxisMeldIsolateDraw>(__func__);
  state->target = &mesh;
  state->edit = edit;
  state->mask = mask;
  state->corner_scale = corner_scale;
  /* A complete mask can use the ordinary viewport batches. Checking faces alone would
   * show unrelated loose edges or vertices. Keep the session for temporal history. */
  if (mask && ctx.mode == DRWContext::VIEWPORT && !bits::find_first_0_index(mask->faces) &&
      !bits::find_first_0_index(mask->edges) && !bits::find_first_0_index(mask->verts))
  {
    state->collecting = false;
    state->complete = true;
  }
  ctx.data->axismeld_isolate = state;
}

bool axismeld_isolate_copy_candidate(const DRWContext &ctx, const Object &evaluated)
{
  return ctx.data && ctx.data->axismeld_isolate && ctx.data->axismeld_isolate->mask &&
         evaluated.type == OB_MESH &&
         !(evaluated.base_flag & BASE_FROM_DUPLI) &&
         ed::mesh::isolate::copy_candidate(ctx.v3d, &evaluated);
}

bool axismeld_isolate_copy_begin(DRWContext &ctx, const Object &evaluated)
{
  AxisMeldIsolateDraw *state = ctx.data ? ctx.data->axismeld_isolate : nullptr;
  if (!state || !state->mask || state->active_copy || evaluated.type != OB_MESH ||
      evaluated.mode != OB_MODE_OBJECT || (evaluated.base_flag & (BASE_FROM_DUPLI | BASE_SELECTED)) ||
      (evaluated.dtx & OB_DRAW_IN_FRONT) || evaluated.dt < OB_SOLID ||
      !evaluated.modifiers.is_empty() || !evaluated.data ||
      !ELEM(ctx.mode,
            DRWContext::VIEWPORT,
            DRWContext::DEPTH,
            DRWContext::SELECT_OBJECT,
            DRWContext::SELECT_OBJECT_MATERIAL))
  {
    return false;
  }
  const Mesh &mesh = *id_cast<const Mesh *>(evaluated.data);
  if (state->target == &mesh || mesh.runtime->wrapper_type != ME_WRAPPER_TYPE_MDATA ||
      mesh.runtime->edit_mesh || BKE_subsurf_modifier_has_gpu_subdiv(&mesh) ||
      &DRW_object_get_data_for_drawing<Mesh>(evaluated) != &mesh ||
      mesh.faces_num != state->mask->faces.size() || mesh.edges_num != state->mask->edges.size() ||
      mesh.verts_num != state->mask->verts.size() ||
      ed::mesh::isolate::copy_mask(ctx.v3d, &evaluated, &mesh, ctx.depsgraph, state->mask) !=
          state->mask)
  {
    return false;
  }
  if (!state->collecting) {
    /* A complete mask uses native batches, but never accept a late request after finish. */
    return state->complete;
  }
  auto copy = std::make_unique<AxisMeldIsolateDraw>();
  copy->target = &mesh;
  copy->mask = state->mask;
  state->active_copy = copy.get();
  state->copies.append(std::move(copy));
  return true;
}

void axismeld_isolate_copy_end(DRWContext &ctx)
{
  ctx.data->axismeld_isolate->active_copy = nullptr;
}

struct VisibleIndices {
  Vector<uint3> triangles;
  Vector<uint2> edges;
  Vector<uint> vertices;
  Vector<uint> centers;
  Vector<Vector<uint3>> materials;

  void extract_copy(const AxisMeldIsolateDraw &state)
  {
    const Mesh &mesh = *state.target;
    const OffsetIndices<int> faces = mesh.faces();
    const Span<int> corner_edges = mesh.corner_edges();
    const Span<int> corner_verts = mesh.corner_verts();
    const int slots = int(state.per_material.size());
    materials.resize(slots);
    const VArray<int> material = *mesh.attributes().lookup<int>("material_index",
                                                               bke::AttrDomain::Face);
    bool need_tris = false, need_edges = false, need_verts = false;
    for (const auto &request : state.pending) {
      need_tris |= request.kind == IsolateElements::Triangles;
      need_edges |= request.kind == IsolateElements::Edges;
      need_verts |= request.kind == IsolateElements::Vertices;
    }
    const Span<int3> tris = need_tris ? mesh.corner_tris() : Span<int3>();
    BitVector<> seen_edges(need_edges ? mesh.edges_num : 0);
    BitVector<> seen_verts(need_verts ? mesh.verts_num : 0);
    bits::foreach_1_index(state.mask->faces, [&](const int i) {
      if (need_tris) {
        const int slot = slots && material ? std::clamp(material[i], 0, slots - 1) : 0;
        for (const int3 tri : tris.slice(bke::mesh::face_triangles_range(faces, i))) {
          const uint3 corners(tri);
          triangles.append(corners);
          if (slots) {
            materials[slot].append(corners);
          }
        }
      }
      if (need_edges || need_verts) {
        const IndexRange face = faces[i];
        for (const int corner : face) {
          if (need_edges && !seen_edges[corner_edges[corner]]) {
            seen_edges[corner_edges[corner]].set();
            edges.append(uint2(corner, bke::mesh::face_corner_next(face, corner)));
          }
          if (need_verts && !seen_verts[corner_verts[corner]]) {
            seen_verts[corner_verts[corner]].set();
            vertices.append(uint(corner));
          }
        }
      }
    });
  }

  void extract(const AxisMeldIsolateDraw &state)
  {
    const Mask &mask = *state.mask;
    BMesh *bm = state.edit->bm;
    /* On a warm batch cache, extraction can skip its normal loop-index update.
     * A tool may have used the loop indices as scratch space since the previous draw. */
    BM_mesh_elem_index_ensure(bm, BM_LOOP);
    const int slots = int(state.per_material.size());
    materials.resize(slots);

    BM_mesh_elem_table_ensure(bm, BM_VERT | BM_EDGE | BM_FACE);
    bits::foreach_1_index(mask.faces, [&](const int i) {
      const BMFace *face = BM_face_at_index(bm, i);
      /* Use the same triangle range as the native edit-mesh extractor, including
       * n-gons and gaps between disjoint patches. */
      const int start = poly_to_tri_count(i, BM_elem_index_get(BM_FACE_FIRST_LOOP(face)));
      centers.append(uint(i));
      for (const int j : IndexRange(start, face->len - 2)) {
        const auto &corners = state.edit->looptris[j];
        const uint3 tri(uint(BM_elem_index_get(corners[0])),
                        uint(BM_elem_index_get(corners[1])),
                        uint(BM_elem_index_get(corners[2])));
        triangles.append(tri);
        if (slots) {
          materials[std::clamp(int(face->mat_nr), 0, slots - 1)].append(tri);
        }
      }
    });
    bits::foreach_1_index(mask.edges, [&](const int i) {
      if (const BMLoop *l = BM_edge_find_first_loop_visible(BM_edge_at_index(bm, i))) {
        edges.append(uint2(BM_elem_index_get(l), BM_elem_index_get(l->next)));
      }
    });
    bits::foreach_1_index(mask.verts, [&](const int i) {
      if (const BMLoop *l = BM_vert_find_first_loop_visible(BM_vert_at_index(bm, i))) {
        vertices.append(uint(BM_elem_index_get(l)));
      }
    });
  }

  gpu::IndexBuf *build(const AxisMeldIsolateDraw::Request &request) const
  {
    GPUIndexBufBuilder builder;
    const uint len = GPU_vertbuf_get_vertex_len(request.source->verts[0]);
    switch (request.kind) {
      case IsolateElements::Triangles: {
        const Vector<uint3> &list = request.material < 0 ? triangles : materials[request.material];
        GPU_indexbuf_init(&builder, GPU_PRIM_TRIS, std::max(1u, uint(list.size())), len);
        for (const uint3 tri : list) {
          GPU_indexbuf_add_tri_verts(&builder, tri.x, tri.y, tri.z);
        }
        break;
      }
      case IsolateElements::Edges:
        GPU_indexbuf_init(&builder, GPU_PRIM_LINES, std::max(1u, uint(edges.size())), len);
        for (const uint2 edge : edges) {
          GPU_indexbuf_add_line_verts(&builder, edge.x, edge.y);
        }
        break;
      case IsolateElements::Vertices:
      case IsolateElements::FaceDots: {
        const Vector<uint> &list = request.kind == IsolateElements::FaceDots ? centers : vertices;
        GPU_indexbuf_init(&builder, GPU_PRIM_POINTS, std::max(1u, uint(list.size())), len);
        for (const uint point : list) {
          GPU_indexbuf_add_point_vert(&builder, point);
        }
        break;
      }
      case IsolateElements::Loose:
        /* The closure of a face domain never includes unrelated loose edges. */
        GPU_indexbuf_init(&builder, GPU_PRIM_LINES, 1, len);
        break;
    }
    return GPU_indexbuf_build(&builder);
  }
};

/* Mesh positions in the GPU cache are already gathered per face corner. Reuse all
 * other streams and material batches, including normals and the original tessellation.
 * A shared edge needs one segment per incident face instead of one per mesh edge. */
static void finish_face_corners(AxisMeldIsolateDraw &state)
{
  BMesh *bm = state.edit->bm;
  BM_mesh_elem_index_ensure(bm, BM_LOOP);
  static const GPUVertFormat format = GPU_vertformat_from_attribute(
      "pos", gpu::VertAttrType::SFLOAT_32_32_32);
  state.corner_positions.reset(GPU_vertbuf_create_with_format(format));
  GPU_vertbuf_data_alloc(*state.corner_positions, bm->totloop);
  MutableSpan<float3> positions = state.corner_positions->data<float3>();
  VisibleIndices indices;
  indices.edges.reserve(bm->totloop);

  BMIter iter;
  BMFace *face;
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    float3 center;
    BM_face_calc_center_median(face, center);
    const BMLoop *first = BM_FACE_FIRST_LOOP(face);
    const BMLoop *loop = first;
    do {
      const int index = BM_elem_index_get(loop);
      interp_v3_v3v3(positions[index], center, loop->v->co, state.corner_scale);
      if (!BM_elem_flag_test(face, BM_ELEM_HIDDEN) && !BM_elem_flag_test(loop->e, BM_ELEM_HIDDEN)) {
        indices.edges.append(uint2(index, BM_elem_index_get(loop->next)));
      }
      loop = loop->next;
    } while (loop != first);
  }

  for (const AxisMeldIsolateDraw::Request &request : state.pending) {
    GPU_batch_copy(request.filtered, request.source);
    if (ELEM(request.kind, IsolateElements::Loose, IsolateElements::FaceDots)) {
      continue;
    }
    /* Dummy batches and non-corner streams have no safe loop-index domain. */
    const uint corner_count = uint(bm->totloop);
    if (!request.source->verts[0] ||
        GPU_vertbuf_get_vertex_len(request.source->verts[0]) < corner_count)
    {
      continue;
    }
    bool replaced = false;
    for (gpu::VertBuf *&vbo : request.filtered->verts) {
      if (vbo && GPU_vertbuf_get_vertex_len(vbo) >= corner_count &&
          GPU_vertformat_attr_id_get(GPU_vertbuf_get_format(vbo), "pos") != -1)
      {
        vbo = state.corner_positions.get();
        replaced = true;
        break;
      }
    }
    /* Corner glyphs replace the old welded vertex dots. Triangle indices stay valid. */
    if (replaced && ELEM(request.kind, IsolateElements::Edges, IsolateElements::Vertices)) {
      GPU_batch_elembuf_set(request.filtered, indices.build(request), true);
    }
  }
}

static void finish_target(AxisMeldIsolateDraw *state)
{
  if (!state || !state->collecting) {
    return;
  }
  state->collecting = false;
  if (state->pending.is_empty()) {
    return;
  }
  if (state->corner_scale > 0.0f) {
    finish_face_corners(*state);
    return;
  }
  VisibleIndices indices;
  if (state->edit) {
    indices.extract(*state);
  }
  else {
    indices.extract_copy(*state);
  }
  for (AxisMeldIsolateDraw::Request &request : state->pending) {
    GPU_batch_copy(request.filtered, request.source);
    GPU_batch_elembuf_set(request.filtered, indices.build(request), true);
  }
}

void axismeld_isolate_finish(DRWContext &ctx)
{
  if (AxisMeldIsolateDraw *state = ctx.data->axismeld_isolate) {
    BLI_assert(!state->active_copy);
    state->complete = false;
    finish_target(state);
    for (const auto &copy : state->copies) {
      finish_target(copy.get());
    }
  }
}

void axismeld_isolate_release(DRWContext &ctx)
{
  if (ctx.data->axismeld_isolate) {
    MEM_delete(ctx.data->axismeld_isolate);
    ctx.data->axismeld_isolate = nullptr;
  }
}

}  // namespace blender::draw
