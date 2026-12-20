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
#include <utility>

#include "MEM_guardedalloc.h"

#include "BLI_listbase.hh"
#include "BLI_rect.hh"
#include "BLI_string.hh"
#include "BLI_utildefines.hh"
#include "BLI_vector.hh"

#include "DNA_screen_types.h"
#include "DNA_space_types.h"
#include "DNA_userdef_types.h"

#include "BKE_context.hh"
#include "BKE_screen.hh"
#include "BKE_wm_runtime.hh"

#include "BLT_translation.hh"

#include "ED_screen.hh"

#include "GPU_immediate.hh"
#include "GPU_state.hh"

#include "WM_api.hh"
#include "WM_types.hh"
#include "wm_event_system.hh"

#include "UI_axismeld_dock.hh"
#include "UI_interface_c.hh"
#include "UI_resources.hh"
#include "UI_view2d.hh"

#include "interface_axismeld_channels.hh"
#include "interface_intern.hh"

namespace blender::ui {

enum Section { ChannelBar, Channels, LayerBar, Layers, SectionCount };

static constexpr float default_layer_fraction = channel_split_default / 10000.0f;

enum class ChannelHover { None, Divider, UpperThumb, LowerThumb };

struct ChannelStack {
  /* Region-local pixels, upper edges exclusive. No cached Panel, Button or RNA pointers. */
  std::array<rcti, SectionCount> bounds{};
  std::array<int, 2> scroll{};
  int other_layer_scroll = 0;
  bool animation_page = false;
  bool reveal_input = false;
  std::array<int, 2> limit{};
  /* Compact headers share the body clip, but are not pan handles. */
  std::array<int, 2> inline_header{};
  rcti grip{};
  int split_min = 0;
  int split_max = 0;
  float layer_fraction = default_layer_fraction;
  ChannelHover hover = ChannelHover::None;
  float scale = 1.0f;
  bool active = false;
};

int channel_split_get(const ARegion &region)
{
  const auto &stack = region.runtime->channel_stack;
  return stack ? std::clamp(int(std::round(stack->layer_fraction * 10000.0f)), 1, 9999) :
                 channel_split_default;
}

void channel_split_set(ARegion &region, const int split)
{
  auto &stack = region.runtime->channel_stack;
  if (!stack && split == channel_split_default) {
    return;
  }
  if (!stack || stack.use_count() > 1) {
    stack = std::make_shared<ChannelStack>();
  }
  stack->layer_fraction = std::clamp(split, 1, 9999) / 10000.0f;
}

static int section_for(const Panel *panel)
{
  if (!panel || !panel->type) {
    return -1;
  }
  /* A registered child, including a nested add-on panel, shares its root's clip. */
  const PanelType *type = panel->type;
  while (type->parent) {
    type = type->parent;
  }
  const char *id = type->idname;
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

bool channel_stack_active(const ARegion *region)
{
  const auto &stack = region->runtime->channel_stack;
  return stack && stack->active;
}

void channel_stack_reveal_input(ARegion *region)
{
  region->runtime->channel_stack->reveal_input = true;
  ED_region_tag_redraw(region);
}

static const rcti *block_clip(const ARegion *region, const Block *block)
{
  const auto &stack = region->runtime->channel_stack;
  if (!stack || !stack->active || !block->panel) {
    return nullptr;
  }
  const int i = section_for(block->panel);
  /* Other admitted roots belong to the upper scroller. */
  return &stack->bounds[i == -1 ? Channels : i];
}

bool channel_stack_hit(const ARegion *region, const Block *block, const int xy[2])
{
  if (const rcti *clip = block_clip(region, block)) {
    const int y = xy[1] - region->winrct.ymin;
    return y >= clip->ymin && y < clip->ymax;
  }
  return true;
}

/* offset_panel_block already expressed the button rectangle relative to the panel bottom.
 * Use the newly laid-out field, not a cached rectangle or a retained button pointer. */
static int reveal_channel_scroll(Panel &panel,
                                 const bool reveal_input,
                                 const int header,
                                 const float scale,
                                 const int height,
                                 const int scroll)
{
  Block *block = panel.runtime->block;
  const Button *first = block->first_but();
  if (!first) {
    return scroll;
  }
  const auto requested = button_context_string_get(first, "axismeld_reveal_channel");
  if (!requested && !reveal_input) {
    return scroll;
  }
  for (const Button &button : block->buttons()) {
    if (requested) {
      const auto row = button_context_string_get(&button, "axismeld_channel_row");
      if (!row || *row != *requested) {
        continue;
      }
    }
    else if (!button.active || !button.editstr ||
             !button_context_string_get(&button, "axismeld_channel"))
    {
      continue;
    }
    const float origin = float(header + panel.sizey);
    const int top = int(std::floor((origin - button.rect.ymax) * scale));
    const int bottom = int(std::ceil((origin - button.rect.ymin) * scale));
    if (bottom - top > height) {
      return top + (bottom - top - height) / 2;
    }
    return std::clamp(scroll, bottom - height, top);
  }
  return scroll;
}

bool channel_stack_layout(const bContext *C, ARegion *region, const int offset_x, int *x, int *y)
{
  auto &storage = region->runtime->channel_stack;
  const bool was_active = storage && storage->active;
  const bool reveal_input = storage && std::exchange(storage->reveal_input, false);
  if (storage) {
    storage->active = false;
  }
  if (region->regiontype != RGN_TYPE_UI || region->winy < 4 || !CTX_wm_area(C) ||
      CTX_wm_area(C)->spacetype != SPACE_VIEW3D ||
      BKE_region_panel_categories_search_filter_visible(region) ||
      (region->flag & RGN_FLAG_SEARCH_FILTER_ACTIVE))
  {
    return false;
  }
  std::array<Panel *, SectionCount> parts{};
  Vector<Panel *, 4> extras;
  for (Panel &panel : region->panels) {
    if (!panel_is_active(&panel)) {
      continue;
    }
    if (!panel.type || panel_is_dragging(&panel)) {
      return false;
    }
    const int i = section_for(&panel);
    if (i == -1) {
      /* The native layout supplies active roots, including one block per list item.
       * Child panels are positioned recursively after this pass. */
      if (panel.type->parent || !panel.runtime->block) {
        return false;
      }
      extras.append(&panel);
      continue;
    }
    if (parts[i]) {
      return false;
    }
    parts[i] = &panel;
  }
  if (std::find(parts.begin(), parts.end(), nullptr) != parts.end()) {
    return false;
  }
  if (extras.size() > 1) {
    std::stable_sort(extras.begin(), extras.end(), [](const Panel *a, const Panel *b) {
      return a->sortorder < b->sortorder;
    });
  }
  /* panel_size_y includes the header and open descendants. A closed root retains its
   * expanded sizey, but only its header counts towards the scrollable extent. */
  const int gap = int(UI_PANEL_MARGIN_Y);
  int extra_height = extras.is_empty() ? 0 : gap;
  for (const Panel *panel : extras) {
    const char *category = panel->type->category;
    const bool same_category = STREQ(category, parts[Channels]->type->category);
    if (panel->type->flag & PANEL_TYPE_INSTANCED) {
      /* Unlike regular panels, instances cannot be pinned across tabs. Keep the native
       * layout until the list has been rebuilt after a drag-and-drop reorder. */
      if (!category[0] || !same_category || (panel->flag & PNL_INSTANCED_LIST_ORDER_CHANGED)) {
        return false;
      }
    }
    else if (category[0] && !same_category && !(panel->flag & PNL_PIN)) {
      return false;
    }
    const bool background = panel_should_show_background(region, panel->type);
    extra_height += (background ? gap : 0) + panel_size_y(panel);
  }
  if (!storage || storage.use_count() > 1) {
    const float fraction = storage ? storage->layer_fraction : default_layer_fraction;
    storage = std::make_shared<ChannelStack>();
    storage->layer_fraction = fraction;
  }
  ChannelStack &s = *storage;
  /* Switch before clamping to the new content height. An empty NLA page must not
   * reset the collection list. The marker also works with icon-only tabs. */
  for (const Button &button : parts[LayerBar]->runtime->block->buttons()) {
    if (const auto page = button_context_string_get(&button, "axismeld_layer_page")) {
      const bool animation = *page == "ANIM";
      if (animation != s.animation_page) {
        std::swap(s.scroll[1], s.other_layer_scroll);
        s.animation_page = animation;
      }
      break;
    }
  }
  if (!was_active) {
    s.hover = ChannelHover::None;
  }
  s.active = true;
  View2D &v2d = region->v2d;
  const int height = region->winy;
  const float units = std::max(1.0f, BLI_rctf_size_y(&v2d.cur));
  s.scale = float(height) / units;
  const float unit = UI_UNIT_Y * s.scale;
  const int half = std::clamp(int(std::round(unit * 0.22f)), 1, height / 4);
  auto pixels = [&](const int index) { return int(std::ceil(parts[index]->sizey * s.scale)); };
  const int row = std::max(1, int(std::ceil(unit)));
  const int free_height = height - 2 * half - pixels(ChannelBar) - pixels(LayerBar);
  /* In a very short sidebar, let the two headers scroll with their respective bodies.
   * Otherwise reserve both measured bars (Layers may wrap) plus one or two rows each. */
  const bool compact = free_height < 2 * row;
  const int body_min = compact ? std::min(row, height / 2 - half) :
                                 std::min(2 * row, free_height / 2);
  const int min_upper = half + body_min + (compact ? 0 : pixels(ChannelBar));
  const int min_lower = half + body_min + (compact ? 0 : pixels(LayerBar));
  const int split = std::clamp(
      int(std::round(s.layer_fraction * height)), min_lower, height - min_upper);
  const int upper = split + half;
  const int lower = split - half;
  const int left = int(std::round(offset_x * s.scale));
  const int right = std::min<int>(region->winx,
                                  left + int(std::round(parts[ChannelBar]->sizex * s.scale)));
  const int top_bar_bottom = compact ? height : height - pixels(ChannelBar);
  const int layer_bar_bottom = compact ? lower : lower - pixels(LayerBar);

  s.split_min = min_lower;
  s.split_max = height - min_upper;
  s.grip = {left, right, lower, upper};
  s.bounds[ChannelBar] = {left, right, top_bar_bottom, height};
  s.bounds[Channels] = {left, right, upper, top_bar_bottom};
  s.bounds[LayerBar] = {left, right, layer_bar_bottom, lower};
  s.bounds[Layers] = {left, right, 0, layer_bar_bottom};
  s.inline_header = {compact ? pixels(ChannelBar) : 0, compact ? pixels(LayerBar) : 0};
  if (compact) {
    s.bounds[ChannelBar] = s.bounds[Channels];
    s.bounds[LayerBar] = s.bounds[Layers];
  }

  *x = 0;
  for (int i = 0; i < SectionCount; i++) {
    Panel &panel = *parts[i];
    const rcti &box = s.bounds[i];
    int offset = 0;
    if (compact || i == Channels || i == Layers) {
      const int pane = i < LayerBar ? 0 : 1;
      const int bar = pane ? LayerBar : ChannelBar;
      const int body = pane ? Layers : Channels;
      const int units_y = parts[body]->sizey + (pane ? 0 : extra_height) +
                          (compact ? parts[bar]->sizey : 0);
      const int content = int(std::ceil(units_y * s.scale));
      s.limit[pane] = std::max(0, content - BLI_rcti_size_y(&box));
      /* Compact mode positions the scrolling header first. Resolve the offset before
       * either panel is positioned so the two cannot separate for a frame. */
      if (i == (compact ? ChannelBar : Channels) && s.limit[0] > 0) {
        s.scroll[0] = reveal_channel_scroll(*parts[Channels],
                                            reveal_input,
                                            compact ? parts[ChannelBar]->sizey : 0,
                                            s.scale,
                                            BLI_rcti_size_y(&box),
                                            s.scroll[0]);
      }
      offset = s.scroll[pane] = std::clamp(s.scroll[pane], 0, s.limit[pane]);
    }
    if (i == Channels && !compact && extras.is_empty() && panel.sizey == panel.blocksizey &&
        !s.limit[0])
    {
      /* Center only the empty selection hint, following the divider without a redraw timer. */
      const Button *first = panel.runtime->block->first_but();
      if (first && button_context_string_get(first, "axismeld_empty_channels")) {
        offset -= (BLI_rcti_size_y(&box) - pixels(Channels)) / 2;
      }
    }
    panel.ofsx = panel.runtime->region_ofsx = offset_x;
    panel.ofsy = int(std::round((box.ymax - height + offset) / s.scale)) - panel.sizey;
    if (compact && (i == Channels || i == Layers)) {
      panel.ofsy -= parts[i == Channels ? ChannelBar : LayerBar]->sizey;
    }
    *x = std::max(*x, offset_x + panel.sizex);
  }
  int bottom = parts[Channels]->ofsy;
  for (Panel *panel : extras) {
    const bool background = panel_should_show_background(region, panel->type);
    panel->runtime->region_ofsx = offset_x;
    panel->ofsx = offset_x + (background ? int(UI_PANEL_MARGIN_X) : 0);
    bottom -= (background ? gap : 0) + panel_size_y(panel);
    panel->ofsy = bottom - (panel_is_closed(panel) ? panel->sizey : 0);
    *x = std::max(*x, panel->ofsx + panel->sizex);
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
  if (h < 2 || !s.limit[pane]) {
    return {};
  }
  /* Reserve travel even when a single button fills the entire pane. */
  const int two_rows = int(std::round(2.0f * UI_UNIT_Y * s.scale));
  const int max_span = int(h) < two_rows ? int(h) / 2 : int(h) - 1;
  const int span = std::min(max_span,
                            std::max(int(UI_UNIT_Y * s.scale),
                                     int(h * h / (h + s.limit[pane]))));
  const int top = body.ymax - int(std::round((h - span) * s.scroll[pane] / s.limit[pane]));
  return {body.xmax - std::max(2, int(UI_UNIT_X * s.scale * 0.15f)), body.xmax, top - span, top};
}

void channel_stack_clear_hover(ARegion *region)
{
  const auto &stack = region->runtime->channel_stack;
  if (stack && stack->hover != ChannelHover::None) {
    stack->hover = ChannelHover::None;
    ED_region_tag_redraw_no_rebuild(region);
  }
}

static ChannelHover thumb_hover(const int pane)
{
  return pane ? ChannelHover::LowerThumb : ChannelHover::UpperThumb;
}

void channel_stack_draw_background(ARegion *region)
{
  const auto &stack = region->runtime->channel_stack;
  if (!stack || !stack->active) {
    return;
  }
  const ChannelStack &s = *stack;
  const rcti &body = s.bounds[Layers];
  const int inset = std::max(1, int(std::round(0.35f * UI_UNIT_X * s.scale)));
  /* In compact mode the header scrolls in the body too. Keep its own background. */
  if (s.bounds[LayerBar].ymin == body.ymin || BLI_rcti_size_x(&body) <= 2 * inset ||
      BLI_rcti_size_y(&body) <= inset + 1)
  {
    return;
  }
  float xmin, ymin, xmax, ymax;
  view2d_region_to_view(&region->v2d, body.xmin + inset, body.ymin + inset, &xmin, &ymin);
  view2d_region_to_view(&region->v2d, body.xmax - inset, body.ymax - 1, &xmax, &ymax);
  float ink[4];
  theme::get_color_4fv(TH_TEXT, ink);
  const float tone = (ink[0] + ink[1] + ink[2] > 1.5f) ? 0.0f : 1.0f;
  const uint pos = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  GPU_blend(GPU_BLEND_ALPHA);
  immUniformColor4f(tone, tone, tone, tone == 0.0f ? 0.16f : 0.12f);
  immRectf(pos, xmin, ymin, xmax, ymax);
  immUnbindProgram();
  GPU_blend(GPU_BLEND_NONE);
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
  const bool hot = s.hover == ChannelHover::Divider;
  theme::get_color_4fv(hot ? TH_TEXT_HI : TH_TEXT, color);
  GPU_blend(GPU_BLEND_ALPHA);
  if (hot) {
    immUniformColor4f(color[0], color[1], color[2], 0.13f);
    rect(grip.xmin, grip.ymin, grip.xmax, grip.ymax);
  }
  immUniformColor4f(color[0], color[1], color[2], hot ? 0.38f : 0.09f);
  rect(grip.xmin, mid, grip.xmax, mid + step);
  immUniformColor4f(color[0], color[1], color[2], hot ? 0.90f : 0.48f);
  for (int x = center - extent; x < center + extent; x += 4 * step) {
    rect(x, mid - step, x + step, mid + step);
  }
  for (int pane = 0; pane < 2; pane++) {
    if (s.limit[pane]) {
      const rcti knob = thumb(s, pane);
      if (!BLI_rcti_size_y(&knob)) {
        continue;
      }
      const rcti &body = s.bounds[pane ? Layers : Channels];
      theme::get_color_4fv(TH_TEXT, color);
      immUniformColor4f(color[0], color[1], color[2], 0.07f);
      rect(knob.xmin, body.ymin, knob.xmax, body.ymax);
      immUniformColor4f(color[0], color[1], color[2], s.hover == thumb_hover(pane) ? 0.85f : 0.48f);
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
  std::array<int, 2> scroll_origin;
  bool animation_page;
  int pan_rate = 0; /* Zero keeps the original left-button divider/scrollbar behavior. */
};

/* Esc may end the modal handler before the mouse is released outside the sidebar. */
static int pan_release(bContext *C, const wmEvent *event, void * /*userdata*/)
{
  if (event->type != WINDEACTIVATE && event->type != MIDDLEMOUSE) {
    return WM_UI_HANDLER_CONTINUE;
  }
  WM_event_remove_ui_handler(
      &CTX_wm_window(C)->runtime->modalhandlers, pan_release, nullptr, nullptr, true);
  return event->type == MIDDLEMOUSE && event->val == KM_RELEASE ? WM_UI_HANDLER_BREAK :
                                                                 WM_UI_HANDLER_CONTINUE;
}

static void drag_remove(bContext *C, void *userdata)
{
  const ChannelDrag &drag = *static_cast<ChannelDrag *>(userdata);
  if (drag.pan_rate) {
    /* Also handles teardown by the window manager without a final mouse event. */
    if (const auto stack = drag.stack.lock()) {
      if (drag.pane == 1 && drag.animation_page != stack->animation_page) {
        stack->other_layer_scroll = drag.start_offset;
      }
      else {
        stack->scroll[drag.pane] = drag.start_offset;
      }
      ARegion *region = CTX_wm_region(C);
      if (region && region->runtime->channel_stack == stack) {
        ED_region_tag_redraw(region);
      }
    }
  }
  if (wmWindow *win = CTX_wm_window(C)) {
    WM_cursor_modal_restore(win);
    win->tag_cursor_refresh = true;
  }
  MEM_delete(static_cast<ChannelDrag *>(userdata));
}

static int drag_handle(bContext *C, const wmEvent *event, void *userdata)
{
  wmWindow *win = CTX_wm_window(C);
  ARegion *region = CTX_wm_region(C);
  ChannelDrag &drag = *static_cast<ChannelDrag *>(userdata);
  const auto stack = drag.stack.lock();
  const bool valid = region && stack && stack->active && region->runtime->channel_stack == stack &&
                     (!drag.pan_rate || screen_maya_view_interface(win)) &&
                     (drag.pane != 1 || drag.animation_page == stack->animation_page);
  const bool cancel = ELEM(event->type, EVT_ESCKEY, RIGHTMOUSE, WINDEACTIVATE);
  const bool finish = event->type == (drag.pan_rate ? MIDDLEMOUSE : LEFTMOUSE) &&
                      event->val == KM_RELEASE;
  if (valid && (cancel || finish || event->type == MOUSEMOVE)) {
    const int dy = event->xy[1] - drag.start_y;
    if (drag.pane < 0) {
      /* A taller pane temporarily clamps its scroll at layout time. Start each preview
       * from the same rows so the path taken by the divider cannot lose their offsets. */
      if (stack->scroll[0] != drag.scroll_origin[0] &&
          stack->scroll[0] != std::min(drag.scroll_origin[0], stack->limit[0]))
      {
        /* Respect a separate request to reveal a channel during the drag. */
        drag.scroll_origin[0] = stack->scroll[0];
      }
      stack->scroll[0] = drag.scroll_origin[0];
      if (drag.animation_page == stack->animation_page) {
        stack->scroll[1] = drag.scroll_origin[1];
      }
      else {
        stack->other_layer_scroll = drag.scroll_origin[1];
      }
      const int split = std::clamp(drag.start_offset + dy, stack->split_min, stack->split_max);
      /* A click must not commit a temporary height constraint from a very short window. */
      stack->layer_fraction = (cancel || dy == 0) ? drag.initial_fraction :
                                                   float(split) / std::max(1, int(region->winy));
    }
    else if (drag.pan_rate) {
      /* Content follows the pointer. Both coordinates and limits are in window pixels. */
      stack->scroll[drag.pane] = std::clamp(
          drag.start_offset + dy * drag.pan_rate, 0, stack->limit[drag.pane]);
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
    if (drag.pan_rate && valid && finish && !cancel) {
      drag.pan_rate = 0; /* Commit only on release over the original stack's lifetime. */
    }
    else if (drag.pan_rate && !finish && event->type != WINDEACTIVATE) {
      WM_event_add_ui_handler(nullptr,
                              &win->runtime->modalhandlers,
                              pan_release,
                              nullptr,
                              nullptr,
                              eWM_EventHandlerFlag(0));
    }
    WM_event_remove_ui_handler(
        &win->runtime->modalhandlers, drag_handle, drag_remove, userdata, true);
    drag_remove(C, userdata);
    WM_event_add_mousemove(win);
    return WM_UI_HANDLER_BREAK;
  }
  if (drag.pan_rate && event->type == MIDDLEMOUSE) {
    return WM_UI_HANDLER_BREAK;
  }
  return ELEM(event->type, LEFTMOUSE, MOUSEMOVE, WHEELUPMOUSE, WHEELDOWNMOUSE, MOUSEPAN) ?
             WM_UI_HANDLER_BREAK :
             WM_UI_HANDLER_CONTINUE;
}

static ARegion *channel_divider_tip(
    bContext *C, ARegion *region, int * /*pass*/, double * /*delay*/, bool *r_exit_on_event)
{
  *r_exit_on_event = true;
  const wmEvent *event = CTX_wm_window(C)->runtime->eventstate;
  const auto &stack = region->runtime->channel_stack;
  if (!(U.flag & USER_TOOLTIPS) || !stack || !stack->active ||
      stack->hover != ChannelHover::Divider || !event || event->modifier ||
      CTX_wm_manager(C)->runtime->drags.first_)
  {
    return nullptr;
  }
  /* The divider may have moved in a resize while the tooltip was pending. */
  const int x = event->xy[0] - region->winrct.xmin;
  const int y = event->xy[1] - region->winrct.ymin;
  const rcti &grip = stack->grip;
  if (x < grip.xmin || x >= grip.xmax || y < grip.ymin || y >= grip.ymax) {
    return nullptr;
  }
  const float position[2] = {float(event->xy[0]), float(event->xy[1])};
  return tooltip_create_from_func(
      C,
      [](TooltipData &data) {
        tooltip_text_field_add(data,
                               TIP_("Drag to resize. Double-click to restore the default split"),
                               {},
                               TIP_STYLE_NORMAL,
                               TIP_LC_MAIN);
      },
      position);
}

int channel_stack_event(bContext *C, ARegion *region, const wmEvent *event)
{
  const auto &stack = region->runtime->channel_stack;
  if (!stack || !stack->active) {
    return WM_UI_HANDLER_CONTINUE;
  }
  const int x = event->xy[0] - region->winrct.xmin;
  const int y = event->xy[1] - region->winrct.ymin;
  const rcti &grip = stack->grip;
  const bool inside = !event->modifier && x >= grip.xmin && x < grip.xmax && y >= 0 &&
                      y < region->winy;
  const int pane = y < grip.ymin ? 1 : (y >= grip.ymax ? 0 : -1);
  const rcti knob = pane >= 0 ? thumb(*stack, pane) : rcti{};
  const bool on_thumb = x >= knob.xmin && x < knob.xmax && y >= knob.ymin && y < knob.ymax;
  if (event->type == MOUSEMOVE) {
    ChannelHover hover = ChannelHover::None;
    if (inside && pane < 0) {
      hover = ChannelHover::Divider;
    }
    else if (inside && on_thumb) {
      hover = thumb_hover(pane);
    }
    wmWindow *win = CTX_wm_window(C);
    if (WM_cursor_modal_is_set_ok(win)) {
      if (hover != ChannelHover::None) {
        WM_cursor_set(win, WM_CURSOR_Y_MOVE);
      }
      else if (stack->hover != ChannelHover::None && win->cursor == WM_CURSOR_Y_MOVE) {
        ED_region_cursor_set(win, CTX_wm_area(C), region);
      }
    }
    const wmTooltipState *tip = CTX_wm_screen(C)->tool_tip;
    if (hover == ChannelHover::Divider && (U.flag & USER_TOOLTIPS) &&
        !CTX_wm_manager(C)->runtime->drags.first_)
    {
      if (!tip) {
        WM_tooltip_timer_init(C, win, CTX_wm_area(C), region, channel_divider_tip);
      }
    }
    else if (tip && tip->init == channel_divider_tip && tip->region_from == region) {
      WM_tooltip_clear(C, win);
    }
    if (hover != stack->hover) {
      stack->hover = hover;
      ED_region_tag_redraw_no_rebuild(region);
    }
    return WM_UI_HANDLER_CONTINUE;
  }
  const bool pan = event->type == MIDDLEMOUSE && event->val == KM_PRESS &&
                   !event->keymodifier && ELEM(event->modifier, KM_ALT, KM_ALT | KM_CTRL);
  if (pan) {
    if (pane < 0 || !stack->limit[pane] || !screen_maya_view_interface(CTX_wm_window(C)) ||
        CTX_wm_manager(C)->runtime->drags.first_)
    {
      return WM_UI_HANDLER_CONTINUE;
    }
    const rcti &body = stack->bounds[pane ? Layers : Channels];
    const int header = std::max(0, stack->inline_header[pane] - stack->scroll[pane]);
    const Button *active = region_find_active_but(region);
    if (x < body.xmin || x >= body.xmax || y < body.ymin || y >= body.ymax - header ||
        (x >= knob.xmin && x < knob.xmax) || (active && button_is_editing(active)))
    {
      return WM_UI_HANDLER_CONTINUE;
    }
  }
  else if (!inside) {
    return WM_UI_HANDLER_CONTINUE;
  }
  if (pane < 0 && event->type == LEFTMOUSE && event->val == KM_DBL_CLICK) {
    stack->layer_fraction = default_layer_fraction;
    WM_tooltip_clear(C, CTX_wm_window(C));
    ED_region_tag_redraw(region);
    WM_event_add_mousemove(CTX_wm_window(C));
    return WM_UI_HANDLER_BREAK;
  }
  if (ELEM(event->type, WHEELUPMOUSE, WHEELDOWNMOUSE, MOUSEPAN)) {
    if (pane >= 0 && stack->limit[pane]) {
      const int height = BLI_rcti_size_y(&stack->bounds[pane ? Layers : Channels]);
      const int two_rows = std::max(1, int(std::round(2.0f * UI_UNIT_Y * stack->scale)));
      const int step = height < two_rows ? std::max(1, height / 2) : two_rows;
      const int delta = event->type == MOUSEPAN ? event->xy[1] - event->prev_xy[1] :
                                                  (event->type == WHEELUPMOUSE ? -step : step);
      stack->scroll[pane] = std::clamp(stack->scroll[pane] + delta, 0, stack->limit[pane]);
      WM_tooltip_clear(C, CTX_wm_window(C));
      ED_region_tag_redraw(region);
      WM_event_add_mousemove(CTX_wm_window(C));
    }
    return WM_UI_HANDLER_BREAK;
  }
  if (pan || (event->type == LEFTMOUSE && event->val == KM_PRESS)) {
    wmWindow *win = CTX_wm_window(C);
    if (!pan && pane >= 0 && !on_thumb) {
      const rcti &body = stack->bounds[pane ? Layers : Channels];
      if (x < knob.xmin || x >= knob.xmax || y < body.ymin || y >= body.ymax) {
        return WM_UI_HANDLER_CONTINUE;
      }
      const int step = std::max(1, int(std::round(UI_UNIT_Y * stack->scale)));
      const int height = BLI_rcti_size_y(&body);
      const int page = std::max(height / 2, height - step);
      const int delta = y < knob.ymin ? page : -page;
      stack->scroll[pane] = std::clamp(stack->scroll[pane] + delta, 0, stack->limit[pane]);
      WM_tooltip_clear(C, win);
      ED_region_tag_redraw(region);
      WM_event_add_mousemove(win);
      return WM_UI_HANDLER_BREAK;
    }
    ChannelDrag *drag = MEM_new<ChannelDrag>(__func__);
    drag->stack = stack;
    drag->pane = pane;
    drag->pan_rate = pan ? ((event->modifier & KM_CTRL) ? 3 : 1) : 0;
    drag->animation_page = stack->animation_page;
    drag->start_y = event->xy[1];
    drag->initial_fraction = stack->layer_fraction;
    drag->scroll_origin = stack->scroll;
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
