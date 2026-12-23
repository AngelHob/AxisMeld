# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Personal workspace exchange in the private axismeld_r3_window fixture."""

from copy import deepcopy
import json

import bpy

from axismeld import hotbox_runtime, workspace_config as config, workspace_exchange as exchange
from axismeld.workflows.workspaces import WORKSPACE_COMMANDS, WORKSPACE_FILES, WORKSPACE_MENU
from bl_ui import space_axismeld_workspace_exchange as ui
from bl_ui import space_axismeld_workspaces as ws


def _root(api):
    root = api['root'].resolve()
    assert ws._root().resolve() == root / 'user' / 'config' / 'axismeld'
    return root


def _layout():
    ctx = bpy.context
    return (ctx.workspace.session_uid, ctx.screen.session_uid, ws._current(ctx.workspace),
            tuple(w.session_uid for w in bpy.data.workspaces), tuple(w.as_pointer() for w in ctx.window_manager.windows))


def _exchange(api):
    root = _root(api)
    ctx = bpy.context
    path = root / ('Shared' + exchange.SUFFIX)
    name = '共享布局 R4'
    with api['view']():
        start = _layout()
        state = ws._read()
        old = deepcopy(dict(state))
        data = ws._capture(ctx, ctx.window)
        config.put(state, name, data)
        state['last'] = old['last']
        ws._write(state)
        top = ws.window_items(ws.bar._NODES[WORKSPACE_MENU]['children'])
        menus = json.loads(hotbox_runtime.snapshot(ctx))['menus']
        windows = next(m for g in menus for m in g['children'] if m['id'] == 'common.windows')
        rows = next(m for m in windows['children'] if m['id'] == WORKSPACE_MENU)['children']
        ids = [WORKSPACE_COMMANDS[key] for key in WORKSPACE_FILES]
        for items in (top, rows):
            names = [row['id'] for row in items]
            index = names.index(ids[0])
            assert names[index:index + 2] == ids and all(names.count(key) == 1 for key in ids)
        assert [r['command'] for r in rows if r['id'] in ids and r['enabled']] == list(WORKSPACE_FILES)
        op = bpy.ops.workspace.axismeld_workspace_file
        export = dict(origin=ui._token(ctx, state), action='EXPORT', target=name, filepath=str(path))
        assert op('EXEC_DEFAULT', **export) == {'FINISHED'}
        raw = path.read_bytes()
        assert op('EXEC_DEFAULT', **export) == {'CANCELLED'} and path.read_bytes() == raw
        doc = json.loads(raw)
        assert set(doc) == {'format', 'version', 'layout', 'name'} and doc['name'] == name
        assert 'name' not in doc['layout'] and doc['layout']['main'] == data['main']
        assert doc['layout']['windows'] == data['windows'] and doc['layout']['settings'] == data['settings']
        config.remove(state, name)
        ws._write(state)
        assert op('EXEC_DEFAULT', **export) == {'CANCELLED'}, 'stale profile'
        request = dict(origin=ui._token(ctx, state), action='IMPORT', filepath=str(path))
        assert op('EXEC_DEFAULT', **request) == {'FINISHED'}
    yield from api['wait'](6)
    assert config.load(ws._root()) == old, 'import before confirmation'
    yield from api['tap']('RET', count=8)
    with api['view']():
        assert _layout() == start
        saved = config.load(ws._root())
        assert saved == ws._read() == dict(old, profiles={**old['profiles'], name: doc['layout']})
        assert ui.available(ctx, 'workspace.export_workspace_file')[0]
        token = ui._token(ctx, ws._read())
        _, layout, digest = exchange.read(path, **ui._rules())
        confirm = dict(origin=token, filepath=str(path), expected=digest, source_name=name,
                       windows=len(layout['windows']))
        add = bpy.ops.workspace.axismeld_workspace_import_confirm
        assert add('EXEC_DEFAULT', name=name.lower(), **confirm) == {'CANCELLED'}
        stale = root / ('Changed' + exchange.SUFFIX)
        stale.write_bytes(raw + b' ')
        confirm['filepath'] = str(stale)
        assert add('EXEC_DEFAULT', name='Changed', **confirm) == {'CANCELLED'}
        invalid = root / ('Invalid' + exchange.SUFFIX)
        doc['layout']['main']['areas'][0]['spaces'][0]['filepath'] = 'not a layout field'
        invalid.write_text(json.dumps(doc), encoding='utf-8')
        assert op('EXEC_DEFAULT', origin=token, action='IMPORT', filepath=str(invalid)) == {'CANCELLED'}
        assert config.load(ws._root()) == saved and _layout() == start
        ws._apply(ctx, 'DELETE', name, '')
        assert config.load(ws._root()) == old and _layout() == start


def _cancel(api):
    _root(api)
    ctx = bpy.context
    with api['view']():
        initial, state = _layout(), deepcopy(dict(ws._read()))
        assert len(ctx.window_manager.windows) == 1
        assert api['dispatch']('workspace.import_workspace_files') == {'FINISHED'}
        assert len(ctx.window_manager.windows) == 1, 'opened file browser in release handler'
    for _ in range(75):
        children = [w for w in ctx.window_manager.windows if w != api['win']]
        if children:
            break
        yield
    child, = children
    yield from api['wait'](10)
    area = next(a for a in child.screen.areas if a.type == 'FILE_BROWSER')
    op = area.spaces.active.active_operator
    assert op.bl_idname == 'WORKSPACE_OT_axismeld_workspace_file' and op.properties.action == 'IMPORT'
    region = next(r for r in area.regions if r.type == 'WINDOW')
    child.event_simulate(type='ESC', value='PRESS', x=region.x + region.width // 2,
                         y=region.y + region.height // 2)
    yield from api['wait'](15)
    with api['view']():
        assert initial == _layout() and state == ws._read() == config.load(ws._root())


def cases():
    return [('workspace-exchange', _exchange), ('workspace-cancel', _cancel)]
