/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include "editmesh_axismeld_partition.hh"

#include "bmesh.hh"

#ifdef WITH_PYTHON
#  include "BKE_context.hh"
#  include "BKE_idprop.hh"
#  include "BKE_main.hh"
#  include "BKE_report.hh"
#  include "BLI_listbase.hh"
#  include "BLI_map.hh"
#  include "BLI_string.hh"
#  include "BLI_vector.hh"
#  include "BLT_lang.hh"
#  include "BLT_translation.hh"
#  include "BPY_extern_run.hh"
#  include "DNA_object_types.h"
#  include "ED_axismeld_sets.hh"
#endif

namespace blender::ed::mesh::set_data {

static constexpr int duplicate_flags = BMO_FLAG_DEFAULTS & ~BMO_FLAG_RESPECT_HIDE;
static constexpr char duplicate_geometry[] = "duplicate geom=%hvef dest=%p";

#ifdef WITH_PYTHON

struct Partition::Data {
  /* The original mesh only loses elements. Discard the address map before calling Python.
   * Never use an old address as a pointer after BMO_delete. */
  Map<const void *, int> original;
  Vector<Object *> outputs;
  Vector<int> indices;
  IDProperty *locals = nullptr;
  bool valid = true;
  bool track = false;

  ~Data()
  {
    if (locals) {
      IDP_FreeProperty_ex(locals, false); /* Borrowed IDs: no user counts. */
    }
  }

  void capture(BMesh *bm)
  {
    track = true;
    original.reserve(int64_t(bm->totvert) + bm->totedge + bm->totface);
    for (const char domain : {BM_VERTS_OF_MESH, BM_EDGES_OF_MESH, BM_FACES_OF_MESH}) {
      BMIter iter;
      BMElem *elem;
      int i;
      BM_ITER_MESH_INDEX (elem, &iter, bm, domain, i) {
        original.add_new(elem, i);
      }
    }
  }

  void append(const void *source)
  {
    const int index = original.lookup_default(source, -1);
    valid &= index >= 0;
    indices.append(index);
  }

  template<typename T> void array(Span<T *> elements)
  {
    indices.append(int(elements.size()));
    for (T *element : elements) {
      append(element);
    }
  }

  void output(BMesh *bm, BMOperator *duplicate)
  {
    if (!track || !valid) {
      return;
    }
    for (const char domain : {BM_VERTS_OF_MESH, BM_EDGES_OF_MESH, BM_FACES_OF_MESH}) {
      const int count = BM_iter_mesh_count(domain, bm);
      const char *slot = domain == BM_VERTS_OF_MESH ? "vert_map.out" :
                         domain == BM_EDGES_OF_MESH ? "edge_map.out" :
                                                      "face_map.out";
      BMOpSlot *pairs = duplicate ? BMO_slot_get(duplicate->slots_out, slot) : nullptr;
      indices.append(count);
      BMIter iter;
      BMElem *elem;
      BM_ITER_MESH (elem, &iter, bm, domain) {
        if (pairs) {
          auto *source = static_cast<BMElem *>(BMO_slot_map_elem_get(pairs, elem));
          if (!source || BMO_slot_map_elem_get(pairs, source) != elem) {
            valid = false;
            return;
          }
          append(source);
        }
        else {
          append(elem);
        }
      }
    }
  }
};

static bool has_participants(bContext *C, Object &source)
{
  if (has_component_data(source.id)) {
    return true;
  }
  if (source.data && source.data->us > 1) {
    /* The active object can be an untagged user of an edited mesh. */
    for (Object &other : CTX_data_main(C)->objects) {
      if (other.data == source.data && has_component_data(other.id)) {
        return true;
      }
    }
  }
  return false;
}

Partition::Partition(bContext *C, Object *source, BMesh *bm)
{
  ID &id = source->id;
  const bool tracked = has_participants(C, *source);
  if (!tracked && !IDP_GetPropertyFromGroup_null(id.properties, "_axismeld_source_v1") &&
      !IDP_GetPropertyFromGroup_null(id.system_properties, "axismeld_quick_members") &&
      !IDP_GetPropertyFromGroup_null(id.system_properties, "axismeld_isolate_tags"))
  {
    return;
  }

  data_ = std::make_unique<Data>();
  Data &data = *data_;
  data.locals = bke::idprop::create_group("partition").release();
  auto obj = bke::idprop::create("obj", static_cast<ID *>(nullptr));
  obj->data.pointer = &source->id;
  IDP_AddToGroup(data.locals, obj.release());
  if (!tracked) {
    return;
  }
  const auto snapshot = BPY_run_string_exec_with_locals_return_idprop(
      C,
      "from axismeld import component_partition\n"
      "snapshot = component_partition.prepare(obj)",
      *data.locals,
      "snapshot");
  if (!snapshot || !*snapshot) {
    data.valid = false;
    return;
  }
  IDP_AddToGroup(data.locals, *snapshot);
  if ((*snapshot)->type != IDP_STRING || (*snapshot)->len <= 1) {
    data.valid = false;
    return;
  }
  data.capture(bm);
}

void Partition::copied_arrays(Object *piece,
                              Span<BMVert *> verts,
                              Span<BMEdge *> edges,
                              Span<BMFace *> faces)
{
  if (!data_) {
    return;
  }
  data_->outputs.append(piece);
  /* BM_mesh_copy_arrays appends each domain in the exact order of its input span. */
  if (data_->track && data_->valid) {
    data_->array(verts);
    data_->array(edges);
    data_->array(faces);
  }
}

void Partition::finish(bContext *C, BMesh *remaining, ReportList *reports)
{
  if (!data_ || data_->outputs.is_empty()) {
    return;
  }
  Data &data = *data_;
  data.output(remaining, nullptr);
  data.original.clear();
  IDProperty *pieces = IDP_NewIDPArray("pieces");
  IDP_ResizeIDPArray(pieces, int(data.outputs.size()));
  for (const int64_t i : data.outputs.index_range()) {
    IDProperty *item = IDP_GetIndexArray(pieces, int(i));
    item->type = IDP_ID;
    item->data.pointer = &data.outputs[i]->id;
  }
  IDP_AddToGroup(data.locals, pieces);
  const bool mapped = data.track && data.valid && data.indices.size() <= INT_MAX;
  if (mapped) {
    IDP_AddToGroup(data.locals, bke::idprop::create("indices", data.indices.as_span()).release());
  }
  data.indices.clear_and_shrink();
  const auto result = BPY_run_string_exec_with_locals_return_idprop(
      C,
      mapped ? "from axismeld import component_partition\n"
               "ok = component_partition.finish(obj, pieces, snapshot, indices)" :
               "from axismeld import component_partition\n"
               "ok = component_partition.finish(obj, pieces)",
      *data.locals,
      "ok");
  const std::unique_ptr<IDProperty, bke::idprop::IDPropertyDeleter> ok(result.value_or(nullptr));
  if (!data.valid || (data.track && !mapped) || !ok || ok->type != IDP_BOOLEAN ||
      !IDP_bool_get(ok.get()))
  {
    BKE_report(
        reports,
        RPT_WARNING,
        BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ?
            "已分离几何体，部分集合未能核对。请撤销以恢复原件" :
            "Separated geometry. Could not verify all set members. Undo to restore the original");
  }
}
#else
struct Partition::Data {};
Partition::Partition(bContext *, Object *, BMesh *) {}
void Partition::copied_arrays(Object *, Span<BMVert *>, Span<BMEdge *>, Span<BMFace *>) {}
void Partition::finish(bContext *, BMesh *, ReportList *) {}
#endif

Partition::~Partition() = default;

void Partition::copy_tagged(BMesh *source, BMesh *dest, Object *piece)
{
#ifdef WITH_PYTHON
  if (data_) {
    data_->outputs.append(piece);
    if (data_->track && data_->valid) {
      BMOperator op;
      if (BMO_op_initf(source, &op, duplicate_flags, duplicate_geometry, BM_ELEM_TAG, dest)) {
        BMO_op_exec(source, &op);
        data_->output(dest, &op);
        BMO_op_finish(source, &op);
        return;
      }
      data_->valid = false;
    }
  }
#else
  UNUSED_VARS(piece);
#endif
  BMO_op_callf(source, duplicate_flags, duplicate_geometry, BM_ELEM_TAG, dest);
}

}  // namespace blender::ed::mesh::set_data
