/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spview3d
 */

#include <bit>
#include <memory>
#include <string>
#include <type_traits>
#include <vector>

#include "BLI_listbase.hh"
#include "BLI_memory_utils.hh"
#include "BLI_path_utils.hh"
#include "BLI_string.hh"
#include "BLI_threads.hh"
#include "BLI_utildefines.hh"
#include "BLI_vector.hh"

#include "BKE_context.hh"
#include "BKE_customdata.hh"
#include "BKE_editmesh.hh"
#include "BKE_layer.hh"
#include "BKE_mesh_types.hh"
#include "BKE_object.hh"
#include "BKE_screen.hh"

#include "DEG_depsgraph.hh"
#include "DEG_depsgraph_query.hh"

#include "DNA_layer_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"

#include "ED_axismeld_isolate.hh"
#include "ED_axismeld_layout.hh"
#include "ED_axismeld_masked_copy.hh"
#include "ED_screen.hh"

#include "WM_api.hh"

#include "bmesh.hh"

#include "view3d_axismeld_copy_intern.hh"

namespace blender::ed::mesh::isolate {

struct Session {
  Mask mask;
  std::shared_ptr<CopySet> copies;
  std::vector<CopyTicket> paused;
  Counts counts;
  unsigned int scene_uid;
  unsigned int object_uid;
  unsigned int mesh_uid;
  uintptr_t layer_key;
  uintptr_t bm_key;
  int loops;
  uint64_t stamp;
  bool valid = true;
  bool restored_by_duplicate = false;
};

static bool supported_view(const View3D &view)
{
  const int extra = V3D_OVERLAY_EDIT_RETOPOLOGY | V3D_OVERLAY_EDIT_WEIGHT |
                    V3D_OVERLAY_EDIT_STATVIS | V3D_OVERLAY_EDIT_EDGE_LEN |
                    V3D_OVERLAY_EDIT_EDGE_ANG | V3D_OVERLAY_EDIT_FACE_ANG |
                    V3D_OVERLAY_EDIT_FACE_AREA | V3D_OVERLAY_EDIT_INDICES;
  return view.shading.type == OB_SOLID && !(view.shading.flag & V3D_SHADING_SHADOW) &&
         !(view.overlay.edit_flag & extra);
}

/* Skin root markers use compact indices outside the edit-face buffers. The attributes can
 * survive removal of a modifier, so checking the modifier stack alone is insufficient. */
static bool has_skin_roots(const BMesh &bm)
{
  return CustomData_get_offset_named(&bm.vdata, CD_PROP_FLOAT2, "skin_modifier_radius") != -1 &&
         CustomData_get_offset_named(&bm.vdata, CD_PROP_BOOL, "skin_modifier_root") != -1;
}

static bool supported_object(const Object &object)
{
  return object.type == OB_MESH && object.mode == OB_MODE_EDIT && object.dt >= OB_SOLID &&
         object.modifiers.is_empty() && object.data && ID_REAL_USERS(object.data) == 1 &&
         !(object.dtx & OB_DRAW_IN_FRONT);
}

/* Pointer values are used only while visiting live elements. Never dereference an
 * address saved in a previous event. Ignore selection and position, but detect
 * hide, replacement, same-count loop rewiring and changes to BM iteration order. */
static uint64_t topology_stamp(const BMesh &bm, const Mask &mask, Counts &counts)
{
  /* Selection does not contribute to the stamp. Collect the three independent
   * domains here to avoid a second mesh pass or a selection-count cache key. */
  counts.outside_verts = counts.outside_edges = counts.outside_faces = 0;
  const bool check_verts = bm.selectmode & SCE_SELECT_VERTEX;
  const bool check_edges = bm.selectmode & SCE_SELECT_EDGE;
  const bool check_faces = bm.selectmode & SCE_SELECT_FACE;
  int index;
  uint64_t value = 14695981039346656037ULL;
  auto add = [&](const void *item, const bool hidden) {
    value ^= uint64_t(reinterpret_cast<uintptr_t>(item)) | uint64_t(hidden);
    value *= 1099511628211ULL;
  };
  BMesh *mesh = const_cast<BMesh *>(&bm);
  BMIter iter;
  BMVert *v;
  BM_ITER_MESH_INDEX (v, &iter, mesh, BM_VERTS_OF_MESH, index) {
    if (check_verts && BM_elem_flag_test(v, BM_ELEM_SELECT) && !mask.verts[index]) {
      counts.outside_verts++;
    }
    add(v, BM_elem_flag_test_bool(v, BM_ELEM_HIDDEN));
  }
  BMEdge *e;
  BM_ITER_MESH_INDEX (e, &iter, mesh, BM_EDGES_OF_MESH, index) {
    if (check_edges && BM_elem_flag_test(e, BM_ELEM_SELECT) && !mask.edges[index]) {
      counts.outside_edges++;
    }
    add(e, BM_elem_flag_test_bool(e, BM_ELEM_HIDDEN));
    add(e->v1, false);
    add(e->v2, false);
  }
  BMFace *f;
  BM_ITER_MESH_INDEX (f, &iter, mesh, BM_FACES_OF_MESH, index) {
    if (check_faces && BM_elem_flag_test(f, BM_ELEM_SELECT) && !mask.faces[index]) {
      counts.outside_faces++;
    }
    add(f, BM_elem_flag_test_bool(f, BM_ELEM_HIDDEN));
    const BMLoop *first = BM_FACE_FIRST_LOOP(f);
    const BMLoop *l = first;
    do {
      add(l, false);
      add(l->v, false);
      add(l->e, false);
    } while ((l = l->next) != first);
  }
  return value;
}

bool supported(const bContext *C, const View3D *view)
{
  if (!view || view != CTX_wm_view3d(C) || CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH ||
      !supported_view(*view))
  {
    return false;
  }
  /* The private window runner can compare both paths on the same binary. */
  const char *option = BLI_getenv("AXISMELD_TEST_ISOLATE_COMPONENTS");
  /* On Windows another call to BLI_getenv can overwrite the returned buffer. */
  const bool force_on = option && STREQ(option, "1");
  const bool test_run = (force_on || (option && STREQ(option, "0"))) &&
                        BLI_getenv("AXISMELD_TEST_ROOT");
  if (!(test_run ? force_on : window_enabled(C))) {
    return false;
  }
  const Object *object = CTX_data_edit_object(C);
  if (!object || !supported_object(*object)) {
    return false;
  }
  const BMesh *bm = BKE_editmesh_bmesh_get(object);
  return bm && !has_skin_roots(*bm);
}

static bool supported_geometry(const Object &evaluated)
{
  if (evaluated.type != OB_MESH || evaluated.mode != OB_MODE_EDIT) {
    return false;
  }
  const Mesh *mesh = id_cast<const Mesh *>(evaluated.data);
  return mesh && mesh == BKE_object_get_editmesh_eval_cage(&evaluated) &&
         mesh->runtime->is_original_bmesh && mesh->runtime->wrapper_type == ME_WRAPPER_TYPE_BMESH;
}

static std::shared_ptr<Session> prepare_session(const bContext *C,
                                                const Depsgraph *depsgraph,
                                                const Span<int> faces,
                                                const bool restore_duplicate)
{
  View3D *view = CTX_wm_view3d(C);
  if (!depsgraph || !supported(C, view)) {
    return nullptr;
  }
  const Object *object = CTX_data_edit_object(C);
  const Scene *scene = CTX_data_scene(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  if (!scene || !layer || DEG_get_input_scene(depsgraph) != scene ||
      DEG_get_input_view_layer(depsgraph) != layer)
  {
    return nullptr;
  }
  bool found = false;
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    if (base.object != object && (base.object->mode & OB_MODE_EDIT)) {
      return nullptr;
    }
    if (!restore_duplicate && view->localvd &&
        bool(base.local_view_bits & view->local_view_uid) != (base.object == object))
    {
      return nullptr;
    }
    found |= base.object == object;
  }
  if (!found) {
    return nullptr;
  }
  const Object *evaluated = DEG_get_evaluated(depsgraph, object);
  const BMesh *bm = BKE_editmesh_bmesh_get(object);
  if (!evaluated || !supported_geometry(*evaluated) || !bm) {
    return nullptr;
  }
  auto state = std::make_shared<Session>();
  const Status status = faces.is_empty() ?
                            from_selection(*bm, scene->toolsettings->selectmode, state->mask) :
                            from_faces(*bm, faces, state->mask);
  if (status != Status::Success) {
    return nullptr;
  }
  state->counts.total_faces = bm->totface;
  for (const BitRef included : state->mask.faces) {
    state->counts.visible_faces += int(bool(included));
  }
  /* A hidden or duplicate member must never silently produce a smaller bookmark. */
  if (!faces.is_empty() && state->counts.visible_faces != faces.size()) {
    return nullptr;
  }
  state->object_uid = object->id.session_uid;
  state->mesh_uid = id_cast<const ID *>(object->data)->session_uid;
  state->scene_uid = scene->id.session_uid;
  state->layer_key = reinterpret_cast<uintptr_t>(layer);
  state->bm_key = reinterpret_cast<uintptr_t>(bm);
  state->loops = bm->totloop;
  state->stamp = topology_stamp(*bm, state->mask, state->counts);
  return state;
}

std::shared_ptr<Session> prepare(const bContext *C,
                                 const Depsgraph *depsgraph,
                                 const Span<int> faces)
{
  return prepare_session(C, depsgraph, faces, false);
}

void begin(const bContext *C, const Depsgraph *depsgraph)
{
  if (auto state = prepare(C, depsgraph)) {
    session_set(CTX_wm_view3d(C), std::move(state));
  }
}

int active_session(const View3D *view)
{
  const Session *state = session_get(view);
  return state && state->valid ? ED_axismeld_isolate_session_get(view) : 0;
}

const Counts *counts(const View3D *view)
{
  const Session *state = session_get(view);
  return state && state->valid ? &state->counts : nullptr;
}

const Mask *current_mask(const bContext *C, const View3D *view)
{
  if (!view || view != CTX_wm_view3d(C) || !session_get(view) ||
      CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH)
  {
    return nullptr;
  }
  const Object *object = CTX_data_edit_object(C);
  const Scene *scene = CTX_data_scene(C);
  const Session &state = *session_get(view);
  if (!object || !scene || scene->id.session_uid != state.scene_uid ||
      state.layer_key != reinterpret_cast<uintptr_t>(CTX_data_view_layer(C)))
  {
    return nullptr;
  }
  return visible_mask(view, object, BKE_editmesh_bmesh_get(object));
}

const Mask *visible_mask(const View3D *view, const Object *object, const BMesh *bm)
{
  Session *state = session_get(view);
  if (!state || !state->valid || !object) {
    return nullptr;
  }
  const Object *original = DEG_get_original(object);
  if (!original || original->id.session_uid != state->object_uid) {
    return nullptr;
  }
  const Mask &mask = state->mask;
  Counts current = state->counts;
  if (!bm || !view->local_view_uid || !supported_view(*view) || !supported_object(*original) ||
      id_cast<const ID *>(original->data)->session_uid != state->mesh_uid ||
      state->bm_key != reinterpret_cast<uintptr_t>(bm) || bm->totloop != state->loops ||
      bm->totvert != mask.verts.size() || bm->totedge != mask.edges.size() ||
      bm->totface != mask.faces.size() || has_skin_roots(*bm) ||
      topology_stamp(*bm, mask, current) != state->stamp)
  {
    state->valid = false;
    return nullptr;
  }
  state->counts = current;
  return &mask;
}

const Mask *drawing_mask(const View3D *view, const Object *object, const Depsgraph *depsgraph)
{
  Session *state = session_get(view);
  if (!state || !state->valid) {
    return nullptr;
  }
  if (!object || !supported_geometry(*object) ||
      DEG_get_input_scene(depsgraph)->id.session_uid != state->scene_uid ||
      reinterpret_cast<uintptr_t>(DEG_get_input_view_layer(depsgraph)) != state->layer_key ||
      DEG_get_original(object)->id.session_uid != state->object_uid)
  {
    state->valid = false;
    return nullptr;
  }
  return visible_mask(view, object, BKE_editmesh_bmesh_get(DEG_get_original(object)));
}

int selection_cache_key(const View3D *view, const Depsgraph *depsgraph)
{
  if (!session_get(view)) {
    return 0;
  }
  const Object *object = BKE_view_layer_active_object_get(DEG_get_evaluated_view_layer(depsgraph));
  return drawing_mask(view, object, depsgraph) ? ED_axismeld_isolate_session_get(view) : 0;
}

/* One synchronous step only. The edit BMesh and all of its addresses may change even
 * for a pure object duplicate. Neither saved indices nor pointer stamps survive it. */
struct DuplicateScope {
  uint64_t step;
  bool redo;
  unsigned int screen_uid, scene_uid, object_uid, mesh_uid;
  int window_id;
  std::string layer;
  std::vector<uint32_t> geometry;
  struct Panel {
    int window_id;
    unsigned int screen_uid;
    uintptr_t area_key, view_key;
    ushort local_bit;
    int session;
    Vector<int> faces;
    std::vector<CopyTicket> tickets;
  };
  Vector<Panel> panels;
};

/* One sequence shared by every affected panel. Verify the decoded BMesh against it
 * without allocating a second sequence or making pointer maps. Only normalize dirty
 * vertex and edge indices at this main-thread boundary, never face or loop indices. */
template<bool Compare>
static bool duplicate_geometry(
    BMesh *bm,
    std::conditional_t<Compare, const std::vector<uint32_t> &, std::vector<uint32_t> &> words)
{
  static_assert(sizeof(int) == sizeof(uint32_t));
  if (!bm || !BLI_thread_is_main()) {
    return false;
  }
  const size_t size = 4 + 3ULL * bm->totvert + (size_t(bm->totvert) + 31) / 32 +
                      2ULL * bm->totedge + bm->totface + 2ULL * bm->totloop;
  if constexpr (Compare) {
    if (words.size() != size) {
      return false;
    }
  }
  else {
    words.clear();
    words.reserve(size);
  }
  size_t cursor = 0;
  const auto emit = [&](const uint32_t value) {
    if constexpr (Compare) {
      return cursor < words.size() && words[cursor++] == value;
    }
    else {
      words.push_back(value);
      ++cursor;
      return true;
    }
  };
  if (!emit(bm->totvert) || !emit(bm->totedge) || !emit(bm->totface) || !emit(bm->totloop)) {
    return false;
  }

  /* No offset. Also reject a stale clean index instead of trusting the dirty flag alone. */
  BM_mesh_elem_index_ensure(bm, BM_VERT | BM_EDGE);
  BMIter iter;
  BMVert *v;
  BMEdge *e;
  BMFace *f;
  int i;
  uint32_t hidden = 0;
  BM_ITER_MESH_INDEX (v, &iter, bm, BM_VERTS_OF_MESH, i) {
    if (BM_elem_index_get(v) != i) {
      return false;
    }
    for (const float value : v->co) {
      if (!emit(std::bit_cast<uint32_t>(value))) {
        return false;
      }
    }
    hidden |= uint32_t(BM_elem_flag_test_bool(v, BM_ELEM_HIDDEN)) << (i & 31);
    if ((i & 31) == 31 || i + 1 == bm->totvert) {
      if (!emit(hidden)) {
        return false;
      }
      hidden = 0;
    }
  }
  BM_ITER_MESH_INDEX (e, &iter, bm, BM_EDGES_OF_MESH, i) {
    const uint32_t flag = uint32_t(BM_elem_flag_test_bool(e, BM_ELEM_HIDDEN)) << 31;
    if (BM_elem_index_get(e) != i || !emit(uint32_t(BM_elem_index_get(e->v1)) | flag) ||
        !emit(BM_elem_index_get(e->v2)))
    {
      return false;
    }
  }
  BM_ITER_MESH (f, &iter, bm, BM_FACES_OF_MESH) {
    const uint32_t flag = uint32_t(BM_elem_flag_test_bool(f, BM_ELEM_HIDDEN)) << 31;
    if (!emit(uint32_t(f->len) | flag)) {
      return false;
    }
    const BMLoop *first = BM_FACE_FIRST_LOOP(f);
    const BMLoop *loop = first;
    do {
      if (!emit(BM_elem_index_get(loop->v)) || !emit(BM_elem_index_get(loop->e))) {
        return false;
      }
    } while ((loop = loop->next) != first);
  }
  return cursor == size;
}

template<typename Fn> static void foreach_local_view(const bContext *C, Fn fn)
{
  wmWindowManager *wm = CTX_wm_manager(C);
  Scene *scene = CTX_data_scene(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  if (!wm || !scene || !layer) {
    return;
  }
  for (wmWindow &win : wm->windows) {
    if (!win.workspace_hook || WM_window_get_active_scene(&win) != scene ||
        BKE_view_layer_find(scene, win.view_layer_name) != layer)
    {
      continue;
    }
    const bScreen *screen = WM_window_get_active_screen(&win);
    if (!screen || screen->temp) {
      continue;
    }
    for (ScrArea &area : screen->areabase) {
      if (area.spacetype != SPACE_VIEW3D) {
        continue;
      }
      View3D *view = area.spacedata.first_as<View3D>();
      /* A MemFile from before Ctrl+1 can clear an empty local view. Keep the
       * runtime component session visible to the matching restore below only. */
      if (!view || !retained_component_session(view)) {
        continue;
      }
      ARegion *region = BKE_area_find_region_type(&area, RGN_TYPE_WINDOW);
      if (!region) {
        continue;
      }
      /* A Python override may refer to a different viewport. Never change the caller. */
      bContext *panel = CTX_copy(C);
      BLI_SCOPED_DEFER([&]() { CTX_free(panel); });
      bContext_PyState py_state;
      CTX_py_state_push(panel, &py_state, nullptr);
      BLI_SCOPED_DEFER([&]() { CTX_py_state_pop(panel, &py_state); });
      CTX_wm_window_set(panel, &win);
      CTX_wm_area_set(panel, &area);
      CTX_wm_region_set(panel, region);
      fn(panel, &area, view);
    }
  }
}

std::shared_ptr<CopySet> *copy_slot(const View3D *view,
                                    const Mask *required,
                                    const Depsgraph *depsgraph)
{
  Session *state = session_get(view);
  if (!state || !state->valid || (required && &state->mask != required)) {
    return nullptr;
  }
  if (depsgraph) {
    const Scene *scene = DEG_get_input_scene(depsgraph);
    if (!scene || scene->id.session_uid != state->scene_uid ||
        uintptr_t(DEG_get_input_view_layer(depsgraph)) != state->layer_key)
    {
      return nullptr;
    }
  }
  return &state->copies;
}

bool register_masked_copy(const bContext *C, Object *source, Object *copy)
{
  if (!BLI_thread_is_main() || !C || !source || !copy || source != CTX_data_edit_object(C) ||
      source->type != OB_MESH || source->mode != OB_MODE_EDIT || !source->data)
  {
    return false;
  }
  ViewLayer *layer = CTX_data_view_layer(C);
  if (!layer || !BKE_view_layer_is_synced(*layer)) {
    return false;
  }
  const Base *owner = BKE_view_layer_base_find(layer, source);
  const Base *base = BKE_view_layer_base_find(layer, copy);
  if (!owner || !owner->local_view_bits || !base || (base->flag & BASE_SELECTED)) {
    return false;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(source);
  if (!bm) {
    return false;
  }
  ushort others = 0;
  for (const Base &item : *BKE_view_layer_object_bases_get(layer)) {
    if (item.object != source) {
      if (item.object->mode & OB_MODE_EDIT) {
        return false;
      }
      others |= item.local_view_bits;
    }
  }
  bool added = false;
  std::shared_ptr<const CopyTopology> shared;
  foreach_local_view(C, [&](bContext *panel, ScrArea *area, View3D *view) {
    if (!view->localvd || !(view->local_view_uid & owner->local_view_bits) ||
        (view->local_view_uid & others) || CTX_data_edit_object(panel) != source ||
        CTX_data_view_layer(panel) != layer || !supported(panel, view))
    {
      return;
    }
    const Mask *mask = current_mask(panel, view);
    if (mask && attach_copy(view, mask, *source, *copy, *bm, shared)) {
      session_get(view)->paused.clear();
      added = true;
      ED_area_tag_redraw(area);
    }
  });
  return added;
}

std::shared_ptr<DuplicateScope> capture_duplicate_scope(const bContext *C,
                                                         const uint64_t step,
                                                         const bool redo)
{
  Object *object = CTX_data_edit_object(C);
  if (!object || !CTX_wm_window(C) || !CTX_wm_screen(C) || !CTX_data_view_layer(C) ||
      !CTX_data_scene(C) || CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH)
  {
    return nullptr;
  }
  auto scope = std::make_shared<DuplicateScope>();
  scope->step = step;
  scope->redo = redo;
  foreach_local_view(C, [&](bContext *panel, ScrArea *area, View3D *view) {
    if (!view->localvd || !view->local_view_uid || CTX_data_edit_object(panel) != object ||
        CTX_data_view_layer(panel) != CTX_data_view_layer(C))
    {
      return;
    }
    const Mask *mask = current_mask(panel, view);
    if (!mask || !supported(panel, view)) {
      return;
    }
    DuplicateScope::Panel saved{CTX_wm_window(panel)->winid,
                                CTX_wm_screen(panel)->id.session_uid,
                                uintptr_t(area),
                                uintptr_t(view),
                                view->local_view_uid,
                                active_session(view),
                                {},
                                {}};
    if (step > 1) {
      saved.tickets = capture_copies(view,
                                     *CTX_data_main(C),
                                     *CTX_data_view_layer(panel),
                                     session_get(view)->paused);
    }
    for (const int i : mask->faces.index_range()) {
      if (mask->faces[i]) {
        saved.faces.append(i);
      }
    }
    scope->panels.append(std::move(saved));
  });
  /* Object.local_view_set can change membership without resetting the panel's
   * component session. Never bring back a mask the user or an add-on removed. */
  ViewLayer *layer = CTX_data_view_layer(C);
  if (scope->panels.is_empty() ||
      !BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), layer))
  {
    return nullptr;
  }
  ushort owned = 0, others = 0;
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    (base.object == object ? owned : others) |= base.local_view_bits;
  }
  scope->panels.remove_if([&](const DuplicateScope::Panel &panel) {
    return !(owned & panel.local_bit) || (others & panel.local_bit);
  });
  if (scope->panels.is_empty() ||
      !duplicate_geometry<false>(BKE_editmesh_bmesh_get_for_write(object), scope->geometry))
  {
    return nullptr;
  }
  scope->window_id = CTX_wm_window(C)->winid;
  scope->screen_uid = CTX_wm_screen(C)->id.session_uid;
  scope->scene_uid = CTX_data_scene(C)->id.session_uid;
  scope->object_uid = object->id.session_uid;
  scope->mesh_uid = id_cast<const ID *>(object->data)->session_uid;
  scope->layer = CTX_data_view_layer(C)->name;
  return scope;
}

static bool restore_duplicate_panel(bContext *C, View3D *view, const Span<int> faces)
{
  if (!view->localvd) {
    /* Empty local views were discarded during the MemFile load. Ask the native
     * allocator for a new bit instead of claiming the one it just freed. */
    return restore_faces(C, view, faces);
  }

  /* A snapshot predating Ctrl+1 can also keep localvd but include other bases.
   * The same session was exclusive before decoding. Validate the entire mask
   * before reconciling only its own membership bit, leaving all others alone. */
  auto state = prepare_session(C, CTX_data_ensure_evaluated_depsgraph(C), faces, true);
  if (!state) {
    return false;
  }
  const Object *object = CTX_data_edit_object(C);
  bool changed = false;
  for (Base &base : *BKE_view_layer_object_bases_get(CTX_data_view_layer(C))) {
    const ushort before = base.local_view_bits;
    SET_FLAG_FROM_TEST(base.local_view_bits, base.object == object, view->local_view_uid);
    changed |= before != base.local_view_bits;
  }
  if (changed) {
    DEG_id_tag_update(&CTX_data_scene(C)->id, ID_RECALC_BASE_FLAGS);
  }
  session_set(view, std::move(state));
  ED_area_tag_redraw(CTX_wm_area(C));
  return true;
}

void restore_duplicate_scope(bContext *C, const DuplicateScope &scope)
{
  Object *object = CTX_data_edit_object(C);
  if (!object || !CTX_wm_window(C) || CTX_wm_window(C)->winid != scope.window_id ||
      !CTX_wm_screen(C) || CTX_wm_screen(C)->id.session_uid != scope.screen_uid ||
      !CTX_data_scene(C) || CTX_data_scene(C)->id.session_uid != scope.scene_uid ||
      !CTX_data_view_layer(C) || CTX_data_view_layer(C)->name != scope.layer ||
      CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH || object->id.session_uid != scope.object_uid ||
      !object->data || id_cast<const ID *>(object->data)->session_uid != scope.mesh_uid ||
      !duplicate_geometry<true>(BKE_editmesh_bmesh_get_for_write(object), scope.geometry))
  {
    return;
  }
  std::shared_ptr<const CopyTopology> shared;
  foreach_local_view(C, [&](bContext *panel, ScrArea *area, View3D *view) {
    for (const DuplicateScope::Panel &saved : scope.panels) {
      if (CTX_wm_window(panel)->winid != saved.window_id ||
          CTX_wm_screen(panel)->id.session_uid != saved.screen_uid ||
          uintptr_t(view) != saved.view_key || uintptr_t(area) != saved.area_key ||
          (view->localvd ? view->local_view_uid != saved.local_bit : view->local_view_uid != 0) ||
          !saved.session || retained_component_session(view) != saved.session ||
          CTX_data_edit_object(panel) != object || CTX_data_view_layer(panel) != CTX_data_view_layer(C) ||
          !supported(panel, view))
      {
        continue;
      }
      /* An explicit exit clears the component session. Only the original panel
       * can allocate a replacement local view, through the normal base checks. */
      ED_axismeld_isolate_session_reset(view);
      if (restore_duplicate_panel(panel, view, saved.faces)) {
        Session &state = *session_get(view);
        state.restored_by_duplicate = true;
        restore_copies(view,
                       state.mask,
                       *CTX_data_main(panel),
                       *CTX_data_view_layer(panel),
                       *object,
                       saved.tickets,
                       scope.step,
                       scope.redo,
                       state.paused,
                       shared);
      }
      break;
    }
  });
}

bool consume_duplicate_restore(View3D *view)
{
  Session *state = session_get(view);
  if (!state || !state->restored_by_duplicate) {
    return false;
  }
  state->restored_by_duplicate = false;
  return state->valid;
}

}  // namespace blender::ed::mesh::isolate
