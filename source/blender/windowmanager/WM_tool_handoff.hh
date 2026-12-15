/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

namespace blender {

struct wmOperator;
struct wmEventHandler_Op;

/* Most undoable modal operators need no callback: WM resolves their CONFIRM action.
 * A tool can protect a sub-state or explicitly abandon a preview with no edits.
 * The callback only inspects the current step and its modal action, never the target. */
enum class wmToolHandoff {
  Keep,    /* Run the old operator's normal key handling. */
  Consume, /* Keep the edit live without interpreting or replaying the tool key. */
  Confirm,
  Discard,
};
using wmToolHandoffPolicy = wmToolHandoff (*)(wmOperator *op, int modal_action);

void WM_modal_tool_handoff_set(wmEventHandler_Op *handler, wmToolHandoffPolicy policy);

/* For handlers without a named terminal action, only sent to explicit participants. */
constexpr short WM_TOOL_CONFIRM = -1;
constexpr short WM_TOOL_DISCARD = -2;

}  // namespace blender
