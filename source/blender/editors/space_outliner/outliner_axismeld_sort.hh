/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spoutliner
 */

#pragma once

#include "BLI_span.hh"

namespace blender {
struct bContext;
struct Object;
}  // namespace blender

namespace blender::ed::outliner {
struct TreeElement;

/** The caller must take the dragged IDs from real rows under the same parent as target.
 * Returns false for an invalid drop or an unchanged order. */
bool axismeld_sibling_drop(
    bContext *C, Span<Object *> children, TreeElement *target, bool after, bool apply);

}  // namespace blender::ed::outliner
