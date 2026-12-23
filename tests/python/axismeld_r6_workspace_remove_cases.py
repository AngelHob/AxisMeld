# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 driver. Only create and remove a disposable personal layout in its private config."""
from copy import deepcopy
import json

import bpy
from axismeld import hotbox_runtime, workspace_config as config
from axismeld.workflows.workspaces import REMOVE_CURRENT, WORKSPACE_COMMANDS, WORKSPACE_MENU
from bl_ui import space_axismeld_workspaces as ws


def _row(ctx):
    menus = json.loads(hotbox_runtime.snapshot(ctx))['menus']
    windows = next(m for g in menus for m in g['children'] if m['id'] == 'common.windows')
    rows = next(m for m in windows['children'] if m['id'] == WORKSPACE_MENU)['children']
    row, = [r for r in rows if r['id'] == WORKSPACE_COMMANDS[REMOVE_CURRENT]]
    assert row['command'] == REMOVE_CURRENT
    return row


def _layout(ctx):
    return (ctx.workspace.session_uid, ctx.screen.session_uid, ctx.scene.session_uid,
            tuple(w.as_pointer() for w in ctx.window_manager.windows),
            tuple(w.session_uid for w in bpy.data.workspaces), bpy.data.filepath)


def _remove(api):
    ctx = bpy.context
    root = api['root'].resolve()
    folder = ws._root()
    assert folder.resolve() == root / 'user' / 'config' / 'axismeld'
    name = 'R6 临时布局'
    with api['view']():
        state = ws._read()
        old = deepcopy(state['profiles'])
        assert name not in old and not ws._current(ctx.workspace)
        assert not _row(ctx)['enabled']
        identity = _layout(ctx)
        ws._apply(ctx, 'SAVE', '', name)
        row = _row(ctx)
        assert row['enabled'] and name not in json.dumps(row, ensure_ascii=False)
        stale = ws._bound_record(ctx, disk=True)
        assert stale and stale[1] == name
        # A new record with identical content and name is not the captured object.
        config.put(state, name, state['profiles'][name], replace=True)
        assert not _row(ctx)['enabled'] and not ws._forget_current(ctx, stale)
        ws._apply(ctx, 'UPDATE', name, '')
        assert _row(ctx)['enabled']
        revision = config.load(folder).revision
        assert bpy.ops.workspace.axismeld_forget_current_layout('EXEC_DEFAULT', False) == {'CANCELLED'}

    # Observe the deferred dialog preflight without replacing confirmation or file writes.
    checks = []
    original = ws._bound_record

    def observed(context, *, disk=False):
        record = original(context, disk=disk)
        if disk and record:
            checks.append(record[1])
        return record

    ws._bound_record = observed
    try:
        assert api['dispatch'](REMOVE_CURRENT) == {'FINISHED'}
        yield from api['wait'](10)
        assert checks == [name], checks
        yield from api['tap']('ESC', count=8)
    finally:
        ws._bound_record = original

    with api['view']():
        assert config.load(folder).revision == revision and _layout(ctx) == identity
        source = ws._bound_record(ctx, disk=True)
        assert source and not ws._forget_current(ctx, stale)
        session = deepcopy(state['session'])
        # Exercise the same post-confirmation transaction without guessing button coordinates.
        assert ws._forget_current(ctx, source)
        saved = config.load(folder)
        assert saved['profiles'] == old and saved['session'] == session and not saved['last']
        assert not _row(ctx)['enabled'] and not ws._forget_current(ctx, source)
        assert not ws._current(ctx.workspace) and _layout(ctx) == identity


def cases():
    return [('workspace_remove', _remove)]
