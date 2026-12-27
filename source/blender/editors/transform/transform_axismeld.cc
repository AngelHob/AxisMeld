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
#include "BKE_curve.hh"
#include "BKE_editmesh.hh"
#include "BKE_global.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_report.hh"
#include "BKE_wm_runtime.hh"
#include "BLI_array.hh"
#include "BLI_index_mask.hh"
#include "BLI_listbase_iterator.hh"
#include "BLI_map.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_matrix.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"
#include "BLI_utildefines.hh"
#include "BLI_vector.hh"
#include "BLT_lang.hh"
#include "BLT_translation.hh"
#include "DNA_curve_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_userdef_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"
#include "DNA_workspace_types.h"
#include "ED_axismeld_isolate.hh"
#include "ED_axismeld_live.hh"
#include "ED_screen.hh"
#include "ED_transform.hh"
#include "ED_view3d.hh"
#include "RNA_access.hh"
#include "UI_axismeld_dock.hh"
#include "WM_api.hh"
#include "WM_keymap.hh"
#include "WM_types.hh"
#include "transform.hh"
#include "transform_gizmo.hh"

namespace blender::ed::transform {

static bool axis_select_poll(bContext *C)
{
  return axismeld_gizmo_highlight_axis(C, true) != -1;
}

static bool axis_selected_poll(bContext *C)
{
  return axismeld_gizmo_selected_axis(C, true) != -1;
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

static bool slide_tool_active(bContext *C)
{
  const wmWindowManager *wm = CTX_wm_manager(C);
  if (!wm || !CTX_wm_view3d(C) || !tweak_poll(C) ||
      CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH || !screen_maya_layout(CTX_wm_window(C)) ||
      wm->runtime->axismeld_tweak || CTX_wm_window(C)->runtime->axismeld_tweak_held)
  {
    return false;
  }
  const char *tool = CTX_wm_area(C)->runtime.tool->idname;
  return STREQ(tool, "builtin.move") || STREQ(tool, "builtin.rotate") ||
         STREQ(tool, "builtin.scale");
}

static int slide_tool_mode(bContext *C)
{
  const char *tool = CTX_wm_area(C)->runtime.tool->idname;
  return STREQ(tool, "builtin.rotate") ? TFM_ROTATION :
         STREQ(tool, "builtin.scale")  ? TFM_RESIZE :
                                         TFM_TRANSLATION;
}

static bool move_slide_enabled(bContext *C)
{
  const View3D *view = CTX_wm_view3d(C);
  return view && (view->runtime.flag & (V3D_RUNTIME_AXIS_MOVE_EDGE_SLIDE |
                                        V3D_RUNTIME_AXIS_MOVE_SURFACE_SLIDE)) &&
         slide_tool_active(C);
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

/* World-space, immutable triangles or adjacent edge endpoints. No BMesh pointer or editable element index survives
 * initialization. The BVH callbacks reference only the arrays owned by this gesture. */
struct AxisMeldSlideSurface {
  Array<float3> positions;
  Array<int> corners;
  Array<int3> triangles;
  bke::BVHTreeFromMesh tree;
  /* Empty in closest-point mode. Identity keys are never converted back to pointers. */
  Map<uintptr_t, float3> normals;
  /* Only rotate/scale along edges. The endpoints are values, not live mesh references. */
  Map<uintptr_t, IndexRange> rail_ranges;
  Vector<float3> rail_ends;
  int mode;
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

static bool slide_freeze_edges(AxisMeldSlideSurface &surface, BMesh *bm, const Object &ob)
{
  surface.rail_ranges.reserve(bm->totvertsel);
  surface.rail_ends.reserve(bm->totvertsel);
  BMIter verts;
  BMVert *vert;
  BM_ITER_MESH (vert, &verts, bm, BM_VERTS_OF_MESH) {
    if (!BM_elem_flag_test(vert, BM_ELEM_SELECT)) {
      continue;
    }
    const float3 origin = math::transform_point(ob.object_to_world(), float3(vert->co));
    if (!is_finite_v3(origin)) {
      return false;
    }
    const int64_t start = surface.rail_ends.size();
    BMIter edges;
    BMEdge *edge;
    BM_ITER_ELEM (edge, &edges, vert, BM_EDGES_OF_VERT) {
      const BMVert *other = BM_edge_other_vert(edge, vert);
      if (BM_elem_flag_test(other, BM_ELEM_SELECT)) {
        continue;
      }
      const float3 end = math::transform_point(ob.object_to_world(), float3(other->co));
      const float length_sq = len_squared_v3v3(origin, end);
      if (!is_finite_v3(end) || !std::isfinite(length_sq)) {
        return false;
      }
      if (length_sq > 0.0f) {
        surface.rail_ends.append(end);
      }
    }
    if (surface.rail_ends.size() == start) {
      return false;
    }
    surface.rail_ranges.add_new(reinterpret_cast<uintptr_t>(&vert->co[0]),
                                IndexRange(start, surface.rail_ends.size() - start));
  }
  return !surface.rail_ranges.is_empty();
}

int axismeld_slide_mode(bContext *C, const bool temporary_edge)
{
  if (!(temporary_edge ? slide_tool_active(C) : move_slide_enabled(C)) ||
      ED_view3d_axismeld_live_target(C) || ED_view3d_axismeld_live_move_count(C))
  {
    return -1;
  }
  return slide_tool_mode(C);
}

AxisMeldSlideSurface *axismeld_surface_begin(bContext *C,
                                              wmOperator *op,
                                              const bool temporary_edge,
                                              const int mode)
{
  const View3D *view = CTX_wm_view3d(C);
  Scene *scene = CTX_data_scene(C);
  if (!view || !scene || view->localvd ||
      ED_view3d_axismeld_live_target(C) || ED_view3d_axismeld_live_move_count(C) ||
      ED_screen_animation_playing(CTX_wm_manager(C)) ||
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
  const bool edges = temporary_edge || !(view->runtime.flag & V3D_RUNTIME_AXIS_MOVE_SURFACE_SLIDE);
  BMEditMesh *em = BKE_editmesh_from_object(ob);
  if (!edges) {
    BKE_editmesh_looptris_calc(em, bm);
    if (em->looptris.is_empty() || em->looptris.size() > INT_MAX / 3) {
      return nullptr;
    }
  }
  auto *surface = MEM_new<AxisMeldSlideSurface>(__func__, edges ? 0 : int(em->looptris.size()));
  surface->object_uid = ob->id.session_uid;
  surface->mesh_uid = mesh->id.session_uid;
  surface->mode = mode;
  surface->steps = std::max(1, int(scene->toolsettings->snap_face_nearest_steps));
  if (edges ? !slide_freeze_edges(*surface, bm, *ob) : !slide_build_tree(*surface, *em, *ob)) {
    if (edges && !temporary_edge) {
      BKE_report(op->reports,
                 RPT_WARNING,
                 BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ?
                     "每个选中点都需要一条通往未选邻点的非零长度边" :
                     "Each selected vertex needs a nonzero edge to an unselected neighbor");
    }
    MEM_delete(surface);
    return nullptr;
  }
  if (!edges && (view->runtime.flag & V3D_RUNTIME_AXIS_SLIDE_ALONG_NORMALS) &&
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
static bool slide_project_edge(const AxisMeldSlideSurface &surface,
                               const TransDataContainer &tc,
                               TransData &td,
                               const float3 &target)
{
  const IndexRange *range = surface.rail_ranges.lookup_ptr(reinterpret_cast<uintptr_t>(td.loc));
  if (!range || !is_finite_v3(target)) {
    return false;
  }
  const float3 start = math::transform_point(float4x4(tc.mat), float3(td.iloc));
  float3 point = start;
  float best = FLT_MAX;
  for (const float3 &end : surface.rail_ends.as_span().slice(*range)) {
    float3 candidate;
    closest_to_line_segment_v3(candidate, target, start, end);
    const float distance_sq = len_squared_v3v3(candidate, target);
    if (!std::isfinite(distance_sq)) {
      return false;
    }
    if (distance_sq < best) {
      best = distance_sq;
      point = candidate;
    }
  }
  const float3 local = math::transform_point(float4x4(tc.imat), point);
  if (!is_finite_v3(local)) {
    return false;
  }
  copy_v3_v3(td.loc, local);
  return true;
}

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
  if (!surface.rail_ranges.is_empty()) {
    return slide_project_edge(surface, tc, td, target);
  }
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
  if (t->mode != surface.mode || t->data_container_len != 1 ||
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
  const bool temporary_edge = STREQ(op->type->idname, "TRANSFORM_OT_axismeld_edge_drag");
  const bool snap_held = !temporary_edge &&
                         ELEM(event->keymodifier, EVT_XKEY, EVT_CKEY, EVT_VKEY);
  if (event->type != MIDDLEMOUSE || event->val != KM_PRESS ||
      (event->keymodifier && !snap_held) ||
      (temporary_edge ? event->modifier != (KM_CTRL | KM_SHIFT) : bool(event->modifier)))
  {
    return OPERATOR_PASS_THROUGH;
  }
  const bool held_axis = axis_selected_poll(C);
  if (snap_held && !held_axis) {
    return OPERATOR_PASS_THROUGH;
  }
  const int mode = axismeld_slide_mode(C, temporary_edge);
  if (mode < 0) {
    if (!temporary_edge && held_axis && axismeld_gizmo_drag_axis(C, event)) {
      return OPERATOR_FINISHED;
    }
    return OPERATOR_PASS_THROUGH;
  }

  const bool surface = !temporary_edge &&
                       (CTX_wm_view3d(C)->runtime.flag & V3D_RUNTIME_AXIS_MOVE_SURFACE_SLIDE);
  /* Native vertex/edge slide does not accept an explicit transform axis. */
  const bool projected = surface || held_axis || mode != TFM_TRANSLATION;
  const char *id = projected ? "TRANSFORM_OT_axismeld_move_surface_slide" : move_slide_operator(C);
  if (!id) {
    if (temporary_edge) {
      return OPERATOR_PASS_THROUGH;
    }
    const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
    BKE_report(op->reports,
               RPT_WARNING,
               zh ? "请退出面独显，在单个无隐藏几何的编辑网格中选择相连的点或可滑移的边" :
                    "Select connected vertices or slideable edges on one fully visible edit mesh");
    return OPERATOR_CANCELLED;
  }
  PointerRNA props = WM_operator_properties_create(id);
  RNA_boolean_set(&props, "release_confirm", true);
  wmEvent start_event = *event;
  if (!projected) {
    RNA_boolean_set(&props, "use_clamp", true);
    start_event.modifier = wmEventModifierFlag(0);
  }
  const wmOperatorStatus result = WM_operator_name_call(
      C, id, wm::OpCallContext::InvokeDefault, &props, &start_event);
  WM_operator_properties_free(&props);
  if (temporary_edge && (result & OPERATOR_PASS_THROUGH)) {
    return OPERATOR_PASS_THROUGH;
  }
  return (result & (OPERATOR_RUNNING_MODAL | OPERATOR_FINISHED)) ? OPERATOR_FINISHED :
                                                                  OPERATOR_CANCELLED;
}

static void TRANSFORM_OT_axismeld_axis_select(wmOperatorType *ot)
{
  ot->name = "Select Transform Axis";
  ot->idname = "TRANSFORM_OT_axismeld_axis_select";
  ot->description = "Keep the clicked transform axis for subsequent middle-mouse drags";
  ot->poll = axis_select_poll;
  ot->invoke = axis_select_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

static void TRANSFORM_OT_axismeld_axis_clear(wmOperatorType *ot)
{
  ot->name = "Clear Transform Axis";
  ot->idname = "TRANSFORM_OT_axismeld_axis_clear";
  ot->description = "Clear the persistent transform axis without changing geometry";
  ot->poll = axis_selected_poll;
  ot->invoke = axis_clear_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

static void TRANSFORM_OT_axismeld_edge_drag(wmOperatorType *ot)
{
  ot->name = "Temporary Edge Slide";
  ot->idname = "TRANSFORM_OT_axismeld_edge_drag";
  ot->description = "Constrain a single Move, Rotate or Scale middle drag to neighboring edges";
  ot->poll = slide_tool_active;
  ot->invoke = axis_drag_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

static void TRANSFORM_OT_axismeld_axis_drag(wmOperatorType *ot)
{
  ot->name = "Drag Selected Transform Axis";
  ot->idname = "TRANSFORM_OT_axismeld_axis_drag";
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
  if (event->type != MIDDLEMOUSE || event->val != KM_PRESS_DRAG || event->modifier ||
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

static void TRANSFORM_OT_axismeld_tweak_hold(wmOperatorType *ot)
{
  ot->name = "Hold Tweak Mode";
  ot->idname = "TRANSFORM_OT_axismeld_tweak_hold";
  ot->description = "Use middle-drag without handles while holding the backtick key";
  ot->poll = tweak_poll;
  ot->invoke = tweak_hold_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

static void TRANSFORM_OT_axismeld_tweak_move(wmOperatorType *ot)
{
  ot->name = "Temporarily Move Selection";
  ot->idname = "TRANSFORM_OT_axismeld_tweak_move";
  ot->description = "Move the current selection without switching away from Select";
  ot->poll = tweak_poll;
  ot->invoke = tweak_move_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

static const Curve *hull_hold_curve(bContext *C)
{
  const wmWindow *win = CTX_wm_window(C);
  const Object *ob = CTX_data_edit_object(C);
  if (!win || !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || !screen_maya_layout(win) ||
      !CTX_wm_view3d(C) || !CTX_wm_region_view3d(C) || !ob || ob != CTX_data_active_object(C) ||
      ob->type != OB_CURVES_LEGACY || !ob->data || !(ob->mode & OB_MODE_EDIT))
  {
    return nullptr;
  }
  const Curve *cu = id_cast<const Curve *>(ob->data);
  const ListBaseT<Nurb> *splines = cu->editnurb ? BKE_curve_editNurbs_get_for_read(cu) : nullptr;
  const Nurb *nu = splines && splines->is_single() ? splines->first() : nullptr;
  if (!nu || nu->type != CU_NURBS || !nu->bp || nu->hide || nu->pntsv != 1 || nu->pntsu < 2 ||
      (nu->flagu & CU_NURB_CYCLIC) || CTX_data_collection_get(C, "objects_in_mode").size() != 1)
  {
    return nullptr;
  }
  return cu;
}

bool axismeld_hull_length_held(bContext *C)
{
  wmWindow *win = CTX_wm_window(C);
  if (!win || !win->runtime->axismeld_hull_hold.region) {
    return false;
  }
  auto &hold = win->runtime->axismeld_hull_hold;
  const Curve *cu = hull_hold_curve(C);
  if (!cu || hold.region != CTX_wm_region(C) || hold.view != CTX_wm_view3d(C) ||
      hold.edit != cu->editnurb || hold.object_uid != CTX_data_edit_object(C)->id.session_uid ||
      hold.curve_uid != cu->id.session_uid)
  {
    hold = {};
    return false;
  }
  return true;
}

/* The Curve map runs before some viewport maps. Yield to live user and add-on bindings,
 * including release and click actions that need an unconsumed press. */
static bool hull_hold_conflict(bContext *C)
{
  wmWindowManager *wm = CTX_wm_manager(C);
  if (!wm->runtime->userconf) {
    return true;
  }
  auto conflicts = [&](const char *name) {
    wmKeyMap *km = WM_keymap_find_all_spaceid_or_empty(wm, name, SPACE_VIEW3D, RGN_TYPE_WINDOW);
    if (km && WM_keymap_poll(C, km)) {
      for (const wmKeyMapItem &key : km->items) {
        if (key.flag & KMI_INACTIVE) {
          continue;
        }
        if (key.keymodifier == EVT_LKEY) {
          return true;
        }
        if (key.type == EVT_LKEY && !key.keymodifier &&
            key.shift != KM_MOD_HELD && key.ctrl != KM_MOD_HELD && key.alt != KM_MOD_HELD &&
            key.oskey != KM_MOD_HELD && key.hyper != KM_MOD_HELD &&
            !STREQ(key.idname, "TRANSFORM_OT_axismeld_hold_hull_length"))
        {
          return true;
        }
      }
    }
    return false;
  };
  for (const char *name : {"Curve", "Object Non-modal", "3D View", "3D View Generic",
                           "AxisMeld Hotbox", "Frames", "Screen", "Window"})
  {
    if (conflicts(name)) {
      return true;
    }
  }
  const bToolRef *tool = CTX_wm_area(C)->runtime.tool;
  return tool && tool->runtime &&
         ((tool->runtime->keymap[0] && conflicts(tool->runtime->keymap)) ||
          (tool->runtime->keymap_fallback[0] && conflicts(tool->runtime->keymap_fallback)));
}

static wmOperatorStatus hull_hold_invoke(bContext *C, wmOperator *, const wmEvent *event)
{
  wmWindow *win = CTX_wm_window(C);
  if (!win || !event || event->type != EVT_LKEY || event->val != KM_PRESS || event->modifier ||
      event->keymodifier || (event->flag & WM_EVENT_IS_REPEAT) || G.moving ||
      !CTX_wm_area(C) || !CTX_wm_manager(C)->runtime->drags.is_empty() ||
      ED_area_find_region_xy_visual(CTX_wm_area(C), RGN_TYPE_ANY, event->xy) != CTX_wm_region(C))
  {
    return OPERATOR_PASS_THROUGH;
  }
  const Curve *cu = hull_hold_curve(C);
  if (!cu || hull_hold_conflict(C)) {
    return OPERATOR_PASS_THROUGH;
  }
  win->runtime->axismeld_hull_hold = {CTX_wm_region(C),
                                      CTX_wm_view3d(C),
                                      cu->editnurb,
                                      CTX_data_edit_object(C)->id.session_uid,
                                      cu->id.session_uid};
  return OPERATOR_FINISHED;
}

static void TRANSFORM_OT_axismeld_hold_hull_length(wmOperatorType *ot)
{
  ot->name = "Hold Curve Hull Length";
  ot->idname = "TRANSFORM_OT_axismeld_hold_hull_length";
  ot->description = "Keep the control polygon length for transforms started while holding L";
  ot->invoke = hull_hold_invoke;
  ot->flag = OPTYPE_INTERNAL;
}

void axismeld_transform_operatortypes()
{
  WM_operatortype_append(TRANSFORM_OT_axismeld_hold_hull_length);
  WM_operatortype_append(TRANSFORM_OT_axismeld_tweak_hold);
  WM_operatortype_append(TRANSFORM_OT_axismeld_tweak_move);
  WM_operatortype_append(TRANSFORM_OT_axismeld_axis_select);
  WM_operatortype_append(TRANSFORM_OT_axismeld_axis_clear);
  WM_operatortype_append(TRANSFORM_OT_axismeld_axis_drag);
  WM_operatortype_append(TRANSFORM_OT_axismeld_edge_drag);
}

}  // namespace blender::ed::transform

namespace blender {
int ED_transform_axismeld_pivot_axis(const bContext *C, const bool middle_mouse)
{
  return middle_mouse ? ed::transform::axismeld_gizmo_selected_axis(C) :
                        ed::transform::axismeld_gizmo_highlight_axis(C);
}
}  // namespace blender
