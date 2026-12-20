/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spoutliner
 */

#include "DNA_collection_types.h"
#include "DNA_layer_types.h"
#include "DNA_object_types.h"
#include "DNA_outliner_types.h"
#include "DNA_scene_types.h"
#include "DNA_space_types.h"

#include "BLI_listbase_iterator.hh"
#include "BLI_map.hh"
#include "BLI_set.hh"
#include "BLI_vector.hh"

#include "BKE_collection.hh"
#include "BKE_context.hh"
#include "BKE_layer.hh"
#include "BKE_library.hh"

#include "WM_api.hh"
#include "WM_types.hh"

#include "outliner_axismeld_sort.hh"
#include "outliner_intern.hh"

namespace blender::ed::outliner {
namespace {

static bool local_data(const ID &id)
{
  return !ID_IS_LINKED(&id) && !ID_IS_OVERRIDE_LIBRARY(&id) && ID_IS_EDITABLE(&id);
}

/* The view-layer builder sets directdata to the actual Base. Do not follow the
 * fallback object-to-any-collection mapping used to display out-of-collection children. */
static Object *real_object_row(TreeElement &row, ViewLayer &layer)
{
  TreeStoreElem *store = TREESTORE(&row);
  if (!store || store->type != TSE_SOME_ID || row.idcode != ID_OB || !store->id ||
      (row.flag & (TE_CHILD_NOT_IN_COLLECTION | TE_ICONROW | TE_ICONROW_MERGED)))
  {
    return nullptr;
  }
  Object *ob = id_cast<Object *>(store->id);
  Base *base = BKE_view_layer_base_find(&layer, ob);
  if (!base || base != row.directdata || !(base->flag & BASE_SELECTABLE) ||
      !(base->flag & BASE_ENABLED_AND_VISIBLE_IN_DEFAULT_VIEWPORT) || !local_data(ob->id))
  {
    return nullptr;
  }
  return ob;
}

static LayerCollection *visible_collection(TreeElement &row)
{
  if (TREESTORE(&row)->type != TSE_LAYER_COLLECTION) {
    return nullptr;
  }
  LayerCollection *lc = static_cast<LayerCollection *>(row.directdata);
  if (!lc || !lc->collection || !(lc->runtime_flag & LAYER_COLLECTION_VISIBLE_VIEW_LAYER) ||
      (lc->flag & (LAYER_COLLECTION_EXCLUDE | LAYER_COLLECTION_HIDE)) ||
      !local_data(lc->collection->id))
  {
    return nullptr;
  }
  return lc;
}

/* Check the path to the scene root without searching all collections or all view layers. */
static Collection *sort_collection(TreeElement *row, Scene &scene, ViewLayer &layer)
{
  Collection *owner = nullptr;
  while (row && TREESTORE(row)->type == TSE_LAYER_COLLECTION) {
    LayerCollection *lc = visible_collection(*row);
    if (!lc || !row->parent || !lc->collection->runtime) {
      return nullptr;
    }
    const CollectionParent *parent = lc->collection->runtime->parents.first();
    if (!parent || parent->next ||
        parent->collection != outliner_collection_from_tree_element(row->parent))
    {
      return nullptr;
    }
    if (!owner) {
      owner = lc->collection;
    }
    row = row->parent;
  }
  if (!row || TREESTORE(row)->type != TSE_VIEW_COLLECTION_BASE ||
      TREESTORE(row)->id != &scene.id ||
      (row->parent && (TREESTORE(row->parent)->type != TSE_R_LAYER ||
                       row->parent->directdata != &layer)))
  {
    return nullptr;
  }
  return owner ? owner : scene.master_collection;
}

}  // namespace

bool axismeld_sibling_drop(
    bContext *C, const Span<Object *> children, TreeElement *target, const bool after, const bool apply)
{
  SpaceOutliner *space = CTX_wm_space_outliner(C);
  Scene *scene = CTX_data_scene(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  if (!space || space->outlinevis != SO_VIEW_LAYER || space->sort_method != SO_SORT_CUSTOM ||
      space->search_string[0] || space->filter_state != SO_FILTER_OB_ALL ||
      (space->filter & (SO_FILTER_SEARCH | SO_FILTER_NO_COLLECTION | SO_FILTER_NO_OBJECT |
                        SO_FILTER_NO_CHILDREN | SO_FILTER_OB_TYPE | SO_FILTER_OB_STATE)) ||
      !scene || !local_data(scene->id) || !layer || (layer->flag & VIEW_LAYER_OUT_OF_SYNC) ||
      !layer->runtime || !layer->runtime->object_bases_hash || !target || !target->parent ||
      children.is_empty() || !outliner_is_element_visible(target))
  {
    return false;
  }

  Object *anchor = real_object_row(*target, *layer);
  if (!anchor) {
    return false;
  }
  TreeElement *container = target->parent;
  Object *parent = anchor->parent;
  for (Object *ancestor = parent; ancestor; ancestor = ancestor->parent) {
    if (!container || real_object_row(*container, *layer) != ancestor) {
      return false;
    }
    container = container->parent;
  }
  Collection *owner = sort_collection(container, *scene, *layer);
  if (!owner || !local_data(owner->id)) {
    return false;
  }

  Set<Object *> moving;
  for (Object *ob : children) {
    if (!ob || ob == anchor || !moving.add(ob)) {
      return false;
    }
  }

  /* Index just this collection. Every expected sibling must occur exactly once, even
   * if filtering or rebuilding the tree has removed rows on one side of the drop. */
  Map<Object *, CollectionObject *> members;
  bool found_parent = !parent;
  for (CollectionObject &member : owner->gobject) {
    if (!member.ob) {
      return false;
    }
    found_parent |= member.ob == parent;
    if (member.ob->parent == parent && !members.add(member.ob, &member)) {
      return false;
    }
  }
  if (!found_parent || members.size() <= children.size()) {
    return false;
  }

  Map<Collection *, CollectionChild *> collections;
  if (!parent) {
    for (CollectionChild &child : owner->children) {
      if (!child.collection || !collections.add(child.collection, &child)) {
        return false;
      }
    }
  }

  /* outliner_sort_custom normalizes the indices before filtering. Use that order,
   * not the order of the input IDs, and leave the collection lists themselves alone. */
  Vector<int *> kept, moved;
  int64_t insert_at = -1;
  for (TreeElement &row : target->parent->subtree) {
    int *slot;
    bool drag = false;
    if (row.idcode == ID_OB && TREESTORE(&row)->type == TSE_SOME_ID) {
      Object *ob = real_object_row(row, *layer);
      CollectionObject *member = members.pop_try(ob).value_or(nullptr);
      if (!member || row.parent != target->parent) {
        return false;
      }
      slot = parent ? &member->parented_sort_index : &member->sort_index;
      drag = moving.contains(ob);
    }
    else if (!parent && outliner_is_collection_tree_element(&row)) {
      LayerCollection *lc = visible_collection(row);
      if (!lc) {
        return false;
      }
      CollectionChild *child = collections.pop_try(lc->collection).value_or(nullptr);
      if (!child) {
        return false;
      }
      slot = &child->sort_index;
    }
    else {
      /* Material, modifier, constraint and other object content have no sibling index. */
      continue;
    }
    if (*slot != kept.size() + moved.size()) {
      return false;
    }
    if (&row == target) {
      insert_at = kept.size() + int(after);
    }
    (drag ? moved : kept).append(slot);
  }
  if (insert_at < 0 || moved.size() != children.size() || !members.is_empty() ||
      !collections.is_empty())
  {
    return false;
  }

  kept.insert(insert_at, moved.as_span());
  bool changed = false;
  for (const int i : kept.index_range()) {
    if (*kept[i] != i) {
      changed = true;
      if (apply) {
        *kept[i] = i;
      }
    }
  }
  if (apply && changed) {
    /* Only Outliner ordering changed. No collection relinking or dependency rebuild. */
    WM_event_add_notifier_ex(CTX_wm_manager(C), nullptr, NC_SCENE | ND_LAYER, nullptr);
  }
  return changed;
}

}  // namespace blender::ed::outliner
