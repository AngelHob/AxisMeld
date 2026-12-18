/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

namespace blender {
struct ARegion;
struct bContext;
struct ScrArea;
struct wmWindow;
struct wmEventHandler_UI;

/** Main Maya workspace with the AxisMeld interface and a regular screen. */
bool screen_maya_layout(const wmWindow *win);
bool screen_maya_can_split(bContext *C, bool side_by_side);
ScrArea *screen_maya_split(bContext *C, bool side_by_side);
bool screen_maya_restore_pair(bContext *C, ScrArea *copy, bool side_by_side, bool execute);

namespace ui {
struct Button;

/** Passive panel animation, never an active drag or button interaction. */
bool panel_handler_is_animating(const wmEventHandler_UI &handler);

/* Defer active-sidebar collapse until release. A drag or cancel must not
 * touch the original sidebar geometry. */
bool dock_is_category(bContext *C, ARegion *region, const Button *but);
void dock_select_category(bContext *C, ARegion *region, const char *page);

}  // namespace ui
}  // namespace blender
