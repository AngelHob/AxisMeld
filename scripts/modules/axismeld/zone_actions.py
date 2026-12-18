# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Immediate, built-in actions for user marking rings. Importable without Blender."""

# Only the first column is persisted. The target is never supplied by a profile.
_ROWS = (
    ('select', 'Select Tool', 'tool.select'),
    ('move', 'Move Tool', 'transform.move'),
    ('rotate', 'Rotate Tool', 'transform.rotate'),
    ('scale', 'Scale Tool', 'transform.scale'),
    ('object', 'Object Mode', 'mode.object'),
    ('vertex', 'Vertex', 'selection.vertex_mode'),
    ('edge', 'Edge', 'selection.edge_mode'),
    ('face', 'Face', 'selection.face_mode'),
    ('select_all', 'Select All', 'selection.select_all'),
    ('deselect_all', 'Clear Selection', 'selection.clear'),
    ('invert_selection', 'Invert Selection', 'selection.invert'),
    ('grow', 'Grow Selection', 'selection.grow'),
    ('shrink', 'Shrink Selection', 'selection.shrink'),
    ('hierarchy', 'Select Hierarchy', 'selection.hierarchy'),
    ('soft_select', 'Soft Select', 'selection.soft'),
    ('frame_all', 'Frame All', 'view.frame_all'),
    ('frame_selected', 'Frame Selected', 'view.focus_selected'),
    ('perspective', 'Perspective View', 'view.perspective'),
    ('front', 'Front View', 'view.front'),
    ('side', 'Side View', 'view.side'),
    ('top', 'Top View', 'view.top'),
    ('left', 'Left View', 'view.left'),
    ('back', 'Back View', 'view.back'),
    ('bottom', 'Bottom View', 'view.bottom'),
    ('wireframe', 'Wireframe', 'view.wireframe'),
    ('shaded', 'Shaded', 'view.shaded'),
    ('xray', 'X-Ray', 'display.xray'),
    ('grid', 'Grid', 'display.grid'),
    ('overlays', 'Overlays', 'display.overlays'),
    ('wire_overlay', 'Wireframe Overlay', 'display.wire_overlay'),
    ('face_orientation', 'Face Orientation', 'display.face_orientation'),
    ('origins', 'Object Origins', 'display.origins'),
    ('snap', 'Enable Snapping', 'snap.enabled'),
    ('snap_grid', 'Absolute Grid (Shared)', 'tool_snap.grid'),
    ('snap_vertex', 'Vertex (Shared)', 'tool_snap.vertex'),
    ('snap_face_center', 'Face Center (Shared)', 'tool_snap.face_center'),
    ('snap_increment', 'Relative Increment (Shared)', 'tool_snap.increment'),
    ('cursor_selected', 'Cursor to Selected', 'snap.cursor_to_selected'),
    ('cursor_active', 'Cursor to Active', 'snap.cursor_to_active'),
    ('cursor_origin', 'Cursor to Origin', 'snap.cursor_to_center'),
    ('pivot_median', 'Median Point', 'pivot.median'),
    ('pivot_individual', 'Individual Origins', 'pivot.individual'),
    ('pivot_active', 'Active Element', 'pivot.active'),
    ('pivot_bounds', 'Bounding Box Center', 'pivot.bounds'),
    ('pivot_cursor', '3D Cursor', 'pivot.cursor'),
)

ACTIONS = {'zone.action.' + suffix: label for suffix, label, _ in _ROWS}
_TARGETS = {'zone.action.' + suffix: target for suffix, _, target in _ROWS}


def available(context, key):
    target = _TARGETS.get(key) if isinstance(key, str) else None
    if not target:
        return False, 'Unknown marking menu action'
    window = getattr(context, 'window', None)
    if (not window or getattr(context.area, 'type', None) != 'VIEW_3D' or
            getattr(context.region, 'type', None) != 'WINDOW'):
        return False, 'Requires a 3D View window'
    # A personal ring cannot finish a modal edit or replay its release as a tool shortcut.
    if any(op.bl_idname != 'VIEW3D_OT_axismeld_hotbox' for op in window.modal_operators):
        return False, 'Finish the active operation first'
    if target.startswith('tool_snap.'):
        from . import tool_snap
        return tool_snap.available(context, target)
    from . import adapter
    if target in adapter.TOOLS and not adapter.is_tool_target(context, target):
        return False, 'Tool unavailable in this mode'
    return adapter.available(context, target)


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    target = _TARGETS[key]
    if target.startswith('tool_snap.'):
        from . import tool_snap
        return tool_snap.run(context, target)
    from . import adapter
    return adapter.run(context, target, invoke=False)
