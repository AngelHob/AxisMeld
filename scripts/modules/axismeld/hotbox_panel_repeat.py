# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Share viewport-title history with Space. Only the native hotbox submits rows."""

from functools import lru_cache

from . import hotbox_catalog, menu_repeat, panel_repeat as panel, viewport_actions as view

_OWNERS = {'pane.view': panel.VIEW, 'pane.shading': panel.SHADING,
           'pane.lighting': panel.LIGHTING, 'pane.show': panel.SHOW}
_SHADING = {'shading.type.WIREFRAME': 'view.wireframe', 'shading.type.SOLID': 'view.shaded',
            'shading.type.MATERIAL': view.PREVIEW_MATERIAL}
_LIGHTING = {'light.' + value: key for key, value in view._LIGHTING.items()}


@lru_cache(maxsize=4)
def _rows(title):
    """Only unambiguous primary rows. Never descend into an operator's options."""
    by_command = {}

    def visit(nodes):
        for node in nodes:
            if node['kind'] == 'menu':
                visit(node['children'])
            elif node['kind'] == 'command' and not node['id'].endswith('.options'):
                by_command.setdefault(node['command'], set()).add(node['id'])
            elif (title == 'pane.view' and node['kind'] == 'disabled' and not node['children']):
                # Camera Settings placeholders promoted by viewport_actions.populate.
                for key in (*view.FRAME_CHOICES, *view.FILM_FITS, *view.VIEW_GUIDES):
                    if node['id'] == view.CAMERA_ROWS[key]:
                        by_command.setdefault(key, set()).add(node['id'])

    for root in hotbox_catalog._DEFAULT_CATALOG:
        if root['id'] == 'pane':
            for menu in root['children']:
                if menu['id'] == title and menu['kind'] == 'menu':
                    visit(menu['children'])
                    for key in (view.PREVIEW_MATERIAL, view.SCENE_WORLD):
                        row, parent = view.VIEW_CONTROL_ROWS[key]
                        if parent == title:
                            by_command.setdefault(key, {row})
    return {key: next(iter(ids)) for key, ids in by_command.items() if len(ids) == 1}


def _source(context, owner):
    if (context.area.type != 'VIEW_3D' or context.region.type != 'WINDOW' or
            context.window_manager.is_interface_locked or
            tuple(op.bl_idname for op in context.window.modal_operators) not in
            ((), ('VIEW3D_OT_axismeld_hotbox',))):
        return None
    group = menu_repeat._group(context, owner, panel.token(context))
    return group if group and group[-2] == context.region.as_pointer() else None


def _commands(context, owner):
    """Translate only equivalent title actions. Material and Rendered have distinct toggles."""
    commands = {key: key for key in panel.ACTIONS[owner] if key.startswith(('display.', 'view.'))}
    space = context.space_data
    if owner == panel.SHOW:
        commands.update((key, 'display.viewport_' + key.lower()) for key in panel._FILTERS)
    elif owner == panel.SHADING:
        if not any(getattr(space, field, False) for field in (*panel._FLAT, 'axismeld_mesh_bounds')):
            commands.update(_SHADING)
    elif owner == panel.LIGHTING:
        commands.update(_LIGHTING)
        target = view._scene_world(context)
        if target:
            commands[target[1]] = view.SCENE_WORLD
        if view.selected_light_field(context):
            commands.update((space.shading.type + '.' + key, key) for key in panel._LAMPS)
    return commands


def _route(context, title, owner, action):
    if action in view.FRAME_CHOICES:
        action = panel._view_target(context, action, panel.token(context))
    commands = _commands(context, owner)
    command = commands.get(action)
    rows = _rows(title)
    if command not in rows:
        return None
    reverse = panel.next_action(context, owner, action)
    if not reverse or commands.get(reverse) not in rows:
        return None
    return rows[command], command, action, reverse


def clear(context, title):
    try:
        owner = _OWNERS[title]
        menu_repeat._save(_source(context, owner), owner, None)
    except panel._ERRORS:
        pass


def capture(context, title, row, command):
    """Call after clearing the previous entry, before submitting the actual row."""
    try:
        owner = _OWNERS[title]
        group = _source(context, owner)
        if not group or not row or _rows(title).get(command) != row:
            return None
        actions = [key for key, value in _commands(context, owner).items() if value == command]
        if len(actions) == 1:
            route = _route(context, title, owner, actions[0])
            if route and route[:2] == (row, command):
                return group, title, *route
    except panel._ERRORS:
        pass
    return None


def commit(context, ticket):
    """The caller has already observed successful completion."""
    try:
        group, title, row, command, action, reverse = ticket
        owner = _OWNERS[title]
        if (not group or _source(context, owner) != group or (group, owner) in menu_repeat._history or
                _rows(title).get(command) != row or reverse not in panel.ACTIONS[owner]):
            return False
        commands = _commands(context, owner)
        if commands.get(action) != command or commands.get(reverse) not in _rows(title):
            return False
        if action != reverse and panel.next_action(context, owner, reverse) != action:
            return False
        if action in view.FRAME_CHOICES and context.space_data.overlay.show_camera_guides != view.FRAME_CHOICES[action]:
            return False
        menu_repeat._save(group, owner, reverse)
        return True
    except panel._ERRORS:
        return False


def lookup(context, title):
    """The native caller must still match parent, row, command and live enabled state."""
    try:
        owner = _OWNERS[title]
        group = _source(context, owner)
        action = menu_repeat._history.get((group, owner)) if group else None
        if action in panel.ACTIONS[owner]:
            route = _route(context, title, owner, action)
            if route:
                return route[:2]
    except panel._ERRORS:
        pass
    return None
