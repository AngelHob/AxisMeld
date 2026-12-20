# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Share static Space menu selections with the existing menubar title history."""

from functools import lru_cache

from . import hotbox_catalog, hotbox_tear, menu_repeat as repeat, menubar_runtime as runtime
from .commands import PRESET_NAME
from .maya_menu_catalog import MAYA_ROW_IDS, MAYA_SHELF_ROWS


_ERRORS = (*repeat._ERRORS, ImportError, IndexError)
# Some immediate destructive operations can be replayed from Recent. A title
# has no visible command label, so don't offer those as a blind repeat.
_EXCLUDED = frozenset({
    'edit.delete', 'object.replace_data', 'mesh.combine_objects', 'mesh.cleanup_loose',
    'mesh.cleanup_degenerate', 'mesh.cleanup_limited_dissolve', 'mesh.clear_face_material',
    'deform.shape_key_remove', 'deform.vertex_group_remove', 'deform.vertex_group_clean',
    'deform.lattice_reset', 'selection.loop_delete',
})
_PREFIXES = ('edit.delete_', 'edit.bake_', 'mesh.delete_', 'mesh.dissolve_',
             'curve.delete_', 'surface.delete_')


@lru_cache(maxsize=1)
def _index():
    """Keep only direct command children. Option cells never enter this traversal."""
    from bl_ui import space_axismeld_menubar as bar
    from .hotbox_runtime import SUPPORTED_COMMANDS

    titles, forward, reverse = set(), {}, {}
    roots = {n['id'] for n in bar._CATALOG['menus'] if n['kind'] == 'menu'}
    roots.difference_update(bar._CATALOG.get('archived_roots', ()))
    ancestors = repeat._ancestors()

    def visit(menu, path):
        owner, title = path[0], path[-1]
        if (owner not in MAYA_ROW_IDS or owner in hotbox_tear._LIVE_MENUS or
                menu.get('presentation') != 'list' or ancestors.get(owner) != path):
            return
        for node in menu['children']:
            row = node['id']
            if node['kind'] == 'menu':
                visit(node, (row, *path))
                continue
            command = node.get('command')
            if (node['kind'] != 'command' or not node['enabled'] or not command or
                    row not in MAYA_ROW_IDS or row.endswith('.options') or
                    command not in SUPPORTED_COMMANDS or command.endswith('.options') or
                    command in _EXCLUDED or command.startswith(_PREFIXES) or
                    not hotbox_catalog.command_policy(command)[1]):
                continue
            origin = MAYA_SHELF_ROWS.get(row)
            if not origin or origin[0] != owner or origin[2] != command or origin[1].endswith('.options'):
                continue
            record = (owner, origin[1], 'command', command)
            forward[title, row, command] = record
            # Never choose between normalized aliases by catalog order.
            slot = (title, record)
            reverse[slot] = None if slot in reverse else row

    for group in hotbox_catalog.default_catalog():
        if group['id'] not in {'common', 'modeling'}:
            continue
        for menu in group['children']:
            title = menu['id']
            if (menu['kind'] == 'menu' and title in roots and title in MAYA_ROW_IDS and
                    title.count('.') == 1 and title.startswith(group['id'] + '.')):
                titles.add(title)
                visit(menu, (title,))
    return titles, forward, reverse


def clear_cache():
    _index.cache_clear()


def _source(context, title):
    if (title not in _index()[0] or context.area.type != 'VIEW_3D' or
            context.region.type != 'WINDOW' or context.space_data != context.area.spaces.active or
            context.window_manager.is_interface_locked or
            context.window_manager.keyconfigs.active.name != PRESET_NAME):
        return None
    modal = context.window.modal_operators
    if len(modal) > 1 or any(op.bl_idname != 'VIEW3D_OT_axismeld_hotbox' for op in modal):
        return None
    token = runtime.source_token(context)
    source = runtime._from_token(context, token, True)
    if (not source or source.area != context.area or source.region != context.region or
            source.view_layer != context.view_layer):
        return None
    group = repeat._group(context, title, token)
    if group:
        return group, token, context.space_data.as_pointer()
    return None


def clear(context, title):
    try:
        source = _source(context, title)
        if source:
            repeat._history.pop((source[0], title), None)
    except _ERRORS:
        pass


def _record(context, title, row, command):
    _, forward, reverse = _index()
    record = forward.get((title, row, command))
    if (record and reverse.get((title, record)) == row and
            MAYA_SHELF_ROWS.get(row) == (record[0], record[1], command) and
            title in repeat._ancestors().get(record[0], ()) and repeat._route(context, *record)):
        return record
    return None


def capture(context, title, row, command):
    """No dispatch. The caller clears the old slot before an ordinary selection."""
    try:
        source = _source(context, title)
        if source:
            record = _record(context, title, row, command)
            if record and runtime.available(context, 'command', command, source[1])[0]:
                return source, title, row, record
    except _ERRORS:
        pass
    return None


def commit(context, ticket):
    """Only called after FINISHED. A successful edit can change its own poll."""
    if not ticket:
        return
    try:
        source, title, row, record = ticket
        if (source and source == _source(context, title) and
                record == _record(context, title, row, record[3])):
            repeat._save(source[0], record[0], record)
    except _ERRORS:
        pass


def lookup(context, title):
    """Return an exact row for the native live-menu enabled check, never run it."""
    try:
        source = _source(context, title)
        if source:
            record = repeat._history.get((source[0], title))
            row = _index()[2].get((title, record))
            if (row and record == _record(context, title, row, record[3]) and
                    runtime.available(context, 'command', record[3], source[1])[0]):
                return row, record[3]
    except _ERRORS:
        pass
    return None
