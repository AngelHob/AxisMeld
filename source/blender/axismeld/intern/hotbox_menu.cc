/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#include "AXM_hotbox_menu.hh"
#include "AXM_context_modeling.hh"

#include <algorithm>
#include <cmath>

namespace blender::axismeld {
std::vector<MenuBounds> menu_reason_regions(const MenuBounds &bounds,
                                          const std::vector<MenuBounds> &obstacles)
{
  const auto valid = [](const MenuBounds &rect) {
    return std::isfinite(rect.xmin) && std::isfinite(rect.ymin) &&
           std::isfinite(rect.xmax) && std::isfinite(rect.ymax) && rect.xmin < rect.xmax &&
           rect.ymin < rect.ymax;
  };
  const auto contains = [](const MenuBounds &outer, const MenuBounds &inner) {
    return outer.xmin <= inner.xmin && outer.ymin <= inner.ymin &&
           outer.xmax >= inner.xmax && outer.ymax >= inner.ymax;
  };
  if (!valid(bounds)) {
    return {};
  }
  std::vector<MenuBounds> clipped;
  for (const MenuBounds &obstacle : obstacles) {
    if (!valid(obstacle)) {
      return {};
    }
    const MenuBounds rect{std::max(bounds.xmin, obstacle.xmin),
                          std::max(bounds.ymin, obstacle.ymin),
                          std::min(bounds.xmax, obstacle.xmax),
                          std::min(bounds.ymax, obstacle.ymax)};
    if (!valid(rect) || std::any_of(clipped.begin(), clipped.end(), [&](const MenuBounds &other) {
          return contains(other, rect);
        })) {
      continue;
    }
    // Native block hulls contain their rows. Removing contained obstacles bounds
    // the search by visible blocks/rings instead of every individual menu entry.
    std::erase_if(clipped, [&](const MenuBounds &other) { return contains(rect, other); });
    clipped.push_back(rect);
  }
  std::vector<float> edges{bounds.xmin, bounds.xmax};
  for (const MenuBounds &rect : clipped) {
    edges.push_back(rect.xmin);
    edges.push_back(rect.xmax);
  }
  std::sort(edges.begin(), edges.end());
  edges.erase(std::unique(edges.begin(), edges.end()), edges.end());
  std::vector<MenuBounds> candidates;
  for (size_t left = 0; left + 1 < edges.size(); left++) {
    for (size_t right = left + 1; right < edges.size(); right++) {
      std::vector<std::pair<float, float>> occupied;
      for (const MenuBounds &rect : clipped) {
        if (rect.xmin < edges[right] && rect.xmax > edges[left]) {
          occupied.emplace_back(rect.ymin, rect.ymax);
        }
      }
      std::sort(occupied.begin(), occupied.end());
      float bottom = bounds.ymin;
      for (const auto &[ymin, ymax] : occupied) {
        if (ymin > bottom) {
          candidates.push_back({edges[left], bottom, edges[right], ymin});
        }
        bottom = std::max(bottom, ymax);
      }
      if (bottom < bounds.ymax) {
        candidates.push_back({edges[left], bottom, edges[right], bounds.ymax});
      }
    }
  }
  std::sort(candidates.begin(), candidates.end(), [](const MenuBounds &a, const MenuBounds &b) {
    const float aw = a.xmax - a.xmin, bw = b.xmax - b.xmin;
    const float ah = a.ymax - a.ymin, bh = b.ymax - b.ymin;
    if (aw != bw) { return aw > bw; }
    if (ah != bh) { return ah > bh; }
    if (a.ymin != b.ymin) { return a.ymin < b.ymin; }
    return a.xmin < b.xmin;
  });
  std::vector<MenuBounds> regions;
  for (const MenuBounds &candidate : candidates) {
    // A containing candidate is at least as wide/tall and was sorted first.
    if (std::none_of(regions.begin(), regions.end(), [&](const MenuBounds &region) {
          return contains(region, candidate);
        })) {
      regions.push_back(candidate);
    }
  }
  return regions;
}

MenuRadioState menu_radio_state(const MenuSnapshot &snapshot, const MenuNode &node)
{
  if ((node.kind == MenuKind::Command || node.kind == MenuKind::Disabled) && node.indicator == "radio") {
    return node.checked ? MenuRadioState::Selected : MenuRadioState::Unselected;
  }
  if (node.kind != MenuKind::Setting) {
    return MenuRadioState::None;
  }
  std::string_view current;
  const std::string transparency = std::to_string(snapshot.transparency);
  if (node.command == "style") {
    /* Maya's Hotbox Style entries are ordinary executable items, not radio choices. */
    return MenuRadioState::None;
  }
  if (node.command == "transparency") {
    current = transparency;
  }
  else if (node.command == "center.LEFTMOUSE") {
    current = snapshot.center_buttons[0];
  }
  else if (node.command == "center.MIDDLEMOUSE") {
    current = snapshot.center_buttons[1];
  }
  else if (node.command == "center.RIGHTMOUSE") {
    current = snapshot.center_buttons[2];
  }
  else {
    return MenuRadioState::None;
  }
  /* The snapshot parser represents a disabled (JSON null) button mapping as empty. */
  if (node.command.starts_with("center.") && current.empty()) {
    current = "none";
  }
  return node.value == current ? MenuRadioState::Selected : MenuRadioState::Unselected;
}

std::string menu_return_target(const MenuLayout &layout, const float x, const float y)
{
  if (!layout.supported) {
    return {};
  }
  // Nested rings can cover an ancestor center; do not turn a visible child into
  // an invisible Back target. Retained background rectangles do not block return.
  if (const MenuRect *hit = hit_menu_rect(layout, x, y)) {
    if (!hit->retained_only && hit->depth >= layout.hit_depth) {
      return {};
    }
  }
  for (auto item = layout.return_regions.rbegin(); item != layout.return_regions.rend(); ++item) {
    if (x >= item->x && x < item->x + item->width && y >= item->y && y < item->y + item->height) {
      return item->id;
    }
  }
  return {};
}
namespace {
constexpr float row_height = 38.0f;
constexpr float outer_height = 31.0f;
constexpr float outer_padding = 16.0f;
constexpr float gap = 5.0f;
// User-supplied Maya reference: ~87px of space beside a ~40px-high central button.
constexpr float center_gap = 2.2f * row_height;
constexpr float margin = 12.0f;
constexpr float padding = 40.0f;
constexpr float secondary_height = 24.0f;
constexpr float secondary_padding = 16.0f;
constexpr float secondary_gap = 4.0f;
constexpr float native_menu_padding = 40.0f;
constexpr float native_entry_padding = 60.0f;  // Native submenu icon/arrow and text padding.
constexpr float row_step = 38.0f;
constexpr float marking_height = 21.0f;

constexpr float sector_tangent = 0.41421356237f; /* tan(pi / 8). */

std::array<int, 2> compass(const float x, const float y)
{
  const auto sign = [](const float v) { return int(v > 0) - int(v < 0); };
  return {sign(x), sign(y)};
}

std::array<float, 2> marking_position(const float nx,
                                      const float ny,
                                      const float button_width,
                                      const float center_width)
{
  // The five Maya rows reserve space even for missing directions. Long labels
  // and their option cells extend outwards, never vertically.
  const float side = (button_width + center_width) / 2 + 8;
  return {nx == 0 ? 0 : std::copysign(side - (ny == 0 ? 0 : 16), nx),
          ny == 0 ? 0 : std::copysign(nx == 0 ? 55.0f : 29.0f, ny)};
}

bool interactive(const MenuNode &node)
{
  return node.enabled && node.kind != MenuKind::Disabled && node.kind != MenuKind::Separator;
}

bool mapping_list(const std::string &id)
{
  return id == "center.controls.buttons.leftmouse" ||
         id == "center.controls.buttons.middlemouse" || id == "center.controls.buttons.rightmouse";
}

bool native_list(const std::string &id)
{
  return id == "views.style" || id == "center.controls.style" || id == "center.controls.rows" ||
         id == "center.controls.transparency" || id == "center.controls.buttons" ||
         mapping_list(id);
}

bool native_list(const MenuNode &node)
{
  return node.kind == MenuKind::Menu && node.presentation != "radial" && node.id != "views";
}

float child_padding(const MenuNode &node)
{
  return (native_list(node) ? native_entry_padding : secondary_padding) +
         (node.kind != MenuKind::Menu && !node.children.empty() ? 24.0f : 0.0f);
}

const MenuNode *find_node(const std::vector<MenuNode> &nodes, const std::string &id)
{
  for (const MenuNode &node : nodes) {
    if (node.id == id) {
      return &node;
    }
    if (const MenuNode *found = find_node(node.children, id)) {
      return found;
    }
  }
  return nullptr;
}

bool valid_widths(const std::vector<MenuNode> &nodes,
                  const std::unordered_map<std::string, float> &widths)
{
  for (const MenuNode &node : nodes) {
    const auto width = widths.find(node.id);
    if (width == widths.end() || !std::isfinite(width->second) || width->second < 0 ||
        !valid_widths(node.children, widths))
    {
      return false;
    }
  }
  return true;
}

class LayoutBuilder {
 public:
  MenuLayout result{{}, true};
  const float width, height, center_x, center_y;
  const std::vector<std::string> &path;
  const std::unordered_map<std::string, int> &offsets;
  const std::unordered_map<std::string, float> &widths;
  const std::array<float, 2> *popup_origin;
  const RadialCenters &radial_centers;

  const MenuRect *rect(const std::string &id) const
  {
    for (auto item = result.rects.rbegin(); item != result.rects.rend(); ++item) {
      if (item->id == id) {
        return &*item;
      }
    }
    return nullptr;
  }

  void add(const MenuNode &node, float x, float y, float w, int depth)
  {
    const bool outer = !depth && node.id != "views" && !node.id.starts_with("center.");
    const float h = depth ? secondary_height : outer ? outer_height : row_height;
    result.rects.push_back({node.id, x, y + (outer ? (row_height - h) / 2 : 0),
                            w, h, depth, interactive(node)});
  }

  float native_row_width(const MenuNode &node, const float scale) const
  {
    const float padding = node.kind == MenuKind::Menu ? native_entry_padding : native_menu_padding;
    const float option = node.kind != MenuKind::Menu && !node.children.empty() ? 24.0f : 0.0f;
    return (widths.at(node.id) + padding + option) * scale;
  }

  static float native_row_height(const MenuNode &node, const float scale = 1.0f)
  {
    if (node.kind == MenuKind::Separator) {
      // Keep text headings at half a command row, independently of plain rules.
      return (node.label.empty() ? 6.0f : secondary_height * 0.5f) * scale;
    }
    return secondary_height * scale;
  }

  struct NativeColumn {
    int first, end;
    float height, width;
  };
  struct NativeColumns {
    std::vector<NativeColumn> columns;
    float width = 0, height = 0;
    float scale = 1.0f;
  };

  NativeColumns native_columns(const MenuNode &owner, const float room,
                               const float scale = 1.0f,
                               const bool narrowest = false) const
  {
    NativeColumns result;
    result.scale = scale;
    if (room < secondary_height * scale) { return result; }
    const int count = int(owner.children.size());
    const float gap_width = secondary_gap * scale;
    const float available = width - 2 * margin;
    for (const bool prefer_separator : {true, false}) {
      result.columns.clear();
      result.height = result.width = 0;
      for (int first = 0; first < count;) {
        int end = first, separator = -1;
        float used = 0, separator_height = 0;
        while (end < count && used + native_row_height(owner.children[end], scale) <= room) {
          const MenuNode &node = owner.children[end];
          const bool heading = node.kind == MenuKind::Separator && !node.label.empty();
          if (heading) {
            // A heading belongs with the first following action. Include intervening
            // headings/rules so a column never strands a section title at its foot.
            float group_height = native_row_height(node, scale);
            for (int next = end + 1; next < count; next++) {
              group_height += native_row_height(owner.children[next], scale);
              if (owner.children[next].kind != MenuKind::Separator) { break; }
            }
            if (used + group_height > room) { break; }
            if (used >= room / 2) {
              separator = end;
              separator_height = used;
            }
          }
          used += native_row_height(node, scale);
          if (node.kind == MenuKind::Separator && !heading && used >= room / 2) {
            separator = end + 1;
            separator_height = used;
          }
          end++;
        }
        if (end == first) { return {}; }
        if (prefer_separator && end < count && separator > first) {
          end = separator;
          used = separator_height;
        }
        float column_width = 0;
        for (int index = first; index < end; index++) {
          column_width = std::max(column_width, native_row_width(owner.children[index], scale));
        }
        if (column_width > available) { return {}; }
        result.width += (first ? gap_width : 0) + column_width;
        result.columns.push_back({first, end, used, column_width});
        result.height = std::max(result.height, used);
        first = end;
      }
      if (result.width <= available &&
          (!narrowest || result.columns.size() == 1 || count > 192)) {
        return result;
      }
      if (narrowest && count <= 192) { break; }
    }

    /* Two wide rows on opposite sides of a greedy break can fit in one column.
     * Retry small lists only for overflow or cascade clearance. Store the narrowest legal
     * partition of each prefix, keeping a heading and its first action together. */
    if (count > 192) { return {}; }
    struct Prefix {
      float total = 0;
      NativeColumn last{-1, 0, 0, 0};
    };
    std::vector<Prefix> best(count + 1);
    for (int first = 0; first < count; ++first) {
      if (first && best[first].last.first < 0) { continue; }
      const float start = best[first].total + (first ? gap_width : 0);
      float used = 0, widest = 0;
      bool heading = false, has_item = false;
      for (int i = first; i < count; ++i) {
        const MenuNode &node = owner.children[i];
        used += native_row_height(node, scale);
        if (used > room) { break; }
        widest = std::max(widest, native_row_width(node, scale));
        if (start + widest > available) { break; }
        if (node.kind == MenuKind::Separator) {
          heading |= !node.label.empty();
        }
        else {
          heading = false;
          has_item = true;
        }
        if (heading || !has_item) { continue; }
        Prefix &next = best[i + 1];
        if (next.last.first < 0 || start + widest < next.total) {
          next = {start + widest, {first, i + 1, used, widest}};
        }
      }
    }
    if (best[count].last.first < 0) { return {}; }
    result.columns.clear();
    result.height = 0;
    result.width = best[count].total;
    for (int end = count; end > 0; end = best[end].last.first) {
      result.columns.push_back(best[end].last);
      result.height = std::max(result.height, best[end].last.height);
    }
    std::reverse(result.columns.begin(), result.columns.end());
    return result;
  }

  void native_rows(const MenuNode &owner, const float x, const float top,
                   const NativeColumns &columns, const int depth, const bool companion)
  {
    float left = x;
    for (int column = 0; column < int(columns.columns.size()); column++) {
      const auto &range = columns.columns[column];
      float y = top;
      for (int index = range.first; index < range.end; index++) {
        const MenuNode &node = owner.children[index];
        const float h = native_row_height(node, columns.scale);
        y -= h;
        MenuRect item{node.id, left, y, range.width, h, depth, interactive(node)};
        item.native_menu = true;
        item.companion = companion;
        item.owner = owner.id;
        item.column = column;
        result.rects.push_back(std::move(item));
      }
      MenuRect block{"", left, y, range.width, top - y, depth, false};
      block.native_menu = true;
      block.companion = companion;
      block.owner = owner.id;
      block.column = column;
      result.native_columns.push_back(block);
      result.occlusion_regions.push_back(block);
      left += range.width + secondary_gap * columns.scale;
    }
    // Inter-column whitespace is spatially owned, not a passage to the ring below.
    if (columns.columns.size() > 1) {
      MenuRect hull{"", x, top - columns.height, columns.width, columns.height, depth, false};
      hull.owner = owner.id;
      hull.companion = companion;
      result.occlusion_regions.push_back(hull);
    }
  }

  void translate_active(const float dx, const float dy, const int min_depth = 1)
  {
    for (auto *rects : {&result.rects, &result.return_regions, &result.marking_gaps,
                       &result.occlusion_regions, &result.native_columns}) {
      for (MenuRect &item : *rects) {
        if (item.depth >= min_depth) { item.x += dx; item.y += dy; }
      }
    }
  }

  /* Append after all radial layout: ellipse rebuilding must never erase the companion. */
  void companion(const MenuNode &owner,
                 const std::vector<std::string> &companion_path,
                 const MenuRect *personal_center = nullptr)
  {
    if (owner.presentation != "list" || owner.children.empty()) { return; }
    const int base_depth = result.return_regions.empty() ? 1 : result.return_regions.back().depth;
    float left = width, right = 0, bottom = height, top = 0;
    for (const auto &item : result.rects) {
      if (item.depth > 0) {
        left = std::min(left, item.x); right = std::max(right, item.x + item.width);
        bottom = std::min(bottom, item.y); top = std::max(top, item.y + item.height);
      }
    }
    if (left > right) { result.supported = false; return; }
    if (personal_center) {
      // An asymmetric page can contain just a north button. Reserve the center
      // as well, and center the rows on the ring rather than its label extents.
      left = right = personal_center->x + personal_center->width / 2;
      bottom = std::min(bottom, personal_center->y);
      top = std::max(top, personal_center->y + personal_center->height / 2 + 12.0f);
    }
    else if (!result.return_regions.empty()) {
      // Sparse control menus (e.g. Lattice Point + Object Mode) have only
      // northern targets. Keep the whole cancel area clear of list actions.
      const MenuRect &center = result.return_regions.back();
      bottom = std::min(bottom, center.y);
    }
    /* Fit the complete list below the fixed ring before moving the ring.
     * When the pointer is near the bottom, find the least extra headroom
     * that can contain every row and still respect horizontal margins. */
    const float available = bottom - 2 * margin;
    auto columns = native_columns(owner, available, companion_menu_scale);
    if (columns.columns.empty()) {
      const float limit = height - 3 * margin - (top - bottom);
      columns = native_columns(owner, limit, companion_menu_scale);
      float low = std::max(0.0f, available);
      while (columns.height - low > 1.0f) {
        const float room = (low + columns.height) / 2;
        auto trial = native_columns(owner, room, companion_menu_scale);
        if (trial.columns.empty()) {
          low = room;
        }
        else {
          columns = std::move(trial);
        }
      }
    }
    if (columns.columns.empty()) { result.supported = false; return; }
    const float dy = std::max(0.0f, margin + columns.height + margin - bottom);
    if (top + dy > height - margin) { result.supported = false; return; }
    translate_active(0, dy, base_depth);
    bottom += dy;
    top += dy;
    const float cx = result.return_regions.empty() ? (left + right) / 2 :
                                                      result.return_regions.back().x +
                                                          result.return_regions.back().width / 2;
    const float x = std::clamp(cx - columns.width / 2,
                               margin, width - margin - columns.width);
    const float list_top = bottom - margin;
    native_rows(owner, x, list_top, columns, base_depth, true);
    result.occlusion_regions.push_back({"", x, list_top, columns.width,
                                        margin, base_depth, false});
    if (personal_center) {
      MenuRect &gap = result.occlusion_regions.back();
      gap.owner = owner.id;
      gap.companion = true;
      // Do not claim the shared border pixel of a visible direction.
      gap.height = std::nextafter(bottom, list_top) - list_top;
      return;
    }
    const MenuNode *parent = &owner;
    for (size_t index = 1; index < companion_path.size(); index++) {
      const MenuNode *child = find_node(parent->children, companion_path[index]);
      const MenuRect *anchor_ptr = rect(companion_path[index]);
      if (!child || child->kind != MenuKind::Menu || !interactive(*child) || !anchor_ptr) { break; }
      const MenuRect anchor = *anchor_ptr;
      float child_x, child_y;
      const auto child_columns = cascade_columns(
          *child, anchor, companion_menu_scale, true, child_x, child_y);
      if (child_columns.columns.empty()) { result.supported = false; return; }
      const float h = child_columns.height;
      const float child_w = child_columns.width;
      native_rows(*child, child_x, child_y + h, child_columns,
                  base_depth + int(index), true);
      // Keep native cascade transit spatially owned, including its disabled/empty areas.
      const float corridor_left = child_x >= anchor.x ? anchor.x + anchor.width : child_x + child_w;
      const float corridor_right = child_x >= anchor.x ? child_x : anchor.x;
      if (corridor_right >= corridor_left) {
        result.occlusion_regions.push_back({"", corridor_left - 1, std::min(child_y, anchor.y),
            corridor_right - corridor_left + 2,
            std::max(child_y + h, anchor.y + anchor.height) - std::min(child_y, anchor.y),
            base_depth + int(index), false});
      }
      parent = child;
    }
  }

  /* Decorate the completed layout. Never resize a column, move a command under
   * the pointer, or make a previously valid child cascade fail to fit. */
  void add_tear_lines(const MenuSnapshot &snapshot)
  {
    for (MenuRect &column : result.native_columns) {
      if (column.companion || column.column != 0 || column.owner.empty()) {
        continue;
      }
      const MenuNode *owner = find_node(snapshot.menus, column.owner);
      if (!owner || !owner->tear_off || !native_list(*owner) || !interactive(*owner)) {
        continue;
      }

      const float top = column.y + column.height;
      float room = std::min(10.0f, height - margin - top);
      for (const auto *items : {&result.rects, &result.return_regions, &result.marking_gaps,
                                &result.occlusion_regions})
      {
        for (const MenuRect &other : *items) {
          if (other.x < column.x + column.width && other.x + other.width > column.x &&
              other.y + other.height > top)
          {
            room = std::min(room, other.y - top);
          }
        }
      }
      if (room < 6.0f) {
        continue;
      }
      /* Keep the guarded popup origin clear, including when it lies just
       * outside an otherwise admissible list. */
      if (owner->id == "views.style") {
        const float ox = popup_origin ? (*popup_origin)[0] : center_x;
        const float oy = popup_origin ? (*popup_origin)[1] : center_y;
        const float dx = ox - std::clamp(ox, column.x, column.x + column.width);
        const float dy = oy - std::clamp(oy, top, top + room);
        if (dx * dx + dy * dy <= 12 * 12) {
          continue;
        }
      }

      const auto first = std::find_if(result.rects.begin(), result.rects.end(),
                                      [&](const MenuRect &item) {
                                        return item.native_menu && item.column == 0 &&
                                               item.owner == column.owner &&
                                               item.depth == column.depth;
                                      });
      if (first == result.rects.end()) {
        continue;
      }
      /* Insert before the first real row so its inclusive top edge wins ties.
       * The virtual ID must not shadow the real menu title in reverse lookups. */
      MenuRect grip{"@tear:" + column.owner, column.x, top, column.width, room, column.depth};
      grip.owner = column.owner;
      grip.native_menu = true;
      grip.tear_off = true;
      result.rects.insert(first, std::move(grip));
      column.height += room;
      for (MenuRect &block : result.occlusion_regions) {
        if (block.native_menu && block.owner == column.owner && block.column == 0 &&
            block.depth == column.depth)
        {
          block.height = column.height;
          break;
        }
      }
    }
  }

  void split_options(const MenuSnapshot &snapshot)
  {
    std::vector<MenuRect> cells;
    for (auto &item : result.rects) {
      const MenuNode *node = find_node(snapshot.menus, item.id);
      if (!node || node->kind == MenuKind::Menu || node->children.size() != 1) { continue; }
      const MenuNode &option = node->children[0];
      const float option_width = 24 * (item.companion ? companion_menu_scale : 1.0f);
      if (option.id != node->id + ".options" || item.width <= option_width) { continue; }
      MenuRect cell = item;
      item.width -= option_width;
      cell.id = option.id;
      cell.x = item.x + item.width;
      cell.width = option_width;
      cell.interactive = interactive(option);
      cell.direction_label = false;
      cell.option_box = true;
      cells.push_back(std::move(cell));
    }
    result.rects.insert(result.rects.end(), cells.begin(), cells.end());
  }

  bool oval_main(const MenuSnapshot &snapshot)
  {
    if (snapshot.style != "rows" || snapshot.rows.size() != 3 || snapshot.rows[0] != "common" ||
        snapshot.rows[1] != "pane" || snapshot.rows[2] != "modeling")
    {
      return false;
    }
    const MenuNode *common = find_node(snapshot.menus, "common");
    const MenuNode *pane = find_node(snapshot.menus, "pane");
    const MenuNode *central = find_node(snapshot.menus, "center");
    const MenuNode *modeling = find_node(snapshot.menus, "modeling");
    const MenuRect *anchor = rect("views");
    if (!common || !pane || !central || central->children.size() != 3 || !modeling ||
        modeling->children.size() < 2 || !anchor)
    {
      return false;
    }
    const MenuRect center = *anchor;
    const int split = (int(modeling->children.size()) + 1) / 2;
    std::array<std::vector<const MenuNode *>, 4> rows;
    for (const auto &node : common->children) {
      rows[0].push_back(&node);
    }
    for (const auto &node : pane->children) {
      rows[1].push_back(&node);
    }
    for (int i = 0; i < int(modeling->children.size()); i++) {
      rows[i < split ? 2 : 3].push_back(&modeling->children[i]);
    }
    const std::array<float, 4> taper = {0.72f, 0.92f, 0.92f, 0.64f};
    const std::array<float, 4> y_offset = {2 * row_step, row_step, -row_step, -2 * row_step};
    std::array<float, 4> natural{};
    const float widest_side = std::max(widths.at(central->children.front().id),
                                       widths.at(central->children.back().id));
    // Keep the two adjacent bands wider than the isolated center even with short labels.
    const float center_span = center.width + 2 * (center_gap + padding + widest_side);
    float span = (center_span + 2 * gap) / std::min(taper[1], taper[2]);
    for (int i = 0; i < 4; i++) {
      if (rows[i].empty()) {
        return false;
      }
      natural[i] = -gap;
      for (const MenuNode *node : rows[i]) {
        natural[i] += widths.at(node->id) + outer_padding + gap;
      }
      span = std::max(span, natural[i] / taper[i]);
    }
    // A real oval envelope around the invocation point. Compact/edge layouts retain the
    // complete wrapped rows below; never move the central hit target away from the press.
    if (center_x - span / 2 < margin || center_x + span / 2 > width - margin ||
        center.y - 2 * row_step < margin || center.y + 2 * row_step + row_height > height - margin)
    {
      return false;
    }
    const float left_width = widths.at(central->children.front().id) + padding;
    const float right_width = widths.at(central->children.back().id) + padding;
    add(central->children.front(), center.x - center_gap - left_width, center.y, left_width, 0);
    add(central->children.back(), center.x + center.width + center_gap, center.y, right_width, 0);
    for (int i = 0; i < 4; i++) {
      const float row_width = span * taper[i];
      const float extra = (row_width - natural[i]) / rows[i].size();
      float x = center_x - row_width / 2;
      for (const MenuNode *node : rows[i]) {
        const float w = widths.at(node->id) + outer_padding + extra;
        add(*node, x, center.y + y_offset[i], w, 0);
        x += w + gap;
      }
    }
    return true;
  }

  using MainRow = std::pair<const MenuNode *, std::vector<const MenuNode *>>;

  /* The center has already been added. Only publish a complete set of title rows. */
  bool fit_menu_sets(const std::vector<MainRow> &groups,
                     const float inset,
                     const float pad,
                     const float spacing,
                     const float pitch,
                     const bool share_lines)
  {
    const MenuRect *anchor = rect("views");
    if (!anchor) {
      return false;
    }
    struct Line {
      std::vector<MenuRect> items;
      float span = 0;
    };
    const float room = width - 2 * inset;
    std::vector<Line> lines;
    int upper = 0;
    for (const auto &[owner, titles] : groups) {
      const bool above = owner->id == "common" || owner->id == "pane";
      bool new_group = true;
      for (const MenuNode *title : titles) {
        const float w = widths.at(title->id) + pad;
        if (w > room) {
          return false;
        }
        const float between = new_group ? 2 * spacing : spacing;
        if (lines.empty() || (new_group && !share_lines) ||
            lines.back().span + between + w > room)
        {
          lines.emplace_back();
        }
        Line &line = lines.back();
        const float x = line.items.empty() ? 0 : line.span + between;
        const float h = pitch == row_step ? (owner->id == "center" ? row_height : outer_height) :
                                            pitch - spacing;
        line.items.push_back({title->id, x, 0, w, h, 0, interactive(*title)});
        line.span = x + w;
        new_group = false;
      }
      if (above) {
        upper = int(lines.size());
      }
    }

    /* Only the split between rows above and below the fixed anchor may move. A row
     * crossing the anchor stays in reading order even when its menu set wraps. */
    const int count = int(lines.size());
    const int below = int(std::clamp(anchor->y / pitch, 0.0f, float(count)));
    const float top = anchor->y + anchor->height;
    const int above = int(std::clamp((height - top) / pitch, 0.0f, float(count)));
    if (count > below + above) {
      return false;
    }
    const int split = std::clamp(upper, std::max(0, count - below), std::min(count, above));
    const float bottom = anchor->y;
    for (int i = 0; i < count; i++) {
      const float y = i < split ? top + (split - i - 1) * pitch : bottom - (i - split + 1) * pitch;
      const Line &line = lines[i];
      const float offset = std::clamp(center_x - line.span / 2, inset, width - inset - line.span);
      for (MenuRect item : line.items) {
        item.x += offset;
        item.y = y + (pitch - item.height) / 2;
        result.rects.push_back(std::move(item));
      }
    }
    return true;
  }

  std::vector<float> free_rows(const int count) const
  {
    std::vector<float> rows;
    const MenuRect *center = rect("views");
    const float origin = center ? center->y : center_y - row_height / 2;
    const float block_height = count * (row_height + gap) - gap;
    const float above = origin + row_height + gap;
    const float below = origin - gap - block_height;
    const bool above_fits = above + block_height <= height;
    const float bottom = above_fits && (center_y <= height / 2 || below < 0) ? above : below;
    if (bottom < 0 || bottom + block_height > height) {
      // Wider central separation can require a separate utility row in small panes.
      // If one side alone is too short, use free slots on both sides of the fixed anchor.
      for (int step = 1; step * row_step < height && int(rows.size()) < count; step++) {
        for (const float y : {origin + step * row_step, origin - step * row_step}) {
          if (y >= margin && y + row_height <= height - margin && int(rows.size()) < count) {
            rows.push_back(y);
          }
        }
      }
      if (int(rows.size()) != count) {
        return {};
      }
      std::sort(rows.begin(), rows.end(), std::greater<float>());
      return rows;
    }
    for (int i = count - 1; i >= 0; i--) {
      rows.push_back(bottom + i * (row_height + gap));
    }
    return rows;
  }

  void row(const MenuNode & /*owner*/, const std::vector<const MenuNode *> &nodes, float y)
  {
    if (nodes.empty()) {
      return;
    }
    float total = -gap;
    for (const MenuNode *node : nodes) {
      total += widths.at(node->id) + outer_padding + gap;
    }
    if (total > width - 2 * margin || y < 0) {
      result.supported = false;
      return;
    }
    float x = std::clamp(center_x - total / 2, margin, width - margin - total);
    for (const MenuNode *node : nodes) {
      const float w = widths.at(node->id) + outer_padding;
      add(*node, x, y, w, 0);
      x += w + gap;
    }
  }

  struct EllipseItem {
    const MenuNode *node;
    std::string id;
    float width, nx, ny;
    bool enabled, direction = false;
  };

  bool ellipse(const MenuNode &owner,
               const MenuRect &anchor,
               const int depth,
               const std::vector<EllipseItem> &items,
               const float reference_width,
               const MenuNode *tail = nullptr,
               const bool view_ring = false,
               const bool compact = false)
  {
    const float center_width = anchor.width;
    const float center_height = view_ring && !compact && owner.presentation != "radial" ?
                                    row_height :
                                    secondary_height;
    float button_width = reference_width;
    for (const EllipseItem &item : items) {
      if (item.node) {
        button_width = std::max(button_width, item.width);
      }
    }
    std::vector<MenuRect> local;
    float left = 0, right = 0, bottom = 0, top = 0;
    bool found = false;
    // The ratio fixes a horizontal ellipse. Grow radii, never shrink target sizes.
    for (float ry = 24; ry < height; ry += 1) {
      // Tool rings keep native submenu text/arrow padding; a slightly rounder ellipse
      // fits their full labels in small panes without narrowing the actual buttons.
      const float rx = 1.7f * ry;
      local.clear();
      const MenuRect center = {"@back:" + owner.id,
                               -center_width / 2,
                               -center_height / 2,
                               center_width,
                               center_height,
                               depth};
      local.push_back(center);
      bool clear = true;
      left = center.x;
      right = center.x + center.width;
      bottom = center.y;
      top = center.y + center.height;
      for (const EllipseItem &item : items) {
        const bool tool_ring = owner.presentation == "radial";
        const float fit_width = tool_ring ? std::max(84.0f, item.width) :
                                           item.node ? button_width : item.width;
        const float h = view_ring ? marking_height : secondary_height;
        const auto position = marking_position(
            item.nx, item.ny, tool_ring ? fit_width : button_width, center_width);
        const float px = view_ring ? position[0] : item.nx * rx;
        const float py = view_ring ? position[1] : item.ny * ry;
        const MenuRect candidate{item.id,
                                 px - fit_width / 2,
                                 py - h / 2,
                                 fit_width,
                                 h,
                                 depth,
                                 item.enabled,
                                 item.direction,
                                 compact};
        for (const MenuRect &other : local) {
          // The center is an invisible return target. Views overlays its parent.
          if (view_ring && &other == &local.front()) {
            continue;
          }
          clear &= candidate.x + candidate.width + secondary_gap <= other.x ||
                   other.x + other.width + secondary_gap <= candidate.x ||
                   candidate.y + candidate.height + secondary_gap <= other.y ||
                   other.y + other.height + secondary_gap <= candidate.y;
        }
        local.push_back(candidate);
        local.back().compass = compass(item.nx, item.ny);
        left = std::min(left, candidate.x);
        right = std::max(right, candidate.x + candidate.width);
        bottom = std::min(bottom, candidate.y);
        top = std::max(top, candidate.y + candidate.height);
      }
      if (tail) {
        const float w = widths.at(tail->id) + child_padding(*tail);
        local.push_back({tail->id,
                         -w / 2,
                         bottom - secondary_gap - secondary_height,
                         w,
                         secondary_height,
                         depth});
        bottom = local.back().y;
        left = std::min(left, -w / 2);
        right = std::max(right, w / 2);
      }
      if (right - left > width - 2 * margin || top - bottom > height - 2 * margin) {
        break;
      }
      if (clear) {
        found = true;
        break;
      }
      if (view_ring) {
        break;  // Fixed row geometry cannot improve by growing legacy radii.
      }
    }
    if (!found) {
      return false;
    }
    const float cx = std::clamp(
        anchor.x + anchor.width / 2, margin - left, width - margin - right);
    const float cy = std::clamp(
        anchor.y + anchor.height / 2, margin - bottom, height - margin - top);
    if (view_ring) {
      const float return_width = center_width + 16;
      const float return_height = compact ? 32 : owner.presentation == "radial" ? 40 : 46;
      result.return_regions.push_back({owner.id,
                                       cx - return_width / 2,
                                       cy - return_height / 2,
                                       return_width,
                                       return_height,
                                       depth});
    }
    // Ordinary directories retain one active ring and explicit Back/page navigation.
    // The root remains a draw-only background; the Views ring has no center control.
    const bool subring = owner.presentation == "radial" && result.return_regions.size() > 1;
    std::erase_if(result.rects, [subring](const MenuRect &item) { return subring || item.depth > 0; });
    result.marking_gaps.clear();
    result.occlusion_regions.clear();
    result.native_columns.clear();
    for (int i = view_ring ? 1 : 0; i < int(local.size()); i++) {
      MenuRect item = local[i];
      item.x += cx;
      item.y += cy;
      item.native_menu = native_list(item.id);
      if (const MenuNode *node = find_node(owner.children, item.id)) {
        item.native_menu |= native_list(*node);
      }
      item.native_menu_standalone = item.native_menu;
      result.rects.push_back(item);
    }
    return true;
  }

  NativeColumns cascade_columns(const MenuNode &owner,
                                const MenuRect &anchor,
                                const float scale,
                                const bool exclude_origin,
                                float &x,
                                float &y) const
  {
    MenuRect parent = anchor;
    for (const MenuRect &column : result.native_columns) {
      if (column.owner == anchor.owner && column.depth == anchor.depth &&
          column.companion == anchor.companion && !anchor.owner.empty())
      {
        const float right = std::max(parent.x + parent.width, column.x + column.width);
        const float top = std::max(parent.y + parent.height, column.y + column.height);
        parent.x = std::min(parent.x, column.x);
        parent.y = std::min(parent.y, column.y);
        parent.width = right - parent.x;
        parent.height = top - parent.y;
      }
    }
    /* Continue a left-opening cascade toward the free edge. Reversing
     * unconditionally here used to lay the third menu over its grandparent. */
    bool prefer_left = false;
    if (anchor.native_menu && !anchor.owner.empty()) {
      for (const MenuRect &column : result.native_columns) {
        if (column.depth + 1 == anchor.depth && column.companion == anchor.companion &&
            std::abs(parent.x + parent.width - column.x) < 0.5f &&
            parent.y < column.y + column.height && parent.y + parent.height > column.y)
        {
          prefer_left = true;
          break;
        }
      }
    }
    const float origin_x = popup_origin ? (*popup_origin)[0] : center_x;
    const float origin_y = popup_origin ? (*popup_origin)[1] : center_y;
    const float full = height - 2 * margin;
    const auto position = [&](const NativeColumns &columns, const bool allow_cover) {
      const float w = columns.width, h = columns.height;
      const float right = width - margin - w, top = height - margin - h;
      if (right < margin || top < margin) { return false; }
      const float aligned_x = std::clamp(anchor.x, margin, right);
      const float aligned_y = std::clamp(anchor.y + anchor.height - h, margin, top);
      const auto place = [&](const float px, const float py) {
        if (px < margin || py < margin || px > right || py > top) { return false; }
        if (exclude_origin) {
          const float dx = origin_x - std::clamp(origin_x, px, px + w);
          const float dy = origin_y - std::clamp(origin_y, py, py + h);
          if (dx * dx + dy * dy <= 12 * 12) { return false; }
        }
        x = px;
        y = py;
        return true;
      };

      /* Preserve the whole parent first. If only the immediate row can remain
       * exposed, attach to that row before considering a remote corner. */
      const MenuRect &obstacle = allow_cover ? anchor : parent;
      const float left_x = obstacle.x - w, right_x = obstacle.x + obstacle.width;
      for (const float px : {prefer_left ? left_x : right_x, prefer_left ? right_x : left_x}) {
        for (const float py : {aligned_y, margin, top}) {
          if (place(px, py)) { return true; }
        }
      }
      for (const float py : {obstacle.y + obstacle.height, obstacle.y - h}) {
        for (const float px : {aligned_x, margin, right}) {
          if (place(px, py)) { return true; }
        }
      }
      if (!allow_cover) { return false; }
      for (const float py : {margin, top}) {
        for (const float px : {margin, right}) {
          const bool covers = px < anchor.x + anchor.width && px + w > anchor.x &&
                              py < anchor.y + anchor.height && py + h > anchor.y;
          if ((!covers || anchor.depth == 0) && place(px, py)) { return true; }
        }
      }
      return false;
    };

    /* A shorter list can clear the parent above or below. Try the actual
     * clearances, including the origin guard, instead of guessing every 6 px.
     * Keep the original height choice first and never reorder the rows. */
    for (const bool allow_cover : {false, true}) {
      const MenuRect &obstacle = allow_cover ? anchor : parent;
      std::array<float, 5> rooms = {full,
                                    height - margin - (obstacle.y + obstacle.height),
                                    obstacle.y - margin,
                                    exclude_origin ? origin_y - margin - 13.0f : 0.0f,
                                    exclude_origin ? height - margin - origin_y - 13.0f : 0.0f};
      std::sort(rooms.rbegin(), rooms.rend());
      float previous = -1;
      for (const float room : rooms) {
        if (room > full || room == previous || room < secondary_height * scale) { continue; }
        previous = room;
        auto columns = native_columns(owner, room, scale);
        if (columns.columns.empty()) { continue; }
        if (position(columns, allow_cover)) { return columns; }
        if (columns.columns.size() > 1 && owner.children.size() <= 192) {
          auto compact = native_columns(owner, room, scale, true);
          if (!compact.columns.empty() && position(compact, allow_cover)) { return compact; }
        }
      }
    }
    return {};
  }

  void popup(const MenuNode &owner,
             const MenuRect anchor,
             const int depth,
             const std::string &next)
  {
    if (owner.children.empty()) {
      return;
    }
    if (owner.presentation == "radial") {
      constexpr float d = 0.70710678118f;
      const std::unordered_map<std::string, std::array<float, 2>> directions = {{"N", {0, 1}},
                                                                                {"NE", {d, d}},
                                                                                {"E", {1, 0}},
                                                                                {"SE", {d, -d}},
                                                                                {"S", {0, -1}},
                                                                                {"SW", {-d, -d}},
                                                                                {"W", {-1, 0}},
                                                                                {"NW", {-d, d}}};
      std::vector<EllipseItem> items;
      const bool personal = personal_marking_branch(owner.id);
      int rows = 0;
      for (const MenuNode &node : owner.children) {
        if (personal && node.direction.empty()) {
          rows++;
          if (items.empty() || rows > 8 || node.id != owner.id + ".row" + std::to_string(rows) ||
              !node.children.empty() ||
              (node.kind != MenuKind::Command && node.kind != MenuKind::Separator))
          {
            result.supported = false;
            return;
          }
          continue;
        }
        if (rows) {
          result.supported = false;
          return;
        }
        const auto direction = directions.find(node.direction);
        if (direction == directions.end()) {
          result.supported = false;
          return;
        }
        items.push_back({&node,
                         node.id,
                         widths.at(node.id) +
                             (node.kind == MenuKind::Menu ? 36.0f : secondary_padding) +
                             (node.kind != MenuKind::Menu && !node.children.empty() ? 24.0f : 0.0f),
                         direction->second[0],
                         direction->second[1],
                         interactive(node),
                         true});
      }
      // Match the actual Views center, not the width of the directory that opened
      // this ring. A 24px center with the same side padding leaves only 8px between
      // diagonal rows. Keep the gesture origin and vertical spacing unchanged.
      const auto reference = widths.find("views");
      if (reference == widths.end() || !std::isfinite(reference->second) ||
          reference->second < 0.0f)
      {
        result.supported = false;
        return;
      }
      const float center_width = reference->second + padding;
      MenuRect ring_anchor = anchor;
      ring_anchor.x += (anchor.width - center_width) / 2;
      ring_anchor.y += (anchor.height - 24) / 2;
      ring_anchor.width = center_width;
      ring_anchor.height = 24;
      // A branch can also open from an ordinary list or a mapped Space button.
      if (const auto posted = radial_centers.find(owner.id); posted != radial_centers.end()) {
        const auto &point = posted->second;
        if (!std::isfinite(point[0]) || !std::isfinite(point[1])) {
          result.supported = false;
          return;
        }
        ring_anchor.x = point[0] - ring_anchor.width / 2;
        ring_anchor.y = point[1] - ring_anchor.height / 2;
      }
      result.supported &= ellipse(owner, ring_anchor, depth, items, 0, nullptr, true);
      if (result.supported) {
        // Record omitted slots for blind strokes and explicitly reserved directions.
        // They never influence fitting or become visible buttons.
        const auto &center = result.return_regions.back();
        for (const auto &[direction, vector] : directions) {
          if (std::any_of(owner.children.begin(), owner.children.end(), [&](const MenuNode &node) {
                return node.direction == direction;
              })) {
            continue;
          }
          const float w = 84;
          const auto position = marking_position(vector[0], vector[1], w, center_width);
          result.marking_gaps.push_back({"@gap:" + owner.id + ":" + direction,
                                         center.x + center.width / 2 + position[0] - w / 2,
                                         center.y + center.height / 2 + position[1] - marking_height / 2,
                                         w, marking_height, depth, false, true});
          result.marking_gaps.back().compass = compass(vector[0], vector[1]);
        }
        if (rows && next.empty()) {
          // Only the posted page owns a list. Never size an ancestor around
          // rows that will disappear when the next ellipse replaces it.
          MenuNode list{};
          list.id = owner.id;
          list.kind = MenuKind::Menu;
          list.presentation = "list";
          list.children.assign(owner.children.end() - rows, owner.children.end());
          companion(list, {}, &center);
        }
      }
      return;
    }
    if (owner.id == "views") {
      const MenuNode *style = find_node(owner.children, "views.style");
      if (!style) {
        result.supported = false;
        return;
      }
      constexpr float diagonal = 0.70710678118f;
      const std::array<std::pair<const char *, std::array<float, 2>>, 8> directions = {{
          {"views.perspective", {0, 1}},
          {"views.side", {1, 0}},
          {"views.front", {0, -1}},
          {"views.top", {-1, 0}},
          {"views.left", {-diagonal, diagonal}},
          {"views.back", {-diagonal, -diagonal}},
          {"views.bottom", {diagonal, -diagonal}},
          {"views.camera", {diagonal, diagonal}},
      }};
      std::vector<EllipseItem> items;
      for (const auto &[id, position] : directions) {
        if (const MenuNode *node = find_node(owner.children, id)) {
          items.push_back({node,
                           id,
                           widths.at(id) + secondary_padding,
                           position[0],
                           position[1],
                           interactive(*node),
                           true});
        }
      }
      if (ellipse(owner, anchor, depth, items, 0, style, true)) {
        if (!find_node(owner.children, "views.camera")) {
          for (const MenuRect &item : result.rects) {
            if (item.id == "views.left") {
              const MenuRect &center = result.return_regions.back();
              MenuRect empty = item;
              empty.id = "views.camera";
              empty.compass = {1, 1};
              empty.x = 2 * (center.x + center.width / 2) - item.x - item.width;
              empty.interactive = false;
              result.marking_gaps.push_back(empty);
              break;
            }
          }
        }
        return;
      }
      // Small panes retain the established seven-direction gestures, not tiny targets.
      std::erase_if(items, [](const EllipseItem &item) { return item.id == "views.camera"; });
      for (EllipseItem &item : items) {
        const auto short_width = widths.find("@compact:" + item.id);
        if (short_width != widths.end()) {
          item.width = short_width->second + secondary_padding;
        }
      }
      result.supported &= items.size() == 7 &&
                          (ellipse(owner, anchor, depth, items, 0, style, true, true) ||
                           ellipse(owner, anchor, depth, items, 0, nullptr, true, true));
      if (result.supported) {
        for (const MenuRect &item : result.rects) {
          if (item.id == "views.left") {
            const MenuRect &center = result.return_regions.back();
            MenuRect empty = item;
            empty.id = "views.camera";
            empty.compass = {1, 1};
            empty.x = 2 * (center.x + center.width / 2) - item.x - item.width;
            empty.interactive = false;
            result.marking_gaps.push_back(empty);
            break;
          }
        }
      }
      return;
    }
    float x, y;
    const auto columns = cascade_columns(owner, anchor, 1.0f, owner.id == "views.style", x, y);
    if (!columns.columns.empty()) {
      native_rows(owner, x, y + columns.height, columns, depth, false);
      return;
    }
    result.supported = false;
  }

};
}  // namespace

MenuLayout layout_menu_in_bounds(
    const MenuSnapshot &snapshot,
    const MenuBounds &bounds,
    const float center_x,
    const float center_y,
    const std::vector<std::string> &open_path,
    const std::unordered_map<std::string, int> &scroll_offsets,
    const std::unordered_map<std::string, float> &label_widths,
    const std::array<float, 2> *popup_origin,
    const std::string_view tool_root,
    const std::vector<std::string> &companion_path,
    const RadialCenters &radial_centers)
{
  if (!std::isfinite(bounds.xmin) || !std::isfinite(bounds.ymin) ||
      !std::isfinite(bounds.xmax) || !std::isfinite(bounds.ymax) ||
      bounds.xmax <= bounds.xmin || bounds.ymax <= bounds.ymin ||
      !std::isfinite(center_x) || !std::isfinite(center_y) ||
      (popup_origin && (!std::isfinite((*popup_origin)[0]) ||
                        !std::isfinite((*popup_origin)[1]))))
  {
    return {{}, false};
  }
  const float width = bounds.xmax - bounds.xmin;
  const float height = bounds.ymax - bounds.ymin;
  std::array<float, 2> local_origin;
  if (popup_origin) {
    local_origin = {(*popup_origin)[0] - bounds.xmin,
                    (*popup_origin)[1] - bounds.ymin};
  }
  RadialCenters local_centers;
  for (const auto &[key, point] : radial_centers) {
    local_centers[key] = {point[0] - bounds.xmin, point[1] - bounds.ymin};
  }
  auto layout = layout_menu(snapshot,
                            width,
                            height,
                            std::clamp(center_x - bounds.xmin, 0.0f, width),
                            std::clamp(center_y - bounds.ymin, 0.0f, height),
                            open_path,
                            scroll_offsets,
                            label_widths,
                            popup_origin ? &local_origin : nullptr,
                            tool_root,
                            companion_path,
                            local_centers);
  if (!layout.supported) {
    return {{}, false};
  }
  for (auto *rects : {&layout.rects, &layout.return_regions, &layout.marking_gaps,
                      &layout.occlusion_regions, &layout.native_columns}) {
    for (MenuRect &rect : *rects) {
      rect.x += bounds.xmin;
      rect.y += bounds.ymin;
    }
  }
  return layout;
}

MenuLayout layout_menu(const MenuSnapshot &snapshot,
                       const float width,
                       const float height,
                       const float center_x,
                       const float center_y,
                       const std::vector<std::string> &open_path,
                       const std::unordered_map<std::string, int> &scroll_offsets,
                       const std::unordered_map<std::string, float> &label_widths,
                       const std::array<float, 2> *popup_origin,
                       const std::string_view tool_root,
                       const std::vector<std::string> &companion_path,
                       const RadialCenters &radial_centers)
{
  if (!std::isfinite(width) || !std::isfinite(height) || !std::isfinite(center_x) ||
      !std::isfinite(center_y) || width < 340 || height < 200 || center_x < 0 ||
      center_x > width || center_y < 0 || center_y > height ||
      !valid_widths(snapshot.menus, label_widths))
  {
    return {{}, false};
  }
  const bool central_path = !open_path.empty() && open_path.front() == "center";
  if (central_path) {
    const MenuNode *target = open_path.size() > 1 ? find_node(snapshot.menus, open_path[1]) :
                                                    nullptr;
    const bool zone = target && popup_origin && snapshot.style != "center" &&
                      ((target->presentation == "radial" && hotbox_zone_root(target->id)) ||
                       (target->id == "views" && !snapshot.zone_buttons.empty()));
    if (!target || target->kind != MenuKind::Menu || !interactive(*target) ||
        (!zone && std::find(snapshot.center_buttons.begin(), snapshot.center_buttons.end(),
                            target->id) == snapshot.center_buttons.end()))
    {
      return {{}, false};
    }
  }
  // A central invocation does not scroll a duplicate title into view on its ordinary main row.
  const std::vector<std::string> row_path = central_path ? std::vector<std::string>{} : open_path;
  LayoutBuilder build{{{}, true},
                      width,
                      height,
                      center_x,
                      center_y,
                      row_path,
                      scroll_offsets,
                      label_widths,
                      popup_origin,
                      radial_centers};
  if (!tool_root.empty()) {
    const MenuNode *node = find_node(snapshot.menus, std::string(tool_root));
    if (!node || node->presentation != "radial" || open_path.empty() ||
        open_path.front() != tool_root)
    {
      return {{}, false};
    }
    MenuRect anchor{node->id, center_x - 12, center_y - 12, 24, 24, 0};
    for (int index = 0; index < int(open_path.size()); index++) {
      if (index) {
        node = find_node(node->children, open_path[index]);
        const MenuRect *found = build.rect(open_path[index]);
        if (!node || !found || node->kind != MenuKind::Menu || !interactive(*node)) {
          break;
        }
        anchor = *found;
      }
      build.popup(
          *node, anchor, index + 1, index + 1 < int(open_path.size()) ? open_path[index + 1] : "");
    }
    if (!build.result.supported) {
      return {{}, false};
    }
    build.result.hit_depth = 1;
    int native_depth = 0;
    for (const MenuRect &item : build.result.rects) {
      if (item.native_menu && !item.native_menu_standalone) {
        native_depth = std::max(native_depth, item.depth);
      }
    }
    for (MenuRect &item : build.result.rects) {
      item.retained_only = item.depth < native_depth &&
                           (!item.native_menu || item.native_menu_standalone) &&
                           std::find(open_path.begin(), open_path.end(), item.id) ==
                               open_path.end();
    }
    if (const auto companion_id = active_companion_root(open_path); !companion_id.empty()) {
      if (const MenuNode *companion = find_node(snapshot.menus, std::string(companion_id))) {
        build.companion(*companion,
            !companion_path.empty() && companion_path.front() == companion_id ? companion_path :
                                                                               std::vector<std::string>{});
      }
    }
    if (!build.result.supported) { return {{}, false}; }
    build.split_options(snapshot);
    return build.result;
  }
  if (const MenuNode *center = find_node(snapshot.menus, "views")) {
    const float w = label_widths.at(center->id) + padding;
    if (w > width || row_height > height) {
      return {{}, false};
    }
    build.add(*center,
              std::clamp(center_x - w / 2, 0.0f, width - w),
              std::clamp(center_y - row_height / 2, 0.0f, height - row_height),
              w,
              0);
  }
  if (!build.oval_main(snapshot)) {
    const bool extended = snapshot.style == "rows" &&
                          std::any_of(snapshot.rows.begin(), snapshot.rows.end(), [](const auto &id) {
                            return id != "common" && id != "pane" && id != "modeling";
                          });
    bool normal_rows = true;
    if (const MenuRect *anchor = build.rect("views")) {
      const MenuNode *central = find_node(snapshot.menus, "center");
      if (central && central->children.size() == 3 && snapshot.style == "rows") {
        normal_rows = anchor->x - center_gap - label_widths.at(central->children.front().id) -
                              padding >=
                          margin &&
                      anchor->x + anchor->width + center_gap +
                              label_widths.at(central->children.back().id) + padding <=
                          width - margin;
      }
      if (snapshot.style == "rows" && !extended) {
        for (const std::string &row : snapshot.rows) {
          const float y = anchor->y + (row == "common" ? 2 * row_step :
                                       row == "pane"   ? row_step :
                                                         -row_step);
          normal_rows &= y >= 0 && y + row_height <= height;
        }
      }
    }
    std::vector<LayoutBuilder::MainRow> rows;
    for (const MenuNode &group : snapshot.menus) {
      const bool central = group.id == "center";
      if (!central &&
          (snapshot.style != "rows" ||
           std::find(snapshot.rows.begin(), snapshot.rows.end(), group.id) == snapshot.rows.end()))
      {
        continue;
      }
      if (central && snapshot.style != "rows") {
        continue;
      }
      std::vector<const MenuNode *> nodes;
      for (const MenuNode &node : group.children) {
        if (node.id != "views") {
          nodes.push_back(&node);
        }
      }
      if (normal_rows && central && nodes.size() == 2) {
        // Keep the normal three-button central row whenever the fixed anchor leaves room.
        if (const MenuRect *anchor = build.rect("views")) {
          const MenuRect center = *anchor;
          const float left_width = label_widths.at(nodes[0]->id) + padding;
          const float right_width = label_widths.at(nodes[1]->id) + padding;
          if (center.x - center_gap - left_width >= margin &&
              center.x + center.width + center_gap + right_width <= width - margin)
          {
            build.add(*nodes[0], center.x - center_gap - left_width, center.y, left_width, 0);
            build.add(*nodes[1], center.x + center.width + center_gap, center.y, right_width, 0);
            continue;
          }
        }
      }
      if (!nodes.empty()) {
        rows.push_back({&group, std::move(nodes)});
      }
    }
    if (extended) {
      if (!build.fit_menu_sets(rows, margin, outer_padding, gap, row_step, false) &&
          !build.fit_menu_sets(rows, 5, 8, 3, secondary_height + 3, false) &&
          !build.fit_menu_sets(rows, 3, 6, 2, secondary_height + 2, true) &&
          !build.fit_menu_sets(rows, 2, 4, 2, 22, true))
      {
        return {{}, false};
      }
    }
    else {
      // Preserve every main title. Overflow wraps to additional complete title rows,
      // never to a hidden group shell or a spatial page.
      std::vector<std::pair<const MenuNode *, std::vector<const MenuNode *>>> wrapped_rows;
      for (const auto &[owner, nodes] : rows) {
        std::vector<const MenuNode *> line;
        float used = 0;
        for (const MenuNode *node : nodes) {
          const float item_width = label_widths.at(node->id) + outer_padding;
          if (item_width > width - 2 * margin) { return {{}, false}; }
          if (!line.empty() && used + gap + item_width > width - 2 * margin) {
            wrapped_rows.push_back({owner, std::move(line)});
            line.clear();
            used = 0;
            normal_rows = false;
          }
          used += (line.empty() ? 0 : gap) + item_width;
          line.push_back(node);
        }
        if (!line.empty()) { wrapped_rows.push_back({owner, std::move(line)}); }
      }
      rows = std::move(wrapped_rows);
      std::vector<float> row_positions;
      if (normal_rows) {
        const MenuRect *center = build.rect("views");
        const float row_origin = center ? center->y : center_y - row_height / 2;
        for (const auto &row : rows) {
          row_positions.push_back(row_origin + (row.first->id == "common" ? 2 * row_step :
                                                row.first->id == "pane"   ? row_step :
                                                                            -row_step));
        }
      }
      else {
        row_positions = build.free_rows(int(rows.size()));
      }
      if (row_positions.size() != rows.size()) {
        return {{}, false};
      }
      for (int i = 0; i < int(rows.size()); i++) {
        build.row(*rows[i].first, rows[i].second, row_positions[i]);
      }
    }
  }
  const MenuNode *previous = nullptr;
  const int first = central_path ? 1 : 0;
  for (int index = first; index < int(open_path.size()); index++) {
    const MenuNode *node = previous ? find_node(previous->children, open_path[index]) :
                                      find_node(snapshot.menus, open_path[index]);
    const MenuRect *anchor = build.rect(central_path && index == first ? "views" :
                                                                         open_path[index]);
    if (!node || !anchor || !interactive(*node) || node->kind != MenuKind::Menu) {
      break;
    }
    MenuRect popup_anchor = *anchor;
    if (popup_origin && (node->id == "views" ||
                         (central_path && index == first && node->id.starts_with("zone.")))) {
      popup_anchor.x = (*popup_origin)[0] - anchor->width / 2;
      popup_anchor.y = (*popup_origin)[1] - anchor->height / 2;
    }
    build.popup(*node,
                popup_anchor,
                index - first + 1,
                index + 1 < int(open_path.size()) ? open_path[index + 1] : "");
    previous = node;
  }
  if (!build.result.supported) {
    build.result.rects.clear();
    build.result.native_scroll_bounds.clear();
  }
  else if (std::any_of(build.result.rects.begin(),
                       build.result.rects.end(),
                       [](const MenuRect &item) { return item.depth > 0; }))
  {
    // Retain the first-level background without allowing it to steal a secondary gesture.
    build.result.hit_depth = 1;
    int native_depth = 0;
    for (const MenuRect &item : build.result.rects) {
      if (item.native_menu && !item.native_menu_standalone) {
        native_depth = std::max(native_depth, item.depth);
      }
    }
    for (MenuRect &item : build.result.rects) {
      // A retained marking ring must not steal a gesture heading into a native cascade.
      // Keep the active anchors, native sibling rows and explicit Back navigation available.
      item.retained_only = item.depth > 0 && item.depth < native_depth &&
                           (!item.native_menu || item.native_menu_standalone) &&
                           !item.id.starts_with("@back:") &&
                           std::find(open_path.begin(), open_path.end(), item.id) ==
                               open_path.end();
    }
  }
  if (const auto companion_id = active_companion_root(open_path); !companion_id.empty()) {
    if (const MenuNode *companion = find_node(snapshot.menus, std::string(companion_id))) {
      build.companion(*companion,
          !companion_path.empty() && companion_path.front() == companion_id ? companion_path :
                                                                             std::vector<std::string>{});
    }
  }
  if (!build.result.supported) { return {{}, false}; }
  build.split_options(snapshot);
  build.add_tear_lines(snapshot);
  return build.result;
}

int menu_scroll_offset_transition(const MenuLayout & /*layout*/,
                                  const std::string_view /*owner*/,
                                  const int /*stored_offset*/,
                                  const int /*delta*/,
                                  const int /*item_count*/)
{
  return 0;  // Compatibility only: complete menus have no spatial pages.
}

std::string hit_menu(const MenuLayout &layout, const float x, const float y)
{
  const MenuRect *hit = hit_menu_rect(layout, x, y);
  return hit && hit->interactive ? hit->id : "";
}

const MenuRect *hit_menu_rect(const MenuLayout &layout, const float x, const float y)
{
  if (!layout.supported || !std::isfinite(x) || !std::isfinite(y)) {
    return nullptr;
  }
  const MenuRect *hit = nullptr;
  for (const MenuRect &item : layout.rects) {
    if (!item.retained_only && item.depth >= layout.hit_depth && x >= item.x &&
        x <= item.x + item.width && y >= item.y && y <= item.y + item.height &&
        (!hit || item.depth >= hit->depth))
    {
      hit = &item;
    }
  }
  const MenuRect *occlusion = nullptr;
  for (const auto &region : layout.occlusion_regions) {
    if (hit && hit->native_menu && hit->depth >= region.depth) { continue; }
    if (x >= region.x && x <= region.x + region.width &&
        y >= region.y && y <= region.y + region.height &&
        (!occlusion || region.depth >= occlusion->depth)) {
      occlusion = &region;
    }
  }
  if (occlusion) { return occlusion; }
  return hit;
}

static const MenuRect *nearest_marking_rect_impl(const MenuLayout &layout,
                                                const float x,
                                                const float y,
                                                const std::array<float, 2> *gesture_origin,
                                                const MenuRect *active_center,
                                                const bool include_retained = false,
                                                const bool blind_personal = false)
{
  if (!layout.supported || !std::isfinite(x) || !std::isfinite(y)) {
    return nullptr;
  }
  for (const auto &region : layout.occlusion_regions) {
    if (blind_personal && region.companion && region.owner == active_center->id) {
      continue;
    }
    if (x >= region.x && x <= region.x + region.width &&
        y >= region.y && y <= region.y + region.height) {
      return nullptr;
    }
  }
  if (!active_center) {
    if (layout.return_regions.empty()) {
      return nullptr;
    }
    active_center = &layout.return_regions.back();
  }
  const MenuRect &center = *active_center;
  const float cx = gesture_origin ? (*gesture_origin)[0] : center.x + center.width / 2;
  const float cy = gesture_origin ? (*gesture_origin)[1] : center.y + center.height / 2;
  const float dx = x - cx, dy = y - cy;
  // Views accepts short blind camera strokes beyond the original 12px disc.
  const bool cancel = gesture_origin && center.id == "views" ?
                          dx * dx + dy * dy <= 12 * 12 :
                          std::abs(dx) <= center.width / 2 && std::abs(dy) <= center.height / 2;
  if (!std::isfinite(dx) || !std::isfinite(dy) || cancel) {
    return nullptr;
  }
  // A posted list retains the ring underneath. The list and the original press
  // dead zone win, then the visible sibling, then the unpainted direction.
  if (include_retained) {
    for (const MenuRect &item : layout.rects) {
      if (item.retained_only && item.direction_label && item.depth == center.depth &&
          x >= item.x && x < item.x + item.width && y >= item.y && y < item.y + item.height)
      {
        return &item;
      }
    }
  }
  // Before the page is drawn the stroke still starts at the actual press/turn.
  // Preserve the original compass shortcuts, including unassigned slots.
  if (gesture_origin) {
    const auto direction = compass(std::abs(dx) <= std::abs(dy) * sector_tangent ? 0 : dx,
                                   std::abs(dy) <= std::abs(dx) * sector_tangent ? 0 : dy);
    for (const auto *rects : {&layout.rects, &layout.marking_gaps}) {
      for (const MenuRect &item : *rects) {
        if ((!item.retained_only || include_retained) && item.depth >= layout.hit_depth &&
            item.direction_label && item.depth == center.depth && item.compass == direction &&
            (!item.native_menu || item.native_menu_standalone))
        {
          return &item;
        }
      }
    }
    return nullptr;
  }

  // Bisect adjacent rays to *displayed* button centers. Normalizing the target
  // alone suffices, since the pointer length is common to every dot product.
  const MenuRect *best = nullptr;
  double score = 0;
  const auto consider = [&](const MenuRect &item) {
    if ((item.retained_only && !include_retained) || item.depth < layout.hit_depth ||
        !item.direction_label || item.depth != center.depth ||
        (item.native_menu && !item.native_menu_standalone))
    {
      return;
    }
    const double vx = item.x + item.width / 2 - cx, vy = item.y + item.height / 2 - cy;
    const double length = std::sqrt(vx * vx + vy * vy);
    if (!(length > 0)) {
      return;
    }
    const double projection = (vx * dx + vy * dy) / length;
    // Stable ownership of exact cardinal ties (E, S, W, N), independent of catalog order.
    const auto priority = [](const MenuRect &r) {
      return r.compass[0] == 1 ? 3 : r.compass[1] == -1 ? 2 : r.compass[0] == -1 ? 1 : 0;
    };
    if (!best || projection > score ||
        (projection == score && priority(item) > priority(*best)))
    {
      best = &item;
      score = projection;
    }
  };
  for (const MenuRect &item : layout.rects) {
    consider(item);
  }
  // A compact camera, background RMB cancellation and explicitly unbound personal
  // slots must stay inert. Ordinary sparse rings divide the circle among actual
  // targets, e.g. four quadrants for Select and two half-planes for UV.
  if (center.id == "views" || center.id == empty_rmb_root || personal_marking_branch(center.id) ||
      layout.marking_gaps.size() >= 7)
  {
    for (const MenuRect &gap : layout.marking_gaps) {
      consider(gap);
    }
  }
  return best;
}

bool retract_marking_list(MenuLayout &layout,
                          std::vector<std::string> &open_path,
                          const float x,
                          const float y,
                          const std::array<float, 2> *gesture_origin)
{
  if (!layout.supported || layout.return_regions.empty() || open_path.size() < 2) {
    return false;
  }
  // Only the last visible ring owns directions. A real radial child replaces its parent.
  const MenuRect &center = layout.return_regions.back();
  const auto ring = std::find(open_path.begin(), open_path.end(), center.id);
  if (ring == open_path.end() || ring + 1 == open_path.end() || hit_menu_rect(layout, x, y)) {
    return false;
  }
  const auto anchor = std::find_if(layout.rects.begin(), layout.rects.end(), [&](const MenuRect &r) {
    return r.depth == center.depth && r.direction_label && r.native_menu_standalone &&
           r.id == *(ring + 1);
  });
  if (anchor == layout.rects.end()) {
    return false;
  }
  // Resolve against all directions, including the active anchor, disabled rows and
  // missing slots. The open list and its entire footprint already won the hit test.
  const MenuRect *target = nearest_marking_rect_impl(layout, x, y, gesture_origin, &center, true);
  if (!target || !target->retained_only) {
    return false;
  }
  // Removing a tall list can change the fitted ring center and move a different
  // command under the pointer. Keep the displayed ring and companion exactly in place.
  for (auto *rects : {&layout.rects, &layout.native_columns, &layout.occlusion_regions}) {
    std::erase_if(*rects, [&](const MenuRect &r) {
      return !r.companion && !r.owner.empty() &&
             std::find(ring + 1, open_path.end(), r.owner) != open_path.end();
    });
  }
  for (MenuRect &r : layout.rects) {
    if (r.depth == center.depth) {
      r.retained_only = false;
    }
  }
  open_path.erase(ring + 1, open_path.end());
  return true;
}

const MenuRect *nearest_marking_rect(const MenuLayout &layout, const float x, const float y,
                                    const std::array<float, 2> *gesture_origin)
{
  return nearest_marking_rect_impl(layout, x, y, gesture_origin, nullptr);
}

std::optional<MenuBounds> tool_ring_marker(const MenuLayout &layout,
                                           const std::vector<std::string> &open_path,
                                           const bool mouse_held)
{
  if (!mouse_held || !layout.supported || open_path.empty() || layout.return_regions.empty()) {
    return std::nullopt;
  }
  const MenuRect &center = layout.return_regions.back();
  const std::string_view id = center.id;
  const auto belongs_to = [id](const std::string_view root) {
    return id == root || (id.starts_with(root) && id[root.size()] == '.');
  };
  if (id != open_path.back() ||
      !(belongs_to("tools.select") || belongs_to("tools.move") || belongs_to("tools.rotate") ||
        belongs_to("tools.scale") || belongs_to("tools.knife") || belongs_to("tools.loopcut") ||
        belongs_to("tools.offset_loop") || belongs_to("tools.edge_slide") ||
        belongs_to("tools.quad_draw") || belongs_to("tools.connect") ||
        belongs_to("tools.target_weld") || belongs_to("tools.crease") ||
        belongs_to("tools.bevel") || belongs_to("tools.inset") ||
        belongs_to("tools.append") || belongs_to("tools.extrude") ||
        belongs_to("tools.component_mask") ||
        belongs_to("tools.polygon_mask")))
  {
    return std::nullopt;
  }
  const float x = center.x + center.width / 2, y = center.y + center.height / 2;
  constexpr float radius = 6.5f;
  const MenuBounds dot{x - radius, y - radius, x + radius, y + radius};
  // A mapped tool can retain the main hotbox title under its center. Keep that text
  // and any overlapping companion list clear, even when the row is not interactive.
  bool visible = false;
  for (const MenuRect &rect : layout.rects) {
    if (rect.x < dot.xmax && rect.x + rect.width > dot.xmin && rect.y < dot.ymax &&
        rect.y + rect.height > dot.ymin)
    {
      return std::nullopt;
    }
    visible |= rect.depth == center.depth && rect.direction_label && !rect.retained_only;
  }
  return visible ? std::optional(dot) : std::nullopt;
}

const MenuRect *hit_marking_menu_rect(const MenuLayout &layout, const std::string_view owner,
                                    const float x, const float y,
                                    const std::array<float, 2> *gesture_origin)
{
  if (!layout.supported || !std::isfinite(x) || !std::isfinite(y) ||
      layout.return_regions.empty() || layout.return_regions.back().id != owner) {
    return nullptr;
  }
  const MenuRect &center = layout.return_regions.back();
  for (const MenuRect &item : layout.rects) {
    if (!item.retained_only && item.depth >= center.depth && item.native_menu &&
        !item.native_menu_standalone && !item.companion) {
      return nullptr;
    }
  }
  if (const MenuRect *hit = hit_menu_rect(layout, x, y)) {
    if (!hit->direction_label) {
      return nullptr;
    }
    // A painted button can cross the ray bisector, especially on a long label.
    // Do not extend it into a gap. Unpainted personal strokes use a separate path.
    if (hit->depth == center.depth) {
      return hit;
    }
  }
  // A direct pointer query (no stroke origin) must not select the neighboring
  // camera when the compact layout intentionally leaves the NE slot empty.
  if (!gesture_origin && owner == "views") {
    for (const MenuRect &gap : layout.marking_gaps) {
      if (x >= gap.x && x < gap.x + gap.width && y >= gap.y && y < gap.y + gap.height) {
        return &gap;
      }
    }
  }
  return nearest_marking_rect_impl(layout, x, y, gesture_origin, &center);
}

const MenuRect *hit_personal_direction(const MenuLayout &layout,
                                       const std::string_view owner,
                                       const float x,
                                       const float y,
                                       const std::array<float, 2> *gesture_origin)
{
  if (!layout.supported || !personal_marking_branch(owner) || layout.return_regions.empty() ||
      layout.return_regions.back().id != owner)
  {
    return nullptr;
  }
  const MenuRect &center = layout.return_regions.back();
  if (const MenuRect *hit = hit_menu_rect(layout, x, y)) {
    if (!hit->direction_label && (!hit->companion || hit->owner != owner)) {
      return nullptr;
    }
  }
  return nearest_marking_rect_impl(layout, x, y, gesture_origin, &center, false, true);
}

bool hotbox_command_closes(const std::string_view command)
{
  constexpr std::string_view immediate[] = {"view.perspective",
                                            "view.side",
                                            "view.bottom",
                                            "view.front",
                                            "view.back",
                                            "view.top",
                                            "view.left",
                                            "view.focus_selected",
                                            "view.frame_all",
                                            "view.wireframe",
                                            "view.shaded"};
  return std::find(std::begin(immediate), std::end(immediate), command) == std::end(immediate);
}

std::string_view hotbox_view_short_label(const std::string_view command)
{
  if (command == "view.perspective") {
    return "Persp";
  }
  if (command == "view.side") {
    return "Side";
  }
  if (command == "view.front") {
    return "Front";
  }
  if (command == "view.top") {
    return "Top";
  }
  if (command == "view.left") {
    return "Left";
  }
  if (command == "view.back") {
    return "Back";
  }
  if (command == "view.bottom") {
    return "Bottom";
  }
  return {};
}
}  // namespace blender::axismeld
