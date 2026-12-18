/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <cmath>
#include <string>

#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"
#include "BLI_vector.hh"

#include "DNA_layer_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_view3d_types.h"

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
#include "ED_view3d.hh"
#include "RNA_access.hh"
#include "RNA_define.hh"
#include "RNA_types.hh"
#include "WM_api.hh"
#include "WM_types.hh"

#include "bmesh.hh"
#include "mesh_intern.hh"

namespace blender {
namespace {

static bool vertex_faces_poll(bContext *C)
{
  if (!ED_operator_editmesh_region_view3d(C)) {
    return false;
  }
  const View3D *view = CTX_wm_view3d(C);
  Object *ob = CTX_data_edit_object(C);
  const Mesh *mesh = id_cast<Mesh *>(ob->data);
  const BMesh *bm = BKE_editmesh_bmesh_get(ob);
  return view && !view->localvd && !ed::mesh::isolate::active_session(view) && !mesh->key &&
         mesh->id.us == 1 && ID_IS_EDITABLE(ob) && ID_IS_EDITABLE(CTX_data_scene(C)) &&
         ID_IS_EDITABLE(mesh) && !ID_IS_OVERRIDE_LIBRARY(ob) && !ID_IS_OVERRIDE_LIBRARY(mesh) &&
         BKE_editmesh_from_object(ob)->selectmode == SCE_SELECT_VERTEX && bm->totvertsel > 0 &&
         bm->totvertsel <= 4096 && !bm->totedgesel && !bm->totfacesel &&
         !CustomData_has_layer(&bm->ldata, CD_MDISPS) &&
         !CustomData_has_layer(&bm->ldata, CD_GRID_PAINT_MASK);
}

static std::string vertex_faces_source(const Object *ob)
{
  const BMesh *bm = BKE_editmesh_bmesh_get(ob);
  std::string source = std::to_string(ob->id.session_uid) + "/" +
                       std::to_string(id_cast<const Mesh *>(ob->data)->id.session_uid) + "/" +
                       std::to_string(bm->totvert) + "/" + std::to_string(bm->totedge) + "/" +
                       std::to_string(bm->totface);
  BMIter iter;
  BMVert *v;
  int index;
  /* The legacy BMesh iterator lacks a const overload. */
  BM_ITER_MESH_INDEX (v, &iter, const_cast<BMesh *>(bm), BM_VERTS_OF_MESH, index) {
    if (BM_elem_flag_test(v, BM_ELEM_SELECT)) {
      source += "/" + std::to_string(index);
    }
  }
  return source;
}

/* The projected fan must face forward consistently around the normal. Reject a
 * shared face even for non-neighboring tips, so each fan can be built independently. */
static int vertex_faces_valence(BMVert *tip, const float width)
{
  if (BM_elem_flag_test(tip, BM_ELEM_HIDDEN) || !BM_vert_is_manifold(tip) ||
      BM_vert_is_boundary(tip) || !(len_squared_v3(tip->no) > 0.99f))
  {
    return 0;
  }
  BMIter iter;
  BMEdge *edge;
  int count = 0;
  BM_ITER_ELEM (edge, &iter, tip, BM_EDGES_OF_VERT) {
    const float length = BM_edge_calc_length(edge);
    if (!BM_edge_is_contiguous(edge) || !std::isfinite(length) || !(length > 2.0f * width) ||
        ++count > 64)
    {
      return 0;
    }
  }
  BMFace *face;
  BM_ITER_ELEM (face, &iter, tip, BM_FACES_OF_VERT) {
    if (face->len > 64 || BM_elem_flag_test(face, BM_ELEM_HIDDEN) ||
        !(dot_v3v3(face->no, tip->no) > 0.01f))
    {
      return 0;
    }
    BMIter corners;
    BMLoop *l;
    BM_ITER_ELEM (l, &corners, face, BM_LOOPS_OF_FACE) {
      if (BM_elem_flag_test(l->v, BM_ELEM_HIDDEN) || BM_elem_flag_test(l->e, BM_ELEM_HIDDEN) ||
          (l->v != tip && BM_elem_flag_test(l->v, BM_ELEM_SELECT)) || !BM_loop_is_convex(l))
      {
        return 0;
      }
    }
  }
  return count >= 3 ? count : 0;
}

static bool vertex_faces_fan(BMesh *bm, BMVert *tip, float width, float length, int divisions)
{
  float destination[3];
  madd_v3_v3v3fl(destination, tip->co, tip->no, length);
  if (!is_finite_v3(destination) || !(len_squared_v3v3(destination, tip->co) > 0.0f)) {
    return false;
  }

  for (int remaining = divisions; remaining > 0; remaining--) {
    BMIter iter;
    BMEdge *edge;
    Vector<BMEdge *, 8> spokes;
    BM_ITER_ELEM (edge, &iter, tip, BM_EDGES_OF_VERT) {
      spokes.append(edge);
    }
    for (BMEdge *spoke : spokes) {
      /* First cut the base in the original faces. Subsequent cuts subdivide
       * only the triangle fan, from the base toward the already displaced tip. */
      const float factor = remaining == divisions ? width / BM_edge_calc_length(spoke) :
                                                   float(remaining) / float(remaining + 1);
      BMVert *v = BM_edge_split(bm, spoke, tip, nullptr, factor);
      if (!v || BM_elem_flag_test(v, BM_ELEM_SELECT)) {
        return false;
      }
    }
    Vector<BMLoop *, 8> corners;
    BMLoop *l;
    BM_ITER_ELEM (l, &iter, tip, BM_LOOPS_OF_VERT) {
      corners.append(l);
    }
    if (corners.size() != spokes.size()) {
      return false;
    }
    for (BMLoop *corner : corners) {
      if (!BM_face_split(bm, corner->f, corner->prev, corner->next, nullptr, nullptr, false)) {
        return false;
      }
    }
    if (remaining == divisions) {
      copy_v3_v3(tip->co, destination);
    }
    for (BMEdge *spoke : spokes) {
      if (!BM_edge_is_contiguous(spoke) || !(BM_edge_calc_length(spoke) > 0.0f)) {
        return false;
      }
    }
    BM_ITER_ELEM (l, &iter, tip, BM_LOOPS_OF_VERT) {
      const BMFace *side = l->next->radial_next->f;
      float normal[3];
      if (l->f->len != 3 || side == l->f || !(BM_face_calc_normal(l->f, normal) > 0.0f) ||
          !(dot_v3v3(normal, tip->no) > 0.0f) || !(BM_face_calc_normal(side, normal) > 0.0f) ||
          !(dot_v3v3(normal, tip->no) > 0.0f))
      {
        return false;
      }
    }
  }
  return BM_vert_is_manifold(tip);
}

static bool vertex_faces_build(BMesh *bm, const float width, const float length, const int divisions)
{
  const int vertices = bm->totvert, edges = bm->totedge, faces = bm->totface;
  BM_mesh_normals_update(bm);
  Vector<BMVert *> tips;
  int added = 0;
  BMIter iter;
  BMVert *tip;
  BM_ITER_MESH (tip, &iter, bm, BM_VERTS_OF_MESH) {
    if (BM_elem_flag_test(tip, BM_ELEM_SELECT)) {
      const int count = vertex_faces_valence(tip, width);
      if (!count || added + count * divisions > 262144) {
        return false;
      }
      added += count * divisions;
      tips.append(tip);
    }
  }
  if (tips.is_empty() || tips.size() != bm->totvertsel) {
    return false;
  }
  for (BMVert *v : tips) {
    if (!vertex_faces_fan(bm, v, width, length, divisions)) {
      return false;
    }
  }
  return bm->totvert == vertices + added && bm->totedge == edges + 2 * added &&
         bm->totface == faces + added && bm->totvertsel == tips.size();
}

/* As for shift-extrude, never publish a staging copy that dropped a custom layer.
 * Python element wrappers are transient and cannot survive topology edits. */
static bool vertex_faces_layers(const CustomData &a, const CustomData &b)
{
  int j = 0;
  for (int i = 0; i < a.totlayer; i++) {
    const CustomDataLayer &src = a.layers[i];
    if (src.type == CD_BM_ELEM_PYPTR) {
      continue;
    }
    while (j < b.totlayer && b.layers[j].type == CD_BM_ELEM_PYPTR) {
      j++;
    }
    if (j == b.totlayer) {
      return false;
    }
    const CustomDataLayer &dst = b.layers[j++];
    if (src.type != dst.type || src.flag != dst.flag || src.uid != dst.uid ||
        src.active != dst.active || src.active_rnd != dst.active_rnd || !STREQ(src.name, dst.name))
    {
      return false;
    }
  }
  return true;
}

static wmOperatorStatus vertex_faces_exec(bContext *C, wmOperator *op)
{
  if (!vertex_faces_poll(C)) {
    return OPERATOR_CANCELLED;
  }
  const ViewContext vc = em_setup_viewcontext(C);
  const auto bases = BKE_view_layer_array_from_bases_in_edit_mode(
      *vc.bmain, vc.scene, vc.view_layer, nullptr);
  const std::string source = RNA_string_get(op->ptr, "source");
  if (!vc.em || !vc.obedit || vc.obedit != vc.obact || bases.size() != 1 ||
      bases[0]->object != vc.obedit || (!source.empty() && source != vertex_faces_source(vc.obedit)))
  {
    BKE_report(op->reports, RPT_WARNING, "Use a single edit mesh and keep the vertex selection");
    return OPERATOR_CANCELLED;
  }
  const float width = RNA_float_get(op->ptr, "width");
  const float length = RNA_float_get(op->ptr, "length");
  const int divisions = RNA_int_get(op->ptr, "divisions");
  if (!(width > 0.0f && length > 0.0f) || !std::isfinite(width) || !std::isfinite(length) ||
      divisions < 1 || divisions > 32)
  {
    return OPERATOR_CANCELLED;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(vc.obedit);
  BMBackup staged = EDBM_redo_state_store(bm);
  BMesh *copy = staged.bmcopy;
  if (!vertex_faces_layers(bm->vdata, copy->vdata) ||
      !vertex_faces_layers(bm->edata, copy->edata) ||
      !vertex_faces_layers(bm->pdata, copy->pdata) ||
      !vertex_faces_layers(bm->ldata, copy->ldata))
  {
    EDBM_redo_state_free(&staged);
    BKE_report(op->reports, RPT_WARNING, "Cannot preserve the edit mesh attributes");
    return OPERATOR_CANCELLED;
  }
  if (!vertex_faces_build(copy, width, length, divisions)) {
    EDBM_redo_state_free(&staged);
    BKE_report(op->reports,
               RPT_WARNING,
               "Select separate interior vertices with visible convex faces; use a width below "
               "half the shortest incident edge and reduce divisions");
    return OPERATOR_CANCELLED;
  }
  EDBM_redo_state_restore_and_free(&staged, vc.em, bm, false);
  EDBMUpdate_Params params{};
  params.calc_looptris = true;
  params.calc_normals = true;
  params.is_destructive = true;
  EDBM_update(id_cast<Mesh *>(vc.obedit->data), &params);
  return OPERATOR_FINISHED;
}

static wmOperatorStatus vertex_faces_invoke(bContext *C, wmOperator *op, const wmEvent * /*event*/)
{
  RNA_string_set(op->ptr, "source", vertex_faces_source(CTX_data_edit_object(C)).c_str());
  return WM_operator_props_dialog_popup(C, op, 330);
}

}  // namespace

void MESH_OT_axismeld_extrude_vertex_faces(wmOperatorType *ot)
{
  ot->name = "Extrude Vertex";
  ot->description = "Move separate interior vertices along their normals with connected side faces";
  ot->idname = "MESH_OT_axismeld_extrude_vertex_faces";
  ot->poll = vertex_faces_poll;
  ot->invoke = vertex_faces_invoke;
  ot->exec = vertex_faces_exec;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;
  RNA_def_float_distance(ot->srna,
                         "width",
                         0.1f,
                         0.000001f,
                         100000.0f,
                         "Width",
                         "Base cut distance on each incident edge in local coordinates",
                         0.0001f,
                         1.0f);
  RNA_def_float_distance(ot->srna,
                         "length",
                         0.2f,
                         0.000001f,
                         100000.0f,
                         "Length",
                         "Distance along the original vertex normal in local coordinates",
                         0.0001f,
                         2.0f);
  RNA_def_int(ot->srna, "divisions", 1, 1, 32, "Divisions", "Sections from base to tip", 1, 8);
  PropertyRNA *source = RNA_def_string(ot->srna, "source", nullptr, 0, "Source", "");
  RNA_def_property_flag(source, PROP_HIDDEN | PROP_SKIP_SAVE);
}

}  // namespace blender
