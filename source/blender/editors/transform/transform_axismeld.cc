/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <algorithm>
#include <cfloat>
#include <climits>
#include <cmath>
#include <cstdint>

#include "MEM_guardedalloc.h"
#include "BKE_bvhutils.hh"
#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_global.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_report.hh"
#include "BKE_wm_runtime.hh"
#include "BLI_array.hh"
#include "BLI_index_mask.hh"
#include "BLI_map.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_matrix.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"
#include "BLI_utildefines.hh"
#include "BLT_translation.hh"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_userdef_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"
#include "DNA_workspace_types.h"
#include "ED_axismeld_isolate.hh"
#include "ED_screen.hh"
#include "ED_transform.hh"
#include "ED_view3d.hh"
#include "RNA_access.hh"
#include "UI_axismeld_dock.hh"
#include "WM_api.hh"
#include "WM_types.hh"
#include "transform.hh"
#include "transform_gizmo.hh"

namespace blender::ed::transform {

static bool axis_select_poll(bContext *C)
{
  return axismeld_gizmo_highlight_axis(C) != -1;
}

static bool axis_selected_poll(bContext *C)
{
  return axismeld_gizmo_selected_axis(C) != -1;
}

static wmOperatorStatus axis_select_invoke(bContext *C, wmOperator *, const wmEvent *)
{
  return axismeld_gizmo_select_axis(C) ? OPERATOR_FINISHED : OPERATOR_PASS_THROUGH;
}

static wmOperatorStatus axis_clear_invoke(bContext *C, wmOperator *, const wmEvent *)
{
  axismeld_gizmo_clear_axis(C);
  return OPERATOR_FINISHED;
}

static bool tweak_poll(bContext *C);

static bool move_slide_enabled(bContext *C)
{
  const View3D *view = CTX_wm_view3d(C);
  const wmWindowManager *wm = CTX_wm_manager(C);
  return view && (view->runtime.flag & (V3D_RUNTIME_AXIS_MOVE_EDGE_SLIDE |
                                        V3D_RUNTIME_AXIS_MOVE_SURFACE_SLIDE)) && tweak_poll(C) &&
         CTX_data_mode_enum(C) == CTX_MODE_EDIT_MESH &&
         STREQ(CTX_wm_area(C)->runtime.tool->idname, "builtin.move") &&
         screen_maya_layout(CTX_wm_window(C)) && wm && !wm->runtime->axismeld_tweak &&
         !CTX_wm_window(C)->runtime->axismeld_tweak_held;
}

static bool axis_drag_poll(bContext *C)
{
  return axis_selected_poll(C) || move_slide_enabled(C);
}

static const char *move_slide_operator(bContext *C)
{
  const View3D *view = CTX_wm_view3d(C);
  if (ed::mesh::isolate::active_session(view)) {
    return nullptr;
  }
  const Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode(
      *CTX_data_main(C), CTX_data_scene(C), CTX_data_view_layer(C), view);
  if (objects.size() != 1 || objects[0] != CTX_data_active_object(C)) {
    return nullptr;
  }

  /* Native slide can traverse the entire cage or skip part of the selection. Only inspect
   * the mesh on the initiating press, never while polling a keymap. */
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(objects[0]);
  if (!bm || !bm->totvertsel || !ELEM(bm->selectmode, SCE_SELECT_VERTEX, SCE_SELECT_EDGE) ||
      (bm->selectmode == SCE_SELECT_EDGE && !bm->totedgesel))
  {
    return nullptr;
  }
  BMIter iter;
  BMVert *vert;
  BM_ITER_MESH (vert, &iter, bm, BM_VERTS_OF_MESH) {
    if (BM_elem_flag_test(vert, BM_ELEM_HIDDEN) ||
        (!vert->e && BM_elem_flag_test(vert, BM_ELEM_SELECT)))
    {
      return nullptr;
    }
  }
  if (BM_iter_mesh_count_flag(BM_EDGES_OF_MESH, bm, BM_ELEM_HIDDEN, true) ||
      BM_iter_mesh_count_flag(BM_FACES_OF_MESH, bm, BM_ELEM_HIDDEN, true))
  {
    return nullptr;
  }
  return bm->selectmode == SCE_SELECT_VERTEX ? "TRANSFORM_OT_vert_slide" :
                                               "TRANSFORM_OT_edge_slide";
}

/* World-space, immutable triangle soup. No BMesh pointer or editable element index survives
 * initialization. The BVH callbacks reference only the arrays owned by this gesture. */
struct AxisMeldSlideSurface {
  Array<float3> positions;
  Array<int> corners;
  Array<int3> triangles;
  bke::BVHTreeFromMesh tree;
  /* Empty in closest-point mode. Identity keys are never converted back to pointers. */
  Map<uintptr_t, float3> normals;
  uint object_uid;
  uint mesh_uid;
  int steps;

  explicit AxisMeldSlideSurface(const int count)
      : positions(count * 3), corners(count * 3), triangles(count)
  {
  }
};

static bool slide_one_shell(BMesh *bm)
{
  BMIter iter;
  BMVert *vert;
  BM_ITER_MESH (vert, &iter, bm, BM_VERTS_OF_MESH) {
    if (!vert->e || !BM_vert_is_manifold(vert)) {
      return false;
    }
  }
  auto *seed = static_cast<BMFace *>(BM_iter_at_index(bm, BM_FACES_OF_MESH, nullptr, 0));
  if (!seed) {
    return false;
  }
  BMWalker walker;
  BMW_init(&walker,
           bm,
           BMW_ISLAND,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_FLAG_TEST_HIDDEN,
           BMW_NIL_LAY,
           BMW_DELIMIT_NONE);
  int count = 0;
  BMFace *face;
  BMW_ITER (face, &walker, seed) {
    count++;
  }
  BMW_end(&walker);
  return count == bm->totface;
}

static bool slide_build_tree(AxisMeldSlideSurface &surface, const BMEditMesh &em, const Object &ob)
{
  Array<int> offsets(em.looptris.size() + 1);
  for (const int i : em.looptris.index_range()) {
    const int base = 3 * i;
    offsets[i] = base;
    for (int j = 0; j < 3; j++) {
      const float3 co = math::transform_point(ob.object_to_world(), float3(em.looptris[i][j]->v->co));
      if (!is_finite_v3(co)) {
        return false;
      }
      surface.positions[base + j] = co;
      surface.corners[base + j] = base + j;
    }
    const float3 *p = &surface.positions[base];
    float normal[3];
    const float area = normal_tri_v3(normal, p[0], p[1], p[2]);
    if (!std::isfinite(area) || area <= 0.0f) {
      return false;
    }
    surface.triangles[i] = int3(base, base + 1, base + 2);
  }
  offsets.last() = surface.positions.size();
  surface.tree = bke::bvhtree_from_mesh_corner_tris_ex(surface.positions,
                                                      OffsetIndices<int>(offsets.as_span()),
                                                      surface.corners,
                                                      surface.triangles,
                                                      IndexMask(em.looptris.index_range()));
  return surface.tree.tree && surface.tree.nearest_callback;
}

static bool slide_freeze_normals(AxisMeldSlideSurface &surface, BMesh *bm, const Object &ob)
{
  float matrix[3][3];
  copy_m3_m4(matrix, ob.object_to_world().ptr());
  if (!surface.tree.raycast_callback || !invert_m3(matrix)) {
    return false;
  }
  transpose_m3(matrix);
  surface.normals.reserve(bm->totvertsel);
  BMIter iter;
  BMVert *vert;
  BM_ITER_MESH (vert, &iter, bm, BM_VERTS_OF_MESH) {
    if (!BM_elem_flag_test(vert, BM_ELEM_SELECT)) {
      continue;
    }
    float3 normal;
    if (!BM_vert_calc_normal(vert, normal)) {
      return false;
    }
    mul_m3_v3(matrix, normal);
    const float length = normalize_v3(normal);
    if (!std::isfinite(length) || length <= 0.0f || !is_finite_v3(normal)) {
      return false;
    }
    /* Mesh TransData.loc aliases vert->co. Its axis matrix can be an island orientation. */
    surface.normals.add_new(reinterpret_cast<uintptr_t>(&vert->co[0]), normal);
  }
  return !surface.normals.is_empty();
}

AxisMeldSlideSurface *axismeld_surface_begin(bContext *C, wmOperator *op)
{
  const View3D *view = CTX_wm_view3d(C);
  Scene *scene = CTX_data_scene(C);
  if (!view || !scene || !(view->runtime.flag & V3D_RUNTIME_AXIS_MOVE_SURFACE_SLIDE) ||
      !move_slide_enabled(C) || axis_selected_poll(C) || view->localvd ||
      ED_view3d_axismeld_live_target(C) || ED_screen_animation_playing(CTX_wm_manager(C)) ||
      !U.undosteps || (scene->toolsettings->proportional_edit & PROP_EDIT_USE) ||
      (scene->toolsettings->automerge & AUTO_MERGE) || !move_slide_operator(C))
  {
    return nullptr;
  }
  Object *ob = CTX_data_edit_object(C);
  if (!ob || ob != CTX_data_active_object(C) || !ob->data || ob->data->us != 1 ||
      ob->parent || ob->adt || ob->rigidbody_object || ob->rigidbody_constraint ||
      !ob->modifiers.is_empty() || !ob->constraints.is_empty() ||
      ID_IS_OVERRIDE_LIBRARY(ob) || ID_IS_OVERRIDE_LIBRARY(ob->data))
  {
    return nullptr;
  }
  const Mesh *mesh = id_cast<Mesh *>(ob->data);
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  const float det = determinant_m4(ob->object_to_world().ptr());
  if (!std::isfinite(det) || det == 0.0f || mesh->key || mesh->adt || mesh->symmetry ||
      !bm->totface || !slide_one_shell(bm))
  {
    return nullptr;
  }
  BMEditMesh *em = BKE_editmesh_from_object(ob);
  BKE_editmesh_looptris_calc(em, bm);
  if (em->looptris.is_empty() || em->looptris.size() > INT_MAX / 3) {
    return nullptr;
  }
  auto *surface = MEM_new<AxisMeldSlideSurface>(__func__, int(em->looptris.size()));
  surface->object_uid = ob->id.session_uid;
  surface->mesh_uid = mesh->id.session_uid;
  surface->steps = std::max(1, int(scene->toolsettings->snap_face_nearest_steps));
  if (!slide_build_tree(*surface, *em, *ob)) {
    MEM_delete(surface);
    return nullptr;
  }
  if ((view->runtime.flag & V3D_RUNTIME_AXIS_SLIDE_ALONG_NORMALS) &&
      !slide_freeze_normals(*surface, bm, *ob))
  {
    BKE_report(op->reports,
               RPT_WARNING,
               BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ?
                   "无法沿原顶点法线投射，请检查退化法线或切回最近点" :
                   "Cannot project along original vertex normals. Check normals or use Closest Point");
    MEM_delete(surface);
    return nullptr;
  }
  if (!WM_operator_completion_callback_set(
          op, [](bContext *, void *, bool) {}, surface, [](void *data) {
            MEM_delete(static_cast<AxisMeldSlideSurface *>(data));
          }))
  {
    MEM_delete(surface);
    return nullptr;
  }
  return surface;
}

/* Use Shrinkwrap's zero-radius, unculled ray query directly on the frozen world-space tree. */
static bool slide_project_normal(AxisMeldSlideSurface &surface,
                                 const TransDataContainer &tc,
                                 TransData &td,
                                 const float3 &target)
{
  const float3 *normal = surface.normals.lookup_ptr(reinterpret_cast<uintptr_t>(td.loc));
  if (!normal || !is_finite_v3(target)) {
    return false;
  }
  auto &tree = surface.tree;
  BVHTreeRayHit best{};
  best.index = -1;
  best.dist = FLT_MAX;
  for (const float3 &direction : {*normal, -*normal}) {
    BVHTreeRayHit hit{};
    hit.index = -1;
    hit.dist = best.dist;
    BLI_bvhtree_ray_cast(tree.tree, target, direction, 0.0f, &hit, tree.raycast_callback, &tree);
    if (hit.index != -1 && hit.dist < best.dist) {
      best = hit;
      if (best.dist == 0.0f) {
        break;
      }
    }
  }
  if (best.index == -1) {
    /* Crossing an open boundary must never leave the raw translation in the mesh. */
    copy_v3_v3(td.loc, td.iloc);
    return true;
  }
  const float3 local = math::transform_point(float4x4(tc.imat), float3(best.co));
  if (!is_finite_v3(local)) {
    return false;
  }
  copy_v3_v3(td.loc, local);
  return true;
}

/* Match nearest_world_tree's Face Nearest substeps on the frozen, single target. */
static bool surface_slide_project_point(AxisMeldSlideSurface &surface,
                                        const TransDataContainer &tc,
                                        TransData &td)
{
  if (!td.loc || !is_finite_v3(td.loc)) {
    return false;
  }
  if (equals_v3v3(td.iloc, td.loc)) {
    return true;
  }
  const float3 target = math::transform_point(float4x4(tc.mat), float3(td.loc));
  if (!surface.normals.is_empty()) {
    return slide_project_normal(surface, tc, td, target);
  }
  float3 point = math::transform_point(float4x4(tc.mat), float3(td.iloc));
  const float3 delta = (target - point) / float(surface.steps);
  auto &tree = surface.tree;
  for (int step = 0; step < surface.steps; step++) {
    point += delta;
    BVHTreeNearest nearest{};
    nearest.index = -1;
    nearest.dist_sq = FLT_MAX;
    if (!is_finite_v3(point) ||
        BLI_bvhtree_find_nearest(tree.tree, point, &nearest, tree.nearest_callback, &tree) < 0)
    {
      return false;
    }
    point = float3(nearest.co);
  }
  const float3 local = math::transform_point(float4x4(tc.imat), point);
  if (!is_finite_v3(local)) {
    return false;
  }
  copy_v3_v3(td.loc, local);
  return true;
}

bool axismeld_surface_project(TransInfo *t)
{
  AxisMeldSlideSurface &surface = *t->axismeld_snap.surface;
  if (t->mode != TFM_TRANSLATION || t->data_container_len != 1 ||
      (t->flag & (T_PROP_EDIT | T_AUTOMERGE | T_AUTOSPLIT)))
  {
    return false;
  }
  const TransDataContainer &tc = t->data_container[0];
  if (!tc.obedit || tc.obedit->id.session_uid != surface.object_uid || !tc.obedit->data ||
      tc.obedit->data->session_uid != surface.mesh_uid || !tc.use_local_mat || tc.use_mirror_axis_any)
  {
    return false;
  }
  for (int i = 0; i < tc.data_len; i++) {
    TransData &td = tc.data[i];
    if ((td.flag & TD_SKIP) || !(td.flag & TD_SELECTED) || td.protectflag ||
        !surface_slide_project_point(surface, tc, td))
    {
      return false;
    }
  }
  return true;
}

static wmOperatorStatus axis_drag_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  if (axis_selected_poll(C)) {
    return axismeld_gizmo_drag_axis(C, event) ? OPERATOR_FINISHED : OPERATOR_PASS_THROUGH;
  }
  if (event->type != MIDDLEMOUSE || event->val != KM_PRESS || event->modifier ||
      event->keymodifier || !move_slide_enabled(C) || ED_view3d_axismeld_live_target(C))
  {
    return OPERATOR_PASS_THROUGH;
  }

  /* Once a slide is requested, never turn an invalid selection into free translation. */
  const bool surface = CTX_wm_view3d(C)->runtime.flag & V3D_RUNTIME_AXIS_MOVE_SURFACE_SLIDE;
  const char *id = surface ? "AXISMELD_OT_move_surface_slide" : move_slide_operator(C);
  if (!id) {
    const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
    BKE_report(op->reports,
               RPT_WARNING,
               zh ? "请退出面独显，在单个无隐藏几何的编辑网格中选择相连的点或可滑移的边" :
                    "Select connected vertices or slideable edges on one fully visible edit mesh");
    return OPERATOR_CANCELLED;
  }
  PointerRNA props = WM_operator_properties_create(id);
  RNA_boolean_set(&props, "release_confirm", true);
  if (!surface) {
    RNA_boolean_set(&props, "use_clamp", true);
  }
  const wmOperatorStatus result = WM_operator_name_call(
      C, id, wm::OpCallContext::InvokeDefault, &props, event);
  WM_operator_properties_free(&props);
  return (result & (OPERATOR_RUNNING_MODAL | OPERATOR_FINISHED)) ? OPERATOR_FINISHED :
                                                                  OPERATOR_CANCELLED;
}

static void AXISMELD_OT_axis_select(wmOperatorType *ot)
{
  ot->name = "Select Transform Axis";
  ot->idname = "AXISMELD_OT_axis_select";
  ot->description = "Keep the clicked transform axis for subsequent middle-mouse drags";
  ot->poll = axis_select_poll;
  ot->invoke = axis_select_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

static void AXISMELD_OT_axis_clear(wmOperatorType *ot)
{
  ot->name = "Clear Transform Axis";
  ot->idname = "AXISMELD_OT_axis_clear";
  ot->description = "Clear the persistent transform axis without changing geometry";
  ot->poll = axis_selected_poll;
  ot->invoke = axis_clear_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

static void AXISMELD_OT_axis_drag(wmOperatorType *ot)
{
  ot->name = "Drag Selected Transform Axis";
  ot->idname = "AXISMELD_OT_axis_drag";
  ot->description = "Use the selected transform axis from anywhere in this viewport";
  ot->poll = axis_drag_poll;
  ot->invoke = axis_drag_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

/* A momentary tool override, not a modal owner. W/E/R already have native middle-drag
 * keymaps. Only Q needs an explicit temporary Move binding. */
static bool tweak_poll(bContext *C)
{
  const ScrArea *area = CTX_wm_area(C);
  if (!STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || G.moving || !CTX_wm_window(C) ||
      !area || area->spacetype != SPACE_VIEW3D || !area->runtime.tool || !CTX_wm_region_view3d(C))
  {
    return false;
  }
  const Object *object = CTX_data_active_object(C);
  return object && object->type == OB_MESH && (object->base_flag & BASE_SELECTED) &&
         ELEM(object->mode, OB_MODE_OBJECT, OB_MODE_EDIT) &&
         BKE_id_is_editable(CTX_data_main(C), &object->id) &&
         BKE_id_is_editable(CTX_data_main(C), static_cast<const ID *>(object->data));
}

static bool tweak_select_tool(bContext *C)
{
  const char *tool = CTX_wm_area(C)->runtime.tool->idname;
  return STR_ELEM(tool, "builtin.select", "builtin.select_box", "builtin.select_circle",
                  "builtin.select_lasso");
}

static wmOperatorStatus tweak_hold_invoke(bContext *C, wmOperator *, const wmEvent *event)
{
  if (event->type != EVT_ACCENTGRAVEKEY || event->val != KM_PRESS || event->modifier ||
      (!tweak_select_tool(C) && !STR_ELEM(CTX_wm_area(C)->runtime.tool->idname,
                                          "builtin.move", "builtin.rotate", "builtin.scale")))
  {
    return OPERATOR_PASS_THROUGH;
  }
  wmWindow *win = CTX_wm_window(C);
  if (win->runtime->axismeld_tweak_held) {
    return OPERATOR_FINISHED;
  }
  if (event->flag & WM_EVENT_IS_REPEAT) {
    return OPERATOR_PASS_THROUGH;
  }
  Object *active = CTX_data_active_object(C);
  if (active->mode == OB_MODE_EDIT) {
    Base *hit = ED_view3d_give_base_under_cursor(C, event->mval);
    if (hit && hit->object != active) {
      return OPERATOR_PASS_THROUGH;
    }
  }
  win->runtime->axismeld_tweak_held = true;
  WM_event_add_notifier(C, NC_SPACE | ND_SPACE_VIEW3D, nullptr);
  return OPERATOR_FINISHED;
}

static wmOperatorStatus tweak_move_invoke(bContext *C, wmOperator *, const wmEvent *event)
{
  if (event->type != MIDDLEMOUSE || event->val != KM_CLICK_DRAG || event->modifier ||
      !CTX_wm_window(C)->runtime->axismeld_tweak_held || !tweak_select_tool(C))
  {
    return OPERATOR_PASS_THROUGH;
  }
  PointerRNA props = WM_operator_properties_create("TRANSFORM_OT_translate");
  RNA_boolean_set(&props, "release_confirm", true);
  const wmOperatorStatus result = WM_operator_name_call(
      C, "TRANSFORM_OT_translate", wm::OpCallContext::InvokeDefault, &props, event);
  WM_operator_properties_free(&props);
  return (result & (OPERATOR_RUNNING_MODAL | OPERATOR_FINISHED)) ? OPERATOR_FINISHED :
                                                                  OPERATOR_PASS_THROUGH;
}

static void AXISMELD_OT_tweak_hold(wmOperatorType *ot)
{
  ot->name = "Hold Tweak Mode";
  ot->idname = "AXISMELD_OT_tweak_hold";
  ot->description = "Use middle-drag without handles while holding the backtick key";
  ot->poll = tweak_poll;
  ot->invoke = tweak_hold_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

static void AXISMELD_OT_tweak_move(wmOperatorType *ot)
{
  ot->name = "Temporarily Move Selection";
  ot->idname = "AXISMELD_OT_tweak_move";
  ot->description = "Move the current selection without switching away from Select";
  ot->poll = tweak_poll;
  ot->invoke = tweak_move_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

void axismeld_transform_operatortypes()
{
  WM_operatortype_append(AXISMELD_OT_tweak_hold);
  WM_operatortype_append(AXISMELD_OT_tweak_move);
  WM_operatortype_append(AXISMELD_OT_axis_select);
  WM_operatortype_append(AXISMELD_OT_axis_clear);
  WM_operatortype_append(AXISMELD_OT_axis_drag);
}

}  // namespace blender::ed::transform

namespace blender {
int ED_transform_axismeld_pivot_axis(const bContext *C, const bool middle_mouse)
{
  return middle_mouse ? ed::transform::axismeld_gizmo_selected_axis(C) :
                        ed::transform::axismeld_gizmo_highlight_axis(C);
}
}  // namespace blender
