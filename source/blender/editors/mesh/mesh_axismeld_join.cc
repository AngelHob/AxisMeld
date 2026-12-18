/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include "mesh_axismeld_join.hh"

#include <string_view>

#ifdef WITH_PYTHON
#  include "BKE_context.hh"
#  include "BKE_idprop.hh"
#  include "BKE_main.hh"
#  include "BKE_report.hh"

#  include "BLI_listbase.hh"
#  include "BLI_string.hh"
#  include "BLI_vector.hh"

#  include "BLT_lang.hh"
#  include "BLT_translation.hh"

#  include "BPY_extern_run.hh"
#  include "DNA_object_types.h"
#  include "ED_axismeld_sets.hh"
#endif

namespace blender::ed::mesh::set_data {

#ifdef WITH_PYTHON

static bool needs_join(Span<Object *> objects, bContext *C)
{
  for (Object *object : objects) {
    ID &id = object->id;
    if (has_component_data(id)) {
      return true;
    }
    for (const char *key : {"axismeld_quick_members", "axismeld_isolate_tags"}) {
      const IDProperty *prop = IDP_GetPropertyFromGroup_null(id.system_properties, key);
      if (prop && prop->type == IDP_STRING && prop->len > 1) {
        return true;
      }
    }
  }
  const ID *active_mesh = objects.first()->data;
  if (active_mesh->us > 1) {
    for (Object &other : CTX_data_main(C)->objects) {
      if (other.data == active_mesh && has_component_data(other.id)) {
        return true;
      }
    }
  }
  return false;
}

static bool chinese_ui()
{
  return BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
}

bool Join::prepare(bContext *C,
                   const Span<Object *> objects,
                   const Span<int> verts,
                   const Span<int> edges,
                   const Span<int> faces,
                   ReportList *reports)
{
  if (objects.size() < 2 || !needs_join(objects, C)) {
    return true;
  }
  IDProperty *locals = bke::idprop::create_group("join").release();
  IDProperty *members = IDP_NewIDPArray("objects");
  IDP_ResizeIDPArray(members, int(objects.size()));
  for (const int64_t i : objects.index_range()) {
    IDProperty *item = IDP_GetIndexArray(members, int(i));
    item->type = IDP_ID;
    item->data.pointer = &objects[i]->id;
  }
  IDP_AddToGroup(locals, members);
  /* Pass the offsets used by the native copy, including the final size and
   * repeated offsets for domains with no elements. */
  Vector<int> offsets;
  offsets.reserve(3 * verts.size());
  for (const int64_t i : verts.index_range()) {
    offsets.append(verts[i]);
    offsets.append(edges[i]);
    offsets.append(faces[i]);
  }
  IDP_AddToGroup(locals, bke::idprop::create("offsets", offsets.as_span()).release());
  const auto result = BPY_run_string_exec_with_locals_return_idprop(
      C,
      "from axismeld import component_join\n"
      "snapshot = component_join.prepare(objects, offsets)",
      *locals,
      "snapshot");
  IDP_FreeProperty_ex(locals, false); /* End all borrowed ID references before unlink. */
  const std::unique_ptr<IDProperty, bke::idprop::IDPropertyDeleter> value(
      result.value_or(nullptr));
  if (value && value->type == IDP_GROUP) {
    const IDProperty *payload = IDP_GetPropertyFromGroup_null(value.get(), "snapshot");
    const IDProperty *layers = IDP_GetPropertyFromGroup_null(value.get(), "layers");
    if (payload && payload->type == IDP_STRING && layers && layers->type == IDP_GROUP) {
      snapshot_ = IDP_string_get(payload);
      bool valid = snapshot_.starts_with("AMJOIN1:");
      for (const IDProperty &layer : layers->data.group) {
        const std::string_view name(layer.name);
        if (layer.type != IDP_ARRAY || layer.subtype != IDP_INT || layer.len <= 0 ||
            layer.len > objects.size() || name.size() != 39 || !name.starts_with(".axm_") ||
            name[37] != '_' ||
            name.substr(5, 32).find_first_not_of("0123456789abcdef") != std::string_view::npos ||
            std::string_view("pefw").find(name.back()) == std::string_view::npos)
        {
          valid = false;
          break;
        }
        Set<int> &indices = replaced_layers_.lookup_or_add_default(layer.name);
        for (int i : Span<int>(IDP_array_int_get(&layer), layer.len)) {
          if (!objects.index_range().contains(i) || !indices.add(i)) {
            valid = false;
            break;
          }
        }
      }
      if (valid) {
        return true;
      }
    }
  }
  else if (value && value->type == IDP_STRING) {
    snapshot_ = IDP_string_get(value.get());
  }
  if (snapshot_ == "LABEL") {
    BKE_report(reports,
               RPT_ERROR,
               chinese_ui() ?
                   "合并前请重命名同名的不同选择集或书签" :
                   "Rename distinct sets or bookmarks with the same name before joining");
  }
  else if (snapshot_ == "SHARED") {
    BKE_report(reports,
               RPT_ERROR,
               chinese_ui() ? "合并前请将带有集合的共享数据转为独立副本" :
                              "Make shared data with set members single-user before joining");
  }
  else {
    BKE_report(reports,
               RPT_ERROR,
               chinese_ui() ? "无法核对选择集或书签的成员，未合并网格" :
                              "Could not verify set or bookmark members. Meshes were not joined");
  }
  return false;
}

void Join::finish(bContext *C, Object *active, ReportList *reports)
{
  if (snapshot_.empty()) {
    return;
  }
  IDProperty *locals = bke::idprop::create_group("join").release();
  auto target = bke::idprop::create("active", static_cast<ID *>(nullptr));
  target->data.pointer = &active->id;
  IDP_AddToGroup(locals, target.release());
  IDP_AddToGroup(locals, bke::idprop::create("snapshot", StringRefNull(snapshot_)).release());
  const auto result = BPY_run_string_exec_with_locals_return_idprop(
      C,
      "from axismeld import component_join\n"
      "ok = component_join.finish(active, snapshot)",
      *locals,
      "ok");
  IDP_FreeProperty_ex(locals, false);
  const std::unique_ptr<IDProperty, bke::idprop::IDPropertyDeleter> ok(result.value_or(nullptr));
  if (!ok || ok->type != IDP_BOOLEAN || !IDP_bool_get(ok.get())) {
    BKE_report(
        reports,
        RPT_WARNING,
        chinese_ui() ?
            "网格已合并，部分集合未能核对。请撤销以恢复原件" :
            "Joined geometry. Could not verify all set members. Undo to restore the originals");
  }
}

#else

bool Join::prepare(bContext *, Span<Object *>, Span<int>, Span<int>, Span<int>, ReportList *)
{
  return true;
}

void Join::finish(bContext *, Object *, ReportList *) {}

#endif

}  // namespace blender::ed::mesh::set_data
