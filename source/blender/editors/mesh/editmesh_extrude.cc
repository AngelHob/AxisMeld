/* SPDX-FileCopyrightText: 2004 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <algorithm>
#include <cmath>
#include <memory>

#include "MEM_guardedalloc.h"
#include "DNA_mesh_types.h"
#include "DNA_modifier_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_userdef_types.h"
#include "DNA_view3d_types.h"

#include "BLI_listbase.hh"
#include "BLI_math_constants.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_rotation_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_set.hh"
#include "BLI_string.hh"
#include "BLI_vector.hh"

#include "BKE_context.hh"
#include "BKE_customdata.hh"
#include "BKE_editmesh.hh"
#include "BKE_global.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_library.hh"
#include "BKE_object_types.hh"
#include "BKE_report.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "WM_api.hh"
#include "WM_types.hh"

#include "ED_axismeld_isolate.hh"
#include "ED_mesh.hh"
#include "ED_screen.hh"
#include "ED_transform.hh"
#include "ED_view3d.hh"

#include "bmesh.hh"
#include "editmesh_axismeld_shift_border.hh"
#include "editmesh_axismeld_shift_region.hh"
#include "mesh_intern.hh" /* own include */

namespace blender {

/* -------------------------------------------------------------------- */
/** \name Extrude Internal Utilities
 * \{ */

static void edbm_extrude_edge_exclude_mirror(Object *obedit,
                                             const char hflag,
                                             BMOperator *op,
                                             BMOpSlot *slot_edges_exclude)
{
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(obedit);

  /* If a mirror modifier with clipping is on, we need to adjust some
   * of the cases above to handle edges on the line of symmetry.
   */
  for (ModifierData &md : obedit->modifiers) {
    if ((md.type == eModifierType_Mirror) && (md.mode & eModifierMode_Realtime)) {
      MirrorModifierData *mmd = reinterpret_cast<MirrorModifierData *>(&md);

      if (mmd->flag & MOD_MIR_CLIPPING) {
        BMIter iter;
        BMEdge *edge;

        float mtx[4][4];
        if (mmd->mirror_ob) {
          float imtx[4][4];
          invert_m4_m4(imtx, mmd->mirror_ob->object_to_world().ptr());
          mul_m4_m4m4(mtx, imtx, obedit->object_to_world().ptr());
        }

        BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
          if (BM_elem_flag_test(edge, hflag) && BM_edge_is_boundary(edge) &&
              BM_elem_flag_test(edge->l->f, hflag))
          {
            float co1[3], co2[3];

            copy_v3_v3(co1, edge->v1->co);
            copy_v3_v3(co2, edge->v2->co);

            if (mmd->mirror_ob) {
              mul_v3_m4v3(co1, mtx, co1);
              mul_v3_m4v3(co2, mtx, co2);
            }

            if (mmd->flag & MOD_MIR_AXIS_X) {
              if ((fabsf(co1[0]) < mmd->tolerance) && (fabsf(co2[0]) < mmd->tolerance)) {
                BMO_slot_map_empty_insert(op, slot_edges_exclude, edge);
              }
            }
            if (mmd->flag & MOD_MIR_AXIS_Y) {
              if ((fabsf(co1[1]) < mmd->tolerance) && (fabsf(co2[1]) < mmd->tolerance)) {
                BMO_slot_map_empty_insert(op, slot_edges_exclude, edge);
              }
            }
            if (mmd->flag & MOD_MIR_AXIS_Z) {
              if ((fabsf(co1[2]) < mmd->tolerance) && (fabsf(co2[2]) < mmd->tolerance)) {
                BMO_slot_map_empty_insert(op, slot_edges_exclude, edge);
              }
            }
          }
        }
      }
    }
  }
}

/* individual face extrude */
/* will use vertex normals for extrusion directions, so *nor is unaffected */
static bool edbm_extrude_discrete_faces(BMesh *bm, wmOperator *op, const char hflag)
{
  BMOIter siter;
  BMIter liter;
  BMFace *f;
  BMLoop *l;
  BMOperator bmop;

  EDBM_op_init(
      bm, &bmop, op, "extrude_discrete_faces faces=%hf use_select_history=%b", hflag, true);

  /* deselect original verts */
  EDBM_flag_disable_all(bm, BM_ELEM_SELECT);

  BMO_op_exec(bm, &bmop);

  BMO_ITER (f, &siter, bmop.slots_out, "faces.out", BM_FACE) {
    BM_face_select_set(bm, f, true);

    /* set face vertex normals to face normal */
    BM_ITER_ELEM (l, &liter, f, BM_LOOPS_OF_FACE) {
      copy_v3_v3(l->v->no, f->no);
    }
  }

  if (!EDBM_op_finish(bm, &bmop, op, true)) {
    return false;
  }

  return true;
}

bool EDBM_extrude_edges_indiv(BMesh *bm,
                              wmOperator *op,
                              const char hflag,
                              const bool use_normal_flip)
{
  BMOperator bmop;

  EDBM_op_init(bm,
               &bmop,
               op,
               "extrude_edge_only edges=%he use_normal_flip=%b use_select_history=%b",
               hflag,
               use_normal_flip,
               true);

  /* deselect original verts */
  BM_SELECT_HISTORY_BACKUP(bm);
  EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
  BM_SELECT_HISTORY_RESTORE(bm);

  BMO_op_exec(bm, &bmop);
  BMO_slot_buffer_hflag_enable(
      bm, bmop.slots_out, "geom.out", BM_VERT | BM_EDGE, BM_ELEM_SELECT, true);

  if (!EDBM_op_finish(bm, &bmop, op, true)) {
    return false;
  }

  return true;
}

/* extrudes individual vertices */
static bool edbm_extrude_verts_indiv(BMesh *bm, wmOperator *op, const char hflag)
{
  BMOperator bmop;

  EDBM_op_init(bm, &bmop, op, "extrude_vert_indiv verts=%hv use_select_history=%b", hflag, true);

  /* deselect original verts */
  BMO_slot_buffer_hflag_disable(bm, bmop.slots_in, "verts", BM_VERT, BM_ELEM_SELECT, true);

  BMO_op_exec(bm, &bmop);
  BMO_slot_buffer_hflag_enable(bm, bmop.slots_out, "verts.out", BM_VERT, BM_ELEM_SELECT, true);

  if (!EDBM_op_finish(bm, &bmop, op, true)) {
    return false;
  }

  return true;
}

static char edbm_extrude_htype_from_em_select(BMesh *bm, const short selectmode)
{
  char htype = BM_ALL_NOLOOP;

  if (selectmode & SCE_SELECT_VERTEX) {
    /* pass */
  }
  else if (selectmode & SCE_SELECT_EDGE) {
    htype &= ~BM_VERT;
  }
  else {
    htype &= ~(BM_VERT | BM_EDGE);
  }

  if (bm->totedgesel == 0) {
    htype &= ~(BM_EDGE | BM_FACE);
  }
  else if (bm->totfacesel == 0) {
    htype &= ~BM_FACE;
  }

  return htype;
}

static bool edbm_extrude_ex(Object *obedit,
                            char htype,
                            const char hflag,
                            const bool use_normal_flip,
                            const bool use_dissolve_ortho_edges,
                            const bool use_mirror,
                            const bool use_select_history)
{
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(obedit);
  BMOIter siter;
  BMOperator extop;
  BMElem *ele;

  /* needed to remove the faces left behind */
  if (htype & BM_FACE) {
    htype |= BM_EDGE;
  }

  BMO_op_init(bm, &extop, BMO_FLAG_DEFAULTS, "extrude_face_region");
  BMO_slot_bool_set(extop.slots_in, "use_normal_flip", use_normal_flip);
  BMO_slot_bool_set(extop.slots_in, "use_dissolve_ortho_edges", use_dissolve_ortho_edges);
  BMO_slot_bool_set(extop.slots_in, "use_select_history", use_select_history);
  BMO_slot_buffer_from_enabled_hflag(bm, &extop, extop.slots_in, "geom", htype, hflag);

  if (use_mirror) {
    BMOpSlot *slot_edges_exclude;
    slot_edges_exclude = BMO_slot_get(extop.slots_in, "edges_exclude");

    edbm_extrude_edge_exclude_mirror(obedit, hflag, &extop, slot_edges_exclude);
  }

  BM_SELECT_HISTORY_BACKUP(bm);
  EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
  BM_SELECT_HISTORY_RESTORE(bm);

  BMO_op_exec(bm, &extop);

  BMO_ITER (ele, &siter, extop.slots_out, "geom.out", BM_ALL_NOLOOP) {
    BM_elem_select_set(bm, ele, true);
  }

  BMO_op_finish(bm, &extop);

  return true;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Extrude Repeat Operator
 * \{ */

static wmOperatorStatus edbm_extrude_repeat_exec(bContext *C, wmOperator *op)
{

  PropertyRNA *prop = RNA_struct_find_property(op->ptr, "offset");
  const int steps = RNA_int_get(op->ptr, "steps");
  const float scale_offset = RNA_float_get(op->ptr, "scale_offset");
  float offset[3];

  if (!RNA_property_is_set(op->ptr, prop)) {
    RegionView3D *rv3d = CTX_wm_region_view3d(C);
    if (rv3d != nullptr) {
      normalize_v3_v3(offset, rv3d->persinv[2]);
    }
    else {
      const float up[3] = {0, 0, 1};
      copy_v3_v3(offset, up);
    }
    RNA_property_float_set_array(op->ptr, prop, offset);
  }
  else {
    RNA_property_float_get_array(op->ptr, prop, offset);
  }

  mul_v3_fl(offset, scale_offset);

  const Main *bmain = CTX_data_main(C);
  const Scene *scene = CTX_data_scene(C);
  ViewLayer *view_layer = CTX_data_view_layer(C);
  Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode_unique_data(
      *bmain, scene, view_layer, CTX_wm_view3d(C));

  for (Object *obedit : objects) {
    float offset_local[3], tmat[3][3];

    BMesh *bm = BKE_editmesh_bmesh_get_for_write(obedit);

    copy_m3_m4(tmat, obedit->object_to_world().ptr());
    invert_m3(tmat);
    mul_v3_m3v3(offset_local, tmat, offset);

    for (int a = 0; a < steps; a++) {
      edbm_extrude_ex(obedit, BM_ALL_NOLOOP, BM_ELEM_SELECT, false, false, false, true);
      BMO_op_callf(
          bm, BMO_FLAG_DEFAULTS, "translate vec=%v verts=%hv", offset_local, BM_ELEM_SELECT);
    }

    EDBMUpdate_Params params{};
    params.calc_looptris = true;
    params.calc_normals = true;
    params.is_destructive = true;
    EDBM_update(id_cast<Mesh *>(obedit->data), &params);
  }

  return OPERATOR_FINISHED;
}

void MESH_OT_extrude_repeat(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Extrude Repeat";
  ot->description = "Extrude selected vertices, edges or faces repeatedly";
  ot->idname = "MESH_OT_extrude_repeat";

  /* API callbacks. */
  ot->exec = edbm_extrude_repeat_exec;
  ot->poll = ED_operator_editmesh;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  /* props */
  RNA_def_int(ot->srna, "steps", 10, 0, 1000000, "Steps", "", 0, 180);
  PropertyRNA *prop = RNA_def_float_vector_xyz(ot->srna,
                                               "offset",
                                               3,
                                               nullptr,
                                               -100000,
                                               100000,
                                               "Offset",
                                               "Offset vector",
                                               -1000.0f,
                                               1000.0f);
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  RNA_def_float(ot->srna, "scale_offset", 1.0f, 0.0f, 1e12f, "Scale Offset", "", 0.0f, 100.0f);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Extrude Operator
 * \{ */

/** Implement generic externally called extrude function. */
static bool edbm_extrude_mesh(Object *obedit, BMEditMesh *em, wmOperator *op)
{
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(obedit);

  const bool use_normal_flip = RNA_boolean_get(op->ptr, "use_normal_flip");
  const bool use_dissolve_ortho_edges = RNA_boolean_get(op->ptr, "use_dissolve_ortho_edges");
  const char htype = edbm_extrude_htype_from_em_select(bm, em->selectmode);
  enum { NONE = 0, ELEM_FLAG, VERT_ONLY, EDGE_ONLY } nr;
  bool changed = false;

  if (em->selectmode & SCE_SELECT_VERTEX) {
    if (bm->totvertsel == 0) {
      nr = NONE;
    }
    else if (bm->totvertsel == 1) {
      nr = VERT_ONLY;
    }
    else if (bm->totedgesel == 0) {
      nr = VERT_ONLY;
    }
    else {
      nr = ELEM_FLAG;
    }
  }
  else if (em->selectmode & SCE_SELECT_EDGE) {
    if (bm->totedgesel == 0) {
      nr = NONE;
    }
    else if (bm->totfacesel == 0) {
      nr = EDGE_ONLY;
    }
    else {
      nr = ELEM_FLAG;
    }
  }
  else {
    if (bm->totfacesel == 0) {
      nr = NONE;
    }
    else {
      nr = ELEM_FLAG;
    }
  }

  switch (nr) {
    case NONE:
      return false;
    case ELEM_FLAG:
      changed = edbm_extrude_ex(
          obedit, htype, BM_ELEM_SELECT, use_normal_flip, use_dissolve_ortho_edges, true, true);
      break;
    case VERT_ONLY:
      changed = edbm_extrude_verts_indiv(bm, op, BM_ELEM_SELECT);
      break;
    case EDGE_ONLY:
      changed = EDBM_extrude_edges_indiv(bm, op, BM_ELEM_SELECT, use_normal_flip);
      break;
  }

  if (changed) {
    return true;
  }

  BKE_report(op->reports, RPT_ERROR, "Not a valid selection for extrude");
  return false;
}

/* extrude without transform */
static wmOperatorStatus edbm_extrude_region_exec(bContext *C, wmOperator *op)
{
  const Main *bmain = CTX_data_main(C);
  const Scene *scene = CTX_data_scene(C);
  ViewLayer *view_layer = CTX_data_view_layer(C);
  Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode_unique_data(
      *bmain, scene, view_layer, CTX_wm_view3d(C));

  for (Object *obedit : objects) {
    BMEditMesh *em = BKE_editmesh_from_object(obedit);
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(obedit);
    if (bm->totvertsel == 0) {
      continue;
    }

    if (!edbm_extrude_mesh(obedit, em, op)) {
      continue;
    }
    /* This normally happens when pushing undo but modal operators
     * like this one don't push undo data until after modal mode is done. */
    EDBMUpdate_Params params{};
    params.calc_looptris = true;
    params.calc_normals = true;
    params.is_destructive = true;
    EDBM_update(id_cast<Mesh *>(obedit->data), &params);
  }
  return OPERATOR_FINISHED;
}

/* Single face, connected region or boundary chain. WM owns the backup until transformEnd. */
struct EDBMShiftExtrude {
  uint object_uid, mesh_uid;
  BMEditMesh *edit;
  BMesh *bm;
  BMBackup backup;
  BMFace *original = nullptr;
  float tolerance;
  bool removed_base = false;
  bool border = false;
  std::unique_ptr<AxisMeldShiftRegion> region;
};

static void shift_extrude_update(Mesh *mesh)
{
  EDBMUpdate_Params params{};
  params.calc_looptris = true;
  params.calc_normals = true;
  params.is_destructive = true;
  EDBM_update(mesh, &params);
}

static void shift_extrude_complete(bContext *C, void *userdata, const bool finished)
{
  auto &drag = *static_cast<EDBMShiftExtrude *>(userdata);
  Main *main = C ? CTX_data_main(C) : nullptr;
  if (finished || !main) {
    return;
  }
  Object *ob = id_cast<Object *>(BKE_libblock_find_session_uid(main, ID_OB, drag.object_uid));
  if (!ob || ob->type != OB_MESH || !ob->data || ob->data->session_uid != drag.mesh_uid ||
      BKE_editmesh_from_object(ob) != drag.edit || BKE_editmesh_bmesh_get(ob) != drag.bm)
  {
    return;
  }
  /* As in BM_mesh_clear, the Python BMesh wrapper still owns this same BMesh address. */
  void *handle = drag.bm->py_handle;
  EDBM_redo_state_restore_and_free(&drag.backup, drag.edit, drag.bm, false);
  drag.bm->py_handle = handle;
  shift_extrude_update(id_cast<Mesh *>(ob->data));
  WM_event_add_notifier(C, NC_GEOM | ND_SELECT, ob->data);
}

static void shift_extrude_free(void *userdata)
{
  auto *drag = static_cast<EDBMShiftExtrude *>(userdata);
  EDBM_redo_state_free(&drag->backup);
  MEM_delete(drag);
}

static BMFace *shift_extrude_face(BMesh *bm)
{
  if (bm->totfacesel != 1 || bm->totvertsel != bm->totedgesel || !ELEM(bm->totvertsel, 3, 4)) {
    return nullptr;
  }
  BMIter iter;
  BMFace *face;
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    if (BM_elem_flag_test(face, BM_ELEM_SELECT)) {
      return face->len == bm->totvertsel && !BM_elem_flag_test(face, BM_ELEM_HIDDEN) ? face :
                                                                                      nullptr;
    }
  }
  return nullptr;
}

/* Reject a collapsed corner even if the other half of a quad still has area. */
static bool shift_extrude_polygon(const BMFace *face, const float eps, float normal[3])
{
  if (!BM_face_calc_normal(face, normal) || !is_finite_v3(normal)) {
    return false;
  }
  const BMLoop *l = BM_FACE_FIRST_LOOP(face);
  for (int i = 0; i < face->len; i++, l = l->next) {
    float corner[3];
    const float area = normal_tri_v3(corner, l->prev->v->co, l->v->co, l->next->v->co);
    const float edge = len_v3v3(l->v->co, l->next->v->co);
    if (!std::isfinite(area) || area <= eps * edge || dot_v3v3(corner, normal) <= 0.0f ||
        edge <= eps)
    {
      return false;
    }
  }
  return true;
}

static bool shift_extrude_layers(const CustomData &data, const CustomData &backup)
{
  /* A Python element wrapper is transient and invalidated by native topology operations. */
  int j = 0;
  for (int i = 0; i < data.totlayer; i++) {
    const CustomDataLayer &layer = data.layers[i];
    if (layer.type == CD_BM_ELEM_PYPTR) {
      continue;
    }
    while (j < backup.totlayer && backup.layers[j].type == CD_BM_ELEM_PYPTR) {
      j++;
    }
    if (j == backup.totlayer || layer.type != backup.layers[j].type ||
        layer.flag != backup.layers[j].flag || layer.uid != backup.layers[j].uid ||
        layer.active != backup.layers[j].active || layer.active_rnd != backup.layers[j].active_rnd ||
        !STREQ(layer.name, backup.layers[j].name))
    {
      return false;
    }
    j++;
  }
  return true;
}

wmOperatorStatus EDBM_axismeld_shift_extrude_begin(bContext *C,
                                                  wmOperator *op,
                                                  EDBMShiftExtrude **r_drag)
{
  Object *ob = CTX_data_edit_object(C);
  Scene *scene = CTX_data_scene(C);
  const View3D *view = CTX_wm_view3d(C);
  if (!ob || ob->type != OB_MESH || !ob->data || !scene || !view || view->localvd ||
      ed::mesh::isolate::active_session(view) || !U.undosteps ||
      ED_screen_animation_playing(CTX_wm_manager(C)) || !ID_IS_EDITABLE(scene) ||
      !ID_IS_EDITABLE(ob) || !ID_IS_EDITABLE(ob->data) || ID_IS_OVERRIDE_LIBRARY(ob) ||
      ID_IS_OVERRIDE_LIBRARY(ob->data) || !ob->modifiers.is_empty() || ob->data->us != 1 ||
      (scene->toolsettings->automerge & AUTO_MERGE) ||
      BKE_view_layer_array_from_objects_in_edit_mode(
          *CTX_data_main(C), scene, CTX_data_view_layer(C), nullptr).size() != 1)
  {
    return OPERATOR_PASS_THROUGH;
  }
  Mesh *mesh = id_cast<Mesh *>(ob->data);
  BMEditMesh *em = BKE_editmesh_from_object(ob);
  if (!em || !ELEM(em->selectmode, SCE_SELECT_FACE, SCE_SELECT_EDGE) || mesh->symmetry || mesh->key ||
      ID_IS_OVERRIDE_LIBRARY(scene))
  {
    return OPERATOR_PASS_THROUGH;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  const bool edge = em->selectmode == SCE_SELECT_EDGE;
  std::unique_ptr<AxisMeldShiftRegion> region;
  float eps = 0.0f;
  if (edge) {
    if (!axismeld_shift_border_prepare(bm, eps)) {
      return OPERATOR_PASS_THROUGH;
    }
  }
  else if (BMFace *face = shift_extrude_face(bm)) {
    float span = 0.0f;
    BMLoop *l = BM_FACE_FIRST_LOOP(face);
    for (int i = 0; i < face->len; i++, l = l->next) {
      if (!BM_elem_flag_test(l->v, BM_ELEM_SELECT) || !BM_elem_flag_test(l->e, BM_ELEM_SELECT) ||
          BM_elem_flag_test(l->v, BM_ELEM_HIDDEN) || BM_elem_flag_test(l->e, BM_ELEM_HIDDEN) ||
          !BM_vert_is_manifold(l->v) ||
          (!BM_edge_is_boundary(l->e) && !BM_edge_is_contiguous(l->e)) ||
          BM_elem_flag_test(l->radial_next->f, BM_ELEM_HIDDEN))
      {
        return OPERATOR_PASS_THROUGH;
      }
      span = std::max(span, len_v3v3(l->v->co, l->next->v->co));
    }
    eps = span * 1e-6f;
    float normal[3];
    if (!shift_extrude_polygon(face, eps, normal)) {
      return OPERATOR_PASS_THROUGH;
    }
    const float *origin = l->v->co;
    for (int i = 0; i < face->len; i++, l = l->next) {
      float delta[3];
      sub_v3_v3v3(delta, l->v->co, origin);
      if (std::abs(dot_v3v3(delta, normal)) > eps) {
        return OPERATOR_PASS_THROUGH;
      }
    }
  }
  else {
    region = std::make_unique<AxisMeldShiftRegion>();
    if (!axismeld_shift_region_prepare(bm, *region)) {
      return OPERATOR_PASS_THROUGH;
    }
    eps = region->eps;
  }
  auto *drag = MEM_new<EDBMShiftExtrude>(__func__);
  drag->object_uid = ob->id.session_uid;
  drag->mesh_uid = mesh->id.session_uid;
  drag->edit = em;
  drag->bm = bm;
  drag->tolerance = eps;
  drag->backup = EDBM_redo_state_store(bm);
  BMesh *saved = drag->backup.bmcopy;
  drag->border = edge;
  drag->region = std::move(region);
  if (!edge && !drag->region) {
    drag->original = shift_extrude_face(saved);
  }
  if ((!edge && !drag->region && !drag->original) || saved->totface != bm->totface ||
      saved->totloop != bm->totloop ||
      saved->totvert != bm->totvert || saved->totedge != bm->totedge ||
      !shift_extrude_layers(bm->vdata, saved->vdata) ||
      !shift_extrude_layers(bm->edata, saved->edata) ||
      !shift_extrude_layers(bm->pdata, saved->pdata) ||
      !shift_extrude_layers(bm->ldata, saved->ldata) ||
      !WM_operator_completion_callback_set(op, shift_extrude_complete, drag, shift_extrude_free))
  {
    shift_extrude_free(drag);
    return OPERATOR_PASS_THROUGH;
  }
  const char types = edge ? BM_VERT | BM_EDGE : BM_FACE;
  if (!edbm_extrude_ex(ob, types, BM_ELEM_SELECT, false, false, false, true)) {
    return OPERATOR_CANCELLED;
  }
  shift_extrude_update(mesh);
  if (edge || drag->region) {
    const bool ok = edge ? axismeld_shift_border_valid(bm, saved, eps, false) :
                           axismeld_shift_region_capture(bm, saved, *drag->region);
    if (!ok) {
      return OPERATOR_CANCELLED;
    }
    *r_drag = drag;
    return OPERATOR_FINISHED;
  }
  const int n = drag->original->len;
  BMFace *cap = shift_extrude_face(bm);
  drag->removed_base = bm->totface == saved->totface + n;
  if (!cap || cap->len != n || bm->totvert != saved->totvert + n ||
      bm->totedge != saved->totedge + 2 * n ||
      (!drag->removed_base && bm->totface != saved->totface + n + 1))
  {
    return OPERATOR_CANCELLED;
  }
  bm->act_face = cap;
  *r_drag = drag;
  return OPERATOR_FINISHED;
}

bool EDBM_axismeld_shift_extrude_valid(bContext *C, const EDBMShiftExtrude &drag, bool allow_inset)
{
  Object *ob = CTX_data_edit_object(C);
  if (!ob || ob->id.session_uid != drag.object_uid || ob->type != OB_MESH || !ob->data ||
      ob->data->session_uid != drag.mesh_uid || BKE_editmesh_from_object(ob) != drag.edit ||
      BKE_editmesh_bmesh_get(ob) != drag.bm)
  {
    return false;
  }
  if (drag.border) {
    return drag.edit->selectmode == SCE_SELECT_EDGE &&
           axismeld_shift_border_valid(drag.bm, drag.backup.bmcopy, drag.tolerance, true);
  }
  if (drag.region) {
    return drag.edit->selectmode == SCE_SELECT_FACE &&
           axismeld_shift_region_valid(drag.bm, *drag.region, allow_inset);
  }
  const BMFace *cap = shift_extrude_face(drag.bm);
  const float eps = drag.tolerance;
  float normal[3], new_normal[3];
  if (!cap || cap->len != drag.original->len || !BM_face_calc_normal(drag.original, normal) ||
      !shift_extrude_polygon(cap, eps, new_normal) || dot_v3v3(normal, new_normal) <= 0.0f)
  {
    return false;
  }
  const float *origin = BM_FACE_FIRST_LOOP(drag.original)->v->co;
  bool above = true, below = true, flat = true;
  const BMLoop *l = BM_FACE_FIRST_LOOP(cap);
  for (int i = 0; i < cap->len; i++, l = l->next) {
    float offset[3], side_normal[3];
    sub_v3_v3v3(offset, l->v->co, origin);
    const float distance = dot_v3v3(offset, normal);
    above &= distance > eps;
    below &= distance < -eps;
    flat &= std::abs(distance) <= eps;
    const BMFace *side = l->radial_next->f;
    if (!BM_edge_is_contiguous(l->e) || side->len != 4 ||
        !shift_extrude_polygon(side, eps, side_normal))
    {
      return false;
    }
    allow_inset &= dot_v3v3(side_normal, normal) > 0.0f;
  }
  if (above || below) {
    return true;
  }
  if (!flat || !allow_inset || !drag.removed_base) {
    return false;
  }
  /* Strictly inside the convex footprint, with no edge collapsed onto its old position. */
  const BMLoop *border = BM_FACE_FIRST_LOOP(drag.original);
  for (int i = 0; i < cap->len; i++, l = l->next) {
    for (int j = 0; j < cap->len; j++, border = border->next) {
      float corner[3];
      const float area = normal_tri_v3(corner, border->v->co, border->next->v->co, l->v->co);
      if (area <= eps * len_v3v3(border->v->co, border->next->v->co) ||
          dot_v3v3(corner, normal) <= 0.0f)
      {
        return false;
      }
    }
  }
  return true;
}

/* Wedge uses an independent edit copy. Spin duplicates the hinge at each step;
 * only those newly created vertices may be welded to the original endpoints. */
static bool wedge_build(BMesh *bm, const int hinge, const float degrees, const int steps)
{
  BMFace *base = shift_extrude_face(bm);
  if (!base || base->len != 4 || !bm->use_toolflags || !std::isfinite(degrees)) {
    return false;
  }
  const bool plate = bm->totface == 1 && bm->totedge == 4 && bm->totvert == 4;
  const int nv = bm->totvert, ne = bm->totedge, nf = bm->totface;
  BMLoop *l = BM_FACE_FIRST_LOOP(base);
  float span = 0;
  for (int i = 0; i < 4; i++, l = l->next) {
    if (!BM_elem_flag_test(l->v, BM_ELEM_SELECT) || !BM_elem_flag_test(l->e, BM_ELEM_SELECT) ||
        (!plate && !BM_edge_is_contiguous(l->e)) || !BM_vert_is_manifold(l->v))
    {
      return false;
    }
    span = std::max(span, len_v3v3(l->v->co, l->next->v->co));
  }
  float normal[3];
  const float eps = span * 1e-6f;
  if (!(eps > 0) || !shift_extrude_polygon(base, eps, normal)) {
    return false;
  }
  for (int i = 0; i < hinge; i++) {
    l = l->next;
  }
  BMVert *a = l->v, *b = l->next->v;
  float axis[3];
  sub_v3_v3v3(axis, b->co, a->co);
  if (normalize_v3(axis) <= 16 * eps) {
    return false;
  }
  BMIter iter;
  BMVert *v;
  BMEdge *e;
  BMFace *f;
  Set<BMVert *> originals;
  BM_ITER_MESH (v, &iter, bm, BM_VERTS_OF_MESH) {
    float delta[3];
    sub_v3_v3v3(delta, v->co, a->co);
    const float height = dot_v3v3(normal, delta);
    if (BM_elem_flag_test(v, BM_ELEM_HIDDEN) || !std::isfinite(height) ||
        (BM_elem_flag_test(v, BM_ELEM_SELECT) ? std::abs(height) > eps : height >= -eps))
    {
      return false;
    }
    originals.add(v);
  }
  BM_ITER_MESH (e, &iter, bm, BM_EDGES_OF_MESH) {
    if (BM_elem_flag_test(e, BM_ELEM_HIDDEN)) {
      return false;
    }
  }
  BM_ITER_MESH (f, &iter, bm, BM_FACES_OF_MESH) {
    if (BM_elem_flag_test(f, BM_ELEM_HIDDEN)) {
      return false;
    }
  }

  BM_select_history_clear(bm);
  float space[4][4];
  unit_m4(space);
  BMOperator spin;
  if (!BMO_op_initf(bm,
                    &spin,
                    BMO_FLAG_DEFAULTS,
                    "spin geom=%hvef cent=%v axis=%v steps=%i angle=%f space=%m4",
                    BM_ELEM_SELECT,
                    a->co,
                    axis,
                    steps,
                    DEG2RADF(degrees),
                    space))
  {
    return false;
  }
  BMO_op_exec(bm, &spin);
  BMO_op_finish(bm, &spin);
  if (BMO_error_get(bm, nullptr, nullptr, nullptr) || bm->totvert != nv + 4 * steps) {
    BMO_error_clear(bm);
    return false;
  }
  /* Spin passes skip_input_flip. A disconnected quad retains its original base. */
  if (plate) {
    BM_face_normal_flip(bm, base);
  }
  BMOperator weld;
  BMO_op_init(bm, &weld, BMO_FLAG_DEFAULTS, "weld_verts");
  BMOpSlot *pairs = BMO_slot_get(weld.slots_in, "targetmap");
  int at_a = 0, at_b = 0;
  BM_ITER_MESH (v, &iter, bm, BM_VERTS_OF_MESH) {
    if (originals.contains(v)) {
      continue;
    }
    if (len_v3v3(v->co, a->co) <= 4 * eps) {
      BMO_slot_map_elem_insert(&weld, pairs, v, a);
      at_a++;
    }
    else if (len_v3v3(v->co, b->co) <= 4 * eps) {
      BMO_slot_map_elem_insert(&weld, pairs, v, b);
      at_b++;
    }
  }
  if (at_a != steps || at_b != steps) {
    BMO_op_finish(bm, &weld);
    return false;
  }
  BMO_op_exec(bm, &weld);
  BMO_op_finish(bm, &weld);
  if (BMO_error_get(bm, nullptr, nullptr, nullptr) || bm->totvert != nv + 2 * steps ||
      bm->totedge != ne + 5 * steps || bm->totface != nf + 3 * steps + int(plate))
  {
    BMO_error_clear(bm);
    return false;
  }
  BMFace *cap = nullptr;
  int triangles = 0, quads = 0;
  BM_ITER_MESH (f, &iter, bm, BM_FACES_OF_MESH) {
    bool added = false, has_a = false, has_b = false;
    l = BM_FACE_FIRST_LOOP(f);
    for (int i = 0; i < f->len; i++, l = l->next) {
      added |= !originals.contains(l->v);
      has_a |= l->v == a;
      has_b |= l->v == b;
    }
    if (!added) {
      continue;
    }
    float face_no[3];
    if (!ELEM(f->len, 3, 4) || !shift_extrude_polygon(f, eps, face_no)) {
      return false;
    }
    for (int i = 0; i < f->len; i++, l = l->next) {
      if (!BM_edge_is_contiguous(l->e) || !BM_vert_is_manifold(l->v)) {
        return false;
      }
      if (!originals.contains(l->v)) {
        float delta[3];
        sub_v3_v3v3(delta, l->v->co, a->co);
        if (!(dot_v3v3(delta, normal) > eps)) {
          return false;
        }
      }
    }
    if (has_a && has_b) {
      if (cap || f->len != 4) {
        return false;
      }
      cap = f;
    }
    triangles += f->len == 3;
    quads += f->len == 4;
  }
  if (!cap || triangles != 2 * steps || quads != steps + 1) {
    return false;
  }
  BM_mesh_elem_hflag_disable_all(bm, BM_VERT | BM_EDGE | BM_FACE, BM_ELEM_SELECT, false);
  BM_face_select_set(bm, cap, true);
  BM_select_history_store(bm, cap);
  bm->act_face = cap;
  BM_mesh_normals_update(bm);
  return true;
}

/* Both commands stage all topology changes and publish only a complete result. */
template<typename Build>
static wmOperatorStatus staged_face_exec(bContext *C, wmOperator *op, Build build, const char *warning)
{
  Object *ob = CTX_data_edit_object(C);
  Scene *scene = CTX_data_scene(C);
  const View3D *view = CTX_wm_view3d(C);
  if (!ob || ob != CTX_data_active_object(C) || ob->type != OB_MESH || !view || view->localvd ||
      ed::mesh::isolate::active_session(view) || !scene || !U.undosteps ||
      ED_screen_animation_playing(CTX_wm_manager(C)) || !ID_IS_EDITABLE(scene) ||
      !ID_IS_EDITABLE(ob) || !ID_IS_EDITABLE(ob->data) || ID_IS_OVERRIDE_LIBRARY(ob) ||
      ID_IS_OVERRIDE_LIBRARY(ob->data) || ID_IS_OVERRIDE_LIBRARY(scene) ||
      !ob->modifiers.is_empty() || ob->data->us != 1 ||
      (scene->toolsettings->automerge & AUTO_MERGE) ||
      BKE_view_layer_array_from_objects_in_edit_mode(
          *CTX_data_main(C), scene, CTX_data_view_layer(C), nullptr).size() != 1)
  {
    return OPERATOR_CANCELLED;
  }
  Mesh *mesh = id_cast<Mesh *>(ob->data);
  BMEditMesh *em = BKE_editmesh_from_object(ob);
  if (!em || em->selectmode != SCE_SELECT_FACE || mesh->symmetry || mesh->key) {
    return OPERATOR_CANCELLED;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  if (!bm || bm->totvert > 250000 || bm->totedge > 500000 || bm->totloop > 1000000 ||
      CustomData_has_layer_named(&bm->vdata, CD_PROP_FLOAT2, "skin_modifier_radius") ||
      CustomData_has_layer_named(&bm->vdata, CD_PROP_BOOL, "skin_modifier_root") ||
      CustomData_has_layer_named(&bm->vdata, CD_PROP_BOOL, "skin_modifier_loose") ||
      CustomData_has_layer(&bm->ldata, CD_MDISPS) ||
      CustomData_has_layer(&bm->ldata, CD_GRID_PAINT_MASK))
  {
    BKE_report(op->reports, RPT_WARNING, "Unsupported mesh size or data layers");
    return OPERATOR_CANCELLED;
  }
  /* BM_mesh_copy assigns scratch indices in the source. Preserve even dirty user indices. */
  const auto dirty = bm->elem_index_dirty;
  Vector<int> indices;
  indices.reserve(bm->totvert + bm->totedge + bm->totface);
  BMIter iter;
  BMElem *elem;
  for (const auto domain : {BM_VERTS_OF_MESH, BM_EDGES_OF_MESH, BM_FACES_OF_MESH}) {
    BM_ITER_MESH (elem, &iter, bm, domain) {
      indices.append(BM_elem_index_get(elem));
    }
  }
  BMBackup staged = EDBM_redo_state_store(bm);
  int i = 0;
  for (const auto domain : {BM_VERTS_OF_MESH, BM_EDGES_OF_MESH, BM_FACES_OF_MESH}) {
    BM_ITER_MESH (elem, &iter, bm, domain) {
      BM_elem_index_set(elem, indices[i++]); /* set_inline */
    }
  }
  bm->elem_index_dirty = dirty;
  BMesh *copy = staged.bmcopy;
  if (copy->totvert != bm->totvert || copy->totedge != bm->totedge ||
      copy->totface != bm->totface || copy->totloop != bm->totloop ||
      !shift_extrude_layers(bm->vdata, copy->vdata) ||
      !shift_extrude_layers(bm->edata, copy->edata) ||
      !shift_extrude_layers(bm->ldata, copy->ldata) ||
      !shift_extrude_layers(bm->pdata, copy->pdata) || !build(copy))
  {
    EDBM_redo_state_free(&staged);
    BKE_report(op->reports, RPT_WARNING, warning);
    return OPERATOR_CANCELLED;
  }
  void *handle = bm->py_handle;
  EDBM_redo_state_restore_and_free(&staged, em, bm, false);
  bm->py_handle = handle;
  shift_extrude_update(mesh);
  WM_event_add_notifier(C, NC_GEOM | ND_SELECT, ob->data);
  return OPERATOR_FINISHED;
}

static wmOperatorStatus wedge_exec(bContext *C, wmOperator *op)
{
  const int hinge = RNA_int_get(op->ptr, "hinge");
  const float angle = RNA_float_get(op->ptr, "degrees");
  const int steps = RNA_int_get(op->ptr, "steps");
  return staged_face_exec(C,
                          op,
                          [&](BMesh *copy) { return wedge_build(copy, hinge, angle, steps); },
                          "Use a visible flat convex quad alone or on the outside of a mesh. "
                          "Keep all other vertices behind its plane");
}

void MESH_OT_axismeld_wedge_face(wmOperatorType *ot)
{
  ot->name = "Wedge Face";
  ot->idname = "MESH_OT_axismeld_wedge_face";
  ot->description = "Sweep one convex quad about its directed boundary edge";
  ot->poll = ED_operator_editmesh_region_view3d;
  ot->exec = wedge_exec;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;
  RNA_def_int(ot->srna, "hinge", 0, 0, 3, "Local Edge", "", 0, 3);
  RNA_def_float(ot->srna, "degrees", 90.0f, 1.0f, 170.0f, "Degrees", "", 1.0f, 170.0f);
  RNA_def_int(ot->srna, "steps", 4, 1, 10, "Divisions", "", 1, 10);
}

/* For linear interpolation every projected edge/vertex orientation is quadratic.
 * Positive endpoints and a positive interior minimum keep every section convex,
 * including between subdivision cuts. Reject a folded twist instead of clamping it. */
static bool bridge_sections_valid(BMVert **a, BMVert **b, int n, const float normal[3], float eps)
{
  BMVert *paired[64] = {};
  for (int i = 0; i < n; i++) {
    for (int j = 0; j < n; j++) {
      if (BM_edge_exists(a[i], b[j])) {
        if (paired[i]) {
          return false;
        }
        paired[i] = b[j];
      }
    }
    if (!paired[i]) {
      return false;
    }
    for (int j = 0; j < i; j++) {
      if (paired[i] == paired[j]) {
        return false;
      }
    }
  }
  for (int i = 0; i < n; i++) {
    const int next = (i + 1) % n;
    if (!BM_edge_exists(paired[i], paired[next])) {
      return false;
    }
    for (int j = 0; j < n; j++) {
      if (j == i || j == next) {
        continue;
      }
      const auto area = [&](BMVert **edge, BMVert **point) {
        float x[3], y[3], cross[3];
        sub_v3_v3v3(x, edge[next]->co, edge[i]->co);
        sub_v3_v3v3(y, point[j]->co, point[i]->co);
        cross_v3_v3v3(cross, x, y);
        return double(dot_v3v3(normal, cross));
      };
      const double p = area(a, a) - double(eps) * eps;
      const double q = area(paired, paired) - double(eps) * eps;
      const double mixed = area(a, paired) + area(paired, a) - 2.0 * double(eps) * eps;
      /* p(1-t)^2 + mixed t(1-t) + q t^2 > 0 on [0,1]. */
      if (!(p > 0 && q > 0 && mixed > -2.0 * std::sqrt(p * q))) {
        return false;
      }
    }
  }
  return true;
}

static bool bridge_caps_build(BMesh *bm, const int cuts, const int twist)
{
  if (!bm->use_toolflags || bm->totfacesel != 2 || bm->totvertsel != bm->totedgesel ||
      bm->totvertsel % 2 || bm->totvertsel < 6 || bm->totvertsel > 128)
  {
    return false;
  }
  const int n = bm->totvertsel / 2;
  const int nv = bm->totvert, ne = bm->totedge, nf = bm->totface;
  BMVert *ends[2][64] = {};
  float normals[2][3];
  float span = 0;
  BMIter iter;
  BMFace *f;
  Set<BMFace *> retained;
  int count = 0;
  BM_ITER_MESH (f, &iter, bm, BM_FACES_OF_MESH) {
    if (BM_elem_flag_test(f, BM_ELEM_HIDDEN)) {
      return false;
    }
    if (!BM_elem_flag_test(f, BM_ELEM_SELECT)) {
      retained.add(f);
      continue;
    }
    if (count == 2 || f->len != n || !BM_face_calc_normal(f, normals[count])) {
      return false;
    }
    BMLoop *l = BM_FACE_FIRST_LOOP(f);
    for (int i = 0; i < n; i++, l = l->next) {
      if (!BM_elem_flag_test(l->v, BM_ELEM_SELECT) || !BM_elem_flag_test(l->e, BM_ELEM_SELECT) ||
          !BM_edge_is_contiguous(l->e) || !BM_vert_is_manifold(l->v) ||
          BM_elem_flag_test(l->radial_next->f, BM_ELEM_SELECT))
      {
        return false;
      }
      ends[count][i] = l->v;
      span = std::max(span, len_v3v3(l->v->co, l->next->v->co));
    }
    count++;
  }
  if (count != 2 || !(span > 0) || !(dot_v3v3(normals[0], normals[1]) < -0.99999f)) {
    return false;
  }
  const float eps = span * 1e-5f;
  const auto height = [&](BMVert *v) {
    float delta[3];
    sub_v3_v3v3(delta, v->co, ends[0][0]->co);
    return dot_v3v3(normals[0], delta);
  };
  const float gap = height(ends[1][0]);
  if (!std::isfinite(gap) || !(gap > 8 * (cuts + 1) * eps)) {
    return false;
  }
  for (int i = 0; i < n; i++) {
    if (!(std::abs(height(ends[0][i])) <= eps && std::abs(height(ends[1][i]) - gap) <= eps)) {
      return false;
    }
  }
  BMVert *v;
  BM_ITER_MESH (v, &iter, bm, BM_VERTS_OF_MESH) {
    const float h = height(v);
    if (BM_elem_flag_test(v, BM_ELEM_HIDDEN) || !std::isfinite(h) ||
        (!BM_elem_flag_test(v, BM_ELEM_SELECT) && h >= -eps && h <= gap + eps))
    {
      return false;
    }
  }
  BMEdge *e;
  BM_ITER_MESH (e, &iter, bm, BM_EDGES_OF_MESH) {
    if (BM_elem_flag_test(e, BM_ELEM_HIDDEN) ||
        ((height(e->v1) < gap * 0.5f) != (height(e->v2) < gap * 0.5f)))
    {
      return false;
    }
  }

  /* The two disjoint caps have no internal edges. Capture both rims before deletion. */
  BM_select_history_clear(bm);
  bm->act_face = nullptr;
  BMOperator bridge;
  if (!BMO_op_initf(bm,
                    &bridge,
                    BMO_FLAG_DEFAULTS,
                    "bridge_loops edges=%he twist_offset=%i",
                    BM_ELEM_SELECT,
                    twist))
  {
    return false;
  }
  bool ok = BMO_op_callf(
      bm, BMO_FLAG_DEFAULTS, "delete geom=%hf context=%i", BM_ELEM_SELECT, DEL_FACES_KEEP_BOUNDARY);
  ok = ok && bm->totface == nf - 2 && bm->totedge == ne && bm->totvert == nv &&
       !BMO_error_get(bm, nullptr, nullptr, nullptr);
  if (ok) {
    BMO_op_exec(bm, &bridge);
    ok = !BMO_error_get(bm, nullptr, nullptr, nullptr) &&
         BMO_slot_buffer_len(bridge.slots_out, "faces.out") == n &&
         BMO_slot_buffer_len(bridge.slots_out, "edges.out") == n &&
         bridge_sections_valid(ends[0], ends[1], n, normals[0], eps);
  }
  if (ok && cuts) {
    BM_mesh_normals_update(bm);
    ok = BMO_op_callf(bm,
                      0,
                      "subdivide_edgering edges=%S interp_mode=%i cuts=%i",
                      &bridge,
                      "edges.out",
                      SUBD_RING_INTERP_LINEAR,
                      cuts);
  }
  BMO_op_finish(bm, &bridge);
  if (!ok || BMO_error_get(bm, nullptr, nullptr, nullptr) || bm->totvert != nv + n * cuts ||
      bm->totedge != ne + n * (2 * cuts + 1) || bm->totface != nf - 2 + n * (cuts + 1))
  {
    BMO_error_clear(bm);
    return false;
  }
  BM_mesh_elem_hflag_disable_all(bm, BM_VERT | BM_EDGE | BM_FACE, BM_ELEM_SELECT, false);
  BM_ITER_MESH (f, &iter, bm, BM_FACES_OF_MESH) {
    if (retained.contains(f)) {
      continue;
    }
    float normal[3];
    if (f->len != 4 || !shift_extrude_polygon(f, eps, normal)) {
      return false;
    }
    BMLoop *l = BM_FACE_FIRST_LOOP(f);
    for (int i = 0; i < 4; i++, l = l->next) {
      if (!BM_edge_is_contiguous(l->e) || !BM_vert_is_manifold(l->v)) {
        return false;
      }
    }
    BM_face_select_set(bm, f, true);
    bm->act_face = f;
  }
  if (!bm->act_face || bm->totfacesel != n * (cuts + 1)) {
    return false;
  }
  BM_select_history_store(bm, bm->act_face);
  BM_mesh_normals_update(bm);
  return true;
}

static wmOperatorStatus bridge_caps_exec(bContext *C, wmOperator *op)
{
  const int cuts = RNA_int_get(op->ptr, "cuts");
  const int twist = RNA_int_get(op->ptr, "twist");
  return staged_face_exec(C,
                          op,
                          [&](BMesh *copy) { return bridge_caps_build(copy, cuts, twist); },
                          "Select two opposite convex caps with matching edge counts and an "
                          "empty gap. Reduce twist or intermediate rings");
}

void MESH_OT_axismeld_bridge_faces(wmOperatorType *ot)
{
  ot->name = "Bridge Faces";
  ot->idname = "MESH_OT_axismeld_bridge_faces";
  ot->description = "Replace two facing caps with a linear strip of quads";
  ot->poll = ED_operator_editmesh_region_view3d;
  ot->exec = bridge_caps_exec;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;
  RNA_def_int(ot->srna, "cuts", 0, 0, 32, "Intermediate Rings", "", 0, 32);
  RNA_def_int(ot->srna, "twist", 0, -32, 32, "Pair Offset", "", -32, 32);
}

void MESH_OT_extrude_region(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Extrude Region";
  ot->idname = "MESH_OT_extrude_region";
  ot->description = "Extrude region of faces";

  /* API callbacks. */
  // ot->invoke = mesh_extrude_region_invoke;
  ot->exec = edbm_extrude_region_exec;
  ot->poll = ED_operator_editmesh;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  RNA_def_boolean(ot->srna, "use_normal_flip", false, "Flip Normals", "");
  RNA_def_boolean(ot->srna, "use_dissolve_ortho_edges", false, "Dissolve Orthogonal Edges", "");
  ed::transform::properties_register(ot, P_NO_DEFAULTS | P_MIRROR_DUMMY);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Extrude Context Operator
 *
 * Guess what to do based on selection.
 * \{ */

/* extrude without transform */
static wmOperatorStatus edbm_extrude_context_exec(bContext *C, wmOperator *op)
{
  const Main *bmain = CTX_data_main(C);
  const Scene *scene = CTX_data_scene(C);
  ViewLayer *view_layer = CTX_data_view_layer(C);
  Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode_unique_data(
      *bmain, scene, view_layer, CTX_wm_view3d(C));

  for (Object *obedit : objects) {
    BMEditMesh *em = BKE_editmesh_from_object(obedit);
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(obedit);
    if (bm->totvertsel == 0) {
      continue;
    }

    edbm_extrude_mesh(obedit, em, op);

    /* This normally happens when pushing undo but modal operators
     * like this one don't push undo data until after modal mode is done. */
    EDBMUpdate_Params params{};
    params.calc_looptris = true;
    params.calc_normals = true;
    params.is_destructive = true;
    EDBM_update(id_cast<Mesh *>(obedit->data), &params);
  }
  return OPERATOR_FINISHED;
}

void MESH_OT_extrude_context(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Extrude Context";
  ot->idname = "MESH_OT_extrude_context";
  ot->description = "Extrude selection";

  /* API callbacks. */
  ot->exec = edbm_extrude_context_exec;
  ot->poll = ED_operator_editmesh;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  RNA_def_boolean(ot->srna, "use_normal_flip", false, "Flip Normals", "");
  RNA_def_boolean(ot->srna, "use_dissolve_ortho_edges", false, "Dissolve Orthogonal Edges", "");
  ed::transform::properties_register(ot, P_NO_DEFAULTS | P_MIRROR_DUMMY);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Extrude Verts Operator
 * \{ */

static wmOperatorStatus edbm_extrude_verts_exec(bContext *C, wmOperator *op)
{
  const Main *bmain = CTX_data_main(C);
  const Scene *scene = CTX_data_scene(C);
  ViewLayer *view_layer = CTX_data_view_layer(C);
  Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode_unique_data(
      *bmain, scene, view_layer, CTX_wm_view3d(C));

  for (Object *obedit : objects) {
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(obedit);
    if (bm->totvertsel == 0) {
      continue;
    }

    edbm_extrude_verts_indiv(bm, op, BM_ELEM_SELECT);

    EDBMUpdate_Params params{};
    params.calc_looptris = true;
    params.calc_normals = false;
    params.is_destructive = true;
    EDBM_update(id_cast<Mesh *>(obedit->data), &params);
  }

  return OPERATOR_FINISHED;
}

void MESH_OT_extrude_verts_indiv(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Extrude Only Vertices";
  ot->idname = "MESH_OT_extrude_verts_indiv";
  ot->description = "Extrude individual vertices only";

  /* API callbacks. */
  ot->exec = edbm_extrude_verts_exec;
  ot->poll = ED_operator_editmesh;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  /* to give to transform */
  ed::transform::properties_register(ot, P_NO_DEFAULTS | P_MIRROR_DUMMY);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Extrude Edges Operator
 * \{ */

static wmOperatorStatus edbm_extrude_edges_exec(bContext *C, wmOperator *op)
{
  const bool use_normal_flip = RNA_boolean_get(op->ptr, "use_normal_flip");
  const Main *bmain = CTX_data_main(C);
  const Scene *scene = CTX_data_scene(C);
  ViewLayer *view_layer = CTX_data_view_layer(C);
  Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode_unique_data(
      *bmain, scene, view_layer, CTX_wm_view3d(C));

  for (Object *obedit : objects) {
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(obedit);
    if (bm->totedgesel == 0) {
      continue;
    }

    EDBM_extrude_edges_indiv(bm, op, BM_ELEM_SELECT, use_normal_flip);

    EDBMUpdate_Params params{};
    params.calc_looptris = true;
    params.calc_normals = false;
    params.is_destructive = true;
    EDBM_update(id_cast<Mesh *>(obedit->data), &params);
  }

  return OPERATOR_FINISHED;
}

void MESH_OT_extrude_edges_indiv(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Extrude Only Edges";
  ot->idname = "MESH_OT_extrude_edges_indiv";
  ot->description = "Extrude individual edges only";

  /* API callbacks. */
  ot->exec = edbm_extrude_edges_exec;
  ot->poll = ED_operator_editmesh;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  /* to give to transform */
  RNA_def_boolean(ot->srna, "use_normal_flip", false, "Flip Normals", "");
  ed::transform::properties_register(ot, P_NO_DEFAULTS | P_MIRROR_DUMMY);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Extrude Faces Operator
 * \{ */

static wmOperatorStatus edbm_extrude_faces_exec(bContext *C, wmOperator *op)
{
  const Main *bmain = CTX_data_main(C);
  const Scene *scene = CTX_data_scene(C);
  ViewLayer *view_layer = CTX_data_view_layer(C);
  Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode_unique_data(
      *bmain, scene, view_layer, CTX_wm_view3d(C));

  for (Object *obedit : objects) {
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(obedit);
    if (bm->totfacesel == 0) {
      continue;
    }

    edbm_extrude_discrete_faces(bm, op, BM_ELEM_SELECT);

    EDBMUpdate_Params params{};
    params.calc_looptris = true;
    params.calc_normals = false;
    params.is_destructive = true;
    EDBM_update(id_cast<Mesh *>(obedit->data), &params);
  }

  return OPERATOR_FINISHED;
}

void MESH_OT_extrude_faces_indiv(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Extrude Individual Faces";
  ot->idname = "MESH_OT_extrude_faces_indiv";
  ot->description = "Extrude individual faces only";

  /* API callbacks. */
  ot->exec = edbm_extrude_faces_exec;
  ot->poll = ED_operator_editmesh;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  ed::transform::properties_register(ot, P_NO_DEFAULTS | P_MIRROR_DUMMY);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Dupli-Extrude Operator
 *
 * Add-click-mesh (extrude) operator.
 * \{ */

static wmOperatorStatus edbm_dupli_extrude_cursor_invoke(bContext *C,
                                                         wmOperator *op,
                                                         const wmEvent *event)
{
  Depsgraph *depsgraph = CTX_data_ensure_evaluated_depsgraph(C);
  BMVert *v1;
  BMIter iter;
  float center[3];
  uint verts_len;

  ViewContext vc = em_setup_viewcontext(C);
  const Object *object_active = vc.obact;

  const bool rot_src = RNA_boolean_get(op->ptr, "rotate_source");
  const bool use_proj = ((vc.scene->toolsettings->snap_flag & SCE_SNAP) &&
                         (vc.scene->toolsettings->snap_mode &
                          (SCE_SNAP_TO_FACE | SCE_SNAP_INDIVIDUAL_PROJECT)));

  /* First calculate the center of transformation. */
  zero_v3(center);
  verts_len = 0;

  Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode_unique_data(
      *vc.bmain, vc.scene, vc.view_layer, vc.v3d);
  for (Object *obedit : objects) {
    ED_view3d_viewcontext_init_object(&vc, obedit);
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(obedit);
    const int local_verts_len = bm->totvertsel;

    if (bm->totvertsel == 0) {
      continue;
    }

    float local_center[3];
    zero_v3(local_center);

    BM_ITER_MESH (v1, &iter, bm, BM_VERTS_OF_MESH) {
      if (BM_elem_flag_test(v1, BM_ELEM_SELECT)) {
        add_v3_v3(local_center, v1->co);
      }
    }

    mul_v3_fl(local_center, 1.0f / float(local_verts_len));
    mul_m4_v3(vc.obedit->object_to_world().ptr(), local_center);
    mul_v3_fl(local_center, float(local_verts_len));

    add_v3_v3(center, local_center);
    verts_len += local_verts_len;
  }

  if (verts_len != 0) {
    mul_v3_fl(center, 1.0f / float(verts_len));
  }

  /* Then we process the meshes. */
  for (Object *obedit : objects) {
    ED_view3d_viewcontext_init_object(&vc, obedit);
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(obedit);

    if (verts_len != 0) {
      if (bm->totvertsel == 0) {
        continue;
      }
    }
    else if (obedit != object_active) {
      continue;
    }

    invert_m4_m4(vc.obedit->runtime->world_to_object.ptr(), vc.obedit->object_to_world().ptr());
    ED_view3d_init_mats_rv3d(vc.obedit, vc.rv3d);

    float local_center[3];
    mul_v3_m4v3(local_center, vc.obedit->world_to_object().ptr(), center);

    /* call extrude? */
    if (verts_len != 0) {
      const char extrude_htype = edbm_extrude_htype_from_em_select(bm, vc.em->selectmode);
      BMEdge *eed;
      float mat[3][3];
      float vec[3], ofs[3];
      float nor[3] = {0.0, 0.0, 0.0};

      /* 2D normal calc */
      const float mval_f[2] = {float(event->mval[0]), float(event->mval[1])};

      /* check for edges that are half selected, use for rotation */
      bool done = false;
      BM_ITER_MESH (eed, &iter, bm, BM_EDGES_OF_MESH) {
        if (BM_elem_flag_test(eed, BM_ELEM_SELECT)) {
          float co1[2], co2[2];

          if ((ED_view3d_project_float_object(vc.region, eed->v1->co, co1, V3D_PROJ_TEST_NOP) ==
               V3D_PROJ_RET_OK) &&
              (ED_view3d_project_float_object(vc.region, eed->v2->co, co2, V3D_PROJ_TEST_NOP) ==
               V3D_PROJ_RET_OK))
          {
            /* 2D rotate by 90d while adding.
             *  (x, y) = (y, -x)
             *
             * Accumulate the screen-space normal in 2D,
             * with screen-space edge length weighting the result. */
            if (line_point_side_v2(co1, co2, mval_f) >= 0.0f) {
              nor[0] += (co1[1] - co2[1]);
              nor[1] += -(co1[0] - co2[0]);
            }
            else {
              nor[0] += (co2[1] - co1[1]);
              nor[1] += -(co2[0] - co1[0]);
            }
            done = true;
          }
        }
      }

      if (done) {
        float view_vec[3], cross[3];

        /* convert the 2D normal into 3D */
        mul_mat3_m4_v3(vc.rv3d->viewinv, nor);                   /* World-space. */
        mul_mat3_m4_v3(vc.obedit->world_to_object().ptr(), nor); /* Local-space. */

        /* correct the normal to be aligned on the view plane */
        mul_v3_mat3_m4v3(view_vec, vc.obedit->world_to_object().ptr(), vc.rv3d->viewinv[2]);
        cross_v3_v3v3(cross, nor, view_vec);
        cross_v3_v3v3(nor, view_vec, cross);
        normalize_v3(nor);
      }

      /* center */
      copy_v3_v3(ofs, local_center);

      mul_m4_v3(vc.obedit->object_to_world().ptr(), ofs); /* view space */
      ED_view3d_win_to_3d_int(vc.v3d, vc.region, ofs, event->mval, ofs);
      mul_m4_v3(vc.obedit->world_to_object().ptr(), ofs); /* back in object space */

      sub_v3_v3(ofs, local_center);

      /* calculate rotation */
      unit_m3(mat);
      if (done) {
        float angle;

        normalize_v3_v3(vec, ofs);

        angle = angle_normalized_v3v3(vec, nor);

        if (angle != 0.0f) {
          float axis[3];

          cross_v3_v3v3(axis, nor, vec);

          /* halve the rotation if its applied twice */
          if (rot_src) {
            angle *= 0.5f;
          }

          axis_angle_to_mat3(mat, axis, angle);
        }
      }

      if (rot_src) {
        EDBM_op_callf(
            bm, op, "rotate verts=%hv cent=%v matrix=%m3", BM_ELEM_SELECT, local_center, mat);

        /* Re-project the rotated source for the retopology workflow.
         * Check `done` so a single vertex source for example doesn't project, see: #89647. */
        if (done && use_proj) {
          EDBM_project_snap_verts(C, depsgraph, vc.region, vc.obedit);
        }
      }

      edbm_extrude_ex(vc.obedit, extrude_htype, BM_ELEM_SELECT, false, false, true, true);
      EDBM_op_callf(
          bm, op, "rotate verts=%hv cent=%v matrix=%m3", BM_ELEM_SELECT, local_center, mat);
      EDBM_op_callf(bm, op, "translate verts=%hv vec=%v", BM_ELEM_SELECT, ofs);
    }
    else {
      /* This only runs for the active object. */
      const float *cursor = vc.scene->cursor.location;
      BMOperator bmop;
      BMOIter oiter;

      copy_v3_v3(local_center, cursor);
      ED_view3d_win_to_3d_int(vc.v3d, vc.region, local_center, event->mval, local_center);

      mul_m4_v3(vc.obedit->world_to_object().ptr(), local_center); /* back in object space */

      EDBM_op_init(bm, &bmop, op, "create_vert co=%v", local_center);
      BMO_op_exec(bm, &bmop);

      BMO_ITER (v1, &oiter, bmop.slots_out, "vert.out", BM_VERT) {
        BM_vert_select_set(bm, v1, true);
      }

      if (!EDBM_op_finish(bm, &bmop, op, true)) {
        continue;
      }
    }

    if (use_proj) {
      EDBM_project_snap_verts(C, depsgraph, vc.region, vc.obedit);
    }

    /* This normally happens when pushing undo but modal operators
     * like this one don't push undo data until after modal mode is done. */
    EDBMUpdate_Params params{};
    params.calc_looptris = true;
    params.calc_normals = true;
    params.is_destructive = true;
    EDBM_update(id_cast<Mesh *>(vc.obedit->data), &params);

    WM_event_add_notifier(C, NC_GEOM | ND_DATA, obedit->data);
    WM_event_add_notifier(C, NC_GEOM | ND_SELECT, obedit->data);
  }

  /* Support dragging to move after extrude, see: #114282. */
  const wmOperatorStatus retval = OPERATOR_FINISHED | OPERATOR_PASS_THROUGH;
  return WM_operator_flag_only_pass_through_on_press(retval, event);
}

void MESH_OT_dupli_extrude_cursor(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Extrude to Cursor or Add";
  ot->idname = "MESH_OT_dupli_extrude_cursor";
  ot->description =
      "Duplicate and extrude selected vertices, edges or faces towards the mouse cursor";

  /* API callbacks. */
  ot->invoke = edbm_dupli_extrude_cursor_invoke;
  ot->poll = ED_operator_editmesh_region_view3d;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_DEPENDS_ON_CURSOR;

  RNA_def_boolean(ot->srna,
                  "rotate_source",
                  true,
                  "Rotate Source",
                  "Rotate initial selection giving better shape");
}

/** \} */

}  // namespace blender
