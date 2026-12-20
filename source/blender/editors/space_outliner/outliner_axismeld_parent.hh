/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "BLI_span.hh"

namespace blender {
struct bContext;
struct Object;
struct ReportList;

namespace ed::outliner {

/** Commit top-level objects only. A null parent clears parenting. Caller owns undo. */
bool axismeld_parent_apply(bContext *C,
                           ReportList *reports,
                           Span<Object *> children,
                           Object *parent);

}  // namespace ed::outliner
}  // namespace blender
