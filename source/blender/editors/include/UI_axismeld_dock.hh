/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <optional>

namespace blender {
struct ARegion;
struct bContext;
struct ScrArea;
struct wmWindow;
struct wmEventHandler_UI;

/** Main Maya workspace with the AxisMeld interface and a regular screen. */
bool screen_maya_layout(const wmWindow *win);
/** Ordinary 3D sidebar in a main Maya layout with right-side Properties. */
bool screen_maya_sidebar_compact(const bContext *C, const ARegion *region);
/** Built-in categories available by explicit selection but not permanent tabs. */
bool screen_maya_sidebar_transient(const bContext *C, const char *category);
/** Rebuilt from the eligible top-level panels of the ordinary 3D sidebar. */
void screen_maya_sidebar_extensions_set(const bContext *C, bool tool, bool item);
/** A Maya view, including detached views and Space-maximized editors. */
bool screen_maya_view_interface(const wmWindow *win);
/** Refresh controls that captured a specific 3D pane before a quad-view change. */
void screen_maya_view_source_changed(wmWindow *win, ScrArea *area);
bool screen_maya_layout_locked(const wmWindow *win);
/** A standalone sidebar retains a native 3D space solely for panel context. */
bool screen_dock_is_sidebar_page(const ScrArea *area);
/** An expanded strip containing multiple tabs, regardless of label compression. */
bool screen_dock_wheel_hit(const wmWindow *win, const ScrArea *area, const int xy[2]);
/** Empty editor header space may start a group drag, never an interactive control. */
bool screen_dock_header_hit(const wmWindow *win,
                            const ScrArea *area,
                            const ARegion *region,
                            const int xy[2]);
bool screen_maya_panel_ready(bContext *C, wmWindow *child);
bool screen_maya_panel_pair(wmWindow *owner, ScrArea *area, wmWindow *child, ScrArea *floating);
wmWindow *screen_maya_float_panel(bContext *C);
bool screen_maya_return_panel(bContext *C, wmWindow *child);
struct MayaPaneSplit {
  bool side_by_side;
  bool three;
  bool copy_right_or_top;
  /** Set only by North layouts, whose exact editor stack is checked by the owner. */
  int north_editor = 0;
  /** Only the North shader/result split uses an image editor instead of the extra Outliner. */
  unsigned int north_render_uid = 0;
};
bool screen_maya_can_split(bContext *C, MayaPaneSplit split);
ScrArea *screen_maya_split(bContext *C, MayaPaneSplit split, ScrArea *&extra);
bool screen_maya_restore_panes(
    bContext *C, ScrArea *copy, ScrArea *extra, MayaPaneSplit split, bool execute);

namespace ui {
struct Button;
struct Layout;

/** Container and float actions for the native Area.ui_type button. */
void axismeld_editor_type_menu(bContext *C, Layout &layout, const int xy[2]);

/** Portion of the Channel Box sidebar allocated to layers, in ten-thousandths. */
constexpr int channel_split_default = 3400;
constexpr int channel_layer_split_default = 2600;
constexpr int channel_modifier_split_default = 5300;
int channel_modifier_split_get(const ARegion &region);
void channel_modifier_split_set(ARegion &region, int split);
int channel_split_get(const ARegion &region);
void channel_split_set(ARegion &region, int split);

/** Draw-only override for a pending Channel Box drag in this block. */
std::optional<bool> channel_drag_selection(const Button *but);

/** Passive panel animation, never an active drag or button interaction. */
bool panel_handler_is_animating(const wmEventHandler_UI &handler);

/** Only the visible main-window shelf is a destination for hotbox clicks. */
bool axismeld_shelf_visible(wmWindow *win);

/* Defer active-sidebar collapse until release. A drag or cancel must not
 * touch the original sidebar geometry. */
bool dock_is_category(bContext *C, ARegion *region, const Button *but);
void dock_select_category(bContext *C, ARegion *region, const char *page);

}  // namespace ui
}  // namespace blender
