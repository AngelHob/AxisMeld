# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the two-row viewport and the native local-view bit in a disposable scene."""
import json
import os
from pathlib import Path
import sys
import traceback

import argparse
import subprocess


def main():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    width, height = os.environ.get('AXISMELD_TEST_WINDOW_SIZE', '1920x1017').split('x')
    startup = None
    if os.name == 'nt':
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
    result = subprocess.run(
        [str(args.blender.resolve()), '--offline-mode', '--disable-autoexec', '--factory-startup',
         '--window-border', '--window-geometry', '20', '20', width, height,
         '--enable-event-simulate', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())],
        env=env, startupinfo=startup, capture_output=True, timeout=180)
    log = result.stdout + result.stderr
    (root / 'run.log').write_bytes(log)
    sys.stdout.buffer.write(log)
    if result.returncode or b'AXISMELD_VIEWPORT_STRIP_PASS' not in log or b'Traceback' in log:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    main()
    raise SystemExit(0)


import bpy
from axismeld import hotbox_runtime
from bl_ui import space_axismeld_view as panel
from bl_ui import space_axismeld_shelf as shelf

ROOT = Path(os.environ['AXISMELD_TEST_ROOT'])
C = bpy.context


def wait(n=5):
    for _ in range(n):
        yield


def suite():
    win = C.window
    assert not bpy.data.filepath and shelf.path().is_relative_to(ROOT)
    C.preferences.use_preferences_save = False
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    C.preferences.view.show_splash = False
    cfg = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
               if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(cfg))
    yield from wait(9)
    assert bpy.ops.axismeld.maya_layout() == {'FINISHED'}
    yield from wait(18)
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    view = area.spaces.active
    initial = view.region_3d.view_matrix.copy()
    obj = C.active_object
    light = bpy.data.objects['Light']
    visible = {o.name: o.hide_get() for o in C.scene.objects}
    center = region.x + region.width // 2, region.y + region.height // 2

    def snap(name):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (name + '.png'))) == {'FINISHED'}

    def event(kind, value, point, ctrl=False, shift=False):
        win.event_simulate(type=kind, value=value, ctrl=ctrl, shift=shift, x=point[0], y=point[1])
        yield from wait(3)

    def click(dx, dy):
        point = (area.x + dx, area.y + area.height - dy)
        yield from event('MOUSEMOVE', 'NOTHING', point)
        yield from event('LEFTMOUSE', 'PRESS', point)
        yield from event('LEFTMOUSE', 'RELEASE', point)
        yield from wait()

    def toggle():
        yield from event('MOUSEMOVE', 'NOTHING', center)
        for key, value in [('LEFT_CTRL', 'PRESS'), ('ONE', 'PRESS'), ('ONE', 'RELEASE'), ('LEFT_CTRL', 'RELEASE')]:
            yield from event(key, value, center, key == 'ONE' or value == 'PRESS')
        yield from wait()

    def check(expected):
        assert (view.local_view is not None) == (expected is not None), expected
        if expected is not None:
            actual = {o.name for o in C.scene.objects if o.local_view_get(view)}
            assert actual == expected, (actual, expected)
        assert {o.name: o.hide_get() for o in C.scene.objects} == visible
        assert view.region_3d.view_matrix == initial
        with C.temp_override(window=win, area=area, region=region):
            snapshot = json.loads(hotbox_runtime.snapshot(C))
            def walk(nodes):
                for node in nodes:
                    yield node
                    yield from walk(node.get('children', ()))
            entry = next(node for node in walk(snapshot['menus']) if node.get('command') == 'display.isolate')
            assert entry['enabled'] and entry['checked'] == (expected is not None), entry
        print('ISOLATE', expected, flush=True)

    snap('viewport')
    check(None)
    yield from toggle()
    check({obj.name})
    snap('isolated')
    with C.temp_override(window=win, area=area, region=region):
        obj.select_set(False)
        light.select_set(True)
        assert bpy.ops.axismeld.isolate_members(action='ADD') == {'FINISHED'}
    yield from wait()
    check({obj.name, light.name})
    with C.temp_override(window=win, area=area, region=region):
        assert bpy.ops.axismeld.isolate_members(action='LOAD') == {'FINISHED'}
    yield from wait()
    check({light.name})
    with C.temp_override(window=win, area=area, region=region):
        assert bpy.ops.axismeld.isolate_members(action='REMOVE') == {'FINISHED'}
    yield from wait()
    check(set())
    yield from click(262, 33)
    check(None)
    light.select_set(False)
    yield from toggle()
    check(set())
    yield from toggle()
    check(None)
    obj.select_set(True)
    yield from click(262, 33)
    check({obj.name})
    yield from toggle()
    check(None)
    with C.temp_override(window=win, area=area, region=region):
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    yield from wait()
    yield from toggle()
    check({obj.name})
    snap('edit-isolated')
    # The compact header must dispatch the original mesh operator including modifiers.
    # A property checkbox would lose both the vertex/edge/face icons and Ctrl expansion.
    for dx, modifier, expected in ((341, 'shift', (True, True, False)),
                                   (359, '', (False, False, True)),
                                   (322, 'ctrl', (True, False, False))):
        pos = (area.x + dx, area.y + area.height - 33)
        mods = {modifier: True} if modifier else {}
        yield from event('MOUSEMOVE', 'NOTHING', pos)
        if modifier:
            yield from event('LEFT_' + modifier.upper(), 'PRESS', pos, **mods)
        yield from event('LEFTMOUSE', 'PRESS', pos, **mods)
        yield from event('LEFTMOUSE', 'RELEASE', pos, **mods)
        if modifier:
            yield from event('LEFT_' + modifier.upper(), 'RELEASE', pos)
        yield from wait()
        actual = tuple(C.tool_settings.mesh_select_mode)
        print('MESH_CLICK', dx, actual, [(op.bl_idname, op.properties.use_extend, op.properties.use_expand)
                                        for op in C.window_manager.operators if op.bl_idname == 'MESH_OT_select_mode'], flush=True)
        assert actual == expected, (dx, actual, expected)
        last = C.window_manager.operators[-1]
        assert last.bl_idname == 'MESH_OT_select_mode', last.bl_idname
        assert last.properties.use_expand == (modifier == 'ctrl')
        assert last.properties.use_extend == (modifier == 'shift')
    print('MESH_NATIVE_MODIFIERS_PASS', flush=True)
    yield from toggle()
    check(None)
    with C.temp_override(window=win, area=area, region=region):
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    yield from wait()
    for dx, menu in ((42, 'view'), (80, 'shading'), (116, 'lighting'), (152, 'show'),
                     (192, 'renderer'), (232, 'panels')):
        yield from click(dx, 11)
        snap(menu)
        yield from event('ESC', 'PRESS', center)
        yield from event('ESC', 'RELEASE', center)
    for name in ('full-native', 'compact'):
        with C.temp_override(window=win, area=area, region=region):
            assert bpy.ops.axismeld.view_header() == {'FINISHED'}
            assert panel.compact(C) == (name == 'compact')
        yield from wait()
        snap(name)
    with C.temp_override(window=win, area=area, region=region):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
    yield from wait(10)
    views = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    assert len(views) == 2
    center = (area.x + 45, area.y + 45)
    yield from toggle()
    assert view.local_view and all(not a.spaces.active.local_view for a in views if a != area)
    snap('per-view')
    yield from toggle()
    assert all(not a.spaces.active.local_view for a in views)
    print('AXISMELD_VIEWPORT_STRIP_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.65)
