/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <algorithm>
#include <cfloat>
#include <cmath>
#include <string>

#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"
#include "BLI_vector.hh"
#include "BLI_set.hh"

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
#include "ED_axismeld_sets.hh"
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

static bool mirror_layers(const CustomData &a, const CustomData &b)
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

static bool mirror_poll(bContext *C)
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
         BKE_editmesh_from_object(ob)->selectmode == SCE_SELECT_FACE && bm->totfacesel > 0 &&
         bm->totfacesel <= 4096 && !ed::mesh::set_data::has_component_data(ob->id) &&
         !CustomData_has_layer(&bm->ldata, CD_MDISPS) &&
         !CustomData_has_layer(&bm->ldata, CD_GRID_PAINT_MASK);
}

static std::string mirror_source(const Object *ob)
{
  const BMesh *bm = BKE_editmesh_bmesh_get(ob);
  std::string source = std::to_string(ob->id.session_uid) + "/" +
                       std::to_string(id_cast<const Mesh *>(ob->data)->id.session_uid) + "/" +
                       std::to_string(bm->totvert) + "/" + std::to_string(bm->totedge) + "/" +
                       std::to_string(bm->totface);
  BMIter iter;
  BMFace *face;
  int index;
  BM_ITER_MESH_INDEX (face, &iter, const_cast<BMesh *>(bm), BM_FACES_OF_MESH, index) {
    if (BM_elem_flag_test(face, BM_ELEM_SELECT)) {
      source += "/" + std::to_string(index);
    }
  }
  return source;
}

enum PlaneMode { Maximum, Minimum, Custom };

static bool mirror_unsupported(const CustomData &data)
{
  for (int i = 0; i < data.totlayer; i++) {
    const char *name = data.layers[i].name;
    if (STREQ(name, "custom_normal") || StringRef(name).startswith(".axm_")) {
      return true;
    }
  }
  return false;
}

static bool mirror_error(BMesh *bm)
{
  return BMO_error_occurred_at_level(bm, BMO_ERROR_CANCEL) ||
         BMO_error_occurred_at_level(bm, BMO_ERROR_WARN) ||
         BMO_error_occurred_at_level(bm, BMO_ERROR_FATAL);
}

/* Keep both halves in distinct open half-spaces, allowing contact on the
 * plane itself. Do not silently cut, delete or merge existing geometry. */
static bool mirror_build(BMesh *bm, int axis, int mode, float offset, bool merge)
{
  bm->selectmode = SCE_SELECT_FACE;
  BMIter iter;
  BMVert *v;
  float low = FLT_MAX, high = -FLT_MAX;
  BM_ITER_MESH (v, &iter, bm, BM_VERTS_OF_MESH) {
    if (!is_finite_v3(v->co)) {
      return false;
    }
    low = std::min(low, v->co[axis]);
    high = std::max(high, v->co[axis]);
  }
  const float plane = (mode == Maximum ? high : mode == Minimum ? low : 0.0f) + offset;
  if (!std::isfinite(2.0f * plane) || (low < plane && high > plane)) {
    return false;
  }

  Set<BMVert *> input, seam, seam_ends;
  Set<BMEdge *> edges, seam_edges;
  BMFace *face;
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    if (!BM_elem_flag_test(face, BM_ELEM_SELECT)) {
      continue;
    }
    bool off_plane = false;
    BMLoop *loop = BM_FACE_FIRST_LOOP(face);
    do {
      BMEdge *e = loop->e;
      if (input.add(loop->v) && !BM_vert_is_manifold(loop->v)) {
        return false;
      }
      if (loop->v->co[axis] == plane) {
        seam.add(loop->v);
      }
      else {
        off_plane = true;
      }
      if (edges.add(e)) {
        if ((!BM_edge_is_boundary(e) && !BM_edge_is_contiguous(e)) ||
            !(BM_edge_calc_length(e) > 0.0f))
        {
          return false;
        }
        if (merge && e->v1->co[axis] == plane && e->v2->co[axis] == plane) {
          if (!BM_edge_is_boundary(e)) {
            return false;
          }
          seam_edges.add(e);
          seam_ends.add(e->v1);
          seam_ends.add(e->v2);
        }
      }
    } while ((loop = loop->next) != BM_FACE_FIRST_LOOP(face));
    if (!off_plane || !(BM_face_calc_area(face) > 0.0f)) {
      return false;
    }
  }
  if (merge && (seam.is_empty() || seam.size() != seam_ends.size())) {
    return false;
  }

  const int wanted_faces = bm->totfacesel;
  const int final_verts = bm->totvert + input.size() - (merge ? seam.size() : 0);
  const int final_edges = bm->totedge + edges.size() - seam_edges.size();
  const int final_faces = bm->totface + wanted_faces;
  BM_select_history_clear(bm);
  BMOperator dupe;
  if (!BMO_op_initf(bm, &dupe, BMO_FLAG_DEFAULTS, "duplicate geom=%hf", BM_ELEM_SELECT)) {
    return false;
  }
  BMO_op_exec(bm, &dupe);
  BMOpSlot *map = BMO_slot_get(dupe.slots_out, "vert_map.out");
  float matrix[4][4];
  unit_m4(matrix);
  matrix[axis][axis] = -1.0f;
  matrix[3][axis] = 2.0f * plane;
  bool ok = !mirror_error(bm) && bm->totface == final_faces;
  BMOperator weld;
  if (merge) {
    BMO_op_init(bm, &weld, BMO_FLAG_DEFAULTS, "weld_verts");
  }
  for (BMVert *old : input) {
    BMVert *copy = static_cast<BMVert *>(BMO_slot_map_elem_get(map, old));
    if (!copy || input.contains(copy)) {
      ok = false;
      break;
    }
    mul_m4_v3(matrix, copy->co);
    if (!is_finite_v3(copy->co) || (old->co[axis] != plane && copy->co[axis] == plane)) {
      ok = false;
      break;
    }
    if (merge && seam.contains(old)) {
      BMO_slot_map_elem_insert(&weld, BMO_slot_get(weld.slots_in, "targetmap"), copy, old);
    }
  }
  if (ok) {
    BMOIter siter;
    BMO_ITER (face, &siter, dupe.slots_out, "geom.out", BM_FACE) {
      BM_face_normal_flip(bm, face);
    }
  }
  BMO_op_finish(bm, &dupe);
  BM_mesh_elem_hflag_disable_all(bm, BM_VERT | BM_EDGE | BM_FACE, BM_ELEM_SELECT, false);
  if (merge) {
    if (ok) {
      BMO_op_exec(bm, &weld);
    }
    BMO_op_finish(bm, &weld);
  }
  if (!ok || mirror_error(bm) || bm->totvert != final_verts || bm->totedge != final_edges ||
      bm->totface != final_faces)
  {
    return false;
  }

  /* Welding can rebuild faces. Recover newly created faces geometrically
   * only after proving the original mesh lies entirely on the other side. */
  BM_mesh_normals_update(bm);
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    bool mirrored = false;
    BMLoop *loop = BM_FACE_FIRST_LOOP(face);
    do {
      const float value = loop->v->co[axis];
      mirrored |= high <= plane ? value > plane : value < plane;
    } while ((loop = loop->next) != BM_FACE_FIRST_LOOP(face));
    if (!mirrored) {
      continue;
    }
    const float area = BM_face_calc_area(face);
    if (!(area > 0.0f) || !std::isfinite(area)) {
      return false;
    }
    do {
      if ((!BM_edge_is_boundary(loop->e) && !BM_edge_is_contiguous(loop->e)) ||
          !(BM_edge_calc_length(loop->e) > 0.0f))
      {
        return false;
      }
    } while ((loop = loop->next) != BM_FACE_FIRST_LOOP(face));
    BM_face_select_set(bm, face, true);
    bm->act_face = face;
  }
  BM_ITER_MESH (v, &iter, bm, BM_VERTS_OF_MESH) {
    if (BM_elem_flag_test(v, BM_ELEM_SELECT) && !BM_vert_is_manifold(v)) {
      return false;
    }
  }
  return bm->totfacesel == wanted_faces;
}

static wmOperatorStatus mirror_exec(bContext *C, wmOperator *op)
{
  if (!mirror_poll(C)) {
    return OPERATOR_CANCELLED;
  }
  const ViewContext vc = em_setup_viewcontext(C);
  const auto bases = BKE_view_layer_array_from_bases_in_edit_mode(
      *vc.bmain, vc.scene, vc.view_layer, nullptr);
  const std::string source = RNA_string_get(op->ptr, "source");
  if (!vc.em || !vc.obedit || vc.obedit != vc.obact || bases.size() != 1 ||
      bases[0]->object != vc.obedit || (!source.empty() && source != mirror_source(vc.obedit)))
  {
    BKE_report(op->reports, RPT_WARNING, "Use one edit mesh and keep the face selection");
    return OPERATOR_CANCELLED;
  }
  const int axis = RNA_enum_get(op->ptr, "axis");
  const int mode = RNA_enum_get(op->ptr, "plane");
  const float offset = RNA_float_get(op->ptr, "offset");
  const bool merge = RNA_boolean_get(op->ptr, "merge");
  if (axis < 0 || axis > 2 || mode < Maximum || mode > Custom || !std::isfinite(offset)) {
    return OPERATOR_CANCELLED;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(vc.obedit);
  if (BM_mesh_elem_hflag_count_enabled(bm, BM_VERT | BM_EDGE | BM_FACE, BM_ELEM_HIDDEN, false)) {
    BKE_report(op->reports, RPT_WARNING, "Reveal hidden mesh elements before mirroring faces");
    return OPERATOR_CANCELLED;
  }
  BMBackup staged = EDBM_redo_state_store(bm);
  BMesh *copy = staged.bmcopy;
  if (!mirror_layers(bm->vdata, copy->vdata) || !mirror_layers(bm->edata, copy->edata) ||
      !mirror_layers(bm->pdata, copy->pdata) || !mirror_layers(bm->ldata, copy->ldata))
  {
    EDBM_redo_state_free(&staged);
    BKE_report(op->reports, RPT_WARNING, "Cannot preserve the edit mesh attributes");
    return OPERATOR_CANCELLED;
  }
  if (mirror_unsupported(bm->vdata) || mirror_unsupported(bm->edata) ||
      mirror_unsupported(bm->pdata) || mirror_unsupported(bm->ldata) ||
      !mirror_build(copy, axis, mode, offset, merge))
  {
    EDBM_redo_state_free(&staged);
    BKE_report(op->reports,
               RPT_WARNING,
               "Use an untracked mesh on one side of the plane without custom normals; "
               "avoid coplanar faces and merge only exact open seams");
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

static wmOperatorStatus mirror_invoke(bContext *C, wmOperator *op, const wmEvent * /*event*/)
{
  RNA_string_set(op->ptr, "source", mirror_source(CTX_data_edit_object(C)).c_str());
  return WM_operator_props_dialog_popup(C, op, 330);
}

}  // namespace

void MESH_OT_axismeld_mirror_faces(wmOperatorType *ot)
{
  static const EnumPropertyItem axes[] = {
      {0, "X", 0, "X", "Local X"},
      {1, "Y", 0, "Y", "Local Y"},
      {2, "Z", 0, "Z", "Local Z"},
      {0, nullptr, 0, nullptr, nullptr},
  };
  static const EnumPropertyItem planes[] = {
      {Maximum, "MAX", 0, "Maximum", "Maximum coordinate of the entire edit mesh"},
      {Minimum, "MIN", 0, "Minimum", "Minimum coordinate of the entire edit mesh"},
      {Custom, "CUSTOM", 0, "Local Origin", "Offset specifies the local plane position"},
      {0, nullptr, 0, nullptr, nullptr},
  };
  ot->name = "Mirror Faces";
  ot->description = "Duplicate selected faces across a local plane and reverse their winding";
  ot->idname = "MESH_OT_axismeld_mirror_faces";
  ot->poll = mirror_poll;
  ot->invoke = mirror_invoke;
  ot->exec = mirror_exec;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;
  RNA_def_enum(ot->srna, "axis", axes, 0, "Axis", "Local reflection axis");
  RNA_def_enum(ot->srna, "plane", planes, Maximum, "Plane Reference", "Base coordinate for offset");
  RNA_def_float_distance(ot->srna,
                         "offset",
                         0.0f,
                         -1e10f,
                         1e10f,
                         "Plane Offset",
                         "Signed local distance from the reference plane",
                         -10.0f,
                         10.0f);
  RNA_def_boolean(ot->srna,
                  "merge",
                  false,
                  "Merge Open Seam",
                  "Weld only mirrored vertices exactly on an open seam at the mirror plane");
  PropertyRNA *source = RNA_def_string(ot->srna, "source", nullptr, 0, "Source", "");
  RNA_def_property_flag(source, PROP_HIDDEN | PROP_SKIP_SAVE);
}

}  // namespace blender
