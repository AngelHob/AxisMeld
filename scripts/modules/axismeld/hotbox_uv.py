# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Original Modeling > UV rows, delegated to the existing 3D viewport operators."""

from .workflows.uv import VIEWPORT_ACTIONS


# Only option boxes present in the captured menu. Checker size is a header extra.
_OPTION_ROWS = frozenset({
    'automatic', 'camera_based', 'contour_stretch', 'normal_based', 'cylindrical',
    'planar', 'spherical', 'auto_seams', 'merge_uvs', '3d_cut_and_sew_uv_tool', '3d_grab_uv_tool',
})
_PREFIX = 'hotbox_uv.'
EDITOR = _PREFIX + 'uv_editor'
LABELS = {
    _PREFIX + 'assign_checker_shader': 'Checker Preview in 3D',
    _PREFIX + 'delete_uvs': 'Reset Face UVs to Zero…',
    _PREFIX + 'auto_seams': 'Cut UVs by Angle',
    _PREFIX + 'merge_uvs': 'Merge UVs at Shared Vertices',
}
ROWS = {
    'maya.modeling.uv.' + suffix + tail: _PREFIX + suffix + tail
    for suffix in VIEWPORT_ACTIONS for tail in (('', '.options') if suffix in _OPTION_ROWS else ('',))
}
ROWS['maya.modeling.uv.uv_editor'] = EDITOR
COMMANDS = frozenset(ROWS.values())
_SCOPE = 'Use the original Maya 3D viewport'
_CACHE = 'axismeld_hotbox_uv_view'
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def _action(command):
    return VIEWPORT_ACTIONS[command.removeprefix(_PREFIX).removesuffix('.options')]


def _in_view(context):
    from . import menubar_runtime
    from .commands import PRESET_NAME
    from .uv_editor import viewport

    if (context.area.type != 'VIEW_3D' or context.region.type != 'WINDOW' or
            context.area.spaces.active != context.space_data or context.window.screen != context.screen or
            context.window_manager.is_interface_locked or
            context.window_manager.keyconfigs.active.name != PRESET_NAME or not viewport._active(context)):
        return False
    source = menubar_runtime.resolve_source(context)
    return bool(source and source.window == context.window and source.view_layer == context.view_layer and
                source.area == context.area and source.region == context.region)


def available(context, command, *, cache=None):
    if command not in COMMANDS:
        return False, 'Unknown UV viewport command'
    from .uv_editor import viewport

    try:
        if cache is None:
            cache = {}
        if _CACHE not in cache:
            cache[_CACHE] = _in_view(context)
        if not cache[_CACHE]:
            return False, _SCOPE
        if command == EDITOR:
            from . import menubar_actions
            return menubar_actions.available(context, 'editor.uv')
        key = _action(command)
        # Header parameter boxes edit tool settings without running the mesh operation.
        if command.endswith('.options'):
            return (True, '') if key in viewport._OPTIONS else (False, 'UV options unavailable')
        if viewport.ready(context, key):
            return True, ''
        if key == 'preview':
            return False, 'Choose a mesh with an active UV map in Object or Edit Mode'
        if key == 'map_list':
            return False, 'Choose an editable mesh in Object or Edit Mode'
        if key in viewport.surface.TOOLS:
            return False, 'Edit a single mesh with an active UV map'
        if key == 'camera' and not context.scene.camera:
            return False, 'Set the scene camera first'
        if key in viewport.seams.COMMANDS or key == 'merge':
            return False, 'Edit meshes with active UV maps'
        return False, 'Select faces on editable meshes with active UV maps'
    except _ERRORS:
        return False, _SCOPE


def _capture(context):
    from . import menubar_runtime
    from .uv_editor import viewport

    obj = context.active_object
    meshes = ()
    if context.mode == 'EDIT_MESH':
        meshes = tuple(sorted((item.session_uid, item.data.session_uid,
                               item.data.uv_layers.active_index,
                               item.data.uv_layers.active.name if item.data.uv_layers.active else '')
                              for item in context.objects_in_mode))
    return (menubar_runtime.source_token(context), viewport._stamp(context), context.mode,
            obj.session_uid if obj else 0, meshes)


def _invoke(command, source, stamp):
    import bpy
    from .uv_editor import viewport

    key = _action(command)
    options = command.endswith('.options')
    if key == 'preview':
        return bpy.ops.uv.axismeld_uv_preview('EXEC_DEFAULT', False, source=source, stamp=stamp)
    if not options and key in viewport.surface.TOOLS:
        return bpy.ops.uv.axismeld_uv_surface('INVOKE_DEFAULT', True, action=key, source=source, stamp=stamp)
    # In particular, unmap must reach the native confirmation, never execute directly.
    return bpy.ops.uv.axismeld_uv_viewport('INVOKE_DEFAULT', not options, action=key, source=source,
                                        stamp=stamp, options_only=options)


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    from . import menubar_runtime
    from .uv_editor import viewport

    if command == EDITOR:
        from bl_ui import space_axismeld_dock as dock
        from . import menubar_actions

        def open_editor(ctx, _token):
            if not available(ctx, EDITOR)[0]:
                return {'CANCELLED'}
            return menubar_actions.run(ctx, 'editor.uv')

        return dock._after_hotbox_release(context, open_editor, defer=True)

    key = _action(command)
    if not command.endswith('.options') and key not in {'map_list', 'unmap'} and key not in viewport.surface.TOOLS:
        return _invoke(command, menubar_runtime.source_token(context), viewport._stamp(context))

    from bl_ui import space_axismeld_dock as dock
    captured = _capture(context)

    def after_release(ctx, _token):
        if not available(ctx, command)[0] or _capture(ctx) != captured:
            return {'CANCELLED'}
        return _invoke(command, captured[0], captured[1])

    return dock._after_hotbox_release(context, after_release, defer=True)
