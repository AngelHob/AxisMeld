/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edinterface
 *
 * Keep both Channel Box sections visible inside one regular sidebar. The sidebar owns the
 * tabs, docking and zoom. Only the two body clips can scroll. No additional saved regions.
 */

#include <algorithm>
#include <array>
#include <cmath>
#include <memory>

#include "MEM_guardedalloc.h"

#include "BLI_listbase.hh"
#include "BLI_rect.hh"
#include "BLI_string.hh"
#include "BLI_utildefines.hh"

#include "DNA_screen_types.h"
#include "DNA_space_types.h"

#include "BKE_context.hh"
#include "BKE_screen.hh"

#include "ED_screen.hh"

#include "GPU_immediate.hh"
#include "GPU_state.hh"

#include "WM_api.hh"
#include "WM_types.hh"
#include "wm_event_system.hh"

#include "UI_interface_c.hh"
#include "UI_resources.hh"
#include "UI_view2d.hh"

#include "interface_axismeld_channels.hh"
#include "interface_intern.hh"

namespace blender::ui {

enum Section { ChannelBar, Channels, LayerBar, Layers, SectionCount };

struct ChannelStack {
  /* Region-local pixels, upper edges exclusive. No cached Panel, Button or RNA pointers. */
  std::array<rcti, SectionCount> bounds{};
  std::array<int, 2> scroll{};
  std::array<int, 2> limit{};
  rcti grip{};
  float layer_fraction = 0.34f;
  float scale = 1.0f;
  bool active = false;
};

static int section_for(const Panel *panel)
{
  if (!panel || !panel->type) {
    return -1;
  }
  const char *id = panel->type->idname;
  if (STREQ(id, "VIEW3D_PT_axismeld_channels")) {
    return Channels;
  }
  if (STREQ(id, "VIEW3D_PT_axismeld_layers")) {
    return Layers;
  }
  if (STREQ(id, "VIEW3D_PT_axismeld_channel_bar")) {
    return ChannelBar;
  }
  if (STREQ(id, "VIEW3D_PT_axismeld_layer_bar")) {
    return LayerBar;
  }
  return -1;
}

static const rcti *block_clip(const ARegion *region, const Block *block)
{
  const auto &stack = region->runtime->channel_stack;
  if (!stack || !stack->active || !block->panel) {
    return nullptr;
  }
  const int i = section_for(block->panel);
  return i == -1 ? nullptr : &stack->bounds[i];
}

bool channel_stack_hit(const ARegion *region, const Block *block, const int xy[2])
{
  if (const rcti *clip = block_clip(region, block)) {
    const int y = xy[1] - region->winrct.ymin;
    return y >= clip->ymin && y < clip->ymax;
  }
  return true;
}

bool channel_stack_layout(const bContext *C, ARegion *region, const int offset_x, int *x, int *y)
{
  auto &storage = region->runtime->channel_stack;
  const bool was_active = storage && storage->active;
  if (storage) {
    storage->active = false;
  }
  if (region->regiontype != RGN_TYPE_UI || region->winy < 4 || !CTX_wm_area(C) ||
      CTX_wm_area(C)->spacetype != SPACE_VIEW3D ||
      BKE_region_panel_categories_search_filter_visible(region))
  {
    return false;
  }
  std::array<Panel *, SectionCount> parts{};
  for (Panel &panel : region->panels) {
    if (!panel_is_active(&panel)) {
      continue;
    }
    const int i = section_for(&panel);
    /* An add-on or a pinned panel must never be hidden under a custom clip. */
    if (i == -1 || parts[i]) {
      return false;
    }
    parts[i] = &panel;
  }
  if (std::find(parts.begin(), parts.end(), nullptr) != parts.end()) {
    return false;
  }
  if (!storage || storage.use_count() > 1) {
    storage = std::make_shared<ChannelStack>();
  }
  ChannelStack &s = *storage;
  s.active = true;
  View2D &v2d = region->v2d;
  const int height = region->winy;
  const float units = std::max(1.0f, BLI_rctf_size_y(&v2d.cur));
  s.scale = float(height) / units;
  const float unit = UI_UNIT_Y * s.scale;
  const int half = std::clamp(int(std::round(unit * 0.22f)), 1, height / 4);
  const int min_pane = std::min(int(4 * unit) + half, height / 2);
  const int split = std::clamp(
      int(std::round(s.layer_fraction * height)), min_pane, height - min_pane);
  const int upper = split + half;
  const int lower = split - half;
  const int left = int(std::round(offset_x * s.scale));
  const int right = std::min<int>(region->winx,
                                  left + int(std::round(parts[ChannelBar]->sizex * s.scale)));
  auto pixels = [&](const int index) { return int(std::ceil(parts[index]->sizey * s.scale)); };
  const int top_bar_bottom = std::max(upper, height - pixels(ChannelBar));
  const int layer_bar_bottom = std::max(0, lower - pixels(LayerBar));

  s.grip = {left, right, lower, upper};
  s.bounds[ChannelBar] = {left, right, top_bar_bottom, height};
  s.bounds[Channels] = {left, right, upper, top_bar_bottom};
  s.bounds[LayerBar] = {left, right, layer_bar_bottom, lower};
  s.bounds[Layers] = {left, right, 0, layer_bar_bottom};

  *x = 0;
  for (int i = 0; i < SectionCount; i++) {
    Panel &panel = *parts[i];
    const rcti &box = s.bounds[i];
    int offset = 0;
    if (i == Channels || i == Layers) {
      const int pane = i == Channels ? 0 : 1;
      s.limit[pane] = std::max(0, pixels(i) - BLI_rcti_size_y(&box));
      offset = s.scroll[pane] = std::clamp(s.scroll[pane], 0, s.limit[pane]);
    }
    panel.ofsx = panel.runtime->region_ofsx = offset_x;
    panel.ofsy = int(std::round((box.ymax - height + offset) / s.scale)) - panel.sizey;
    *x = std::max(*x, offset_x + panel.sizex);
  }
  /* Use the sidebar's zoom, but don't pan both panes when scrolling one. */
  if (!was_active || v2d.cur.ymax != 0.0f) {
    v2d.cur.ymax = 0.0f;
    v2d.cur.ymin = -units;
  }
  *y = -std::max(1, int(units) - 1);
  return true;
}

void channel_stack_draw_block(const bContext *C, ARegion *region, Block *block)
{
  const rcti *clip = block_clip(region, block);
  if (!clip) {
    block_draw(C, block);
    return;
  }
  int saved[4];
  GPU_scissor_get(saved);
  const int bottom = std::max(saved[1], clip->ymin);
  const int top = std::min(saved[1] + saved[3], clip->ymax);
  if (top > bottom) {
    GPU_scissor(saved[0], bottom, saved[2], top - bottom);
    block_draw(C, block);
    GPU_scissor(saved[0], saved[1], saved[2], saved[3]);
  }
}

static rcti thumb(const ChannelStack &s, const int pane)
{
  const rcti &body = s.bounds[pane ? Layers : Channels];
  const float h = BLI_rcti_size_y(&body);
  if (h <= 0 || !s.limit[pane]) {
    return {};
  }
  const int span = std::min(int(h),
                            std::max(int(UI_UNIT_Y * s.scale), int(h * h / (h + s.limit[pane]))));
  const int top = body.ymax - int(std::round((h - span) * s.scroll[pane] / s.limit[pane]));
  return {body.xmax - std::max(2, int(UI_UNIT_X * s.scale * 0.15f)), body.xmax, top - span, top};
}

void channel_stack_draw_grip(ARegion *region)
{
  const auto &stack = region->runtime->channel_stack;
  if (!stack || !stack->active) {
    return;
  }
  const ChannelStack &s = *stack;
  const rcti &grip = s.grip;
  const int mid = BLI_rcti_cent_y(&grip);
  const int step = std::max(1, int(UI_SCALE_FAC));
  const int center = BLI_rcti_cent_x(&grip);
  const int extent = std::min(int(2 * UI_UNIT_X * s.scale), BLI_rcti_size_x(&grip) / 3);
  const uint pos = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  auto rect = [&](int x1, int y1, int x2, int y2) {
    float xmin, ymin, xmax, ymax;
    view2d_region_to_view(&region->v2d, x1, y1, &xmin, &ymin);
    view2d_region_to_view(&region->v2d, x2, y2, &xmax, &ymax);
    immRectf(pos, xmin, ymin, xmax, ymax);
  };
  float color[4];
  theme::get_color_4fv(TH_PANEL_OUTLINE, color);
  immUniformColor3fv(color);
  rect(grip.xmin, mid, grip.xmax, mid + step);
  theme::get_color_4fv(TH_TEXT, color);
  GPU_blend(GPU_BLEND_ALPHA);
  immUniformColor4f(color[0], color[1], color[2], 0.48f);
  for (int x = center - extent; x < center + extent; x += 4 * step) {
    rect(x, mid - step, x + step, mid + step);
  }
  for (int pane = 0; pane < 2; pane++) {
    if (s.limit[pane]) {
      const rcti knob = thumb(s, pane);
      rect(knob.xmin, knob.ymin, knob.xmax, knob.ymax);
    }
  }
  immUnbindProgram();
  GPU_blend(GPU_BLEND_NONE);
}

struct ChannelDrag {
  std::weak_ptr<ChannelStack> stack;
  int pane;
  int start_y;
  int start_offset;
  float initial_fraction;
};

static void drag_remove(bContext *C, void *userdata)
{
  if (wmWindow *win = CTX_wm_window(C)) {
    WM_cursor_modal_restore(win);
  }
  MEM_delete(static_cast<ChannelDrag *>(userdata));
}

static int drag_handle(bContext *C, const wmEvent *event, void *userdata)
{
  wmWindow *win = CTX_wm_window(C);
  ARegion *region = CTX_wm_region(C);
  ChannelDrag &drag = *static_cast<ChannelDrag *>(userdata);
  const auto stack = drag.stack.lock();
  const bool valid = region && stack && stack->active && region->runtime->channel_stack == stack;
  const bool cancel = ELEM(event->type, EVT_ESCKEY, RIGHTMOUSE, WINDEACTIVATE);
  const bool finish = event->type == LEFTMOUSE && event->val == KM_RELEASE;
  if (valid && (cancel || finish || event->type == MOUSEMOVE)) {
    const int dy = event->xy[1] - drag.start_y;
    if (drag.pane < 0) {
      stack->layer_fraction = cancel ? drag.initial_fraction :
                                       std::clamp(float(drag.start_offset + dy) /
                                                      float(std::max(1, int(region->winy))),
                                                  0.0f,
                                                  1.0f);
    }
    else {
      const int pane = drag.pane;
      const rcti knob = thumb(*stack, pane);
      const int travel = BLI_rcti_size_y(&stack->bounds[pane ? Layers : Channels]) -
                         BLI_rcti_size_y(&knob);
      const int delta = int(
          std::round(float(dy) * stack->limit[pane] / float(std::max(1, travel))));
      stack->scroll[pane] = cancel ? drag.start_offset :
                                     std::clamp(drag.start_offset - delta, 0, stack->limit[pane]);
    }
    ED_region_tag_redraw(region);
  }
  if (!valid || finish || cancel) {
    WM_event_remove_ui_handler(
        &win->runtime->modalhandlers, drag_handle, drag_remove, userdata, true);
    drag_remove(C, userdata);
    WM_event_add_mousemove(win);
    return WM_UI_HANDLER_BREAK;
  }
  return ELEM(event->type, LEFTMOUSE, MOUSEMOVE, WHEELUPMOUSE, WHEELDOWNMOUSE, MOUSEPAN) ?
             WM_UI_HANDLER_BREAK :
             WM_UI_HANDLER_CONTINUE;
}

int channel_stack_event(bContext *C, ARegion *region, const wmEvent *event)
{
  const auto &stack = region->runtime->channel_stack;
  if (!stack || !stack->active || event->modifier != 0 ||
      !BLI_rcti_isect_pt_v(&region->winrct, event->xy))
  {
    return WM_UI_HANDLER_CONTINUE;
  }
  const int x = event->xy[0] - region->winrct.xmin;
  const int y = event->xy[1] - region->winrct.ymin;
  const rcti &grip = stack->grip;
  if (x < grip.xmin || x >= grip.xmax) {
    return WM_UI_HANDLER_CONTINUE;
  }
  const int pane = y < grip.ymin ? 1 : (y >= grip.ymax ? 0 : -1);
  if (ELEM(event->type, WHEELUPMOUSE, WHEELDOWNMOUSE, MOUSEPAN)) {
    if (pane >= 0 && stack->limit[pane]) {
      const int step = std::max(1, int(std::round(2.0f * UI_UNIT_Y * stack->scale)));
      const int delta = event->type == MOUSEPAN ? event->xy[1] - event->prev_xy[1] :
                                                  (event->type == WHEELUPMOUSE ? -step : step);
      stack->scroll[pane] = std::clamp(stack->scroll[pane] + delta, 0, stack->limit[pane]);
      WM_tooltip_clear(C, CTX_wm_window(C));
      ED_region_tag_redraw(region);
      WM_event_add_mousemove(CTX_wm_window(C));
    }
    return WM_UI_HANDLER_BREAK;
  }
  if (pane >= 0) {
    if (!stack->limit[pane]) {
      return WM_UI_HANDLER_CONTINUE;
    }
    const rcti knob = thumb(*stack, pane);
    if (!BLI_rcti_isect_pt(&knob, x, y)) {
      return WM_UI_HANDLER_CONTINUE;
    }
  }
  if (event->type == LEFTMOUSE && event->val == KM_PRESS) {
    wmWindow *win = CTX_wm_window(C);
    ChannelDrag *drag = MEM_new<ChannelDrag>(__func__);
    drag->stack = stack;
    drag->pane = pane;
    drag->start_y = event->xy[1];
    drag->initial_fraction = stack->layer_fraction;
    drag->start_offset = pane == -1 ? BLI_rcti_cent_y(&grip) : stack->scroll[pane];
    WM_tooltip_clear(C, win);
    WM_cursor_modal_set(win, WM_CURSOR_Y_MOVE);
    WM_event_add_ui_handler(
        C, &win->runtime->modalhandlers, drag_handle, drag_remove, drag, eWM_EventHandlerFlag(0));
    return WM_UI_HANDLER_BREAK;
  }
  return WM_UI_HANDLER_CONTINUE;
}

}  // namespace blender::ui
