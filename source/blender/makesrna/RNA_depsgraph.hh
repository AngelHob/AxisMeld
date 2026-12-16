/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <array>

namespace blender {

struct CollectionPropertyIterator;

/** Borrowed references owned by the two read-ahead slots, for Python cycle detection. */
std::array<void *, 2> RNA_depsgraph_instances_python_references(
    const CollectionPropertyIterator &iter);

}  // namespace blender
