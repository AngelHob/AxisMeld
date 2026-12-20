/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <cmath>
#include <limits>

#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_view3d_types.h"

#include "BLI_math_vector_c.hh"
#include "BLI_set.hh"
#include "BLI_vector.hh"

#include "BKE_context.hh"
#include "BKE_customdata.hh"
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

static bool extrude_faces_poll(bContext *C)
{
  if (!ED_operator_editmesh_region_view3d(C)) {
    return false;
  }
  Object *ob = CTX_data_edit_object(C);
  const View3D *view = CTX_wm_view3d(C);
  const Mesh *mesh = id_cast<Mesh *>(ob->data);
  const BMesh *bm = BKE_editmesh_bmesh_get(ob);
  return view && !view->localvd && !ed::mesh::isolate::active_session(view) &&
         ob == CTX_data_active_object(C) && BKE_object_is_visible_in_viewport(view, ob) &&
         ID_IS_EDITABLE(CTX_data_scene(C)) && ID_IS_EDITABLE(ob) && ID_IS_EDITABLE(mesh) &&
         !ID_IS_OVERRIDE_LIBRARY(ob) && !ID_IS_OVERRIDE_LIBRARY(mesh) && mesh->id.us == 1 &&
         !mesh->key && !mesh->symmetry && BKE_editmesh_from_object(ob)->selectmode == SCE_SELECT_FACE &&
         bm->totfacesel > 0 && !CustomData_has_layer(&bm->ldata, CD_MDISPS) &&
         !CustomData_has_layer(&bm->ldata, CD_GRID_PAINT_MASK);
}

struct Cap {
  BMFace *face;
  float normal[3];
};

static bool valid_face(BMFace *face, float normal[3])
{
  if (face->len < 3 || BM_elem_flag_test(face, BM_ELEM_HIDDEN)) {
    return false;
  }
  BMIter iter;
  BMLoop *l;
  BM_ITER_ELEM (l, &iter, face, BM_LOOPS_OF_FACE) {
    const float len_sq = len_squared_v3v3(l->v->co, l->next->v->co);
    if (!(len_sq > 0.0f) || !std::isfinite(len_sq)) {
      return false;
    }
  }
  const float area = BM_face_calc_normal(face, normal);
  return area > 0.0f && std::isfinite(area) && is_finite_v3(normal);
}

/* Inset splits the entire vertex fan at the boundary. Unrelated hidden islands are fine. */
static bool visible_fan(BMVert *v)
{
  if (BM_elem_flag_test(v, BM_ELEM_HIDDEN) || !BM_vert_is_manifold(v)) {
    return false;
  }
  BMIter iter;
  BMEdge *edge;
  BM_ITER_ELEM (edge, &iter, v, BM_EDGES_OF_VERT) {
    if (BM_elem_flag_test(edge, BM_ELEM_HIDDEN) ||
        (!BM_edge_is_boundary(edge) && !BM_edge_is_contiguous(edge)) ||
        BM_elem_flag_test(edge->l->f, BM_ELEM_HIDDEN) ||
        BM_elem_flag_test(edge->l->radial_next->f, BM_ELEM_HIDDEN))
    {
      return false;
    }
  }
  return true;
}

static bool plan_caps(BMesh *bm, const bool together, Vector<Cap> &caps, int64_t &walls)
{
  Set<BMFace *> visited;
  Set<BMVert *> checked, boundary;
  Vector<BMFace *> pending;
  BMIter iter;
  BMFace *start;
  BM_ITER_MESH (start, &iter, bm, BM_FACES_OF_MESH) {
    if (!BM_elem_flag_test(start, BM_ELEM_SELECT) || !visited.add(start)) {
      continue;
    }
    const int64_t before = walls;
    pending.append(start);
    while (!pending.is_empty()) {
      Cap cap{};
      cap.face = pending.pop_last();
      if (!valid_face(cap.face, cap.normal)) {
        return false;
      }
      caps.append(cap);
      BMIter loops;
      BMLoop *l;
      BM_ITER_ELEM (l, &loops, cap.face, BM_LOOPS_OF_FACE) {
        if (checked.add(l->v) && !visible_fan(l->v)) {
          return false;
        }
        BMFace *other = l->radial_next->f;
        if (together && other != cap.face && BM_elem_flag_test(other, BM_ELEM_SELECT)) {
          if (visited.add(other)) {
            pending.append(other);
          }
          continue;
        }
        /* Consistent winding gives exactly one outgoing boundary edge per vertex.
         * Reject pinched rings, including separate selections that touch at just a point. */
        if (together && !boundary.add(l->v)) {
          return false;
        }
        walls++;
      }
    }
    if (before == walls) {
      return false;
    }
  }
  return !caps.is_empty() && caps.size() == bm->totfacesel;
}

static bool inset_walls(BMesh *bm,
                        wmOperator *op,
                        const bool together,
                        const float offset,
                        const float depth,
                        Vector<BMFace *> &sides)
{
  BMOperator inset;
  /* Signed thickness keeps the selected side as the cap. Outset would invert this mask.
   * Keep the cap's corner data and let BMesh copy it down the side walls. */
  const char *format = together ?
      "inset_region faces=%hf use_boundary=%b use_even_offset=%b use_relative_offset=%b "
      "use_interpolate=%b thickness=%f depth=%f use_outset=%b use_edge_rail=%b" :
      "inset_individual faces=%hf use_even_offset=%b use_relative_offset=%b "
      "use_interpolate=%b thickness=%f depth=%f";
  const bool init = together ?
      EDBM_op_init(bm, &inset, op, format, BM_ELEM_SELECT, true, true, false, false,
                   offset, depth, false, false) :
      EDBM_op_init(bm, &inset, op, format, BM_ELEM_SELECT, true, false, false, offset, depth);
  if (!init) {
    return false;
  }
  BMO_op_exec(bm, &inset);
  BMOIter iter;
  BMFace *face;
  BMO_ITER (face, &iter, inset.slots_out, "faces.out", BM_FACE) {
    sides.append(face);
  }
  const bool clean = !BMO_error_get(bm, nullptr, nullptr, nullptr);
  return EDBM_op_finish(bm, &inset, op, false) && clean;
}

static bool valid_wall(BMFace *face)
{
  float normal[3];
  if (face->len != 4 || !valid_face(face, normal)) {
    return false;
  }
  /* An excessive inset can turn a cap inside out, even preserving its normal.
   * Reject folded and collapsed quads at each of their four corners. */
  BMIter iter;
  BMLoop *l;
  BM_ITER_ELEM (l, &iter, face, BM_LOOPS_OF_FACE) {
    float a[3], b[3], cross[3];
    sub_v3_v3v3(a, l->next->v->co, l->v->co);
    sub_v3_v3v3(b, l->prev->v->co, l->v->co);
    cross_v3_v3v3(cross, a, b);
    if (!is_finite_v3(cross) || !(dot_v3v3(cross, normal) > 0.0f)) {
      return false;
    }
  }
  return true;
}

static bool divide_walls(BMesh *bm,
                         const Vector<Cap> &caps,
                         const Vector<BMFace *> &sides,
                         const int divisions)
{
  Set<BMVert *> top;
  for (const Cap &cap : caps) {
    float normal[3];
    if (!valid_face(cap.face, normal) || !(dot_v3v3(normal, cap.normal) > 0.0f)) {
      return false;
    }
    BMIter iter;
    BMVert *v;
    BM_ITER_ELEM (v, &iter, cap.face, BM_VERTS_OF_FACE) {
      top.add(v);
    }
  }

  Set<BMEdge *> rails;
  for (BMFace *side : sides) {
    if (!valid_wall(side)) {
      return false;
    }
    int corners = 0, crossings = 0;
    BMIter iter;
    BMLoop *l;
    BM_ITER_ELEM (l, &iter, side, BM_LOOPS_OF_FACE) {
      const bool on_top = top.contains(l->v);
      corners += int(on_top);
      if (on_top != top.contains(l->next->v)) {
        if (!BM_edge_is_contiguous(l->e)) {
          return false;
        }
        rails.add(l->e);
        crossings++;
      }
    }
    if (corners != 2 || crossings != 2) {
      return false;
    }
  }
  if (rails.size() != sides.size()) {
    return false;
  }
  if (divisions == 1) {
    return true;
  }

  /* Two opposite rails per wall, each shared by exactly two walls. No cap edge is cut. */
  EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
  for (BMEdge *edge : rails) {
    BM_edge_select_set(bm, edge, true);
  }
  BM_mesh_esubdivide(bm,
                     BM_ELEM_SELECT,
                     0.0f,
                     SUBD_FALLOFF_LIN,
                     false,
                     0.0f,
                     0.0f,
                     divisions - 1,
                     SUBDIV_SELECT_LOOPCUT,
                     SUBD_CORNER_PATH,
                     false,
                     true,
                     true,
                     0);
  if (BMO_error_get(bm, nullptr, nullptr, nullptr)) {
    BMO_error_clear(bm);
    return false;
  }

  /* The loop-cut output consists of the new transverse edges, not the split rails. */
  Set<BMFace *> children;
  BMIter iter;
  BMEdge *edge;
  int count = 0;
  BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
    if (!BM_elem_flag_test(edge, BM_ELEM_SELECT)) {
      continue;
    }
    if (!BM_edge_is_contiguous(edge)) {
      return false;
    }
    count++;
    for (BMFace *child : {edge->l->f, edge->l->radial_next->f}) {
      if (children.add(child) && !valid_wall(child)) {
        return false;
      }
    }
  }
  return count == sides.size() * (divisions - 1) && children.size() == sides.size() * divisions;
}

static wmOperatorStatus extrude_faces_exec(bContext *C, wmOperator *op)
{
  if (!extrude_faces_poll(C)) {
    return OPERATOR_CANCELLED;
  }
  Object *ob = CTX_data_edit_object(C);
  const Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode(
      *CTX_data_main(C), CTX_data_scene(C), CTX_data_view_layer(C), nullptr);
  if (objects.size() != 1 || objects.first() != ob) {
    BKE_report(op->reports, RPT_WARNING, "Use a single editable mesh in Face Select mode");
    return OPERATOR_CANCELLED;
  }
  const float depth = RNA_float_get(op->ptr, "thickness");
  const float offset = RNA_float_get(op->ptr, "offset");
  const int divisions = RNA_int_get(op->ptr, "divisions");
  const bool together = RNA_boolean_get(op->ptr, "keep_faces_together");
  if (!std::isfinite(depth) || !std::isfinite(offset) || (depth == 0.0f && offset == 0.0f) ||
      divisions < 1 || divisions > 64)
  {
    BKE_report(op->reports, RPT_WARNING, "Set a non-zero thickness or offset");
    return OPERATOR_CANCELLED;
  }

  BMEditMesh *em = BKE_editmesh_from_object(ob);
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  Vector<Cap> caps;
  int64_t walls = 0;
  if (!plan_caps(bm, together, caps, walls)) {
    BKE_report(op->reports, RPT_WARNING, "Use visible manifold faces with an open region boundary");
    return OPERATOR_CANCELLED;
  }
  const int64_t added = walls * divisions;
  constexpr int64_t max_count = std::numeric_limits<int>::max();
  if (added > 100000 || bm->totvert + added > max_count || bm->totedge + 2 * added > max_count ||
      bm->totface + added > max_count || bm->totloop + 4 * added > max_count)
  {
    BKE_report(op->reports, RPT_WARNING, "Reduce the extrusion boundary or number of divisions");
    return OPERATOR_CANCELLED;
  }

  const int64_t verts = bm->totvert + added;
  const int64_t edges = bm->totedge + 2 * added;
  const int64_t faces = bm->totface + added;
  const int64_t loops = bm->totloop + 4 * added;
  BMFace *active = bm->act_face && BM_elem_flag_test(bm->act_face, BM_ELEM_SELECT) ?
                       bm->act_face :
                       caps.first().face;
  BMBackup backup = EDBM_redo_state_store(bm);
  BM_select_history_clear(bm);
  BM_mesh_normals_update(bm);
  Vector<BMFace *> sides;
  const bool ok = inset_walls(bm, op, together, offset, depth, sides) && sides.size() == walls &&
                  divide_walls(bm, caps, sides, divisions) && bm->totvert == verts &&
                  bm->totedge == edges && bm->totface == faces && bm->totloop == loops;
  if (ok) {
    EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
    for (const Cap &cap : caps) {
      BM_face_select_set(bm, cap.face, true);
    }
    EDBM_selectmode_flush(bm, em->selectmode);
    BM_mesh_active_face_set(bm, active);
    BM_select_history_store(bm, active);
    EDBM_redo_state_free(&backup);
  }
  else {
    EDBM_redo_state_restore_and_free(&backup, em, bm, false);
    BKE_report(op->reports, RPT_WARNING, "Extrusion collapsed or produced invalid sides. Mesh restored");
  }
  EDBMUpdate_Params update{};
  update.calc_looptris = true;
  update.calc_normals = true;
  update.is_destructive = true;
  EDBM_update(id_cast<Mesh *>(ob->data), &update);
  return ok ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

}  // namespace

void MESH_OT_axismeld_extrude_faces(wmOperatorType *ot)
{
  ot->name = "Extrude Faces";
  ot->description = "Extrude selected faces along local normals and subdivide the side walls";
  ot->idname = "MESH_OT_axismeld_extrude_faces";
  ot->poll = extrude_faces_poll;
  ot->exec = extrude_faces_exec;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  RNA_def_float_distance(ot->srna,
                         "thickness",
                         0.1f,
                         -1.0e6f,
                         1.0e6f,
                         "Thickness",
                         "Signed depth along local normals",
                         -10.0f,
                         10.0f);
  RNA_def_float_distance(ot->srna,
                         "offset",
                         0.0f,
                         -1.0e6f,
                         1.0e6f,
                         "Offset",
                         "Positive values inset the cap, negative values expand it",
                         -10.0f,
                         10.0f);
  RNA_def_int(ot->srna, "divisions", 1, 1, 64, "Divisions", "Segments along the side walls", 1, 64);
  RNA_def_boolean(ot->srna,
                  "keep_faces_together",
                  true,
                  "Keep Faces Together",
                  "Extrude connected regions together instead of building separate walls for each face");
}

}  // namespace blender
