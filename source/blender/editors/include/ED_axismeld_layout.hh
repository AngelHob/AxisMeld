/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

namespace blender {
struct bContext;
struct bScreen;
struct ReportList;
struct ScrArea;
struct Scene;
struct wmOperatorType;
struct wmWindow;
struct View3D;
struct WorkSpace;

/** Match the current interface, including the first switch after a file load. */
bool ED_axismeld_workspace_visible(const WorkSpace &workspace, const wmWindow *win);

/** Unique adjacent 3D view or validated parent of a floating Properties editor. */
ScrArea *ED_axismeld_properties_source(const bContext *C,
                                       const ScrArea *props,
                                       bScreen *&r_screen);

/** Exact live origin of the detached Tool or Modeling Toolkit page and its owning screen. */
ScrArea *ED_axismeld_tool_source(const bContext *C, bScreen *&r_screen);

/* False only when the caller should fall back to the ordinary N sidebar. */
bool ED_axismeld_outliner_tool(bContext *C, bool show_only, bool &r_success);
bool ED_axismeld_toolbox_visible(const wmWindow *win);
bool ED_axismeld_time_slider_visible(const wmWindow *win);
/* Per-viewport readouts. Keep bits in sync with axismeld.viewport_hud._READOUTS. */
enum AxisMeldHudReadout {
  HUD_PLAYBACK = 1 << 0,
  HUD_LENS = 1 << 1,
  HUD_TIMECODE = 1 << 2,
  HUD_SELECTION = 1 << 3,
  HUD_SYMMETRY = 1 << 4,
  HUD_RENDERER = 1 << 5,
  HUD_PARTICLE_COUNT = 1 << 6,
  HUD_CAPS_LOCK = 1 << 7,
  HUD_CURRENT_ASSET = 1 << 8,
  HUD_IN_VIEW_MESSAGES = 1 << 9,
  HUD_CACHE = 1 << 10,
  HUD_MATERIAL_LOADING = 1 << 11,
  HUD_ARMATURE_DETAILS = 1 << 12,
  HUD_HAIR_CURVES = 1 << 13,
  HUD_PICK_ORDER = 1 << 14,
};
int ED_axismeld_hud_readouts_get(const View3D *view);
void ED_axismeld_hud_readouts_set(View3D *view, int flags);
const char *ED_axismeld_hud_tip(View3D *view,
                               const wmWindow *window,
                               ReportList *reports,
                               bool *r_changed = nullptr);

/* Runtime only. Session zero means the viewport is outside Local View. */
int ED_axismeld_isolate_session_get(const View3D *view);
void ED_axismeld_isolate_session_reset(View3D *view);
bool ED_axismeld_isolate_auto_selected_get(const View3D *view);
void ED_axismeld_isolate_auto_selected_set(View3D *view, bool value);
void ED_axismeld_isolate_auto_new_set(View3D *view, bool value);
int ED_axismeld_isolate_new_override_get(const View3D *view,
                                         const bScreen *screen,
                                         const wmWindow *win);

/* Resolve once per creation batch. Both masks are zero for untouched panels. */
struct AxisMeldNewObjectMasks {
  unsigned short include = 0;
  unsigned short exclude = 0;
};
AxisMeldNewObjectMasks ED_axismeld_isolate_new_masks(const bContext *C,
                                                    bool duplicate_from_edit = false);
void ED_axismeld_isolate_tag(View3D *view, ScrArea *area, bool selection);
void ED_axismeld_isolate_refresh(const bContext *C, View3D *view, bool activate);

void ED_axismeld_sidebar_widths(const View3D *view, int &regular, int &attribute);
void ED_axismeld_sidebar_restore(View3D *view, int regular, int attribute);

/* Input contains geometry and editor identifiers only. Never resolve IDs from another Main. */
bool ED_screen_axismeld_layout_validate(const char *layout);
bool ED_screen_axismeld_layout_build(bScreen *screen, const Scene *scene, const char *layout);
void WORKSPACE_OT_axismeld_layout(wmOperatorType *ot);
void WORKSPACE_OT_axismeld_capture(wmOperatorType *ot);
void WORKSPACE_OT_axismeld_toolbox(wmOperatorType *ot);
}  // namespace blender
