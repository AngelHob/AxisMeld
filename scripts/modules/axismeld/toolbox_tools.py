# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Project a single native toolbar traversal into a narrow, grouped tool column."""


def project(tools, fixed, active, group_active):
    """Keep native tuple indices, even when fixed buttons absorb some group members.

    Return the native ID lookup for this draw and ordered (button, submenu) pairs.
    None between pairs or submenu items is a separator. Never retain ToolDefs across draws.
    """
    items = {}
    rows = []
    gap = False
    for entry in tools:
        if entry is None:
            gap = bool(rows)
            continue
        group = entry if type(entry) is tuple else (entry,)
        if group_active is None:
            # Fixed column and selection menu need only the ID lookup.
            for tool in group:
                if name := getattr(tool, 'idname', ''):
                    items.setdefault(name, tool)
            continue
        members = []
        selected = previous = None
        first = getattr(group[0], 'idname', '') if group else ''
        remembered = group_active.get(first, 0)
        for index, tool in enumerate(group):
            if tool is None:
                if members and members[-1] is not None:
                    members.append(None)
                continue
            name = getattr(tool, 'idname', '')
            if not name or name in items:
                continue
            items[name] = tool
            if name in fixed:
                continue
            if name == active:
                selected = tool
                if first and type(entry) is tuple:
                    group_active[first] = index
            if index == remembered:
                previous = tool
            members.append(tool)
        if not members:
            continue
        if members[-1] is None:
            members.pop()
        if gap:
            rows.append(None)
            gap = False
        rows.append((selected or previous or members[0], tuple(members) if len(members) > 1 else ()))
    return items, rows


SELECT_KEYS = ('select_box', 'select_lasso', 'select_circle')
_SELECT_IDS = tuple('builtin.' + key for key in SELECT_KEYS)


def fixed_buttons(toolbox, active):
    key = active.removeprefix('builtin.') if active in _SELECT_IDS else SELECT_KEYS[0]
    return [key if item == SELECT_KEYS[0] else item for item in toolbox.split() if item not in SELECT_KEYS[1:]]


def select_step(previous, source, active, now, interval, adjacent):
    if (adjacent and previous and previous[:2] == (source, active) and
            0 <= now - previous[2] <= interval):
        return source, _SELECT_IDS[(_SELECT_IDS.index(active) + 1) % len(_SELECT_IDS)], now
    return source, _SELECT_IDS[0], now


_last_select = None


def end_select_sequence():
    global _last_select
    _last_select = None


def select_press(context, event, activate):
    """Called only by the resolved Select Tool binding, after modal handoff."""
    from time import monotonic
    global _last_select
    source = (context.window.as_pointer(), context.workspace.session_uid, context.area.as_pointer(),
              context.region.as_pointer(), context.mode, context.active_object.session_uid if context.active_object else 0)
    active = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    step = select_step(_last_select, source, active.idname if active else '', monotonic(),
                       context.preferences.inputs.mouse_double_click_time / 1000,
                       event.type_prev == 'Q' and event.value_prev == 'RELEASE')
    _last_select = None
    result = activate(step[1])
    if result == {'FINISHED'}:
        _last_select = step
    return result


MODE_MENU = 'mode_tools'
MODE_PREFIX = MODE_MENU + '.'


def mode_command(command):
    if not isinstance(command, str) or not command.startswith(MODE_PREFIX):
        return False
    token = command[len(MODE_PREFIX):]
    return len(token) == 32 and all(c in '0123456789abcdef' for c in token)


def _mode_key(origin, name):
    from hashlib import blake2s
    return MODE_PREFIX + blake2s((origin + '\0' + name).encode('utf8'), digest_size=16).hexdigest()


def _mode_source(context):
    if (getattr(getattr(context, 'area', None), 'type', '') != 'VIEW_3D' or
            getattr(getattr(context, 'region', None), 'type', '') != 'WINDOW'):
        return None
    from bl_ui import space_axismeld_layout as layout
    source, origin = layout._toolbox_origin(context)
    if (not source or not origin or source.area != context.area or source.region != context.region):
        return None
    tools = layout._toolbox_catalog(context)
    return origin, [(name, label) for name, label in tools if name not in layout._toolbox_fixed]


def insert_mode_menu(context, menus):
    """Populate only the live Space menu, never a toolbar redraw or marking stroke."""
    source = _mode_source(context)
    if not source or not source[1]:
        return None
    from .hotbox_catalog import _node
    pane = next(group for group in menus if group['id'] == 'pane')
    narrow = context.region.width < 900 * context.preferences.system.ui_scale
    panels = next((n for n in pane['children'] if n['id'] == 'pane.panels'), None)
    origin, tools = source
    active = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    search = _mode_key(origin, '')
    choices = [_node(search, 'command', 'Search Tools in Current Mode', command=search)]
    # Keep the entire registry searchable even if an extension installs hundreds of items.
    for name, label in tools[:128]:
        command = _mode_key(origin, name)
        title = ' '.join((label or name).split())[:128]
        title = ''.join(c if c.isprintable() else ' ' for c in title).strip() or 'Tool'
        item = _node(command, 'command', title, command=command)
        item.update(indicator='radio', checked=bool(active and active.idname == name))
        choices.append(item)
    menu = _node(MODE_MENU, 'menu', 'Mode Tools', presentation='list', children=choices)
    if narrow and panels:
        panels['children'].insert(0, menu)
    else:
        pane['children'].append(menu)
    return menu


def resolve_mode_tool(context, command):
    if not mode_command(command):
        return None
    source = _mode_source(context)
    if source and source[1]:
        origin, tools = source
        if command == _mode_key(origin, ''):
            return origin, ''
        for name, _label in tools[:128]:
            if command == _mode_key(origin, name):
                return origin, name
    return None


def run_mode_tool(context, command):
    import bpy
    target = resolve_mode_tool(context, command)
    if not target:
        return {'CANCELLED'}
    origin, name = target
    if not name:
        result = bpy.ops.wm.axismeld_toolbox_search('INVOKE_DEFAULT', False, origin=origin)
        return {'FINISHED'} if 'INTERFACE' in result else result
    if not bpy.ops.wm.tool_set_by_id.poll():
        return {'CANCELLED'}
    return bpy.ops.wm.tool_set_by_id('EXEC_DEFAULT', False, name=name, space_type='VIEW_3D', cycle=False)
