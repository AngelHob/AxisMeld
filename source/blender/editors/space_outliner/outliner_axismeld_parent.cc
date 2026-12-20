/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spoutliner
 */

#include "outliner_axismeld_parent.hh"

#include <algorithm>
#include <cmath>

#include "DNA_curve_types.h"
#include "DNA_layer_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"

#include "BLI_listbase_iterator.hh"
#include "BLI_map.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_set.hh"
#include "BLI_string.hh"
#include "BLI_utildefines.hh"
#include "BLI_vector.hh"

#include "BKE_anim_data.hh"
#include "BKE_collection.hh"
#include "BKE_context.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_main.hh"
#include "BKE_object.hh"
#include "BKE_report.hh"

#include "BLT_lang.hh"
#include "BLT_translation.hh"

#include "DEG_depsgraph.hh"
#include "DEG_depsgraph_build.hh"
#include "DEG_depsgraph_query.hh"

#include "ED_object.hh"
#include "WM_api.hh"
#include "WM_types.hh"

namespace blender::ed::outliner {
namespace {

static unsigned int uid(const Object *ob)
{
  return ob ? ob->id.session_uid : 0;
}

static bool editable_base(Main *bmain, const Base &base)
{
  const Object &ob = *base.object;
  return (base.flag & BASE_ENABLED_AND_VISIBLE_IN_DEFAULT_VIEWPORT) &&
         (base.flag & BASE_SELECTABLE) && ob.mode == OB_MODE_OBJECT &&
         !(ob.visibility_flag & (OB_HIDE_VIEWPORT | OB_HIDE_SELECT)) && !ob.id.lib &&
         !ID_IS_OVERRIDE_LIBRARY(&ob.id) && BKE_id_is_editable(bmain, &ob.id);
}

static bool plain_parent(const Object *parent)
{
  return !parent || parent->type != OB_CURVES_LEGACY ||
         (parent->data && !(id_cast<const Curve *>(parent->data)->flag & CU_PATH));
}

static bool same_matrix(const float a[4][4], const float b[4][4])
{
  for (int i = 0; i < 4; i++) {
    for (int j = 0; j < 4; j++) {
      if (!std::isfinite(a[i][j]) || !std::isfinite(b[i][j]) ||
          std::abs(a[i][j] - b[i][j]) > 1.0e-5f * std::max(1.0f, std::abs(a[i][j])))
      {
        return false;
      }
    }
  }
  return true;
}

static bool keeps_world(const Object &ob,
                        const Depsgraph *graph,
                        const float parent_product[4][4],
                        const bool clear)
{
  const Object *eval = DEG_get_evaluated(graph, &ob);
  const auto &world = ob.object_to_world();
  if (!eval || eval == &ob || !same_matrix(world.ptr(), eval->object_to_world().ptr())) {
    return false;
  }

  /* Refuse shear and singular axes before asking the native channel decomposer to
   * interpret this world matrix as rotation and scale. */
  float basis[3][3], unit[3][3], inverse[3][3];
  copy_m3_m4(basis, world.ptr());
  normalize_m3_m3(unit, basis);
  if (!is_orthogonal_m3(unit) || !invert_m3_m3(inverse, unit)) {
    return false;
  }

  Object work;
  BKE_object_workob_clear(&work);
  work.rotmode = ob.rotmode;
  BKE_object_tfm_copy(&work, &ob);
  BKE_object_apply_mat4(&work, world.ptr(), clear, false);
  float local[4][4], result[4][4];
  BKE_object_to_mat4(&work, local);
  mul_m4_m4m4(result, parent_product, local);
  return same_matrix(world.ptr(), result);
}

}  // namespace

bool axismeld_parent_apply(bContext *C,
                           ReportList *reports,
                           const Span<Object *> children,
                           Object *parent)
{
  const auto reject = [&](const char *zh, const char *en) {
    BKE_report(reports, RPT_WARNING, BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ?
                                         zh :
                                         en);
    return false;
  };
  const auto stale = [&]() {
    return reject("视层、对象或选择已改变，请重新拖动",
                  "View layer, objects or selection changed. Drag again");
  };
  Main *bmain = CTX_data_main(C);
  Scene *scene = CTX_data_scene(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  if (!bmain || !scene || !layer || children.is_empty() ||
      CTX_data_mode_enum(C) != CTX_MODE_OBJECT)
  {
    return stale();
  }

  if (!BKE_view_layer_synced_ensure(*bmain, scene, layer)) {
    return stale();
  }
  const auto *window = CTX_wm_window(C);
  const auto *workspace = CTX_wm_workspace(C);
  const auto *area = CTX_wm_area(C);
  const auto *region = CTX_wm_region(C);
  const auto *screen = CTX_wm_screen(C);
  const unsigned int scene_uid = scene->id.session_uid;
  const unsigned int active = uid(BKE_view_layer_active_object_get(layer));
  const unsigned int target = uid(parent);
  Set<unsigned int> selected;
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    if (base.flag & BASE_SELECTED) {
      selected.add(uid(base.object));
    }
  }

  /* Do not follow any caller-owned Object pointer after the evaluation boundary. */
  Map<unsigned int, unsigned int> links;
  Vector<unsigned int> sources;
  if (parent) {
    links.add(target, uid(parent->parent));
  }
  for (Object *child : children) {
    if (!child || !links.add(uid(child), uid(child->parent))) {
      return reject("不能重复指定对象或将对象设为自身父级",
                    "Duplicate object or self-parenting");
    }
    sources.append(uid(child));
  }

  Depsgraph *graph = CTX_data_ensure_evaluated_depsgraph(C);
  if (!graph || CTX_data_main(C) != bmain || CTX_wm_window(C) != window ||
      CTX_wm_workspace(C) != workspace || CTX_wm_screen(C) != screen ||
      CTX_wm_area(C) != area || CTX_wm_region(C) != region || CTX_data_scene(C) != scene ||
      CTX_data_view_layer(C) != layer || scene->id.session_uid != scene_uid ||
      CTX_data_mode_enum(C) != CTX_MODE_OBJECT || !DEG_is_active(graph) ||
      DEG_get_input_scene(graph) != scene || DEG_get_input_view_layer(graph) != layer ||
      !DEG_is_fully_evaluated(graph))
  {
    return stale();
  }
  if (scene->id.lib || ID_IS_OVERRIDE_LIBRARY(scene) || !BKE_id_is_editable(bmain, &scene->id)) {
    return reject("需要可编辑的本地场景", "A local editable scene is required");
  }

  if (!BKE_view_layer_synced_ensure(*bmain, scene, layer)) {
    return stale();
  }
  Map<unsigned int, Object *> objects;
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    Object *ob = base.object;
    const unsigned int id = uid(ob);
    if ((base.flag & BASE_SELECTED) && !selected.remove(id)) {
      return stale();
    }
    if (!links.contains(id)) {
      continue;
    }
    if (links.lookup(id) != uid(ob->parent) || !objects.add(id, ob)) {
      return stale();
    }
    if (!editable_base(bmain, base)) {
      return reject("仅支持可见、可选且可编辑的本地对象",
                    "Use visible, selectable, editable local objects");
    }
  }
  if (!selected.is_empty() || objects.size() != links.size() ||
      uid(BKE_view_layer_active_object_get(layer)) != active)
  {
    return stale();
  }

  parent = target ? objects.lookup(target) : nullptr;
  Vector<Object *> changes;
  Set<Object *> moving;
  for (const unsigned int id : sources) {
    Object *ob = objects.lookup(id);
    if (ob->partype != PAROBJECT || ob->parsubstr[0] || !plain_parent(ob->parent) ||
        !plain_parent(parent))
    {
      return reject("仅支持普通物体父级，不支持骨骼、顶点或路径",
                    "Only object parenting is supported, without bones, vertices or paths");
    }
    if (ob->parent == parent) {
      continue;
    }
    if ((ob->protectflag & (OB_LOCK_LOC | OB_LOCK_ROT | OB_LOCK_ROTW | OB_LOCK_SCALE)) ||
        !ob->constraints.is_empty() || ob->rigidbody_object || ob->rigidbody_constraint ||
        BKE_animdata_id_is_animated(&ob->id))
    {
      return reject("子对象有锁、约束、刚体或动画，无法安全更改父级",
                    "Cannot reparent locked, constrained, rigid body or animated children");
    }
    moving.add(ob);
    changes.append(ob);
  }
  if (changes.is_empty()) {
    return reject("父级未改变", "Parent already matches");
  }

  /* Also reject an overlapping input set, even if an ancestor already has the
   * requested parent. Parent-clear walks the old chain to update Outliner order. */
  const auto chain_safe = [&](Object *ancestor) {
    Set<Object *> visited;
    for (; ancestor; ancestor = ancestor->parent) {
      if (!visited.add(ancestor) || (ancestor != parent && links.contains(uid(ancestor)))) {
        return false;
      }
    }
    return true;
  };
  if (!chain_safe(parent)) {
    return reject("不能将对象放到自己的子级下", "Parenting would create a cycle");
  }
  for (Object *ob : changes) {
    if (!chain_safe(ob->parent)) {
      return reject("请只拖动互不包含的顶层对象", "Drag only non-overlapping hierarchy roots");
    }
  }

  for (Scene &other : bmain->scenes) {
    if (&other == scene || !other.master_collection) {
      continue;
    }
    for (const Base &base : BKE_collection_object_cache_get(other.master_collection)) {
      if (moving.contains(base.object)) {
        return reject("子对象同时用于其他场景", "A child also belongs to another scene");
      }
    }
  }

  float inverse[4][4], product[4][4];
  unit_m4(product);
  if (parent) {
    bool feedback = false;
    DEG_foreach_ancestor_ID(graph, &parent->id, [&](ID *id) {
      if (GS(id->name) == ID_OB && moving.contains(id_cast<Object *>(id))) {
        feedback = true;
      }
    });
    if (feedback) {
      return reject("目标父级依赖子对象", "The target parent depends on a child");
    }
    /* PAROBJECT without a curve path uses exactly the evaluated parent matrix. */
    const Object *evaluated = DEG_get_evaluated(graph, parent);
    if (!evaluated || evaluated == parent || !plain_parent(evaluated) ||
        !invert_m4_m4(inverse, evaluated->object_to_world().ptr()))
    {
      return reject("无法取得可逆的父级变换", "An invertible parent transform is required");
    }
    mul_m4_m4m4(product, evaluated->object_to_world().ptr(), inverse);
  }
  for (Object *ob : changes) {
    if (!keeps_world(*ob, graph, product, parent == nullptr)) {
      return reject("无法保留世界变换，请检查剪切或零缩放",
                    "Cannot preserve world transform. Check for shear or zero scale");
    }
  }

  /* The context-taking overload evaluates the graph again per object. Use the
   * non-evaluating overload after preflight so no handler can split this batch. */
  for (Object *ob : changes) {
    if (!parent) {
      object::parent_clear(bmain, ob, object::CLEAR_PARENT_KEEP_TRANSFORM);
      continue;
    }
    BKE_object_apply_mat4(ob, ob->object_to_world().ptr(), false, false);
    object::parent_set(ob, parent, PAROBJECT, "");
    BKE_collection_object_parented_sort_index_reset(*bmain, *ob);
    copy_m4_m4(ob->parentinv, inverse);
    DEG_id_tag_update(&ob->id, ID_RECALC_TRANSFORM | ID_RECALC_GEOMETRY);
  }
  if (parent) {
    DEG_id_tag_update(&parent->id, ID_RECALC_TRANSFORM | ID_RECALC_GEOMETRY);
  }
  DEG_relations_tag_update(bmain);
  WM_event_add_notifier(C, NC_OBJECT | ND_TRANSFORM, nullptr);
  WM_event_add_notifier(C, NC_OBJECT | ND_PARENT, nullptr);
  return true;
}

}  // namespace blender::ed::outliner
