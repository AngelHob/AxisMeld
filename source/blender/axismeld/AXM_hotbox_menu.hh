/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace blender::axismeld {
/* Only the independent below-ring lists and their cascades use compact metrics.
 * Drawing and layout share this factor; marking rings and ordinary menus stay full size. */
inline constexpr float companion_menu_row_height = 18.0f;
inline constexpr float companion_menu_scale = companion_menu_row_height / 24.0f;
inline constexpr bool personal_marking_root(const std::string_view id)
{
  return id == "zone.custom1" || id == "zone.custom2" || id == "zone.custom3" ||
         id == "zone.custom4";
}
inline constexpr bool personal_marking_direction(const std::string_view direction)
{
  return direction == "N" || direction == "NE" || direction == "E" || direction == "SE" ||
         direction == "S" || direction == "SW" || direction == "W" || direction == "NW";
}
/* Path syntax only. A child ring must never become a standalone binding target. */
inline constexpr bool personal_marking_branch(std::string_view id)
{
  if (!id.starts_with("zone.custom")) {
    return false;
  }
  for (int depth = 0; depth < 3 && !personal_marking_root(id); depth++) {
    const auto dot = id.rfind('.');
    if (dot == std::string_view::npos) {
      return false;
    }
    const auto direction = id.substr(dot + 1);
    if (!personal_marking_direction(direction)) {
      return false;
    }
    id = id.substr(0, dot);
  }
  return personal_marking_root(id);
}
/* Slot syntax only. Dispatch also checks the actual node type and the open owner. */
inline constexpr bool personal_marking_leaf(const std::string_view id,
                                            const std::string_view parent,
                                            const std::string_view direction)
{
  if (!personal_marking_branch(parent) || !id.starts_with(parent) ||
      id.size() <= parent.size() + 1 || id[parent.size()] != '.')
  {
    return false;
  }
  const std::string_view suffix = id.substr(parent.size() + 1);
  if (direction.empty()) {
    return suffix.size() == 4 && suffix.starts_with("row") && suffix[3] >= '1' && suffix[3] <= '8';
  }
  return personal_marking_direction(direction) && suffix == direction;
}
inline constexpr bool hotbox_zone_root(const std::string_view id)
{
  return id == "zone.north" || id == "zone.east" || id == "zone.south" ||
         id == "zone.west" || personal_marking_root(id);
}

enum class MenuKind { Menu, Command, Separator, Disabled, Setting };
struct MenuNode {
  std::string id, label, command, reason, value;
  MenuKind kind;
  bool enabled;
  std::vector<MenuNode> children;
  std::string direction, presentation;
  std::string indicator;
  bool checked = false;
  bool tear_off = false;
};
struct MenuAppearance {
  bool theme_background = true;
  std::array<int, 3> background = {64, 64, 64};
  int brightness = -13;
  std::array<int, 3> text = {160, 160, 160};
  std::array<int, 3> placeholder = {0, 0, 0};
  bool theme_hover_text = true;
  std::array<int, 3> hover_text = {255, 255, 255};
};
struct MenuSnapshot {
  uint64_t generation;
  std::string style;
  int transparency;
  std::vector<std::string> rows;
  std::array<std::string, 3> center_buttons;
  std::vector<MenuNode> menus;
  MenuAppearance appearance;
  bool center_rmb_popups = false;
  bool custom_requested = false;
  /* Keys are the four fixed area IDs. Missing mapping means factory bindings. */
  std::unordered_map<std::string, std::array<std::string, 3>> zone_buttons;
};
enum class MenuRadioState { None, Unselected, Selected };
/* Derived display state only; native option rows consume it without new persisted data. */
MenuRadioState menu_radio_state(const MenuSnapshot &snapshot, const MenuNode &node);
struct MenuRect {
  std::string id;
  float x, y, width, height;
  int depth;
  bool interactive = true;
  bool direction_label = false;
  bool compact_label = false;
  bool native_menu = false;             // Contiguous option rows use native menu rendering.
  bool native_menu_standalone = false;  // Native entry placed on a hotbox, not inside a list.
  bool retained_only = false;  // Visible background, not a disabled command or hit target.
  bool option_box = false;
  bool companion = false;  // Independent Object list, not a radial child layer.
  std::string owner;       // List owner for independent cascade navigation.
  int column = 0;          // Native backdrop identity; columns never share a hull.
  bool tear_off = false;   // Virtual @tear: row. Resolve the menu through owner.
  std::array<int, 2> compass = {};  // Signed slot before splitting Options or fitting the display.
};
struct MenuScrollBounds {
  /* Displayed native list page, independent of a stale caller-owned offset. */
  int effective_first = 0;
  int maximum_first = 0;
};
struct MenuLayout {
  std::vector<MenuRect> rects;
  bool supported;
  int hit_depth = 0;  // Lower layers remain visible but cannot acquire input.
  std::unordered_map<std::string, MenuScrollBounds> native_scroll_bounds;
  // Invisible visual-center regions retained for gesture backtracking.
  std::vector<MenuRect> return_regions;
  // Unpainted slots for blind strokes, compact Views and other explicitly reserved gaps.
  std::vector<MenuRect> marking_gaps;
  std::vector<MenuRect> occlusion_regions;  // Native-list gaps/corridors never dispatch.
  std::vector<MenuRect> native_columns;     // Complete per-column backdrop and hit bounds.
};

/** One pointer position per posted child ring. Empty for top-level or static layouts. */
using RadialCenters = std::unordered_map<std::string, std::array<float, 2>>;

/* Half-open layout bounds in the original WINDOW's logical coordinates. */
struct MenuBounds {
  float xmin, ymin, xmax, ymax;
  bool operator==(const MenuBounds &other) const = default;
};

/* Maximal empty rectangles for a drawing-only explanation. Bounds and obstacles
 * share the caller's coordinate system; touching edges do not overlap. Candidates
 * are stable, widest first, then tallest, then bottom/left. Full coverage returns
 * no candidates: callers must not fall back to covering a menu. */
std::vector<MenuBounds> menu_reason_regions(const MenuBounds &bounds,
                                          const std::vector<MenuBounds> &obstacles);

/* Logical pixel coordinates, bottom-left origin. All nodes require measured label widths.
 * open_path contains menu IDs, starting with a visible title (not a root row group).
 * {"center", mapped_menu_id, ...} explicitly anchors a configured menu at the central button;
 * this leading center is an anchor marker, not a parent node (even for {"center", "center"}).
 * Legacy offsets are accepted but ignored; every opened directory is complete.
 * No layout-only scrolling, paging or artificial Back items are generated.
 * The visible central button can extend inward at edges. Gesture origins remain caller-owned.
 * popup_origin optionally positions the view overlay without moving its retained first level.
 */
MenuLayout layout_menu(const MenuSnapshot &snapshot,
                       float width,
                       float height,
                       float center_x,
                       float center_y,
                       const std::vector<std::string> &open_path,
                       const std::unordered_map<std::string, int> &scroll_offsets,
                       const std::unordered_map<std::string, float> &label_widths,
                       const std::array<float, 2> *popup_origin = nullptr,
                       std::string_view tool_root = {},
                       const std::vector<std::string> &companion_path = {},
                       const RadialCenters &radial_centers = {});
/* Fit inside the unobscured bounds, then return every geometry vector in WINDOW coordinates.
 * Only layout anchors are clamped; the caller's real gesture/press origins remain unchanged. */
MenuLayout layout_menu_in_bounds(
    const MenuSnapshot &snapshot,
    const MenuBounds &bounds,
    float center_x,
    float center_y,
    const std::vector<std::string> &open_path,
    const std::unordered_map<std::string, int> &scroll_offsets,
    const std::unordered_map<std::string, float> &label_widths,
    const std::array<float, 2> *popup_origin = nullptr,
    std::string_view tool_root = {},
    const std::vector<std::string> &companion_path = {},
    const RadialCenters &radial_centers = {});
/* Compatibility bridge: complete menus always return zero and ignore stale page state. */
int menu_scroll_offset_transition(const MenuLayout &layout,
                                  std::string_view owner,
                                  int stored_offset,
                                  int delta,
                                  int item_count);
std::string hit_menu(const MenuLayout &layout, float x, float y);
/* Retraction must not occlude an active child target overlapping an ancestor center. */
std::string menu_return_target(const MenuLayout &layout, float x, float y);
/* Drawing only. The active tool ring's fitted center can differ from the gesture origin. */
std::optional<MenuBounds> tool_ring_marker(const MenuLayout &layout,
                                           const std::vector<std::string> &open_path,
                                           bool mouse_held);
/* Includes disabled/separator occlusion and preserves the exact visible occurrence/depth. */
const MenuRect *hit_menu_rect(const MenuLayout &layout, float x, float y);
/* A held pointer leaving a directional list for another direction resumes the same
 * visible ring. On success, old rectangle pointers are invalid. Hit-test again. */
bool retract_marking_list(MenuLayout &layout,
                          std::vector<std::string> &open_path,
                          float x,
                          float y,
                          const std::array<float, 2> *gesture_origin = nullptr);
/* Nearest displayed angular target, including disabled occlusion. Only provide an origin
 * for a blind stroke before the first paint of this layer. */
const MenuRect *nearest_marking_rect(const MenuLayout &layout, float x, float y,
                                    const std::array<float, 2> *gesture_origin = nullptr);
/* Current radial owner only; preserves visible/disabled/gap candidates. Never native lists.
 * Callers still own original-press cancellation and center-return state transitions. */
const MenuRect *hit_marking_menu_rect(const MenuLayout &layout, std::string_view owner,
                                    float x, float y,
                                    const std::array<float, 2> *gesture_origin = nullptr);
/* Before a personal page is drawn, a blind stroke ignores only its lower list.
 * The caller retains the original press dead zone and center-return handling. */
const MenuRect *hit_personal_direction(const MenuLayout &layout, std::string_view owner,
                                       float x, float y,
                                       const std::array<float, 2> *gesture_origin = nullptr);
bool hotbox_command_closes(std::string_view command);
/* Compact view labels used only when full labels and the Style tail cannot fit. */
std::string_view hotbox_view_short_label(std::string_view command);
}  // namespace blender::axismeld
