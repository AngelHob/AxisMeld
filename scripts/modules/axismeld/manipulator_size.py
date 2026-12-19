# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya transform tool handle size, scoped to the invoking viewport."""

LARGER = 'view.manipulator_larger'
SMALLER = 'view.manipulator_smaller'

_TOOLS = {'builtin.move', 'builtin.rotate', 'builtin.scale', 'builtin.transform'}
_SIZES = tuple(2 ** (step / 4) for step in range(-4, 5))


def available(context, key):
    if key not in (LARGER, SMALLER):
        return False, "Unknown manipulator size command"
    view = getattr(context, 'space_data', None)
    if (not view or view.type != 'VIEW_3D' or
            getattr(context.region, 'type', None) != 'WINDOW' or
            not hasattr(view, 'axismeld_manipulator_size')):
        return False, "Use a 3D Viewport"

    from bl_ui.space_axismeld_layout import is_maya_panel
    from .commands import PRESET_NAME

    config = context.window_manager.keyconfigs.active
    if (not config or config.name != PRESET_NAME or not context.window or
            context.screen.show_fullscreen or not is_maya_panel(context)):
        return False, "Use a Maya layout 3D Viewport"
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    if not (view.show_gizmo and view.show_gizmo_tool and tool and tool.idname in _TOOLS):
        return False, "Show the Move, Rotate, Scale or Transform tool gizmo"
    return True, ""


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    view = context.space_data
    current = view.axismeld_manipulator_size
    # Skip float32 round-off at each stop. Consume the key at either limit as well.
    if key == LARGER:
        target = next((size for size in _SIZES if size > current + 1e-6), None)
    else:
        target = next((size for size in reversed(_SIZES) if size < current - 1e-6), None)
    if target is not None:
        view.axismeld_manipulator_size = target
    return {'FINISHED'}
