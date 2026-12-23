# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Animation and Render Settings on installed builds. UI checks use a private Windows desktop."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--background-only', action='store_true')
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    app = str(args.blender.resolve(strict=True))
    script = str(Path(__file__).resolve())
    log = root / 'animation-render.log'
    env = isolated_environment(root)
    flags = ['--python-exit-code', '1', '--python', script]
    cmd = [app, '--offline-mode', '--disable-autoexec']
    if args.background_only:
        with log.open('xb') as stream:
            job = subprocess.run([*cmd, '--factory-startup', '--background', '--threads', '2', *flags],
                                 env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=90)
        status = {'returncode': job.returncode}
        expected = b'ANIMATION_RENDER_BACKGROUND_PASS'
    else:
        from axismeld_monitor_runner import run_private
        status = run_private([*cmd, '--enable-event-simulate', '--window-geometry',
                              '80', '80', '1680', '980', *flags], env, log)
        expected = b'ANIMATION_RENDER_WINDOW_PASS'
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    print(status)
    if status['returncode'] or status.get('foreground') or expected not in data or b'Traceback' in data:
        raise SystemExit(1)


def installed():
    import bpy
    from axismeld import menubar_native, menubar_actions
    from bl_ui import space_axismeld_menubar as ui
    assert not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.utils.user_resource('CONFIG')).resolve() == Path(os.environ['BLENDER_USER_CONFIG'])
    rows = [n for n in ui._NODES.values() if n.get('native_key', '').startswith('animation.')]
    assert len(rows) == len(menubar_native._ANIMATION) == 13
    assert {n['native_key'] for n in rows} == set(menubar_native._ANIMATION)
    assert sum(n.get('action_key') == 'properties.render' for n in ui._NODES.values()) == 3
    for n in rows:
        name, args = menubar_native._ANIMATION[n['native_key']]
        op = getattr(getattr(bpy.ops, name.split('.')[0]), name.split('.')[1])
        assert args.keys() <= set(op.get_rna_type().properties.keys())
    if bpy.app.background:
        assert not menubar_actions.available(bpy.context, 'properties.render')[0]
        assert menubar_actions.run(bpy.context, 'properties.render') == {'CANCELLED'}
        area = next(a for a in bpy.context.window.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        for _ in component_keys(lambda: bpy.context.temp_override(area=area, region=region)):
            pass
        print('ANIMATION_RENDER_BACKGROUND_PASS')
        return
    assert os.environ['AXISMELD_TEST_DESKTOP']
    bpy.context.preferences.use_preferences_save = False
    bpy.context.preferences.view.show_splash = False
    steps = suite()

    def tick():
        try:
            return next(steps)
        except StopIteration:
            print('ANIMATION_RENDER_WINDOW_PASS', flush=True)
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except BaseException:
            traceback.print_exc()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)
    bpy.app.timers.register(tick, first_interval=.6)


def component_keys(view, event=None, execute=None):
    """Compare the entire action after each operation, including all earlier frames."""
    import bpy
    from axismeld import menubar_native
    from bpy_extras import anim_utils

    ctx = bpy.context
    scene = ctx.scene
    saved = scene.frame_current, scene.keying_sets.active, ctx.preferences.edit.use_keyframe_insert_needed
    ctx.preferences.edit.use_keyframe_insert_needed = False
    components = {'W': ('set_key_translate', 'Location'), 'E': ('set_key_rotate', 'Rotation'),
                  'R': ('set_key_scale', 'Scaling')}
    for pose in (False, True):
        with view():
            assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
            if pose:
                assert bpy.ops.object.armature_add(enter_editmode=False) == {'FINISHED'}
                obj = ctx.active_object
                assert bpy.ops.object.mode_set(mode='POSE') == {'FINISHED'}
                obj.data.bones.active = obj.data.bones[0]
                bone = obj.pose.bones[0]
                bone.select = True
                assert bone.rotation_mode == 'QUATERNION'
                prefix = bone.path_from_id() + '.'
            else:
                assert bpy.ops.object.empty_add() == {'FINISHED'}
                obj = ctx.active_object
                assert obj.rotation_mode == 'XYZ'
                prefix = ''
        if event:
            yield .2
        channels = {'Location': ('location', 3), 'Scaling': ('scale', 3),
                    'Rotation': ('rotation_quaternion', 4) if pose else ('rotation_euler', 3)}
        expected = {}
        action = None
        frame = 100
        for active in (None, *channels):
            scene.keying_sets.active = (next(ks for ks in scene.keying_sets_all if ks.bl_idname == active)
                                        if active else None)
            # Plain S always inserts LocRotScale. Shift+S follows the active set or preferences.
            cases = [('SHIFT', key) for key in components] + [('PLAIN', 'S'), ('SHIFT', 'S')]
            if execute:
                cases += [('MENU', key) for key in components]
            for route, key in cases:
                frame += 1
                scene.frame_set(frame)
                command, component = components.get(key, ('set_key', active if route == 'SHIFT' else None))
                if route == 'MENU':
                    execute(command)
                elif event:
                    event(key, shift=route == 'SHIFT')
                    yield .2
                else:
                    with view():
                        if route == 'PLAIN':
                            status = bpy.ops.anim.keyframe_insert_by_name(type='LocRotScale')
                        else:
                            op, args = menubar_native._ANIMATION['animation.' + command]
                            status = getattr(bpy.ops.anim, op.split('.')[1])(**args)
                        assert status == {'FINISHED'}, (route, key, active, status)
                label = (obj.mode, active, route, key, frame)
                assert obj.mode == ('POSE' if pose else 'OBJECT') and ctx.active_object == obj, label
                current = scene.keying_sets.active
                assert (current.bl_idname if current else None) == active, label
                data = obj.animation_data
                assert data and data.action and data.action_slot, label
                if action is None:
                    action = data.action
                assert data.action == action, label
                for name, (path, count) in channels.items():
                    if component is None or component == name:
                        for index in range(count):
                            expected.setdefault((prefix + path, index), []).append(frame)
                bag = anim_utils.action_get_channelbag_for_slot(action, data.action_slot)
                actual = {(c.data_path, c.array_index): [p.co.x for p in c.keyframe_points] for c in bag.fcurves}
                assert len(bag.fcurves) == len(expected) and actual == expected, (label, actual, expected)
        print('PASS component keys', obj.mode, 'commands', frame - 100, 'curves', len(expected), flush=True)
        if pose:
            with view():
                assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    frame, scene.keying_sets.active, ctx.preferences.edit.use_keyframe_insert_needed = saved
    scene.frame_set(frame)


def suite():
    import bpy
    from axismeld import menubar_native, menubar_runtime
    from bl_ui import space_axismeld_menubar as ui
    from bpy_extras import anim_utils

    ctx = bpy.context
    wm = ctx.window_manager
    win, = wm.windows
    scene = win.scene
    assert wm.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    top = {}

    def header(_self, context):
        if context.window == win:
            top['area'] = context.area
            top['region'] = context.region

    bpy.types.TOPBAR_HT_upper_bar.append(header)
    with ctx.temp_override(window=win):
        assert bpy.ops.workspace.axismeld_workspace_profile(
            'EXEC_DEFAULT', False, action='PRESET', target='ANIMATION') == {'FINISHED'}
    yield .7
    bpy.types.TOPBAR_HT_upper_bar.remove(header)
    assert top['area'].type == 'TOPBAR'
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2, region.y + region.height // 2

    def view():
        return ctx.temp_override(window=win, area=area, region=region)

    def event(key, *, shift=False):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        if shift:
            win.event_simulate(type='LEFT_SHIFT', value='PRESS', shift=True, x=x, y=y)
        win.event_simulate(type=key, value='PRESS', shift=shift, x=x, y=y)
        win.event_simulate(type=key, value='RELEASE', shift=shift, x=x, y=y)
        if shift:
            win.event_simulate(type='LEFT_SHIFT', value='RELEASE', shift=False, x=x, y=y)

    def execute(key):
        name, values = menubar_native._ANIMATION['animation.' + key]
        op = getattr(getattr(bpy.ops, name.split('.')[0]), name.split('.')[1])
        with ctx.temp_override(window=win, **top):
            assert op('INVOKE_DEFAULT', True, **values) == {'FINISHED'}, key

    labels = {'Set Key': '设置关键帧', 'Play': '播放', 'Backward': '向后', 'Stop': '停止',
              'Set Key on Translate': '设置平移关键帧', 'Set Key on Rotate': '设置旋转关键帧',
              'Set Key on Scale': '设置缩放关键帧',
              'Next Key': '下一关键帧', 'Prev Key': '上一关键帧', 'Next Frame': '下一帧',
              'Prev Frame': '上一帧', 'Play Range Start': '播放范围开头', 'Play Range End': '播放范围末尾',
              'Render Settings': '渲染设置', 'Render Settings...': '渲染设置...'}
    addon = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    item = addon.keymap_items.new('screen.frame_offset', 'F13', 'PRESS')
    item.properties.delta = 3
    wm.keyconfigs.update()
    scene.frame_set(10)
    event('F13')
    yield .2
    assert scene.frame_current == 13
    # Draw the live popups with both interface languages. Keep custom key
    # bindings in effect throughout menu drawing and later operator execution.
    for lang in ('en_US', 'zh_HANS'):
        ctx.preferences.view.language = lang
        ctx.preferences.view.use_translate_interface = True
        yield .25
        rows = [n for n in ui._NODES.values() if n.get('native_key', '').startswith('animation.')
                or n.get('action_key') == 'properties.render']
        for n in rows:
            text = n['label']
            expected = text if lang == 'en_US' else labels[text]
            actual = ui.iface(text, ui._caption_context(n))
            assert actual == expected, (lang, text, actual, expected)
        for key in ('menubar.animation.key', 'menubar.animation.playback', 'menubar.rendering.render'):
            with ctx.temp_override(window=win, **top):
                assert bpy.ops.wm.call_menu(name=ui._MENU_NAMES[key]) in ({'INTERFACE'}, {'FINISHED'})
            yield .25
            event('ESC')
            yield .15
        print('PASS language and popup drawing', lang, flush=True)

    def keys():
        active = ctx.view_layer.objects.active
        data = active.animation_data
        if not data or not data.action:
            return []
        bag = anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot)
        return sorted({p.co.x for curve in bag.fcurves for p in curve.keyframe_points})

    scene.frame_set(20)
    with view():
        assert bpy.ops.ed.undo_push(message='Before Set Key') == {'FINISHED'}
    execute('set_key')
    assert keys() == [20]
    with view():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield .2
    assert not keys()
    with view():
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield .2
    scene = win.scene
    assert keys() == [20]
    scene.frame_set(55)
    ctx.view_layer.objects.active.location.x += 1
    execute('set_key')
    assert keys() == [20, 55]
    for key, frame in [('prev_key', 20), ('next_key', 55), ('prev_frame', 54), ('next_frame', 55)]:
        execute(key)
        assert scene.frame_current == frame, (key, scene.frame_current)
    scene.frame_start = 3
    scene.frame_end = 180
    scene.use_preview_range = True
    scene.frame_preview_start = 13
    scene.frame_preview_end = 90
    for preview, start, end in ((True, 13, 90), (False, 3, 180)):
        scene.use_preview_range = preview
        execute('start')
        assert scene.frame_current == start
        execute('end')
        assert scene.frame_current == end
    for key, direction in [('play', 1), ('reverse', -1)]:
        scene.frame_set(75)
        started = time.monotonic()
        execute(key)
        assert win.screen.is_animation_playing, (key, 'did not start', scene.frame_current)
        yield .24
        print('PLAYBACK', key, 'at first sample', scene.frame_current, win.screen.is_animation_playing,
              round(time.monotonic() - started, 3), flush=True)
        # WM playback ticks and Python timers can be serviced in different
        # iterations on a busy desktop. Only wait while still on the start frame.
        while win.screen.is_animation_playing and scene.frame_current == 75 and time.monotonic() - started < 3:
            yield .03
        assert win.screen.is_animation_playing and (scene.frame_current - 75) * direction > 0, (
            key, scene.frame_current, win.screen.is_animation_playing, time.monotonic() - started)
        current = scene.frame_current
        print('PLAYBACK', key, 'before stop', current, round(time.monotonic() - started, 3), flush=True)
        execute('stop')
        yield .12
        assert not win.screen.is_animation_playing and scene.frame_current == current, (
            key, current, scene.frame_current, win.screen.is_animation_playing)
    scene.frame_set(20)
    event('F13')
    yield .2
    assert scene.frame_current == 23 and item.active and item.properties.delta == 3
    print('PASS key insertion, undo, playback and custom shortcut', flush=True)
    yield from component_keys(view, event, execute)

    def settings():
        with ctx.temp_override(window=win, **top):
            token = menubar_runtime.source_token(ctx)
            assert menubar_runtime.available(ctx, 'action', 'properties.render', token)[0]
            assert bpy.ops.wm.axismeld_menubar_execute(
                'EXEC_DEFAULT', False, kind='action', key='properties.render', token=token) == {'FINISHED'}

    with view():
        assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
    ctx.view_layer.objects.active = None
    original = (scene.render.engine, scene.render.filepath, scene.frame_current, win.workspace.session_uid)
    assert len(wm.windows) == 1
    settings()
    yield .5
    child, = (w for w in wm.windows if w != win)
    props = child.screen.areas[0].spaces.active
    assert child.parent == win and props.context == 'RENDER'
    props.context = 'OUTPUT'
    settings()
    yield .3
    assert len(wm.windows) == 2 and props.context == 'RENDER'
    props.search_filter = 'Saved search'
    settings()
    yield .4
    assert len(wm.windows) == 3 and props.search_filter == 'Saved search'
    opened, = (w for w in wm.windows if w != win and w != child)
    assert opened.screen.areas[0].spaces.active.context == 'RENDER'
    with ctx.temp_override(window=opened):
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield .3
    props.search_filter = ''
    props.pin_id = scene
    props.use_pin_id = True
    settings()
    yield .4
    assert len(wm.windows) == 3 and props.use_pin_id and props.pin_id == scene
    for w in list(wm.windows):
        if w != win:
            with ctx.temp_override(window=w):
                assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield .4
    assert len(wm.windows) == 1
    # Render Settings also works from a native editor when no viewport is present.
    area.type = 'PROPERTIES'
    yield .4
    settings()
    yield .3
    assert len(wm.windows) == 1 and area.spaces.active.context == 'RENDER'
    assert not ctx.selected_objects and ctx.view_layer.objects.active is None
    assert original == (scene.render.engine, scene.render.filepath, scene.frame_current, win.workspace.session_uid)
    assert not bpy.app.is_job_running('RENDER')
    print('PASS existing, new, pinned and filtered Render Properties', flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    if 'bpy' in sys.modules:
        installed()
    else:
        launch()
