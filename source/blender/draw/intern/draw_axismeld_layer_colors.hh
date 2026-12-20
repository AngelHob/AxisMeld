/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <cstdint>

#include "BLI_map.hh"

#include "draw_axismeld_playback.hh"

namespace blender::draw {

namespace layer_wire {

/* Outside the normalized 24-bit range. Black is an explicit color. */
constexpr uint32_t no_color = 0x1000000u;

inline uint32_t color(const Collection &collection, const uint32_t inherited)
{
  if ((collection.flag & COLLECTION_IS_MASTER) || !collection.id.properties) {
    return inherited;
  }
  const auto rgb = IDP_group_lookup_int(*collection.id.properties, "_axismeld_layer_wire_rgb");
  if (!rgb || *rgb < 0 || *rgb > 0x1ffffff) {
    return inherited;
  }
  return uint32_t(*rgb) & 0xffffffu;
}

/* A missing or conflicting path permanently vetoes the override at this level. */
template<typename Key>
inline void merge(Map<Key, uint32_t> &colors, const Key key, const uint32_t rgb)
{
  uint32_t &previous = colors.lookup_or_add(key, rgb);
  if (previous != rgb) {
    previous = no_color;
  }
}

inline Map<unsigned int, uint32_t> collect(const ViewLayer &view_layer, const View3D &v3d)
{
  Map<const Collection *, uint32_t> paths;
  axismeld_visit_layer_states(
      view_layer, v3d, no_color, color, [&](const Collection *collection, uint32_t rgb) {
        merge(paths, collection, rgb);
        /* Continue with this occurrence's inherited color. A child may override
         * conflicting parent colors even if its parent has no agreed color. */
        return false;
      });

  /* Allocate per-object entries only for potentially colored meshes. */
  Map<unsigned int, uint32_t> candidates;
  for (const auto item : paths.items()) {
    if (item.value == no_color) {
      continue;
    }
    for (const CollectionObject &link : item.key->gobject) {
      if (link.ob && link.ob->type == OB_MESH) {
        merge(candidates, link.ob->id.session_uid, item.value);
      }
    }
  }
  if (candidates.is_empty()) {
    return {};
  }
  for (const auto item : paths.items()) {
    if (item.value != no_color) {
      continue;
    }
    for (const CollectionObject &link : item.key->gobject) {
      if (link.ob && candidates.remove(link.ob->id.session_uid) && candidates.is_empty()) {
        return {};
      }
    }
  }

  Map<unsigned int, uint32_t> result;
  for (const Base &base : view_layer.object_bases) {
    if (!base.object || base.object->type != OB_MESH) {
      continue;
    }
    const unsigned int uid = base.object->id.session_uid;
    const uint32_t *rgb = candidates.lookup_ptr(uid);
    if (rgb && *rgb != no_color && BKE_base_is_visible(&v3d, &base)) {
      result.add_new(uid, *rgb);
    }
  }
  return result;
}

}  // namespace layer_wire

/** Original synchronized view layer. Instance draws must not inherit source-object colors. */
inline Map<unsigned int, uint32_t> axismeld_layer_wire_colors(const ViewLayer &view_layer,
                                                             const View3D &v3d)
{
  if (!axismeld_visit_layer_states(
          view_layer,
          v3d,
          layer_wire::no_color,
          layer_wire::color,
          [](const Collection *, uint32_t rgb) { return rgb != layer_wire::no_color; }))
  {
    return {};
  }
  return layer_wire::collect(view_layer, v3d);
}

/** Probe both display options together without allocating path sets in unmarked scenes. */
inline void axismeld_layer_wires(const ViewLayer &view_layer,
                                 const View3D &v3d,
                                 Set<unsigned int> &r_templates,
                                 Map<unsigned int, uint32_t> &r_colors)
{
  bool has_template = false;
  bool has_color = false;
  axismeld_visit_layer_states(
      view_layer,
      v3d,
      false,
      [&](const Collection &collection, bool /*inherited*/) {
        has_template = has_template || axismeld_layer_is_template(collection);
        has_color = has_color ||
                    layer_wire::color(collection, layer_wire::no_color) != layer_wire::no_color;
        return has_template && has_color;
      },
      [](const Collection *, bool done) { return done; });

  r_templates.clear();
  r_colors.clear();
  if (has_template) {
    r_templates = axismeld_collect_template_objects(view_layer, v3d);
  }
  if (has_color) {
    r_colors = layer_wire::collect(view_layer, v3d);
  }
}

}  // namespace blender::draw
