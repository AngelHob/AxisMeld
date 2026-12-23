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
ROWS = {
    'context.modeling_face_menu.mapping.' + suffix + tail: 'mapping.face.' + suffix + tail
    for suffix in _ACTIONS for tail in ('', '.options')
}
COMMANDS = frozenset(ROWS.values())
_CACHE = 'axismeld_face_mapping_scope'
_SOURCE = 'Use the original 3D viewport in Edit Mesh face mode'
_SELECTION = 'Select visible faces first. Pointer preselection is not supported'
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def _key(command):
    from .workflows import uv
    suffix = command.removeprefix('mapping.face.').removesuffix('.options')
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


def available(context, command, *, cache=None):
    if command not in COMMANDS:
        return False, 'Unknown face mapping command'
    try:
        if (context.mode != 'EDIT_MESH' or getattr(context.area, 'type', '') != 'VIEW_3D' or
                getattr(context.region, 'type', '') != 'WINDOW' or
                tuple(context.tool_settings.mesh_select_mode) != (False, False, True)):
            return False, _SOURCE
        inspect_selection = cache is None
        if cache is None:
            cache = {}
        if _CACHE not in cache:
            cache[_CACHE] = _scope(context, inspect_selection=inspect_selection)
        if cache[_CACHE]:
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

    options = command.endswith('.options')
    return bpy.ops.uv.axismeld_uv_viewport(
        'INVOKE_DEFAULT' if options else 'EXEC_DEFAULT', True,
        action=_key(command), source=menubar_runtime.source_token(context),
        stamp=viewport._stamp(context), options_only=options)
