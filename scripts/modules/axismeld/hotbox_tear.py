# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later

"""Static hotbox list directories that can reuse a real menubar palette."""

_DISPATCH = {'command': 'command', 'action': 'action_key', 'native': 'native_key'}
_LIVE_MENUS = {'maya.common.select.quick_select_sets', 'maya.common.windows.workspaces'}


def _same_action(node, command):
    field = _DISPATCH.get(node.get('kind'))
    return bool(field and command and node.get(field) == command)


def _matches(row, parent, children, sources):
    # A normalized m3 ID is not a unique Maya origin. Use the converter's
    # original row, parent AND command, including for repeated commands.
    source = sources.get(row['id'])
    if not source or source[0] != parent or source[2] != row.get('command'):
        return False
    target = children.get(source[1])
    if not target or not _same_action(target, source[2]):
        return False
    cells = row.get('children', ())
    if not cells:
        return True
    if len(cells) != 1 or cells[0]['id'] != row['id'] + '.options':
        return False
    cell = cells[0]
    if cell['kind'] == 'disabled':
        return not cell.get('command')
    option = target.get('options')
    return bool(cell['kind'] == 'command' and option and option['id'] == source[1] + '.options' and
                _same_action(option, cell.get('command')))


def parent_links(catalog, hotbox_roots):
    """Map hotbox menu IDs to palette IDs, before context polling or dynamic rows.

    Pass build_workspace_menubar() and hotbox_catalog.default_catalog().
    Rebuild on catalog changes, not on each hotbox draw.
    """
    from .maya_menu_catalog import MAYA_ROW_IDS, MAYA_SHELF_ROWS

    links = {}
    roots = {menu['id']: menu for menu in catalog['menus']
             if menu['id'] not in catalog.get('archived_roots', ())}

    def visit(menu, target):
        identifier = menu['id']
        valid = bool(target and target['kind'] == 'menu' and identifier in MAYA_ROW_IDS and
                     identifier not in _LIVE_MENUS and menu.get('presentation') == 'list')
        nodes = target.get('children', ()) if valid else ()
        children = {item['id']: item for item in nodes}
        complete = valid and len(children) == len(nodes)
        actionable = False
        for row in menu.get('children', ()):
            kind = row['kind']
            if kind == 'menu':
                # Visit siblings even after a mismatch. Empty disabled branches
                # neither qualify a directory nor invalidate an otherwise solid match.
                matched, used = visit(row, children.get(row['id']))
                if used:
                    actionable = True
                    complete &= matched
            elif kind in {'disabled', 'separator'} and not row.get('command') and not any(
                    cell.get('command') for cell in row.get('children', ())):
                continue
            else:
                actionable = True
                complete &= kind == 'command' and _matches(row, identifier, children, MAYA_SHELF_ROWS)
        if complete and actionable and any(n['kind'] in {'menu', 'command', 'action'} for n in nodes):
            links[identifier] = target['id']
        return complete, actionable

    for group in hotbox_roots:
        if group['id'] not in {'common', 'modeling'}:
            continue
        for menu in group.get('children', ()):
            if menu['kind'] == 'menu' and menu['id'].startswith(group['id'] + '.'):
                visit(menu, roots.get(menu['id']))
    return links


# The runtime holds identifiers only. Never retain an area, operator or window.
_links = None
_ERRORS = (AttributeError, ImportError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def clear(*_):
    global _links
    _links = None


def _host(context):
    import bpy
    if bpy.app.background:
        return None
    from bl_ui import space_axismeld_menubar as bar, space_axismeld_menu_palette as palette
    from bl_ui.space_axismeld_layout import is_maya
    from .menubar_runtime import resolve_source

    if (not context.window or context.window.parent or context.area.type != 'VIEW_3D' or
            context.region.type != 'WINDOW' or context.window_manager.is_interface_locked or
            not is_maya(context) or not bar.enabled(context) or
            'axismeld_menu_token' not in bpy.types.Region.bl_rna.properties or
            not all('bl_rna' in cls.__dict__ for cls in palette.classes) or
            not bpy.ops.wm.axismeld_menu_window.poll()):
        return None
    source = resolve_source(context)
    if source and source.area == context.area and source.region == context.region:
        return bar
    return None


def _mapping(bar):
    global _links
    if _links is None:
        from .hotbox_catalog import default_catalog
        _links = parent_links(bar._CATALOG, default_catalog())
    return _links


def _registered(bar, identifier):
    import bpy
    name = bar._MENU_NAMES.get(identifier)
    return name and getattr(bpy.types, name, None) is not None


def target(identifier, context=None):
    """Resolve again in the original 3D WINDOW just before invoking the palette."""
    try:
        if context is None:
            import bpy
            context = bpy.context
        bar = _host(context)
        result = _mapping(bar).get(identifier) if bar else None
        if result and _registered(bar, result):
            return result
    except _ERRORS:
        pass
    return ''


def _branch(identifier, parent, depth):
    if depth == 2:
        return parent in {'common', 'modeling'} and identifier.partition('.')[0] == parent
    if depth == 3 and identifier == 'axismeld.common.display.subdivision_preview':
        return parent == 'common.display'
    return depth >= 3 and identifier.rpartition('.')[0] == ('maya.' + parent if depth == 3 else parent)


def valid_flag(node, path):
    """Only explicit true, on real source menus under an unbroken list path."""
    if (not node['enabled'] or not node['children'] or node.get('tear_off') is not True or
            node['kind'] != 'menu' or node.get('presentation') != 'list' or not path):
        return False
    from .maya_menu_catalog import MAYA_ROW_IDS
    parent = path[0]
    for depth, identifier in enumerate((*path[1:], node['id']), 2):
        if identifier not in MAYA_ROW_IDS or identifier in _LIVE_MENUS or not _branch(identifier, parent, depth):
            return False
        parent = identifier
    return True


def attach(context, menus):
    """Decorate only the live Space copy. A missing UI host leaves the catalog unchanged."""
    try:
        bar = _host(context)
        if not bar:
            return
        links = _mapping(bar)
        pending = [(root, 1) for root in menus if root['id'] in {'common', 'modeling'}]
        while pending:
            parent, depth = pending.pop()
            for row in parent['children']:
                if (row['kind'] != 'menu' or row.get('presentation') != 'list' or
                        not _branch(row['id'], parent['id'], depth + 1) or row['id'] in _LIVE_MENUS):
                    continue
                pending.append((row, depth + 1))
                linked = links.get(row['id'])
                if linked and row['enabled'] and row['children'] and _registered(bar, linked):
                    row['tear_off'] = True
    except _ERRORS:
        return
