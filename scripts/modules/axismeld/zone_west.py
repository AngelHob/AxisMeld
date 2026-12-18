# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""HotboxWestMenu. Share picking masks with the status line and component keys."""

ROWS = (
    ('nurbs', 'N', 'Curves / Surfaces', 'zone.west.nurbs'),
    ('hierarchy', 'NE', 'Pick Hierarchy Root', 'zone.west.hierarchy'),
    ('animation', 'E', 'Armatures', 'zone.west.animation'),
    ('deform', 'SE', 'Lattices / Curves', 'zone.west.deform'),
    ('dynamics', 'S', 'Point Clouds / Volumes / Hair', 'zone.west.dynamics'),
    ('polygons', 'SW', 'Meshes Only', 'zone.west.polygons'),
    ('rendering', 'W', 'Lights / Cameras', 'zone.west.rendering'),
    ('component', 'NW', 'Object / Component', 'zone.west.component'),
)
FACES = ('faces', 'SW', 'Polygon Faces', 'zone.west.faces')
_HIERARCHY = 'zone.west.hierarchy'
_TARGETS = {
    'zone.west.nurbs': 'selection.pick_curve_surface',
    'zone.west.animation': 'selection.pick_animation',
    'zone.west.deform': 'selection.pick_deform',
    'zone.west.dynamics': 'selection.pick_fx',
    'zone.west.polygons': 'selection.pick_mesh',
    'zone.west.rendering': 'selection.pick_rendering',
    'zone.west.component': 'selection.toggle_component',
    'zone.west.faces': 'selection.face_mode',
}


def _faces(context):
    from . import adapter
    return (context.mode in {'OBJECT', 'EDIT_MESH'} and
            adapter.available(context, 'selection.face_mode')[0])


def rows(context):
    # Capture the actual action as a separate command. A context change must never turn
    # a face-mode stroke into a type filter or vice versa at release.
    return (*ROWS[:5], FACES, *ROWS[6:]) if _faces(context) else ROWS


def available(context, key):
    from . import adapter
    if getattr(context.space_data, 'type', '') != 'VIEW_3D':
        return False, 'Requires a 3D viewport'
    if key == _HIERARCHY:
        if context.mode != 'OBJECT' or not hasattr(context.space_data, 'axismeld_pick_root'):
            return False, 'Requires Object Mode'
        return True, ''
    if key not in _TARGETS or (key == 'zone.west.polygons' and _faces(context)):
        return False, 'Selection mode changed'
    return adapter.available(context, _TARGETS[key])


def state(context, key):
    from . import object_picking
    if key == _HIERARCHY:
        return 'checkbox', bool(getattr(context.space_data, 'axismeld_pick_root', False))
    if key == 'zone.west.faces':
        return 'checkbox', context.mode == 'EDIT_MESH' and bool(context.tool_settings.mesh_select_mode[2])
    if key == 'zone.west.component':
        return 'checkbox', context.mode == 'EDIT_MESH'
    preset = object_picking.COMMANDS.get(_TARGETS.get(key))
    if preset and context.mode == 'OBJECT':
        return 'checkbox', object_picking.current(context.space_data) == preset
    return None


def run(context, key):
    from . import adapter
    if key == _HIERARCHY:
        if not available(context, key)[0]:
            return {'CANCELLED'}
        view = context.space_data
        view.axismeld_pick_root = not view.axismeld_pick_root
        context.area.tag_redraw()
        return {'FINISHED'}
    return adapter.run(context, _TARGETS[key], invoke=True)
