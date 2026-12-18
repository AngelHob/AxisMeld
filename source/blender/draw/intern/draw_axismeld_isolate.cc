/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup draw
 *
 * The mesh cache is shared by all windows. Request its normal batches, then
 * borrow their VBOs after extraction and replace only the indices in draw-local
 * copies. Native selection IDs remain in the original, uncompressed domains.
 */

#include <algorithm>

#include "MEM_guardedalloc.h"

#include "BLI_bit_span_ops.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_vector_types.hh"
#include "BLI_vector.hh"

#include "BKE_editmesh.hh"
#include "BKE_mesh_types.hh"

#include "DEG_depsgraph_query.hh"

#include "DNA_mesh_types.h"
#include "DNA_object_types.h"

#include "ED_axismeld_isolate.hh"
#include "ED_axismeld_layout.hh"

#include "GPU_batch.hh"
#include "GPU_index_buffer.hh"
#include "GPU_vertex_buffer.hh"

#include "bmesh.hh"
#include "draw_context_private.hh"

#include "draw_axismeld_isolate.hh"

namespace blender::draw {

using ed::mesh::isolate::Mask;

struct AxisMeldIsolateDraw {
  const Mesh *target;
  const BMEditMesh *edit;
  const Mask *mask;
  bool collecting = true;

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

int axismeld_isolate_session(const DRWContext &ctx)
{
  return ctx.data && ctx.data->axismeld_isolate ? ED_axismeld_isolate_session_get(ctx.v3d) : 0;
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
  if (!mask || ctx.data->axismeld_isolate) {
    return;
  }
  const Object &object = *ctx.object_edit;
  const Mesh &mesh = DRW_object_get_data_for_drawing<Mesh>(object);
  const Mesh *orig = id_cast<const Mesh *>(DEG_get_original(&object)->data);
  const BMEditMesh *edit = orig->runtime->edit_mesh.get();
  if (!edit || &mesh != DRW_object_get_editmesh_cage_for_drawing(object) ||
      edit->looptris.size() != edit->bm->totloop - 2 * edit->bm->totface)
  {
    return;
  }
  auto *state = MEM_new<AxisMeldIsolateDraw>(__func__);
  state->target = &mesh;
  state->edit = edit;
  state->mask = mask;
  /* A complete mask can use the ordinary viewport batches. Checking faces alone would
   * show unrelated loose edges or vertices. Keep the session for temporal history. */
  if (ctx.mode == DRWContext::VIEWPORT && !bits::find_first_0_index(mask->faces) &&
      !bits::find_first_0_index(mask->edges) && !bits::find_first_0_index(mask->verts))
  {
    state->collecting = false;
  }
  ctx.data->axismeld_isolate = state;
}

struct VisibleIndices {
  Vector<uint3> triangles;
  Vector<uint2> edges;
  Vector<uint> vertices;
  Vector<uint> centers;
  Vector<Vector<uint3>> materials;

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

void axismeld_isolate_finish(DRWContext &ctx)
{
  AxisMeldIsolateDraw *state = ctx.data->axismeld_isolate;
  if (!state || !state->collecting) {
    return;
  }
  state->collecting = false;
  if (state->pending.is_empty()) {
    return;
  }
  VisibleIndices indices;
  indices.extract(*state);
  for (AxisMeldIsolateDraw::Request &request : state->pending) {
    GPU_batch_copy(request.filtered, request.source);
    GPU_batch_elembuf_set(request.filtered, indices.build(request), true);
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
