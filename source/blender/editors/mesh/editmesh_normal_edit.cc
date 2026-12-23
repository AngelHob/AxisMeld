/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <cstring>

#include "DNA_mesh_types.h"

#include "BKE_customdata.hh"
#include "BKE_editmesh.hh"
#include "BKE_mesh.hh"

#include "DEG_depsgraph.hh"

#include "WM_api.hh"
#include "WM_types.hh"

#include "ED_mesh_normal_edit.hh"

#include "bmesh.hh"

namespace blender::ed::mesh {

static int4 element_counts(const BMesh &bm)
{
  return {bm.totvert, bm.totedge, bm.totface, bm.totloop};
}

NormalEditSession::NormalEditSession(BMesh &bm) : owner_(&bm), counts_(element_counts(bm))
{
  /* Keep the encoded values, not decoded vectors. A round trip through a float normal is lossy,
   * and the space update can replace a free-vector layer on a different domain. */
  for (CustomData *domain : {&bm.vdata, &bm.edata, &bm.pdata, &bm.ldata}) {
    const int index = CustomData_get_named_layer_index_notype(domain, "custom_normal");
    if (index == -1) {
      continue;
    }
    const CustomDataLayer &layer = domain->layers[index];
    if (ELEM(layer.type, CD_PROP_INT16_2D, CD_PROP_FLOAT3)) {
      original_type_ = layer.type;
      original_flags_ = layer.flag;
      original_domain_ = domain;
      copy_values(layer.offset, false);
    }
    break;
  }

  BKE_editmesh_lnorspace_update(&bm);
  edits_ = BM_loop_normal_editdata_array_init(&bm, false);
  loop_blocks_ = bm.ldata.pool;
}

NormalEditSession::~NormalEditSession()
{
  if (edits_) {
    BM_loop_normal_editdata_array_free(edits_);
  }
}

bool NormalEditSession::owns_layer(const BMesh *bm) const
{
  return edits_ && bm == owner_ && bm->ldata.pool == loop_blocks_ &&
         element_counts(*bm) == counts_ && edits_->cd_custom_normal_offset >= 0 &&
         CustomData_get_offset_named(&bm->ldata, CD_PROP_INT16_2D, "custom_normal") ==
             edits_->cd_custom_normal_offset;
}

BMLoopNorEditDataArray *NormalEditSession::data(const BMesh *bm) const
{
  /* Another operation can clear the normal spaces without changing the encoded layer.
   * Stop previewing in that case. Cancellation can still restore the original bytes. */
  return owns_layer(bm) && bm->lnor_spacearr && bm->lnor_spacearr->lspacearr ? edits_ : nullptr;
}

void NormalEditSession::copy_values(const int offset, const bool restore)
{
  BMesh &bm = *owner_;
  const size_t stride = CustomData_sizeof(original_type_);
  if (!restore) {
    const int count = original_domain_ == &bm.ldata ? bm.totloop :
                      original_domain_ == &bm.vdata ? bm.totvert :
                      original_domain_ == &bm.edata ? bm.totedge :
                                                      bm.totface;
    original_values_.reinitialize(size_t(count) * stride);
  }
  std::byte *bytes = original_values_.data();
  const auto copy = [&](auto *elem) {
    void *value = BM_ELEM_CD_GET_VOID_P(elem, offset);
    if (restore) {
      std::memcpy(value, bytes, stride);
    }
    else {
      std::memcpy(bytes, value, stride);
    }
    bytes += stride;
  };

  BMIter iter;
  if (original_domain_ == &bm.ldata) {
    BMFace *face;
    BM_ITER_MESH (face, &iter, &bm, BM_FACES_OF_MESH) {
      BMLoop *loop;
      BMIter liter;
      BM_ITER_ELEM (loop, &liter, face, BM_LOOPS_OF_FACE) {
        copy(loop);
      }
    }
  }
  else {
    const BMIterType type = original_domain_ == &bm.vdata ? BM_VERTS_OF_MESH :
                            original_domain_ == &bm.edata ? BM_EDGES_OF_MESH :
                                                            BM_FACES_OF_MESH;
    BMElem *elem;
    BM_ITER_MESH (elem, &iter, &bm, type) {
      copy(elem);
    }
  }
  BLI_assert(bytes == original_values_.end());
}

void NormalEditSession::cancel(Mesh *mesh)
{
  /* Point Normals allows pass-through. Never write a stale snapshot onto a replacement mesh. */
  BMesh *bm = mesh ? BKE_editmesh_bmesh_get_for_write(mesh) : nullptr;
  if (!owns_layer(bm)) {
    return;
  }

  /* Reallocating a layer invalidates the editor's loop data pointers. */
  BM_loop_normal_editdata_array_free(edits_);
  edits_ = nullptr;
  if (!original_domain_ || original_type_ != CD_PROP_INT16_2D) {
    BM_data_layer_free_named(bm, &bm->ldata, "custom_normal");
  }
  if (original_domain_) {
    BM_data_layer_ensure_named(bm, original_domain_, original_type_, "custom_normal");
    const int layer_index = CustomData_get_named_layer_index(
        original_domain_, original_type_, "custom_normal");
    CustomDataLayer &layer = original_domain_->layers[layer_index];
    layer.flag = original_flags_;
    copy_values(layer.offset, true);
  }

  /* Rebuild lazily. Updating here would immediately recreate a layer we just removed. */
  if (bm->lnor_spacearr) {
    BKE_lnor_spacearr_clear(bm->lnor_spacearr);
  }
  mesh->tag_custom_normals_changed();
  DEG_id_tag_update(&mesh->id, ID_RECALC_GEOMETRY);
  WM_main_add_notifier(NC_GEOM | ND_DATA, mesh);
}

}  // namespace blender::ed::mesh
