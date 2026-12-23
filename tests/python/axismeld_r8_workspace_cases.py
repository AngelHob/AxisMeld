# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run alone in a fresh private R3 window with the factory Maya keymap."""
import bpy
from bl_ui import space_axismeld_workspaces as ws
from bl_ui import space_axismeld_workspace_options as links


def _menu_link(api):
    ctx, win = bpy.context, api['win']
    target = 'MODELING'
    op = bpy.ops.workspace.axismeld_workspace_menu_link

    def state():
        return (win.workspace.session_uid, win.screen.session_uid,
                ctx.window_manager.axismeld_viewport_menus, ctx.window_manager.axismeld_shelf,
                tuple(w.session_uid for w in bpy.data.workspaces))

    def choose(key):
        assert api['dispatch']('workspace.' + key) == {'FINISHED'}
        yield from api['wait'](22)
        assert not ws._pending
        with api['view']():
            assert ws._checked_preset(ctx) == ('GENERAL' if key == 'general' else target)

    with api['view']():
        assert ws._checked_preset(ctx) == 'GENERAL' and not links.linked(win, target)
        initial = state()
        args = dict(target=target, source=links._stamp(ctx, target), menu_set='RENDERING')
        assert op('INVOKE_DEFAULT', **args) == {'RUNNING_MODAL'}
    yield from api['wait'](5)
    yield from api['tap']('ESC')
    with api['view']():
        assert state() == initial and not links.linked(win, target)
        assert op('INVOKE_DEFAULT', **args) == {'RUNNING_MODAL'}
    yield from api['wait'](5)
    yield from api['tap']('RET')
    with api['view']():
        assert state() == initial and links.linked(win, target) == 'RENDERING'
        assert op('EXEC_DEFAULT', **args) == {'CANCELLED'}, 'superseded link'
    yield from choose('modeling_standard')
    assert state()[2] == 'RENDERING'
    yield from api['tap']('F4')
    assert state()[2] == 'ANIMATION'
    yield from choose('modeling_standard')
    assert state()[2] == 'ANIMATION', 'same workspace must preserve manual F-key'
    yield from choose('general')
    yield from choose('modeling_standard')
    assert state()[2] == 'RENDERING'
    with api['view']():
        assert op('EXEC_DEFAULT', target=target, source=links._stamp(ctx, target),
                  menu_set='NONE') == {'FINISHED'}
        assert not links.linked(win, target)
    yield from api['tap']('F3')
    assert state()[2] == 'RIGGING'
    yield from choose('general')
    yield from choose('modeling_standard')
    assert state()[2] == 'RIGGING', 'normal workspace recall after unlink'
    yield from choose('general')
    assert state()[:4] == initial[:4]


def cases():
    return [('workspace_menu_link', _menu_link)]
