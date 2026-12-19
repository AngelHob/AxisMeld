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

static bool bevel_layers(const CustomData &a, const CustomData &b)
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

static bool boundary_poll(bContext *C)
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
         bm->totfacesel <= 4096 && !CustomData_has_layer(&bm->ldata, CD_MDISPS) &&
         !CustomData_has_layer(&bm->ldata, CD_GRID_PAINT_MASK);
}

static std::string boundary_source(const Object *ob)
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

/* Work only on the private copy. The bevel BMO takes the edge buffer before
 * clearing tags and derives its endpoint vertices from exactly those edges. */
static bool boundary_bevel(BMesh *bm, const float offset, const int segments, const float profile)
{
  bm->selectmode = SCE_SELECT_FACE;
  BM_mesh_normals_update(bm);
  BM_mesh_elem_hflag_disable_all(bm, BM_EDGE, BM_ELEM_TAG, false);
  Set<BMVert *> seen, paired;
  Set<BMFace *> interior;
  Vector<BMFace *> pending;
  int count = 0;
  BMIter iter;
  BMFace *face;
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    if (!BM_elem_flag_test(face, BM_ELEM_SELECT)) {
      continue;
    }
    if (!(BM_face_calc_area(face) > 0.0f)) {
      return false;
    }
    const int count_before_face = count;
    BMLoop *loop = BM_FACE_FIRST_LOOP(face);
    do {
      BMEdge *edge = loop->e;
      if (!BM_edge_is_contiguous(edge)) {
        return false;
      }
      if (BM_elem_flag_test(loop->radial_next->f, BM_ELEM_SELECT)) {
        continue;
      }
      if (!(BM_edge_calc_length(edge) > 0.0f) || ++count > 262144 / (segments * segments)) {
        return false;
      }
      for (BMVert *v : {edge->v1, edge->v2}) {
        if (seen.add(v)) {
          if (BM_vert_is_boundary(v) || !BM_vert_is_manifold(v)) {
            return false;
          }
        }
        else if (!paired.add(v)) {
          return false;
        }
      }
      BM_elem_flag_enable(edge, BM_ELEM_TAG);
    } while ((loop = loop->next) != BM_FACE_FIRST_LOOP(face));
    if (count == count_before_face) {
      interior.add(face);
    }
    else {
      pending.append(face);
    }
  }
  if (count < 3 || seen.size() != paired.size()) {
    return false;
  }

  /* Each selected island must have a border. Reach interior faces from all rims together
   * so a valid region cannot mask a fully selected second shell. Every edge above passed
   * BM_edge_is_contiguous, hence radial_next is the unique opposite loop. */
  while (!pending.is_empty() && !interior.is_empty()) {
    BMFace *current = pending.pop_last();
    BMLoop *loop = BM_FACE_FIRST_LOOP(current);
    do {
      BMFace *neighbor = loop->radial_next->f;
      if (interior.remove(neighbor)) {
        pending.append(neighbor);
      }
    } while ((loop = loop->next) != BM_FACE_FIRST_LOOP(current));
  }
  if (!interior.is_empty()) {
    return false;
  }

  const int old_faces = bm->totface;
  BM_select_history_clear(bm);
  EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
  BMOperator bevel;
  if (!BMO_op_initf(bm,
                    &bevel,
                    BMO_FLAG_DEFAULTS,
                    "bevel geom=%he offset=%f segments=%i affect=%i offset_type=%i "
                    "profile_type=%i profile=%f clamp_overlap=%b material=%i loop_slide=%b",
                    BM_ELEM_TAG,
                    offset,
                    segments,
                    BEVEL_AFFECT_EDGES,
                    BEVEL_AMT_OFFSET,
                    BEVEL_PROFILE_SUPERELLIPSE,
                    profile,
                    true,
                    -1,
                    true))
  {
    return false;
  }
  BMO_op_exec(bm, &bevel);
  const int created = BMO_slot_buffer_len(bevel.slots_out, "faces.out");
  const bool ok = created >= count * segments && bm->totface > old_faces &&
                  !BMO_error_occurred_at_level(bm, BMO_ERROR_CANCEL) &&
                  !BMO_error_occurred_at_level(bm, BMO_ERROR_WARN) &&
                  !BMO_error_occurred_at_level(bm, BMO_ERROR_FATAL);
  if (ok) {
    EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
    BMO_slot_buffer_hflag_enable(bm, bevel.slots_out, "faces.out", BM_FACE, BM_ELEM_SELECT, true);
  }
  BMO_op_finish(bm, &bevel);
  if (!ok || bm->totfacesel != created) {
    return false;
  }
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    if (BM_elem_flag_test(face, BM_ELEM_SELECT)) {
      const float area = BM_face_calc_area(face);
      if (!(area > 0.0f) || !std::isfinite(area)) {
        return false;
      }
    }
  }
  return true;
}

static wmOperatorStatus boundary_exec(bContext *C, wmOperator *op)
{
  if (!boundary_poll(C)) {
    return OPERATOR_CANCELLED;
  }
  const ViewContext vc = em_setup_viewcontext(C);
  const auto bases = BKE_view_layer_array_from_bases_in_edit_mode(
      *vc.bmain, vc.scene, vc.view_layer, nullptr);
  const std::string source = RNA_string_get(op->ptr, "source");
  if (!vc.em || !vc.obedit || vc.obedit != vc.obact || bases.size() != 1 ||
      bases[0]->object != vc.obedit || (!source.empty() && source != boundary_source(vc.obedit)))
  {
    BKE_report(op->reports, RPT_WARNING, "Use one edit mesh and keep the face selection");
    return OPERATOR_CANCELLED;
  }
  const float offset = RNA_float_get(op->ptr, "offset");
  const int segments = RNA_int_get(op->ptr, "segments");
  const float profile = RNA_float_get(op->ptr, "profile");
  if (!(offset > 0.0f && std::isfinite(offset) && profile >= 0.0f && profile <= 1.0f) ||
      segments < 1 || segments > 32)
  {
    return OPERATOR_CANCELLED;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(vc.obedit);
  if (BM_mesh_elem_hflag_count_enabled(bm, BM_VERT | BM_EDGE | BM_FACE, BM_ELEM_HIDDEN, false)) {
    BKE_report(op->reports, RPT_WARNING, "Reveal hidden mesh elements before beveling a region");
    return OPERATOR_CANCELLED;
  }
  BMBackup staged = EDBM_redo_state_store(bm);
  BMesh *copy = staged.bmcopy;
  if (!bevel_layers(bm->vdata, copy->vdata) || !bevel_layers(bm->edata, copy->edata) ||
      !bevel_layers(bm->pdata, copy->pdata) || !bevel_layers(bm->ldata, copy->ldata))
  {
    EDBM_redo_state_free(&staged);
    BKE_report(op->reports, RPT_WARNING, "Cannot preserve the edit mesh attributes");
    return OPERATOR_CANCELLED;
  }
  if (!boundary_bevel(copy, offset, segments, profile)) {
    EDBM_redo_state_free(&staged);
    BKE_report(op->reports,
               RPT_WARNING,
               "Select faces with a closed manifold border or reduce the offset or segments");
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

static wmOperatorStatus boundary_invoke(bContext *C, wmOperator *op, const wmEvent * /*event*/)
{
  RNA_string_set(op->ptr, "source", boundary_source(CTX_data_edit_object(C)).c_str());
  return WM_operator_props_dialog_popup(C, op, 330);
}

}  // namespace

void MESH_OT_axismeld_bevel_region_boundary(wmOperatorType *ot)
{
  ot->name = "Bevel Face Boundary";
  ot->description = "Bevel the manifold perimeter of selected faces and skip shared interior edges";
  ot->idname = "MESH_OT_axismeld_bevel_region_boundary";
  ot->poll = boundary_poll;
  ot->invoke = boundary_invoke;
  ot->exec = boundary_exec;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;
  RNA_def_float_distance(ot->srna,
                         "offset",
                         0.01f,
                         0.000001f,
                         100000.0f,
                         "Offset",
                         "Local distance with overlap clamping",
                         0.0001f,
                         1.0f);
  RNA_def_int(ot->srna, "segments", 1, 1, 32, "Segments", "Segments across the bevel", 1, 8);
  RNA_def_float(ot->srna, "profile", 0.5f, 0.0f, 1.0f, "Profile", "Profile shape", 0.0f, 1.0f);
  PropertyRNA *source = RNA_def_string(ot->srna, "source", nullptr, 0, "Source", "");
  RNA_def_property_flag(source, PROP_HIDDEN | PROP_SKIP_SAVE);
}

}  // namespace blender
