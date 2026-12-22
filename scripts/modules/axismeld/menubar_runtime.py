# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pinned, read-only source resolution for menubar semantic commands/actions.

Native File/Window/Render draw entries deliberately do not use this module.
"""
from dataclasses import dataclass, replace
import json
from . import edit_by_type, edit_keys, file_workflows, hotbox_sets, viewport_actions, viewport_hud, window_preferences, window_preview
from .modeling_common import WINDOW_UI_COMMANDS
from .tool_hotbox import TRANSFORM_OPTIONS

# Exact non-SPECS CORE_BINDINGS used by the reviewed Maya menu catalog.
# Do not replace this with all commands.COMMANDS: hotbox triggers and other
# context-specific routes are intentionally outside the menubar executor.
CORE_COMMANDS = frozenset({
    'file.import_svg',
    'mesh.create_cone', 'mesh.create_cube', 'mesh.create_cylinder', 'mesh.create_disc',
    'mesh.create_plane', 'mesh.create_sphere', 'mesh.create_torus', 'selection.clear',
    'selection.grow', 'selection.select_all', 'selection.shrink', 'selection.toggle_component',
    'selection.vertex_mode', 'selection.edge_mode', 'selection.face_mode',
    'transform.move', 'transform.rotate', 'transform.scale',
})


@dataclass(frozen=True)
class Source:
    window: object
    screen: object
    scene: object
    view_layer: object
    area: object = None
    region: object = None


def _id(value):
    if value is None:
        return 0
    return value.as_pointer()


def _same(left, right):
    return _id(left) == _id(right)


def _base(context):
    window = getattr(context, 'window', None)
    manager = getattr(context, 'window_manager', None)
    if not window or not manager or not any(_same(window, item) for item in manager.windows):
        return None
    screen, scene = window.screen, window.scene
    layer = window.view_layer
    if not screen or not scene or not layer or not _same(scene, context.scene):
        return None
    return Source(window, screen, scene, layer)


def _visible(value):
    return value.width > 1 and value.height > 1


def _order(value):
    # Equal-area quad panes are deterministic: leftmost, then bottommost.
    return (-value.width * value.height, value.x, value.y, _id(value))


def _regions(area):
    return [item for item in area.regions if item.type == 'WINDOW' and _visible(item)]


def _view_region(context, area, regions):
    current = getattr(context, 'region', None)
    region = next((item for item in regions if _same(item, current)), None)
    if region or len(regions) < 2:
        return region or (regions[0] if regions else None)

    # A toolbar and the command dispatched from it must agree on a quad pane.
    # Region.data is read only after checking ownership and visibility.
    view = area.spaces.active
    if getattr(view, 'region_quadviews', ()):
        from bl_ui.space_axismeld_layout import is_maya_panel
        if is_maya_panel(context):
            active = getattr(area, 'axismeld_active_view_region', None)
            if active:
                region = next((item for item in regions if _same(item, active)), None)
                if region:
                    return region
            default = view.region_3d
            if default:
                region = next((item for item in regions if _same(item.data, default)), None)
                if region:
                    return region
    return min(regions, key=_order)


def view_pane(context, view):
    """Resolve RegionView3D for a control in the current area, never a different editor."""
    try:
        area = context.area
        if (not area or area.type != 'VIEW_3D' or not _same(area.spaces.active, view) or
                not context.window or not _same(context.screen, context.window.screen)):
            return None
        if not view.region_quadviews:
            return view.region_3d
        region = _view_region(context, area, _regions(area))
        return region.data if region else None
    except (AttributeError, ReferenceError, RuntimeError):
        return None


def resolve_source(context):
    """Current 3D WINDOW first; otherwise largest visible area in this window.

    In a Maya quad view use the supplied WINDOW, then the recorded active pane,
    then the default view. Use area/position ordering for the remaining cases.
    Never inspect or change another window, mode, selection, or workspace.
    """
    try:
        base = _base(context)
        if base is None:
            return None
        areas = [item for item in base.screen.areas
                 if item.type == 'VIEW_3D' and _visible(item) and _regions(item)]
        current = getattr(context, 'area', None)
        area = next((item for item in areas if _same(item, current)), None)
        if area is None:
            area = min(areas, key=_order) if areas else None
        if area is None:
            return None
        region = _view_region(context, area, _regions(area))
        return replace(base, area=area, region=region)
    except (AttributeError, ReferenceError, RuntimeError):
        return None


def source_token(context):
    """Capture source identities, including window-only tokens without a 3D view.

    Tokens are session-local pointer identities, not durable configuration. UI
    operators store this exact string at draw time and pass it back at execute.
    """
    try:
        source = resolve_source(context) or _base(context)
        if source is None:
            return ''
        return json.dumps([1, _id(source.window), _id(source.screen), _id(source.scene),
                           _id(source.view_layer), _id(source.area), _id(source.region)],
                          separators=(',', ':'))
    except (AttributeError, ReferenceError, RuntimeError):
        return ''


def shelf_handoff_origin(properties):
    """Called by WM in the live edit owner's region, before it asks the old tool to finish."""
    import bpy
    from bl_ui import space_axismeld_shelf as shelf
    from . import shelf_config

    context = bpy.context
    if (getattr(context.area, 'type', None) != 'VIEW_3D' or
            getattr(context.region, 'type', None) != 'WINDOW'):
        return ''
    index = properties.axismeld_shelf_index
    if index >= 0:
        tab = shelf.active(context)
        items = shelf.pages().get(tab, ())
        key = properties.axismeld_shelf_key
        if (properties.axismeld_shelf_revision != shelf._drag_token(tab) or
                index >= len(items) or shelf_config.action(items[index]) != key):
            return ''
        if key.startswith('#'):
            node = shelf._COMMANDS.get(key)
            if (not node or node.get('kind') != 'command' or getattr(properties, 'kind', None) != 'command' or
                    node.get('command') != properties.key):
                return ''
        elif getattr(properties, 'axismeld_placement_source', ''):
            from bl_ui.space_axismeld_layout import _placement_command
            if (key != properties.key or not _from_token(context, properties.axismeld_placement_source, True) or
                    not _placement_command(context, key, index)):
                return ''
        elif not getattr(properties, 'axismeld_shelf_tool', False) or key != properties.key:
            return ''
    elif not getattr(properties, 'axismeld_toolbox_button', False):
        return ''
    source = resolve_source(context)
    if not source or not _same(source.area, context.area) or not _same(source.region, context.region):
        return ''
    return source_token(context)


def _from_token(context, token, needs_viewport):
    if not isinstance(token, str) or not token or len(token) > 512:
        return None
    try:
        ids = json.loads(token)
        if (not isinstance(ids, list) or len(ids) != 7 or
                any(type(value) is not int or value < 0 for value in ids) or
                ids[0] != 1 or not all(ids[1:5]) or bool(ids[5]) != bool(ids[6])):
            return None
        base = _base(context)
        if base is None or ids[1:5] != [_id(base.window), _id(base.screen),
                                      _id(base.scene), _id(base.view_layer)]:
            return None
        if not needs_viewport:
            return base
        area = next((item for item in base.screen.areas if _id(item) == ids[5]), None)
        if area is None or area.type != 'VIEW_3D' or not _visible(area):
            return None
        region = next((item for item in _regions(area) if _id(item) == ids[6]), None)
        return replace(base, area=area, region=region) if region is not None else None
    except (AttributeError, ReferenceError, RuntimeError, ValueError, TypeError):
        return None


def _backend(kind, key):
    if kind == 'pane_shelf':
        from . import pane_shelf
        return pane_shelf if key in pane_shelf.DIRECT else None
    if kind == 'command':
        if key in edit_keys.ROWS:
            return edit_keys
        if key in edit_by_type.COMMANDS:
            return edit_by_type
        if key in file_workflows.COMMANDS:
            return file_workflows
        if key in {hotbox_sets.CREATE, hotbox_sets.EDITOR}:
            return hotbox_sets
        if key in {window_preview.PLAY, window_preview.OPTIONS}:
            return window_preview
        if key in window_preferences.COMMANDS:
            return window_preferences
        if key in viewport_hud.COMMANDS:
            return viewport_hud
        if key in viewport_actions.COMMANDS:
            return viewport_actions
        from . import application_actions
        if key in application_actions.COMMANDS:
            return application_actions
        if key in CORE_COMMANDS or key in TRANSFORM_OPTIONS:
            from . import adapter
            return adapter
        from . import modeling_adapter
        return modeling_adapter if key in modeling_adapter.SPECS else None
    if kind == 'action':
        from . import menubar_actions
        return menubar_actions if key in menubar_actions.ACTIONS else None
    return None


def _prepare(context, kind, key, token):
    if not isinstance(kind, str) or not isinstance(key, str):
        return None, None
    backend = _backend(kind, key)
    if backend is None:
        return None, None
    needs_viewport = not (backend in (window_preferences, file_workflows) or key in WINDOW_UI_COMMANDS or
                          (kind == 'action' and (key.startswith('editor.') or key in {
                              'properties.render', 'window.render_layers', 'window.drivers', 'window.home',
                              'window.attribute_spreadsheet', 'window.file_paths',
                              'window.minimize_application'})))
    captured = token if token else source_token(context)
    return backend, _from_token(context, captured, needs_viewport)


def _override(source):
    import bpy
    kwargs = {'window': source.window, 'scene': source.scene, 'view_layer': source.view_layer}
    if source.area is not None:
        kwargs.update(area=source.area, region=source.region)
    return bpy.context.temp_override(**kwargs)


def editor_stamp(context, key, token):
    """Remember the menu's active subject, independent of the current header context."""
    from . import menubar_actions
    if key not in menubar_actions.OBJECT_WINDOWS:
        return ''
    source = _from_token(context, token, True)
    if not source:
        return ''
    import bpy
    with _override(source):
        subject = menubar_actions.object_target(bpy.context, key)
    return repr(subject) if subject else ''


def shortcut_source(context, kind, key, token):
    """Read the same captured source used by execution; never choose a new one.

    The menu stores these identities only for native shortcut lookup. The UI
    lookup must check them against the current window before dereferencing.
    """
    if kind != 'command' or not token:
        return None
    backend, source = _prepare(context, kind, key, token)
    return None if backend in (window_preferences, file_workflows) or key in WINDOW_UI_COMMANDS else source


def is_tool_target(context, kind, key, token):
    """Check the actual destination at the captured viewport without running it."""
    import bpy
    from . import adapter
    try:
        source = shortcut_source(context, kind, key, token)
        if source is None:
            return False
        # WM asks from the edit owner's viewport. Never commit that placement
        # on behalf of a command captured in another split or quad.
        if (getattr(context.area, 'type', None) == 'VIEW_3D' and
                getattr(context.region, 'type', None) == 'WINDOW' and
                (not _same(source.area, context.area) or not _same(source.region, context.region))):
            from .primitive_workflow import modal_state
            if modal_state(context) == 'REPLACE':
                return False
        with _override(source):
            return adapter.is_tool_target(bpy.context, key, menu=True)
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return False


def available(context, kind, key, token=''):
    """Read current eligibility under the captured source; native keys reject."""
    import bpy
    try:
        backend, source = _prepare(context, kind, key, token)
        if backend is None:
            return False, 'Unknown menubar command or action'
        if source is None:
            return False, 'Captured source is unavailable; a live 3D viewport is required for modeling'
        with _override(source):
            return backend.available(bpy.context, key)
    except (AttributeError, ReferenceError, RuntimeError, ValueError):
        return False, 'Source context or native operation is unavailable'


def run(context, kind, key, token=''):
    """Submit only with a valid draw-time token; never fall back after capture.

    The backend owns native undo/modal behavior. No wrapper undo push, mode
    change, selection mutation, or Recent insertion occurs here.
    """
    import bpy
    if not token:
        return {'CANCELLED'}
    backend, source = _prepare(context, kind, key, token)
    if backend is None or source is None:
        return {'CANCELLED'}
    with _override(source):
        if not backend.available(bpy.context, key)[0]:
            return {'CANCELLED'}
        return backend.run(bpy.context, key)


def state(context, kind, key, token=''):
    """Return actual source state as (indicator, bool), or None when unknown."""
    import bpy
    if kind != 'command':
        return None
    try:
        backend, source = _prepare(context, kind, key, token)
        if backend in (None, window_preferences, window_preview, hotbox_sets, file_workflows, edit_by_type, edit_keys) or source is None:
            return None
        with _override(source):
            value = backend.command_state(bpy.context, key)
        if (isinstance(value, tuple) and len(value) == 2 and
                value[0] in {'checkbox', 'radio'} and type(value[1]) is bool):
            return value
    except (AttributeError, ReferenceError, RuntimeError, ValueError):
        pass
    return None
