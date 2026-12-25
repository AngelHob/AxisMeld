/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include <array>

#include "BLI_rect.hh"
#include "BLI_span.hh"
#include "BLI_string_ref.hh"

namespace blender {
struct bContext;
namespace ui {
/** Draw only the dotted grip. The native row or hotbox owns the full hit rectangle. */
void draw_maya_menu_grip(const rcti &rect, float scale, bool hovered);

/** Draw the tool marker before the native menu blocks, in region pixels. */
void menu_overlay_tool_dot(const rctf &bounds, float scale);

/** Draw last. Centers and pointer are logical coordinates; offsets are region pixels. */
void menu_overlay_trail(Span<std::array<float, 2>> corners,
                        const float pointer[2],
                        float scale,
                        float offset_x,
                        float offset_y);

struct MenuOverlayItem {
  StringRef label;
  rcti rect;  // Region pixel coordinates, in the caller's pixel-space projection.
  bool hovered;
  bool enabled;
  bool submenu = false;
  int icon_only = 0;  // ICON_NONE; nonzero requests a native icon-only navigation row.
  int icon = 0;       // Optional icon beside the label.
  bool centered = false;
  bool separator = false;
  int state_icon = 0;  // Independent checkbox/radio icon, before the semantic icon.
  bool state_column = false;  // Reserve its column even when this row has no state.
  StringRef shortcut{};  // Optional right-hand hint for plain command rows.
  bool marking_selection = false;  // Highlight the active directional choice, not a menu hover.
};

/** Use the same region pixel rectangle and content scale as menu_overlay_draw. */
bool menu_overlay_shortcut_fits(const MenuOverlayItem &item, float content_scale = 1.0f);

/** Feedback for the hovered text row only. No references to temporary buttons escape. */
struct MenuOverlayHover {
  bool label_clipped = false;
  bool shortcut_visible = false;
};

/** Draw native menu components without registering blocks or input handlers.
 * The caller owns hit testing, input and lifetime. Rows must form a contiguous menu.
 * force_opaque only overrides this block's backdrop alpha, not the global theme.
 * content_scale scales native text, icons and their padding inside caller-scaled rectangles.
 */
void menu_overlay_draw(const bContext *C,
                       Span<MenuOverlayItem> items,
                       bool force_opaque = false,
                       float content_scale = 1.0f,
                       MenuOverlayHover *r_hover = nullptr);
}  // namespace ui
}  // namespace blender
