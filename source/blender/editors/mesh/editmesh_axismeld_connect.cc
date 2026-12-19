/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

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

static bool connect_components_poll(bContext *C)
{
  if (!ED_operator_editmesh_region_view3d(C)) {
    return false;
  }
  View3D *view = CTX_wm_view3d(C);
  Object *ob = CTX_data_edit_object(C);
  const Mesh *mesh = id_cast<Mesh *>(ob->data);
  const BMesh *bm = BKE_editmesh_bmesh_get(ob);
  const int mode = BKE_editmesh_from_object(ob)->selectmode;
  return view && !view->localvd && !ed::mesh::isolate::active_session(view) &&
         ((mode == SCE_SELECT_EDGE && bm->totedgesel >= 2 && !bm->totfacesel) ||
          (mode == SCE_SELECT_FACE && bm->totfacesel >= 2)) &&
         !mesh->key && !mesh->symmetry && mesh->id.us == 1 && ID_IS_EDITABLE(ob) &&
         ID_IS_EDITABLE(mesh) && !ID_IS_OVERRIDE_LIBRARY(ob) && !ID_IS_OVERRIDE_LIBRARY(mesh);
}

/* A shared selected side determines the transverse pair, including on an end quad. */
static bool transverse_edges(BMesh *bm, const bool by_face, Set<BMEdge *> &cuts)
{
  BMIter iter;
  if (!by_face) {
    BMEdge *e;
    BM_ITER_MESH (e, &iter, bm, BM_EDGES_OF_MESH) {
      if (BM_elem_flag_test(e, BM_ELEM_SELECT)) {
        cuts.add(e);
      }
    }
    return cuts.size() >= 2;
  }
  BMFace *f;
  BM_ITER_MESH (f, &iter, bm, BM_FACES_OF_MESH) {
    if (!BM_elem_flag_test(f, BM_ELEM_SELECT)) {
      continue;
    }
    if (f->len != 4) {
      return false;
    }
    BMLoop *first = BM_FACE_FIRST_LOOP(f), *axis = nullptr;
    BMLoop *l = first;
    do {
      if (BM_edge_is_boundary(l->e)) {
        continue;
      }
      if (!BM_edge_is_contiguous(l->e)) {
        return false;
      }
      if (BM_elem_flag_test(l->radial_next->f, BM_ELEM_SELECT)) {
        if (axis && axis->next->next != l) {
          return false;
        }
        axis = l;
      }
    } while ((l = l->next) != first);
    if (!axis) {
      return false;
    }
    cuts.add(axis->e);
    cuts.add(axis->next->next->e);
  }
  return !cuts.is_empty();
}

static bool connect_strip(BMesh *bm, bool by_face, Set<BMEdge *> &cuts, Set<BMFace *> &strip)
{
  if (!transverse_edges(bm, by_face, cuts)) {
    return false;
  }
  Set<BMVert *> endpoints;
  Set<BMEdge *> visited;
  Vector<BMEdge *> pending;
  pending.append(*cuts.begin());
  while (!pending.is_empty()) {
    BMEdge *edge = pending.pop_last();
    if (!visited.add(edge)) {
      continue;
    }
    if (!BM_edge_is_boundary(edge) && !BM_edge_is_contiguous(edge)) {
      return false;
    }
    for (BMVert *v : {edge->v1, edge->v2}) {
      if (!BM_vert_is_manifold(v) || !endpoints.add(v)) {
        return false;
      }
    }
    BMIter iter;
    BMLoop *l;
    BM_ITER_ELEM (l, &iter, edge, BM_LOOPS_OF_EDGE) {
      BMFace *face = l->f;
      int n = 0;
      BMLoop *other = l->next;
      while (other != l) {
        n += int(cuts.contains(other->e));
        other = other->next;
      }
      if (n == 0) {
        continue; /* Only the rim of the unselected neighboring face is split. */
      }
      if (n != 1 || face->len != 4 || !cuts.contains(l->next->next->e) ||
          (by_face && !BM_elem_flag_test(face, BM_ELEM_SELECT)) || !(BM_face_calc_area(face) > 0))
      {
        return false;
      }
      for (BMLoop *corner : {l, l->next, l->next->next, l->prev}) {
        if (!BM_loop_is_convex(corner)) {
          return false;
        }
      }
      strip.add(face);
      pending.append(l->next->next->e);
    }
  }
  return visited.size() == cuts.size() && !strip.is_empty() &&
         (!by_face || strip.size() == bm->totfacesel);
}

static wmOperatorStatus connect_components_exec(bContext *C, wmOperator *op)
{
  Object *ob = CTX_data_edit_object(C);
  const Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode(
      *CTX_data_main(C), CTX_data_scene(C), CTX_data_view_layer(C), nullptr);
  if (objects.size() != 1 || objects.first() != ob) {
    return OPERATOR_CANCELLED;
  }
  BMEditMesh *em = BKE_editmesh_from_object(ob);
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  const bool by_face = em->selectmode == SCE_SELECT_FACE;
  Set<BMEdge *> cuts;
  Set<BMFace *> strip;
  if (BM_mesh_elem_hflag_count_enabled(bm, BM_VERT | BM_EDGE | BM_FACE, BM_ELEM_HIDDEN, false) ||
      !connect_strip(bm, by_face, cuts, strip))
  {
    BKE_report(op->reports, RPT_INFO, "Select opposite edges or adjacent faces on one visible quad strip");
    return OPERATOR_CANCELLED;
  }
  const int n = int(strip.size());
  const int steps = RNA_int_get(op->ptr, "cuts");
  if (steps > 1 && int64_t(cuts.size()) * steps > 100000) {
    BKE_report(op->reports, RPT_WARNING, "Reduce the number of cuts or the strip length");
    return OPERATOR_CANCELLED;
  }
  const int added_verts = int(cuts.size()) * steps;
  const int added_faces = n * steps;
  const int verts = bm->totvert + added_verts;
  const int edges = bm->totedge + added_verts + added_faces;
  const int faces = bm->totface + added_faces;
  BMBackup backup = EDBM_redo_state_store(bm);
  BM_select_history_clear(bm);
  EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
  for (BMEdge *e : cuts) {
    BM_edge_select_set(bm, e, true);
  }
  BM_mesh_esubdivide(bm,
                     BM_ELEM_SELECT,
                     0.0f,
                     SUBD_FALLOFF_LIN,
                     false,
                     0.0f,
                     0.0f,
                     steps,
                     SUBDIV_SELECT_LOOPCUT,
                     SUBD_CORNER_PATH,
                     false,
                     true,
                     true,
                     0);

  bool ok = bm->totvert == verts && bm->totedge == edges && bm->totface == faces;
  int selected_edges = 0;
  Set<BMFace *> children;
  BMIter iter;
  BMEdge *e;
  BM_ITER_MESH (e, &iter, bm, BM_EDGES_OF_MESH) {
    if (BM_elem_flag_test(e, BM_ELEM_SELECT)) {
      if (!BM_edge_is_contiguous(e)) {
        ok = false;
        break;
      }
      selected_edges++;
      for (BMFace *f : {e->l->f, e->l->radial_next->f}) {
        /* Adjacent cuts have a common child quad. Count it once. */
        if (children.add(f) && (f->len != 4 || !(BM_face_calc_area(f) > 0))) {
          ok = false;
        }
      }
    }
  }
  ok = ok && selected_edges == added_faces && children.size() == (steps + 1) * n;
  if (ok) {
    if (by_face) {
      EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
      for (BMFace *f : children) {
        BM_face_select_set(bm, f, true);
      }
    }
    EDBM_selectmode_flush(bm, em->selectmode);
    EDBM_redo_state_free(&backup);
  }
  else {
    EDBM_redo_state_restore_and_free(&backup, em, bm, false);
    BKE_report(op->reports, RPT_WARNING, "Could not connect the strip. Mesh restored");
  }
  EDBMUpdate_Params update{};
  update.calc_looptris = true;
  update.calc_normals = true;
  update.is_destructive = true;
  EDBM_update(id_cast<Mesh *>(ob->data), &update);
  return ok ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

}  // namespace

void MESH_OT_axismeld_connect_components(wmOperatorType *ot)
{
  ot->name = "Connect Edge or Face Strip";
  ot->description = "Connect edge midpoints along one selected quad strip";
  ot->idname = "MESH_OT_axismeld_connect_components";
  ot->poll = connect_components_poll;
  ot->exec = connect_components_exec;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;
  RNA_def_int(ot->srna, "cuts", 1, 1, 32, "Equal Cuts", "Number of evenly spaced connections", 1, 8);
}

}  // namespace blender
