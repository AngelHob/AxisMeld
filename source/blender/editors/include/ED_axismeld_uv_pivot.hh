/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

namespace blender {

struct bContext;
struct ScrArea;
struct SpaceImage;

namespace ed::image::uv_pivot {

constexpr int inactive = -2;
constexpr int custom = -1;
constexpr int last_anchor = 8;

/* Position is always in UV coordinates, even with pixel display enabled. */
int source(const bContext *C, const SpaceImage &sima);
bool set(const bContext *C, SpaceImage &sima, int slot, const float position[2]);
void tag_selection(ScrArea *area);
void refresh(const bContext *C, ScrArea *area);

}  // namespace ed::image::uv_pivot
}  // namespace blender
