/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "BLI_set.hh"

#include "DNA_collection_types.h"
#include "DNA_layer_types.h"
#include "DNA_object_types.h"
#include "DNA_view3d_types.h"

#include "BKE_layer.hh"

namespace blender::draw {

/** The caller supplies a synchronized original view layer and original collection session UIDs. */
inline Set<unsigned int> axismeld_playback_hidden_objects(const ViewLayer &view_layer,
                                                         const View3D &v3d,
                                                         const Set<unsigned int> &collections)
{
  Set<unsigned int> hidden;
  if (collections.is_empty()) {
    return hidden;
  }

  const bool local = (v3d.flag & V3D_LOCAL_COLLECTIONS) != 0;
  Set<const Collection *> enabled;
  Set<const Collection *> disabled;
  const auto visit = [&](auto &&self, const LayerCollection &layer, bool parent_off) -> void {
    const Collection *collection = layer.collection;
    if (!collection || (layer.flag & LAYER_COLLECTION_EXCLUDE)) {
      return;
    }
    const bool master = (collection->flag & COLLECTION_IS_MASTER) != 0;
    if (!master && (collection->flag & COLLECTION_HIDE_VIEWPORT)) {
      return;
    }
    /* Local collections replace the layer eye, but never the viewport restriction. */
    if (local ? !(layer.local_collections_bits & v3d.local_collections_uid) :
                (!master && (layer.flag & LAYER_COLLECTION_HIDE)))
    {
      return;
    }

    const bool off = parent_off || collections.contains(collection->id.session_uid);
    (off ? disabled : enabled).add(collection);
    /* A multiply linked collection can have different child visibility on each path. */
    for (const LayerCollection &child : layer.layer_collections) {
      self(self, child, off);
    }
  };
  for (const LayerCollection &root : view_layer.layer_collections) {
    visit(visit, root, false);
  }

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
        BKE_base_is_visible(&v3d, &base))
    {
      hidden.add(base.object->id.session_uid);
    }
  }
  return hidden;
}

}  // namespace blender::draw
