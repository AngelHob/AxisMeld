# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Closed set of viewport display actions for middle-click on Maya panel titles."""

from . import viewport_actions as view
from .modeling_common import VIEWPORT_FILTERS, VIEWPORT_ROLES, VIEWPORT_SETTINGS

SHADING = 'panel.shading'
LIGHTING = 'panel.lighting'
SHOW = 'panel.show'
_TYPES = {'WIREFRAME', 'SOLID', 'MATERIAL'}
_LIGHTS = {'STUDIO', 'MATCAP', 'FLAT'}
_LAMPS = (view.SCENE_LIGHTS, view.SELECTED_LIGHTS, view.NO_SCENE_LIGHTS)
_MODES = ('MATERIAL', 'RENDERED')
_SETTINGS = frozenset(command for _, command, _, _ in VIEWPORT_SETTINGS.values())
# All/None and category presets can overwrite several independent switches.
_FILTERS = frozenset(key for key, (_, attr) in VIEWPORT_FILTERS.items()
                     if attr or key in VIEWPORT_ROLES or key == 'DIMENSIONS')
_COMMANDS = frozenset({
    'display.wire_overlay', 'display.xray', 'display.backface_culling', view.DEFAULT_MATERIAL,
    view.XRAY_COMPONENTS, view.XRAY_JOINTS, view.TEXTURES, view.DEPTH_OF_FIELD,
})
_OVERLAYS = {'show_text', 'show_stats', 'show_relationship_lines'}
_PREVIEW = {'use_scene_lights', 'use_scene_world', 'use_scene_lights_render', 'use_scene_world_render'}
_FLAT = {'axismeld_flat_triangles', 'axismeld_shade_selected'}
ACTIONS = {
    SHADING: _COMMANDS | _FLAT | {'shading.type.' + key for key in _TYPES},
    LIGHTING: frozenset({'view.shadows', *_PREVIEW, *('light.' + key for key in _LIGHTS),
                         *(mode + '.' + key for mode in _MODES for key in _LAMPS)}),
    SHOW: _FILTERS | _SETTINGS | _OVERLAYS,
}
_ERRORS = (AttributeError, ReferenceError, KeyError, TypeError, ValueError, RuntimeError)
_BLOCKED = 'This display setting is unavailable in the current viewport'


def token(context):
    from . import menubar_runtime
    source = menubar_runtime.resolve_source(context)
    if (source and source.area == context.area and
            context.space_data == context.area.spaces.active):
        return menubar_runtime.source_token(context)
    return ''


def mark(layout, context, menu, action, source=None):
    if action not in ACTIONS.get(menu, ()):
        return
    source = token(context) if source is None else source
    if source:
        layout.context_string_set('axismeld_repeat_panel', menu)
        layout.context_string_set('axismeld_repeat_action', action)
        layout.context_string_set('axismeld_repeat_token', source)


def _reverse(context, menu, action):
    from bl_ui.space_axismeld_layout import is_maya_panel
    from . import menubar_runtime as runtime
    if (action not in ACTIONS.get(menu, ()) or not is_maya_panel(context) or
            context.area.type != 'VIEW_3D' or context.region.type != 'WINDOW' or
            context.window_manager.is_interface_locked):
        return None
    source = token(context)
    if not source:
        return None
    space = context.space_data
    shading = space.shading
    if menu == SHOW:
        from . import modeling_common_ops as common
        if action in _OVERLAYS:
            return action if not space.overlay.is_property_readonly(action) else None
        if action in _SETTINGS:
            state = common.command_state(context, action)
            return action if state and state[0] == 'checkbox' else None
        if action in VIEWPORT_ROLES and not common.role_filter_available(context, action):
            return None
        if action == 'IMAGE_PLANES' and not common.image_filter_available(context):
            return None
        if action == 'DIMENSIONS' and not common.measurement_filter_available(context):
            return None
        return action
    if menu == SHADING:
        if action.startswith('shading.type.'):
            old = 'shading.type.' + shading.type
            return old if shading.type in _TYPES and old != action else None
        if action in _FLAT:
            from . import flat_viewport
            if not flat_viewport.available(context)[0]:
                return None
            allowed = flat_viewport.available(context, view.SHADED_SELECTION)[0]
            scoped = bool(space.axismeld_shade_selected)
            if action == 'axismeld_shade_selected':
                return action if scoped or allowed else None
            return action if not scoped or allowed else None
        if view.shading_block(context, action):
            return None
    elif action.startswith('light.'):
        old = 'light.' + shading.light
        return old if shading.type == 'SOLID' and shading.light in _LIGHTS and old != action else None
    elif action in _PREVIEW:
        if shading.type != ('RENDERED' if action.endswith('_render') else 'MATERIAL'):
            return None
        if action.startswith('use_scene_lights') and view.selected_light_field(context):
            return None
        return action if not shading.is_property_readonly(action) else None
    elif action != 'view.shadows':
        mode, key = action.split('.', 1)
        if (mode != shading.type or not view.selected_light_field(context) or
                not runtime.available(context, 'command', key, source)[0]):
            return None
        for lamp in _LAMPS:
            if runtime.state(context, 'command', lamp, source) == ('radio', True):
                return mode + '.' + lamp if lamp != key else None
        return None
    state = runtime.state(context, 'command', action, source)
    if state and state[0] == 'checkbox' and runtime.available(context, 'command', action, source)[0]:
        return action
    return None


def next_action(context, menu, action):
    """Capture before replay, store only after a successful change."""
    try:
        return _reverse(context, menu, action)
    except _ERRORS:
        return None


def available(context, menu, action):
    return (True, '') if next_action(context, menu, action) else (False, _BLOCKED)


def run(context, menu, action):
    import bpy
    from . import menubar_runtime as runtime
    if not next_action(context, menu, action):
        return {'CANCELLED'}
    try:
        space = context.space_data
        shading = space.shading
        if menu == SHOW and action in _FILTERS:
            return bpy.ops.axismeld.viewport_filter('EXEC_DEFAULT', False, action=action)
        if menu == SHOW and action in _SETTINGS:
            return bpy.ops.axismeld.m3_setting('EXEC_DEFAULT', False, action=action)
        if action in _OVERLAYS or action in _PREVIEW or action in _FLAT:
            owner = space.overlay if action in _OVERLAYS else shading if action in _PREVIEW else space
            setattr(owner, action, not getattr(owner, action))
        elif action.startswith('shading.type.'):
            shading.type = action.rsplit('.', 1)[1]
        elif action.startswith('light.'):
            shading.light = action.split('.', 1)[1]
        else:
            key = action.split('.', 1)[1] if action.startswith(('MATERIAL.', 'RENDERED.')) else action
            return runtime.run(context, 'command', key, token(context))
        context.area.tag_redraw()
        return {'FINISHED'}
    except _ERRORS:
        return {'CANCELLED'}
