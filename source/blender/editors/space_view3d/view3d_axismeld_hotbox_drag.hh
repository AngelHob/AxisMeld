/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

namespace blender::axismeld {
struct CameraDrag {
  const char *command;
  const char *row;
  const char *op;
};

inline constexpr CameraDrag camera_drags[] = {
    {"view.tumble", "maya.pane.view.camera_tools.tumble_tool", "VIEW3D_OT_rotate"},
    {"view.track", "maya.pane.view.camera_tools.track_tool", "VIEW3D_OT_move"},
    {"view.dolly", "maya.pane.view.camera_tools.dolly_tool", "VIEW3D_OT_dolly"},
    {"view.zoom_box", "maya.pane.view.camera_tools.zoom_tool", "VIEW3D_OT_zoom_border"},
    {"view.roll", "maya.pane.view.camera_tools.roll_tool", "VIEW3D_OT_view_roll"},
};
}  // namespace blender::axismeld
