/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

namespace blender {

struct bContext;
struct wmEvent;

/**
 * Only the individual editing operators decide when their preview can be completed.
 * On success they must also pass through the original event, so the actual tool binding
 * runs once, after Blender has removed the modal handler and recorded the edit.
 */
bool ED_axismeld_tool_switch_requested(bContext *C, const wmEvent *event);

}  // namespace blender
