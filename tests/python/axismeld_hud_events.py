# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the installed HUD commands on a private Windows desktop with isolated preferences."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'hud.log'
    cmd = [str(args.blender.resolve(strict=True)), '--offline-mode', '--disable-autoexec',
           '--enable-event-simulate', '--window-geometry', '80', '80', '1680', '980',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    result = run_private(cmd, isolated_environment(root), log)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    print(result)
    if result['returncode'] or result.get('foreground') or b'HUD_WINDOW_PASS' not in data or b'Traceback' in data:
        raise SystemExit(1)


def checks():
    import bpy
    from axismeld import hotbox_runtime as hotbox, menubar_runtime as bar, viewport_hud as hud
    from axismeld.menubar_catalog import _walk
    from bl_ui import space_axismeld_menubar as ui

    ctx = bpy.context
    assert not bpy.app.online_access and not bpy.data.filepath and not bpy.app.background
    assert Path(bpy.utils.user_resource('CONFIG')).resolve() == Path(os.environ['BLENDER_USER_CONFIG'])
    assert ctx.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    assert len(hud.COMMANDS) == 10
    for key in hud.COMMANDS:
        node = ui._NODES['maya.common.display.heads_up_display.' + key.removeprefix('display.hud_')]
        assert node['kind'] == 'command' and node['command'] == key and node['indicator'] == 'checkbox'

    def view():
        win, = ctx.window_manager.windows
        area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        return ctx.temp_override(window=win, area=area, region=region)

    def execute(key):
        token = bar.source_token(ctx)
        assert bar.available(ctx, 'command', key, token)[0], (key, bar.available(ctx, 'command', key, token))
        result = bpy.ops.axismeld.menubar_execute('EXEC_DEFAULT', True, kind='command', key=key, token=token)
        assert result == {'FINISHED'}, (key, result)

    def read(key):
        token = bar.source_token(ctx)
        actual = bar.state(ctx, 'command', key, token)
        menus = json.loads(hotbox.snapshot(ctx))['menus']
        row = next(n for n in _walk(menus) if n.get('command') == key)
        assert row['enabled'] and (row['indicator'], row['checked']) == actual, (key, actual, row)
        return actual[1]

    with view():
        win = ctx.window
        prefs = ctx.preferences.view
        saved = (prefs.mini_axis_type, prefs.show_object_info, prefs.show_playback_fps)
        space = ctx.space_data
        space.show_gizmo = space.show_gizmo_navigate = True
        space.overlay.show_overlays = space.overlay.show_text = True
        space.use_local_camera = False
        prefs.show_object_info = True
        assert ctx.scene.camera
        key = 'display.hud_in_view_editors'
        if not any(r.type == 'HUD' for r in ctx.area.regions):
            assert not hud.available(ctx, key)[0] and hud.run(ctx, key) == {'CANCELLED'}
            print('PASS delayed region guard', flush=True)
        # Native operator registration is required to create a redo HUD. Python
        # suppresses it when the second positional argument is omitted.
        assert bpy.ops.mesh.primitive_cube_add('EXEC_DEFAULT', True) == {'FINISHED'}
    yield .3
    with view():
        print('REGIONS', [(r.type, r.alignment) for r in ctx.area.regions], flush=True)
        assert any(r.type == 'HUD' for r in ctx.area.regions)
        for key in hud.COMMANDS:
            if key == 'display.hud_camera_names':
                continue
            before = read(key)
            execute(key)
            after = read(key)
            assert after != before, (key, before, after)
            assert hotbox.dispatch(ctx, key) == {'FINISHED'}, key
            assert read(key) == before
            print('PASS menu and hotbox', key, before, after, flush=True)
        # Blender stores these as exclusive enum choices. Each can be turned off.
        prefs.mini_axis_type = 'GIZMO'
        execute('display.hud_view_axis')
        assert prefs.mini_axis_type == 'MINIMAL' and not read('display.hud_viewcube')
        execute('display.hud_view_axis')
        assert prefs.mini_axis_type == 'NONE'
        execute('display.hud_viewcube')
        assert prefs.mini_axis_type == 'GIZMO'
        execute('display.hud_viewcube')
        assert prefs.mini_axis_type == 'NONE'
        prefs.mini_axis_type, prefs.show_object_info, prefs.show_playback_fps = saved
        print('PASS MINIMAL and GIZMO can both be disabled', flush=True)
        key = 'display.hud_camera_names'
        before = read(key)
        assert bpy.ops.ed.undo_push(message='Before HUD camera name') == {'FINISHED'}
        execute(key)
        assert read(key) != before and ctx.scene.camera.data.show_name != before
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield .3
    with view():
        assert read(key) == before and ctx.scene.camera.data.show_name == before
        assert hotbox.dispatch(ctx, key) == {'FINISHED'}
        assert read(key) != before
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield .3
    with view():
        assert read(key) == before
        print('PASS camera name, menu and hotbox, undo once each', flush=True)
        # The C++ hotbox validates a real press at the head of the window event queue.
        win = ctx.window
        x, y = ctx.region.x + ctx.region.width // 2, ctx.region.y + ctx.region.height // 2
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield .15
    win.event_simulate(type='SPACE', value='PRESS', x=x, y=y)
    yield .55
    assert [op.bl_idname for op in win.modal_operators].count('VIEW3D_OT_axismeld_hotbox') == 1
    for key, value in (('ESC', 'PRESS'), ('ESC', 'RELEASE'), ('SPACE', 'RELEASE')):
        win.event_simulate(type=key, value=value, x=x, y=y)
    yield .3
    assert not win.modal_operators
    print('PASS native hotbox invocation', flush=True)


def installed():
    import bpy
    steps = checks()

    def tick():
        try:
            return next(steps)
        except StopIteration:
            print('HUD_WINDOW_PASS', flush=True)
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except BaseException:
            traceback.print_exc()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)
    bpy.app.timers.register(tick, first_interval=.8)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    if 'bpy' in sys.modules:
        installed()
    else:
        launch()
