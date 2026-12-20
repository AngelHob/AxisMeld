/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "DNA_object_types.h"

#include "BKE_idprop.hh"

namespace blender::ed::outliner {

namespace object_style {

inline constexpr char group_name[] = "_axismeld_object_outliner";
inline constexpr int schema = 0x414d4f31; /* AMO1 */
inline constexpr int rgb_mask = 0xffffff;
inline constexpr int use_color = 1 << 24;
inline constexpr int hidden = 1 << 25;
inline constexpr int initial = 0xffb340;

/* An unrecognized group is neither readable nor available for replacement. */
inline const IDProperty *state_property(const IDProperty *group)
{
  if (!group || group->type != IDP_GROUP || group->len != 2 ||
      IDP_group_lookup_int(*group, "schema") != schema)
  {
    return nullptr;
  }
  const IDProperty *state = IDP_GetPropertyTypeFromGroup(group, "state", IDP_INT);
  if (!state || (IDP_int_get(state) & ~(hidden | use_color | rgb_mask))) {
    return nullptr;
  }
  return state;
}

inline int read(const Object &ob)
{
  const IDProperty *group = IDP_GetPropertyFromGroup_null(ob.id.system_properties, group_name);
  const IDProperty *state = state_property(group);
  return state ? IDP_int_get(state) : initial;
}

}  // namespace object_style

inline bool axismeld_object_hidden(const Object &ob)
{
  return (object_style::read(ob) & object_style::hidden) != 0;
}

/** Return display-space bytes only for an explicit row color. */
inline bool axismeld_object_color(const Object &ob, uchar rgb[3])
{
  const int state = object_style::read(ob);
  if (!(state & object_style::use_color)) {
    return false;
  }
  rgb[0] = uchar((state >> 16) & 255);
  rgb[1] = uchar((state >> 8) & 255);
  rgb[2] = uchar(state & 255);
  return true;
}

}  // namespace blender::ed::outliner
