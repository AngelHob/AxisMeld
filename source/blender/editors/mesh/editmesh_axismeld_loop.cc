/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <numbers>

#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_view3d_types.h"

#include "BLI_set.hh"
#include "BLI_vector.hh"

#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_layer.hh"
#include "BKE_library.hh"
#include "BKE_mesh_types.hh"
#include "BKE_report.hh"

#include "ED_axismeld_isolate.hh"
#include "ED_mesh.hh"
#include "ED_screen.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "WM_api.hh"
#include "WM_types.hh"

#include "bmesh.hh"

#include "mesh_intern.hh"

namespace blender {
namespace {

enum LoopAction {
  LoopDelete,
  LoopDuplicate,
  RingSplit,
  RingCollapse,
};

/* A destructive conversion expands ONE path. Additional seeds are allowed only when
 * already on that path. There is deliberately no fallback to the whole selection. */
static bool gather_path(BMesh *bm, const bool ring, Set<BMEdge *> &path)
{
  BMIter iter;
  BMEdge *edge;
  BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
    if (!BM_elem_flag_test(edge, BM_ELEM_SELECT)) {
      continue;
    }
    if (path.is_empty()) {
      BMWalker walker;
      BMW_init(&walker,
               bm,
               ring ? BMW_EDGERING : BMW_EDGELOOP,
               BMW_MASK_NOP,
               BMW_MASK_NOP,
               BMW_MASK_NOP,
               BMW_FLAG_TEST_HIDDEN,
               BMW_NIL_LAY,
               ring ? BMW_DELIMIT_EDGE_RING_NGONS : BMW_DELIMIT_NONE);
      for (BMEdge *step = static_cast<BMEdge *>(BMW_begin(&walker, edge)); step;
           step = static_cast<BMEdge *>(BMW_step(&walker)))
      {
        path.add(step);
      }
      BMW_end(&walker);
    }
    if (!path.contains(edge)) {
      return false;
    }
  }
  return !path.is_empty();
}

/* A ring consists of opposite edges on consecutive quads. A vertex may only
 * participate once, including on a closed ring. Do not collapse a cap or pole. */
static bool ring_strip(const Set<BMEdge *> &edges,
                       Set<BMFace *> &faces,
                       const bool collapse)
{
  Set<BMVert *> endpoints;
  int ends = 0;
  for (BMEdge *edge : edges) {
    const bool boundary = BM_edge_is_boundary(edge);
    if (!boundary && !BM_edge_is_contiguous(edge)) {
      return false;
    }
    ends += int(boundary);
    const int expected_valence = boundary ? 3 : 4;
    for (BMVert *v : {edge->v1, edge->v2}) {
      if (!endpoints.add(v) || !BM_vert_is_manifold(v)) {
        return false;
      }
      if (collapse && (BM_vert_is_boundary(v) != boundary ||
                       !BM_vert_edge_count_is_equal(v, expected_valence)))
      {
        return false;
      }
    }
    BMIter iter;
    BMLoop *l;
    BM_ITER_ELEM (l, &iter, edge, BM_LOOPS_OF_EDGE) {
      if (l->f->len != 4 || !edges.contains(l->next->next->e) || edges.contains(l->next->e) ||
          edges.contains(l->prev->e) || !(BM_face_calc_area(l->f) > 0.0f))
      {
        return false;
      }
      faces.add(l->f);
    }
  }
  return !faces.is_empty() && ELEM(ends, 0, 2) && faces.size() == edges.size() - ends / 2;
}

/* For duplicate we bisect the transverse edges in both adjacent strips in
 * one subdivision. The original loop remains connected to both new loops. */
static bool loop_strip(const Set<BMEdge *> &path, Set<BMEdge *> &rails, int &vertex_count)
{
  Set<BMVert *> vertices;
  Set<BMFace *> faces;
  for (BMEdge *edge : path) {
    if (!BM_edge_is_contiguous(edge)) {
      return false;
    }
    vertices.add(edge->v1);
    vertices.add(edge->v2);
    BMIter iter;
    BMLoop *l;
    BM_ITER_ELEM (l, &iter, edge, BM_LOOPS_OF_EDGE) {
      if (l->f->len != 4 || !faces.add(l->f) || !(BM_face_calc_area(l->f) > 0.0f)) {
        return false;
      }
      rails.add(l->prev->e);
      rails.add(l->next->e);
    }
  }
  int ends = 0;
  for (BMVert *v : vertices) {
    const bool boundary = BM_vert_is_boundary(v);
    const int expected_valence = boundary ? 3 : 4;
    if (!BM_vert_is_manifold(v) || !BM_vert_edge_count_is_equal(v, expected_valence)) {
      return false;
    }
    ends += int(boundary);
    int degree = 0;
    BMIter iter;
    BMEdge *e;
    BM_ITER_ELEM (e, &iter, v, BM_EDGES_OF_VERT) {
      if (path.contains(e)) {
        degree++;
      }
      else if (!rails.contains(e) || vertices.contains(BM_edge_other_vert(e, v)) ||
               (boundary ? !BM_edge_is_boundary(e) : !BM_edge_is_contiguous(e)))
      {
        return false;
      }
    }
    if (degree != (boundary ? 1 : 2)) {
      return false;
    }
  }
  vertex_count = int(vertices.size());
  return ELEM(ends, 0, 2) && vertices.size() == path.size() + ends / 2 &&
         rails.size() == 2 * vertices.size();
}

static bool loop_action_poll(bContext *C)
{
  if (!ED_operator_editmesh_region_view3d(C)) {
    return false;
  }
  View3D *view = CTX_wm_view3d(C);
  Object *ob = CTX_data_edit_object(C);
  const Mesh *mesh = id_cast<Mesh *>(ob->data);
  return view && !view->localvd && !ed::mesh::isolate::active_session(view) &&
         BKE_editmesh_from_object(ob)->selectmode == SCE_SELECT_EDGE &&
         BKE_editmesh_bmesh_get(ob)->totedgesel && !mesh->key && !mesh->symmetry &&
         mesh->id.us == 1 && ID_IS_EDITABLE(ob) && ID_IS_EDITABLE(mesh) &&
         !ID_IS_OVERRIDE_LIBRARY(ob) && !ID_IS_OVERRIDE_LIBRARY(mesh);
}

static wmOperatorStatus loop_action_exec(bContext *C, wmOperator *op)
{
  Object *ob = CTX_data_edit_object(C);
  const Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode(
      *CTX_data_main(C), CTX_data_scene(C), CTX_data_view_layer(C), nullptr);
  if (objects.size() != 1 || objects.first() != ob) {
    BKE_report(op->reports, RPT_INFO, "Edit one mesh at a time");
    return OPERATOR_CANCELLED;
  }
  BMEditMesh *em = BKE_editmesh_from_object(ob);
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  const LoopAction action = LoopAction(RNA_enum_get(op->ptr, "action"));
  const bool ring = ELEM(action, RingSplit, RingCollapse);
  Set<BMEdge *> path, rails;
  Set<BMFace *> faces;
  int loop_vertices = 0;
  if (BM_mesh_elem_hflag_count_enabled(bm, BM_VERT | BM_EDGE | BM_FACE, BM_ELEM_HIDDEN, false) ||
      !gather_path(bm, ring, path) ||
      (ring ? !ring_strip(path, faces, action == RingCollapse) :
              !loop_strip(path, rails, loop_vertices)) ||
      (action == RingCollapse && faces.size() >= bm->totface))
  {
    BKE_report(op->reports, RPT_INFO, "Select one regular loop or ring on a fully visible quad strip");
    return OPERATOR_CANCELLED;
  }

  const bool split = ELEM(action, LoopDuplicate, RingSplit);
  const Set<BMEdge *> &target = action == LoopDuplicate ? rails : path;
  const int vertex_delta = split ? int(target.size()) :
                           ring  ? -int(path.size()) :
                                   -loop_vertices;
  const int face_delta = ring ? (split ? 1 : -1) * int(faces.size()) :
                                (split ? 2 : -1) * int(path.size());
  const int verts = bm->totvert + vertex_delta;
  const int edges = bm->totedge + vertex_delta + face_delta;
  const int polys = bm->totface + face_delta;
  BMBackup backup = EDBM_redo_state_store(bm);
  BM_select_history_clear(bm);
  EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
  for (BMEdge *edge : target) {
    BM_edge_select_set(bm, edge, true);
  }

  bool ok = true;
  if (split) {
    BM_mesh_esubdivide(bm,
                       BM_ELEM_SELECT,
                       0.0f,
                       SUBD_FALLOFF_LIN,
                       true,
                       0.0f,
                       0.0f,
                       1,
                       SUBDIV_SELECT_LOOPCUT,
                       SUBD_CORNER_PATH,
                       false,
                       true,
                       true,
                       0);
  }
  else if (action == RingCollapse) {
    ok = EDBM_op_callf(bm, op, "collapse edges=%he uvs=%b", BM_ELEM_SELECT, true);
  }
  else {
    ok = EDBM_op_callf(
        bm,
        op,
        "dissolve_edges edges=%he use_verts=%b use_face_split=%b angle_threshold=%f",
        BM_ELEM_SELECT,
        true,
        false,
        std::numbers::pi);
  }

  /* Refuse e.g. an unexpected weld with nearby geometry. Both paths invalidate
   * derived data, including when swapping the original BMesh back into place. */
  ok = ok && bm->totvert == verts && bm->totedge == edges && bm->totface == polys;
  if (ok) {
    EDBM_redo_state_free(&backup);
    EDBM_selectmode_flush(bm, em->selectmode);
    EDBM_uvselect_clear(bm);
  }
  else {
    EDBM_redo_state_restore_and_free(&backup, em, bm, false);
    BKE_report(op->reports, RPT_WARNING, "Could not preserve the quad strip. Mesh restored");
  }
  EDBMUpdate_Params params{};
  params.calc_looptris = true;
  params.calc_normals = true;
  params.is_destructive = true;
  EDBM_update(id_cast<Mesh *>(ob->data), &params);
  return ok ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

}  // namespace

void MESH_OT_axismeld_loop_action(wmOperatorType *ot)
{
  static const EnumPropertyItem actions[] = {
      {LoopDelete, "LOOP_DELETE", 0, "To Edge Loop and Delete", "Dissolve the full edge loop"},
      {LoopDuplicate,
       "LOOP_DUPLICATE",
       0,
       "To Edge Loop and Duplicate",
       "Insert a midpoint loop on each side of the original loop"},
      {RingSplit, "RING_SPLIT", 0, "To Edge Ring and Split", "Insert one midpoint loop"},
      {RingCollapse, "RING_COLLAPSE", 0, "To Edge Ring and Collapse", "Collapse each ring edge"},
      {0, nullptr, 0, nullptr, nullptr},
  };
  ot->name = "Edge Loop and Ring Utilities";
  ot->description = "Convert and edit one regular quad strip";
  ot->idname = "MESH_OT_axismeld_loop_action";
  ot->poll = loop_action_poll;
  ot->exec = loop_action_exec;
  ot->flag = OPTYPE_UNDO | OPTYPE_REGISTER;
  RNA_def_enum(ot->srna, "action", actions, RingSplit, "Action", "");
}

}  // namespace blender
