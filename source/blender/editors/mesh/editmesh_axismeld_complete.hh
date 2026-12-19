/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <algorithm>
#include <cmath>
#include <cstring>

#include "BLI_rect.hh"
#include "BLI_string.hh"
#include "BLI_utildefines.hh"
#include "BLT_lang.hh"
#include "BLT_translation.hh"
#include "DNA_screen_types.h"
#include "DNA_theme_types.h"
#include "DNA_userdef_types.h"
#include "ED_screen.hh"
#include "GPU_state.hh"
#include "UI_interface_c.hh"
#include "UI_resources.hh"
#include "WM_event_types.hh"
#include "WM_types.hh"

namespace blender::ed::mesh::isolate::loopcut {

enum class CompleteAction { Wait, Accept, Cancel };

struct CompleteMenu {
  bool active = false;
  CompleteAction hover = CompleteAction::Wait;
  const ARegion *owner = nullptr; /* Identity only, valid for the owning modal gesture. */
  rcti window{}, visible{}, north{}, south{};
  int press_x = 0, press_y = 0, dead = 0;
  float scale = 1.0f;
  uiFontStyle font{};
  const char *accept = nullptr;
  const char *cancel = nullptr;
};

inline void complete_begin(CompleteMenu &menu, ARegion *region, const wmEvent &event)
{
  menu = {};
  menu.window = region->winrct;
  menu.visible = *ED_region_visible_rect(region);
  menu.press_x = event.xy[0] - menu.window.xmin;
  menu.press_y = event.xy[1] - menu.window.ymin;
  const int width = BLI_rcti_size_x(&menu.visible);
  const int height = BLI_rcti_size_y(&menu.visible);
  if (width < 24 || height < 32 ||
      !BLI_rcti_isect_pt(&menu.visible, menu.press_x, menu.press_y))
  {
    return;
  }

  menu.scale = std::min({UI_SCALE_FAC, height / 38.0f, width / 32.0f});
  const float scale = menu.scale;
  const int pad = std::max(1, int(2 * scale));
  const int row = std::min(int(24 * scale), (height - 2 * pad - int(8 * scale)) / 2);
  const int gap = std::min(int(27 * scale), (height - 2 * pad) / 2 - row);
  menu.dead = std::min(gap, std::max(2, int(6 * scale)));
  menu.font = ui::style_get_dpi()->widget;
  const int font_height = ui::fontstyle_height_max(&menu.font);
  if (font_height > row - pad) {
    menu.font.points *= float(row - pad) / font_height;
  }

  const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
  menu.accept = zh ? "完成工具" : "Complete Tool";
  menu.cancel = zh ? "取消" : "Cancel";
  const auto text_width = [&]() {
    return std::max(ui::fontstyle_string_width(&menu.font, menu.accept),
                    ui::fontstyle_string_width(&menu.font, menu.cancel));
  };
  if (text_width() + 4 * pad > width) {
    menu.accept = zh ? "完成" : "Done";
  }
  const int measured = text_width();
  if (measured > width - 4 * pad) {
    menu.font.points *= float(width - 4 * pad) / measured;
  }

  const int half = std::min(width / 2 - pad, std::max(int(47 * scale), measured / 2 + 4 * pad));
  const int x = std::clamp(menu.press_x, menu.visible.xmin + pad + half,
                           menu.visible.xmax - pad - half);
  const int y = std::clamp(menu.press_y, menu.visible.ymin + pad + row + gap,
                           menu.visible.ymax - pad - row - gap);
  menu.north = {x - half, x + half, y + gap, y + gap + row};
  menu.south = {x - half, x + half, y - gap - row, y - gap};
  menu.owner = region;
  menu.active = true;
}

inline CompleteAction complete_hit(const CompleteMenu &menu, const wmEvent &event)
{
  const int x = event.xy[0] - menu.window.xmin;
  const int y = event.xy[1] - menu.window.ymin;
  const int dx = std::abs(x - menu.press_x);
  const int dy = y - menu.press_y;
  /* An edge-clamped button can be directly under the initial press. A tap never commits. */
  if (!BLI_rcti_isect_pt(&menu.visible, x, y) ||
      (dx <= menu.dead && std::abs(dy) <= menu.dead))
  {
    return CompleteAction::Wait;
  }
  if (BLI_rcti_isect_pt(&menu.north, x, y)) {
    return CompleteAction::Accept;
  }
  if (BLI_rcti_isect_pt(&menu.south, x, y)) {
    return CompleteAction::Cancel;
  }
  /* Permit a fast vertical stroke past its target, never across the neutral gap. */
  if (x < menu.north.xmin || x > menu.north.xmax) {
    return CompleteAction::Wait;
  }
  if (dy > dx && y > menu.north.ymax) {
    return CompleteAction::Accept;
  }
  if (-dy > dx && y < menu.south.ymin) {
    return CompleteAction::Cancel;
  }
  return CompleteAction::Wait;
}

inline CompleteAction complete_event(CompleteMenu &menu, ARegion *region, const wmEvent &event)
{
  if (!menu.active) {
    if (region && event.type == RIGHTMOUSE && event.val == KM_PRESS && !event.modifier &&
        !event.keymodifier)
    {
      complete_begin(menu, region, event);
      if (menu.active) {
        ED_region_tag_redraw(region);
      }
    }
    return CompleteAction::Wait;
  }

  const bool release = event.type == RIGHTMOUSE && event.val == KM_RELEASE;
  const bool move = ELEM(event.type, MOUSEMOVE, INBETWEEN_MOUSEMOVE);
  if (!region || region != menu.owner || !BLI_rcti_compare(&region->winrct, &menu.window) ||
      !BLI_rcti_compare(ED_region_visible_rect(region), &menu.visible) ||
      ELEM(event.type, WINDEACTIVATE, EVT_BUT_CANCEL, EVT_ESCKEY) ||
      (event.val == KM_PRESS && (ISKEYBOARD(event.type) || ELEM(event.type, LEFTMOUSE, MIDDLEMOUSE))) ||
      ((move || release) && (event.modifier || event.keymodifier)))
  {
    menu = {};
    if (region) {
      ED_region_tag_redraw(region);
    }
    return CompleteAction::Wait;
  }
  if (move || release) {
    const CompleteAction hit = complete_hit(menu, event);
    if (release) {
      menu = {};
      ED_region_tag_redraw(region);
      return hit;
    }
    if (menu.hover != hit) {
      menu.hover = hit;
      ED_region_tag_redraw(region);
    }
  }
  return CompleteAction::Wait;
}

inline void complete_draw(const CompleteMenu &menu, const ARegion *region)
{
  if (!menu.active || !region || region != menu.owner ||
      !BLI_rcti_compare(&region->winrct, &menu.window))
  {
    return;
  }

  const GPUBlend blend = GPU_blend_get();
  const GPUDepthTest depth = GPU_depth_test_get();
  GPU_depth_test(GPU_DEPTH_NONE);
  GPU_blend(GPU_BLEND_ALPHA);
  const uiWidgetColors &colors = ui::theme::theme_get()->tui.wcol_menu;
  ui::draw_roundbox_corner_set(ui::CNR_ALL);
  const auto button = [&](const rcti &bounds, const char *label, const CompleteAction action) {
    const bool selected = menu.hover == action;
    const uchar *inner = selected ? colors.inner_sel : colors.inner;
    const uchar *outline = selected ? colors.outline_sel : colors.outline;
    const uchar *text = selected ? colors.text_sel : colors.text;
    float fill[4], edge[4];
    for (int i = 0; i < 4; i++) {
      fill[i] = inner[i] / 255.0f;
      edge[i] = outline[i] / 255.0f;
    }
    fill[3] = 1.0f;
    const rctf box = {float(bounds.xmin), float(bounds.xmax), float(bounds.ymin), float(bounds.ymax)};
    ui::draw_roundbox_4fv_ex(&box, fill, nullptr, 1.0f, edge, menu.scale, 4 * menu.scale);
    const ui::FontStyleDrawParams params{ui::UI_STYLE_TEXT_CENTER, 0, false};
    ui::fontstyle_draw(&menu.font, &bounds, label, std::strlen(label), text, &params);
  };
  button(menu.north, menu.accept, CompleteAction::Accept);
  button(menu.south, menu.cancel, CompleteAction::Cancel);

  const float x = 0.5f * (menu.north.xmin + menu.north.xmax);
  const float y = 0.5f * (menu.north.ymin + menu.south.ymax);
  const float r = std::min(menu.scale * 5.0f, (menu.north.ymin - menu.south.ymax) * 0.35f);
  const rctf dot = {x - r, x + r, y - r, y + r};
  constexpr float fill[] = {0.5f, 0.5f, 0.5f, 1.0f};
  constexpr float edge[] = {0.0f, 0.0f, 0.0f, 1.0f};
  ui::draw_roundbox_4fv_ex(&dot, fill, nullptr, 1.0f, edge, menu.scale, r);
  GPU_blend(blend);
  GPU_depth_test(depth);
}

}  // namespace blender::ed::mesh::isolate::loopcut
