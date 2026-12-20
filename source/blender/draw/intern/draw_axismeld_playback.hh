/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "BLI_set.hh"

#include "DNA_collection_types.h"
#include "DNA_layer_types.h"
#include "DNA_object_types.h"
#include "DNA_view3d_types.h"

#include "BKE_idprop.hh"
#include "BKE_layer.hh"

namespace blender::draw {

/** Visit visible occurrences, stopping as soon as the callback returns true. */
template<typename Match, typename Visit>
inline bool axismeld_visit_layer_paths(const ViewLayer &view_layer,
                                       const View3D &v3d,
                                       const Match &matches,
                                       const Visit &visit)
{
  const bool local = (v3d.flag & V3D_LOCAL_COLLECTIONS) != 0;
  const auto walk = [&](auto &&self, const LayerCollection &layer, bool inherited) -> bool {
    const Collection *collection = layer.collection;
    if (!collection || (layer.flag & LAYER_COLLECTION_EXCLUDE)) {
      return false;
    }
    const bool master = (collection->flag & COLLECTION_IS_MASTER) != 0;
    if (!master && (collection->flag & COLLECTION_HIDE_VIEWPORT)) {
      return false;
    }
    /* Local collections replace the layer eye, but never the viewport restriction. */
    if (local ? !(layer.local_collections_bits & v3d.local_collections_uid) :
                (!master && (layer.flag & LAYER_COLLECTION_HIDE)))
    {
      return false;
    }

    const bool marked = inherited || matches(*collection);
    if (visit(collection, marked)) {
      return true;
    }
    /* A multiply linked collection can have different child visibility on each path. */
    for (const LayerCollection &child : layer.layer_collections) {
      if (self(self, child, marked)) {
        return true;
      }
    }
    return false;
  };
  for (const LayerCollection &root : view_layer.layer_collections) {
    if (walk(walk, root, false)) {
      return true;
    }
  }
  return false;
}

template<typename Match, typename Accept>
inline Set<unsigned int> axismeld_exclusive_layer_objects(const ViewLayer &view_layer,
                                                         const View3D &v3d,
                                                         const Match &matches,
                                                         const Accept &accept)
{
  Set<unsigned int> hidden;
  Set<const Collection *> enabled;
  Set<const Collection *> disabled;
  axismeld_visit_layer_paths(
      view_layer, v3d, matches, [&](const Collection *collection, const bool marked) {
        (marked ? disabled : enabled).add(collection);
        return false;
      });

  Set<unsigned int> candidates;
  for (const Collection *collection : disabled) {
    if (enabled.contains(collection)) {
      continue;
    }
    for (const CollectionObject &link : collection->gobject) {
      if (link.ob) {
        candidates.add(link.ob->id.session_uid);
      }
    }
  }
  if (candidates.is_empty()) {
    return hidden;
  }

  /* Any other visible membership, including a direct link on the master, wins. */
  for (const Collection *collection : enabled) {
    for (const CollectionObject &link : collection->gobject) {
      if (link.ob && candidates.remove(link.ob->id.session_uid) && candidates.is_empty()) {
        return hidden;
      }
    }
  }
  for (const Base &base : view_layer.object_bases) {
    if (base.object && candidates.contains(base.object->id.session_uid) &&
        accept(base) && BKE_base_is_visible(&v3d, &base))
    {
      hidden.add(base.object->id.session_uid);
    }
  }
  return hidden;
}

/** The caller supplies a synchronized original view layer and original collection session UIDs. */
inline Set<unsigned int> axismeld_playback_hidden_objects(const ViewLayer &view_layer,
                                                         const View3D &v3d,
                                                         const Set<unsigned int> &collections)
{
  if (collections.is_empty()) {
    return {};
  }
  return axismeld_exclusive_layer_objects(
      view_layer,
      v3d,
      [&](const Collection &collection) { return collections.contains(collection.id.session_uid); },
      [](const Base & /*base*/) { return true; });
}

inline Set<unsigned int> axismeld_template_objects(const ViewLayer &view_layer, const View3D &v3d)
{
  const auto is_template = [](const Collection &collection) {
    return !(collection.flag & COLLECTION_IS_MASTER) &&
           (collection.flag & COLLECTION_HIDE_SELECT) && collection.id.properties &&
           IDP_group_lookup_bool(*collection.id.properties, "_axismeld_layer_template")
               .value_or(false);
  };
  /* Avoid building path sets or visiting objects in the usual unmarked view. */
  if (!axismeld_visit_layer_paths(
          view_layer, v3d, is_template, [](const Collection *, bool marked) { return marked; }))
  {
    return {};
  }
  return axismeld_exclusive_layer_objects(view_layer, v3d, is_template, [](const Base &base) {
    return !(base.flag & BASE_SELECTABLE) && base.object->type == OB_MESH;
  });
}

}  // namespace blender::draw
