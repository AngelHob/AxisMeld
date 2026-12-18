/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <charconv>
#include <cstring>
#include <string>
#include <string_view>

#include "BLI_map.hh"
#include "BLI_string_ref.hh"
#include "DNA_ID.h"
#include "BKE_idprop.hh"

namespace blender {
struct bContext;
}

namespace blender::ed::mesh::set_data {

/* During a single undo, Blender can decode several memfiles before reaching
 * the edit-mesh step. Never keep ID or BMesh pointers across those reads. */
struct ActiveAttributes {
  Map<uint, std::string> names;

  explicit ActiveAttributes(bContext *C);
  void restore(bContext *C) const;
};

/* Keep the Mesh order separate from the Object directory. Linking object data between
 * independent duplicates must not transfer a decision taken on the discarded mesh. */
struct Field {
  const char *key;
  const char *prefix;

  IDProperty *get(ID &id) const
  {
    return IDP_GetPropertyFromGroup_null(IDP_ID_system_properties_get(&id), key);
  }

  bool matches(const IDProperty *prop) const
  {
    if (!prop || prop->type != IDP_STRING || prop->subtype != IDP_STRING_SUB_UTF8 || prop->len <= 1) {
      return false;
    }
    const char *text = IDP_string_get(prop);
    return text && text[prop->len - 1] == '\0' && StringRef(text, prop->len - 1).startswith(prefix) &&
           !std::memchr(text, 0, prop->len - 1);
  }
};

inline constexpr Field directory = {"axismeld_component_sets", "AMCS1:"};
inline constexpr Field face_bookmarks = {"axismeld_face_bookmarks", "AMFB1:"};
inline constexpr Field order = {"axismeld_merge_proof", "AMMP1:"};

/* A broken prefix still needs preflight. Never inspect user-defined ID properties here. */
inline bool has_component_data(ID &id)
{
  for (const Field &field : {directory, face_bookmarks}) {
    const IDProperty *prop = field.get(id);
    if (prop && (prop->type != IDP_STRING || prop->len > 1)) {
      return true;
    }
  }
  return false;
}

/* Validate ownership before saving or replacing a face bookmark undo snapshot. */
bool face_bookmarks_valid(const IDProperty *prop);

inline bool order_matches(const IDProperty *prop)
{
  if (!prop || prop->len > 4096 || !order.matches(prop)) {
    return false;
  }
  std::string_view body(IDP_string_get(prop), prop->len - 1);
  body.remove_prefix(6);
  if (body.size() < 2 || body[0] < '0' || body[0] > '2' || body[1] != ':') {
    return false;
  }
  body.remove_prefix(2);
  std::string_view last;
  for (int count = 0; count < 64; count++) {
    const auto owner = body.substr(0, 32);
    if (body.size() < 36 || body[32] != '/' || owner <= last ||
        owner.find_first_not_of("0123456789abcdef") != std::string_view::npos)
    {
      return false;
    }
    last = owner;
    body.remove_prefix(33);
    int a = -1;
    for (int i = 0; i < 2; i++) {
      int code = -1;
      const auto parsed = std::from_chars(body.data(), body.data() + body.size(), code);
      if (parsed.ec != std::errc() || code < 0 || code >= (1 << 24) || code == a ||
          (body.front() == '0' && parsed.ptr != body.data() + 1) || body.front() == '-')
      {
        return false;
      }
      a = code;
      body.remove_prefix(parsed.ptr - body.data());
      if (i == 1 && body.empty()) {
        return true;
      }
      if (body.empty() || body.front() != (i == 0 ? '/' : ',')) {
        return false;
      }
      body.remove_prefix(1);
    }
  }
  return false;
}

}  // namespace blender::ed::mesh::set_data
