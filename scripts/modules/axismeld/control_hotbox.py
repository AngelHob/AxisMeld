# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pointer-only curve, surface and lattice marking menus. No persistent menu registration."""

from . import cad_hotbox

ROOT = 'context.control_points'
LIST = 'context.control_menu'
ROOTS = frozenset({ROOT, LIST})
MODES = {'CURVE': 'EDIT_CURVE', 'SURFACE': 'EDIT_SURFACE', 'LATTICE': 'EDIT_LATTICE'}
# Positions follow dagMenuProc. Never compact the holes of a sparser domain.
_RING = {
    'object': ('NE', 'Object Mode'), 'cv': ('W', 'Control Vertex'),
    'curve': ('N', 'Curve Point'), 'edit': ('S', 'Edit Point'), 'hull': ('E', 'Hull'),
    'isoparm': ('N', 'Isoparm'), 'surface': ('S', 'Surface Point'), 'lattice': ('N', 'Lattice Point'),
    'face': ('SW', 'Surface Patch'), 'uv': ('SE', 'Surface UV'),
}
_ACTIONS = {
    'select_all': 'Select All', 'clear': 'Deselect All', 'invert': 'Invert Selection',
    'more': 'Grow Selection', 'less': 'Shrink Selection', 'native': 'Blender Context Menu…',
}
_UNSUPPORTED = {
    'face': 'Surface patches have no independent face selection in Blender',
    'uv': 'Surface parameters are not mesh UV coordinates',
}
_COMMAND_ROWS = {root + '.' + key: 'control.' + key
                 for root, keys in ((ROOT, _RING), (LIST, _ACTIONS))
                 for key in keys if key not in _UNSUPPORTED}
_COMMAND_ROWS.update({(ROOT if row[0] else LIST) + '.' + key: 'control.' + key
                      for key, row in cad_hotbox.ROWS.items()})
COMMANDS = frozenset(_COMMAND_ROWS.values())
_PICKS = {'curve': 'selection.curve_point', 'edit': 'selection.edit_point',
          'isoparm': 'selection.isoparm', 'surface': 'selection.surface_point'}
_VISIBLE = {'SURFACE': 'axismeld_surface_cvs', 'LATTICE': 'axismeld_lattice_points'}
_SELECT = {'select_all': 'SELECT', 'clear': 'DESELECT', 'invert': 'INVERT'}


def valid_slot(node, parent, depth):
    identifier = node['id']
    if identifier in ROOTS:
        return (parent == 'internal' and depth == 2 and node['kind'] == 'menu' and
                node.get('presentation') == ('radial' if identifier == ROOT else 'list') and
                bool(node['children']))
    if parent not in ROOTS:
        return not (identifier.startswith((ROOT + '.', LIST + '.')) or node['command'].startswith('control.'))
    prefix, _, key = identifier.rpartition('.')
    if (parent != prefix or depth != 3 or node['children'] or 'indicator' in node or
            node.get('direction') != (_RING.get(key, cad_hotbox.ROWS.get(key, (None,)))[0] if parent == ROOT else None)):
        return False
    if identifier == LIST + '.sep':
        return node['kind'] == 'separator'
    if parent == ROOT and key in _UNSUPPORTED:
        return node['kind'] == 'disabled'
    return node['kind'] == 'command' and _COMMAND_ROWS.get(identifier) == node['command']


def rmb_domain(context):
    return cad_hotbox.subject(context) or domain(context)


def domain(context):
    """The native press still owns the hover pick and the original mesh fallback."""
    obj = getattr(context, 'active_object', None)
    if (not obj or obj.type not in MODES or context.mode not in {'OBJECT', MODES[obj.type]} or
            getattr(context.area, 'type', '') != 'VIEW_3D' or
            getattr(context.region, 'type', '') != 'WINDOW' or context.screen.show_fullscreen or
            context.window_manager.is_interface_locked or not context.scene.is_editable or
            not obj.is_editable or not obj.data or not obj.data.is_editable or
            obj.override_library or obj.data.override_library):
        return None
    from bl_ui.space_axismeld_layout import is_maya
    if not is_maya(context) or not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data):
        return None
    if context.mode == 'OBJECT':
        if not obj.select_get(view_layer=context.view_layer) or obj.hide_select or obj.mode != 'OBJECT':
            return None
    elif context.edit_object != obj:
        return None
    return shape_for(obj)


def shape_for(obj):
    if obj.type == 'CURVE':
        splines = obj.data.splines
        if splines and all(s.type == 'BEZIER' for s in splines):
            return 'BEZIER'
    return obj.type


def _ring_keys(shape):
    if shape == 'LATTICE':
        return ('lattice', 'object')
    if shape == 'SURFACE':
        return ('isoparm', 'cv', 'surface', 'hull', 'face', 'uv', 'object')
    if shape == 'BEZIER':
        return ('curve', 'cv', 'hull', 'object')
    return ('curve', 'cv', 'edit', 'hull', 'object')


def _selection_ops(context):
    import bpy
    if context.mode == 'OBJECT':
        return bpy.ops.object
    return bpy.ops.lattice if context.mode == 'EDIT_LATTICE' else bpy.ops.curve


def _available(context, shape, key):
    import bpy
    from . import mask_select, modeling_adapter
    editing = context.mode != 'OBJECT'
    view = context.space_data
    flag = _VISIBLE.get(shape)
    if key == 'native':
        return True, ''
    if key == 'object':
        return (not editing or bpy.ops.object.mode_set.poll()), 'Object Mode is unavailable'
    if key in _UNSUPPORTED:
        return False, _UNSUPPORTED[key]
    if key in _PICKS:
        if shape == 'BEZIER':
            return False, 'Parameter picking requires an open NURBS curve'
        return modeling_adapter.available(context, _PICKS[key])
    if key in {'cv', 'lattice'}:
        if not view.overlay.show_overlays:
            return False, 'Enable overlays to edit control points'
        if editing:
            return (not flag or hasattr(view, flag)), 'Control point display is unavailable'
        if key == 'lattice':
            return mask_select.lattice_available(context)
        return mask_select.points_available(context)
    if editing and (not view.overlay.show_overlays or (flag and not getattr(view, flag, False))):
        return False, 'Show control points before selecting them'
    if key == 'hull':
        if not editing:
            return False, 'Enter control point editing before selecting a hull'
        if shape == 'SURFACE':
            return modeling_adapter.available(context, 'selection.surface_hull')
        return bpy.ops.curve.select_linked.poll(), 'Select a control point on a spline'
    ops = _selection_ops(context)
    if key in _SELECT:
        return ops.select_all.poll(), 'Selection is unavailable'
    if editing and key in {'more', 'less'}:
        op = ops.select_more if key == 'more' else ops.select_less
        return op.poll(), 'Selection is unavailable'
    return False, 'Unavailable in the current object or component mode'


def attach(context, menus, shape, *, target=None):
    from .hotbox_catalog import _node
    internal = next(root for root in menus if root['id'] == 'internal')

    if shape.startswith('CAD_') and target is None:
        return cad_hotbox.attach(context, internal, shape)

    def row(parent, key, label, **kwargs):
        if target is None or key in {'native', 'object'} or key in _UNSUPPORTED:
            enabled, reason = _available(context, shape, key)
        elif key in {'cv', 'lattice'}:
            from . import control_target
            enabled, reason = control_target.available(context, target)
        else:
            enabled, reason = False, 'Activate the control object first'
        identifier = parent + '.' + key
        return _node(identifier, 'disabled' if key in _UNSUPPORTED else 'command', label,
                     command=_COMMAND_ROWS.get(identifier, ''), enabled=enabled,
                     reason='' if enabled else reason, **kwargs)

    ring = []
    for key in _ring_keys(shape):
        direction, label = _RING[key]
        if key == 'cv' and shape == 'BEZIER':
            label = 'Bezier Anchor'
        elif key == 'hull':
            label = 'Hull Row / Column…' if shape == 'SURFACE' else 'Hull (Linked Spline)'
        ring.append(row(ROOT, key, label, direction=direction))
    items = []
    if target is None:
        items.extend(row(LIST, key, label) for key, label in _ACTIONS.items()
                     if key != 'native' and (context.mode != 'OBJECT' or key in _SELECT))
        items.append(_node(LIST + '.sep', 'separator', '', enabled=False))
    items.append(row(LIST, 'native', _ACTIONS['native']))
    internal['children'].extend((
        _node(ROOT, 'menu', 'Control Points', children=ring, presentation='radial'),
        _node(LIST, 'menu', 'Selection', children=items, presentation='list'),
    ))


def mode_target(context, command):
    if command not in {'selection.toggle_component', 'mode.object'}:
        return None
    shape = domain(context)
    if not shape:
        return None
    if command == 'mode.object' or context.mode != 'OBJECT':
        return shape, 'object'
    return shape, 'lattice' if shape == 'LATTICE' else 'cv'


def mode_available(context, target):
    return _available(context, *target)


def switch_mode(context, target):
    import bpy
    shape, key = target
    editing = context.mode != 'OBJECT'
    if key == 'object':
        return bpy.ops.object.mode_set('EXEC_DEFAULT', True, mode='OBJECT') if editing else {'FINISHED'}
    if key in {'cv', 'lattice'}:
        if not editing:
            result = bpy.ops.view3d.axismeld_mask_points('EXEC_DEFAULT', True, show_lattice=key == 'lattice')
            if 'FINISHED' not in result:
                return result
        # Re-selecting the active component domain restores its own hidden points only.
        flag = _VISIBLE.get(shape)
        if flag and hasattr(context.space_data, flag) and not getattr(context.space_data, flag):
            setattr(context.space_data, flag, True)
        return {'FINISHED'}
    return {'CANCELLED'}


def run(context, command, source, control_uid=''):
    import bpy
    if _COMMAND_ROWS.get(source) != command:
        return {'CANCELLED'}
    key = command.removeprefix('control.')
    if key in cad_hotbox.ROWS:
        return {'CANCELLED'} if control_uid else cad_hotbox.run(context, key.removeprefix('cad_'))
    if control_uid:
        from . import control_target
        if key in {'cv', 'lattice'}:
            return control_target.run(context, control_uid, command)
        if control_target.resolve(context, control_uid) is None:
            return {'CANCELLED'}
        if key == 'object':
            return {'FINISHED'}  # Already there. Never preselect under the pointer.
        if key == 'native':
            return bpy.ops.wm.call_menu('INVOKE_DEFAULT', name='VIEW3D_MT_object_context_menu')
        return {'CANCELLED'}
    shape = domain(context)
    if (not shape or key not in (*_ring_keys(shape), *_ACTIONS) or
            not _available(context, shape, key)[0]):
        return {'CANCELLED'}
    editing = context.mode != 'OBJECT'
    if key == 'native':
        name = ('VIEW3D_MT_object_context_menu' if not editing else
                'VIEW3D_MT_edit_lattice_context_menu' if shape == 'LATTICE' else
                'VIEW3D_MT_edit_curve_context_menu')
        return bpy.ops.wm.call_menu('INVOKE_DEFAULT', name=name)
    if key in {'object', 'cv', 'lattice'}:
        return switch_mode(context, (shape, key))
    if key in _PICKS or key == 'hull':
        if key == 'hull' and shape != 'SURFACE':
            return bpy.ops.curve.select_linked('EXEC_DEFAULT', True)
        from . import modeling_adapter
        return modeling_adapter.run(context, _PICKS.get(key, 'selection.surface_hull'))
    ops = _selection_ops(context)
    if key in _SELECT:
        return ops.select_all('EXEC_DEFAULT', True, action=_SELECT[key])
    if key in {'more', 'less'}:
        op = ops.select_more if key == 'more' else ops.select_less
        return op('EXEC_DEFAULT', True)
    return {'CANCELLED'}
