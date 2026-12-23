# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""L02: a focused numeric field must not commit to a changed selection or tool."""

import json

import bpy
from axismeld import quick_transform, workspace_config
from bl_ui import space_axismeld_quick as quick, space_axismeld_workspaces as profiles


def _transforms(win):
    return {name: tuple(tuple(getattr(win.scene.objects[name], key))
                        for key in ('location', 'rotation_euler', 'scale'))
            for name in ('Cube', 'Light')}


def _select(win, name):
    layer = win.view_layer
    obj = layer.objects[name]
    for item in layer.objects:
        if item.select_get(view_layer=layer) != (item == obj):
            item.select_set(item == obj, view_layer=layer)
    layer.objects.active = obj
    layer.update()


def _draft(api, change_tool):
    ctx, win = bpy.context, api['win']
    wait, put, log = api['wait'], api['put'], api['log']
    label = 'draft_tool' if change_tool else 'draft_target'
    profile = 'RC Numeric Draft'
    mode = int(change_tool)  # Relative scale in the tool case, absolute position in the other.
    target = 'Cube' if change_tool else 'Light'
    # R3 factory English status line. The input group now follows the snap and render controls.
    scale = ctx.preferences.system.ui_scale
    point = (round(808 * scale), win.height - round(40 * scale))
    assert win.width / scale > 1300 and profiles._root().resolve().is_relative_to(api['root'])

    def key(code, char=''):
        put(code, 'PRESS', point, **({'unicode': char} if char else {}))
        yield from wait(2)
        put(code, 'RELEASE', point)
        yield from wait(3)

    def fields():
        return tuple(getattr(ctx.window_manager, 'axismeld_quick_' + axis) for axis in 'xyz')

    def check(who, values):
        with api['view']():
            assert ctx.mode == 'OBJECT' and ctx.active_object.name == who
            assert ctx.selected_objects == [ctx.active_object]
            assert _transforms(win) == values, (_transforms(win), values)

    def set_mode(index):
        with api['view']():
            assert bpy.ops.view3d.axismeld_quick_mode(index=index) == {'FINISHED'}
        yield from wait(8)
        with api['view']():
            assert quick._index(ctx) == index and quick._state(ctx) and not any(fields())

    def profile_action(action):
        with api['view']():
            kwargs = {'name': profile} if action == 'SAVE' else {'target': profile}
            assert bpy.ops.workspace.axismeld_workspace_profile('EXEC_DEFAULT', False, action=action, **kwargs) == {'FINISHED'}
        yield from wait(20)
        assert not profiles._pending

    with api['view']():
        assert ctx.mode == 'OBJECT' and ctx.active_object.name == 'Cube'
        assert ctx.selected_objects == [ctx.active_object]
        original_mode = quick._index(ctx)
        original_tool = win.workspace.tools.from_space_view3d_mode('OBJECT').idname
        assert bpy.ops.wm.tool_set_by_id(name='builtin.move') == {'FINISHED'}
    if not change_tool:
        assert api['dispatch']('panel.four_panes') == {'FINISHED'}
    yield from wait(12)
    yield from set_mode(mode)
    baseline = _transforms(win)
    with api['view']():
        assert quick_transform.tool(ctx) == 'MOVE'
        assert bpy.ops.ed.undo_push(message='RC numeric draft') == {'FINISHED'}
    api['grab'](label + '-fields')
    yield from api['tap']('LEFTMOUSE', point)
    yield from key('SEVEN', '7')
    yield from key('TAB')
    with api['view']():
        old = quick._state(ctx)
        log('RC_DRAFT_TAB', label, point, fields(), old)
        assert fields() == ('7', '', '') and old
    yield from key('EIGHT', '8')
    check('Cube', baseline)
    if change_tool:
        # Save while X is already in the draft. RESET below must read the snapshot,
        # whereas OPEN could merely activate an existing live workspace.
        assert profile not in profiles._read()['profiles']
        yield from profile_action('SAVE')
        settings = workspace_config.load(profiles._root())['profiles'][profile]['settings']
        assert settings['axismeld_quick_mode'] == 1
        assert not any('axismeld_quick_' + key in settings for key in ('x', 'y', 'z', 'text'))
        with api['view']():
            assert fields()[0] == '7' and quick._state(ctx).token == old.token
            assert bpy.ops.wm.tool_set_by_id(name='builtin.scale') == {'FINISHED'}
    else:
        area, _ = api['loc']()
        panes = [r for r in area.regions if r.type == 'WINDOW']
        origin = json.loads(old.identity[0])[-1]
        assert len(panes) == 4 and origin in {r.as_pointer() for r in panes}
        peer = next(r for r in panes if r.as_pointer() != origin)
        other = (peer.x + peer.width // 2, peer.y + peer.height // 2)
        put('MOUSEMOVE', 'NOTHING', other)
        yield from wait(3)
        # Change selection from another pane without a click that would blur Y first.
        with ctx.temp_override(window=win, area=area, region=peer):
            assert ctx.region.as_pointer() != origin
            _select(win, target)
            log('RC_DRAFT_PEER', origin, peer.as_pointer(), other)
    for area in win.screen.areas:
        area.tag_redraw()
    yield from wait(10)
    check(target, baseline)
    yield from key('RET')
    yield from wait(7)
    check(target, baseline)
    with api['view']():
        fresh = quick._state(ctx)
        log('RC_DRAFT_REBOUND', label, fields(), fresh)
        assert fresh and fresh.token != old.token and not any(fields())
        assert quick_transform.tool(ctx) == ('SCALE' if change_tool else 'MOVE')
        assert bpy.ops.ed.undo_push(message='RC fresh numeric target') == {'FINISHED'}

    # Commit only Y. A leaked X would change the new object's location or the original scale.
    yield from api['tap']('LEFTMOUSE', point)
    yield from key('TAB')
    yield from key('THREE', '3')
    yield from key('RET')
    yield from wait(8)
    expected = baseline.copy()
    values = list(expected[target])
    channel = 2 if change_tool else 0
    x, y, z = values[channel]
    values[channel] = (x, y * 3 if change_tool else 3, z)
    expected[target] = tuple(values)
    assert expected != baseline
    check(target, expected)
    with api['view']():
        assert not any(fields())
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(10)
    check(target, baseline)
    log('RC_DRAFT_UNDO', label, expected, baseline)
    if change_tool:
        yield from set_mode(0)
        yield from profile_action('RESET')
        with api['view']():
            assert profiles._current(win.workspace) == profile
            assert quick._index(ctx) == 1 and quick._state(ctx) and not any(fields())
            log('RC_DRAFT_PROFILE', profile, quick._index(ctx), fields())
        yield from profile_action('DELETE')
    else:
        _select(win, 'Cube')
        assert api['dispatch']('panel.single_pane') == {'FINISHED'}
        yield from wait(10)
    with api['view']():
        assert bpy.ops.wm.tool_set_by_id(name=original_tool) == {'FINISHED'}
    yield from set_mode(original_mode)
    check('Cube', baseline)


def _target(api):
    yield from _draft(api, False)


def _tool(api):
    yield from _draft(api, True)


def cases():
    return [('draft_target', _target), ('draft_tool', _tool)]
