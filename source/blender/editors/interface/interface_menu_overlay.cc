/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#include <cmath>
#include <string_view>

#include "BLF_api.hh"
#include "BKE_context.hh"
#include "DNA_theme_types.h"
#include "GPU_immediate.hh"
#include "GPU_matrix.hh"
#include "GPU_state.hh"
#include "UI_interface_c.hh"
#include "UI_interface_icons.hh"
#include "UI_menu_overlay.hh"
#include "UI_resources.hh"
#include "interface_intern.hh"

namespace blender::ui {
void menu_overlay_tool_dot(const rctf &bounds, const float scale)
{
  constexpr float fill[] = {0.5f, 0.5f, 0.5f, 1.0f};
  constexpr float edge[] = {0.0f, 0.0f, 0.0f, 1.0f};
  draw_roundbox_4fv_ex(
      &bounds, fill, nullptr, 1.0f, edge, scale, BLI_rctf_size_x(&bounds) / 2);
}

void menu_overlay_trail(const Span<std::array<float, 2>> corners,
                        const float pointer[2],
                        const float scale,
                        const float offset_x,
                        const float offset_y)
{
  if (corners.is_empty()) {
    return;
  }
  // Draw last, above native menu blocks, text, highlights and tips. A contrasting
  // hairline on both sides keeps the stroke visible on light and dark themes.
  GPU_blend(GPU_BLEND_ALPHA);
  const uint pos = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  float viewport[4];
  GPU_viewport_size_get_f(viewport);
  immBindBuiltinProgram(GPU_SHADER_3D_POLYLINE_UNIFORM_COLOR);
  immUniform2fv("viewportSize", &viewport[2]);
  const uchar *ink = theme::theme_get()->tui.wcol_menu.text;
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
    for (int64_t i = 0; i < corners.size(); ++i) {
      const float *start = corners[i].data();
      const float *end = i + 1 < corners.size() ? corners[i + 1].data() : pointer;
      immVertex2f(pos, start[0] * scale + offset_x, start[1] * scale + offset_y);
      immVertex2f(pos, end[0] * scale + offset_x, end[1] * scale + offset_y);
    }
    immEnd();
  }
  immUnbindProgram();
  if (corners.size() > 1) {
    draw_roundbox_corner_set(CNR_ALL);
    constexpr float fill[] = {0.53f, 0.53f, 0.53f, 1.0f};
    constexpr float edge[] = {0.08f, 0.08f, 0.08f, 1.0f};
    for (const auto &point : corners) {
      const float x = point[0] * scale + offset_x, y = point[1] * scale + offset_y;
      const float r = 5.0f * scale;
      const rctf bounds = {x - r, x + r, y - r, y + r};
      draw_roundbox_4fv_ex(&bounds, fill, nullptr, 1.0f, edge, scale, r);
    }
  }
}

static int menu_overlay_state_width(const MenuOverlayItem &item, const float content_scale)
{
  return !item.icon_only && !item.separator && (item.state_column || item.state_icon) ?
             int(20 * UI_SCALE_FAC * content_scale) :
             0;
}

static bool menu_overlay_hint_fits(const MenuOverlayItem &item,
                                   const float content_scale,
                                   const float aspect)
{
  if (item.shortcut.is_empty() || item.label.is_empty() || item.submenu || item.icon_only ||
      item.separator || item.centered || !std::isfinite(aspect) || aspect <= 0.0f ||
      item.label.size() + item.shortcut.size() + 2 > UI_MAX_DRAW_STR)
  {
    return false;
  }
  for (const StringRef text : {item.label, item.shortcut}) {
    for (const char c : text) {
      if (c == UI_SEP_CHAR || static_cast<unsigned char>(c) < 32) {
        return false;
      }
    }
  }

  /* Match widget_draw_text_icon and text_clip_middle_protect_right. Reserve submenu
   * padding even if only another row of the block might need the right arrow. */
  const int width = BLI_rcti_size_x(&item.rect) - menu_overlay_state_width(item, content_scale);
  const float unit = UI_UNIT_X / aspect;
  const float icon = item.icon ? ICON_DEFAULT_HEIGHT / (aspect * UI_INV_SCALE_FAC) +
                                     2.0f * UI_SCALE_FAC + 0.2f * UI_UNIT_X :
                                 0.0f;
  const float padding = icon + UI_MENU_SUBMENU_PADDING + (UI_TEXT_MARGIN_X + 0.25f) * unit;
  const float available = width - padding - 0.5f * unit - 4.0f;
  if (available <= 0.0f) {
    return false;
  }

  uiFontStyle font = style_get_dpi()->widget;
  fontscale(&font.points, aspect);
  fontstyle_set(&font);
  const float left = BLF_width(font.uifont_id, item.label.data(), item.label.size());
  const float right = BLF_width(font.uifont_id, item.shortcut.data(), item.shortcut.size());
  if (left + right > available) {
    return false;
  }
  /* Native clipping measures the combined string before splitting it for drawing. */
  char full[UI_MAX_DRAW_STR];
  item.label.copy_unsafe(full);
  full[item.label.size()] = UI_SEP_CHAR;
  item.shortcut.copy_unsafe(full + item.label.size() + 1);
  return BLF_width(font.uifont_id, full, item.label.size() + item.shortcut.size() + 1) <=
         available;
}

bool menu_overlay_shortcut_fits(const MenuOverlayItem &item, const float content_scale)
{
  return content_scale > 0.0f && menu_overlay_hint_fits(item, content_scale, 1.0f / content_scale);
}

void menu_overlay_draw(const bContext *C,
                       const Span<MenuOverlayItem> items,
                       const bool force_opaque,
                       const float content_scale,
                       MenuOverlayHover *r_hover)
{
  if (items.is_empty()) {
    return;
  }
  ARegion *region = CTX_wm_region(C);
  if (!region) {
    return;
  }
  // Unattached native blocks are temporary drawing components, not popup handlers.
  // Use the caller's region projection instead of block_begin's window projection.
  Block *block = block_begin(C, nullptr, "AxisMeld Menu Overlay", EmbossType::Pulldown);
  GPU_matrix_projection_get(block->winmat);
  block->aspect = 2.0f / std::abs(region->winx * block->winmat[0][0]);
  // Geometry is already scaled by the caller. Native widgets use inverse zoom for
  // text, icons, arrows and internal padding; keep it local to this temporary block.
  block->aspect /= content_scale;
  block_theme_style_set(block, BLOCK_THEME_STYLE_POPUP);
  Vector<std::pair<Button *, StringRef>> shortcuts;
  Vector<Button *> centered_buttons;
  const Button *hovered = nullptr;
  const MenuOverlayItem *hovered_item = nullptr;
  bContextStore *section_context = nullptr;
  for (const MenuOverlayItem &item : items) {
    const auto apply_state = [&](Button *button) {
      // Native labels/rules never handle input. Keep the normal menu-label theme
      // instead of dimming section headings as unavailable command buttons.
      if (item.separator) { return; }
      if (item.hovered) {
        button->flag |= item.marking_selection && item.enabled ? UI_SELECT_DRAW : UI_HOVER;
      }
      if (!item.enabled) {
        button_disable(button, "");
      }
    };
    // One native block owns the backdrop. A separate drawing-only button preserves
    // both the status and semantic icon, including empty status cells between pages.
    const int state_width = menu_overlay_state_width(item, content_scale);
    if (state_width) {
      Button *state = uiDefIconBut(block,
                                  ButtonType::But,
                                  item.state_icon,
                                  item.rect.xmin,
                                  item.rect.ymin,
                                  state_width,
                                  item.rect.ymax - item.rect.ymin,
                                  nullptr,
                                  0,
                                  0,
                                  std::nullopt);
      apply_state(state);
    }
    const int label_x = item.rect.xmin + state_width;
    const int label_width = item.rect.xmax - label_x;
    Button *button = item.icon_only ?
                         uiDefIconBut(block,
                                      ButtonType::But,
                                      item.icon_only,
                                      item.rect.xmin,
                                      item.rect.ymin,
                                      item.rect.xmax - item.rect.xmin,
                                      item.rect.ymax - item.rect.ymin,
                                      nullptr,
                                      0,
                                      0,
                                      std::nullopt) :
                     item.submenu ?
                         uiDefIconTextMenuBut(block,
                                              nullptr,
                                              nullptr,
                                              item.icon,
                                              item.label,
                                              label_x,
                                              item.rect.ymin,
                                              label_width,
                                              item.rect.ymax - item.rect.ymin,
                                              std::nullopt) :
                         uiDefIconTextBut(block,
                                          item.separator ? (item.label.is_empty() ? ButtonType::SeprLine :
                                                                                    ButtonType::Label) :
                                                           ButtonType::But,
                                          item.icon,
                                          item.label,
                                          label_x,
                                          item.rect.ymin,
                                          label_width,
                                          item.rect.ymax - item.rect.ymin,
                                          nullptr,
                                          std::nullopt);
    if (item.separator && !item.label.is_empty()) {
      if (!section_context) {
        section_context = CTX_store_add(block->contexts, "axismeld_menu_section", "1");
      }
      button->context = section_context;
    }
    if (item.centered) {
      centered_buttons.append(button);
    }
    if (menu_overlay_hint_fits(item, content_scale, block->aspect)) {
      shortcuts.append({button, item.shortcut});
    }
    if (r_hover && item.hovered && !item.separator && !item.icon_only && !item.centered &&
        !item.label.is_empty())
    {
      hovered = button;
      hovered_item = &item;
    }
    apply_state(button);
  }
  block_bounds_set_normal(block, 0);
  block_end(C, block);
  /* Attach hints only after layout, so neither bounds nor hit rectangles change. */
  for (const auto &[button, shortcut] : shortcuts) {
    button->drawflag |= BUT_TEXT_LEFT;
    button_add_shortcut(button, std::string(shortcut).c_str(), false);
  }
  for (Button *button : centered_buttons) {
    button->drawflag &= ~BUT_TEXT_LEFT;
  }
  if (force_opaque) {
    rcti bounds = items.first().rect;
    for (const MenuOverlayItem &item : items) {
      BLI_rcti_union(&bounds, &item.rect);
    }
    // Reuse the native backdrop with a local alpha override, then draw the native rows.
    draw_menu_back(nullptr, block, &bounds, true);
    block->flag &= ~BLOCK_LOOP;
  }
  block_draw(C, block);
  if (hovered) {
    /* Native text clipping has updated drawstr with the actual scale and block padding.
     * Keep literal labels intact when no right-hand hint was attached. */
    const std::string_view drawn = hovered->drawstr;
    const size_t sep = (hovered->flag & BUT_HAS_SEP_CHAR) ? drawn.rfind(UI_SEP_CHAR) :
                                                          std::string_view::npos;
    const StringRef label = hovered_item->label;
    const StringRef shortcut = hovered_item->shortcut;
    r_hover->label_clipped = drawn.substr(0, sep) != std::string_view(label.data(), label.size());
    r_hover->shortcut_visible = sep != std::string_view::npos && !shortcut.is_empty() &&
                                drawn.substr(sep + 1) ==
                                    std::string_view(shortcut.data(), shortcut.size());
  }
  block_free(C, block);
}
}  // namespace blender::ui
