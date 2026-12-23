/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include <cmath>
#include <vector>

#include "BKE_armature.hh"
#include "BKE_attribute.hh"
#include "BKE_deform.hh"
#include "BKE_editmesh.hh"
#include "BKE_mesh.hh"
#include "DNA_armature_types.h"
#include "DNA_mesh_types.h"
#include "DNA_meshdata_types.h"
#include "DNA_modifier_types.h"
#include "DNA_object_types.h"

namespace blender::axismeld {

struct SkinOptions {
  bool prune, lock_active, keep_strongest, normalize_after;
  float threshold;
};
struct SkinResult {
  int visited = 0, changed = 0, zero = 0;
  const char *error = nullptr;
};

enum class SkinGroup { Other, Locked, Free };

inline SkinResult skin_weights(Object &ob, const SkinOptions options)
{
  SkinResult result;
  const auto fail = [&](const char *error) {
    result.error = error;
    return result;
  };
  if (ob.type != OB_MESH || !ob.data || !ID_IS_EDITABLE(&ob.id) || !ID_IS_EDITABLE(ob.data) ||
      ID_IS_OVERRIDE_LIBRARY(&ob.id) || ID_IS_OVERRIDE_LIBRARY(ob.data) ||
      ID_REAL_USERS(ob.data) != 1 || !(options.threshold >= 0 && options.threshold <= 1) ||
      !ELEM(ob.mode, OB_MODE_OBJECT, OB_MODE_EDIT, OB_MODE_WEIGHT_PAINT))
  {
    return fail("Select one local editable mesh");
  }
  bArmature *arm = nullptr;
  for (const ModifierData &md : ob.modifiers) {
    if (md.type != eModifierType_Armature) {
      continue;
    }
    const auto &mod = reinterpret_cast<const ArmatureModifierData &>(md);
    if (arm || !(md.mode & eModifierMode_Realtime) || !(mod.deformflag & ARM_DEF_VGROUP) ||
        !mod.object || mod.object->type != OB_ARMATURE)
    {
      return fail("Enable one armature with vertex groups");
    }
    arm = id_cast<bArmature *>(mod.object->data);
  }
  if (!arm) {
    return fail("Missing armature");
  }
  const int active = BKE_object_defgroup_active_index_get(&ob) - 1;
  std::vector<SkinGroup> groups;
  for (const bDeformGroup &group : *BKE_object_defgroup_list(&ob)) {
    const Bone *bone = BKE_armature_find_bone_name(arm, group.name);
    const bool lock = (group.flag & DG_LOCK_WEIGHT) ||
                      (options.lock_active && int(groups.size()) == active);
    groups.push_back(!bone || (bone->flag & BONE_NO_DEFORM) ? SkinGroup::Other :
                     lock ? SkinGroup::Locked : SkinGroup::Free);
  }
  struct Change {
    MDeformVert *vertex;
    int slot;
    float weight;
  };
  std::vector<Change> changes;
  const auto plan = [&](MDeformVert *v) -> bool {
    result.visited++;
    if (!v || !v->totweight) {
      result.zero++;
      return true;
    }
    double locked = 0, free_sum = 0;
    int strongest = -1;
    for (int i = 0; i < v->totweight; ++i) {
      const MDeformWeight &w = v->dw[i];
      if (w.def_nr < 0 || w.def_nr >= int(groups.size()) || !(w.weight >= 0 && w.weight <= 1)) {
        result.error = "Invalid vertex group weight";
        return false;
      }
      if (groups[w.def_nr] == SkinGroup::Locked) {
        locked += w.weight;
      }
      if (groups[w.def_nr] != SkinGroup::Free || w.weight == 0) {
        continue;
      }
      if (strongest < 0 || w.weight > v->dw[strongest].weight ||
          (w.weight == v->dw[strongest].weight && w.def_nr < v->dw[strongest].def_nr))
      {
        strongest = i;
      }
      if (!options.prune || w.weight >= options.threshold) {
        free_sum += w.weight;
      }
    }
    if (locked == 0 && strongest < 0) {
      result.zero++;
      return true;
    }
    const int keep = options.keep_strongest && locked == 0 && free_sum == 0 ? strongest : -1;
    if (keep >= 0) {
      free_sum = v->dw[keep].weight;
    }
    const bool normalize = !options.prune || options.normalize_after;
    if (locked + free_sum == 0) {
      result.zero++;
    }
    else if (normalize) {
      if (locked > 1.0 + 1e-6) {
        result.error = "Locked deform weights exceed 1";
        return false;
      }
      if (free_sum == 0 && std::abs(locked - 1) > 1e-6) {
        result.error = "No unlocked positive weight can fill the remaining total";
        return false;
      }
    }
    const size_t before = changes.size();
    // Descending slots stay valid when removal moves the last weight into the freed slot.
    for (int i = v->totweight - 1; i >= 0; i--) {
      const MDeformWeight &w = v->dw[i];
      if (groups[w.def_nr] != SkinGroup::Free) {
        continue;
      }
      if (options.prune && w.weight < options.threshold && i != keep) {
        changes.push_back({v, i, -1.0f});
      }
      else if (normalize && w.weight > 0) {
        const float value = float((w.weight / free_sum) * std::max(0.0, 1.0 - locked));
        if (value != w.weight) {
          changes.push_back({v, i, value});
        }
      }
    }
    result.changed += before != changes.size();
    return true;
  };
  Mesh &mesh = *id_cast<Mesh *>(ob.data);
  if (BMesh *bm = BKE_editmesh_bmesh_get_for_write(&mesh)) {
    const int offset = CustomData_get_offset(&bm->vdata, CD_MDEFORMVERT);
    BMIter iter;
    BMVert *vert;
    BM_ITER_MESH (vert, &iter, bm, BM_VERTS_OF_MESH) {
      if (!BM_elem_flag_test(vert, BM_ELEM_SELECT) || BM_elem_flag_test(vert, BM_ELEM_HIDDEN)) {
        continue;
      }
      if (!plan(offset < 0 ? nullptr : static_cast<MDeformVert *>(BM_ELEM_CD_GET_VOID_P(vert, offset)))) {
        return result;
      }
    }
  }
  else {
    const auto attrs = mesh.attributes();
    const bool paint = ob.mode == OB_MODE_WEIGHT_PAINT;
    const bool verts = paint && (mesh.editflag & ME_EDIT_PAINT_VERT_SEL);
    const bool faces = paint && !verts && (mesh.editflag & ME_EDIT_PAINT_FACE_SEL);
    const auto hidden = *attrs.lookup_or_default<bool>(".hide_vert", bke::AttrDomain::Point, false);
    const auto selected = *attrs.lookup_or_default<bool>(".select_vert", bke::AttrDomain::Point, false);
    std::vector<bool> mask;
    if (faces) {
      mask.resize(mesh.verts_num);
      const auto hide = *attrs.lookup_or_default<bool>(".hide_poly", bke::AttrDomain::Face, false);
      const auto select = *attrs.lookup_or_default<bool>(".select_poly", bke::AttrDomain::Face, false);
      const auto polygons = mesh.faces();
      const auto corners = mesh.corner_verts();
      for (const int face : polygons.index_range()) {
        if (!hide[face] && select[face]) {
          for (const int i : corners.slice(polygons[face])) {
            mask[i] = true;
          }
        }
      }
    }
    MutableSpan<MDeformVert> weights;
    if (!mesh.deform_verts().is_empty()) {
      weights = mesh.deform_verts_for_write();
    }
    for (int i = 0; i < mesh.verts_num; i++) {
      if (!hidden[i] && (!verts || selected[i]) && (!faces || mask[i]) &&
          !plan(weights.is_empty() ? nullptr : &weights[i]))
      {
        return result;
      }
    }
  }
  // Commit only after every selected vertex passed, including locked-sum checks.
  for (const Change &change : changes) {
    MDeformWeight *w = &change.vertex->dw[change.slot];
    if (change.weight < 0) {
      BKE_defvert_remove_group(change.vertex, w);
    }
    else {
      w->weight = change.weight;
    }
  }
  return result;
}

}  // namespace blender::axismeld
