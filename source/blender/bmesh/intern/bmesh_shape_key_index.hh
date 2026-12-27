/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup bmesh
 */

#pragma once

#include <limits>

namespace blender {

/**
 * CD_SHAPE_KEYINDEX normally contains an original mesh index or ORIGINDEX_NONE
 * (a new point without a reliable basis). A verified topology edit can supply
 * complete coordinates for a new point without claiming any original index.
 * Keep this value out of range even for the largest mesh with an int count.
 * Only the edit mesh uses it. A regular flush assigns the real mesh indices.
 */
inline constexpr int BM_SHAPE_KEYINDEX_NEW_COMPLETE = std::numeric_limits<int>::max();

inline bool BM_shape_key_index_is_original(const int index, const int size)
{
  return index >= 0 && index < size;
}

}  // namespace blender
