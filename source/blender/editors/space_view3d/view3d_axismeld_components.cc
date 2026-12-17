/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spview3d
 */

#include <memory>

#include "BLI_listbase.hh"
#include "BLI_path_utils.hh"
#include "BLI_string.hh"

#include "BKE_context.hh"
#include "BKE_customdata.hh"
#include "BKE_editmesh.hh"
#include "BKE_layer.hh"
#include "BKE_mesh_types.hh"
#include "BKE_object.hh"

#include "DEG_depsgraph_query.hh"

#include "DNA_layer_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_view3d_types.h"

#include "ED_axismeld_isolate.hh"
#include "ED_axismeld_layout.hh"

#include "bmesh.hh"

namespace blender::ed::mesh::isolate {

struct Session {
  Mask mask;
  Counts counts;
  unsigned int scene_uid;
  unsigned int object_uid;
  unsigned int mesh_uid;
  uintptr_t layer_key;
  uintptr_t bm_key;
  int loops;
  uint64_t stamp;
  bool valid = true;
};

static bool supported_view(const View3D &view)
{
  const int extra = V3D_OVERLAY_EDIT_RETOPOLOGY | V3D_OVERLAY_EDIT_WEIGHT |
                    V3D_OVERLAY_EDIT_STATVIS | V3D_OVERLAY_EDIT_EDGE_LEN |
                    V3D_OVERLAY_EDIT_EDGE_ANG | V3D_OVERLAY_EDIT_FACE_ANG |
                    V3D_OVERLAY_EDIT_FACE_AREA | V3D_OVERLAY_EDIT_INDICES;
  return view.shading.type == OB_SOLID &&
         !(view.shading.flag & (V3D_SHADING_XRAY | V3D_SHADING_SHADOW)) &&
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

std::shared_ptr<Session> prepare(const bContext *C,
                                 const Depsgraph *depsgraph,
                                 const Span<int> faces)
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
    if (view->localvd &&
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

}  // namespace blender::ed::mesh::isolate
