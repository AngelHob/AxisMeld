/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edinterface
 *
 * Channel Box in Properties and the fallback sidebar. Each body scrolls independently
 * in the original region, keeping the host's zoom and native panel controls.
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

enum Section { ChannelBar, Channels, LayerBar, Layers, ModifierBar, Modifiers, SectionCount };
static constexpr std::array<Section, 3> bodies = {Channels, Layers, Modifiers};
static constexpr std::array<Section, 3> bars = {ChannelBar, LayerBar, ModifierBar};

enum class ChannelHover { None, Divider, ModifierDivider, UpperThumb, LowerThumb, ModifierThumb };

struct Divider {
  rcti grip{};
  int minimum = 0;
  int maximum = 0;
  float fraction = 0.0f;
};

struct ChannelStack {
  /* Region-local pixels, upper edges exclusive. No cached Panel, Button or RNA pointers. */
  std::array<rcti, SectionCount> bounds{};
  std::array<int, 3> scroll{};
  int other_layer_scroll = 0;
  bool animation_page = false;
  bool reveal_input = false;
  std::array<int, 3> limit{};
  /* Compact headers share the body clip, but are not pan handles. */
  std::array<int, 3> inline_header{};
  Divider layer;
  Divider modifier;
  bool three_panes = false;
  ChannelHover hover = ChannelHover::None;
  float scale = 1.0f;
  bool active = false;
};

static int layer_default(const ARegion &region)
{
  return region.regiontype == RGN_TYPE_WINDOW ? channel_layer_split_default : channel_split_default;
}

/* Store committed sizes with the native per-region view state. Heights are
 * fractions in ten-thousandths, so the split survives a DPI or size change. */
static constexpr char layer_view[] = "AxisMeld.Common.Layers";
static constexpr char modifier_view[] = "AxisMeld.Common.Modifiers";

static std::pair<int, int> saved_splits(const ARegion &region)
{
  const std::pair<int, int> defaults{layer_default(region), channel_modifier_split_default};
  if (region.regiontype != RGN_TYPE_WINDOW) {
    return defaults;
  }
  auto result = defaults;
  for (const uiViewStateLink &item : region.view_states) {
    if (STREQ(item.idname, layer_view)) {
      result.first = item.state.custom_height;
    }
    else if (STREQ(item.idname, modifier_view)) {
      result.second = item.state.custom_height;
    }
  }
  return (result.first > 0 && result.first < result.second && result.second < 10000) ?
             result :
             defaults;
}

static void store_split(ARegion &region, const bool upper, const int value)
{
  if (region.regiontype != RGN_TYPE_WINDOW) {
    return;
  }
  const char *name = upper ? modifier_view : layer_view;
  for (uiViewStateLink &item : region.view_states) {
    if (STREQ(item.idname, name)) {
      item.state.custom_height = value;
      return;
    }
  }
  if (value != (upper ? channel_modifier_split_default : channel_layer_split_default)) {
    uiViewStateLink *item = MEM_new<uiViewStateLink>(__func__);
    STRNCPY(item->idname, name);
    item->state.custom_height = value;
    BLI_addhead(&region.view_states, item);
  }
}

static ChannelStack &ensure_stack(ARegion &region)
{
  auto &stack = region.runtime->channel_stack;
  if (!stack || stack.use_count() > 1) {
    auto fresh = std::make_shared<ChannelStack>();
    const auto [lower, upper] = saved_splits(region);
    fresh->layer.fraction = stack ? stack->layer.fraction : lower / 10000.0f;
    fresh->modifier.fraction = stack ? stack->modifier.fraction : upper / 10000.0f;
    stack = std::move(fresh);
  }
  return *stack;
}

static int split_value(const Divider &divider)
{
  return std::clamp(int(std::round(divider.fraction * 10000.0f)), 1, 9999);
}

int channel_split_get(const ARegion &region)
{
  const auto &stack = region.runtime->channel_stack;
  return stack ? split_value(stack->layer) : saved_splits(region).first;
}

void channel_split_set(ARegion &region, const int split)
{
  if (region.runtime->channel_stack || split != layer_default(region)) {
    ensure_stack(region).layer.fraction = std::clamp(split, 1, 9999) / 10000.0f;
    store_split(region, false, std::clamp(split, 1, 9999));
  }
}

int channel_modifier_split_get(const ARegion &region)
{
  const auto &stack = region.runtime->channel_stack;
  return stack ? split_value(stack->modifier) : saved_splits(region).second;
}

void channel_modifier_split_set(ARegion &region, const int split)
{
  if (region.runtime->channel_stack || split != channel_modifier_split_default) {
    ensure_stack(region).modifier.fraction = std::clamp(split, 1, 9999) / 10000.0f;
    store_split(region, true, std::clamp(split, 1, 9999));
  }
}

bool channel_stack_host(const ScrArea *area, const ARegion *region)
{
  if (!area || !region) {
    return false;
  }
  if (area->spacetype == SPACE_VIEW3D) {
    return region->regiontype == RGN_TYPE_UI;
  }
  if (area->spacetype == SPACE_PROPERTIES && region->regiontype == RGN_TYPE_WINDOW) {
    const auto *space = area->spacedata.first_as<SpaceProperties>();
    return space && space->mainb == BCONTEXT_AXISMELD_CHANNEL;
  }
  return false;
}

static bool modifier_instance(const PanelType *type)
{
  return (type->flag & PANEL_TYPE_INSTANCED) && STREQ(type->context, "modifier");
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
  if (STREQ(id, "PROPERTIES_PT_axismeld_modifier_bar")) {
    return ModifierBar;
  }
  if (STREQ(id, "PROPERTIES_PT_axismeld_modifiers") || modifier_instance(type)) {
    return Modifiers;
  }
  if (STR_ELEM(id, "VIEW3D_PT_axismeld_channels", "PROPERTIES_PT_axismeld_channels")) {
    return Channels;
  }
  if (STR_ELEM(id, "VIEW3D_PT_axismeld_layers", "PROPERTIES_PT_axismeld_layers")) {
    return Layers;
  }
  if (STR_ELEM(id, "VIEW3D_PT_axismeld_channel_bar", "PROPERTIES_PT_axismeld_channel_bar")) {
    return ChannelBar;
  }
  if (STR_ELEM(id, "VIEW3D_PT_axismeld_layer_bar", "PROPERTIES_PT_axismeld_layer_bar")) {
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
  if (storage && storage.use_count() > 1) {
    ensure_stack(*region);
  }
  const bool was_active = storage && std::exchange(storage->active, false);
  const bool reveal_input = storage && std::exchange(storage->reveal_input, false);
  if (!channel_stack_host(CTX_wm_area(C), region)) {
    if (storage && (was_active || storage->three_panes)) {
      /* Invalidate modal weak references without losing either saved divider. */
      const int layer = channel_split_get(*region);
      const int modifier = channel_modifier_split_get(*region);
      storage.reset();
      channel_split_set(*region, layer);
      channel_modifier_split_set(*region, modifier);
    }
    return false;
  }
  const bool three = region->regiontype == RGN_TYPE_WINDOW;
  const int count = three ? 3 : 2;
  if (region->winy < count + 2 * (count - 1) ||
      BKE_region_panel_categories_search_filter_visible(region) ||
      (region->flag & RGN_FLAG_SEARCH_FILTER_ACTIVE))
  {
    return false;
  }
  std::array<Panel *, SectionCount> parts{};
  Vector<Panel *, 4> extras;
  Vector<Panel *, 4> modifiers;
  for (Panel &panel : region->panels) {
    if (!panel_is_active(&panel)) {
      continue;
    }
    if (!panel.type || panel_is_dragging(&panel)) {
      return false;
    }
    if (three && modifier_instance(panel.type) && !panel.type->parent) {
      modifiers.append(&panel);
      continue;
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
  for (int pane = 0; pane < count; pane++) {
    if (!parts[bars[pane]] || !parts[bodies[pane]]) {
      return false;
    }
  }
  for (auto *list : {&extras, &modifiers}) {
    if (list->size() > 1) {
      std::stable_sort(list->begin(), list->end(), [](const Panel *a, const Panel *b) {
        return a->sortorder < b->sortorder;
      });
    }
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
  int modifier_height = modifiers.is_empty() ? 0 : gap;
  for (const Panel *panel : modifiers) {
    const bool background = panel_should_show_background(region, panel->type);
    modifier_height += (background ? gap : 0) + panel_size_y(panel);
  }
  ChannelStack &s = ensure_stack(*region);
  s.three_panes = three;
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
  const int half = std::clamp(
      int(std::round(unit * 0.22f)), 1, (height - count) / (2 * (count - 1)));
  auto pixels = [&](const int index) { return int(std::ceil(parts[index]->sizey * s.scale)); };
  const int row = std::max(1, int(std::ceil(unit)));
  const int available = height - 2 * half * (count - 1);
  const int free_height = available - pixels(ChannelBar) - pixels(LayerBar) -
                          (three ? pixels(ModifierBar) : 0);
  /* Very short windows scroll the headers with their own bodies. Never persist a clamp. */
  const bool compact = free_height < count * row;
  const int body_min = compact ? std::min(row, available / count) :
                                 std::min(2 * row, free_height / count);
  const int min_upper = half + body_min + (compact ? 0 : pixels(ChannelBar));
  const int min_lower = half + body_min + (compact ? 0 : pixels(LayerBar));
  const int middle = three ? 2 * half + body_min + (compact ? 0 : pixels(ModifierBar)) : 0;
  const int lower = std::clamp(
      int(std::round(s.layer.fraction * height)), min_lower, height - min_upper - middle);
  const int upper = three ? std::clamp(int(std::round(s.modifier.fraction * height)),
                                       lower + middle,
                                       height - min_upper) :
                            lower;
  const int left = int(std::round(offset_x * s.scale));
  const int right = std::min<int>(region->winx,
                                  left + int(std::round(parts[ChannelBar]->sizex * s.scale)));
  s.layer.minimum = min_lower;
  s.layer.maximum = three ? upper - middle : height - min_upper;
  s.layer.grip = {left, right, lower - half, lower + half};
  if (three) {
    s.modifier.minimum = lower + middle;
    s.modifier.maximum = height - min_upper;
    s.modifier.grip = {left, right, upper - half, upper + half};
  }

  const int tops[] = {height, lower - half, upper - half};
  const int bottoms[] = {upper + half, 0, lower + half};
  const int added[] = {extra_height, 0, modifier_height};
  *x = 0;
  for (int pane = 0; pane < count; pane++) {
    const int bar = bars[pane], body = bodies[pane];
    const int top = tops[pane], bottom = bottoms[pane];
    const int bar_bottom = top - (compact ? 0 : pixels(bar));
    s.bounds[body] = {left, right, bottom, bar_bottom};
    const rcti &box = s.bounds[body];
    s.bounds[bar] = compact ? box : rcti{left, right, bar_bottom, top};
    s.inline_header[pane] = compact ? pixels(bar) : 0;
    const int inline_units = compact ? parts[bar]->sizey : 0;
    const int units_y = parts[body]->sizey + added[pane] + inline_units;
    const int content = int(std::ceil(units_y * s.scale));
    s.limit[pane] = std::max(0, content - BLI_rcti_size_y(&box));
    if (body == Channels && s.limit[pane] > 0) {
      s.scroll[pane] = reveal_channel_scroll(*parts[Channels],
                                             reveal_input,
                                             inline_units,
                                             s.scale,
                                             BLI_rcti_size_y(&box),
                                             s.scroll[pane]);
    }
    s.scroll[pane] = std::clamp(s.scroll[pane], 0, s.limit[pane]);
    int offset = s.scroll[pane];
    auto position = [&](Panel &panel, const int edge, const int scroll, const int preceding) {
      panel.ofsx = panel.runtime->region_ofsx = offset_x;
      panel.ofsy = int(std::round((edge - height + scroll) / s.scale)) - panel.sizey - preceding;
      *x = std::max(*x, offset_x + panel.sizex);
    };
    position(*parts[bar], top, compact ? offset : 0, 0);
    Panel &panel = *parts[body];
    if (body == Channels && !compact && extras.is_empty() && panel.sizey == panel.blocksizey &&
        !s.limit[pane])
    {
      const Button *first = panel.runtime->block->first_but();
      if (first && button_context_string_get(first, "axismeld_empty_channels")) {
        offset -= (BLI_rcti_size_y(&box) - pixels(Channels)) / 2;
      }
    }
    position(panel, bar_bottom, offset, inline_units);
  }

  auto append_panels = [&](Panel &root, const Vector<Panel *, 4> &list) {
    int bottom = root.ofsy;
    for (Panel *panel : list) {
      const bool background = panel_should_show_background(region, panel->type);
      panel->runtime->region_ofsx = offset_x;
      panel->ofsx = offset_x + (background ? int(UI_PANEL_MARGIN_X) : 0);
      bottom -= (background ? gap : 0) + panel_size_y(panel);
      panel->ofsy = bottom - (panel_is_closed(panel) ? panel->sizey : 0);
      *x = std::max(*x, panel->ofsx + panel->sizex);
    }
  };
  append_panels(*parts[Channels], extras);
  if (three) {
    append_panels(*parts[Modifiers], modifiers);
  }
  /* Use the host's zoom without panning the other panes. */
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
  const rcti &body = s.bounds[bodies[pane]];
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
  return pane == 2 ? ChannelHover::ModifierThumb :
                     (pane == 1 ? ChannelHover::LowerThumb : ChannelHover::UpperThumb);
}

static void draw_layer_pane(ARegion *region, const bool frame)
{
  const auto &stack = region->runtime->channel_stack;
  if (!stack || !stack->active) {
    return;
  }
  const ChannelStack &s = *stack;
  const bool display = s.three_panes && !s.animation_page;
  if (frame && !display) {
    return;
  }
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
  if (!frame) {
    const float opacity = tone == 0.0f ? (display ? 0.40f : 0.16f) : (display ? 0.32f : 0.12f);
    immUniformColor4f(tone, tone, tone, opacity);
    immRectf(pos, xmin, ymin, xmax, ymax);
  }
  else {
    /* Frame the pane, including the empty space below the last collection.
     * Stay outside the cards so their selection outlines remain intact. */
    const int step = std::max(1, int(std::round(UI_SCALE_FAC)));
    float x, y;
    view2d_region_to_view(
        &region->v2d, body.xmin + inset + step, body.ymin + inset + step, &x, &y);
    const float dx = x - xmin;
    const float dy = y - ymin;
    if (xmax - xmin > 2 * dx && ymax - ymin > 2 * dy) {
      immUniformColor4f(ink[0], ink[1], ink[2], 0.31f);
      immRectf(pos, xmin, ymin, xmax, ymin + dy);
      immRectf(pos, xmin, ymax - dy, xmax, ymax);
      immRectf(pos, xmin, ymin + dy, xmin + dx, ymax - dy);
      immRectf(pos, xmax - dx, ymin + dy, xmax, ymax - dy);
    }
  }
  immUnbindProgram();
  GPU_blend(GPU_BLEND_NONE);
}

void channel_stack_draw_background(ARegion *region)
{
  draw_layer_pane(region, false);
}

void channel_stack_draw_grip(ARegion *region)
{
  draw_layer_pane(region, true);
  const auto &stack = region->runtime->channel_stack;
  if (!stack || !stack->active) {
    return;
  }
  const ChannelStack &s = *stack;
  const int step = std::max(1, int(UI_SCALE_FAC));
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
  GPU_blend(GPU_BLEND_ALPHA);
  auto draw_divider = [&](const rcti &grip, const ChannelHover highlight) {
    const int mid = BLI_rcti_cent_y(&grip);
    const int center = BLI_rcti_cent_x(&grip);
    const int extent = std::min(int(2 * UI_UNIT_X * s.scale), BLI_rcti_size_x(&grip) / 3);
    const bool hot = s.hover == highlight;
    theme::get_color_4fv(hot ? TH_TEXT_HI : TH_TEXT, color);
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
  };
  draw_divider(s.layer.grip, ChannelHover::Divider);
  if (s.three_panes) {
    draw_divider(s.modifier.grip, ChannelHover::ModifierDivider);
  }
  for (int pane = 0; pane < (s.three_panes ? 3 : 2); pane++) {
    if (s.limit[pane]) {
      const rcti knob = thumb(s, pane);
      if (!BLI_rcti_size_y(&knob)) {
        continue;
      }
      const rcti &body = s.bounds[bodies[pane]];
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
  bool upper_divider;
  int start_y;
  int start_offset;
  float initial_fraction;
  std::array<int, 3> scroll_origin;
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
  const bool valid = channel_stack_host(CTX_wm_area(C), region) && stack && stack->active &&
                     region->runtime->channel_stack == stack &&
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
      stack->scroll[2] = drag.scroll_origin[2];
      Divider &divider = drag.upper_divider ? stack->modifier : stack->layer;
      const int split = std::clamp(drag.start_offset + dy, divider.minimum, divider.maximum);
      /* A click must not commit a temporary height constraint from a very short window. */
      divider.fraction = (cancel || dy == 0) ? drag.initial_fraction :
                                               float(split) / std::max(1, int(region->winy));
      if (finish && dy != 0 && !cancel) {
        store_split(*region, drag.upper_divider, split_value(divider));
      }
    }
    else if (drag.pan_rate) {
      /* Content follows the pointer. Both coordinates and limits are in window pixels. */
      stack->scroll[drag.pane] = std::clamp(
          drag.start_offset + dy * drag.pan_rate, 0, stack->limit[drag.pane]);
    }
    else {
      const int pane = drag.pane;
      const rcti knob = thumb(*stack, pane);
      const int travel = BLI_rcti_size_y(&stack->bounds[bodies[pane]]) -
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
      !ELEM(stack->hover, ChannelHover::Divider, ChannelHover::ModifierDivider) ||
      !channel_stack_host(CTX_wm_area(C), region) || !event || event->modifier ||
      CTX_wm_manager(C)->runtime->drags.first_)
  {
    return nullptr;
  }
  /* The divider may have moved in a resize while the tooltip was pending. */
  const int x = event->xy[0] - region->winrct.xmin;
  const int y = event->xy[1] - region->winrct.ymin;
  const rcti &grip = stack->hover == ChannelHover::ModifierDivider ? stack->modifier.grip :
                                                                    stack->layer.grip;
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
  if (!stack || !stack->active || !channel_stack_host(CTX_wm_area(C), region)) {
    return WM_UI_HANDLER_CONTINUE;
  }
  const int x = event->xy[0] - region->winrct.xmin;
  const int y = event->xy[1] - region->winrct.ymin;
  const bool upper = stack->three_panes && y >= stack->modifier.grip.ymin;
  Divider &divider = upper ? stack->modifier : stack->layer;
  const rcti &grip = divider.grip;
  const bool inside = !event->modifier && x >= grip.xmin && x < grip.xmax && y >= 0 &&
                      y < region->winy;
  int pane = -1;
  if (y < grip.ymin) {
    pane = 1;
  }
  else if (y >= grip.ymax) {
    pane = stack->three_panes && !upper ? 2 : 0;
  }
  const rcti knob = pane >= 0 ? thumb(*stack, pane) : rcti{};
  const bool on_thumb = x >= knob.xmin && x < knob.xmax && y >= knob.ymin && y < knob.ymax;
  if (event->type == MOUSEMOVE) {
    ChannelHover hover = ChannelHover::None;
    if (inside && pane < 0) {
      hover = upper ? ChannelHover::ModifierDivider : ChannelHover::Divider;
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
    if (ELEM(hover, ChannelHover::Divider, ChannelHover::ModifierDivider) &&
        (U.flag & USER_TOOLTIPS) &&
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
    const rcti &body = stack->bounds[bodies[pane]];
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
    const int target = upper ? channel_modifier_split_default : layer_default(*region);
    divider.fraction = target / 10000.0f;
    if (stack->three_panes) {
      /* Resetting a single divider must never displace the neighboring one. */
      const int desired = int(std::round(divider.fraction * region->winy));
      if ((upper && desired < divider.minimum) || (!upper && desired > divider.maximum)) {
        divider.fraction = float(upper ? divider.minimum : divider.maximum) / region->winy;
      }
    }
    store_split(*region, upper, split_value(divider));
    WM_tooltip_clear(C, CTX_wm_window(C));
    ED_region_tag_redraw(region);
    WM_event_add_mousemove(CTX_wm_window(C));
    return WM_UI_HANDLER_BREAK;
  }
  if (ELEM(event->type, WHEELUPMOUSE, WHEELDOWNMOUSE, MOUSEPAN)) {
    if (pane >= 0 && stack->limit[pane]) {
      const int height = BLI_rcti_size_y(&stack->bounds[bodies[pane]]);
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
      const rcti &body = stack->bounds[bodies[pane]];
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
    drag->upper_divider = upper;
    drag->initial_fraction = divider.fraction;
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
