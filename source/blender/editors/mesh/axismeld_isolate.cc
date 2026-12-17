/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <utility>

#include "ED_axismeld_isolate.hh"

#include "BLI_map.hh"
#include "BLI_mempool.hh"

#include "DNA_scene_types.h"

#include "bmesh.hh"

namespace blender::ed::mesh::isolate {

BMWalkFilter walk_filter(const Mask *mask)
{
  return {mask,
          [](const void *data, const BMEdge *edge) {
            const auto &bits = static_cast<const Mask *>(data)->edges;
            const int i = BM_elem_index_get(edge);
            return i >= 0 && i < bits.size() && bits[i];
          },
          [](const void *data, const BMFace *face) {
            const auto &bits = static_cast<const Mask *>(data)->faces;
            const int i = BM_elem_index_get(face);
            return i >= 0 && i < bits.size() && bits[i];
          }};
}

namespace {

/* Never ensure indices on behalf of a viewport. Mirror the zero-offset BM iteration order
 * only where an element's header cannot be used. Faces need no reverse lookup. */
template<typename T> class Ordinals {
 private:
  const bool dirty_;
  Map<const T *, int> ordinals_;

 public:
  Ordinals(const bool dirty, const int size) : dirty_(dirty)
  {
    if (dirty_) {
      ordinals_.reserve(size);
    }
  }

  bool record(const T *elem, const int i)
  {
    return dirty_ ? ordinals_.add(elem, i) : BM_elem_index_get(elem) == i;
  }

  int index(const T *elem) const
  {
    return dirty_ ? ordinals_.lookup_default(elem, -1) : BM_elem_index_get(elem);
  }
};

static bool counts_match(const BMesh &bm)
{
  return bm.vpool && bm.epool && bm.fpool && bm.lpool && BLI_mempool_len(bm.vpool) == bm.totvert &&
         BLI_mempool_len(bm.epool) == bm.totedge && BLI_mempool_len(bm.fpool) == bm.totface &&
         BLI_mempool_len(bm.lpool) == bm.totloop;
}

static Status resolve(const BMesh &bm, const int mode, const Span<int> faces, Mask &r_mask)
{
  r_mask = {};
  if (!counts_match(bm)) {
    return Status::UnsafeMapping;
  }
  const bool vtable = bm.vtable && !(bm.elem_table_dirty & BM_VERT);
  const bool etable = bm.etable && !(bm.elem_table_dirty & BM_EDGE);
  const bool ftable = bm.ftable && !(bm.elem_table_dirty & BM_FACE);
  if ((vtable && bm.vtable_tot < bm.totvert) || (etable && bm.etable_tot < bm.totedge) ||
      (ftable && bm.ftable_tot < bm.totface))
  {
    return Status::UnsafeMapping;
  }

  Mask mask{BitVector<>(bm.totface), BitVector<>(bm.totedge), BitVector<>(bm.totvert)};
  for (const int face : faces) {
    if (face < 0 || face >= bm.totface) {
      return Status::UnsafeMapping;
    }
    mask.faces[face].set();
  }

  /* Only the read-only iterator and table accessor APIs require non-const BMesh pointers. */
  BMesh *mesh = const_cast<BMesh *>(&bm);
  Ordinals<BMVert> verts(bm.elem_index_dirty & BM_VERT, bm.totvert);
  Ordinals<BMEdge> edges(bm.elem_index_dirty & BM_EDGE, bm.totedge);
  const bool expand = ELEM(mode, SCE_SELECT_VERTEX, SCE_SELECT_EDGE);
  BitVector<> seeds(expand ? bm.totvert : 0);
  BMIter iter;
  BMVert *v;
  int i;
  BM_ITER_MESH_INDEX (v, &iter, mesh, BM_VERTS_OF_MESH, i) {
    if (i >= bm.totvert || !verts.record(v, i) || (vtable && BM_vert_at_index(mesh, i) != v)) {
      return Status::UnsafeMapping;
    }
    if (mode == SCE_SELECT_VERTEX && BM_elem_flag_test(v, BM_ELEM_SELECT) &&
        !BM_elem_flag_test(v, BM_ELEM_HIDDEN))
    {
      seeds[i].set();
    }
  }
  if (i != bm.totvert) {
    return Status::UnsafeMapping;
  }

  BMEdge *e;
  BM_ITER_MESH_INDEX (e, &iter, mesh, BM_EDGES_OF_MESH, i) {
    if (i >= bm.totedge || !edges.record(e, i) || (etable && BM_edge_at_index(mesh, i) != e)) {
      return Status::UnsafeMapping;
    }
    if (mode == SCE_SELECT_EDGE && BM_elem_flag_test(e, BM_ELEM_SELECT) &&
        !BM_elem_flag_test(e, BM_ELEM_HIDDEN) && !BM_elem_flag_test(e->v1, BM_ELEM_HIDDEN) &&
        !BM_elem_flag_test(e->v2, BM_ELEM_HIDDEN))
    {
      const int a = verts.index(e->v1);
      const int b = verts.index(e->v2);
      if (a < 0 || a >= bm.totvert || b < 0 || b >= bm.totvert || a == b) {
        return Status::UnsafeMapping;
      }
      seeds[a].set();
      seeds[b].set();
    }
  }
  if (i != bm.totedge) {
    return Status::UnsafeMapping;
  }

  BMFace *f;
  bool any = false;
  int remaining = bm.totloop;
  BM_ITER_MESH_INDEX (f, &iter, mesh, BM_FACES_OF_MESH, i) {
    if (i >= bm.totface || (!(bm.elem_index_dirty & BM_FACE) && BM_elem_index_get(f) != i) ||
        (ftable && BM_face_at_index(mesh, i) != f) || f->len < 3 || f->len > remaining)
    {
      return Status::UnsafeMapping;
    }
    remaining -= f->len;
    bool include = mask.faces[i] ||
                   (mode == SCE_SELECT_FACE && BM_elem_flag_test(f, BM_ELEM_SELECT));
    mask.faces[i].reset();
    if (BM_elem_flag_test(f, BM_ELEM_HIDDEN) || (!expand && !include)) {
      continue;
    }

    /* Test against the original seed only. Never grow the next face from a closure vertex. */
    const BMLoop *first = BM_FACE_FIRST_LOOP(f);
    const BMLoop *loop = first;
    bool hidden = false;
    for (int j = 0; j < f->len; j++, loop = loop->next) {
      if (!loop || (j && loop == first) || loop->f != f || !loop->v || !loop->e) {
        return Status::UnsafeMapping;
      }
      const int vi = verts.index(loop->v);
      const int ei = edges.index(loop->e);
      if (vi < 0 || vi >= bm.totvert || ei < 0 || ei >= bm.totedge) {
        return Status::UnsafeMapping;
      }
      hidden |= BM_elem_flag_test_bool(loop->v, BM_ELEM_HIDDEN) ||
                BM_elem_flag_test_bool(loop->e, BM_ELEM_HIDDEN);
      include |= expand && seeds[vi];
    }
    if (loop != first) {
      return Status::UnsafeMapping;
    }
    if (!include || hidden) {
      continue;
    }

    any = true;
    mask.faces[i].set();
    do {
      mask.verts[verts.index(loop->v)].set();
      mask.edges[edges.index(loop->e)].set();
    } while ((loop = loop->next) != first);
  }
  if (i != bm.totface || remaining != 0) {
    return Status::UnsafeMapping;
  }
  if (!any) {
    return Status::Empty;
  }
  r_mask = std::move(mask);
  return Status::Success;
}

}  // namespace

Status from_selection(const BMesh &bm, const int select_mode, Mask &r_mask)
{
  if (!ELEM(select_mode, SCE_SELECT_VERTEX, SCE_SELECT_EDGE, SCE_SELECT_FACE)) {
    r_mask = {};
    constexpr int known = SCE_SELECT_VERTEX | SCE_SELECT_EDGE | SCE_SELECT_FACE;
    return select_mode && !(select_mode & ~known) ? Status::MixedMode : Status::UnsafeMapping;
  }
  return resolve(bm, select_mode, {}, r_mask);
}

Status from_faces(const BMesh &bm, const Span<int> faces, Mask &r_mask)
{
  return resolve(bm, 0, faces, r_mask);
}

}  // namespace blender::ed::mesh::isolate
