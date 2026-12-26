# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shift+RMB face mapping. Keep catalog imports independent of the host."""

_ACTIONS = {
    'planar': 'planar',
    'cylindrical': 'cylindrical',
    'spherical': 'spherical',
    'automatic': 'automatic',
    'camera': 'camera_based',
    'normal': 'normal_based',
}

AXES = frozenset('planar_' + axis for axis in 'xyz')
EDGE_BORDER = 'mapping.edge.texture_border'
OBJECT_BORDER = 'mapping.object.texture_border'
ALL_BORDER = 'mapping.all.texture_border'


def _rows(domain):
    return {
        f'context.modeling_{domain}_menu.mapping.{suffix}{tail}': f'mapping.{domain}.{suffix}{tail}'
        for suffix in (*_ACTIONS, *sorted(AXES))
        for tail in (('', '.options') if suffix in _ACTIONS else ('',))
    }


ROWS = _rows('face')
OBJECT_ROWS = _rows('object')
ALL_ROWS = {
    **ROWS, **OBJECT_ROWS,
    'context.modeling_edge_menu.polygon_display.texture_border': EDGE_BORDER,
    'context.modeling_object_menu.polygon_display.texture_border_edges': OBJECT_BORDER,
    'context.create_menu.polygon_display_all.texture_border_edges': ALL_BORDER,
}
COMMANDS = frozenset(ALL_ROWS.values())

_CACHE = 'axismeld_face_mapping_scope'
_SOURCE = 'Use the original 3D viewport in Edit Mesh face mode'
_SELECTION = 'Select visible faces first. Pointer preselection is not supported'
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def _key(command):
    from .workflows import uv
    suffix = command.split('.')[2]
    if suffix in AXES:
        return suffix
    return uv.VIEWPORT_ACTIONS[_ACTIONS[suffix]]


def _scope(context, *, inspect_selection):
    import bpy
    from . import context_view, menubar_runtime
    from .uv_editor import viewport

    source = menubar_runtime.resolve_source(context)
    if (not source or source.window != context.window or source.area != context.area or
            source.region != context.region or context.area.spaces.active != context.space_data or
            not context.scene.is_editable or context.window_manager.is_interface_locked or
            not bpy.ops.uv.axismeld_uv_viewport.poll()):
        return _SOURCE
    obj = context.active_object
    if (not obj or obj.type != 'MESH' or obj != context.edit_object or
            tuple(context.objects_in_mode) != (obj,) or
            any(not item.is_editable or item.library or item.override_library for item in (obj, obj.data)) or
            obj.data.users - int(obj.data.use_fake_user) != 1 or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
            context_view.camera_hidden(context, obj)):
        return 'Edit one visible, local, single-user mesh'
    if not obj.data.total_face_sel:
        return _SELECTION
    # All six projections share the planar readiness checks, including mesh_busy.
    if not viewport.ready(context, 'planar'):
        return 'Finish editing and choose an active UV map'

    if not inspect_selection:
        return ''

    import bmesh
    from .uv_editor.geometry import viewport_scope

    scope = viewport_scope(context)
    bm = bmesh.from_edit_mesh(obj.data)
    if bm.loops.layers.uv.active is None:
        return 'Choose an active UV map'
    remaining = obj.data.total_face_sel
    for i, face in enumerate(bm.faces):
        if not face.select:
            continue
        if face.hide or (scope is not None and i not in scope):
            return 'Deselect hidden faces and faces outside the isolated view before projecting'
        remaining -= 1
        if not remaining:
            return ''
    return _SELECTION


def _object_reason(context):
    from . import context_view
    from .uv_editor.geometry import mesh_busy

    obj = context.active_object
    if (not obj or obj.type != 'MESH' or tuple(context.selected_objects) != (obj,) or
            obj.mode != 'OBJECT' or not context.scene.is_editable or obj.hide_select or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
            context_view.camera_hidden(context, obj) or
            any(not data.is_editable or data.library or data.override_library for data in (obj, obj.data)) or
            obj.data.users - int(obj.data.use_fake_user) != 1):
        return 'Select one visible, local, single-user mesh'
    if not obj.data.polygons:
        return 'Select a mesh with faces'
    if mesh_busy(context) or context.window_manager.is_interface_locked:
        return 'Finish the active mesh operation first'
    if getattr(context.space_data, 'local_view', None):
        return 'Leave Local View before projecting the whole mesh'
    return ''


def _border(context, command):
    from .uv_editor.geometry import mesh_busy

    if mesh_busy(context) or not context.space_data.overlay.show_overlays:
        return False, 'Finish editing and enable viewport overlays'
    if command == EDGE_BORDER:
        if (context.mode != 'EDIT_MESH' or tuple(context.tool_settings.mesh_select_mode) != (False, True, False)
                or not context.edit_object.data.uv_layers.active):
            return False, 'Edit edges on a mesh with an active UV map'
    elif context.mode != 'OBJECT' or (command == ALL_BORDER and context.selected_objects):
        return False, 'Use Object Mode with no selection'
    elif command == OBJECT_BORDER and not any(
            obj.type == 'MESH' and obj.data.uv_layers.active for obj in context.selected_objects):
        return False, 'Select a mesh with an active UV map'
    return True, ''


def available(context, command, *, cache=None):
    if command not in COMMANDS:
        return False, 'Unknown face mapping command'
    try:
        if not command.startswith('mapping.face.'):
            from .hotbox_uv import _in_view
            if cache is None:
                cache = {}
            if 'mapping_view' not in cache:
                cache['mapping_view'] = _in_view(context)
            if not cache['mapping_view']:
                return False, 'Use the original Maya 3D viewport'
            if command in {OBJECT_BORDER, ALL_BORDER, EDGE_BORDER}:
                return _border(context, command)
            if context.mode != 'OBJECT':
                return False, 'Use Object Mode'
            if 'mapping_object' not in cache:
                cache['mapping_object'] = _object_reason(context)
            if cache['mapping_object']:
                return False, cache['mapping_object']
        elif (context.mode != 'EDIT_MESH' or getattr(context.area, 'type', '') != 'VIEW_3D' or
                getattr(context.region, 'type', '') != 'WINDOW' or
                tuple(context.tool_settings.mesh_select_mode) != (False, False, True)):
            return False, _SOURCE
        inspect_selection = cache is None
        if cache is None:
            cache = {}
        if command.startswith('mapping.face.') and _CACHE not in cache:
            cache[_CACHE] = _scope(context, inspect_selection=inspect_selection)
        if command.startswith('mapping.face.') and cache[_CACHE]:
            return False, cache[_CACHE]
        key = _key(command)
        if key == 'camera':
            camera = context.scene.camera
            if not camera or camera.type != 'CAMERA' or camera.data.type not in {'ORTHO', 'PERSP'}:
                return False, 'Set a perspective or orthographic scene camera first'
        if command.endswith('.options'):
            from .uv_editor import viewport
            if key not in viewport._OPTIONS:
                return False, 'Projection options unavailable'
        return True, ''
    except _ERRORS:
        return False, _SOURCE


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    import bpy
    from . import menubar_runtime
    from .uv_editor import viewport

    if command in {OBJECT_BORDER, ALL_BORDER, EDGE_BORDER}:
        from .uv_editor import seam_field
        fields = context.window_manager.axismeld_uv_fields
        if command == EDGE_BORDER:
            name = seam_field(context)
            setattr(fields, name, not getattr(fields, name))
        else:
            scope = 'ALL' if command == ALL_BORDER else 'SELECTED'
            fields.object_uv_borders = 'NONE' if fields.object_uv_borders == scope else scope
        return {'FINISHED'}
    options = command.endswith('.options')
    return bpy.ops.uv.axismeld_uv_viewport(
        'INVOKE_DEFAULT' if options else 'EXEC_DEFAULT', True,
        action=_key(command), source=menubar_runtime.source_token(context),
        stamp=viewport._stamp(context), options_only=options)
