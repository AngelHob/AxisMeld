# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Serial window test for viewport filter presets shared across independent startup scenes."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import traceback


def launch():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    command = [str(args.blender.resolve(strict=True)), '--offline-mode', '--disable-autoexec',
               '--enable-event-simulate', '--window-geometry', '20', '20', '1620', '960',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    for stage in ('save', 'reuse'):
        env = isolated_environment(output)
        env['AXISMELD_PRESET_STAGE'] = stage
        log = output / (stage + '.log')
        if os.name == 'nt':
            from axismeld_monitor_runner import run_private
            result = run_private(command, env, log, timeout=120)
            code = result['returncode']
            print(stage, result, flush=True)
        else:
            with log.open('wb') as out:
                code = subprocess.run(command, env=env, stdout=out, stderr=subprocess.STDOUT, timeout=120).returncode
        content = log.read_bytes()
        if code or b'Traceback' in content or ('PRESETS_PASS ' + stage).encode() not in content:
            sys.stdout.buffer.write(content[-3500:])
            raise SystemExit('Failed ' + stage)
        path = output / 'user/config/axismeld/viewport_presets.json'
        if stage == 'save':
            first = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            assert hashlib.sha256(path.with_suffix('.json.bak').read_bytes()).hexdigest() == first
    print('AXISMELD_VIEWPORT_PRESETS_PASS', flush=True)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import adapter, hotbox_runtime, viewport_presets as presets, view_isolation as isolation
from bl_ui import space_axismeld_view as ui


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
STAGE = os.environ['AXISMELD_PRESET_STAGE']
FILE = ROOT / 'user/config/axismeld/viewport_presets.json'
assert __debug__ and not bpy.app.background
assert ui._preset_file().resolve() == FILE
C.preferences.use_preferences_save = False


def settle(n=7):
    for _ in range(n):
        yield


def override(window, area):
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=window, area=area, region=region)


def profiles():
    return presets.load(FILE, presets.snapshot(C.space_data))


def run(action, name, *, revision=None, cancelled=False):
    if revision is None:
        revision = profiles()[1]
    result = bpy.ops.view3d.axismeld_viewport_preset(action=action, name=name, revision=revision)
    expected = {'CANCELLED'} if cancelled else {'FINISHED'}
    assert result == expected, (action, name, result)


def show(window, area, shot, action=None):
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2, region.y + region.height // 2
    window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from settle()
    with override(window, area):
        if action:
            command = 'display.preset_' + action.lower()
            assert adapter.available(C, command)[0]
            result = hotbox_runtime.dispatch(C, command)
            assert result == {'RUNNING_MODAL'}, (command, result)
        else:
            result = bpy.ops.wm.call_menu(name='VIEW3D_MT_axismeld_show')
            assert result in ({'FINISHED'}, {'INTERFACE'})
    yield from settle()
    with C.temp_override(window=window):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (shot + '.png'))) == {'FINISHED'}
    for value in ('PRESS', 'RELEASE'):
        window.event_simulate(type='ESC', value=value, x=x, y=y)
        yield from settle(3)


def guard():
    view = C.space_data
    locks = tuple(getattr(view, key) for key in view.bl_rna.properties.keys() if key.startswith('show_object_select_'))
    assert len(locks) == 16
    members = frozenset(o.session_uid for o in isolation.current(C))
    objects = tuple((o.session_uid, o.select_get(), o.hide_get(), o.hide_viewport, o.hide_render)
                    for o in C.view_layer.objects)
    return (locks, members, objects, view.show_gizmo, view.overlay.show_overlays, view.overlay.show_floor,
            view.region_3d.view_matrix.copy(), C.active_object.session_uid)


def suite():
    yield from settle(12)
    assert not bpy.data.filepath
    print('PRESETS_BUILD', STAGE, bpy.app.binary_path, bpy.app.build_hash, flush=True)
    win = next(w for w in C.window_manager.windows if not w.parent)
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    if STAGE == 'reuse':
        with override(win, area):
            view = C.space_data
            assert not presets.current(view)
            data, revision = profiles()
            assert list(data) == ['造型', 'Lighting']
            assert all(presets.snapshot(view).values())
            run('APPLY', '造型')
            assert presets.snapshot(view) == data['造型']
            run('DELETE', '造型')
            assert not presets.current(view)
            assert list(profiles()[0]) == ['Lighting']
            assert presets.snapshot(view) == data['造型']
            run('APPLY', 'Lighting', revision=revision, cancelled=True)
            assert presets.snapshot(view) == data['造型']
        return

    assert STAGE == 'save'
    with override(win, area):
        assert not FILE.exists() and profiles()[0] == {} and not FILE.exists()
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
    yield from settle(12)
    left, right = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)
    view, peer = left.spaces.active, right.spaces.active
    defaults = presets.snapshot(view)
    assert len(defaults) == 16 and all(defaults.values())
    with override(win, left):
        for key in ('display.preset_save', 'display.preset_reset', 'display.preset_delete'):
            assert not adapter.available(C, key)[0]
            assert hotbox_runtime.dispatch(C, key) == {'CANCELLED'}
        assert not FILE.exists() and not FILE.with_suffix('.json.lock').exists()
        view.show_object_select_camera = False
        view.show_gizmo = False
        assert bpy.ops.view3d.localview(frame_selected=False, allow_empty=True) == {'FINISHED'}
        original = guard()
        assert bpy.ops.view3d.axismeld_viewport_filter(action='CAMERA') == {'FINISHED'}
        assert bpy.ops.view3d.axismeld_viewport_filter(action='LIGHT') == {'FINISHED'}
        modeling = presets.snapshot(view)
        assert adapter.available(C, 'display.preset_save')[0]
        assert not FILE.exists() and not FILE.with_suffix('.json.lock').exists()
        run('SAVE', '造型')
        previous = profiles()[1]
        run('SAVE', 'Another name', cancelled=True)
        assert bpy.ops.view3d.axismeld_viewport_filter(action='NONE') == {'FINISHED'}
        assert bpy.ops.view3d.axismeld_viewport_filter(action='LIGHT') == {'FINISHED'}
        lighting = presets.snapshot(view)
        run('SAVE', 'Lighting')
        assert not lighting['mesh'] and lighting['light']
        run('DELETE', '造型', revision=previous, cancelled=True)
        assert profiles()[0] == {'造型': modeling, 'Lighting': lighting}
        assert presets.snapshot(peer) == defaults
        run('APPLY', '造型')
        assert presets.snapshot(view) == modeling
        assert not adapter.available(C, 'display.preset_save')[0]
        assert not adapter.available(C, 'display.preset_reset')[0]
        assert adapter.available(C, 'display.preset_delete')[0]
        run('DELETE', 'Lighting', cancelled=True)
        assert profiles()[0] == {'造型': modeling, 'Lighting': lighting}
        assert bpy.ops.view3d.axismeld_viewport_filter(action='ALL') == {'FINISHED'}
        run('RESET', '造型')
        assert presets.snapshot(view) == modeling
        assert guard() == original
    with override(win, right):
        run('APPLY', 'Lighting')
        assert presets.current(peer) == 'Lighting' and presets.current(view) == '造型'
        assert presets.snapshot(view) == modeling
        assert presets.snapshot(peer) == lighting
    with override(win, left):
        assert bpy.ops.view3d.axismeld_viewport_filter(action='LIGHT') == {'FINISHED'}
    before = FILE.read_bytes()
    for language in ('en_US', 'zh_HANS'):
        C.preferences.view.language = language
        C.preferences.view.use_translate_interface = True
        yield from settle()
        yield from show(win, left, 'show-' + language)
    yield from show(win, left, 'save-preset', 'SAVE')
    yield from show(win, left, 'delete-preset', 'DELETE')
    assert FILE.read_bytes() == before
    with override(win, left):
        assert adapter.available(C, 'display.preset_reset')[0]
        assert hotbox_runtime.dispatch(C, 'display.preset_reset') == {'FINISHED'}
        assert not adapter.available(C, 'display.preset_reset')[0]
        assert FILE.read_bytes() == before
        assert guard() == original and presets.snapshot(view) == modeling
        assert presets.snapshot(peer) == lighting
        print('HOTBOX_PRESET_ACTIONS_PASS', flush=True)
        assert bpy.ops.view3d.localview(frame_selected=False) == {'FINISHED'}


steps = suite()


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        print('PRESETS_PASS', STAGE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6)
