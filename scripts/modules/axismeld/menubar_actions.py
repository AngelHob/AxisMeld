# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed native object additions and editor windows; metadata imports without bpy."""

from .workflows import CREATES as _CREATES, EDITORS as _EDITORS

ACTIONS = {}
for _key, (_label, _operator, _props, _section, _icon, _rtc) in _CREATES.items():
    ACTIONS['create.' + _key] = {
        'label': _label, 'category': 'Create', 'section': (_section,), 'icon': _icon,
        'reason': 'Native Blender object and defaults; Maya option parameters are not shared',
    }
    if _rtc:
        ACTIONS['create.' + _key]['maya_command'] = _rtc
for _key, (_label, _type, _subtype, _icon) in _EDITORS.items():
    ACTIONS['editor.' + _key] = {
        'label': _label + ' (New Window)', 'category': 'Windows', 'section': ('Editors',),
        'icon': _icon, 'reason': 'Open a new Blender editor window; existing layouts stay unchanged',
    }
for _key, _label, _icon in (
        ('object_transform', 'Object Transform Properties', 'OBJECT_DATA'),
        ('modifier', 'Modifier Properties', 'MODIFIER')):
    ACTIONS['properties.' + _key] = {
        'label': _label, 'category': 'Windows',
        'section': ('General Editors', 'Blender Object Properties'), 'icon': _icon,
        'reason': 'Navigate native Blender properties in an existing editor; preserve pins and scene data',
    }

_RAISE_WINDOWS = {'window.raise_main_window': False, 'window.raise_application_windows': True}
for _key, _all in _RAISE_WINDOWS.items():
    ACTIONS[_key] = {
        'label': 'Raise Application Windows' if _all else 'Raise Main Window',
        'category': 'Windows', 'section': (), 'icon': 'WINDOW',
        'reason': ('Bring all regular application windows to the front' if _all else
                   'Bring the main window for this editor to the front'),
    }

_PANEL_TARGETS = {'properties.attribute': 'ATTRIBUTE', 'properties.channel': 'CHANNEL',
                  'properties.tool_settings': 'TOOL'}
_PANEL_PREFIX = 'maya.common.windows.general_editors.'
PANEL_ROWS = {
    'window.raise_main_window': 'maya.common.windows.raise_main_window',
    'window.raise_application_windows': 'maya.common.windows.raise_application_windows',
    'properties.attribute': _PANEL_PREFIX + 'attribute_editor',
    'properties.channel': _PANEL_PREFIX + 'channel_box_layer_editor',
    'properties.tool_settings': _PANEL_PREFIX + 'tool_settings',
    'properties.render': 'maya.common.windows.rendering_editors.render_settings',
}
# Keep hotbox-only bindings out of the main menu's native action placement.
WINDOW_EDITOR_ROWS = {
    'editor.outliner': 'maya.common.windows.outliner',
    'editor.graph': 'maya.common.windows.animation_editors.graph_editor',
    'editor.dopesheet': 'maya.common.windows.animation_editors.dope_sheet',
}
HOTBOX_WINDOWS = {**PANEL_ROWS, **WINDOW_EDITOR_ROWS}
HOTBOX_CREATES = {
    'create.camera': 'maya.common.create.cameras.camera',
    'create.light_sun': 'maya.common.create.lights.directional_light',
    'create.light_point': 'maya.common.create.lights.point_light',
    'create.light_spot': 'maya.common.create.lights.spot_light',
    'create.light_area': 'maya.common.create.lights.area_light',
}
CREATE_BINDINGS = {(row, ACTIONS[key]['maya_command']): key for key, row in HOTBOX_CREATES.items()}
PANEL_BINDINGS = {
    (PANEL_ROWS['window.raise_main_window'], 'RaiseMainWindow'): 'window.raise_main_window',
    (PANEL_ROWS['window.raise_application_windows'], 'RaiseApplicationWindows'): 'window.raise_application_windows',
    (WINDOW_EDITOR_ROWS['editor.outliner'], 'OutlinerWindow'): 'editor.outliner',
    (WINDOW_EDITOR_ROWS['editor.graph'], 'GraphEditor'): 'editor.graph',
    (WINDOW_EDITOR_ROWS['editor.dopesheet'], 'DopeSheetEditor'): 'editor.dopesheet',
    (PANEL_ROWS['properties.attribute'], 'AttributeEditor'): 'properties.attribute',
    (PANEL_ROWS['properties.channel'], 'OpenChannelsLayers'): 'properties.channel',
    (PANEL_ROWS['properties.tool_settings'], 'ToolSettingsWindow'): 'properties.tool_settings',
    (PANEL_ROWS['properties.render'], 'RenderGlobalsWindow'): 'properties.render',
}
for _key, _label, _icon, _reason in (
        ('properties.tool_settings', 'Tool Settings', 'TOOL_SETTINGS',
         'Show the active tool settings without toggling the sidebar'),
        ('properties.attribute', 'Attribute Editor', 'PROPERTIES',
         'Show the Attribute Editor or navigate native Properties in this window'),
        ('properties.channel', 'Channel Box / Layer Editor', 'PROPERTIES',
         'Show the Channel Box and Layer Editor or the native Item sidebar')):
    ACTIONS[_key] = {
        'label': _label, 'category': 'Windows', 'section': ('General Editors',),
        'icon': _icon, 'reason': _reason,
    }

_PROPERTY_TARGETS = {'properties.object_transform': 'OBJECT', 'properties.modifier': 'MODIFIER'}
ACTIONS['properties.render'] = {
    'label': 'Render Settings', 'category': 'Windows', 'section': ('Rendering Editors',),
    'maya_command': 'RenderGlobalsWindow', 'icon': 'RENDER_RESULT',
    'reason': 'Open Render Properties for this scene without changing pins or searches',
}


def _render_editor(context):
    from . import menubar_runtime
    windows = [context.window]
    windows.extend(w for w in context.window_manager.windows if w.parent == context.window and
                   not w.screen.is_temporary and w.scene == context.scene and
                   w.workspace == context.window.workspace)
    for window in windows:
        for area in window.screen.areas:
            if (area.type != 'PROPERTIES' or not menubar_runtime._visible(area) or
                    not menubar_runtime._regions(area)):
                continue
            space = area.spaces.active
            if not space.use_pin_id and space.pin_id is None and not space.search_filter:
                return menubar_runtime.Source(window, window.screen, window.scene, window.view_layer), area
    return None


def render_target(context):
    """Keep a deferred request from falling back to window creation after target loss."""
    editor = _render_editor(context)
    if not editor:
        return ()
    source, area = editor
    from . import menubar_runtime
    return tuple(_identity(item) for item in (
        source.window, source.screen, source.scene, source.view_layer,
        area, area.spaces.active, menubar_runtime._regions(area)[0]))


def _identity(value):
    return value.as_pointer() if hasattr(value, 'as_pointer') else id(value)


def _live_window(context):
    window = getattr(context, 'window', None)
    manager = getattr(context, 'window_manager', None)
    return bool(window and manager and
                any(_identity(item) == _identity(window) for item in manager.windows))


def available(context, key, *, hotbox=False):
    if key not in ACTIONS:
        return False, 'Unknown menubar action'
    try:
        if not _live_window(context):
            return False, 'Source window is unavailable'
        import bpy
        if key in _RAISE_WINDOWS:
            import sys
            if sys.platform != 'win32':
                return False, 'Window raising is available on Windows only'
            with bpy.context.temp_override(window=context.window):
                return ((True, '') if bpy.ops.wm.axismeld_raise_windows.poll()
                        else (False, 'Source window is unavailable'))
        if key in _PANEL_TARGETS:
            from . import property_navigation
            return property_navigation.menu_panel(context, _PANEL_TARGETS[key], hotbox=hotbox, windows=True)
        if key in _PROPERTY_TARGETS:
            from . import property_navigation
            return property_navigation.available(context, _PROPERTY_TARGETS[key])
        if hotbox and key not in HOTBOX_CREATES:
            if key not in WINDOW_EDITOR_ROWS and key != 'properties.render':
                return False, 'Unknown menubar action'
            from bl_ui import space_axismeld_dock
            if not space_axismeld_dock.hotbox_editor_available(context):
                return False, 'Source window is unavailable'
        if key.startswith('editor.') or key == 'properties.render':
            if bpy.app.background:
                return False, 'Editor windows require the graphical application'
            if key == 'properties.render' and _render_editor(context):
                return True, ''
            with bpy.context.temp_override(window=context.window):
                return (True, '') if bpy.ops.wm.window_new.poll() else (False, 'Cannot create a new window')
        if context.mode != 'OBJECT':
            return False, 'Requires Object mode'
        area, region = context.area, context.region
        if not (area and area.type == 'VIEW_3D' and region and region.type == 'WINDOW' and
                any(_identity(item) == _identity(area) for item in context.window.screen.areas) and
                any(_identity(item) == _identity(region) for item in area.regions)):
            return False, 'Requires a live 3D viewport source'
        if not context.scene.is_editable:
            return False, 'Scene is not editable'
        operator = getattr(bpy.ops.object, _CREATES[key[7:]][1])
        with bpy.context.temp_override(window=context.window, area=area, region=region):
            return (True, '') if operator.poll() else (False, 'Native operation is unavailable')
    except (ImportError, AttributeError, ReferenceError, RuntimeError):
        return False, 'Source context or native operation is unavailable'


def _open_editor(context, key):
    import bpy
    manager = context.window_manager
    before = {_identity(window) for window in manager.windows}
    existing_screens = {_identity(window.screen) for window in manager.windows}
    with bpy.context.temp_override(window=context.window):
        result = bpy.ops.wm.window_new('EXEC_DEFAULT', False)
    created = [window for window in manager.windows if _identity(window) not in before]
    # wm.window_new uses WM_window_open(temp=false): it cannot reuse a window.
    # Still require the exact one-new-window postcondition before modifying UI.
    if len(created) != 1:
        return {'CANCELLED'}
    target = created[0]
    try:
        if result != {'FINISHED'} or _identity(target.screen) in existing_screens or len(target.screen.areas) != 1:
            raise RuntimeError('New editor window did not own an independent single-area screen')
        area = target.screen.areas[0]
        if key == 'properties.render':
            area_type, subtype = 'PROPERTIES', 'RENDER'
        else:
            _, area_type, subtype, _ = _EDITORS[key[7:]]
        with bpy.context.temp_override(window=target, area=area):
            area.type = area_type
            if area_type == 'PROPERTIES':
                area.spaces.active.context = subtype
                if area.spaces.active.context != subtype:
                    raise RuntimeError('Render Properties are unavailable')
            elif area_type == 'NODE_EDITOR':
                area.spaces.active.tree_type = subtype
                if area.spaces.active.tree_type != subtype:
                    raise RuntimeError('Node editor subtype did not change')
            elif subtype == 'UV':
                area.ui_type = 'UV'
                if area.ui_type != 'UV':
                    raise RuntimeError('UV editor subtype did not change')
            if area.type != area_type:
                raise RuntimeError('Editor type did not change')
        return {'FINISHED'}
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        # Only the uniquely identified window created by this call is closed.
        with bpy.context.temp_override(window=target):
            bpy.ops.wm.window_close('EXEC_DEFAULT', False)
        return {'CANCELLED'}


def run(context, key, *, hotbox=False):
    import bpy
    if not available(context, key, hotbox=hotbox)[0]:
        return {'CANCELLED'}
    if key in _RAISE_WINDOWS:
        with bpy.context.temp_override(window=context.window):
            return bpy.ops.wm.axismeld_raise_windows('EXEC_DEFAULT', False, all_windows=_RAISE_WINDOWS[key])
    if key in _PANEL_TARGETS:
        from . import property_navigation
        shown, _ = property_navigation.menu_panel(
            context, _PANEL_TARGETS[key], hotbox=hotbox, show=True, windows=True)
        return {'FINISHED'} if shown else {'CANCELLED'}
    if key in _PROPERTY_TARGETS:
        from . import property_navigation
        return property_navigation.run(context, _PROPERTY_TARGETS[key])
    if key == 'properties.render':
        editor = _render_editor(context)
        if editor:
            from . import property_navigation
            return property_navigation._set_tab(*editor, 'RENDER')
        return _open_editor(context, key)
    if key.startswith('editor.'):
        return _open_editor(context, key)
    _, name, props, _, _, _ = _CREATES[key[7:]]
    with bpy.context.temp_override(window=context.window, area=context.area, region=context.region):
        # This is the only undo-owning call: no mode changes or manual undo push.
        return getattr(bpy.ops.object, name)('EXEC_DEFAULT', True, **props)
