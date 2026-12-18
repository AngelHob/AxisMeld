/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include "view3d_axismeld_copy_intern.hh"

#include <unordered_map>
#include <unordered_set>

#include "BLI_threads.hh"

#include "BKE_attribute_storage.hh"
#include "BKE_editmesh.hh"
#include "BKE_layer.hh"
#include "BKE_main.hh"
#include "BKE_mesh_types.hh"

#include "DEG_depsgraph_query.hh"
#include "DNA_layer_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_view3d_types.h"

#include "ED_axismeld_isolate.hh"
#include "ED_axismeld_masked_copy.hh"

#include "bmesh.hh"

namespace blender::ed::mesh::isolate {

static std::shared_ptr<const CopyTopology> capture_topology(BMesh &bm)
{
  const uint64_t size = CopyTopology::word_count(bm.totvert, bm.totedge, bm.totface, bm.totloop);
  if (!bm.totface || size > (64ULL << 20) / sizeof(uint32_t)) {
    return nullptr;
  }
  auto result = std::make_shared<CopyTopology>();
  result->verts = bm.totvert;
  result->edges = bm.totedge;
  result->faces = bm.totface;
  result->corners = bm.totloop;
  auto &words = result->words;
  words.reserve(size);
  BM_mesh_elem_index_ensure(&bm, BM_VERT | BM_EDGE);
  BMIter iter;
  BMVert *v;
  BMEdge *e;
  BMFace *f;
  int i;
  uint32_t hidden = 0;
  BM_ITER_MESH_INDEX (v, &iter, &bm, BM_VERTS_OF_MESH, i) {
    if (BM_elem_index_get(v) != i) {
      return nullptr;
    }
    hidden |= uint32_t(BM_elem_flag_test_bool(v, BM_ELEM_HIDDEN)) << (i & 31);
    if ((i & 31) == 31 || i + 1 == bm.totvert) {
      words.push_back(hidden);
      hidden = 0;
    }
  }
  BM_ITER_MESH_INDEX (e, &iter, &bm, BM_EDGES_OF_MESH, i) {
    if (BM_elem_index_get(e) != i) {
      return nullptr;
    }
    const uint32_t flag = uint32_t(BM_elem_flag_test_bool(e, BM_ELEM_HIDDEN)) << 31;
    words.push_back(uint32_t(BM_elem_index_get(e->v1)) | flag);
    words.push_back(BM_elem_index_get(e->v2));
  }
  BM_ITER_MESH (f, &iter, &bm, BM_FACES_OF_MESH) {
    const uint32_t flag = uint32_t(BM_elem_flag_test_bool(f, BM_ELEM_HIDDEN)) << 31;
    words.push_back(uint32_t(f->len) | flag);
    const BMLoop *first = BM_FACE_FIRST_LOOP(f);
    const BMLoop *l = first;
    do {
      words.push_back(BM_elem_index_get(l->v));
      words.push_back(BM_elem_index_get(l->e));
    } while ((l = l->next) != first);
  }
  return words.size() == size ? result : nullptr;
}

bool CopyData::read(const Mesh &mesh, const CopyTopology &topology)
{
  if (!mesh.runtime || mesh.runtime->wrapper_type != ME_WRAPPER_TYPE_MDATA ||
      mesh.runtime->edit_mesh || mesh.verts_num != topology.verts ||
      mesh.edges_num != topology.edges || mesh.faces_num != topology.faces ||
      mesh.corners_num != topology.corners)
  {
    return false;
  }
  offsets = mesh.face_offset_indices;
  const ImplicitSharingInfo *info = mesh.runtime->face_offsets_sharing_info;
  if (!offsets || !info) {
    return false;
  }
  buffers[0] = {info, offsets, info->version()};
  using bke::AttrDomain;
  using bke::Attribute;
  using bke::AttrType;
  const auto read_buffer = [&](const int slot,
                               const char *name,
                               const AttrDomain domain,
                               const AttrType type,
                               const int size) {
    const Attribute *attr = mesh.attribute_storage.wrap().lookup(name);
    if (!attr) {
      return slot >= 4;
    }
    if (attr->domain() != domain || attr->data_type() != type) {
      return false;
    }
    Buffer &b = buffers[slot];
    if (const auto *array = std::get_if<Attribute::ArrayData>(&attr->data())) {
      if (array->size != size) {
        return false;
      }
      b.info = array->sharing_info.get();
      b.data = array->data;
    }
    else if (slot >= 4) {
      const auto &single = std::get<Attribute::SingleData>(attr->data());
      b.info = single.sharing_info.get();
      b.data = single.value;
      b.single = true;
    }
    if (!b.info || !b.data) {
      return false;
    }
    b.version = b.info->version();
    return true;
  };
  if (!read_buffer(1, ".edge_verts", AttrDomain::Edge, AttrType::Int32_2D, mesh.edges_num) ||
      !read_buffer(2, ".corner_vert", AttrDomain::Corner, AttrType::Int32, mesh.corners_num) ||
      !read_buffer(3, ".corner_edge", AttrDomain::Corner, AttrType::Int32, mesh.corners_num) ||
      !read_buffer(4, ".hide_vert", AttrDomain::Point, AttrType::Bool, mesh.verts_num) ||
      !read_buffer(5, ".hide_edge", AttrDomain::Edge, AttrType::Bool, mesh.edges_num) ||
      !read_buffer(6, ".hide_poly", AttrDomain::Face, AttrType::Bool, mesh.faces_num))
  {
    return false;
  }
  edges = static_cast<const int2 *>(buffers[1].data);
  corner_verts = static_cast<const int *>(buffers[2].data);
  corner_edges = static_cast<const int *>(buffers[3].data);
  return true;
}

struct CopySet {
  uintptr_t view_key;
  int session;
  unsigned short bit;
  unsigned int source_uid;
  unsigned int mesh_uid;
  std::shared_ptr<const CopyTopology> topology;
  struct Member {
    unsigned int mesh_uid = 0;
    CopyCache original, evaluated;
    bool visible = false;
  };
  std::unordered_map<unsigned int, Member> members;
  uint64_t revision = 0;

  bool current(const View3D *view) const
  {
    return uintptr_t(view) == view_key && view->localvd && view->local_view_uid == bit &&
           session != 0 && active_session(view) == session;
  }
};

static const Mesh *eligible(const Object &object, const bool source)
{
  if (object.type != OB_MESH || object.mode != (source ? OB_MODE_EDIT : OB_MODE_OBJECT) ||
      object.dt < OB_SOLID || (object.dtx & OB_DRAW_IN_FRONT) || (object.transflag & OB_DUPLI) ||
      !object.modifiers.is_empty() || !object.data)
  {
    return nullptr;
  }
  const Mesh *mesh = id_cast<const Mesh *>(object.data);
  return mesh->key ? nullptr : mesh;
}

bool attach_copy(const View3D *view,
                 const Mask *mask,
                 Object &source,
                 Object &copy,
                 BMesh &bm,
                 std::shared_ptr<const CopyTopology> &shared)
{
  const Mesh *src = eligible(source, true);
  const Mesh *dst = eligible(copy, false);
  if (!src || !dst || !source.id.session_uid || !copy.id.session_uid || !src->id.session_uid ||
      !dst->id.session_uid || source.id.session_uid == copy.id.session_uid ||
      src->id.session_uid == dst->id.session_uid || ID_REAL_USERS(src) != 1 ||
      ID_REAL_USERS(dst) != 1 || !DEG_is_original(&copy) || !DEG_is_original(dst))
  {
    return false;
  }
  auto *slot = copy_slot(view, mask);
  if (!slot || !mask || !active_session(view)) {
    return false;
  }
  CopySet *set = slot->get();
  if (set && (!set->current(view) || set->source_uid != source.id.session_uid ||
              set->mesh_uid != src->id.session_uid || set->members.size() >= 256 ||
              set->members.contains(copy.id.session_uid)))
  {
    return false;
  }
  if (!shared) {
    shared = set ? set->topology : capture_topology(bm);
  }
  CopySet::Member member;
  member.mesh_uid = dst->id.session_uid;
  if (!shared || !member.original.check(*dst, set ? *set->topology : *shared)) {
    return false;
  }
  if (!set) {
    *slot = std::make_shared<CopySet>();
    set = slot->get();
    set->view_key = uintptr_t(view);
    set->bit = view->local_view_uid;
    set->session = active_session(view);
    set->source_uid = source.id.session_uid;
    set->mesh_uid = src->id.session_uid;
    set->topology = shared;
  }
  set->members.emplace(copy.id.session_uid, std::move(member));
  set->revision++;
  return true;
}

static CopySet *lookup(const View3D *view,
                       const Mask *mask = nullptr,
                       const Depsgraph *depsgraph = nullptr)
{
  if (!view || !BLI_thread_is_main()) {
    return nullptr;
  }
  auto *slot = copy_slot(view, mask, depsgraph);
  return slot && *slot && (*slot)->current(view) ? slot->get() : nullptr;
}

/* Only hold pointers to IDs in this call's Main. Scan each ID list once per affected
 * panel, retaining at most the registered pairs. A view-layer miss is not deletion. */
struct CopyIndex {
  std::unordered_map<unsigned int, Object *> objects;
  std::unordered_set<unsigned int> absent_meshes;

  CopyIndex(Main &bmain, const std::vector<CopyTicket> &tickets)
  {
    for (const CopyTicket &ticket : tickets) {
      objects.emplace(ticket.object_uid, nullptr);
      absent_meshes.insert(ticket.mesh_uid);
    }
    for (Object &object : bmain.objects) {
      auto found = objects.find(object.id.session_uid);
      if (found != objects.end()) {
        found->second = &object;
      }
    }
    for (const Mesh &mesh : bmain.meshes) {
      absent_meshes.erase(mesh.id.session_uid);
    }
  }

  CopyPresence presence(const CopyTicket &ticket, ViewLayer &layer, const View3D &view) const
  {
    Object *object = objects.at(ticket.object_uid);
    const Mesh *mesh = object ? eligible(*object, false) : nullptr;
    const Base *base = object ? BKE_view_layer_base_find(&layer, object) : nullptr;
    const bool matching = mesh && mesh->id.session_uid == ticket.mesh_uid &&
                          ID_REAL_USERS(mesh) == 1 && base && !(base->flag & BASE_SELECTED) &&
                          !(base->local_view_bits & view.local_view_uid);
    return copy_presence(object != nullptr, !absent_meshes.contains(ticket.mesh_uid), matching);
  }
};

std::vector<CopyTicket> capture_copies(const View3D *view,
                                       Main &bmain,
                                       ViewLayer &layer,
                                       const std::vector<CopyTicket> &paused)
{
  CopySet *set = lookup(view);
  if ((!set || set->members.empty()) && paused.empty()) {
    return {};
  }
  if (!BKE_view_layer_is_synced(layer)) {
    return {};
  }
  std::vector<CopyTicket> tickets = paused;
  if (set) {
    for (const auto &[uid, member] : set->members) {
      tickets.push_back({uid, member.mesh_uid, 0});
    }
  }
  const CopyIndex index(bmain, tickets);
  for (const CopyTicket &ticket : tickets) {
    const CopyPresence expected = ticket.paused_at ? CopyPresence::Missing : CopyPresence::Live;
    if (index.presence(ticket, layer, *view) != expected) {
      return {};
    }
    if (!ticket.paused_at) {
      const Mesh &mesh = *id_cast<const Mesh *>(index.objects.at(ticket.object_uid)->data);
      if (!set->members.at(ticket.object_uid).original.check(mesh, *set->topology)) {
        return {};
      }
    }
  }
  return tickets;
}

void restore_copies(const View3D *view,
                    const Mask &mask,
                    Main &bmain,
                    ViewLayer &layer,
                    Object &source,
                    const std::vector<CopyTicket> &before,
                    const uint64_t step,
                    const bool redo,
                    std::vector<CopyTicket> &paused,
                    std::shared_ptr<const CopyTopology> &shared)
{
  if (before.empty() || !BKE_view_layer_is_synced(layer)) {
    return;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(&source);
  if (!bm) {
    return;
  }
  const CopyIndex index(bmain, before);
  const auto after = advance_copies(before, step, redo, [&](const CopyTicket &ticket) {
    return index.presence(ticket, layer, *view);
  });
  for (const CopyTicket &ticket : after) {
    if (ticket.paused_at) {
      paused.push_back(ticket);
    }
    else {
      Object *copy = index.objects.at(ticket.object_uid);
      attach_copy(view, &mask, source, *copy, *bm, shared);
    }
  }
}

uint64_t copy_revision(const View3D *view)
{
  const CopySet *set = lookup(view);
  return set ? set->revision : 0;
}

bool copy_candidate(const View3D *view, const Object *object)
{
  const CopySet *set = lookup(view);
  const Object *original = set && object ? DEG_get_original(object) : nullptr;
  return original && set->members.contains(original->id.session_uid);
}

bool forget_masked_copy(const View3D *view, const Object *object)
{
  CopySet *set = lookup(view);
  const Object *original = set && object ? DEG_get_original(object) : nullptr;
  if (!original || !set->members.erase(original->id.session_uid)) {
    return false;
  }
  set->revision++;
  return true;
}

const Mask *copy_mask(const View3D *view,
                      const Object *evaluated,
                      const Mesh *mesh,
                      const Depsgraph *depsgraph,
                      const Mask *source_mask)
{
  CopySet *set = lookup(view, source_mask, depsgraph);
  if (!set || !evaluated || !source_mask || !depsgraph || !mesh) {
    return nullptr;
  }
  const Object *object = DEG_get_original(evaluated);
  if (!object || object == evaluated || DEG_get_evaluated(depsgraph, object) != evaluated) {
    return nullptr;
  }
  auto it = set->members.find(object->id.session_uid);
  if (it == set->members.end()) {
    return nullptr;
  }
  ViewLayer *layer = DEG_get_input_view_layer(depsgraph);
  if (!layer || !BKE_view_layer_is_synced(*layer)) {
    return nullptr;
  }
  const Object *source = BKE_view_layer_active_object_get(layer);
  const Mesh *src = source ? eligible(*source, true) : nullptr;
  if (!src || source->id.session_uid != set->source_uid || src->id.session_uid != set->mesh_uid) {
    return nullptr;
  }
  const Base *owner = BKE_view_layer_base_find(layer, const_cast<Object *>(source));
  const Base *base = BKE_view_layer_base_find(layer, const_cast<Object *>(object));
  CopySet::Member &member = it->second;
  const Mesh *original = eligible(*object, false);
  if (!owner || !(owner->local_view_bits & set->bit) || !base ||
      (base->local_view_bits & set->bit) || (base->flag & BASE_SELECTED) || !original ||
      original->id.session_uid != member.mesh_uid || ID_REAL_USERS(original) != 1 ||
      !member.original.check(*original, *set->topology))
  {
    set->members.erase(it);
    set->revision++;
    return nullptr;
  }
  const bool visible = !(evaluated->base_flag & (BASE_FROM_DUPLI | BASE_FROM_SET | BASE_SELECTED)) &&
                       !(evaluated->base_local_view_bits & set->bit) &&
                       eligible(*evaluated, false) == mesh &&
                       member.evaluated.check(*mesh, *set->topology);
  if (member.visible != visible) {
    member.visible = visible;
    set->revision++;
  }
  return visible ? source_mask : nullptr;
}

}  // namespace blender::ed::mesh::isolate
