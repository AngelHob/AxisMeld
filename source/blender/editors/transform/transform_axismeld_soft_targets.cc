/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edtransform
 */

#include "transform_axismeld_soft_targets.hh"

#include "DNA_layer_types.h"
#include "DNA_mesh_types.h"
#include "DNA_modifier_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_userdef_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"

#include "BLI_listbase_iterator.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_set.hh"
#include "BLI_string.hh"
#include "BLI_utildefines.hh"

#include "BKE_attribute.hh"
#include "BKE_collection.hh"
#include "BKE_context.hh"
#include "BKE_global.hh"
#include "BKE_idprop.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_main.hh"
#include "BKE_mesh.hh"
#include "BKE_modifier.hh"
#include "BKE_object.hh"
#include "BKE_undo_system.hh"
#include "BKE_wm_runtime.hh"

#include "DEG_depsgraph.hh"
#include "DEG_depsgraph_query.hh"

#include "ED_axismeld_isolate.hh"
#include "ED_undo.hh"
#include "ED_view3d.hh"

namespace blender::ed::transform {

bool axismeld_global_undo_ready(const bContext *C)
{
  if (!C || G.background || !(U.uiflag & USER_GLOBALUNDO) || U.undosteps <= 0 ||
      !BKE_UNDOSYS_TYPE_MEMFILE || CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH ||
      !CTX_data_edit_object(C) || CTX_data_main(C) != G_MAIN)
  {
    return false;
  }
  wmWindowManager *wm = CTX_wm_manager(C);
  if (!wm || !wm->runtime || wm->op_undo_depth > 1 || ED_undo_history_is_blocked(wm)) {
    return false;
  }
  const UndoStack *stack = wm->runtime->undo_stack;
  if (!stack || !stack->step_active || stack->step_active->skip || stack->step_init ||
      stack->group_level != 0)
  {
    return false;
  }

  /* Match undo_encode_hints_from_context, not ED_undo_is_memfile_compatible: the latter
   * tests standalone memfile undo, which isn't the edit-mesh + pre-memfile path. */
  const UndoType *type = BKE_undosys_type_from_context(const_cast<bContext *>(C));
  if (!type || !STREQ(type->identifier, "EDIT_MESH") ||
      !(type->flags & UNDOTYPE_FLAG_ENCODE_PRE_MEMFILE_SUPPORTED))
  {
    return false;
  }
  /* A memfile only in the redo tail won't survive the next push. The last loaded memfile
   * pointer may also be unset on a freshly initialized stack. */
  for (const UndoStep *step = stack->step_active; step; step = step->prev) {
    if (step->type == BKE_UNDOSYS_TYPE_MEMFILE) {
      return true;
    }
  }
  return false;
}

Vector<Object *> axismeld_soft_targets(const bContext *C, const View3D *view)
{
  Vector<Object *> targets;
  if (!C || !view || view != CTX_wm_view3d(C) || !CTX_wm_region_view3d(C) ||
      CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH || mesh::isolate::active_session(view))
  {
    return targets;
  }
  Main *bmain = CTX_data_main(C);
  Scene *scene = CTX_data_scene(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  const wmWindowManager *wm = CTX_wm_manager(C);
  if (!bmain || !scene || !layer || !wm || !wm->runtime || scene->id.lib ||
      ID_IS_OVERRIDE_LIBRARY(scene) || !BKE_id_is_editable(bmain, &scene->id))
  {
    return targets;
  }
  const Depsgraph *graph = CTX_data_depsgraph_pointer(C);
  if (!graph || !DEG_is_active(graph) || DEG_get_mode(graph) != DAG_EVAL_VIEWPORT ||
      DEG_get_bmain(graph) != bmain || DEG_get_input_scene(graph) != scene ||
      DEG_get_input_view_layer(graph) != layer)
  {
    return targets;
  }
  BKE_view_layer_synced_ensure(*bmain, scene, layer);
  const Object *edit = CTX_data_edit_object(C);
  if (!edit || edit != BKE_view_layer_active_object_get(layer) || edit->type != OB_MESH) {
    return targets;
  }

  /* A registered drawing reference is read-only. Don't guess if its cached base expired. */
  const Object *reference = nullptr;
  bContext *context = const_cast<bContext *>(C);
  if (ED_view3d_axismeld_quad_reference_active(context)) {
    reference = ED_view3d_axismeld_quad_reference(context, false);
    if (!reference) {
      return targets;
    }
  }

  /* The normal camera pick filter is object-mode only. Protect the same external objects
   * here while the source mesh is in edit mode. */
  const auto *camera_rules = wm->runtime->axismeld_camera_visibility.lookup_ptr(
      scene->id.session_uid);
  if (!view->camera || view->camera->type != OB_CAMERA ||
      CTX_wm_region_view3d(C)->persp != RV3D_CAMOB)
  {
    camera_rules = nullptr;
  }
  const bool bounds = ED_view3d_axismeld_bounds_active(view, graph);

  const auto writable = [&](const ID &id) {
    return !id.lib && !ID_IS_OVERRIDE_LIBRARY(&id) && id.us == 1 &&
           !(id.tag & (ID_TAG_NO_MAIN | ID_TAG_TEMP_MAIN | ID_TAG_RUNTIME | ID_TAG_MISSING |
                       ID_TAG_COPIED_ON_EVAL)) &&
           BKE_id_is_editable(bmain, &id);
  };
  const auto unchanged_cage = [](const Object &object) {
    /* Include implicit deformations from armature, curve and lattice parenting. Same
     * topology alone doesn't promise that the displayed and editable positions agree. */
    VirtualModifierData virtual_data;
    for (const ModifierData *md = BKE_modifiers_get_virtual_modifierlist(&object, &virtual_data);
         md;
         md = md->next)
    {
      if ((md->mode & eModifierMode_Realtime) &&
          !ELEM(md->type,
                eModifierType_NormalEdit,
                eModifierType_WeightedNormal,
                eModifierType_UVProject,
                eModifierType_UVWarp))
      {
        return false;
      }
    }
    return true;
  };
  const auto invertible = [](const float4x4 &matrix) {
    float inverse[4][4];
    for (int i = 0; i < 4; i++) {
      if (!is_finite_v4(matrix[i])) {
        return false;
      }
    }
    if (!invert_m4_m4(inverse, matrix.ptr())) {
      return false;
    }
    for (const auto &column : inverse) {
      if (!is_finite_v4(column)) {
        return false;
      }
    }
    return true;
  };

  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    Object *ob = base.object;
    if (ob == edit || ob == reference || ob->type != OB_MESH || !ob->data ||
        ob->mode != OB_MODE_OBJECT || ob->dt == OB_BOUNDBOX ||
        (ob->visibility_flag & (OB_HIDE_VIEWPORT | OB_HIDE_SELECT)) ||
        !BASE_SELECTABLE(view, &base) || !writable(ob->id) || ob->rigidbody_object ||
        ob->rigidbody_constraint || !ob->particlesystem.is_empty() || (ob->transflag & OB_DUPLI) ||
        IDP_GetPropertyFromGroup_null(ob->id.properties, "_axismeld_m3_template") ||
        (camera_rules && camera_rules->hides(ob->id.session_uid, view->camera->id.session_uid)))
    {
      continue;
    }
    const Mesh *data = id_cast<const Mesh *>(ob->data);
    if (!writable(data->id) || data->key || data->adt || data->verts_num <= 0 ||
        BKE_object_data_is_in_editmode(ob, &data->id) || !unchanged_cage(*ob))
    {
      continue;
    }

    const Object *evaluated = DEG_get_evaluated(graph, ob);
    if (!evaluated || evaluated == ob || !DEG_is_evaluated(evaluated) ||
        evaluated->type != OB_MESH || !DEG_object_transform_is_evaluated(*evaluated) ||
        !DEG_object_geometry_is_evaluated(*evaluated) ||
        !BKE_object_is_visible_in_viewport(view, evaluated) ||
        !(BKE_object_visibility(evaluated, DAG_EVAL_VIEWPORT) & OB_VISIBLE_SELF) ||
        (evaluated->visibility_flag & OB_HIDE_SELECT) || evaluated->dt == OB_BOUNDBOX ||
        (bounds && ED_view3d_axismeld_bounds_candidate(*evaluated)) ||
        !unchanged_cage(*evaluated) || evaluated->object_to_world() != ob->object_to_world() ||
        !invertible(ob->object_to_world()))
    {
      continue;
    }
    const Mesh *displayed = BKE_object_get_evaluated_mesh_no_subsurf(evaluated);
    if (!displayed || displayed->verts_num != data->verts_num) {
      continue;
    }
    const VArraySpan<bool> hidden = *data->attributes().lookup<bool>(".hide_vert",
                                                                   bke::AttrDomain::Point);
    if (hidden.contains(true)) {
      continue;
    }
    targets.append(ob);
  }

  /* Sharing a collection between scenes leaves an object's user count at one. Cover
   * excluded collections too, without a scene traversal per candidate. */
  if (!targets.is_empty() && bmain->scenes.first() != bmain->scenes.last()) {
    Set<Object *> candidates;
    for (Object *ob : targets) {
      candidates.add(ob);
    }
    for (const Scene &other : bmain->scenes) {
      if (&other == scene || !other.master_collection) {
        continue;
      }
      for (const Base &base : BKE_collection_object_cache_instanced_get(other.master_collection)) {
        candidates.remove(base.object);
      }
    }
    targets.remove_if([&](Object *ob) { return !candidates.contains(ob); });
  }
  return targets;
}

}  // namespace blender::ed::transform
