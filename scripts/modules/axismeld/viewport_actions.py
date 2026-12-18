# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed hotbox actions. User names, paths and revisions stay in the panel."""
from types import MappingProxyType


SCENE_LIGHTS = 'view.scene_lights'
BOOKMARK = 'display.isolation_bookmark'
AUTO_LOAD = MappingProxyType({
    'display.isolate_auto_new': ('axismeld_isolate_auto_new', 'Auto Load New Objects', '自动加载新对象'),
    'display.isolate_auto_selected': ('axismeld_isolate_auto_selected', 'Auto Load Selected Objects', '自动加载选定对象'),
})
COMMANDS = MappingProxyType({
    SCENE_LIGHTS: (SCENE_LIGHTS, ('Lighting', 'Use All Lights'),
                   'Enable Scene Lights in Material Preview or an existing Eevee or Cycles rendered viewport.'),
    **{key: (key, ('Show', 'Isolate Select', name),
             'Requires Isolate Select in Object Mode. Auto Load Selected Objects takes priority.')
       for key, (_, name, _) in AUTO_LOAD.items()},
    BOOKMARK: ('BOOKMARK', ('Show', 'Isolate Select', 'Bookmarks', 'Bookmark Current Objects'),
               'Save the isolated objects from this viewport in an editable scene.'),
    'display.preset_save': ('SAVE', ('Show', 'Save Current Selection...'),
                            'Save a new combination of visible object types in this viewport.'),
    'display.preset_reset': ('RESET', ('Show', 'Reset Current Preset'),
                             'Restore the last named preset after changing visible object types.'),
    'display.preset_delete': ('DELETE', ('Show', 'Delete Current Preset'),
                              'Select a named viewport preset to delete it with confirmation.'),
})


# Hotbox-only launchers. Keep them out of static Maya rows, shelf and shortcut bindings.
LISTS = MappingProxyType({
    'display.isolation_list': ('maya.pane.show.isolate_select.bookmarks', 'Recall Isolated Objects…', '载入独立显示书签…'),
    'display.preset_list': ('maya.pane.show.viewport_presets', 'Apply Viewport Preset…', '应用视口预设…'),
    'view.bookmark_list': ('maya.pane.view.bookmarks', 'Restore View Bookmark…', '恢复视图书签…'),
})


def insert_lists(context, menus):
    """Insert fixed launchers into a fresh runtime tree. Never enumerate user data here."""
    view = getattr(getattr(context, 'preferences', None), 'view', None)
    chinese = getattr(view, 'use_translate_interface', False) and view.language.startswith('zh')
    pane = next(root for root in menus if root['id'] == 'pane')
    pending = [node for node in pane['children'] if node['id'] in {'pane.show', 'pane.view'}]
    parents = {}
    while pending:
        children = pending.pop()['children']
        for child in children:
            parents[child['id']] = (child, children)
            if child['kind'] == 'menu':
                pending.append(child)
    for key, (anchor, en, zh) in LISTS.items():
        child, siblings = parents[anchor]
        row = dict(id='panel.' + key, kind='command', label=zh if chinese else en,
                   command=key, enabled=True, reason='', children=[])
        if child['kind'] == 'separator':
            siblings.insert(siblings.index(child) + 1, row)
        else:
            child['children'].append(row)


def _scene_lights(context):
    # Match the two independent switches in VIEW3D_MT_axismeld_lighting.
    shading = getattr(getattr(context, 'space_data', None), 'shading', None)
    mode = getattr(shading, 'type', None)
    if mode == 'MATERIAL':
        key = 'use_scene_lights'
    elif mode == 'RENDERED' and getattr(context, 'engine', '') in {'BLENDER_EEVEE', 'CYCLES'}:
        key = 'use_scene_lights_render'
    else:
        return None
    return (shading, key) if type(getattr(shading, key, None)) is bool else None


def _call(context, command, *, execute):
    if ((command not in COMMANDS and command not in LISTS) or getattr(getattr(context, 'space_data', None), 'type', None) != 'VIEW_3D' or
            getattr(getattr(context, 'area', None), 'type', None) != 'VIEW_3D' or
            getattr(getattr(context, 'region', None), 'type', None) != 'WINDOW'):
        return {'CANCELLED'} if execute else False
    if command == SCENE_LIGHTS:
        target = _scene_lights(context)
        if not execute:
            return target is not None
        if not target:
            return {'CANCELLED'}
        shading, key = target
        # Use All Lights is a radio action, not a toggle.
        if not getattr(shading, key):
            setattr(shading, key, True)
        return {'FINISHED'} if getattr(shading, key) else {'CANCELLED'}
    if command in LISTS:
        if not execute:
            return True
        from bl_ui.space_axismeld_view import open_named_list
        return open_named_list(context, command)
    from bl_ui.space_axismeld_view import panel_action
    return panel_action(context, COMMANDS[command][0], execute=execute)


def command_state(context, command):
    if command == SCENE_LIGHTS:
        target = _scene_lights(context)
        return ('radio', getattr(*target)) if target else None
    if command not in AUTO_LOAD:
        return None
    view = getattr(context, 'space_data', None)
    value = getattr(view, AUTO_LOAD[command][0], None)
    return ('checkbox', value) if type(value) is bool else None


def available(context, command):
    if command in LISTS:
        return (True, '') if _call(context, command, execute=False) else (False, 'Requires a 3D viewport')
    if command not in COMMANDS:
        return False, ''
    return (True, '') if _call(context, command, execute=False) else (False, COMMANDS[command][2])


def run(context, command):
    return _call(context, command, execute=True)
