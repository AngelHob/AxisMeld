/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

namespace blender {
struct bScreen;
struct Scene;
struct wmOperatorType;
struct wmWindow;
struct View3D;

bool ED_axismeld_toolbox_visible(const wmWindow *win);
/* Per-viewport readouts. Keep bits in sync with axismeld.viewport_hud._READOUTS. */
enum AxisMeldHudReadout {
  HUD_PLAYBACK = 1 << 0,
  HUD_LENS = 1 << 1,
  HUD_TIMECODE = 1 << 2,
  HUD_SELECTION = 1 << 3,
  HUD_SYMMETRY = 1 << 4,
  HUD_RENDERER = 1 << 5,
};
int ED_axismeld_hud_readouts_get(const View3D *view);
void ED_axismeld_hud_readouts_set(View3D *view, int flags);

void ED_axismeld_sidebar_widths(const View3D *view, int &regular, int &attribute);
void ED_axismeld_sidebar_restore(View3D *view, int regular, int attribute);

/* Input contains geometry and editor identifiers only. Never resolve IDs from another Main. */
bool ED_screen_axismeld_layout_validate(const char *layout);
bool ED_screen_axismeld_layout_build(bScreen *screen, const Scene *scene, const char *layout);
void WORKSPACE_OT_axismeld_layout(wmOperatorType *ot);
void WORKSPACE_OT_axismeld_capture(wmOperatorType *ot);
}  // namespace blender
