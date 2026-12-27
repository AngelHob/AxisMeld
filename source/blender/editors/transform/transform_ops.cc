/* SPDX-FileCopyrightText: 2023 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edtransform
 */

#include <cmath>

#include "MEM_guardedalloc.h"

#include "DNA_curve_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_userdef_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"
#include "DNA_workspace_types.h"

#include "BLI_listbase.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"
#include "BLI_utildefines.hh"

#include "BLT_lang.hh"
#include "BLT_translation.hh"

#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_global.hh"
#include "BKE_library.hh"
#include "BKE_report.hh"
#include "BKE_scene.hh"
#include "BKE_screen.hh"
#include "BKE_wm_runtime.hh"

#include "DEG_depsgraph.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"
#include "RNA_enum_types.hh"

#include "WM_api.hh"
#include "WM_message.hh"
#include "WM_toolsystem.hh"
#include "WM_tool_handoff.hh"
#include "WM_types.hh"

#include "UI_axismeld_dock.hh"
#include "UI_interface.hh"
#include "UI_interface_layout.hh"
#include "UI_resources.hh"

#include "ED_object.hh"
#include "ED_screen.hh"
/** For #USE_LOOPSLIDE_HACK only. */
#include "ED_mesh.hh"
#include "ED_sequencer.hh"
#include "ED_view3d.hh"

#include "transform.hh"
#include "transform_convert.hh"
#include "transform_gizmo.hh"
#include "transform_mode.hh"
#include "transform_orientations.hh"

namespace blender {

namespace ed::transform {

struct TransformModeItem {
  const char *idname;
  int mode;
  void (*opfunc)(wmOperatorType *);
};

static const float VecZero[3] = {0, 0, 0};
static const float VecOne[3] = {1, 1, 1};

static const char OP_TRANSLATION[] = "TRANSFORM_OT_translate";
static const char OP_ROTATION[] = "TRANSFORM_OT_rotate";
static const char OP_TOSPHERE[] = "TRANSFORM_OT_tosphere";
static const char OP_RESIZE[] = "TRANSFORM_OT_resize";
static const char OP_SKIN_RESIZE[] = "TRANSFORM_OT_skin_resize";
static const char OP_SHEAR[] = "TRANSFORM_OT_shear";
static const char OP_BEND[] = "TRANSFORM_OT_bend";
static const char OP_SHRINK_FATTEN[] = "TRANSFORM_OT_shrink_fatten";
static const char OP_PUSH_PULL[] = "TRANSFORM_OT_push_pull";
static const char OP_TILT[] = "TRANSFORM_OT_tilt";
static const char OP_TRACKBALL[] = "TRANSFORM_OT_trackball";
static const char OP_MIRROR[] = "TRANSFORM_OT_mirror";
static const char OP_BONE_SIZE[] = "TRANSFORM_OT_bbone_resize";
static const char OP_EDGE_SLIDE[] = "TRANSFORM_OT_edge_slide";
static const char OP_VERT_SLIDE[] = "TRANSFORM_OT_vert_slide";
static const char OP_EDGE_CREASE[] = "TRANSFORM_OT_edge_crease";
static const char OP_VERT_CREASE[] = "TRANSFORM_OT_vert_crease";
static const char OP_EDGE_BWEIGHT[] = "TRANSFORM_OT_edge_bevelweight";
static const char OP_SEQ_SLIDE[] = "TRANSFORM_OT_seq_slide";
static const char OP_NORMAL_ROTATION[] = "TRANSFORM_OT_rotate_normal";

static void TRANSFORM_OT_translate(wmOperatorType *ot);
static void TRANSFORM_OT_rotate(wmOperatorType *ot);
static void TRANSFORM_OT_tosphere(wmOperatorType *ot);
static void TRANSFORM_OT_resize(wmOperatorType *ot);
static void TRANSFORM_OT_skin_resize(wmOperatorType *ot);
static void TRANSFORM_OT_shear(wmOperatorType *ot);
static void TRANSFORM_OT_bend(wmOperatorType *ot);
static void TRANSFORM_OT_shrink_fatten(wmOperatorType *ot);
static void TRANSFORM_OT_push_pull(wmOperatorType *ot);
static void TRANSFORM_OT_tilt(wmOperatorType *ot);
static void TRANSFORM_OT_trackball(wmOperatorType *ot);
static void TRANSFORM_OT_mirror(wmOperatorType *ot);
static void TRANSFORM_OT_bbone_resize(wmOperatorType *ot);
static void TRANSFORM_OT_edge_slide(wmOperatorType *ot);
static void TRANSFORM_OT_vert_slide(wmOperatorType *ot);
static void TRANSFORM_OT_edge_crease(wmOperatorType *ot);
static void TRANSFORM_OT_vert_crease(wmOperatorType *ot);
static void TRANSFORM_OT_edge_bevelweight(wmOperatorType *ot);
static void TRANSFORM_OT_seq_slide(wmOperatorType *ot);
static void TRANSFORM_OT_rotate_normal(wmOperatorType *ot);

static TransformModeItem transform_modes[] = {
    {OP_TRANSLATION, TFM_TRANSLATION, TRANSFORM_OT_translate},
    {OP_ROTATION, TFM_ROTATION, TRANSFORM_OT_rotate},
    {OP_TOSPHERE, TFM_TOSPHERE, TRANSFORM_OT_tosphere},
    {OP_RESIZE, TFM_RESIZE, TRANSFORM_OT_resize},
    {OP_SKIN_RESIZE, TFM_SKIN_RESIZE, TRANSFORM_OT_skin_resize},
    {OP_SHEAR, TFM_SHEAR, TRANSFORM_OT_shear},
    {OP_BEND, TFM_BEND, TRANSFORM_OT_bend},
    {OP_SHRINK_FATTEN, TFM_SHRINKFATTEN, TRANSFORM_OT_shrink_fatten},
    {OP_PUSH_PULL, TFM_PUSHPULL, TRANSFORM_OT_push_pull},
    {OP_TILT, TFM_TILT, TRANSFORM_OT_tilt},
    {OP_TRACKBALL, TFM_TRACKBALL, TRANSFORM_OT_trackball},
    {OP_MIRROR, TFM_MIRROR, TRANSFORM_OT_mirror},
    {OP_BONE_SIZE, TFM_BONESIZE, TRANSFORM_OT_bbone_resize},
    {OP_EDGE_SLIDE, TFM_EDGE_SLIDE, TRANSFORM_OT_edge_slide},
    {OP_VERT_SLIDE, TFM_VERT_SLIDE, TRANSFORM_OT_vert_slide},
    {OP_EDGE_CREASE, TFM_EDGE_CREASE, TRANSFORM_OT_edge_crease},
    {OP_VERT_CREASE, TFM_VERT_CREASE, TRANSFORM_OT_vert_crease},
    {OP_EDGE_BWEIGHT, TFM_BWEIGHT, TRANSFORM_OT_edge_bevelweight},
    {OP_SEQ_SLIDE, TFM_SEQ_SLIDE, TRANSFORM_OT_seq_slide},
    {OP_NORMAL_ROTATION, TFM_NORMAL_ROTATION, TRANSFORM_OT_rotate_normal},
    {nullptr, 0},
};

}  // namespace ed::transform

const EnumPropertyItem rna_enum_transform_mode_type_items[] = {
    {ed::transform::TFM_INIT, "INIT", 0, "Init", ""},
    {ed::transform::TFM_DUMMY, "DUMMY", 0, "Dummy", ""},
    {ed::transform::TFM_TRANSLATION, "TRANSLATION", 0, "Translation", ""},
    {ed::transform::TFM_ROTATION, "ROTATION", 0, "Rotation", ""},
    {ed::transform::TFM_RESIZE, "RESIZE", 0, "Resize", ""},
    {ed::transform::TFM_SKIN_RESIZE, "SKIN_RESIZE", 0, "Skin Resize", ""},
    {ed::transform::TFM_TOSPHERE, "TOSPHERE", 0, "To Sphere", ""},
    {ed::transform::TFM_SHEAR, "SHEAR", 0, "Shear", ""},
    {ed::transform::TFM_BEND, "BEND", 0, "Bend", ""},
    {ed::transform::TFM_SHRINKFATTEN, "SHRINKFATTEN", 0, "Shrink/Fatten", ""},
    {ed::transform::TFM_TILT, "TILT", 0, "Tilt", ""},
    {ed::transform::TFM_TRACKBALL, "TRACKBALL", 0, "Trackball", ""},
    {ed::transform::TFM_PUSHPULL, "PUSHPULL", 0, "Push/Pull", ""},
    {ed::transform::TFM_EDGE_CREASE, "CREASE", 0, "Crease", ""},
    {ed::transform::TFM_VERT_CREASE, "VERTEX_CREASE", 0, "Vertex Crease", ""},
    {ed::transform::TFM_MIRROR, "MIRROR", 0, "Mirror", ""},
    {ed::transform::TFM_BONESIZE, "BONE_SIZE", 0, "Bone Size", ""},
    {ed::transform::TFM_BONE_ENVELOPE, "BONE_ENVELOPE", 0, "Bone Envelope", ""},
    {ed::transform::TFM_BONE_ENVELOPE_DIST, "BONE_ENVELOPE_DIST", 0, "Bone Envelope Distance", ""},
    {ed::transform::TFM_CURVE_SHRINKFATTEN, "CURVE_SHRINKFATTEN", 0, "Curve Shrink/Fatten", ""},
    {ed::transform::TFM_MASK_SHRINKFATTEN, "MASK_SHRINKFATTEN", 0, "Mask Shrink/Fatten", ""},
    {ed::transform::TFM_BONE_ROLL, "BONE_ROLL", 0, "Bone Roll", ""},
    {ed::transform::TFM_TIME_TRANSLATE, "TIME_TRANSLATE", 0, "Time Translate", ""},
    {ed::transform::TFM_TIME_SLIDE, "TIME_SLIDE", 0, "Time Slide", ""},
    {ed::transform::TFM_TIME_SCALE, "TIME_SCALE", 0, "Time Scale", ""},
    {ed::transform::TFM_TIME_EXTEND, "TIME_EXTEND", 0, "Time Extend", ""},
    {ed::transform::TFM_BWEIGHT, "BWEIGHT", 0, "Bevel Weight", ""},
    {ed::transform::TFM_ALIGN, "ALIGN", 0, "Align", ""},
    {ed::transform::TFM_EDGE_SLIDE, "EDGESLIDE", 0, "Edge Slide", ""},
    {ed::transform::TFM_SEQ_SLIDE, "SEQSLIDE", 0, "Sequence Slide", ""},
    {ed::transform::TFM_GPENCIL_OPACITY, "GPENCIL_OPACITY", 0, "Grease Pencil Opacity", ""},
    {0, nullptr, 0, nullptr, nullptr},
};

namespace ed::transform {

static wmOperatorStatus select_orientation_exec(bContext *C, wmOperator *op)
{
  Scene *scene = CTX_data_scene(C);

  int orientation = RNA_enum_get(op->ptr, "orientation");

  BKE_scene_orientation_slot_set_index(&scene->orientation_slots[SCE_ORIENT_DEFAULT], orientation);

  WM_event_add_notifier(C, NC_SCENE | ND_TOOLSETTINGS, nullptr);
  WM_event_add_notifier(C, NC_SPACE | ND_SPACE_VIEW3D, nullptr);

  wmMsgBus *mbus = CTX_wm_message_bus(C);
  WM_msg_publish_rna_prop(mbus, &scene->id, scene, TransformOrientationSlot, type);

  return OPERATOR_FINISHED;
}

static wmOperatorStatus select_orientation_invoke(bContext *C,
                                                  wmOperator * /*op*/,
                                                  const wmEvent * /*event*/)
{
  ui::PopupMenu *pup = ui::popup_menu_begin(C, IFACE_("Orientation"), ICON_NONE);
  ui::Layout &layout = *ui::popup_menu_layout(pup);
  layout.op_enum("TRANSFORM_OT_select_orientation", "orientation");
  popup_menu_end(C, pup);

  return OPERATOR_INTERFACE;
}

static void TRANSFORM_OT_select_orientation(wmOperatorType *ot)
{
  PropertyRNA *prop;

  /* Identifiers. */
  ot->name = "Select Orientation";
  ot->description = "Select transformation orientation";
  ot->idname = "TRANSFORM_OT_select_orientation";
  ot->flag = OPTYPE_UNDO;

  /* API callbacks. */
  ot->invoke = select_orientation_invoke;
  ot->exec = select_orientation_exec;
  ot->poll = ED_operator_view3d_active;

  prop = RNA_def_property(ot->srna, "orientation", PROP_ENUM, PROP_NONE);
  RNA_def_property_ui_text(prop, "Orientation", "Transformation orientation");
  RNA_def_enum_funcs(prop, rna_TransformOrientation_itemf);
}

static wmOperatorStatus delete_orientation_exec(bContext *C, wmOperator * /*op*/)
{
  Scene *scene = CTX_data_scene(C);
  BIF_removeTransformOrientationIndex(C,
                                      scene->orientation_slots[SCE_ORIENT_DEFAULT].index_custom);

  WM_event_add_notifier(C, NC_SCENE | NA_EDITED, scene);

  wmMsgBus *mbus = CTX_wm_message_bus(C);
  WM_msg_publish_rna_prop(mbus, &scene->id, scene, Scene, transform_orientation_slots);

  return OPERATOR_FINISHED;
}

static wmOperatorStatus delete_orientation_invoke(bContext *C,
                                                  wmOperator *op,
                                                  const wmEvent * /*event*/)
{
  return delete_orientation_exec(C, op);
}

static bool delete_orientation_poll(bContext *C)
{
  if (ED_operator_areaactive(C) == 0) {
    return false;
  }

  Scene *scene = CTX_data_scene(C);
  return ((scene->orientation_slots[SCE_ORIENT_DEFAULT].type >= V3D_ORIENT_CUSTOM) &&
          (scene->orientation_slots[SCE_ORIENT_DEFAULT].index_custom != -1));
}

static void TRANSFORM_OT_delete_orientation(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Delete Orientation";
  ot->description = "Delete transformation orientation";
  ot->idname = "TRANSFORM_OT_delete_orientation";
  ot->flag = OPTYPE_UNDO;

  /* API callbacks. */
  ot->invoke = delete_orientation_invoke;
  ot->exec = delete_orientation_exec;
  ot->poll = delete_orientation_poll;
}

static wmOperatorStatus create_orientation_exec(bContext *C, wmOperator *op)
{
  char name[MAX_NAME];
  const bool use = RNA_boolean_get(op->ptr, "use");
  const bool overwrite = RNA_boolean_get(op->ptr, "overwrite");
  const bool use_view = RNA_boolean_get(op->ptr, "use_view");
  View3D *v3d = CTX_wm_view3d(C);
  Scene *scene = CTX_data_scene(C);

  RNA_string_get(op->ptr, "name", name);

  if (use && !v3d) {
    BKE_report(op->reports,
               RPT_ERROR,
               "Create Orientation's 'use' parameter only valid in a 3DView context");
    return OPERATOR_CANCELLED;
  }

  if (!BIF_createTransformOrientation(C, op->reports, name, use_view, use, overwrite)) {
    BKE_report(op->reports, RPT_ERROR, "Unable to create orientation");
    return OPERATOR_CANCELLED;
  }

  if (use) {
    wmMsgBus *mbus = CTX_wm_message_bus(C);
    WM_msg_publish_rna_prop(mbus, &scene->id, scene, Scene, transform_orientation_slots);
    WM_event_add_notifier(C, NC_SCENE | NA_EDITED, scene);
  }

  WM_event_add_notifier(C, NC_SPACE | ND_SPACE_VIEW3D, nullptr);

  return OPERATOR_FINISHED;
}

/* Keep the default and sibling slots intact, even during notification and undo. */
static bool axismeld_point_orientation(bContext *C, float r_mat[3][3])
{
  const Object *ob = CTX_data_edit_object(C);
  if (!ob || ob != CTX_data_active_object(C) || ob->type != OB_MESH) {
    return false;
  }
  const BMesh *bm = BKE_editmesh_bmesh_get(ob);
  if (!bm || bm->selectmode != SCE_SELECT_VERTEX || bm->totvertsel != 2 ||
      bm->totedgesel > 1 || bm->totfacesel != 0)
  {
    return false;
  }
  const BMEditSelection *a = bm->selected.first();
  const BMEditSelection *b = bm->selected.last();
  if (!a || !b || a->next != b || a->htype != BM_VERT || b->htype != BM_VERT) {
    return false;
  }
  const BMVert *start = reinterpret_cast<const BMVert *>(a->ele);
  const BMVert *end = reinterpret_cast<const BMVert *>(b->ele);
  if (!BM_elem_flag_test(start, BM_ELEM_SELECT) || !BM_elem_flag_test(end, BM_ELEM_SELECT) ||
      BM_elem_flag_test(start, BM_ELEM_HIDDEN) || BM_elem_flag_test(end, BM_ELEM_HIDDEN))
  {
    return false;
  }
  /* Never use edge winding or vertex normals to choose the sign of the aimed axis. */
  float direction[3], frame[3][3];
  sub_v3_v3v3(direction, end->co, start->co);
  mul_mat3_m4_v3(ob->object_to_world().ptr(), direction);
  const float length_sq = len_squared_v3(direction);
  if (!std::isfinite(length_sq) || length_sq <= 1e-14f || !createSpaceNormal(frame, direction)) {
    return false;
  }
  copy_v3_v3(r_mat[0], frame[2]);
  negate_v3_v3(r_mat[1], frame[0]);
  negate_v3_v3(r_mat[2], frame[1]);
  return true;
}

static wmOperatorStatus axismeld_create_orientation_exec(bContext *C, wmOperator *op)
{
  Scene *scene = CTX_data_scene(C);
  const int slot_index = RNA_int_get(op->ptr, "slot");
  if (!scene || scene->id.lib || !ID_IS_EDITABLE(scene) || ID_IS_OVERRIDE_LIBRARY(scene) ||
      !CTX_wm_view3d(C) || !CTX_wm_region_view3d(C) || !CTX_data_active_object(C) ||
      !ELEM(CTX_data_mode_enum(C), CTX_MODE_OBJECT, CTX_MODE_EDIT_MESH) ||
      !(U.uiflag & USER_GLOBALUNDO) || !U.undosteps || (op->flag & (OP_IS_REPEAT | OP_IS_REPEAT_LAST)) ||
      !ELEM(slot_index, SCE_ORIENT_TRANSLATE, SCE_ORIENT_ROTATE, SCE_ORIENT_SCALE))
  {
    return OPERATOR_CANCELLED;
  }

  const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
  const std::string name = RNA_string_get(op->ptr, "name");
  int unused;
  if (name.empty() || name.size() >= sizeof(TransformOrientation::name) || name == "DEFAULT" ||
      RNA_enum_value_from_id(rna_enum_transform_orientation_items, name.c_str(), &unused))
  {
    BKE_report(op->reports, RPT_WARNING, zh ? "方向名称无效或已保留" : "Invalid or reserved orientation name");
    return OPERATOR_CANCELLED;
  }
  int index = 0;
  for (const TransformOrientation &item : scene->transform_spaces) {
    if (name == item.name) {
      BKE_report(op->reports, RPT_WARNING, zh ? "此方向名已存在" : "Orientation name already exists");
      return OPERATOR_CANCELLED;
    }
    index++;
  }

  /* With overwrite and activate both off, the native builder only appends a new entry. */
  if (RNA_boolean_get(op->ptr, "from_live_object")) {
    const Object *target = ED_view3d_axismeld_live_object(C);
    if (!target || slot_index == SCE_ORIENT_ROTATE || RNA_boolean_get(op->ptr, "toward_point")) {
      return OPERATOR_CANCELLED;
    }
    float matrix[3][3];
    copy_m3_m4(matrix, target->object_to_world().ptr());
    normalize_m3(matrix);
    if (!is_orthonormal_m3(matrix) || !(determinant_m3_array(matrix) > 0.0f) ||
        !addMatrixSpace(C, matrix, name.c_str(), false))
    {
      return OPERATOR_CANCELLED;
    }
  }
  else if (RNA_boolean_get(op->ptr, "toward_point")) {
    float matrix[3][3];
    if (!axismeld_point_orientation(C, matrix) || !addMatrixSpace(C, matrix, name.c_str(), false)) {
      return OPERATOR_CANCELLED;
    }
  }
  else if (!BIF_createTransformOrientation(C, op->reports, name.c_str(), false, false, false)) {
    return OPERATOR_CANCELLED;
  }
  TransformOrientation *created = BKE_scene_transform_orientation_find(scene, index);
  if (!created) {
    return OPERATOR_CANCELLED;
  }
  const float determinant = determinant_m3_array(created->mat);
  if (name != created->name || !std::isfinite(determinant) || std::abs(determinant - 1.0f) > 1e-5f) {
    BLI_remlink(&scene->transform_spaces, created);
    MEM_delete(created);
    BKE_report(op->reports, RPT_WARNING, zh ? "无法创建有效方向" : "Cannot create a valid orientation");
    return OPERATOR_CANCELLED;
  }
  TransformOrientationSlot &slot = scene->orientation_slots[slot_index];
  BKE_scene_orientation_slot_set_index(&slot, V3D_ORIENT_CUSTOM + index);
  slot.flag |= SELECT;
  DEG_id_tag_update(&scene->id, ID_RECALC_SYNC_TO_EVAL);
  wmMsgBus *mbus = CTX_wm_message_bus(C);
  WM_msg_publish_rna_prop(mbus, &scene->id, scene, Scene, transform_orientation_slots);
  WM_event_add_notifier(C, NC_SCENE | NA_EDITED, scene);
  WM_event_add_notifier(C, NC_SPACE | ND_SPACE_VIEW3D, nullptr);
  return OPERATOR_FINISHED;
}

static void TRANSFORM_OT_axismeld_create_orientation(wmOperatorType *ot)
{
  ot->name = "Create Tool Orientation";
  ot->description = "Create a named orientation from selection for one transform tool";
  ot->idname = "TRANSFORM_OT_axismeld_create_orientation";
  ot->flag = OPTYPE_UNDO | OPTYPE_INTERNAL;
  ot->exec = axismeld_create_orientation_exec;
  ot->poll = ED_operator_areaactive;
  RNA_def_string(ot->srna, "name", nullptr, 0, "Name", "New orientation name");
  RNA_def_int(ot->srna, "slot", 1, 1, 3, "Tool Slot", "Transform orientation slot", 1, 3);
  RNA_def_boolean(ot->srna, "toward_point", false, "Aim X at Last Vertex", "Use two ordered vertices");
  RNA_def_boolean(ot->srna, "from_live_object", false, "Live Object Axis", "Copy the live mesh's axes");
}

static void TRANSFORM_OT_create_orientation(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Create Orientation";
  ot->description = "Create transformation orientation from selection";
  ot->idname = "TRANSFORM_OT_create_orientation";
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  /* API callbacks. */
  ot->exec = create_orientation_exec;
  ot->poll = ED_operator_areaactive;

  RNA_def_string(
      ot->srna, "name", nullptr, MAX_NAME, "Name", "Name of the new custom orientation");
  RNA_def_boolean(
      ot->srna,
      "use_view",
      false,
      "Use View",
      "Use the current view instead of the active object to create the new orientation");

  WM_operatortype_props_advanced_begin(ot);

  RNA_def_boolean(
      ot->srna, "use", false, "Use After Creation", "Select orientation after its creation");
  RNA_def_boolean(ot->srna,
                  "overwrite",
                  false,
                  "Overwrite Previous",
                  "Overwrite previously created orientation with same name");
}

#ifdef USE_LOOPSLIDE_HACK
/**
 * Special hack for #MESH_OT_loopcut_slide so we get back to the selection mode
 * Do this for all meshes in multi-object edit-mode so their select-mode is in sync
 * for following operators
 */
static void transformops_loopsel_hack(bContext *C, wmOperator *op)
{
  if (op->type->idname == OP_EDGE_SLIDE) {
    if (op->opm && op->opm->opm && op->opm->opm->prev) {
      wmOperator *op_prev = op->opm->opm->prev;
      Scene *scene = CTX_data_scene(C);
      bool mesh_select_mode[3];
      PropertyRNA *prop = RNA_struct_find_property(op_prev->ptr, "mesh_select_mode_init");

      if (prop && RNA_property_is_set(op_prev->ptr, prop)) {
        ToolSettings *ts = scene->toolsettings;
        short selectmode_orig;

        RNA_property_boolean_get_array(op_prev->ptr, prop, mesh_select_mode);
        selectmode_orig = ((mesh_select_mode[0] ? SCE_SELECT_VERTEX : 0) |
                           (mesh_select_mode[1] ? SCE_SELECT_EDGE : 0) |
                           (mesh_select_mode[2] ? SCE_SELECT_FACE : 0));

        /* Still switch if we were originally in face select mode. */
        if ((ts->selectmode != selectmode_orig) && (selectmode_orig != SCE_SELECT_FACE)) {
          ts->selectmode = selectmode_orig;
          EDBM_selectmode_set_multi(C, selectmode_orig);
        }
      }
    }
  }
}
#else
/* Prevent removal by cleanup. */
#  error "loopslide hack removed!"
#endif /* USE_LOOPSLIDE_HACK */

/* View-specific tool drags cannot be replayed from a value alone. This marker is
 * not inherited by the next drag. */
static constexpr char world_drag_marker[] = "axismeld_world_drag";

static bool world_drag_recorded(wmOperator *op)
{
  return RNA_struct_property_is_set(op->ptr, world_drag_marker) &&
         RNA_boolean_get(op->ptr, world_drag_marker);
}

static bool axismeld_geometry_transform(wmOperator *op)
{
  for (const char *name : {"cursor_transform", "texture_space", "gpencil_strokes", "view2d_edge_pan"}) {
    if (RNA_struct_property_is_set(op->ptr, name) && RNA_boolean_get(op->ptr, name)) {
      return false;
    }
  }
  return !RNA_struct_property_is_set(op->ptr, "axismeld_pivot_owner") ||
         RNA_int_get(op->ptr, "axismeld_pivot_owner") == 0;
}

static const View3D *axismeld_tool_drag_view(bContext *C,
                                         wmOperator *op,
                                         const wmEvent *event,
                                         const int mode)
{
  if (!event || !ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE) ||
      !WM_event_is_mouse_drag_or_press(event) || !(op->flag & OP_IS_INVOKE) || op->opm ||
      (op->flag & (OP_IS_REPEAT | OP_IS_REPEAT_LAST)) || !op->reports ||
      (op->reports->flag & RPT_OP_HOLD) || !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026"))
  {
    return nullptr;
  }
  const View3D *v3d = CTX_wm_view3d(C);
  if (!v3d) {
    return nullptr;
  }
  const ScrArea *area = CTX_wm_area(C);
  const ARegion *region = CTX_wm_region(C);
  if (!area || area->spacetype != SPACE_VIEW3D || !region || region->regiontype != RGN_TYPE_WINDOW ||
      !CTX_wm_region_view3d(C) || !CTX_wm_window(C) || !screen_maya_layout(CTX_wm_window(C)) ||
      !ELEM(CTX_data_mode_enum(C), CTX_MODE_EDIT_MESH, CTX_MODE_OBJECT))
  {
    return nullptr;
  }
  const bToolRef *tool = area->runtime.tool;
  if (!tool ||
      !((mode == TFM_TRANSLATION && STREQ(op->idname, OP_TRANSLATION) &&
         STREQ(tool->idname, "builtin.move")) ||
        (mode == TFM_RESIZE && STREQ(op->idname, OP_RESIZE) &&
         STREQ(tool->idname, "builtin.scale")) ||
        (STREQ(tool->idname, "builtin.rotate") &&
         ((mode == TFM_ROTATION && STREQ(op->idname, OP_ROTATION)) ||
          (mode == TFM_TRACKBALL && STREQ(op->idname, OP_TRACKBALL))))))
  {
    return nullptr;
  }

  /* Both the native transform handles and the 3D View Tool keymaps set this
   * explicitly. Do not infer a tool gesture from the user's release preference. */
  if (!RNA_struct_property_is_set(op->ptr, "release_confirm") ||
      !RNA_boolean_get(op->ptr, "release_confirm") || RNA_struct_property_is_set(op->ptr, "value"))
  {
    return nullptr;
  }
  return axismeld_geometry_transform(op) ? v3d : nullptr;
}

static AxisMeldPivotTarget component_pivot_target(const int mode)
{
  if (ELEM(mode, TFM_ROTATION, TFM_TRACKBALL)) {
    return AxisMeldPivotTarget::Rotate;
  }
  return mode == TFM_RESIZE ? AxisMeldPivotTarget::Scale : AxisMeldPivotTarget::Shared;
}

static bool component_pivot_confirm(bContext *C, TransInfo *t)
{
  const uint64_t stamp = t->axismeld_component_pivot_stamp ?
                             t->axismeld_component_pivot_stamp :
                             t->axismeld_split_pivot_stamp;
  if (CTX_wm_view3d(C) != t->view || CTX_wm_region(C) != t->region ||
      ED_view3d_axismeld_component_pivot_stamp(C) != stamp ||
      ED_view3d_axismeld_component_pivot_split(C) != bool(t->axismeld_split_pivot_stamp))
  {
    return false;
  }
  float axes[3][3], position[3];
  const bool has_center = ED_view3d_axismeld_component_pivot_get(
      C, position, component_pivot_target(t->mode));
  if (has_center != bool(t->axismeld_component_pivot_stamp) ||
      (has_center && !equals_v3v3(position, t->axismeld_component_pivot)) ||
      ED_view3d_axismeld_component_pivot_pinned(C) != t->axismeld_component_pinned ||
      ED_view3d_axismeld_component_pivot_axes_get(C, axes) != t->axismeld_component_axes ||
      (t->axismeld_component_axes && !equals_m3m3(axes, t->orient[O_SCENE].matrix)))
  {
    return false;
  }
  if (t->mode != TFM_TRANSLATION) {
    return ELEM(t->mode, TFM_ROTATION, TFM_TRACKBALL, TFM_RESIZE);
  }

  if (t->axismeld_component_pinned) {
    /* The selected geometry moves relative to a fixed world reference. */
    return true;
  }

  /* Use the same final world delta as gizmo_modal, including snapping and numeric input. */
  float matrix[4][4];
  unit_m4(matrix);
  if (has_center) {
    copy_v3_v3(matrix[3], t->axismeld_component_pivot);
  }
  if (!transform_apply_matrix(t, matrix) || !is_finite_v3(matrix[3])) {
    return false;
  }
  if (has_center) {
    sub_v3_v3(matrix[3], t->axismeld_component_pivot);
  }
  return is_zero_v3(matrix[3]) || ED_view3d_axismeld_component_pivot_translate(C, matrix[3]);
}

static void transformops_exit(bContext *C, wmOperator *op)
{
#ifdef USE_LOOPSLIDE_HACK
  transformops_loopsel_hack(C, op);
#endif

  TransInfo *t = static_cast<TransInfo *>(op->customdata);
  if (t->mode == TFM_TRANSLATION && t->state == TRANS_CONFIRM && (t->flag & T_MODAL) &&
      !is_zero_v3(t->axismeld_snap.individual_grid) && STREQ(op->idname, "TRANSFORM_OT_translate"))
  {
    RNA_float_set_array(op->ptr, "axismeld_grid_steps", t->axismeld_snap.individual_grid);
  }
  if (t->axismeld_pivot.object && t->state == TRANS_CONFIRM && t->mode == TFM_TRANSLATION &&
      (t->options & CTX_OBMODE_XFORM_OBDATA))
  {
    axismeld_pivot_finish(C, t->axismeld_pivot);
  }
  if ((t->axismeld_world_mirror_axis || t->axismeld_component_pivot_stamp ||
       (t->axismeld_split_pivot_stamp && t->mode == TFM_TRANSLATION) ||
       t->axismeld_uv_corrected || t->axismeld_global_soft_written ||
       (t->axismeld_soft_curve && (t->flag & T_PROP_EDIT))) &&
      t->state == TRANS_CONFIRM)
  {
    RNA_boolean_set(op->ptr, world_drag_marker, true);
  }
  saveTransform(C, t, op);
  MEM_delete(t);
  op->customdata = nullptr;
  G.moving = 0;
}

static int transformops_mode(wmOperator *op)
{
  for (TransformModeItem *tmode = transform_modes; tmode->idname; tmode++) {
    if (op->type->idname == tmode->idname) {
      return tmode->mode;
    }
  }

  return RNA_enum_get(op->ptr, "mode");
}

static int transformops_data(bContext *C, wmOperator *op, const wmEvent *event)
{
  int retval = 1;
  if (op->customdata == nullptr) {
    if (world_drag_recorded(op)) {
      const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
      BKE_report(op->reports,
                 RPT_WARNING,
                 zh ? "世界对称、组件枢轴、自定义衰减、全局衰减或保留 UV 的拖动无法直接重放，请撤销后重新拖动" :
                      "Cannot replay a world symmetry, component pivot, custom or global falloff, or Preserve UVs drag. "
                      "Undo and drag again");
      return 0;
    }
    TransInfo *t = MEM_new_zeroed<TransInfo>("TransInfo data2");

    t->undo_name = op->type->name;

    int mode = transformops_mode(op);
    /* The registration belongs to this 3D view, not to macros, redo or a numeric API call.
     * Guard the selection before constructing any transform data or changing the active tool. */
    if (event && mode == TFM_TRANSLATION && !op->opm && CTX_wm_view3d(C) &&
        STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") &&
        STR_ELEM(op->idname, OP_TRANSLATION, "TRANSFORM_OT_transform") &&
        !(event->modifier & (KM_ALT | KM_OSKEY)) &&
        !RNA_struct_property_is_set(op->ptr, "value") && axismeld_geometry_transform(op) &&
        ELEM(CTX_data_mode_enum(C), CTX_MODE_OBJECT, CTX_MODE_EDIT_MESH))
    {
      const AxisMeldMoveStatus status = ED_view3d_axismeld_live_move_targets(
          C, t->axismeld_snap.move_group);
      if (status == AxisMeldMoveStatus::Selected) {
        BKE_report(op->reports,
                   RPT_WARNING,
                   BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ?
                       "选区包含移动参考面，请改选或先取消激活" :
                       "Deselect the Move surfaces or clear Make Live first");
        MEM_delete(t);
        return 0;
      }
      t->axismeld_snap.group_registered = status != AxisMeldMoveStatus::Inactive;
    }
    const View3D *view = axismeld_tool_drag_view(C, op, event, mode);
    if (view && CTX_data_mode_enum(C) == CTX_MODE_EDIT_MESH) {
      t->axismeld_soft_curve = ED_view3d_axismeld_soft_profile_enabled(view, false);
      t->axismeld_global_soft_requested = ELEM(mode, TFM_TRANSLATION, TFM_ROTATION, TFM_RESIZE) &&
                                           ED_view3d_axismeld_global_soft_active(view, CTX_data_scene(C));
      t->axismeld_world_mirror_axis = view->runtime.axismeld_world_mirror_axis();
      const Scene *scene = CTX_data_scene(C);
      t->axismeld_preserve_uv = scene && scene->toolsettings &&
                                !(scene->toolsettings->uvcalc_flag & UVCALC_TRANSFORM_CORRECT) &&
                                ED_view3d_axismeld_preserve_uv(view);
    }
    if (view) {
      if (!RNA_struct_property_is_set(op->ptr, "center_override") &&
          ED_view3d_axismeld_component_pivot_get(C, nullptr))
      {
        /* A strong check can invalidate the old center while reporting a new valid selection. */
        const uint64_t stamp = ED_view3d_axismeld_component_pivot_stamp(C);
        const bool split = ED_view3d_axismeld_component_pivot_split(C);
        const bool has_center = ED_view3d_axismeld_component_pivot_get(
            C, t->axismeld_component_pivot, component_pivot_target(mode));
        t->axismeld_split_pivot_stamp = split ? stamp : 0;
        t->axismeld_component_pivot_stamp = has_center ? stamp : 0;
        t->axismeld_component_pinned = ED_view3d_axismeld_component_pivot_pinned(C);
        if (!stamp || (!has_center && !split) ||
            (has_center && !is_finite_v3(t->axismeld_component_pivot)))
        {
          BKE_report(op->reports,
                     RPT_WARNING,
                     BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ?
                         "组件枢轴已失效，请重新设置" :
                         "Component pivot expired. Set the pivot again");
          MEM_delete(t);
          return 0;
        }
      }
    }
    if (t->axismeld_world_mirror_axis) {
      const Object *ob = CTX_data_edit_object(C);
      const BMesh *bm = ob && ob->type == OB_MESH ? BKE_editmesh_bmesh_get(ob) : nullptr;
      if (!bm || !bm->totvertsel) {
        BKE_report(op->reports,
                   RPT_WARNING,
                   BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ?
                       "世界对称需要选中可见的网格元素" :
                       "Select visible mesh elements for world symmetry");
        MEM_delete(t);
        return 0;
      }
    }
    retval = initTransform(C, t, op, event, mode);

    /* Store data. */
    if (retval) {
      if (t->mode == TFM_EDGE_SLIDE && !op->opm && STREQ(op->type->idname, OP_EDGE_SLIDE) &&
          RNA_boolean_get(op->ptr, "axismeld_slide_drag") &&
          !RNA_boolean_get(op->ptr, "single_side") && CTX_data_mode_enum(C) == CTX_MODE_EDIT_MESH &&
          CTX_wm_region_view3d(C) && ED_view3d_axismeld_maya_panel(C))
      {
        const bToolRef *tool = WM_toolsystem_ref_from_context(C);
        if (tool && STREQ(tool->idname, "builtin.edge_slide")) {
          if (event && event->type == MIDDLEMOUSE && WM_event_is_mouse_drag_or_press(event) &&
              (t->flag & T_RELEASE_CONFIRM))
          {
            axismeld_slide_drag_begin(t, (event->modifier & KM_CTRL) != 0, -1);
          }
          else if (!event && (op->flag & (OP_IS_REPEAT | OP_IS_REPEAT_LAST))) {
            const int side = RNA_int_get(op->ptr, "axismeld_slide_side");
            if (side >= 0) {
              axismeld_slide_drag_begin(t, (side & 2) != 0, side & 1);
            }
          }
        }
      }
      if (t->mode == TFM_TRANSLATION && (t->options & CTX_OBMODE_XFORM_OBDATA)) {
        axismeld_pivot_begin(C, op, t->axismeld_pivot);
      }
      G.moving = special_transform_moving(t);
      op->customdata = t;
    }
    else {
      MEM_delete(t);
    }
  }

  return retval; /* Return 0 on error. */
}

static wmOperatorStatus transform_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  wmOperatorStatus exit_code = OPERATOR_PASS_THROUGH;

  TransInfo *t = static_cast<TransInfo *>(op->customdata);
  const eTfmMode mode_prev = t->mode;

#if defined(WITH_INPUT_NDOF) && 0
  /* Stable 2D mouse coords map to different 3D coords while the 3D mouse is active
   * in other words, 2D deltas are no longer good enough!
   * disable until individual 'transformers' behave better. */

  if (event->type == NDOF_MOTION) {
    return OPERATOR_PASS_THROUGH;
  }
#endif

  /* XXX insert keys are called here, and require context. */
  t->context = C;

  if (t->mode == TFM_EDGE_SLIDE && axismeld_slide_drag_event(t, event)) {
    WM_window_status_area_tag_redraw(CTX_wm_window(C));
    exit_code = wmOperatorStatus(0);
  }
  else {
    exit_code = transformEvent(t, op, event);
  }
  t->context = nullptr;

  /* Allow navigation while transforming. */
  if (t->vod && (exit_code & OPERATOR_PASS_THROUGH)) {
    RegionView3D *rv3d = static_cast<RegionView3D *>(t->region->regiondata);
    const bool is_navigating = (rv3d->rflag & RV3D_NAVIGATING) != 0;
    if (ED_view3d_navigation_do(C, t->vod, event, t->center_global)) {
      if (!is_navigating) {
        /* Navigation has started. */

        if (t->modifiers & MOD_PRECISION) {
          /* WORKAROUND: Remove precision modification, it may have be unintentionally enabled. */
          t->modifiers &= ~MOD_PRECISION;
          t->mouse.precision = false;
          transform_input_virtual_mval_reset(t);
        }
      }

      if (rv3d->rflag & RV3D_NAVIGATING) {
        /* Navigation is running. */

        /* Do not update transform while navigating. This can be distracting. */
        return OPERATOR_RUNNING_MODAL;
      }

      {
        /* Navigation has ended. */

        /* Call before #applyMouseInput. */
        transformViewUpdate(t);

        /* Mouse input is outdated. */
        t->mval = float2(event->mval);
        applyMouseInput(t, &t->mouse, t->mval, t->values);
        t->redraw |= TREDRAW_HARD;
      }
    }
  }

  if (t->axismeld_snap.group_registered && t->state != TRANS_CANCEL &&
      (t->redraw != TREDRAW_NOTHING || t->state == TRANS_CONFIRM))
  {
    AxisMeldMoveTargets current{};
    const bool lost_targets = t->axismeld_snap.move_group.count &&
                              (ED_view3d_axismeld_live_move_targets(C, current) !=
                                   AxisMeldMoveStatus::Ready ||
                               current != t->axismeld_snap.move_group);
    if (lost_targets || ((t->options & CTX_OBJECT) && (t->flag & T_PROP_EDIT)))
    {
      BKE_report(op->reports,
                 RPT_WARNING,
                 BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ?
                     "移动参考面发生变化或启用了物体比例编辑，已取消移动" :
                     "Move cancelled: live surfaces changed or object proportional editing is on");
      t->state = TRANS_CANCEL;
    }
  }

  transformApply(C, t);

  if (t->axismeld_shift_extrude && t->state == TRANS_CONFIRM &&
      !EDBM_axismeld_shift_extrude_valid(C, *t->axismeld_shift_extrude, t->mode == TFM_RESIZE))
  {
    const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
    BKE_report(op->reports,
               RPT_WARNING,
               CTX_data_tool_settings(C)->selectmode == SCE_SELECT_EDGE ?
                   (zh ? "侧面退化或沿边界折回，已取消挤出" :
                         "Extrusion cancelled: sides collapsed or folded over the boundary") :
               t->mode == TFM_ROTATION ?
                   (zh ? "旋转未使顶面完整离开原平面或侧面退化，已取消挤出" :
                         "Extrusion cancelled: rotate the entire cap off the plane without collapsing sides") :
                   (zh ? "顶面重叠、跨越原平面或侧面退化，已取消挤出" :
                         "Extrusion cancelled: overlapping cap, crossing or degenerate sides"));
    t->state = TRANS_CANCEL;
  }
  if ((t->axismeld_component_pivot_stamp ||
       (t->axismeld_split_pivot_stamp && t->mode == TFM_TRANSLATION)) &&
      t->state == TRANS_CONFIRM &&
      !component_pivot_confirm(C, t))
  {
    BKE_report(op->reports,
               RPT_WARNING,
               BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ?
                   "组件枢轴或选区已改变，已取消变换" :
                   "Component pivot or selection changed. Transform cancelled");
    t->state = TRANS_CANCEL;
  }
  if (t->mode == TFM_EDGE_SLIDE && t->state == TRANS_CONFIRM) {
    axismeld_slide_drag_save(t, op);
  }
  exit_code |= transformEnd(C, t);

  if ((exit_code & OPERATOR_RUNNING_MODAL) == 0) {
    transformops_exit(C, op);
    exit_code &= ~OPERATOR_PASS_THROUGH; /* Preventively remove pass-through. */
  }
  else {
    if (mode_prev != t->mode && !t->axismeld_snap.surface &&
        !STREQ(op->type->idname, "TRANSFORM_OT_axismeld_shift_drag"))
    {
      /* WARNING: this is not normal to switch operator types
       * normally it would not be supported but transform happens
       * to share callbacks between different operators. */
      wmOperatorType *ot_new = nullptr;
      TransformModeItem *item = transform_modes;
      while (item->idname) {
        if (item->mode == t->mode) {
          ot_new = WM_operatortype_find(item->idname, false);
          break;
        }
        item++;
      }

      BLI_assert(ot_new != nullptr);
      if (ot_new) {
        WM_operator_type_set(op, ot_new);
        t->keymap = WM_keymap_active(CTX_wm_manager(C), op->type->modalkeymap);
      }
      /* End suspicious code. */
    }
  }

  return exit_code;
}

static void transform_cancel(bContext *C, wmOperator *op)
{
  TransInfo *t = static_cast<TransInfo *>(op->customdata);

  t->state = TRANS_CANCEL;
  transformEnd(C, t);
  transformops_exit(C, op);
}

static wmOperatorStatus transform_exec(bContext *C, wmOperator *op)
{
  TransInfo *t;

  if (!transformops_data(C, op, nullptr)) {
    G.moving = 0;
    return OPERATOR_CANCELLED;
  }

  t = static_cast<TransInfo *>(op->customdata);

  t->options |= CTX_AUTOCONFIRM;

  transformApply(C, t);

  transformEnd(C, t);

  transformops_exit(C, op);

  WM_event_add_notifier(C, NC_OBJECT | ND_TRANSFORM, nullptr);

  return OPERATOR_FINISHED;
}

template<bool MouseDown>
static wmToolHandoff transform_tool_handoff(wmOperator *step, int modal_action)
{
  const auto &data = *static_cast<const TransInfo *>(step->customdata);
  if (data.spacetype != SPACE_VIEW3D ||
      (data.options & (CTX_CAMERA | CTX_CURSOR | CTX_TEXTURE_SPACE)) ||
      (data.modifiers & MOD_EDIT_SNAP_SOURCE) || ED_numinput_is_editing_expression(data.num) ||
      (modal_action == WM_TOOL_NUMERIC_INPUT && hasNumInput(&data.num)))
  {
    return wmToolHandoff::Keep;
  }
  if (MouseDown && (data.flag & T_RELEASE_CONFIRM) && ELEM(data.launch_event, LEFTMOUSE, MIDDLEMOUSE))
  {
    return wmToolHandoff::Consume;
  }
  return wmToolHandoff::Confirm;
}

static wmOperatorStatus transform_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  if (!transformops_data(C, op, event)) {
    G.moving = 0;
    return OPERATOR_CANCELLED;
  }

  /* When modal, allow 'value' to set initial offset. */
  if ((event == nullptr) && RNA_struct_property_is_set(op->ptr, "value")) {
    return transform_exec(C, op);
  }

  /* Menu invocation can inherit a mouse release. The button type and release-confirm
   * preference alone do not tell us whether a drag is still in progress. */
  const bool mouse_down = event && WM_event_is_mouse_drag_or_press(event);
  WM_modal_tool_handoff_set(WM_event_add_modal_handler(C, op),
                            mouse_down ? transform_tool_handoff<true> :
                                         transform_tool_handoff<false>);

  /* Use when modal input has some transformation to begin with. */
  TransInfo *t = static_cast<TransInfo *>(op->customdata);
  if ((t->flag & T_NO_CURSOR_WRAP) == 0) {
    op->flag |= OP_IS_MODAL_GRAB_CURSOR; /* XXX maybe we want this with the gizmo only? */
  }
  if (!is_zero_v4(t->values_modal_offset)) [[unlikely]] {
    transformApply(C, t);
  }

  return OPERATOR_RUNNING_MODAL;
}

static bool transform_poll_property(const bContext *C, wmOperator *op, const PropertyRNA *prop)
{
  if (world_drag_recorded(op)) {
    return false;
  }
  const char *prop_id = RNA_property_identifier(prop);

  /* Orientation/Constraints. */
  if (STRPREFIX(prop_id, "constraint")) {
    /* Hide orientation axis if no constraints are set, since it won't be used. */
    PropertyRNA *prop_con = RNA_struct_find_property(op->ptr, "orient_type");
    if (!ELEM(prop_con, nullptr, prop)) {

      /* Special case: show constraint axis if we don't have values,
       * needed for mirror operator. */
      if (STREQ(prop_id, "constraint_axis") &&
          (RNA_struct_find_property(op->ptr, "value") == nullptr))
      {
        return true;
      }

      return false;
    }
    return true;
  }

  /* Orientation Axis. */
  if (STREQ(prop_id, "orient_axis")) {
    eTfmMode mode = eTfmMode(transformops_mode(op));
    return mode != TFM_ALIGN;
  }

  /* Proportional Editing. */
  if (STRPREFIX(prop_id, "proportional") || STRPREFIX(prop_id, "use_proportional")) {
    ScrArea *area = CTX_wm_area(C);
    if (area->spacetype == SPACE_NLA) {
      /* Hide properties that are not supported in some spaces. */
      return false;
    }

    PropertyRNA *prop_pet = RNA_struct_find_property(op->ptr, "use_proportional_edit");
    if ((prop_pet != prop) && (RNA_property_boolean_get(op->ptr, prop_pet) == false)) {
      /* If "use_proportional_edit" is false, hide:
       * - "proportional_edit_falloff",
       * - "proportional_size",
       * - "use_proportional_connected",
       * - "use_proportional_projected". */
      return false;
    }
    return true;
  }

  /* Snapping. */
  if (STREQ(prop_id, "use_snap_project")) {
    return RNA_boolean_get(op->ptr, "snap");
  }

  if (STREQ(prop_id, "use_even_offset")) {
    /* Even offset isn't meaningful for individual faces. */
    if (op->opm && STREQ(op->opm->idname, "MESH_OT_extrude_faces_move")) {
      return false;
    }
    return true;
  }

  /* #P_CORRECT_UV. */
  if (STREQ(prop_id, "correct_uv")) {
    ScrArea *area = CTX_wm_area(C);
    return area->spacetype == SPACE_VIEW3D;
  }

  return true;
}

void properties_register(wmOperatorType *ot, int flags)
{
  PropertyRNA *prop;

  if (ot->invoke == transform_invoke &&
      STR_ELEM(ot->idname, OP_TRANSLATION, OP_ROTATION, OP_RESIZE, OP_TRACKBALL))
  {
    prop = RNA_def_boolean(ot->srna, world_drag_marker, false, "Viewport Transform Gesture", "");
    RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  }

  if (flags & P_ORIENT_AXIS) {
    prop = RNA_def_property(ot->srna, "orient_axis", PROP_ENUM, PROP_NONE);
    RNA_def_property_ui_text(prop, "Axis", "");
    RNA_def_property_enum_default(prop, 2);
    RNA_def_property_enum_items(prop, rna_enum_axis_xyz_items);
    RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  }
  if (flags & P_ORIENT_AXIS_ORTHO) {
    prop = RNA_def_property(ot->srna, "orient_axis_ortho", PROP_ENUM, PROP_NONE);
    RNA_def_property_ui_text(prop, "Axis Ortho", "");
    RNA_def_property_enum_default(prop, 0);
    RNA_def_property_enum_items(prop, rna_enum_axis_xyz_items);
    RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  }

  if (flags & P_ORIENT_MATRIX) {
    prop = RNA_def_property(ot->srna, "orient_type", PROP_ENUM, PROP_NONE);
    RNA_def_property_ui_text(prop, "Orientation", "Transformation orientation");
    RNA_def_enum_funcs(prop, rna_TransformOrientation_itemf);

    /* Set by 'orient_type' or gizmo which acts on non-standard orientation. */
    prop = RNA_def_float_matrix(
        ot->srna, "orient_matrix", 3, 3, nullptr, 0.0f, 0.0f, "Matrix", "", 0.0f, 0.0f);
    RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);

    /* Only use 'orient_matrix' when 'orient_matrix_type == orient_type',
     * this allows us to reuse the orientation set by a gizmo for eg, without disabling the ability
     * to switch over to other orientations. */
    prop = RNA_def_property(ot->srna, "orient_matrix_type", PROP_ENUM, PROP_NONE);
    RNA_def_property_ui_text(prop, "Matrix Orientation", "");
    RNA_def_enum_funcs(prop, rna_TransformOrientation_itemf);
    RNA_def_property_flag(prop, PROP_HIDDEN);
  }

  if (flags & P_CONSTRAINT) {
    RNA_def_boolean_vector(ot->srna, "constraint_axis", 3, nullptr, "Constraint Axis", "");
  }

  if (flags & P_MIRROR) {
    prop = RNA_def_boolean(ot->srna, "mirror", false, "Mirror Editing", "");
    if ((flags & P_MIRROR_DUMMY) == P_MIRROR_DUMMY) {
      /* Only used so macros can disable this option. */
      RNA_def_property_flag(prop, PROP_HIDDEN);
    }
  }

  if (flags & P_PROPORTIONAL) {
    RNA_def_boolean(ot->srna, "use_proportional_edit", false, "Proportional Editing", "");
    prop = RNA_def_enum(ot->srna,
                        "proportional_edit_falloff",
                        rna_enum_proportional_falloff_items,
                        0,
                        "Proportional Falloff",
                        "Falloff type for proportional editing mode");
    /* Abusing id_curve :/ */
    RNA_def_property_translation_context(prop, BLT_I18NCONTEXT_ID_CURVE_LEGACY);
    RNA_def_float(ot->srna,
                  "proportional_size",
                  1,
                  T_PROP_SIZE_MIN,
                  T_PROP_SIZE_MAX,
                  "Proportional Size",
                  "",
                  0.001f,
                  100.0f);

    RNA_def_boolean(ot->srna, "use_proportional_connected", false, "Connected", "");
    RNA_def_boolean(ot->srna, "use_proportional_projected", false, "Projected (2D)", "");
  }

  if (flags & P_SNAP) {
    prop = RNA_def_boolean(ot->srna, "snap", false, "Use Snapping Options", "");
    RNA_def_property_flag(prop, PROP_HIDDEN);

    if ((flags & P_GEO_SNAP) == P_GEO_SNAP) {
      prop = RNA_def_enum_flag(ot->srna,
                               "snap_elements",
                               rna_enum_snap_element_items,
                               SCE_SNAP_TO_INCREMENT,
                               "Snap to Elements",
                               "");
      RNA_def_property_flag(prop, PROP_HIDDEN);

      RNA_def_boolean(ot->srna, "use_snap_project", false, "Project Individual Elements", "");

      /* TODO(@gfxcoder): Rename `snap_target` to `snap_base` to avoid previous ambiguity of
       * "target" (now, "base" or "source" is geometry to be moved and "target" is geometry to
       * which moved geometry is snapped). */
      prop = RNA_def_enum(ot->srna,
                          "snap_target",
                          rna_enum_snap_source_items,
                          0,
                          "Snap Base",
                          "Point on source that will snap to target");
      RNA_def_property_flag(prop, PROP_HIDDEN);

      /* Target selection. */
      prop = RNA_def_boolean(ot->srna, "use_snap_self", true, "Target: Include Active", "");
      RNA_def_property_flag(prop, PROP_HIDDEN);
      prop = RNA_def_boolean(ot->srna, "use_snap_edit", true, "Target: Include Edit", "");
      RNA_def_property_flag(prop, PROP_HIDDEN);
      prop = RNA_def_boolean(ot->srna, "use_snap_nonedit", true, "Target: Include Non-Edited", "");
      RNA_def_property_flag(prop, PROP_HIDDEN);
      prop = RNA_def_boolean(
          ot->srna, "use_snap_selectable", false, "Target: Exclude Non-Selectable", "");
      RNA_def_property_flag(prop, PROP_HIDDEN);

      prop = RNA_def_float_vector(
          ot->srna, "snap_point", 3, nullptr, -FLT_MAX, FLT_MAX, "Point", "", -FLT_MAX, FLT_MAX);
      RNA_def_property_flag(prop, PROP_HIDDEN);

      if ((flags & P_ALIGN_SNAP) == P_ALIGN_SNAP) {
        prop = RNA_def_boolean(ot->srna, "snap_align", false, "Align with Point Normal", "");
        RNA_def_property_flag(prop, PROP_HIDDEN);
        prop = RNA_def_float_vector(ot->srna,
                                    "snap_normal",
                                    3,
                                    nullptr,
                                    -FLT_MAX,
                                    FLT_MAX,
                                    "Normal",
                                    "",
                                    -FLT_MAX,
                                    FLT_MAX);
        RNA_def_property_flag(prop, PROP_HIDDEN);
      }
    }
  }

  if (flags & P_GPENCIL_EDIT) {
    prop = RNA_def_boolean(ot->srna,
                           "gpencil_strokes",
                           false,
                           "Edit Grease Pencil",
                           "Edit selected Grease Pencil strokes");
    RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  }

  if (flags & P_CURSOR_EDIT) {
    prop = RNA_def_boolean(ot->srna, "cursor_transform", false, "Transform Cursor", "");
    RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  }

  if ((flags & P_OPTIONS) && !(flags & P_NO_TEXSPACE)) {
    prop = RNA_def_boolean(
        ot->srna, "texture_space", false, "Edit Texture Space", "Edit object data texture space");
    RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
    prop = RNA_def_boolean(
        ot->srna, "remove_on_cancel", false, "Remove on Cancel", "Remove elements on cancel");
    RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
    prop = RNA_def_boolean(ot->srna,
                           "use_duplicated_keyframes",
                           false,
                           "Duplicated Keyframes",
                           "Transform duplicated keyframes");
    RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  }

  if (flags & P_CORRECT_UV) {
    RNA_def_boolean(
        ot->srna, "correct_uv", true, "Correct UVs", "Correct UV coordinates when transforming");
  }

  if (flags & P_CENTER) {
    /* For gizmos that define their own center. */
    prop = RNA_def_property(ot->srna, "center_override", PROP_FLOAT, PROP_XYZ);
    RNA_def_property_array(prop, 3);
    RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
    RNA_def_property_ui_text(prop, "Center Override", "Force using this center value (when set)");
  }

  if (flags & P_VIEW2D_EDGE_PAN) {
    prop = RNA_def_boolean(
        ot->srna, "view2d_edge_pan", false, "Edge Pan", "Enable edge panning in 2D view");
    RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  }

  if ((flags & P_NO_DEFAULTS) == 0) {
    prop = RNA_def_boolean(ot->srna,
                           "release_confirm",
                           false,
                           "Confirm on Release",
                           "Always confirm operation when releasing button");
    RNA_def_property_flag(prop, PROP_HIDDEN);

    prop = RNA_def_boolean(
        ot->srna, "use_accurate", false, "Accurate", "Use accurate transformation");
    RNA_def_property_flag(prop, PROP_HIDDEN);
  }

  if (flags & P_POST_TRANSFORM) {
    prop = RNA_def_boolean(ot->srna,
                           "use_automerge_and_split",
                           false,
                           "Auto Merge & Split",
                           "Forces the use of Auto Merge and Split");
    RNA_def_property_flag(prop, PROP_HIDDEN);
  }

  if (flags & P_TRANSLATE_ORIGIN) {
    prop = RNA_def_boolean(ot->srna,
                           "translate_origin",
                           false,
                           "Translate Origin",
                           "Translate origin instead of selection");
    RNA_def_property_flag(prop, PROP_HIDDEN);
  }
}

static void TRANSFORM_OT_translate(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Move";
  ot->description = "Move selected items";
  ot->idname = OP_TRANSLATION;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_active_screen_and_scene;
  ot->poll_property = transform_poll_property;

  RNA_def_float_translation(
      ot->srna, "value", 3, nullptr, -FLT_MAX, FLT_MAX, "Move", "", -FLT_MAX, FLT_MAX);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot,
                      P_ORIENT_MATRIX | P_CONSTRAINT | P_PROPORTIONAL | P_MIRROR | P_ALIGN_SNAP |
                          P_OPTIONS | P_GPENCIL_EDIT | P_CURSOR_EDIT | P_VIEW2D_EDGE_PAN |
                          P_POST_TRANSFORM | P_TRANSLATE_ORIGIN);
  PropertyRNA *pivot_owner = RNA_def_int(ot->srna,
                                         "axismeld_pivot_owner",
                                         0,
                                         0,
                                         INT_MAX,
                                         "Pivot Owner",
                                         "Session identity of the mesh for this origin-only move",
                                         0,
                                         INT_MAX);
  RNA_def_property_flag(pivot_owner, PROP_HIDDEN | PROP_SKIP_SAVE);
  PropertyRNA *reset_offset = RNA_def_boolean(
      ot->srna, "axismeld_reset_offset", false, "Reset D Pivot Offset", "");
  RNA_def_property_flag(reset_offset, PROP_HIDDEN | PROP_SKIP_SAVE);
  PropertyRNA *steps = RNA_def_float_vector(ot->srna,
                                            "axismeld_grid_steps",
                                            3,
                                            nullptr,
                                            0.0f,
                                            FLT_MAX,
                                            "Individual Grid Steps",
                                            "Grid steps applied by the interactive Move operation",
                                            0.0f,
                                            FLT_MAX);
  RNA_def_property_flag(steps, PROP_HIDDEN | PROP_SKIP_SAVE);
}

static void TRANSFORM_OT_resize(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Resize";
  ot->description = "Scale (resize) selected items";
  ot->idname = OP_RESIZE;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_active_screen_and_scene;
  ot->poll_property = transform_poll_property;

  RNA_def_float_vector(
      ot->srna, "value", 3, VecOne, -FLT_MAX, FLT_MAX, "Scale", "", -FLT_MAX, FLT_MAX);

  PropertyRNA *prop;
  prop = RNA_def_float_vector(ot->srna,
                              "mouse_dir_constraint",
                              3,
                              VecZero,
                              -FLT_MAX,
                              FLT_MAX,
                              "Mouse Directional Constraint",
                              "",
                              -FLT_MAX,
                              FLT_MAX);
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot,
                      P_ORIENT_MATRIX | P_CONSTRAINT | P_PROPORTIONAL | P_MIRROR | P_GEO_SNAP |
                          P_OPTIONS | P_GPENCIL_EDIT | P_CENTER);
}

static void TRANSFORM_OT_skin_resize(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Skin Resize";
  ot->description = "Scale selected vertices' skin radii";
  ot->idname = OP_SKIN_RESIZE;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_editmesh;
  ot->poll_property = transform_poll_property;

  RNA_def_float_vector(
      ot->srna, "value", 3, VecOne, -FLT_MAX, FLT_MAX, "Scale", "", -FLT_MAX, FLT_MAX);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot,
                      P_ORIENT_MATRIX | P_CONSTRAINT | P_PROPORTIONAL | P_MIRROR | P_GEO_SNAP |
                          P_OPTIONS | P_NO_TEXSPACE);
}

static void TRANSFORM_OT_trackball(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Trackball";
  ot->description = "Trackball style rotation of selected items";
  ot->idname = OP_TRACKBALL;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_screenactive;
  ot->poll_property = transform_poll_property;

  /* Maybe we could use float_vector_xyz here too? */
  RNA_def_float_rotation(
      ot->srna, "value", 2, nullptr, -FLT_MAX, FLT_MAX, "Angle", "", -FLT_MAX, FLT_MAX);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot, P_PROPORTIONAL | P_MIRROR | P_SNAP | P_GPENCIL_EDIT | P_CENTER);
}

static void TRANSFORM_OT_rotate(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Rotate";
  ot->description = "Rotate selected items";
  ot->idname = OP_ROTATION;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_active_screen_and_scene;
  ot->poll_property = transform_poll_property;

  RNA_def_float_rotation(
      ot->srna, "value", 0, nullptr, -FLT_MAX, FLT_MAX, "Angle", "", -M_PI * 2, M_PI * 2);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot,
                      P_ORIENT_AXIS | P_ORIENT_MATRIX | P_CONSTRAINT | P_PROPORTIONAL | P_MIRROR |
                          P_GEO_SNAP | P_GPENCIL_EDIT | P_CENTER);
}

static bool tilt_poll(bContext *C)
{
  Object *obedit = CTX_data_edit_object(C);
  if (!obedit) {
    return false;
  }
  if (obedit->type == OB_CURVES_LEGACY) {
    Curve *cu = id_cast<Curve *>(obedit->data);
    return (cu->flag & CU_3D) && (nullptr != cu->editnurb);
  }
  if (obedit->type == OB_CURVES) {
    return true;
  }
  return true;
}

static void TRANSFORM_OT_tilt(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Tilt";
  /* Optional -
   * "Tilt selected vertices"
   * "Specify an extra axis rotation for selected vertices of 3D curve". */
  ot->description = "Tilt selected control vertices of 3D curve";
  ot->idname = OP_TILT;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = tilt_poll;
  ot->poll_property = transform_poll_property;

  RNA_def_float_rotation(
      ot->srna, "value", 0, nullptr, -FLT_MAX, FLT_MAX, "Angle", "", -M_PI * 2, M_PI * 2);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot, P_PROPORTIONAL | P_MIRROR | P_SNAP);
}

static void TRANSFORM_OT_bend(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Bend";
  ot->description = "Bend selected items between the 3D cursor and the mouse";
  ot->idname = OP_BEND;
  /* Depend on cursor location because the cursor location is used to define the region to bend. */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING | OPTYPE_DEPENDS_ON_CURSOR;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  // ot->exec = transform_exec; /* Unsupported. */
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_region_view3d_active;
  ot->poll_property = transform_poll_property;

  RNA_def_float_rotation(
      ot->srna, "value", 1, nullptr, -FLT_MAX, FLT_MAX, "Angle", "", -M_PI * 2, M_PI * 2);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot, P_PROPORTIONAL | P_MIRROR | P_SNAP | P_GPENCIL_EDIT | P_CENTER);
}

static bool transform_shear_poll(bContext *C)
{
  if (!ED_operator_screenactive(C)) {
    return false;
  }

  ScrArea *area = CTX_wm_area(C);
  return area && !ELEM(area->spacetype, SPACE_ACTION);
}

static void TRANSFORM_OT_shear(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Shear";
  ot->description = "Shear selected items along the given axis";
  ot->idname = OP_SHEAR;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = transform_shear_poll;
  ot->poll_property = transform_poll_property;

  RNA_def_float_rotation(
      ot->srna, "angle", 0, nullptr, -FLT_MAX, FLT_MAX, "Angle", "", -M_PI * 2, M_PI * 2);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot,
                      P_ORIENT_AXIS | P_ORIENT_AXIS_ORTHO | P_ORIENT_MATRIX | P_PROPORTIONAL |
                          P_MIRROR | P_SNAP | P_GPENCIL_EDIT);
}

static void TRANSFORM_OT_push_pull(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Push/Pull";
  ot->description = "Push/Pull selected items";
  ot->idname = OP_PUSH_PULL;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_screenactive;
  ot->poll_property = transform_poll_property;

  RNA_def_float(ot->srna, "value", 0, -FLT_MAX, FLT_MAX, "Distance", "", -FLT_MAX, FLT_MAX);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot, P_PROPORTIONAL | P_MIRROR | P_SNAP | P_CENTER);
}

static void TRANSFORM_OT_shrink_fatten(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Shrink/Fatten";
  ot->description = "Shrink/fatten selected vertices along normals";
  ot->idname = OP_SHRINK_FATTEN;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_editmesh;
  ot->poll_property = transform_poll_property;

  RNA_def_float_distance(ot->srna, "value", 0, -FLT_MAX, FLT_MAX, "Offset", "", -FLT_MAX, FLT_MAX);

  RNA_def_boolean(ot->srna,
                  "use_even_offset",
                  false,
                  "Offset Even",
                  "Scale the offset to give more even thickness");

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot, P_PROPORTIONAL | P_MIRROR | P_SNAP);
}

static void TRANSFORM_OT_tosphere(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "To Sphere";
  ot->description = "Move selected items outward in a spherical shape around geometric center";
  ot->idname = OP_TOSPHERE;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_screenactive;
  ot->poll_property = transform_poll_property;

  RNA_def_float_factor(ot->srna, "value", 0, 0, 1, "Factor", "", 0, 1);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot, P_PROPORTIONAL | P_MIRROR | P_SNAP | P_GPENCIL_EDIT | P_CENTER);
}

static void TRANSFORM_OT_mirror(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Mirror";
  ot->description = "Mirror selected items around one or more axes";
  ot->idname = OP_MIRROR;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_active_screen_and_scene;
  ot->poll_property = transform_poll_property;

  properties_register(ot, P_ORIENT_MATRIX | P_CONSTRAINT | P_GPENCIL_EDIT | P_CENTER);
}

static void TRANSFORM_OT_bbone_resize(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Scale B-Bone";
  ot->description = "Scale selected bendy bones display size";
  ot->idname = OP_BONE_SIZE;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_object_active_only_from_view_layer;
  ot->poll_property = transform_poll_property;

  RNA_def_float_translation(
      ot->srna, "value", 3, VecOne, -FLT_MAX, FLT_MAX, "Display Size", "", -FLT_MAX, FLT_MAX);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot, P_ORIENT_MATRIX | P_CONSTRAINT | P_MIRROR);
}

static void TRANSFORM_OT_edge_slide(wmOperatorType *ot)
{
  PropertyRNA *prop;

  /* Identifiers. */
  ot->name = "Edge Slide";
  ot->description = "Slide an edge loop along a mesh";
  ot->idname = OP_EDGE_SLIDE;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_editmesh;
  ot->poll_property = transform_poll_property;

  RNA_def_float_factor(ot->srna, "value", 0, -10.0f, 10.0f, "Factor", "", -1.0f, 1.0f);

  prop = RNA_def_boolean(ot->srna, "axismeld_slide_drag", false, "Slide Tool Drag", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_int(ot->srna, "axismeld_slide_side", -1, -1, 3, "Slide Reference", "", -1, 3);
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);

  prop = RNA_def_boolean(ot->srna, "single_side", false, "Single Side", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  RNA_def_boolean(ot->srna,
                  "use_even",
                  false,
                  "Even",
                  "Make the edge loop match the shape of the adjacent edge loop");

  WM_operatortype_props_advanced_begin(ot);

  RNA_def_boolean(ot->srna,
                  "flipped",
                  false,
                  "Flipped",
                  "When Even mode is active, flips between the two adjacent edge loops");
  RNA_def_boolean(ot->srna, "use_clamp", true, "Clamp", "Clamp within the edge extents");

  properties_register(ot, P_MIRROR | P_GEO_SNAP | P_CORRECT_UV);
}

static void TRANSFORM_OT_vert_slide(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Vertex Slide";
  ot->description = "Slide a vertex along a mesh";
  ot->idname = OP_VERT_SLIDE;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING | OPTYPE_DEPENDS_ON_CURSOR;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_editmesh;
  ot->poll_property = transform_poll_property;

  PropertyRNA *prop;
  RNA_def_float_factor(ot->srna, "value", 0, -10.0f, 10.0f, "Factor", "", -1.0f, 1.0f);
  RNA_def_boolean(ot->srna,
                  "use_even",
                  false,
                  "Even",
                  "Make the edge loop match the shape of the adjacent edge loop");

  WM_operatortype_props_advanced_begin(ot);

  RNA_def_boolean(ot->srna,
                  "flipped",
                  false,
                  "Flipped",
                  "When Even mode is active, flips between the two adjacent edge loops");
  RNA_def_boolean(ot->srna, "use_clamp", true, "Clamp", "Clamp within the edge extents");
  /* The direction is only needed to support "redo", see: #147956. */
  prop = RNA_def_float_vector(ot->srna,
                              "direction",
                              3,
                              nullptr,
                              -FLT_MAX,
                              FLT_MAX,
                              "Slide Direction",
                              "World-space direction",
                              -FLT_MAX,
                              FLT_MAX);
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);

  properties_register(ot, P_MIRROR | P_GEO_SNAP | P_CORRECT_UV);
}

static void axismeld_crease_properties(wmOperatorType *ot)
{
  static const EnumPropertyItem modes[] = {
      {int(AxisMeldCreaseMode::Native), "NATIVE", 0, "Native", "Use the native crease gesture"},
      {int(AxisMeldCreaseMode::Absolute), "ABSOLUTE", 0, "Absolute", "Set one crease weight"},
      {int(AxisMeldCreaseMode::Relative), "RELATIVE", 0, "Relative", "Offset each crease weight"},
      {0, nullptr, 0, nullptr, nullptr},
  };
  PropertyRNA *prop = RNA_def_enum(
      ot->srna, "axismeld_crease_mode", modes, int(AxisMeldCreaseMode::Native), "Crease Mode", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna,
                         "axismeld_extend_selection",
                         false,
                         "Extend Selection",
                         "Include connected visible creased edges without changing selection");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

static void TRANSFORM_OT_edge_crease(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Edge Crease";
  ot->description = "Change the crease of edges";
  ot->idname = OP_EDGE_CREASE;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_editmesh;
  ot->poll_property = transform_poll_property;

  RNA_def_float_factor(ot->srna, "value", 0, -1.0f, 1.0f, "Factor", "", -1.0f, 1.0f);

  axismeld_crease_properties(ot);
  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot, P_SNAP);
}

static void TRANSFORM_OT_vert_crease(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Vertex Crease";
  ot->description = "Change the crease of vertices";
  ot->idname = OP_VERT_CREASE;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_editmesh;
  ot->poll_property = transform_poll_property;

  RNA_def_float_factor(ot->srna, "value", 0, -1.0f, 1.0f, "Factor", "", -1.0f, 1.0f);

  axismeld_crease_properties(ot);
  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot, P_SNAP);
}

static void TRANSFORM_OT_edge_bevelweight(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Edge Bevel Weight";
  ot->description = "Change the bevel weight of edges";
  ot->idname = OP_EDGE_BWEIGHT;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_editmesh;

  RNA_def_float_factor(ot->srna, "value", 0, -1.0f, 1.0f, "Factor", "", -1.0f, 1.0f);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot, P_SNAP);
}

static bool seq_slide_poll_property(const bContext * /*C*/,
                                    wmOperator *op,
                                    const PropertyRNA *prop)
{
  const char *prop_id = RNA_property_identifier(prop);
  if (STR_ELEM(prop_id, "all_channels", "markers", "insert")) {
    return RNA_enum_get(op->ptr, "overlap_mode") == SEQ_OVERLAP_RIPPLE;
  }
  return true;
}

static void TRANSFORM_OT_seq_slide(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Sequence Slide";
  ot->description = "Slide a sequence strip in time";
  ot->idname = OP_SEQ_SLIDE;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_sequencer_active;
  ot->poll_property = seq_slide_poll_property;

  /* Properties. */
  PropertyRNA *prop;

  prop = RNA_def_float_vector(
      ot->srna, "value", 2, nullptr, -FLT_MAX, FLT_MAX, "Offset", "", -FLT_MAX, FLT_MAX);
  RNA_def_property_ui_range(prop, -FLT_MAX, FLT_MAX, 100, 0);

  prop = RNA_def_boolean(ot->srna,
                         "use_restore_handle_selection",
                         false,
                         "Restore Handle Selection",
                         "Restore handle selection after tweaking");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);

  prop = RNA_def_enum(ot->srna,
                      "overlap_mode",
                      rna_enum_strip_overlap_mode_items,
                      SEQ_OVERLAP_SHUFFLE,
                      "Overlap Mode",
                      "How to resolve overlap after transformation");
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);

  vse::operator_properties_ripple(
      ot, SEQ_RIPPLE_ALL_CHANNELS | SEQ_RIPPLE_MARKERS | SEQ_RIPPLE_INSERT);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot, P_OPTIONS | P_SNAP | P_VIEW2D_EDGE_PAN);
}

static void TRANSFORM_OT_rotate_normal(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Rotate Normals";
  ot->description = "Rotate custom normal of selected items";
  ot->idname = OP_NORMAL_ROTATION;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_editmesh;
  ot->poll_property = transform_poll_property;

  RNA_def_float_rotation(
      ot->srna, "value", 0, nullptr, -FLT_MAX, FLT_MAX, "Angle", "", -M_PI * 2, M_PI * 2);

  properties_register(ot, P_ORIENT_AXIS | P_ORIENT_MATRIX | P_CONSTRAINT | P_MIRROR);
}

static void TRANSFORM_OT_transform(wmOperatorType *ot)
{
  PropertyRNA *prop;

  /* Identifiers. */
  ot->name = "Transform";
  ot->description = "Transform selected items by mode type";
  ot->idname = "TRANSFORM_OT_transform";
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* API callbacks. */
  ot->invoke = transform_invoke;
  ot->exec = transform_exec;
  ot->modal = transform_modal;
  ot->cancel = transform_cancel;
  ot->poll = ED_operator_active_screen_and_scene;
  ot->poll_property = transform_poll_property;

  prop = RNA_def_enum(
      ot->srna, "mode", rna_enum_transform_mode_type_items, TFM_TRANSLATION, "Mode", "");
  RNA_def_property_flag(prop, PROP_HIDDEN);

  RNA_def_float_vector(
      ot->srna, "value", 4, nullptr, -FLT_MAX, FLT_MAX, "Values", "", -FLT_MAX, FLT_MAX);

  WM_operatortype_props_advanced_begin(ot);

  properties_register(ot,
                      P_ORIENT_AXIS | P_ORIENT_MATRIX | P_CONSTRAINT | P_PROPORTIONAL | P_MIRROR |
                          P_ALIGN_SNAP | P_GPENCIL_EDIT | P_CENTER | P_POST_TRANSFORM | P_OPTIONS);
}

/* Private execution step after the confirmed static mesh and dependency checks. */
static wmOperatorStatus bake_pivot_axis_exec(bContext *C, wmOperator *op)
{
  const int owner = RNA_int_get(op->ptr, "axismeld_pivot_owner");
  const bToolRef *tool = WM_toolsystem_ref_from_context(C);
  if (owner <= 0 || !tool || op->opm || op->customdata ||
      (op->flag & (OP_IS_REPEAT | OP_IS_REPEAT_LAST)))
  {
    return OPERATOR_CANCELLED;
  }
  const int slot = STREQ(tool->idname, "builtin.move")     ? SCE_ORIENT_TRANSLATE :
                   STREQ(tool->idname, "builtin.rotate")   ? SCE_ORIENT_ROTATE :
                   STREQ(tool->idname, "builtin.scale")    ? SCE_ORIENT_SCALE :
                                                             -1;
  Scene *scene = CTX_data_scene(C);
  if (!scene || slot < 0) {
    return OPERATOR_CANCELLED;
  }
  const int index = BKE_scene_orientation_get_index(scene, slot) - V3D_ORIENT_CUSTOM;
  const TransformOrientation *axis = index >= 0 ?
                                         BKE_scene_transform_orientation_find(scene, index) :
                                         nullptr;
  if (!axis || !is_orthonormal_m3(axis->mat) || !(determinant_m3_array(axis->mat) > 0.0f)) {
    return OPERATOR_CANCELLED;
  }
  WM_operator_properties_clear(op->ptr);
  RNA_int_set(op->ptr, "axismeld_pivot_owner", owner);
  RNA_enum_set(op->ptr, "mode", TFM_ALIGN);
  RNA_float_set_array(op->ptr, "orient_matrix", &axis->mat[0][0]);
  RNA_boolean_set(op->ptr, "snap", false);
  RNA_boolean_set(op->ptr, "use_proportional_edit", false);
  RNA_boolean_set(op->ptr, "mirror", false);
  if (!transformops_data(C, op, nullptr)) {
    G.moving = 0;
    return OPERATOR_CANCELLED;
  }
  const auto *t = static_cast<const TransInfo *>(op->customdata);
  if (t->mode != TFM_ALIGN || !(t->options & CTX_OBMODE_XFORM_OBDATA) ||
      t->data_type != &TransConvertType_Object || t->data_container_len != 1 ||
      t->data_container[0].data_len != 1 ||
      t->data_container[0].data[0].extra != CTX_data_active_object(C) ||
      !equals_m3m3(t->spacemtx, axis->mat))
  {
    transform_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  return transform_exec(C, op);
}

static void TRANSFORM_OT_axismeld_bake_pivot_axis(wmOperatorType *ot)
{
  TRANSFORM_OT_transform(ot);
  ot->name = "Bake Custom Pivot Orientation";
  ot->idname = "TRANSFORM_OT_axismeld_bake_pivot_axis";
  ot->description = "Align only the origin axes to the current custom tool orientation";
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;
  ot->invoke = nullptr;
  ot->modal = nullptr;
  ot->cancel = nullptr;
  ot->exec = bake_pivot_axis_exec;
  ot->poll = ED_operator_region_view3d_active;
  PropertyRNA *owner = RNA_def_int(
      ot->srna, "axismeld_pivot_owner", 0, 0, INT_MAX, "Pivot Owner", "", 0, INT_MAX);
  RNA_def_property_flag(owner, PROP_HIDDEN | PROP_SKIP_SAVE);
}

static wmOperatorStatus surface_slide_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  const bool temporary_edge = event && event->modifier == (KM_CTRL | KM_SHIFT);
  if (!event || (event->modifier && !temporary_edge) || event->keymodifier || op->opm ||
      (op->flag & (OP_IS_REPEAT | OP_IS_REPEAT_LAST)))
  {
    return OPERATOR_PASS_THROUGH;
  }
  const bool handle = event->type == LEFTMOUSE && event->val == KM_PRESS_DRAG &&
                      event->prev_press_type == LEFTMOUSE && !event->prev_press_keymodifier &&
                      event->prev_press_modifier == event->modifier;
  if (!handle && !(event->type == MIDDLEMOUSE && event->val == KM_PRESS)) {
    return OPERATOR_PASS_THROUGH;
  }
  int mode = axismeld_slide_mode(C, temporary_edge);
  if (mode < 0) {
    return OPERATOR_PASS_THROUGH;
  }
  bool constraint[3] = {};
  bool trackball = false;
  if (handle) {
    if (!axismeld_gizmo_slide_constraint(C, constraint, trackball)) {
      return OPERATOR_PASS_THROUGH;
    }
    if (trackball) {
      mode = TFM_TRACKBALL;
    }
  }
  else {
    const int axis = axismeld_gizmo_selected_axis(C);
    if (axis >= 0 && axis < 3) {
      constraint[axis] = true;
    }
    else if (mode == TFM_TRANSLATION &&
             (temporary_edge ||
              !(CTX_wm_view3d(C)->runtime.flag & V3D_RUNTIME_AXIS_MOVE_SURFACE_SLIDE)))
    {
      return OPERATOR_PASS_THROUGH;
    }
  }
  AxisMeldSlideSurface *surface = axismeld_surface_begin(C, op, temporary_edge, mode);
  if (!surface) {
    if (temporary_edge && !handle) {
      return OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH;
    }
    if (BKE_reports_contain(op->reports, RPT_WARNING)) {
      return OPERATOR_CANCELLED;
    }
    BKE_report(op->reports,
               RPT_WARNING,
               BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ?
                   "请在单个连通、完整可见的静态网格上选择点或边，关闭镜像、软选择和自动合并" :
                   "Select vertices or edges on one fully visible static shell. Disable symmetry, proportional editing and auto merge");
    return OPERATOR_CANCELLED;
  }
  WM_operator_properties_clear(op->ptr);
  RNA_enum_set(op->ptr, "mode", mode);
  if (ELEM(true, UNPACK3(constraint))) {
    const int slot = mode == TFM_TRANSLATION ? SCE_ORIENT_TRANSLATE :
                     mode == TFM_ROTATION    ? SCE_ORIENT_ROTATE :
                                               SCE_ORIENT_SCALE;
    const TransformOrientationSlot *orient = BKE_scene_orientation_slot_get(CTX_data_scene(C), slot);
    RNA_enum_set(op->ptr, "orient_type", BKE_scene_orientation_slot_get_index(orient));
    RNA_boolean_set_array(op->ptr, "constraint_axis", constraint);
  }
  RNA_boolean_set(op->ptr, "release_confirm", true);
  RNA_boolean_set(op->ptr, "snap", false);
  RNA_boolean_set(op->ptr, "use_proportional_edit", false);
  RNA_boolean_set(op->ptr, "use_automerge_and_split", false);
  RNA_boolean_set(op->ptr, "mirror", false);
  /* Ctrl+Shift selects this gesture. Do not initialize precision or inverted snapping. */
  wmEvent start_event = *event;
  start_event.modifier = wmEventModifierFlag(0);
  start_event.prev_press_modifier = wmEventModifierFlag(0);
  /* Reject before installing a modal handler. transform_invoke reuses initialized data. */
  if (!transformops_data(C, op, &start_event)) {
    G.moving = 0;
    return OPERATOR_CANCELLED;
  }
  auto *t = static_cast<TransInfo *>(op->customdata);
  t->options |= CTX_NO_PET;
  if (t->data_type != &TransConvertType_Mesh || t->data_container_len != 1 ||
      t->mode != mode || t->axismeld_snap.has_live())
  {
    transform_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  if (handle && !temporary_edge && !axismeld_gizmo_select_axis(C)) {
    axismeld_gizmo_clear_axis(C);
  }
  t->axismeld_snap.surface = surface;
  return transform_invoke(C, op, &start_event);
}

bool axismeld_slide_blocks_modal_action(const wmOperator *op, const int action)
{
  return STREQ(op->idname, "TRANSFORM_OT_axismeld_move_surface_slide") &&
         (ELEM(action,
               TFM_MODAL_TRANSLATE,
               TFM_MODAL_ROTATE,
               TFM_MODAL_RESIZE,
               TFM_MODAL_TRACKBALL,
               TFM_MODAL_VERT_EDGE_SLIDE,
               TFM_MODAL_ROTATE_NORMALS,
               TFM_MODAL_EDIT_SNAP_SOURCE_ON) ||
          ELEM(action,
               TFM_MODAL_AXIS_X,
               TFM_MODAL_AXIS_Y,
               TFM_MODAL_AXIS_Z,
               TFM_MODAL_PLANE_X,
               TFM_MODAL_PLANE_Y,
               TFM_MODAL_PLANE_Z,
               TFM_MODAL_AUTOCONSTRAINT,
               TFM_MODAL_AUTOCONSTRAINTPLANE));
}

static wmOperatorStatus surface_slide_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  if (event->type == WINDEACTIVATE) {
    transform_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  if (event->type == EVT_MODAL_MAP && axismeld_slide_blocks_modal_action(op, event->val)) {
    /* Keep the physical snap key, but never arm an axis or plane tap on a surface. */
    if (event->prev_type == EVT_XKEY &&
        ((event->val == TFM_MODAL_AXIS_X && !event->modifier) ||
         (event->val == TFM_MODAL_PLANE_X && event->modifier == KM_SHIFT)))
    {
      wmEvent snap = *event;
      snap.type = EVT_XKEY;
      snap.val = event->prev_val;
      return transform_modal(C, op, &snap);
    }
    /* A middle-button release can both match auto-constraint and finish the slide. */
    const auto &t = *static_cast<const TransInfo *>(op->customdata);
    if (!(ELEM(event->val, TFM_MODAL_AUTOCONSTRAINT, TFM_MODAL_AUTOCONSTRAINTPLANE) &&
          event->prev_val == KM_RELEASE && event->prev_type == t.launch_event &&
          (t.flag & T_RELEASE_CONFIRM)))
    {
      return OPERATOR_RUNNING_MODAL;
    }
  }
  return transform_modal(C, op, event);
}

static void TRANSFORM_OT_axismeld_move_surface_slide(wmOperatorType *ot)
{
  TRANSFORM_OT_transform(ot);
  ot->name = "Constrained Component Transform";
  ot->idname = "TRANSFORM_OT_axismeld_move_surface_slide";
  ot->description = "Constrain selected mesh components to their original surface or edges";
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO | OPTYPE_BLOCKING;
  ot->exec = nullptr;
  ot->invoke = surface_slide_invoke;
  ot->modal = surface_slide_modal;
  ot->poll = ED_operator_editmesh;
}

static bool axismeld_shift_drag_poll(bContext *C)
{
  const wmWindowManager *wm = CTX_wm_manager(C);
  if (!wm || G.moving || !CTX_wm_window(C) || !screen_maya_layout(CTX_wm_window(C))) {
    return false;
  }
  const auto mode = CTX_data_mode_enum(C);
  return ((mode == CTX_MODE_OBJECT && wm->runtime->axismeld_shift_duplicate) ||
          (mode == CTX_MODE_EDIT_MESH && wm->runtime->axismeld_shift_extrude)) &&
         axismeld_gizmo_shift_axes(C) != 0;
}

static wmOperatorStatus axismeld_shift_drag_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  if (!event || event->type != LEFTMOUSE || event->val != KM_PRESS_DRAG ||
      event->prev_press_type != LEFTMOUSE || event->prev_press_modifier != KM_SHIFT ||
      event->modifier != KM_SHIFT || event->prev_press_keymodifier ||
      (op->flag & (OP_IS_REPEAT | OP_IS_REPEAT_LAST)))
  {
    return OPERATOR_PASS_THROUGH;
  }
  const int axes = axismeld_gizmo_shift_axes(C);
  if (axes == 0) {
    return OPERATOR_PASS_THROUGH;
  }
  const bToolRef *tool = CTX_wm_area(C)->runtime.tool;
  if (!tool || !STR_ELEM(tool->idname, "builtin.move", "builtin.rotate", "builtin.scale")) {
    return OPERATOR_PASS_THROUGH;
  }
  const int slot = STREQ(tool->idname, "builtin.move") ? SCE_ORIENT_TRANSLATE :
                   STREQ(tool->idname, "builtin.rotate") ? SCE_ORIENT_ROTATE : SCE_ORIENT_SCALE;
  const int mode = slot == SCE_ORIENT_TRANSLATE ? TFM_TRANSLATION :
                   slot == SCE_ORIENT_ROTATE ? TFM_ROTATION : TFM_RESIZE;
  /* Never update the gizmo's shared properties or inherit a previous modal's values. */
  WM_operator_properties_clear(op->ptr);
  RNA_enum_set(op->ptr, "mode", mode);
  Scene *scene = CTX_data_scene(C);
  const TransformOrientationSlot *orientation = BKE_scene_orientation_slot_get(scene, slot);
  /* Center handles move freely or scale uniformly. Only the outer dial is view-aligned. */
  RNA_enum_set(op->ptr,
               "orient_type",
               axes == 8 ? int(V3D_ORIENT_VIEW) : BKE_scene_orientation_slot_get_index(orientation));
  if (!ELEM(axes, 7, 8)) {
    const bool constraint[3] = {bool(axes & 1), bool(axes & 2), bool(axes & 4)};
    RNA_boolean_set_array(op->ptr, "constraint_axis", constraint);
  }
  RNA_boolean_set(op->ptr, "release_confirm", true);
  RNA_boolean_set(op->ptr, "use_proportional_edit", false);
  EDBMShiftExtrude *extrude = nullptr;
  if (CTX_data_mode_enum(C) == CTX_MODE_EDIT_MESH) {
    const wmOperatorStatus status = EDBM_axismeld_shift_extrude_begin(C, op, &extrude);
    if (status != OPERATOR_FINISHED) {
      return status;
    }
    RNA_boolean_set(op->ptr, "use_automerge_and_split", false);
    RNA_boolean_set(op->ptr, "mirror", false);
  }
  else if (!object::axismeld_shift_duplicate_begin(C, op)) {
    BKE_report(op->reports,
               RPT_WARNING,
               BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ?
                   "Shift 拖动复制需要独立的可编辑静态网格，请关闭自动关键帧或使用 Ctrl+D" :
                   "Shift Duplicate requires independent editable static meshes with Auto Key off");
    return OPERATOR_CANCELLED;
  }
  const wmOperatorStatus result = transform_invoke(C, op, event);
  if (result & OPERATOR_RUNNING_MODAL) {
    TransInfo *t = static_cast<TransInfo *>(op->customdata);
    t->options |= CTX_NO_PET;
    t->axismeld_shift_extrude = extrude;
  }
  return result;
}

static wmOperatorStatus axismeld_shift_drag_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  if (event->type == WINDEACTIVATE) {
    transform_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  return transform_modal(C, op, event);
}

static void TRANSFORM_OT_axismeld_shift_drag(wmOperatorType *ot)
{
  /* Reuse the generic transform's RNA and cancel callback, but never repeat this gesture. */
  TRANSFORM_OT_transform(ot);
  ot->name = "Shift Duplicate or Extrude";
  ot->idname = "TRANSFORM_OT_axismeld_shift_drag";
  ot->description = "Duplicate selected static meshes or extrude faces and boundary edges with a transform handle";
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO | OPTYPE_BLOCKING;
  ot->exec = nullptr;
  ot->invoke = axismeld_shift_drag_invoke;
  ot->modal = axismeld_shift_drag_modal;
  ot->poll = axismeld_shift_drag_poll;
}

static wmOperatorStatus transform_from_gizmo_invoke(bContext *C,
                                                    wmOperator * /*op*/,
                                                    const wmEvent *event)
{
  bToolRef *tref = WM_toolsystem_ref_from_context(C);
  if (tref) {
    ARegion *region = CTX_wm_region(C);
    wmGizmoMap *gzmap = region->runtime->gizmo_map;
    wmGizmoGroup *gzgroup = gzmap ? WM_gizmomap_group_find(gzmap, "VIEW3D_GGT_xform_gizmo") :
                                    nullptr;
    if (gzgroup != nullptr) {
      PointerRNA gzg_ptr;
      WM_toolsystem_ref_properties_ensure_from_gizmo_group(tref, gzgroup->type, &gzg_ptr);
      const int drag_action = RNA_enum_get(&gzg_ptr, "drag_action");
      const char *op_id = nullptr;
      switch (drag_action) {
        case V3D_GIZMO_SHOW_OBJECT_TRANSLATE:
          op_id = "TRANSFORM_OT_translate";
          break;
        case V3D_GIZMO_SHOW_OBJECT_ROTATE:
          op_id = "TRANSFORM_OT_rotate";
          break;
        case V3D_GIZMO_SHOW_OBJECT_SCALE:
          op_id = "TRANSFORM_OT_resize";
          break;
        default:
          break;
      }
      if (op_id) {
        wmOperatorType *ot = WM_operatortype_find(op_id, true);
        PointerRNA op_ptr = WM_operator_properties_create_ptr(ot);
        RNA_boolean_set(&op_ptr, "release_confirm", true);
        WM_operator_name_call_ptr(C, ot, wm::OpCallContext::InvokeDefault, &op_ptr, event);
        WM_operator_properties_free(&op_ptr);
        return OPERATOR_FINISHED;
      }
    }
  }
  return OPERATOR_PASS_THROUGH;
}

/* Use with 'TRANSFORM_GGT_gizmo'. */
static void TRANSFORM_OT_from_gizmo(wmOperatorType *ot)
{
  /* Identifiers. */
  ot->name = "Transform from Gizmo";
  ot->description = "Transform selected items by mode type";
  ot->idname = "TRANSFORM_OT_from_gizmo";
  ot->flag = 0;

  /* API callbacks. */
  ot->poll = ED_operator_regionactive;
  ot->invoke = transform_from_gizmo_invoke;
}

void transform_operatortypes()
{
  TransformModeItem *tmode;

  for (tmode = transform_modes; tmode->idname; tmode++) {
    WM_operatortype_append(tmode->opfunc);
  }

  WM_operatortype_append(TRANSFORM_OT_transform);

  WM_operatortype_append(TRANSFORM_OT_select_orientation);
  WM_operatortype_append(TRANSFORM_OT_create_orientation);
  WM_operatortype_append(TRANSFORM_OT_axismeld_create_orientation);
  WM_operatortype_append(TRANSFORM_OT_delete_orientation);

  WM_operatortype_append(TRANSFORM_OT_from_gizmo);
  WM_operatortype_append(TRANSFORM_OT_axismeld_shift_drag);
  WM_operatortype_append(TRANSFORM_OT_axismeld_bake_pivot_axis);
  WM_operatortype_append(TRANSFORM_OT_axismeld_reset_pivot);
  WM_operatortype_append(TRANSFORM_OT_axismeld_move_surface_slide);
  axismeld_transform_operatortypes();
}

void keymap_transform(wmKeyConfig *keyconf)
{
  wmKeyMap *modalmap = transform_modal_keymap(keyconf);

  TransformModeItem *tmode;

  for (tmode = transform_modes; tmode->idname; tmode++) {
    WM_modalkeymap_assign(modalmap, tmode->idname);
  }
  WM_modalkeymap_assign(modalmap, "TRANSFORM_OT_transform");
  WM_modalkeymap_assign(modalmap, "TRANSFORM_OT_axismeld_shift_drag");
  WM_modalkeymap_assign(modalmap, "TRANSFORM_OT_axismeld_move_surface_slide");
}

}  // namespace ed::transform
}  // namespace blender
