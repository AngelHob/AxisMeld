/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

namespace blender {
struct ARegion;
struct ScrArea;
struct rcti;

namespace ui {

/** Restore only the runtime placement of this area's last-operation HUD. */
void axismeld_hud_reset(ScrArea *area);

/** Apply a floating HUD's local offsets. True when width is temporary. */
bool axismeld_hud_place(ARegion *region, const rcti &bounds, int &width, int height);

}  // namespace ui
}  // namespace blender
