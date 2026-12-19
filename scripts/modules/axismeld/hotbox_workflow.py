# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Project optional Maya menu sets into the Space hotbox without changing the active set."""

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256

EXTRA_ROWS = ('rigging', 'animation', 'fx', 'rendering')
PREFIX = 'flow.'
_NATIVE = frozenset({'native', 'native_group', 'animation_native', 'rigging_native', 'engine_selector',
                     'skin_weight', 'skin_weight_options'})
_ACTION = frozenset({'command', 'action'})
_TEST_RESOLUTION = 'maya.menubar.rendering.render.test_resolution'


@dataclass(frozen=True)
class Binding:
    row: str
    parent: str
    source: dict
    options: bool = False
    modes: frozenset = frozenset()

    @property
    def item(self):
        return self.source['options'] if self.options else self.source

    @property
    def key(self):
        item = self.item
        return item.get('action_key' if item['kind'] == 'action' else 'command', '')


def _identity(row, parent, node):
    # Shared workspace roots need distinct placement identities in different sets.
    # Use the host for dynamically inserted native menu links. Labels are never IDs.
    key = node.get('id') or node['host']
    digest = sha256((parent + '/' + key).encode('utf8')).hexdigest()[:20]
    return PREFIX + row + '.' + digest


@lru_cache(maxsize=1)
def _blueprint():
    # Pure catalog construction. Neither Blender RNA pointers nor selection state is cached.
    from .workspace_menu_catalog import build_workspace_menubar
    from .workflows import MENU_ROOTS, SET_LABELS, animation, rendering
    roots = {node['id']: node for node in build_workspace_menubar()['menus']}
    bindings = {}
    reserved = set()
    appearances = {}
    catalog = {}

    def project(row, parent, node, *, options=False, modes=frozenset()):
        item = node['options'] if options else node
        kind = item['kind']
        key = parent + '.options' if options else _identity(row, parent, node)
        if key in reserved:
            raise ValueError('Duplicate hotbox placement ' + key)
        reserved.add(key)
        result = dict(id=key, label=item.get('label', ''), kind=kind, command='', reason='',
                      enabled=False, children=[])
        if kind == 'menu':
            entries = list(item.get('children', ()))
            native = animation.NATIVE_MENUS.get(item['id'])
            if native:
                allowed, host, label, icon = native
                entries.insert(int(bool(entries and entries[0]['kind'] == 'separator')),
                               dict(kind='animation_native', host=host, label=label, icon=icon))
            for child in entries:
                if child.get('id') == rendering.ENGINE_SELECTOR:
                    child = rendering.ENGINE_SELECTOR_ROW
                enabled_modes = frozenset(native[0]) if native and child['kind'] == 'animation_native' else frozenset()
                result['children'].append(project(row, key, child, modes=enabled_modes))
            result.update(presentation='list', enabled=any(n['kind'] != 'separator' for n in entries))
            if not result['enabled']:
                result['reason'] = 'Maya dynamic menu provider is not implemented'
        elif kind == 'separator':
            pass
        elif kind in _ACTION or kind in _NATIVE:
            bindings[key] = Binding(row, parent, node, options, modes)
            result.update(kind='command', command=key)
        else:
            result.update(kind='disabled', reason=item.get('reason') or 'Unavailable in Blender')
        if not options and kind not in {'menu', 'separator'} and node.get('options'):
            result['children'].append(project(row, key, node, options=True))
        if item.get('indicator') in {'radio', 'checkbox'} and result['kind'] in {'command', 'disabled'}:
            result.update(indicator=item['indicator'], checked=False)
        appearances[key] = item
        return result

    for row in EXTRA_ROWS:
        catalog[row] = dict(id=row, kind='menu', label=SET_LABELS[row.upper()], command='',
                            presentation='list', reason='', enabled=True,
                            children=[project(row, row, roots[key]) for key in MENU_ROOTS[row.upper()]])
    return catalog, bindings, appearances


def binding(key):
    return _blueprint()[1].get(key) if key.startswith(PREFIX) else None


def placeholder_indicator(key):
    if key.startswith(PREFIX):
        return _blueprint()[2].get(key, {}).get('indicator')
    return None


def bindings():
    return _blueprint()[1].items()


def placeholders():
    _, table, appearances = _blueprint()
    return ((key, node['indicator']) for key, node in appearances.items()
            if key not in table and node.get('indicator') in {'radio', 'checkbox'})


def _capability(context, target, token):
    if context is None:
        return False, 'Requires a 3D View.'
    if target.modes and context.mode not in target.modes:
        return False, 'This native menu is unavailable in the current mode.'
    kind = target.item['kind']
    if kind in _ACTION:
        from . import menubar_runtime
        return menubar_runtime.available(context, kind, target.key, token)
    from . import hotbox_workflow_native
    return hotbox_workflow_native.available(context, target.source, options=target.options)


def _resolve(context, node, token, cache, appearances, table):
    key = node['id']
    item = appearances.get(key)
    if item and context is not None:
        from bl_ui import space_axismeld_menubar as bar
        if item.get('id', '').startswith(_TEST_RESOLUTION + '.') and context.scene:
            item = next(bar._resolution_rows([item], context.scene.render))
        if item.get('label'):
            node['label'] = bar.iface(item['label'], bar._caption_context(item))
    target = table.get(key)
    if target:
        kind = target.item['kind']
        cache_key = ((kind, target.key) if kind in _ACTION else (kind, target.source.get('id', key), target.options))
        if cache_key not in cache:
            allowed, reason = _capability(context, target, token)
            state = None
            if context is not None and allowed and kind == 'command':
                from . import menubar_runtime
                state = menubar_runtime.state(context, kind, target.key, token)
            elif context is not None and kind == 'native' and item.get('native_key') == 'render.lock_interface':
                state = 'checkbox', bool(context.scene.render.use_lock_interface)
            cache[cache_key] = allowed, reason, state
        allowed, reason, state = cache[cache_key]
        node['enabled'] = bool(allowed)
        node['reason'] = reason or (item.get('reason') if allowed else 'Unavailable in Blender') or ''
        if state is not None:
            node['indicator'], node['checked'] = state
    for child in node['children']:
        _resolve(context, child, token, cache, appearances, table)


def rows(settings):
    return [name for name in EXTRA_ROWS if name in settings['rows']]


def groups(context, settings):
    requested = rows(settings)
    if not requested:
        return []
    from copy import deepcopy
    catalog, table, appearances = _blueprint()
    token = ''
    if context is not None:
        from . import menubar_runtime
        token = menubar_runtime.source_token(context)
    result = []
    cache = {}
    for row in requested:
        root = deepcopy(catalog[row])
        _resolve(context, root, token, cache, appearances, table)
        result.append(root)
    return result


def is_tool_target(context, key):
    target = binding(key)
    if target and target.item['kind'] in _ACTION:
        from . import menubar_runtime
        return menubar_runtime.is_tool_target(context, target.item['kind'], target.key,
                                              menubar_runtime.source_token(context))
    return False


def run(context, key, settings):
    target = binding(key)
    if (not target or target.row not in settings['rows'] or context.area.type != 'VIEW_3D' or
            context.region.type != 'WINDOW'):
        return {'CANCELLED'}
    from . import menubar_runtime
    token = menubar_runtime.source_token(context)
    if not token or not _capability(context, target, token)[0]:
        return {'CANCELLED'}
    kind = target.item['kind']
    if kind == 'action':
        from . import menubar_actions
        if target.key in menubar_actions.STEREO_ACTIONS or target.key in menubar_actions.STEREO_EDITS:
            from . import stereo_camera
            return stereo_camera.after_release(context, target.key)
    if kind in _ACTION:
        return menubar_runtime.run(context, kind, target.key, token)
    from . import hotbox_workflow_native
    return hotbox_workflow_native.run(context, target.source, options=target.options)
