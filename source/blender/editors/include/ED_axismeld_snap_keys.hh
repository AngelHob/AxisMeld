/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include "BKE_axismeld_snap_keys.hh"

namespace blender {
struct bContext;
struct wmKeyMap;
struct wmOperator;
}

namespace blender::ed::transform {

using bke::AxisMeldSnapKey;
using bke::AxisMeldSnapKeys;

/** Snapshot an opt-in target without modifying native snapping settings. */
AxisMeldSnapKey axismeld_view_snap_target(bContext *C);

/** Resolved key for the active UV tool. Zero leaves the native hint intact. */
short axismeld_uv_snap_binding(const wmOperator *op, AxisMeldSnapKey key);

/** For an active Transform Modal Map only. Respect custom press and release bindings. */
bool axismeld_transform_snap_hint(const wmOperator *op,
                                  const wmKeyMap *map,
                                  int key,
                                  bool shift = false);

/* Shared by the dedicated slide handler and its status display. */
bool axismeld_slide_blocks_modal_action(const wmOperator *op, int action);

}  // namespace blender::ed::transform
