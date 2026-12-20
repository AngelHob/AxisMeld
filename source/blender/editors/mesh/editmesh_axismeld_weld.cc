/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include "MEM_guardedalloc.h"

#include "DNA_layer_types.h"
#include "DNA_mesh_types.h"
#include "DNA_modifier_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"

#include "BLI_listbase_iterator.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_math_vector_types.hh"
#include "BLI_rect.hh"
#include "BLI_set.hh"
#include "BLI_vector.hh"

#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_layer.hh"
#include "BKE_library.hh"
#include "BKE_mesh_types.hh"
#include "BKE_screen.hh"
#include "BKE_report.hh"

#include "ED_mesh.hh"
#include "ED_screen.hh"
#include "ED_space_api.hh"
#include "ED_view3d.hh"

#include "GPU_state.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "WM_api.hh"
#include "WM_event_types.hh"
#include "WM_tool_handoff.hh"
#include "WM_types.hh"

#include "bmesh.hh"

#include "editmesh_axismeld_weld_path.hh"
#include "editmesh_axismeld_weld_preview.hh"
#include "editmesh_axismeld_weld_uv.hh"
#include "mesh_intern.hh"

namespace blender {
namespace {

struct WeldVertexSource {
  int index;
  float3 co;
};

struct WeldDrag {
  Vector<AxisMeldWeldLine> lines;
  bool show_center = false;
  Vector<WeldVertexSource> vertex_group;
  uint64_t vertex_stamp = 0;
  float vertex_world[4][4], vertex_projection[4][4];
  unsigned int object_uid, mesh_uid;
  const ARegion *region;
  const BMesh *bm;
  int verts, edges, faces, source_index;
  bool edge_mode;
  float source_co[3], end_co[3];
  ARegionType *region_type = nullptr;
  void *draw_handle = nullptr;
  EditMesh_PreSelElem *outline = nullptr;
  bool hit = false;
  float world[4][4], projection[4][4];
};

static bool weld_poll(bContext *C)
{
  if (!ED_operator_editmesh_region_view3d(C)) {
    return false;
  }
  const View3D *view = CTX_wm_view3d(C);
  Object *ob = CTX_data_edit_object(C);
  const Mesh *mesh = id_cast<Mesh *>(ob->data);
  return view && !view->localvd && !XRAY_FLAG_ENABLED(view) && !mesh->key &&
         mesh->id.us == 1 && ID_IS_EDITABLE(ob) && ID_IS_EDITABLE(mesh) &&
         !ID_IS_OVERRIDE_LIBRARY(ob) && !ID_IS_OVERRIDE_LIBRARY(mesh) &&
         ELEM(BKE_editmesh_from_object(ob)->selectmode, SCE_SELECT_VERTEX, SCE_SELECT_EDGE);
}

static bool weld_single_object(const ViewContext &vc)
{
  if (!vc.obedit || vc.obedit != vc.obact || !vc.em) {
    return false;
  }
  const auto bases = BKE_view_layer_array_from_bases_in_edit_mode(
      *vc.bmain, vc.scene, vc.view_layer, vc.v3d);
  return bases.size() == 1 && bases[0]->object == vc.obedit;
}

static bool weld_visible(BMVert *v)
{
  if (!v || BM_elem_flag_test(v, BM_ELEM_HIDDEN)) {
    return false;
  }
  BMIter iter;
  BMEdge *edge;
  BM_ITER_ELEM (edge, &iter, v, BM_EDGES_OF_VERT) {
    if (BM_elem_flag_test(edge, BM_ELEM_HIDDEN)) {
      return false;
    }
  }
  BMFace *face;
  BM_ITER_ELEM (face, &iter, v, BM_FACES_OF_VERT) {
    if (BM_elem_flag_test(face, BM_ELEM_HIDDEN)) {
      return false;
    }
  }
  return true;
}

static BMVert *weld_pick(ViewContext &vc, const wmOperator *op, const int x, const int y)
{
  vc.mval[0] = x;
  vc.mval[1] = y;
  float distance = ED_view3d_select_dist_px() * RNA_float_get(op->ptr, "pick_radius_scale");
  BMVert *v = EDBM_vert_find_nearest(&vc, &distance);
  return weld_visible(v) ? v : nullptr;
}

static bool weld_boundary(BMEdge *edge)
{
  return edge && BM_edge_is_boundary(edge) && !BM_elem_flag_test(edge, BM_ELEM_HIDDEN) &&
         weld_visible(edge->v1) && weld_visible(edge->v2) && BM_vert_is_manifold(edge->v1) &&
         BM_vert_is_manifold(edge->v2);
}

static BMEdge *weld_pick_edge(ViewContext &vc, const wmOperator *op, const int x, const int y)
{
  vc.mval[0] = x;
  vc.mval[1] = y;
  float distance = ED_view3d_select_dist_px() * RNA_float_get(op->ptr, "pick_radius_scale");
  BMEdge *edge = EDBM_edge_find_nearest(&vc, &distance);
  return weld_boundary(edge) ? edge : nullptr;
}

static bool weld_preserves_faces(BMVert *a, BMVert *b, const float ca[3], const float cb[3])
{
  const auto moved = [&](BMVert *v) { return v == a ? ca : v == b ? cb : v->co; };
  for (BMVert *v : {a, b}) {
    BMIter iter;
    BMFace *face;
    BM_ITER_ELEM (face, &iter, v, BM_FACES_OF_VERT) {
      float before[3]{}, after[3]{};
      BMLoop *l = BM_FACE_FIRST_LOOP(face);
      do {
        BMVert *v1 = l->v, *v2 = l->next->v;
        if (equals_v3v3(moved(v1), moved(v2))) {
          return false;
        }
        add_newell_cross_v3_v3v3(before, v1->co, v2->co);
        add_newell_cross_v3_v3v3(after, moved(v1), moved(v2));
      } while ((l = l->next) != BM_FACE_FIRST_LOOP(face));
      if (!(dot_v3v3(before, after) > 0.0f)) {
        return false;
      }
    }
  }
  return true;
}

/** Opposite loop directions make the surviving edge contiguous. Do not collapse other edges. */
static bool weld_compatible(BMEdge *source, BMEdge *target, const bool center)
{
  if (!weld_boundary(source) || !weld_boundary(target) || BM_edge_share_vert_check(source, target)) {
    return false;
  }
  BMVert *src[2] = {source->l->v, source->l->next->v};
  BMVert *dst[2] = {target->l->next->v, target->l->v};
  float s[3], t[3];
  sub_v3_v3v3(s, src[1]->co, src[0]->co);
  sub_v3_v3v3(t, dst[1]->co, dst[0]->co);
  if (!(dot_v3v3(s, t) > 0.0f)) {
    return false;
  }
  for (BMVert *a : src) {
    for (BMVert *b : dst) {
      if (BM_edge_exists(a, b) || BM_vert_pair_share_face_check(a, b)) {
        return false;
      }
      BMIter iter;
      BMEdge *edge;
      BM_ITER_ELEM (edge, &iter, a, BM_EDGES_OF_VERT) {
        if (BM_edge_exists(BM_edge_other_vert(edge, a), b)) {
          return false;
        }
      }
    }
  }
  if (!center) {
    return weld_preserves_faces(src[0], src[1], dst[0]->co, dst[1]->co);
  }
  float mid[2][3];
  mid_v3_v3v3(mid[0], src[0]->co, dst[0]->co);
  mid_v3_v3v3(mid[1], src[1]->co, dst[1]->co);
  return weld_preserves_faces(src[0], src[1], mid[0], mid[1]) &&
         weld_preserves_faces(dst[0], dst[1], mid[0], mid[1]);
}

/* All optional UV corrections and the weld itself belong to the same undo step. The UV
 * helper stages its writes, so failure there can free the backup without replacing the mesh. */
template<typename Apply>
static wmOperatorStatus weld_apply(Object *ob,
                                   BMesh *bm,
                                   wmOperator *op,
                                   const Span<AxisMeldWeldMove> moves,
                                   const Apply &apply)
{
  BMBackup backup = EDBM_redo_state_store(bm);
  if (!moves.is_empty() && !axismeld_weld_preserve_uv(bm, moves)) {
    EDBM_redo_state_free(&backup);
    BKE_report(op->reports, RPT_WARNING, "Cannot preserve UVs on this selection. Weld cancelled");
    return OPERATOR_CANCELLED;
  }
  BM_custom_loop_normals_to_vector_layer(bm);
  const bool ok = apply();
  if (ok) {
    BM_custom_loop_normals_from_vector_layer(bm, false);
    EDBM_redo_state_free(&backup);
  }
  else {
    EDBM_redo_state_restore_and_free(&backup, BKE_editmesh_from_object(ob), bm, false);
    BKE_report(op->reports, RPT_WARNING, "Could not weld all components. Mesh restored");
  }
  EDBMUpdate_Params params{};
  params.calc_looptris = true;
  params.calc_normals = true;
  params.is_destructive = true;
  EDBM_update(id_cast<Mesh *>(ob->data), &params);
  return ok ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

static bool weld_pair_plan(BMesh *bm,
                           BMEdge *source,
                           BMEdge *target,
                           const bool center,
                           const bool group,
                           Vector<AxisMeldWeldPair> &pairs)
{
  if (group) {
    return axismeld_weld_path(bm, source, target, center, pairs) && !pairs.is_empty();
  }
  if (!weld_compatible(source, target, center)) {
    return false;
  }
  BMLoop *a = source->l, *b = target->l;
  pairs.append(AxisMeldWeldPair{a->v, b->next->v});
  pairs.append(AxisMeldWeldPair{a->next->v, b->v});
  return true;
}

static wmOperatorStatus weld_edges(BMesh *bm,
                                    wmOperator *op,
                                    Object *ob,
                                    BMEdge *source,
                                    BMEdge *target,
                                    const bool center,
                                    const bool group = false,
                                    const bool preserve_uvs = false)
{
  Vector<AxisMeldWeldPair> pairs;
  if (!weld_pair_plan(bm, source, target, center, group, pairs)) {
    BKE_report(op->reports,
               RPT_WARNING,
               group ? "Choose a continuous source boundary and a matching target path" :
                       "Choose two disjoint, consistently oriented boundary edges");
    return OPERATOR_CANCELLED;
  }
  Vector<AxisMeldWeldMove> moves;
  if (preserve_uvs) {
    for (const AxisMeldWeldPair &pair : pairs) {
      const float3 to = float3(pair.target->co);
      const float3 destination = center ? (float3(pair.source->co) + to) * 0.5f : to;
      moves.append(AxisMeldWeldMove{pair.source, destination});
      if (center) {
        moves.append(AxisMeldWeldMove{pair.target, destination});
      }
    }
  }
  const int expected_verts = bm->totvert - int(pairs.size());
  const int expected_edges = bm->totedge - (group ? bm->totedgesel : 1);
  const int expected_faces = bm->totface;
  return weld_apply(ob, bm, op, moves, [&]() {
    BMOperator weld;
    if (!EDBM_op_init(bm, &weld, op, "weld_verts")) {
      return false;
    }
    BMOpSlot *mapping = BMO_slot_get(weld.slots_in, "targetmap");
    for (const AxisMeldWeldPair &pair : pairs) {
      if (center) {
        BM_data_interp_from_verts(bm, pair.source, pair.target, pair.target, 0.5f);
        mid_v3_v3v3(pair.target->co, pair.source->co, pair.target->co);
      }
      BMO_slot_map_elem_insert(&weld, mapping, pair.source, pair.target);
    }
    BMO_op_exec(bm, &weld);
    const bool clean = !BMO_error_get(bm, nullptr, nullptr, nullptr);
    return EDBM_op_finish(bm, &weld, op, true) && clean && bm->totvert == expected_verts &&
           bm->totedge == expected_edges && bm->totface == expected_faces;
  });
}

static bool merge_borders_poll(bContext *C)
{
  if (!weld_poll(C)) {
    return false;
  }
  Object *ob = CTX_data_edit_object(C);
  return BKE_editmesh_from_object(ob)->selectmode == SCE_SELECT_EDGE &&
         BKE_editmesh_bmesh_get(ob)->totedgesel == 2;
}

static wmOperatorStatus merge_borders_exec(bContext *C, wmOperator *op)
{
  ViewContext vc = em_setup_viewcontext(C);
  if (!weld_single_object(vc) || !merge_borders_poll(C)) {
    return OPERATOR_CANCELLED;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(vc.obedit);
  BMIter iter;
  BMEdge *edge, *pair[2]{};
  int count = 0;
  BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
    if (BM_elem_flag_test(edge, BM_ELEM_SELECT)) {
      if (count == 2) {
        return OPERATOR_CANCELLED;
      }
      pair[count++] = edge;
    }
  }
  return count == 2 ? weld_edges(bm, op, vc.obedit, pair[0], pair[1], true) : OPERATOR_CANCELLED;
}

static bool weld_vertex_pair(BMVert *source, BMVert *target)
{
  return source && target && source != target &&
         (BM_edge_exists(source, target) || !BM_vert_pair_share_face_check(source, target));
}

/* Match the isolated-components topology stamp: only compare addresses as numbers, never
 * access a BMesh element saved from a prior event. This full pass runs at press/release. */
static uint64_t weld_vertex_stamp(BMesh *bm)
{
  uint64_t hash = 14695981039346656037ULL;
  const auto add = [&](const void *ptr, const uint64_t flags) {
    hash ^= uint64_t(reinterpret_cast<uintptr_t>(ptr)) ^ flags;
    hash *= 1099511628211ULL;
  };
  constexpr int state = BM_ELEM_SELECT | BM_ELEM_HIDDEN;
  BMIter iter;
  BMVert *v;
  BM_ITER_MESH (v, &iter, bm, BM_VERTS_OF_MESH) {
    add(v, v->head.hflag & state);
  }
  BMEdge *edge;
  BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
    add(edge, edge->head.hflag & state);
    add(edge->v1, 0);
    add(edge->v2, 0);
  }
  BMFace *f;
  BM_ITER_MESH (f, &iter, bm, BM_FACES_OF_MESH) {
    add(f, f->head.hflag & state);
    BMLoop *l = BM_FACE_FIRST_LOOP(f);
    do {
      add(l->v, 0);
      add(l->e, 0);
    } while ((l = l->next) != BM_FACE_FIRST_LOOP(f));
  }
  return hash;
}

static bool weld_group_view(const ViewContext &vc, const WeldDrag &drag)
{
  return vc.rv3d && equals_m4m4(drag.vertex_projection, vc.rv3d->persmat) &&
         equals_m4m4(drag.vertex_world, vc.obedit->object_to_world().ptr());
}

struct WeldVertexPlan {
  Vector<BMVert *> vertices;
  float3 destination;
  int collapsed_faces = 0;
};

/* Collapsing a consecutive run is legal. Separated corners would make weld_verts split a
 * polygon diagonally. Only compare normals for faces that will survive the collapse. */
static bool weld_group_faces(WeldVertexPlan &plan)
{
  BMVert *target = plan.vertices.first();
  const auto member = [target](BMVert *v) {
    return v == target || BM_elem_flag_test(v, BM_ELEM_SELECT);
  };
  Set<BMFace *> visited;
  for (BMVert *v : plan.vertices) {
    BMIter iter;
    BMFace *face;
    BM_ITER_ELEM (face, &iter, v, BM_FACES_OF_VERT) {
      if (!visited.add(face)) {
        continue;
      }
      int runs = 0, remaining = face->len;
      float before[3]{}, after[3]{};
      BMLoop *l = BM_FACE_FIRST_LOOP(face);
      do {
        BMVert *a = l->v, *b = l->next->v;
        const bool in_a = member(a), in_b = member(b);
        add_newell_cross_v3_v3v3(before, a->co, b->co);
        if (in_a && in_b) {
          remaining--;
          continue;
        }
        if (in_a && ++runs > 1) {
          return false;
        }
        const float *ca = in_a ? &plan.destination[0] : a->co;
        const float *cb = in_b ? &plan.destination[0] : b->co;
        if (equals_v3v3(ca, cb)) {
          return false;
        }
        add_newell_cross_v3_v3v3(after, ca, cb);
      } while ((l = l->next) != BM_FACE_FIRST_LOOP(face));
      if (!is_finite_v3(before) || !(len_squared_v3(before) > 0.0f)) {
        return false;
      }
      if (remaining < 3) {
        plan.collapsed_faces++;
      }
      else if (!is_finite_v3(after) || !(dot_v3v3(before, after) > 0.0f)) {
        return false;
      }
    }
  }
  return true;
}

/* This plan lives only for the event. The first element must survive pointmerge. */
static bool weld_group_plan(BMesh *bm,
                            const WeldDrag &drag,
                            BMVert *target,
                            const bool center,
                            WeldVertexPlan &plan)
{
  if (!target || BM_elem_flag_test(target, BM_ELEM_SELECT) || !weld_visible(target) ||
      !is_finite_v3(target->co) || drag.vertex_group.size() != bm->totvertsel ||
      drag.vertex_group.size() < 2)
  {
    return false;
  }
  BM_mesh_elem_table_ensure(bm, BM_VERT);
  plan.vertices.reserve(drag.vertex_group.size() + 1);
  plan.vertices.append(target);
  double sum[3] = {target->co[0], target->co[1], target->co[2]};
  for (const WeldVertexSource &saved : drag.vertex_group) {
    BMVert *v = BM_vert_at_index(bm, saved.index);
    if (!BM_elem_flag_test(v, BM_ELEM_SELECT) || !equals_v3v3(saved.co, v->co) ||
        !weld_visible(v) || !is_finite_v3(v->co))
    {
      return false;
    }
    plan.vertices.append(v);
    for (int i = 0; i < 3; i++) {
      sum[i] += v->co[i];
    }
  }
  for (int i = 0; i < 3; i++) {
    plan.destination[i] = center ? float(sum[i] / double(plan.vertices.size())) : target->co[i];
  }
  return weld_group_faces(plan);
}

static bool weld_group_outline(const ViewContext &vc,
                               BMesh *bm,
                               WeldDrag &drag,
                               BMVert *target,
                               const bool center)
{
  WeldVertexPlan plan;
  if (!weld_group_view(vc, drag) || !weld_group_plan(bm, drag, target, center, plan)) {
    return false;
  }
  for (const WeldVertexSource &saved : drag.vertex_group) {
    drag.lines.append(AxisMeldWeldLine{saved.co, plan.destination});
  }
  if (center) {
    drag.lines.append(AxisMeldWeldLine{float3(target->co), plan.destination});
  }
  drag.show_center = center;
  return true;
}

static wmOperatorStatus weld_points(const ViewContext &vc,
                                    BMesh *bm,
                                    wmOperator *op,
                                    const WeldDrag &drag,
                                    BMVert *source,
                                    BMVert *target,
                                    const bool center)
{
  WeldVertexPlan plan;
  const bool group = !drag.vertex_group.is_empty();
  if (group) {
    if (!weld_group_plan(bm, drag, target, center, plan)) {
      return OPERATOR_CANCELLED;
    }
  }
  else {
    if (!weld_vertex_pair(source, target)) {
      return OPERATOR_CANCELLED;
    }
    plan.vertices.append(target);
    plan.vertices.append(source);
    plan.destination = center ? (float3(source->co) + float3(target->co)) * 0.5f :
                                float3(target->co);
  }
  Vector<AxisMeldWeldMove> moves;
  if (RNA_boolean_get(op->ptr, "preserve_uvs")) {
    for (BMVert *v : plan.vertices) {
      if (center || v != target) {
        moves.append(AxisMeldWeldMove{v, plan.destination});
      }
    }
  }
  return weld_apply(vc.obedit, bm, op, moves, [&]() {
    BMOperator merge;
    const int count = int(plan.vertices.size());
    /* With no explicit target the first vertex survives. An explicit vert_target keeps its
     * original position, so only use it when welding to the target. */
    float *co = &plan.destination[0];
    const bool init = center ?
        EDBM_op_init(bm, &merge, op, "pointmerge verts=%eb merge_co=%v", plan.vertices.data(), count, co) :
        EDBM_op_init(bm, &merge, op, "pointmerge verts=%eb merge_co=%v vert_target=%e",
                     plan.vertices.data(), count, co, target);
    if (!init) {
      return false;
    }
    BMO_op_exec(bm, &merge);
    const bool clean = !BMO_error_get(bm, nullptr, nullptr, nullptr);
    return EDBM_op_finish(bm, &merge, op, true) && clean &&
           bm->totvert == drag.verts - (count - 1) &&
           (!group || bm->totface == drag.faces - plan.collapsed_faces);
  });
}

/* The native preselection outline copies base coordinates. Do not show it on
 * a potentially deformed edit cage, or while the view is being navigated. */
static bool weld_outline_allowed(const bContext *C, const WeldDrag &drag)
{
  const View3D *view = CTX_wm_view3d(C);
  const RegionView3D *rv = CTX_wm_region_view3d(C);
  const Object *ob = CTX_data_edit_object(C);
  if (!view || !rv || !ob || ob->type != OB_MESH || ob->id.session_uid != drag.object_uid ||
      !ob->data || ob->data->session_uid != drag.mesh_uid || ob != CTX_data_active_object(C) ||
      view->localvd || XRAY_FLAG_ENABLED(view) || (view->flag2 & V3D_HIDE_OVERLAYS) ||
      RV3D_CLIPPING_ENABLED(view, rv) || rv->smooth_timer || (rv->rflag & RV3D_NAVIGATING) ||
      !ELEM(view->shading.type, OB_SOLID, OB_WIRE, OB_MATERIAL))
  {
    return false;
  }
  for (const ModifierData &md : ob->modifiers) {
    if ((md.mode & eModifierMode_Realtime) && (md.mode & eModifierMode_Editmode)) {
      return false;
    }
  }
  return true;
}

static void weld_draw(const bContext *C, ARegion *region, void *arg)
{
  const WeldDrag &drag = *static_cast<const WeldDrag *>(arg);
  if (region != drag.region || !drag.hit || !weld_outline_allowed(C, drag) ||
      !equals_m4m4(drag.projection, CTX_wm_region_view3d(C)->persmat))
  {
    return;
  }
  const GPUDepthTest depth = GPU_depth_test_get();
  const float width = GPU_line_width_get();
  EDBM_preselect_elem_draw(drag.outline, drag.world);
  axismeld_weld_preview_draw(drag.lines, drag.world, drag.show_center);
  GPU_depth_test(depth);
  GPU_line_width(width);
  GPU_point_size(1.0f);
}

static void weld_drag_free(void *arg)
{
  WeldDrag *drag = static_cast<WeldDrag *>(arg);
  if (drag->draw_handle) {
    ED_region_draw_cb_exit(drag->region_type, drag->draw_handle);
  }
  if (drag->outline) {
    EDBM_preselect_elem_destroy(drag->outline);
  }
  MEM_delete(drag);
}

static bool weld_update_outline(bContext *C,
                                wmOperator *op,
                                const wmGesture &gesture,
                                const wmEvent &event,
                                WeldDrag &drag)
{
  if (CTX_wm_region(C) != drag.region || !weld_poll(C) || !weld_outline_allowed(C, drag) ||
      !BLI_rcti_compare(&gesture.winrct, &CTX_wm_region(C)->winrct) ||
      BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event.xy) != drag.region)
  {
    return false;
  }
  ViewContext vc = em_setup_viewcontext(C);
  if (!vc.em || drag.edge_mode != (vc.em->selectmode == SCE_SELECT_EDGE)) {
    return false;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(vc.obedit);
  if (bm != drag.bm || bm->totvert != drag.verts || bm->totedge != drag.edges ||
      bm->totface != drag.faces || drag.source_index < 0 ||
      drag.source_index >= (drag.edge_mode ? bm->totedge : bm->totvert))
  {
    return false;
  }

  /* One current depth pick per mouse move. The original press is picked
   * again only on release, which remains authoritative for the weld. */
  view3d_operator_needs_gpu(C);
  BMElem *hit = nullptr;
  if (drag.edge_mode) {
    BMEdge *target = weld_pick_edge(vc, op, event.mval[0], event.mval[1]);
    if (!target) {
      return false;
    }
    BM_mesh_elem_table_ensure(bm, BM_EDGE);
    BMEdge *source = BM_edge_at_index(bm, drag.source_index);
    Vector<AxisMeldWeldPair> pairs;
    drag.show_center = RNA_boolean_get(op->ptr, "merge_to_center");
    if (source == target || !equals_v3v3(source->v1->co, drag.source_co) ||
        !equals_v3v3(source->v2->co, drag.end_co) || !weld_group_view(vc, drag) ||
        !weld_pair_plan(bm, source, target, drag.show_center, !drag.vertex_group.is_empty(), pairs))
    {
      return false;
    }
    for (const AxisMeldWeldPair &pair : pairs) {
      drag.lines.append(AxisMeldWeldLine{float3(pair.source->co), float3(pair.target->co)});
    }
    hit = reinterpret_cast<BMElem *>(target);
  }
  else {
    BMVert *target = weld_pick(vc, op, event.mval[0], event.mval[1]);
    if (!target) {
      return false;
    }
    BM_mesh_elem_table_ensure(bm, BM_VERT);
    BMVert *source = BM_vert_at_index(bm, drag.source_index);
    if (!drag.vertex_group.is_empty()) {
      if (!weld_group_outline(vc, bm, drag, target, RNA_boolean_get(op->ptr, "merge_to_center"))) {
        return false;
      }
    }
    else if (!equals_v3v3(source->co, drag.source_co) || !weld_visible(source) ||
             !weld_vertex_pair(source, target))
    {
      return false;
    }
    if (drag.vertex_group.is_empty()) {
      drag.show_center = RNA_boolean_get(op->ptr, "merge_to_center");
      drag.lines.append(AxisMeldWeldLine{float3(source->co), float3(target->co)});
    }
    hit = reinterpret_cast<BMElem *>(target);
  }
  EDBM_preselect_elem_update_from_single(drag.outline, bm, hit, {});
  copy_m4_m4(drag.world, vc.obedit->object_to_world().ptr());
  copy_m4_m4(drag.projection, vc.rv3d->persmat);
  return true;
}

static void weld_preview(bContext *C, wmOperator *op, wmGesture &gesture, const wmEvent &event)
{
  WeldDrag &drag = *static_cast<WeldDrag *>(gesture.user_data.data);
  if (drag.draw_handle) {
    const bool previous = drag.hit;
    drag.lines.clear();
    drag.show_center = false;
    drag.hit = weld_update_outline(C, op, gesture, event, drag);
    if ((previous || drag.hit) && CTX_wm_region(C) == drag.region) {
      ED_region_tag_redraw_editor_overlays(CTX_wm_region(C));
    }
  }
  rcti &line = *static_cast<rcti *>(gesture.customdata);
  /* Let the projected preview replace the unsnapped straight-line gesture on a valid hit. */
  line.xmax = drag.hit ? line.xmin : event.mval[0];
  line.ymax = drag.hit ? line.ymin : event.mval[1];
  CTX_wm_screen(C)->do_draw_gesture = true;
}

static wmOperatorStatus weld_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  if (event->type != LEFTMOUSE || event->val != KM_PRESS_DRAG ||
      BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event->prev_press_xy) != CTX_wm_region(C))
  {
    return OPERATOR_CANCELLED;
  }
  ViewContext vc = em_setup_viewcontext(C);
  if (!weld_single_object(vc)) {
    return OPERATOR_CANCELLED;
  }
  int start[2];
  WM_event_drag_start_mval(event, vc.region, start);
  view3d_operator_needs_gpu(C);
  const bool edge_mode = vc.em->selectmode == SCE_SELECT_EDGE;
  BMEdge *source_edge = edge_mode ? weld_pick_edge(vc, op, start[0], start[1]) : nullptr;
  BMVert *source = edge_mode ? nullptr : weld_pick(vc, op, start[0], start[1]);
  if (!source && !source_edge) {
    /* A drag from empty space belongs to the active selection fallback. */
    return OPERATOR_PASS_THROUGH;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(vc.obedit);
  BM_mesh_elem_index_ensure(bm, edge_mode ? (BM_EDGE | BM_VERT) : BM_VERT);
  wmGesture *gesture = WM_gesture_new(
      CTX_wm_window(C), vc.region, event, WM_GESTURE_STRAIGHTLINE);
  gesture->is_active = true;
  WeldDrag *drag = MEM_new<WeldDrag>(__func__);
  gesture->user_data.data = drag;
  gesture->user_data.free_fn = weld_drag_free;
  drag->object_uid = vc.obedit->id.session_uid;
  drag->mesh_uid = id_cast<Mesh *>(vc.obedit->data)->id.session_uid;
  drag->region = vc.region;
  drag->bm = bm;
  drag->verts = bm->totvert;
  drag->edges = bm->totedge;
  drag->faces = bm->totface;
  drag->edge_mode = edge_mode;
  if (edge_mode) {
    drag->source_index = BM_elem_index_get(source_edge);
    copy_v3_v3(drag->source_co, source_edge->v1->co);
    copy_v3_v3(drag->end_co, source_edge->v2->co);
  }
  else {
    drag->source_index = BM_elem_index_get(source);
    copy_v3_v3(drag->source_co, source->co);
  }
  copy_m4_m4(drag->vertex_world, vc.obedit->object_to_world().ptr());
  copy_m4_m4(drag->vertex_projection, vc.rv3d->persmat);
  if (edge_mode ? (BM_elem_flag_test(source_edge, BM_ELEM_SELECT) && bm->totedgesel > 1) :
                  (BM_elem_flag_test(source, BM_ELEM_SELECT) && bm->totvertsel > 1))
  {
    drag->vertex_stamp = weld_vertex_stamp(bm);
    drag->vertex_group.reserve(bm->totvertsel);
    BMIter iter;
    BMVert *v;
    BM_ITER_MESH (v, &iter, bm, BM_VERTS_OF_MESH) {
      if (BM_elem_flag_test(v, BM_ELEM_SELECT)) {
        drag->vertex_group.append(WeldVertexSource{BM_elem_index_get(v), float3(v->co)});
      }
    }
  }
  drag->region_type = vc.region->runtime->type;
  if (drag->region_type && weld_outline_allowed(C, *drag)) {
    drag->outline = EDBM_preselect_elem_create();
    drag->draw_handle = ED_region_draw_cb_activate(
        drag->region_type, weld_draw, drag, REGION_DRAW_POST_VIEW);
  }
  op->customdata = gesture;
  weld_preview(C, op, *gesture, *event);
  WM_modal_tool_handoff_set(WM_event_add_modal_handler(C, op),
                            [](wmOperator *, int) { return wmToolHandoff::Discard; });
  return OPERATOR_RUNNING_MODAL;
}

static wmOperatorStatus weld_release(bContext *C,
                                     wmOperator *op,
                                     const wmGesture &gesture,
                                     const wmEvent &event)
{
  const WeldDrag &drag = *static_cast<const WeldDrag *>(gesture.user_data.data);
  if (!weld_poll(C) || CTX_wm_region(C) != drag.region ||
      !BLI_rcti_compare(&gesture.winrct, &CTX_wm_region(C)->winrct) ||
      BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event.xy) != drag.region)
  {
    return OPERATOR_CANCELLED;
  }
  ViewContext vc = em_setup_viewcontext(C);
  if (!weld_single_object(vc) || vc.obedit->id.session_uid != drag.object_uid ||
      id_cast<Mesh *>(vc.obedit->data)->id.session_uid != drag.mesh_uid)
  {
    return OPERATOR_CANCELLED;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(vc.obedit);
  if (bm != drag.bm || bm->totvert != drag.verts || bm->totedge != drag.edges ||
      bm->totface != drag.faces)
  {
    return OPERATOR_CANCELLED;
  }
  view3d_operator_needs_gpu(C);
  const rcti &line = *static_cast<const rcti *>(gesture.customdata);
  const bool center = RNA_boolean_get(op->ptr, "merge_to_center");
  if (drag.edge_mode != (vc.em->selectmode == SCE_SELECT_EDGE) || !weld_group_view(vc, drag)) {
    return OPERATOR_CANCELLED;
  }
  const bool group = !drag.vertex_group.is_empty();
  if (group) {
    if (bm->totvertsel != drag.vertex_group.size() || drag.vertex_stamp != weld_vertex_stamp(bm)) {
      return OPERATOR_CANCELLED;
    }
    BM_mesh_elem_table_ensure(bm, BM_VERT);
    for (const WeldVertexSource &saved : drag.vertex_group) {
      BMVert *v = BM_vert_at_index(bm, saved.index);
      if (!weld_visible(v) || !BM_elem_flag_test(v, BM_ELEM_SELECT) || !equals_v3v3(saved.co, v->co)) {
        return OPERATOR_CANCELLED;
      }
    }
  }
  if (drag.edge_mode) {
    BMEdge *source = weld_pick_edge(vc, op, line.xmin, line.ymin);
    BMEdge *target = weld_pick_edge(vc, op, event.mval[0], event.mval[1]);
    BM_mesh_elem_index_ensure(bm, BM_EDGE);
    if (!source || !target || source == target || BM_elem_index_get(source) != drag.source_index ||
        !equals_v3v3(source->v1->co, drag.source_co) || !equals_v3v3(source->v2->co, drag.end_co))
    {
      return OPERATOR_CANCELLED;
    }
    return weld_edges(bm, op, vc.obedit, source, target, center, group,
                      RNA_boolean_get(op->ptr, "preserve_uvs"));
  }
  BMVert *source = weld_pick(vc, op, line.xmin, line.ymin);
  BMVert *target = weld_pick(vc, op, event.mval[0], event.mval[1]);
  BM_mesh_elem_index_ensure(bm, BM_VERT);
  if (!source || !target || BM_elem_index_get(source) != drag.source_index ||
      !equals_v3v3(source->co, drag.source_co))
  {
    return OPERATOR_CANCELLED;
  }
  return weld_points(vc, bm, op, drag, source, target, center);
}

static wmOperatorStatus weld_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  wmGesture &gesture = *static_cast<wmGesture *>(op->customdata);
  if (event->type == LEFTMOUSE && event->val == KM_RELEASE) {
    const wmOperatorStatus status = weld_release(C, op, gesture, *event);
    WM_gesture_straightline_cancel(C, op);
    return status;
  }
  if (event->type == WINDEACTIVATE ||
      (event->type == EVT_MODAL_MAP && event->val == WM_TOOL_DISCARD) ||
      (ELEM(event->type, EVT_ESCKEY, RIGHTMOUSE) && event->val == KM_PRESS))
  {
    WM_gesture_straightline_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  if (event->type == MOUSEMOVE) {
    weld_preview(C, op, gesture, *event);
  }
  return OPERATOR_RUNNING_MODAL;
}

}  // namespace

void MESH_OT_axismeld_target_weld(wmOperatorType *ot)
{
  ot->name = "Target Weld";
  ot->description = "Drag within one mesh to weld vertices or boundary edges at the target or midpoint";
  ot->idname = "MESH_OT_axismeld_target_weld";
  ot->poll = weld_poll;
  ot->invoke = weld_invoke;
  ot->modal = weld_modal;
  ot->cancel = WM_gesture_straightline_cancel;
  ot->flag = OPTYPE_UNDO | OPTYPE_BLOCKING;
  RNA_def_boolean(ot->srna,
                  "merge_to_center",
                  false,
                  "Weld to Midpoint",
                  "Weld at the midpoint of each pair and average vertex data instead of keeping the target");
  RNA_def_boolean(ot->srna,
                  "preserve_uvs",
                  true,
                  "Preserve UVs",
                  "Adjust UVs to preserve texture placement on the faces moved by Target Weld");
  RNA_def_float(ot->srna,
                "pick_radius_scale",
                1.0f,
                0.25f,
                3.0f,
                "Pick Radius Scale",
                "Multiply Blender's pick radius for both ends of a target weld",
                0.25f,
                3.0f);
}

void MESH_OT_axismeld_merge_border_edges(wmOperatorType *ot)
{
  ot->name = "Merge Border Edges";
  ot->description = "Merge two disjoint boundary edges at their midpoint";
  ot->idname = "MESH_OT_axismeld_merge_border_edges";
  ot->poll = merge_borders_poll;
  ot->exec = merge_borders_exec;
  ot->flag = OPTYPE_UNDO;
}

}  // namespace blender
