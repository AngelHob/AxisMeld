/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** Passive object and edit-mesh hover. Never register a keymap, a modal operator or a selectable gizmo. */

#include <algorithm>

#include "MEM_guardedalloc.h"

#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_global.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_mesh.hh"
#include "BKE_mesh_types.hh"
#include "BKE_mesh_wrapper.hh"
#include "BKE_object.hh"
#include "BKE_screen.hh"
#include "BKE_wm_runtime.hh"
#include "BLI_listbase.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"
#include "DEG_depsgraph.hh"
#include "DEG_depsgraph_query.hh"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_space_types.h"
#include "DNA_userdef_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"
#include "DNA_workspace_types.h"
#include "ED_axismeld_isolate.hh"
#include "ED_mesh.hh"
#include "ED_screen.hh"
#include "ED_view3d.hh"
#include "GPU_matrix.hh"
#include "GPU_state.hh"
#include "UI_axismeld_dock.hh"
#include "UI_interface.hh"
#include "UI_interface_c.hh"
#include "WM_api.hh"
#include "WM_event_types.hh"
#include "WM_toolsystem.hh"
#include "WM_types.hh"

#include "bmesh.hh"
#include "view3d_axismeld.hh"
#include "wm_event_system.hh"

namespace blender {

bool axismeld_hover_tool(const char *idname)
{
  return STR_ELEM(idname,
                  "builtin.select",
                  "builtin.select_box",
                  "builtin.select_lasso",
                  "builtin.select_circle",
                  "builtin.move",
                  "builtin.rotate",
                  "builtin.scale",
                  "builtin.transform");
}

namespace {

/* Region handler owns the copied display coordinates, never a borrowed BMesh or element. */
struct Hover {
  EditMesh_PreSelElem *outline = nullptr;
  float world[4][4], projection[4][4];
  int xy[2], domain, session, shading;
  uint64_t scene_uid = 0;
  unsigned int object_uid = 0;
  unsigned int edit_uid = 0;
  int element_index = -1;
  char element_type = 0;
  bool visible = false;
  bool direct = false;
  bool front_only = false;

  ~Hover()
  {
    if (outline) {
      EDBM_preselect_elem_destroy(outline);
    }
  }
};

static bool hover_allowed(const bContext *C, const ARegion *region, const int xy[2])
{
  const wmWindow *win = CTX_wm_window(C);
  const View3D *view = CTX_wm_view3d(C);
  const RegionView3D *rv = CTX_wm_region_view3d(C);
  const bScreen *screen = CTX_wm_screen(C);
  if (!view || !(view->runtime.flag & V3D_RUNTIME_AXIS_PRESELECT) ||
      !rv || !win || !win->active || !screen || screen->active_region != region ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || !screen_maya_layout(win) ||
      G.moving || rv->smooth_timer || (rv->rflag & RV3D_NAVIGATING) ||
      RV3D_CLIPPING_ENABLED(view, rv) ||
      !ELEM(view->shading.type, OB_SOLID, OB_WIRE, OB_MATERIAL) ||
      XRAY_FLAG_ENABLED(view) || (view->flag2 & V3D_HIDE_OVERLAYS) ||
      CTX_wm_manager(C)->runtime->is_interface_locked ||
      !ELEM(CTX_data_mode_enum(C), CTX_MODE_OBJECT, CTX_MODE_EDIT_MESH) ||
      (CTX_data_mode_enum(C) == CTX_MODE_EDIT_MESH &&
       !(CTX_data_scene(C)->toolsettings->selectmode &
         (SCE_SELECT_VERTEX | SCE_SELECT_EDGE | SCE_SELECT_FACE))) ||
      BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, xy) != region ||
      ui::region_block_find_mouse_over(region, xy, true))
  {
    return false;
  }
  for (const wmEventHandler &handler : win->runtime->modalhandlers) {
    if (!(handler.flag & WM_HANDLER_DO_FREE) &&
        ELEM(handler.type, WM_HANDLER_TYPE_OP, WM_HANDLER_TYPE_UI))
    {
      return false;
    }
  }
  const bToolRef *tool = WM_toolsystem_ref_from_context(C);
  return tool && (axismeld_hover_tool(tool->idname) ||
                  (CTX_data_mode_enum(C) == CTX_MODE_EDIT_MESH &&
                   STREQ(tool->idname, "builtin.axismeld_connect")));
}

/* The depth picker already chose a candidate. Filter only its outline, never cycle
 * through other hits. A silhouette edge or vertex may belong to both sides. */
static bool hover_front_facing(const RegionView3D *rv,
                               const Object *object,
                               BMesh *bm,
                               BMElem *elem,
                               const Span<float3> positions,
                               const ed::mesh::isolate::Mask *mask)
{
  float linear[3][3], inverse[3][3];
  copy_m3_m4(linear, object->object_to_world().ptr());
  if (!invert_m3_m3(inverse, linear)) {
    return false;
  }
  if (!positions.is_empty()) {
    BM_mesh_elem_index_ensure(bm, BM_VERT);
  }
  if (mask) {
    BM_mesh_elem_index_ensure(bm, BM_FACE);
  }

  auto front = [&](const BMFace *face) {
    if (BM_elem_flag_test(face, BM_ELEM_HIDDEN)) {
      return false;
    }
    if (mask) {
      const int i = BM_elem_index_get(face);
      if (i < 0 || i >= mask->faces.size() || !mask->faces[i]) {
        return false;
      }
    }
    float normal[3], center[3], to_eye[3];
    if (positions.is_empty()) {
      BM_face_calc_normal(face, normal);
      BM_face_calc_center_median(face, center);
    }
    else {
      BM_face_calc_normal_vcos(bm, face, normal, positions);
      BM_face_calc_center_median_vcos(bm, face, center, positions);
    }
    /* Use the normal matrix even with negative scale. The draw manager already
     * reverses the winding convention for mirrored object instances. */
    mul_transposed_m3_v3(inverse, normal);
    normalize_v3(normal);
    mul_m4_v3(object->object_to_world().ptr(), center);
    ED_view3d_global_to_vector(rv, center, to_eye);
    return dot_v3v3(normal, to_eye) > 1e-6f;
  };

  if (elem->head.htype == BM_FACE) {
    return front(reinterpret_cast<BMFace *>(elem));
  }
  const char kind = elem->head.htype == BM_VERT ? BM_FACES_OF_VERT : BM_FACES_OF_EDGE;
  BMIter iter;
  BMFace *face;
  bool has_face = false;
  BM_ITER_ELEM (face, &iter, elem, kind) {
    has_face = true;
    if (front(face)) {
      return true;
    }
  }
  /* Loose geometry has no facing. Hidden or isolated-out faces still count as faces. */
  return !has_face;
}

/* unified_findnearest uses a smaller radius near a face or edge center. Its screen
 * iterators visit every face/edge; for hover project just the hit on its owning cage. */
static float hover_center_limit(const ViewContext &vc,
                                Object *object,
                                BMElem *elem,
                                const float limit)
{
  BMEditMesh *em = BKE_editmesh_from_object(object);
  const Object *eval = DEG_get_evaluated(vc.depsgraph, object);
  const Mesh *cage = eval ? BKE_object_get_editmesh_eval_cage(eval) : nullptr;
  if (!em || !em->bm || !cage || BKE_mesh_wrapper_vert_len(cage) != em->bm->totvert) {
    return limit;
  }
  const Span<float3> positions = BKE_mesh_wrapper_vert_coords(cage);
  if (!positions.is_empty()) {
    if (positions.size() != em->bm->totvert) {
      return limit;
    }
    BM_mesh_elem_index_ensure(em->bm, BM_VERT);
  }

  const auto project = [&](const float co[3], float screen[2]) {
    float world[3];
    mul_v3_m4v3(world, object->object_to_world().ptr(), co);
    return ED_view3d_project_float_global(vc.region, world, screen, V3D_PROJ_TEST_CLIP_DEFAULT) ==
           V3D_PROJ_RET_OK;
  };
  float center[2];
  if (elem->head.htype == BM_FACE) {
    BMFace *face = reinterpret_cast<BMFace *>(elem);
    float co[3];
    if (positions.is_empty()) {
      BM_face_calc_center_median(face, co);
    }
    else {
      BM_face_calc_center_median_vcos(em->bm, face, co, positions);
    }
    if (!project(co, center)) {
      return limit;
    }
  }
  else {
    BMEdge *edge = reinterpret_cast<BMEdge *>(elem);
    const auto co = [&](BMVert *v) -> const float * {
      return positions.is_empty() ? v->co : &positions[BM_elem_index_get(v)].x;
    };
    float a[2], b[2];
    if (!project(co(edge->v1), a) || !project(co(edge->v2), b)) {
      return limit;
    }
    mid_v2_v2v2(center, a, b);
  }
  const float mouse[2] = {float(vc.mval[0]), float(vc.mval[1])};
  return std::min(limit, len_manhattan_v2v2(mouse, center));
}

static BMElem *hover_mixed(ViewContext &vc,
                           const Span<Base *> bases,
                           const int mode,
                           const float radius,
                           uint &r_index)
{
  /* Do not call WM_cursor_test_motion_and_update or request the z-buffer fallback
   * pointers. Those pointers can be set without returning a corresponding base index. */
  BMElem *best = nullptr;
  float dist = radius;
  const float limit = radius * 0.5f;
  if (mode & SCE_SELECT_FACE) {
    best = reinterpret_cast<BMElem *>(EDBM_face_find_nearest_ex(
        &vc, &dist, nullptr, true, false, false, nullptr, bases, &r_index));
    if (best && r_index < bases.size()) {
      dist = hover_center_limit(vc, bases[r_index]->object, best, limit);
    }
  }
  if (dist > 0.0f && (mode & SCE_SELECT_EDGE)) {
    uint index = 0;
    if (BMEdge *edge = EDBM_edge_find_nearest_ex(
            &vc, &dist, nullptr, false, false, nullptr, bases, &index))
    {
      best = reinterpret_cast<BMElem *>(edge);
      r_index = index;
      if ((mode & SCE_SELECT_VERTEX) && index < bases.size()) {
        dist = hover_center_limit(vc, bases[index]->object, best, limit);
      }
    }
  }
  if (dist > 0.0f && (mode & SCE_SELECT_VERTEX)) {
    uint index = 0;
    if (BMVert *vert = EDBM_vert_find_nearest_ex(&vc, &dist, false, false, bases, &index)) {
      best = reinterpret_cast<BMElem *>(vert);
      r_index = index;
    }
  }
  return best;
}

static bool hover_sample(bContext *C, const int xy[2], Hover &hit)
{
  ARegion *region = CTX_wm_region(C);
  if (!hover_allowed(C, region, xy) || !WM_draw_region_get_viewport(region)) {
    return false;
  }
  if (CTX_data_mode_enum(C) == CTX_MODE_OBJECT) {
    const View3D *view = CTX_wm_view3d(C);
    if (!(view->flag & V3D_SELECT_OUTLINE)) {
      return false;
    }
    const int mval[2] = {xy[0] - region->winrct.xmin, xy[1] - region->winrct.ymin};
    const Base *base = axismeld_hover_base_under_cursor(C, mval);
    if (!base || !BASE_SELECTABLE(view, base) || (base->flag & BASE_SELECTED) ||
        !BKE_id_is_editable(CTX_data_main(C), &base->object->id) ||
        base->object->mode != OB_MODE_OBJECT || base->object->dt == OB_BOUNDBOX)
    {
      return false;
    }
    hit.object_uid = base->object->id.session_uid;
    hit.scene_uid = CTX_data_scene(C)->id.session_uid;
    hit.shading = view->shading.type;
    copy_m4_m4(hit.projection, CTX_wm_region_view3d(C)->persmat);
    copy_v2_v2_int(hit.xy, xy);
    return true;
  }

  view3d_operator_needs_gpu(C);
  ViewContext vc = em_setup_viewcontext(C);
  if (!vc.em || !vc.em->bm) {
    return false;
  }
  vc.mval[0] = xy[0] - region->winrct.xmin;
  vc.mval[1] = xy[1] - region->winrct.ymin;
  const Vector<Base *> bases = BKE_view_layer_array_from_bases_in_edit_mode(
      *vc.bmain, vc.scene, vc.view_layer, vc.v3d);
  if (bases.is_empty()) {
    return false;
  }
  hit.session = ed::mesh::isolate::active_session(vc.v3d);
  const auto *mask = hit.session ? ed::mesh::isolate::current_mask(C, vc.v3d) : nullptr;
  if (hit.session && (!mask || bases.size() != 1 || bases[0]->object != vc.obedit)) {
    return false;
  }

  /* Unified picking also advances WM click cycling. A hover must never do that. */
  const bool direct = vc.v3d->runtime.flag & V3D_RUNTIME_AXIS_PRESELECT_DIRECT;
  float dist = direct ? 2.0f * U.pixelsize : ED_view3d_select_dist_px();
  uint index = 0;
  BMElem *elem = nullptr;
  hit.shading = vc.v3d->shading.type;
  hit.direct = direct;
  hit.scene_uid = vc.scene->id.session_uid;
  hit.domain = vc.scene->toolsettings->selectmode;
  switch (hit.domain) {
    case SCE_SELECT_VERTEX:
      elem = reinterpret_cast<BMElem *>(
          EDBM_vert_find_nearest_ex(&vc, &dist, false, false, bases, &index));
      break;
    case SCE_SELECT_EDGE:
      elem = reinterpret_cast<BMElem *>(
          EDBM_edge_find_nearest_ex(&vc, &dist, nullptr, false, false, nullptr, bases, &index));
      break;
    case SCE_SELECT_FACE:
      elem = reinterpret_cast<BMElem *>(EDBM_face_find_nearest_ex(
          &vc, &dist, nullptr, direct, false, false, nullptr, bases, &index));
      break;
    default:
      elem = hover_mixed(vc, bases, hit.domain, dist, index);
      break;
  }
  if (!elem || index >= bases.size() || BM_elem_flag_test(elem, BM_ELEM_HIDDEN)) {
    return false;
  }
  Object *object = bases[index]->object;
  BMEditMesh *em = BKE_editmesh_from_object(object);
  if (!em || !em->bm) {
    return false;
  }
  BMesh *bm = em->bm;
  if (mask) {
    BM_mesh_elem_index_ensure(bm, elem->head.htype);
    const auto &bits = elem->head.htype == BM_VERT ? mask->verts :
                       elem->head.htype == BM_EDGE ? mask->edges : mask->faces;
    const int i = BM_elem_index_get(elem);
    if (i < 0 || i >= bits.size() || !bits[i]) {
      return false;
    }
  }
  const Object *eval = DEG_get_evaluated(vc.depsgraph, object);
  const Mesh *cage = eval ? BKE_object_get_editmesh_eval_cage(eval) : nullptr;
  if (!cage || BKE_mesh_wrapper_vert_len(cage) != bm->totvert) {
    return false;
  }
  const Span<float3> positions = BKE_mesh_wrapper_vert_coords(cage);
  hit.front_only = (vc.v3d->runtime.flag & V3D_RUNTIME_AXIS_PRESELECT_FRONT_ONLY) != 0;
  if (hit.front_only &&
      (!cage->runtime->is_original_bmesh || cage->runtime->wrapper_type != ME_WRAPPER_TYPE_BMESH ||
       !hover_front_facing(vc.rv3d, object, bm, elem, positions, mask)))
  {
    return false;
  }
  /* The depth picker already indexed its target. Do not force an index
   * rebuild here or retain an element pointer across events. */
  const int element_index = (bm->elem_index_dirty & elem->head.htype) ? -1 :
                                                                        BM_elem_index_get(elem);
  if (!hit.outline) {
    hit.outline = EDBM_preselect_elem_create();
  }
  if (!hit.visible || hit.object_uid || element_index < 0 ||
      hit.edit_uid != object->id.session_uid || hit.element_type != elem->head.htype ||
      hit.element_index != element_index)
  {
    EDBM_preselect_elem_update_from_single(hit.outline, bm, elem, positions);
  }
  hit.object_uid = 0;
  hit.edit_uid = object->id.session_uid;
  hit.element_index = element_index;
  hit.element_type = elem->head.htype;
  copy_m4_m4(hit.world, object->object_to_world().ptr());
  copy_m4_m4(hit.projection, vc.rv3d->persmat);
  hit.xy[0] = xy[0];
  hit.xy[1] = xy[1];
  return true;
}

static int hover_event(bContext *C, const wmEvent *event, void *user_data)
{
  /* WM coalesces native motion into INBETWEEN_MOUSEMOVE and one MOUSEMOVE.
   * Also skip stale queued positions from synthetic or interleaved events. */
  if (event->type == MOUSEMOVE) {
    const wmWindow *win = CTX_wm_window(C);
    const wmEvent *latest = win ? win->runtime->eventstate : nullptr;
    if (latest && (latest->xy[0] != event->xy[0] || latest->xy[1] != event->xy[1])) {
      return WM_UI_HANDLER_CONTINUE;
    }
  }
  Hover &hit = *static_cast<Hover *>(user_data);
  const bool old = hit.visible;
  const unsigned int previous = old ? hit.object_uid : 0;
  hit.visible = event->type == MOUSEMOVE && hover_sample(C, event->xy, hit);
  const unsigned int current = hit.visible ? hit.object_uid : 0;
  if (current != previous) {
    ED_region_tag_redraw(CTX_wm_region(C));
  }
  else if (!current && (old || hit.visible)) {
    /* The WM polls per-region cursor flags only for screen-level popups.
     * Request a window composite for the 3D area without redrawing the scene. */
    WM_paint_cursor_tag_redraw(CTX_wm_window(C), CTX_wm_region(C));
  }
  return WM_UI_HANDLER_CONTINUE;
}

static void hover_free(bContext * /*C*/, void *user_data)
{
  MEM_delete(static_cast<Hover *>(user_data));
}

static Hover *hover_get(const ARegion *region)
{
  for (const wmEventHandler &base : region->runtime->handlers) {
    if (base.type == WM_HANDLER_TYPE_UI) {
      const auto &handler = reinterpret_cast<const wmEventHandler_UI &>(base);
      if (handler.handle_fn == hover_event) {
        return static_cast<Hover *>(handler.user_data);
      }
    }
  }
  return nullptr;
}

}  // namespace

void axismeld_preselection_init(ARegion *region)
{
  auto *handlers = &region->runtime->handlers;
  WM_event_free_ui_handler_all(nullptr, handlers, hover_event, hover_free);
  wmEventHandler_UI *handler = WM_event_add_ui_handler(
      nullptr, handlers, hover_event, hover_free, MEM_new<Hover>(__func__), eWM_EventHandlerFlag(0));
  /* In particular do not enter UI wheel handling, which can suppress subsequent handlers. */
  handler->head.poll = [](const wmWindow *, const ScrArea *area, const ARegion *, const wmEvent *e) {
    return area && area->spacetype == SPACE_VIEW3D &&
           (area->spacedata.first_as<View3D>()->runtime.flag & V3D_RUNTIME_AXIS_PRESELECT) &&
           (ELEM(e->type, MOUSEMOVE, WINDEACTIVATE) ||
            (e->val == KM_PRESS && (ISKEYBOARD(e->type) || ISMOUSE_BUTTON(e->type))));
  };
}

void axismeld_preselection_clear(wmWindow *win, ARegion *region)
{
  if (Hover *hit = hover_get(region); hit && hit->visible) {
    hit->visible = false;
    if (hit->object_uid) {
      ED_region_tag_redraw(region);
    }
    else {
      WM_paint_cursor_tag_redraw(win, region);
    }
  }
}

unsigned int ED_view3d_axismeld_hover_object(const bContext *C, const ARegion *region)
{
  if (!C || !region || CTX_wm_region(C) != region) {
    return 0;
  }
  const Hover *hit = hover_get(region);
  if (!hit || !hit->visible || !hit->object_uid) {
    return 0;
  }
  const wmWindow *win = CTX_wm_window(C);
  const wmEvent *event = win ? win->runtime->eventstate : nullptr;
  if (!event || !hover_allowed(C, region, event->xy) || CTX_data_mode_enum(C) != CTX_MODE_OBJECT ||
      event->xy[0] != hit->xy[0] || event->xy[1] != hit->xy[1] ||
      hit->scene_uid != CTX_data_scene(C)->id.session_uid ||
      hit->shading != CTX_wm_view3d(C)->shading.type ||
      !equals_m4m4(hit->projection, CTX_wm_region_view3d(C)->persmat))
  {
    return 0;
  }
  return hit->object_uid;
}

void axismeld_preselection_draw(const bContext *C, ARegion *region)
{
  const View3D *view = CTX_wm_view3d(C);
  if (!view || !(view->runtime.flag & V3D_RUNTIME_AXIS_PRESELECT)) {
    return;
  }
  Hover *hit = hover_get(region);
  if (!hit || !hit->visible) {
    return;
  }
  if (hit->object_uid) {
    if (!ED_view3d_axismeld_hover_object(C, region)) {
      axismeld_preselection_clear(CTX_wm_window(C), region);
    }
    return;
  }
  const wmWindow *win = CTX_wm_window(C);
  const wmEvent *event = win ? win->runtime->eventstate : nullptr;
  const RegionView3D *rv = CTX_wm_region_view3d(C);
  if (!event || !hover_allowed(C, region, event->xy) || CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH ||
      event->xy[0] != hit->xy[0] || event->xy[1] != hit->xy[1] ||
      hit->shading != view->shading.type ||
      hit->direct != ((view->runtime.flag & V3D_RUNTIME_AXIS_PRESELECT_DIRECT) != 0) ||
      hit->front_only != ((view->runtime.flag & V3D_RUNTIME_AXIS_PRESELECT_FRONT_ONLY) != 0) ||
      hit->scene_uid != CTX_data_scene(C)->id.session_uid ||
      hit->domain != CTX_data_scene(C)->toolsettings->selectmode ||
      hit->session != ed::mesh::isolate::active_session(view) ||
      !equals_m4m4(hit->projection, rv->persmat))
  {
    hit->visible = false;
    return;
  }
  const GPUDepthTest depth = GPU_depth_test_get();
  const float width = GPU_line_width_get();
  GPU_matrix_push_projection();
  GPU_matrix_push();
  GPU_matrix_projection_set(rv->winmat);
  GPU_matrix_set(rv->viewmat);
  EDBM_preselect_elem_draw(hit->outline, hit->world);
  GPU_matrix_pop();
  GPU_matrix_pop_projection();
  GPU_depth_test(depth);
  GPU_line_width(width);
  GPU_point_size(1.0f);
}

}  // namespace blender
