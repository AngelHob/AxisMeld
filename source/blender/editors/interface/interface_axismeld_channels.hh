/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

namespace blender {
struct ARegion;
struct ScrArea;
struct bContext;
struct wmEvent;

namespace ui {
struct Block;

bool channel_stack_host(const ScrArea *area, const ARegion *region);
bool channel_stack_active(const ARegion *region);
void channel_stack_reveal_input(ARegion *region);
bool channel_stack_layout(const bContext *C, ARegion *region, int offset_x, int *x, int *y);
bool channel_stack_hit(const ARegion *region, const Block *block, const int xy[2]);
void channel_stack_draw_block(const bContext *C, ARegion *region, Block *block);
void channel_stack_draw_background(ARegion *region);
void channel_stack_draw_grip(ARegion *region);
void channel_stack_clear_hover(ARegion *region);
int channel_stack_event(bContext *C, ARegion *region, const wmEvent *event);

}  // namespace ui
}  // namespace blender
