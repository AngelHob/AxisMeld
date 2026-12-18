/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include "MEM_guardedalloc.h"

#include "DNA_layer_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"

#include "BLI_math_vector_c.hh"
#include "BLI_rect.hh"
#include "BLI_vector.hh"

#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_layer.hh"
#include "BKE_library.hh"
#include "BKE_mesh_types.hh"
#include "BKE_screen.hh"

#include "ED_mesh.hh"
#include "ED_screen.hh"
#include "ED_view3d.hh"

#include "WM_api.hh"
#include "WM_event_types.hh"
#include "WM_tool_handoff.hh"
#include "WM_types.hh"

#include "bmesh.hh"

#include "mesh_intern.hh"

namespace blender {
namespace {

struct WeldDrag {
  unsigned int object_uid, mesh_uid;
  const ARegion *region;
  const BMesh *bm;
  int verts, edges, faces, source_index;
  float source_co[3];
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
         BKE_editmesh_from_object(ob)->selectmode == SCE_SELECT_VERTEX;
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

static BMVert *weld_pick(ViewContext &vc, const int x, const int y)
{
  vc.mval[0] = x;
  vc.mval[1] = y;
  float distance = ED_view3d_select_dist_px();
  BMVert *v = EDBM_vert_find_nearest(&vc, &distance);
  if (!v || BM_elem_flag_test(v, BM_ELEM_HIDDEN)) {
    return nullptr;
  }
  BMIter iter;
  BMEdge *edge;
  BM_ITER_ELEM (edge, &iter, v, BM_EDGES_OF_VERT) {
    if (BM_elem_flag_test(edge, BM_ELEM_HIDDEN)) {
      return nullptr;
    }
  }
  BMFace *face;
  BM_ITER_ELEM (face, &iter, v, BM_FACES_OF_VERT) {
    if (BM_elem_flag_test(face, BM_ELEM_HIDDEN)) {
      return nullptr;
    }
  }
  return v;
}

static void weld_preview(bContext *C, wmGesture &gesture, const wmEvent &event)
{
  rcti &line = *static_cast<rcti *>(gesture.customdata);
  line.xmax = event.mval[0];
  line.ymax = event.mval[1];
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
  BMVert *source = weld_pick(vc, start[0], start[1]);
  if (!source) {
    /* A drag from empty space belongs to the active selection fallback. */
    return OPERATOR_PASS_THROUGH;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(vc.obedit);
  BM_mesh_elem_index_ensure(bm, BM_VERT);
  wmGesture *gesture = WM_gesture_new(
      CTX_wm_window(C), vc.region, event, WM_GESTURE_STRAIGHTLINE);
  gesture->is_active = true;
  WeldDrag *drag = MEM_new<WeldDrag>(__func__);
  gesture->user_data.data = drag;
  drag->object_uid = vc.obedit->id.session_uid;
  drag->mesh_uid = id_cast<Mesh *>(vc.obedit->data)->id.session_uid;
  drag->region = vc.region;
  drag->bm = bm;
  drag->verts = bm->totvert;
  drag->edges = bm->totedge;
  drag->faces = bm->totface;
  drag->source_index = BM_elem_index_get(source);
  copy_v3_v3(drag->source_co, source->co);
  op->customdata = gesture;
  weld_preview(C, *gesture, *event);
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
  BMVert *source = weld_pick(vc, line.xmin, line.ymin);
  BMVert *target = weld_pick(vc, event.mval[0], event.mval[1]);
  BM_mesh_elem_index_ensure(bm, BM_VERT);
  if (!source || !target || source == target || BM_elem_index_get(source) != drag.source_index ||
      !equals_v3v3(source->co, drag.source_co) ||
      (!BM_edge_exists(source, target) && BM_vert_pair_share_face_check(source, target)))
  {
    return OPERATOR_CANCELLED;
  }

  /* Same explicit target as Merge Last, without temporarily replacing the selection. */
  BMVert *pair[2] = {source, target};
  BM_custom_loop_normals_to_vector_layer(bm);
  const bool ok = EDBM_op_callf(bm,
                                 op,
                                 "pointmerge verts=%eb merge_co=%v vert_target=%e",
                                 pair,
                                 2,
                                 target->co,
                                 target);
  BM_custom_loop_normals_from_vector_layer(bm, false);
  if (!ok) {
    return OPERATOR_CANCELLED;
  }
  EDBMUpdate_Params params{};
  params.calc_looptris = true;
  params.is_destructive = true;
  EDBM_update(id_cast<Mesh *>(vc.obedit->data), &params);
  return OPERATOR_FINISHED;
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
    weld_preview(C, gesture, *event);
  }
  return OPERATOR_RUNNING_MODAL;
}

}  // namespace

void MESH_OT_axismeld_target_weld(wmOperatorType *ot)
{
  ot->name = "Target Weld";
  ot->description = "Drag one visible vertex onto another, keeping the destination vertex";
  ot->idname = "MESH_OT_axismeld_target_weld";
  ot->poll = weld_poll;
  ot->invoke = weld_invoke;
  ot->modal = weld_modal;
  ot->cancel = WM_gesture_straightline_cancel;
  ot->flag = OPTYPE_UNDO | OPTYPE_BLOCKING;
}

}  // namespace blender
