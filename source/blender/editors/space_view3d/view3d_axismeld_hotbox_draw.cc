/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#include <algorithm>
#include <cstring>
#include <map>

#include "BKE_context.hh"
#include "BLI_rect.hh"
#include "BLF_api.hh"
#include "BLT_translation.hh"
#include "DNA_screen_types.h"
#include "DNA_theme_types.h"
#include "GPU_immediate.hh"
#include "GPU_state.hh"
#include "UI_interface_c.hh"
#include "UI_menu_overlay.hh"
#include "UI_resources.hh"
#include "view3d_axismeld_hotbox_icons.hh"
#include "AXM_context_modeling.hh"
#include "view3d_axismeld_hotbox_internal.hh"

namespace blender::axismeld {
namespace {
bool material_choice_row(const MenuNode &node)
{
  return node.kind == MenuKind::Command && node.children.empty() &&
         !component_material_uid(node.id, node.command).empty();
}

int hotbox_display_icon(const MenuNode &node)
{
  /* Use the existing semantic icon cell, without resolving IDs or rendering previews. */
  return material_choice_row(node) ? ICON_MATERIAL : hotbox_semantic_icon(node);
}

std::string hotbox_display_label(const MenuNode &node, const bool compact = false)
{
  // Scene names and personal captions are literal. The zone snapshot resolves defaults
  // in the same context used below, without translating any user-provided caption.
  if (node.id == "context.component_menu.object" || material_choice_row(node) ||
      (node.id.starts_with("zone.custom") &&
       (personal_marking_root(node.id) ||
        personal_marking_branch(std::string_view(node.id).substr(0, node.id.rfind('.'))))))
  {
    return node.label;
  }
  const std::string source = compact ? std::string(hotbox_view_short_label(node.command)) :
                                       node.label;
  const bool tool = node.id.starts_with("tools.");
  /* Transform orientation and symmetry refer to world space, not the World data-block. */
  if (tool && source == "World") {
    return CTX_IFACE_(BLT_I18NCONTEXT_EDITOR_VIEW3D, "World");
  }
  /* These top-level titles retain their original IDs, without the maya. prefix. */
  if (node.id == "modeling.surfaces" || node.id == "modeling.deform") {
    const char *label = CTX_IFACE_("AxisMeld Maya Workspace", source.c_str());
    if (source != label) {
      return label;
    }
  }
  /* Keep tool coordinate labels (e.g. Parent) separate from Maya actions and
   * Blender's default vocabulary. Both measurement and drawing use this path. */
  if (tool || node.id.starts_with("context.") || node.id.starts_with("maya.") ||
      node.id == "pane.shading" || node.id == "pane.lighting" ||
      node.id.starts_with("zone.") ||
      node.id.starts_with("m3.") || node.id.starts_with("flow.") || node.id.starts_with("center.recent."))
  {
    const char *label = CTX_IFACE_(tool ? "AxisMeld Maya Tool" : "AxisMeld Maya", source.c_str());
    if (source != label) {
      return label;
    }
  }
  return IFACE_(source.c_str());
}

/* Avoid counting the G in Grid or Ctrl+G as a separate G shortcut. */
bool mentions_shortcut(const std::string_view text, const std::string_view shortcut)
{
  const auto key_char = [](const char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
           c == '+' || c == '_';
  };
  for (size_t i = text.find(shortcut); i != std::string_view::npos; i = text.find(shortcut, i + 1))
  {
    const size_t end = i + shortcut.size();
    if ((i == 0 || !key_char(text[i - 1])) && (end == text.size() || !key_char(text[end]))) {
      return true;
    }
  }
  return false;
}

int menu_radio_icon(const MenuSnapshot &snapshot, const MenuNode &node)
{
  if (node.kind == MenuKind::Setting && node.command == "row.custom") {
    return snapshot.custom_requested ? ICON_CHECKBOX_HLT : ICON_CHECKBOX_DEHLT;
  }
  if (node.kind == MenuKind::Setting && node.command == "center_rmb_popups") {
    return snapshot.center_rmb_popups ? ICON_CHECKBOX_HLT : ICON_CHECKBOX_DEHLT;
  }
  if (node.kind == MenuKind::Setting && node.command.starts_with("row.") && node.value == "toggle") {
    const std::string row = node.command.substr(4);
    return std::find(snapshot.rows.begin(), snapshot.rows.end(), row) != snapshot.rows.end() ?
               ICON_CHECKBOX_HLT : ICON_CHECKBOX_DEHLT;
  }
  if ((node.kind == MenuKind::Command || node.kind == MenuKind::Disabled) &&
      node.indicator == "checkbox") {
    return node.checked ? ICON_CHECKBOX_HLT : ICON_CHECKBOX_DEHLT;
  }
  switch (menu_radio_state(snapshot, node)) {
    case MenuRadioState::Selected:
      return ICON_RADIOBUT_ON;
    case MenuRadioState::Unselected:
      return ICON_RADIOBUT_OFF;
    case MenuRadioState::None:
      return ICON_NONE;
  }
  return ICON_NONE;
}

bool reserve_child_state_column(const MenuSnapshot &snapshot, const MenuNode &owner)
{
  // Reserve the column for the entire directory.
  // Directional rings retain individual icon slots and their established inner edges.
  return owner.kind == MenuKind::Menu && owner.presentation != "radial" && owner.id != "views" &&
         std::any_of(owner.children.begin(), owner.children.end(), [&](const MenuNode &node) {
           return menu_radio_icon(snapshot, node) != ICON_NONE;
         });
}
}  // namespace

const MenuNode *hotbox_find_node(const std::vector<MenuNode> &nodes, const std::string_view id)
{
  for (const MenuNode &node : nodes) {
    if (node.id == id) {
      return &node;
    }
    if (const MenuNode *found = hotbox_find_node(node.children, id)) {
      return found;
    }
  }
  return nullptr;
}

void hotbox_measure(HotboxVisual &data)
{
  data.display.clear();
  data.label_widths.clear();
  const uiFontStyle &style = ui::style_get_dpi()->widget;
  ui::fontstyle_set(&style);
  const int font = style.uifont_id;
  const auto measure_label = [&](const MenuNode &node, const bool state_column) {
    auto &display = data.display[node.id];
    display = {hotbox_display_label(node), {}, node.command, node.kind, hotbox_display_icon(node),
               menu_radio_icon(data.snapshot, node), node.enabled, state_column};
    const std::string &label = display.label;
    const float icon_width =
        node.kind == MenuKind::Separator ?
            0.0f :
            (display.icon != ICON_NONE ? 20.0f : 0.0f) +
                (state_column || display.state_icon != ICON_NONE ? 20.0f : 0.0f);
    data.label_widths[node.id] = BLF_width(font, label.data(), label.size()) / data.scale +
                                 icon_width;
    return icon_width;
  };
  auto measure = [&](auto &&self, const std::vector<MenuNode> &nodes, const bool state_column) -> void {
    for (const MenuNode &node : nodes) {
      const bool view_label = node.id.starts_with("views.") && node.kind == MenuKind::Command;
      const float icon_width = measure_label(node, state_column);
      if (view_label) {
        auto &compact = data.display.at(node.id).compact;
        compact = hotbox_display_label(node, true);
        data.label_widths["@compact:" + node.id] =
            BLF_width(font, compact.data(), compact.size()) / data.scale + icon_width;
      }
      self(self, node.children, reserve_child_state_column(data.snapshot, node));
    }
  };
  measure(measure, data.snapshot.menus, false);
  /* Direct rings have no main hotbox, but use the same measured Views title for
   * their inner gaps. Measure it without injecting a row into the live menu. */
  if (!data.label_widths.contains("views")) {
    MenuNode views{};
    views.id = "views";
    views.label = "AxisMeld";
    views.kind = MenuKind::Menu;
    views.enabled = true;
    measure_label(views, false);
  }
}

static void hotbox_layout_impl(HotboxVisual &data)
{
  const auto companion = active_companion_root(data.open_path);
  if (companion.empty()) {
    data.companion_path.clear();
  }
  else if (data.companion_path.empty() || data.companion_path.front() != companion) {
    data.companion_path = {std::string(companion)};
  }
  const std::array<float, 2> origin = {data.origin[0], data.origin[1]};
  data.menu_layout = layout_menu_in_bounds(data.snapshot,
                                            data.safe_bounds,
                                            data.center[0],
                                            data.center[1],
                                            data.open_path,
                                            data.scroll_offsets,
                                            data.label_widths,
                                            (data.marking || data.in_outer_zone()) ? &origin : nullptr,
                                            data.tool_root,
                                            data.companion_path,
                                            data.radial_centers);

}

void hotbox_layout(HotboxVisual &data)
{
  if (data.center_popup.empty()) {
    hotbox_layout_impl(data);
    return;
  }
  /* Both the region and window layouts validate the center target against the effective
   * bindings. Restore the original values before drawing the user's settings indicators. */
  data.snapshot.center_buttons[2].swap(data.center_popup);
  data.snapshot.rows.swap(data.popup_rows);
  hotbox_layout_impl(data);
  data.snapshot.rows.swap(data.popup_rows);
  data.snapshot.center_buttons[2].swap(data.center_popup);
}

void hotbox_draw(const bContext *C, const HotboxVisual &data, const int *draw_offset)
{
  const float offset_x = draw_offset ? float(draw_offset[0]) : 0.0f;
  const float offset_y = draw_offset ? float(draw_offset[1]) : 0.0f;
  struct Entry {
    MenuRect rect;
    std::string text;
    bool selected, disabled, separator, placeholder;
    int icon = ICON_NONE;
    int state_icon = ICON_NONE;
    bool state_column = false;
  };
  const auto lookup = [&](const std::string &id) -> const HotboxVisual::Display * {
    const auto it = data.display.find(id);
    return it == data.display.end() ? nullptr : &it->second;
  };
  std::vector<Entry> entries;
  entries.reserve(data.menu_layout.rects.size());
  bool hover_grip = false;
  {
    for (MenuRect rect : data.menu_layout.rects) {
      rect.x += offset_x / data.scale;
      rect.y += offset_y / data.scale;
      if (rect.tear_off) {
        const auto *owner = lookup(rect.owner);
        const bool hovered = data.hover_id == rect.id && data.hover_depth == rect.depth;
        hover_grip |= hovered;
        entries.push_back({rect, "", hovered, !rect.interactive || !owner, false, false});
        continue;
      }
      const bool back = rect.id.starts_with("@back:");
      const auto *node = back ? lookup(rect.id.substr(6)) : lookup(rect.id);
      const std::string label = node ? (rect.compact_label && !node->compact.empty() ?
                                            node->compact : node->label) :
                                rect.id.ends_with(":previous") ? "<" :
                                                                 ">";
      bool selected = data.hover_id == rect.id && data.hover_depth == rect.depth;
      if (data.marking && rect.direction_label) {
        selected = data.pending_leaf == rect.id;
      }
      entries.push_back({rect,
                         label,
                         selected,
                         !rect.interactive,
                         node && node->kind == MenuKind::Separator,
                         node && node->kind == MenuKind::Disabled,
                         back ? ICON_BACK : node ? node->icon : ICON_NONE,
                         !back && node ? node->state_icon : ICON_NONE,
                         !back && node && node->state_column});
    }
  }
  const float scale = data.scale;
  const uiFontStyle &style = ui::style_get_dpi()->widget;
  ui::fontstyle_set(&style);
  const int font = style.uifont_id;
  const ThemeUI &theme = ui::theme::theme_get()->tui;
  GPU_blend(GPU_BLEND_ALPHA);
  const auto anchor = std::find_if(data.menu_layout.rects.begin(), data.menu_layout.rects.end(),
                                   [](const MenuRect &r) { return r.depth == 0 && r.id == "views"; });
  if (data.outer_zones && anchor != data.menu_layout.rects.end()) {
    const float cx = anchor->x + 0.5f * anchor->width, cy = anchor->y + 0.5f * anchor->height;
    // Four equal strokes outside the title rows. Keep the logical lengths at all DPI.
    const MenuBounds &bounds = data.safe_bounds;
    const float extent = std::min({cx - bounds.xmin, bounds.xmax - cx,
                                   cy - bounds.ymin, bounds.ymax - cy});
    const float start = std::max(0.0f, std::min(107.0f, extent - 27.0f));
    const uint pos = GPU_vertformat_attr_add(
        immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
    float viewport[4];
    GPU_viewport_size_get_f(viewport);
    immBindBuiltinProgram(GPU_SHADER_3D_POLYLINE_UNIFORM_COLOR);
    immUniform2fv("viewportSize", &viewport[2]);
    immUniform1f("lineWidth", std::max(1.0f, scale));
    const uchar *line = theme.wcol_menu.text;
    immUniformColor4ub(line[0], line[1], line[2], 46);
    immBegin(GPU_PRIM_LINES, 8);
    for (float sx : {-1.0f, 1.0f}) {
      for (float sy : {-1.0f, 1.0f}) {
        for (float d : {start, start + 27.0f}) {
          immVertex2f(pos, (cx + d * sx) * scale + offset_x, (cy + d * sy) * scale + offset_y);
        }
      }
    }
    immEnd();
    immUnbindProgram();
  }
  std::vector<std::array<float, 2>> corners;
  if (data.active_mouse) {
    // Use the same fitted pivots as hit testing. Never trace a retracted layer.
    for (const MenuRect &ring : data.menu_layout.return_regions) {
      const std::array<float, 2> center{ring.x + ring.width / 2, ring.y + ring.height / 2};
      if (corners.empty() || corners.back() != center) {
        corners.push_back(center);
      }
    }
    if (corners.empty()) {
      corners.push_back({data.press_position[0], data.press_position[1]});
    }
  }
  ui::draw_roundbox_corner_set(ui::CNR_ALL);
  if (const auto dot = tool_ring_marker(data.menu_layout, data.open_path, corners.size() == 1)) {
    const rctf bounds = {dot->xmin * scale + offset_x,
                         dot->xmax * scale + offset_x,
                         dot->ymin * scale + offset_y,
                         dot->ymax * scale + offset_y};
    constexpr float fill[] = {0.5f, 0.5f, 0.5f, 1.0f};
    constexpr float edge[] = {0.0f, 0.0f, 0.0f, 1.0f};
    ui::draw_roundbox_4fv_ex(
        &bounds, fill, nullptr, 1.0f, edge, scale, BLI_rctf_size_x(&bounds) / 2);
  }
  for (const Entry &entry : entries) {
    const MenuRect &r = entry.rect;
    if (r.native_menu || r.depth > 0) {
      continue;
    }
    const bool selected = entry.selected && !entry.disabled;
    const uiWidgetColors &colors = theme.wcol_menu;
    const uchar *inner = selected ? colors.inner_sel : colors.inner;
    const uchar *outline = selected ? colors.outline_sel : colors.outline;
    float background[4], border[4];
    for (int i = 0; i < 4; i++) {
      background[i] = inner[i] / 255.0f;
      border[i] = outline[i] / 255.0f;
    }
    const MenuAppearance &appearance = data.snapshot.appearance;
    if (!selected) {
      for (int i = 0; i < 3; i++) {
        const int channel = appearance.theme_background ? inner[i] : appearance.background[i];
        background[i] = std::clamp(channel + appearance.brightness, 0, 255) / 255.0f;
      }
    }
    if (!data.open_path.empty() && data.open_path.front() == "center" &&
        data.open_path.size() > 1 && data.open_path[1] == "views")
    {
      // Only depth-zero titles are painted in this pass. Leave foreground
      // native buttons and their highlight colors untouched.
      for (int i = 0; i < 3; i++) {
        background[i] += (1.0f - background[i]) * 0.16f;
      }
    }
    background[3] = border[3] = 1.0f;
    const rctf bounds = {
        r.x * scale, (r.x + r.width) * scale, r.y * scale, (r.y + r.height) * scale};
    ui::draw_roundbox_4fv_ex(
        &bounds, background, nullptr, 1.0f, border, scale, colors.roundness * 20 * scale);
    if (entry.separator) {
      float line[4];
      for (int i = 0; i < 4; i++) {
        line[i] = colors.text[i] / 255.0f;
      }
      line[3] *= 0.3f;
      const rctf separator = {(r.x + 6) * scale,
                              (r.x + r.width - 6) * scale,
                              (r.y + r.height / 2) * scale,
                              (r.y + r.height / 2 + 1) * scale};
      ui::draw_roundbox_4fv(&separator, true, 0, line);
      continue;
    }
    const float text_width = BLF_width(font, entry.text.c_str(), entry.text.size());
    const float state_width = entry.state_column || entry.state_icon != ICON_NONE ? 20 * scale : 0;
    const float icon_width = state_width + (entry.icon != ICON_NONE ? 20 * scale : 0);
    const float left = (r.x + r.width / 2) * scale - (text_width + icon_width) / 2;
    // Native foreground blocks paint over only the pixels they actually cover.
    uchar color[4];
    std::memcpy(color, entry.selected && !entry.disabled ? colors.text_sel : colors.text, 4);
    // Native menu items retain their theme foreground RGB and halve disabled text alpha.
    if (entry.disabled) {
      color[3] /= 2;
    }
    const auto draw_icon = [&](const int icon, const float x) {
      if (icon != ICON_NONE) {
        ui::icon_draw_ex(x,
                         (r.y + (r.height - 16) / 2) * scale,
                         icon,
                         1.0f / scale,
                         1.0f,
                         0.0f,
                         color,
                         false,
                         nullptr);
      }
    };
    if (entry.placeholder) {
      for (int i = 0; i < 3; i++) {
        color[i] = uchar(appearance.placeholder[i]);
      }
      color[3] = 255;
    }
    else if (!selected) {
      for (int i = 0; i < 3; i++) {
        color[i] = uchar(appearance.text[i]);
      }
    }
    else if (!appearance.theme_hover_text) {
      for (int i = 0; i < 3; i++) {
        color[i] = uchar(appearance.hover_text[i]);
      }
    }
    draw_icon(entry.state_icon, left);
    draw_icon(entry.icon, left + state_width);
    const rcti text_rect = {int(left + icon_width),
                            int(left + icon_width + text_width + 1),
                            int(r.y * scale),
                            int((r.y + r.height) * scale)};
    const ui::FontStyleDrawParams params{ui::UI_STYLE_TEXT_CENTER, 0, false};
    ui::fontstyle_draw(&style, &text_rect, entry.text.c_str(), entry.text.size(), color, &params);
  }
  // Standalone hotbox entries and Options cells are separate native blocks. An Options
  // column's union backdrop would cover submenu arrows on intervening rows without Options.
  // Native submenu and leaf rows stay in one block so their backgrounds remain continuous.
  struct NativeBlock {
    bool standalone;
    bool companion;
    std::string owner;
    int column;
    std::vector<ui::MenuOverlayItem> items;
    int grip_index = -1;
    bool grip_hovered = false;
  };
  std::map<int, std::vector<NativeBlock>> menu_levels;
  const std::string *hover_shortcut = nullptr;
  for (const Entry &entry : entries) {
    const MenuRect &r = entry.rect;
    if (r.native_menu || r.depth > 0) {
      const auto *node = r.tear_off ? nullptr : lookup(r.id);
      const bool submenu = (r.native_menu || r.direction_label) && node &&
                           node->kind == MenuKind::Menu && !r.id.starts_with("@back:");
      const int icon_only = r.tear_off ? ICON_NONE :
                            r.option_box ? ICON_PREFERENCES :
                           r.id.starts_with("@scroll:") && r.id.ends_with(":previous") ?
                                ICON_TRIA_UP :
                            r.id.starts_with("@scroll:") && r.id.ends_with(":next") ?
                                ICON_TRIA_DOWN :
                                ICON_NONE;
      auto &blocks = menu_levels[r.depth];
      const bool standalone = r.option_box || r.native_menu_standalone || !r.native_menu;
      if (standalone || blocks.empty() || blocks.back().standalone ||
          blocks.back().companion != r.companion ||
          blocks.back().owner != r.owner || blocks.back().column != r.column) {
        blocks.push_back({standalone, r.companion, r.owner, r.column, {}});
      }
      if (r.tear_off) {
        blocks.back().grip_index = int(blocks.back().items.size());
        blocks.back().grip_hovered = entry.selected && !entry.disabled;
      }
      blocks.back().items.push_back({entry.text,
                                     {int(r.x * scale),
                                      int((r.x + r.width) * scale),
                                      int(r.y * scale),
                                      int((r.y + r.height) * scale)},
                                     entry.selected && !r.tear_off,
                                     !entry.disabled,
                                     submenu,
                                     icon_only,
                                     icon_only ? ICON_NONE : entry.icon,
                                     !r.native_menu && !submenu,
                                     entry.separator,
                                     icon_only ? ICON_NONE : entry.state_icon,
                                     !icon_only && entry.state_column});
      blocks.back().items.back().marking_selection = r.direction_label && !r.companion &&
                                                     corners.size() > 1 && !entry.disabled;
      /* Attach hints only after layout, including the split between a command and its gear. */
      if (!standalone && !r.direction_label && !r.retained_only && !icon_only && node &&
          node->kind == MenuKind::Command && node->enabled && r.interactive &&
          !node->command.empty() && !entry.text.empty())
      {
        const auto hint = data.command_shortcuts.find(node->command);
        if (hint != data.command_shortcuts.end() && !hint->second.empty() &&
            !mentions_shortcut(entry.text, hint->second))
        {
          ui::MenuOverlayItem &item = blocks.back().items.back();
          item.shortcut = hint->second;
          if (item.hovered && !data.marking)
          {
            hover_shortcut = &hint->second;
          }
        }
      }
    }
  }
  ui::MenuOverlayHover feedback;
  for (const auto &[depth, blocks] : menu_levels) {
    for (const NativeBlock &block : blocks) {
      ui::menu_overlay_draw(C,
                            block.items,
                            true,
                            block.companion ? companion_menu_scale : 1.0f,
                            block.standalone || data.marking ? nullptr : &feedback);
      if (block.grip_index >= 0) {
        ui::draw_maya_menu_grip(block.items[block.grip_index].rect, scale, block.grip_hovered);
      }
    }
  }
  if (!data.marking && !hover_grip) {
    const MenuNode *hover = hotbox_find_node(data.snapshot.menus, data.hover_id);
    if (feedback.shortcut_visible) {
      hover_shortcut = nullptr;
    }
    if (hover && (!hover->reason.empty() || hover_shortcut || feedback.label_clipped)) {
      std::string reason = hover->reason.empty() ? "" : TIP_(hover->reason.c_str());
      if (hover_shortcut && !mentions_shortcut(reason, *hover_shortcut)) {
        if (!reason.empty()) {
          reason += "  ·  ";
        }
        reason += *hover_shortcut;
      }
      size_t prefix_size = 0;
      if (feedback.label_clipped) {
        const std::string label = hotbox_display_label(*hover);
        if (!label.empty() && reason.find(label) == std::string::npos) {
          const std::string prefix = label + (reason.empty() ? "" : "\n");
          prefix_size = prefix.size();
          reason.insert(0, prefix);
        }
      }
      // The draw context owns the real window surface, not the source pane.
      // Measure with the same font and wrap width used below; BLF wraps downwards,
      // so lift the first baseline to keep the entire last line above the margin.
      ui::fontstyle_set(&style);
      const float margin = 12 * scale;
      const float padding = 6 * scale;
      const MenuBounds window_bounds{padding, padding,
                                      float(CTX_wm_region(C)->winx) - padding,
                                      float(CTX_wm_region(C)->winy) - padding};
      std::vector<MenuBounds> obstacles;
      const auto add_obstacle = [&](const float xmin, const float ymin,
                                    const float xmax, const float ymax) {
        // Include the native border/shadow and leave a visible gap. Entry rects
        // already include the original region's offset, including quad panes.
        obstacles.push_back({xmin - padding, ymin - padding, xmax + padding, ymax + padding});
      };
      for (const Entry &entry : entries) {
        const MenuRect &r = entry.rect;
        add_obstacle(r.x * scale, r.y * scale,
                     (r.x + r.width) * scale, (r.y + r.height) * scale);
      }
      for (const auto &[depth, blocks] : menu_levels) {
        for (const NativeBlock &block : blocks) {
          // Match menu_overlay_draw's actual backdrop, not a separately inferred
          // list hull. Separators and gaps between rows belong to that backdrop.
          rcti bounds = block.items.front().rect;
          for (const ui::MenuOverlayItem &item : block.items) {
            BLI_rcti_union(&bounds, &item.rect);
          }
          add_obstacle(bounds.xmin, bounds.ymin, bounds.xmax, bounds.ymax);
        }
      }
      BLF_enable(font, BLF_WORD_WRAP);
      rcti text_bounds;
      const auto measure = [&](const int wrap_width) {
        BLF_wordwrap(font, std::max(1, wrap_width),
                     BLFWrapMode::Typographical | BLFWrapMode::HardLimit);
        BLF_boundbox(font, reason.c_str(), reason.size(), &text_bounds);
      };
      const auto fits = [&](const rctf &candidate) {
        return candidate.xmin >= window_bounds.xmin && candidate.ymin >= window_bounds.ymin &&
               candidate.xmax <= window_bounds.xmax && candidate.ymax <= window_bounds.ymax &&
               std::none_of(obstacles.begin(), obstacles.end(), [&](const MenuBounds &obstacle) {
                 return candidate.xmin < obstacle.xmax && candidate.xmax > obstacle.xmin &&
                        candidate.ymin < obstacle.ymax && candidate.ymax > obstacle.ymin;
               });
      };
      rctf backdrop_bounds{};
      const auto place = [&]() {
        measure(int(CTX_wm_region(C)->winx - 2 * margin));
        const float full_width = text_bounds.xmax - text_bounds.xmin + 2 * padding;
        const float full_height = text_bounds.ymax - text_bounds.ymin + 2 * padding;
        bool placed = false;
        // Preserve the previous full-width explanation's bottom-to-top placement
        // whenever it fits. Only the explanation is reflowed in a short window.
        std::vector<float> reason_bottoms{window_bounds.ymin};
        for (const MenuBounds &obstacle : obstacles) {
          if (obstacle.xmin < window_bounds.xmin + full_width &&
              obstacle.xmax > window_bounds.xmin)
          {
            reason_bottoms.push_back(obstacle.ymax);
          }
        }
        std::sort(reason_bottoms.begin(), reason_bottoms.end());
        for (const float bottom : reason_bottoms) {
          const rctf candidate{window_bounds.xmin, window_bounds.xmin + full_width,
                                bottom, bottom + full_height};
          if (fits(candidate)) {
            backdrop_bounds = candidate;
            placed = true;
            break;
          }
        }
        if (!placed) {
          for (const MenuBounds &region : menu_reason_regions(window_bounds, obstacles)) {
            const int wrap_width = int(region.xmax - region.xmin - 2 * padding);
            if (wrap_width < 1 || region.ymax - region.ymin <= 2 * padding) {
              continue;
            }
            measure(wrap_width);
            const float width = text_bounds.xmax - text_bounds.xmin + 2 * padding;
            const float height = text_bounds.ymax - text_bounds.ymin + 2 * padding;
            const rctf candidate{region.xmin, region.xmin + width,
                                  region.ymin, region.ymin + height};
            if (candidate.xmax <= region.xmax && candidate.ymax <= region.ymax && fits(candidate)) {
              backdrop_bounds = candidate;
              placed = true;
              break;
            }
          }
        }
        return placed;
      };
      bool placed = place();
      if (!placed && prefix_size && prefix_size < reason.size()) {
        /* Never lose the previous explanation or key just to show a long title. */
        reason.erase(0, prefix_size);
        placed = place();
      }
      if (placed) {
        float background[4];
        for (int i = 0; i < 3; i++) {
          background[i] = theme.wcol_menu_back.inner[i] / 255.0f;
        }
        // No position means no explanation until space is available again. Never
        // draw a fallback over menus or alter their geometry/input ownership.
        background[3] = 1.0f;
        ui::draw_roundbox_4fv(&backdrop_bounds, true, 4 * scale, background);
        BLF_color4ubv(font, theme.wcol_menu_back.text);
        BLF_position(font, backdrop_bounds.xmin + padding - text_bounds.xmin,
                     backdrop_bounds.ymin + padding - text_bounds.ymin, 0);
        BLF_draw(font, reason.c_str(), reason.size());
      }
      BLF_disable(font, BLF_WORD_WRAP);
      BLF_wordwrap(font, 0);
    }
  }
  if (data.active_mouse && (corners.size() > 1 || data.pointer_position[0] != data.press_position[0] ||
                            data.pointer_position[1] != data.press_position[1]))
  {
    // Draw last, above native menu blocks, text, highlights and tips. A contrasting
    // hairline on both sides keeps the stroke visible on light and dark themes.
    GPU_blend(GPU_BLEND_ALPHA);
    const uint pos = GPU_vertformat_attr_add(
        immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
    float viewport[4];
    GPU_viewport_size_get_f(viewport);
    immBindBuiltinProgram(GPU_SHADER_3D_POLYLINE_UNIFORM_COLOR);
    immUniform2fv("viewportSize", &viewport[2]);
    const uchar *ink = theme.wcol_menu.text;
    const uchar halo = (int(ink[0]) + ink[1] * 2 + ink[2]) > 510 ? 0 : 255;
    for (int pass = 0; pass < 2; ++pass) {
      immUniform1f("lineWidth", (pass ? 1.5f : 3.5f) * scale);
      if (pass) {
        immUniformColor4ub(ink[0], ink[1], ink[2], 255);
      }
      else {
        immUniformColor4ub(halo, halo, halo, 205);
      }
      immBegin(GPU_PRIM_LINES, int(corners.size()) * 2);
      for (size_t i = 0; i < corners.size(); ++i) {
        const float *start = corners[i].data();
        const float *end = i + 1 < corners.size() ? corners[i + 1].data() : data.pointer_position;
        immVertex2f(pos, start[0] * scale + offset_x, start[1] * scale + offset_y);
        immVertex2f(pos, end[0] * scale + offset_x, end[1] * scale + offset_y);
      }
      immEnd();
    }
    immUnbindProgram();
    if (corners.size() > 1) {
      ui::draw_roundbox_corner_set(ui::CNR_ALL);
      constexpr float fill[] = {0.53f, 0.53f, 0.53f, 1.0f};
      constexpr float edge[] = {0.08f, 0.08f, 0.08f, 1.0f};
      for (const auto &point : corners) {
        const float x = point[0] * scale + offset_x, y = point[1] * scale + offset_y;
        const float r = 5.0f * scale;
        const rctf bounds = {x - r, x + r, y - r, y + r};
        ui::draw_roundbox_4fv_ex(&bounds, fill, nullptr, 1.0f, edge, scale, r);
      }
    }
  }
  GPU_blend(GPU_BLEND_NONE);
}
}  // namespace blender::axismeld
