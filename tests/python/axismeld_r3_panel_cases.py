# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Selection, tool panel and Windows menu cases on a private desktop."""

import bpy

from axismeld import menubar_actions, modeling_adapter


def _soft(api):
    ctx = bpy.context
    for kind in ('CURVE', 'LATTICE'):
        with api['view']():
            if kind == 'CURVE':
                bpy.ops.curve.primitive_bezier_curve_add(enter_editmode=True)
            else:
                bpy.ops.object.add(type='LATTICE', enter_editmode=True)
            assert ctx.mode == 'EDIT_' + kind
            old = ctx.tool_settings.use_proportional_edit
            other = ctx.tool_settings.use_proportional_edit_objects
        for target in (not old, old):
            yield from api['tap']('B')
            assert ctx.tool_settings.use_proportional_edit == target, (kind, target)
            assert ctx.tool_settings.use_proportional_edit_objects == other
            assert ctx.mode == 'EDIT_' + kind
        with api['view']():
            bpy.ops.object.mode_set(mode='OBJECT')


def _settings(api):
    ctx = bpy.context
    with api['view']():
        bpy.ops.curve.primitive_bezier_curve_add(enter_editmode=True)
        obj = ctx.active_object
        view = ctx.space_data
    yield from api['wait'](5)
    for tool in ('pen', 'draw'):
        command = 'curve.' + tool + '.options'
        with api['view']():
            from axismeld import curve_create_options, property_navigation
            current = ctx.workspace.tools.from_space_view3d_mode(ctx.mode, create=False)
            api['log'](command, ctx.mode, getattr(current, 'idname', None),
                       'view', curve_create_options._view(ctx), 'region_data', bool(ctx.region_data),
                       'body', modeling_adapter.available(ctx, 'curve.' + tool),
                       'panel', property_navigation.menu_panel(ctx, 'TOOL', hotbox=True))
            ok, why = modeling_adapter.available(ctx, command)
            assert ok, (command, why)
            result = modeling_adapter.run(ctx, command)
            assert 'FINISHED' in result, (command, result)
        yield from api['wait'](9)
        with api['view']():
            active = ctx.workspace.tools.from_space_view3d_mode(ctx.mode, create=False)
            assert active.idname == 'builtin.' + tool, active.idname
            assert view.show_region_ui
            assert len(obj.data.splines) == 1
    api['grab']('draw-settings')
    yield from api['tap']('Q')
    with api['view']():
        bpy.ops.object.mode_set(mode='OBJECT')


def _close(api, window):
    assert window != api['win']
    area = max(window.screen.areas, key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=window, area=area, region=region):
        assert bpy.ops.wm.window_close() == {'FINISHED'}
    yield from api['wait'](7)


def _editors(api):
    ctx = bpy.context
    win = api['win']
    for command, kind, sub in (('window.drivers', 'GRAPH_EDITOR', 'DRIVERS'),
                               ('window.render_layers', 'PROPERTIES', 'VIEW_LAYER')):
        windows = set(ctx.window_manager.windows)
        with api['view']():
            assert menubar_actions.available(ctx, command)[0], command
            assert api['dispatch'](command) == {'FINISHED'}, command
        yield from api['wait'](12)
        added = set(ctx.window_manager.windows) - windows
        assert len(added) <= 1 and (added or kind == 'PROPERTIES')
        owner = next(iter(added)) if added else win
        assert owner.scene == win.scene and owner.view_layer == win.view_layer
        spaces = [area.spaces.active for area in owner.screen.areas if area.type == kind]
        assert any((s.mode if kind == 'GRAPH_EDITOR' else s.context) == sub for s in spaces), command
        api['log'](command, sub, 'new_window', bool(added))
        if added:
            yield from _close(api, owner)
            assert set(ctx.window_manager.windows) == windows


def _home(api):
    ctx = bpy.context
    win = api['win']
    original = (win.scene, win.workspace, win.screen)
    with api['view']():
        assert menubar_actions.available(ctx, 'window.home')[0]
        result = api['dispatch']('window.home')
        assert result.intersection({'FINISHED', 'INTERFACE'}), result
    yield from api['wait'](8)
    api['grab']('home')
    yield from api['tap']('ESC')
    assert (win.scene, win.workspace, win.screen) == original
    assert not win.modal_operators


def _channels(api):
    ctx = bpy.context
    from axismeld import window_channel_control as channel
    with api['view']():
        bpy.ops.mesh.primitive_cube_add()
        second = ctx.active_object
        bpy.ops.mesh.primitive_cube_add()
        first = ctx.active_object
        second.select_set(True)
        first.lock_location[1] = True
        assert channel.available(ctx)[0]
        initial = channel._capture(ctx)
        assert len(initial.fields) == 9
        # Dispatch schedules the dialog once the hotbox relinquishes the window.
        assert api['dispatch'](channel.KEY) == {'FINISHED'}
    yield from api['wait'](8)
    api['grab']('channel')
    yield from api['tap']('ESC')
    with api['view']():
        assert channel._capture(ctx) == initial
        first.lock_location[1] = False
        assert channel._capture(ctx) != initial
        flags = (True, False, True, False, True, False, False, True, True)
        assert channel._write(first, initial.fields, flags)
        assert tuple(first.lock_location) + tuple(first.lock_rotation) + tuple(first.lock_scale) == flags
        assert not any(tuple(second.lock_location) + tuple(second.lock_rotation) + tuple(second.lock_scale))
        assert channel._write(first, initial.fields, initial.locks)
        assert channel._capture(ctx) == initial
        first.rotation_mode = 'QUATERNION'
        first.lock_rotations_4d = False
        quat = channel._capture(ctx)
        assert len(quat.fields) == 10 and not quat.rotation_editable
        first.lock_rotations_4d = True
        assert channel._capture(ctx).rotation_editable


def _popup_choices(api):
    from axismeld import context_metadata
    ctx = bpy.context
    with api['view']():
        bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0))
        first = ctx.active_object
        first.data.attributes.new('R3 Temperature', 'FLOAT', 'POINT')
        first.data.attributes.new('R3 Region', 'INT', 'FACE')
        assert context_metadata.run(ctx, context_metadata.VALUES) == {'RUNNING_MODAL'}
    yield from api['wait'](7)
    api['grab']('attributes')
    yield from api['tap']('ESC')
    with api['view']():
        assert ctx.active_object == first
        bpy.ops.mesh.primitive_cube_add(location=(3, 0, 0))
        second = ctx.active_object
        first.select_set(True)
        keep = second.session_uid
        old_count = len(ctx.scene.objects)
        assert bpy.ops.mesh.axismeld_combine_options('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
    yield from api['wait'](7)
    api['grab']('combine')
    yield from api['tap']('RET')
    with api['view']():
        obj = ctx.active_object
        assert obj.session_uid == keep and obj.location.x == 3
        assert len(ctx.scene.objects) == old_count - 1 and len(obj.data.vertices) == 16
        assert {'R3 Temperature', 'R3 Region'} <= set(obj.data.attributes.keys())


def _lock_undo(api):
    ctx = bpy.context
    with api['view']():
        bpy.ops.mesh.primitive_cube_add()
        other = ctx.active_object
        bpy.ops.mesh.primitive_cube_add()
        target = ctx.active_object
        other.select_set(True)
        target.lock_location[1] = True
        first, second = target.name, other.name
        bpy.ops.ed.undo_push(message='Before channel locks')
        assert api['dispatch']('window.channel_control') == {'FINISHED'}
    yield from api['wait'](9)
    x, y = api['mid']()
    # First Translate checkbox in the unscaled 1920 x 1017 popup.
    point = x - 125, y + 225
    yield from api['tap']('LEFTMOUSE', point)
    assert tuple(target.lock_location) == (False, True, False), 'locks changed before confirmation'
    yield from api['tap']('RET', point, count=7)
    assert tuple(target.lock_location) == (True, True, False), tuple(target.lock_location)
    assert not any(other.lock_location)
    with api['view']():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from api['wait'](6)
    assert tuple(bpy.data.objects[first].lock_location) == (False, True, False)
    assert not any(bpy.data.objects[second].lock_location)


def cases():
    return [('lock-undo', _lock_undo), ('soft', _soft), ('curve-settings', _settings), ('editors', _editors),
            ('home', _home), ('channels', _channels), ('popup-choices', _popup_choices)]
