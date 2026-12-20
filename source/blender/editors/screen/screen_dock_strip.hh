/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

namespace blender {

struct ScrArea;
struct wmWindow;
struct rcti;

int screen_dock_strip_size();
bool screen_dock_inline_grip(const wmWindow *win, const ScrArea *area);
bool screen_dock_strip_rect(const wmWindow *win, const ScrArea *area, rcti *r_rect);
/** Window coordinates. -2 outside, -1 group handle/background, otherwise visible tab index. */
int screen_dock_strip_hit(const wmWindow *win,
                          const ScrArea *area,
                          const int xy[2],
                          int *r_gap = nullptr,
                          rcti *r_marker = nullptr);
void screen_dock_strip_reserve(const wmWindow *win, const ScrArea *area, rcti *rect);
void screen_dock_strip_draw(const wmWindow *win, const ScrArea *area);

}  // namespace blender
