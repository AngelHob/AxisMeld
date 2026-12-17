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
void ED_axismeld_sidebar_widths(const View3D *view, int &regular, int &attribute);
void ED_axismeld_sidebar_restore(View3D *view, int regular, int attribute);

/* Input contains geometry and editor identifiers only. Never resolve IDs from another Main. */
bool ED_screen_axismeld_layout_validate(const char *layout);
bool ED_screen_axismeld_layout_build(bScreen *screen, const Scene *scene, const char *layout);
void WORKSPACE_OT_axismeld_layout(wmOperatorType *ot);
void WORKSPACE_OT_axismeld_capture(wmOperatorType *ot);
}  // namespace blender
