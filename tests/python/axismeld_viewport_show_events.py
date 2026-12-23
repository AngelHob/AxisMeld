# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the panel menu, hotbox commands and native isolation in two viewports."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


def main():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    width, height = os.environ.get('AXISMELD_TEST_WINDOW_SIZE', '1920x1000').split('x')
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
    if result.returncode or b'AXISMELD_VIEWPORT_SHOW_PASS' not in log or b'Traceback' in log:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    main()
    raise SystemExit(0)


import bpy
from axismeld import hotbox_runtime, modeling_adapter

ROOT = Path(os.environ['AXISMELD_TEST_ROOT'])
C = bpy.context


def wait(n=5):
    for _ in range(n):
        yield


def entries():
    def walk(nodes):
        for node in nodes:
            yield node
            yield from walk(node.get('children', ()))

    return {row['label']: row for row in walk(json.loads(hotbox_runtime.snapshot(C))['menus'])
            if row.get('command', '').startswith(('display.viewport_', 'display.isolate'))}


def run(label):
    row = entries()[label]
    assert row['enabled'], row
    assert modeling_adapter.run(C, row['command']) == {'FINISHED'}, row


def suite():
    win = C.window
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT) and not bpy.data.filepath
    C.preferences.use_preferences_save = False
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    C.preferences.view.show_splash = False
    cfg = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
               if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(cfg))
    yield from wait(9)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(12)
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(window=win, area=area, region=region):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
    yield from wait(10)
    area, other = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)
    view, peer = area.spaces.active, other.spaces.active
    region = next(r for r in area.regions if r.type == 'WINDOW')
    cube, light = bpy.data.objects['Cube'], bpy.data.objects['Light']
    objects = tuple(C.view_layer.objects)
    hide = [(o.hide_get(), o.hide_viewport, o.hide_render) for o in objects]
    view.show_object_select_camera = False
    camera = view.region_3d.view_matrix.copy()

    def context():
        return C.temp_override(window=win, area=area, region=region)

    def members():
        return {o.name for o in objects if o.local_view_get(view)}

    def selection():
        return {o.name for o in objects if o.select_get()}

    def show_menu(name, shot):
        x, y = region.x + region.width // 2, region.y + region.height // 2
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from wait()
        with context():
            assert bpy.ops.wm.call_menu(name='VIEW3D_MT_axismeld_' + name) in ({'FINISHED'}, {'INTERFACE'})
        yield from wait(7)
        bpy.ops.screen.screenshot(filepath=str(ROOT / (shot + '.png')))
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type='ESC', value=value, x=x, y=y)
            yield from wait()

    with context():
        run('View Selected')
        assert members() == {'Cube'} and peer.local_view is None
        run('Remove Selected Objects')
        print('REMOVE_LAST', view.local_view is not None, selection(), flush=True)
        assert view.local_view is not None and not members() and selection() == {'Cube'}
        assert bpy.ops.view3d.axismeld_isolate_members(action='ADD') == {'FINISHED'}
        cube.select_set(False)
        light.select_set(True)
        run('Add Selected Objects')
        assert members() == {'Cube', 'Light'} and selection() == {'Light'}
        run('Load Selected Objects')
        assert members() == {'Light'}
        light.select_set(False)
        assert not any(entries()[name]['enabled'] for name in
                       ('Load Selected Objects', 'Add Selected Objects', 'Remove Selected Objects'))
        light.select_set(True)
    yield from show_menu('isolate', 'isolate')
    yield from show_menu('show', 'show')
    yield from show_menu('viewport', 'viewport')
    with context():
        types = [key for key in view.bl_rna.properties.keys() if key.startswith('show_object_viewport_')]
        assert len(types) == 16, types
        utilities = view.show_gizmo, view.overlay.show_floor, view.overlay.show_text, view.overlay.show_outline_selected
        assert entries()['All']['checked']
        run('None')
        assert entries()['None']['checked'] and not any(getattr(view, key) for key in types)
        assert all(getattr(peer, key) for key in types)
        assert utilities == (view.show_gizmo, view.overlay.show_floor, view.overlay.show_text,
                             view.overlay.show_outline_selected)
        assert selection() == {'Light'} and members() == {'Light'} and not view.show_object_select_camera
        for label, prop in (('Polygons', 'mesh'), ('Cameras', 'camera'), ('Lights', 'light')):
            run(label)
            assert entries()[label]['checked'] and getattr(view, 'show_object_viewport_' + prop)
        assert not entries()['All']['checked'] and not entries()['None']['checked']
        assert bpy.ops.view3d.axismeld_viewport_filter(action='ALL') == {'FINISHED'}
        assert all(getattr(view, key) for key in types) and entries()['All']['checked']
        for label in ('Selection Highlighting', 'Manipulators', 'Grid'):
            before = entries()[label]['checked']
            run(label)
            assert entries()[label]['checked'] != before
            run(label)
            assert entries()[label]['checked'] == before
        assert not view.show_object_select_camera and peer.show_object_select_camera
        assert peer.local_view is None and view.region_3d.view_matrix == camera
        assert hide == [(o.hide_get(), o.hide_viewport, o.hide_render) for o in objects]
        assert selection() == {'Light'} and members() == {'Light'}
        assert modeling_adapter.run(C, 'display.isolate_remove') == {'FINISHED'}
        assert view.local_view is None and not selection()
        assert not entries()['Add Selected Objects']['enabled']
        cube.select_set(True)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert not entries()['Remove Selected Objects']['enabled']
        run('Cameras')
        assert not view.show_object_viewport_camera and peer.show_object_viewport_camera
        run('All')
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        C.preferences.view.smooth_view = 0
        assert bpy.ops.view3d.view_axis(type='TOP') == {'FINISHED'}
    yield from wait(8)
    with context():
        assert view.region_3d.is_orthographic_side_view
        before = view.overlay.show_ortho_grid, view.overlay.show_floor
        run('Grid')
        assert (view.overlay.show_ortho_grid, view.overlay.show_floor) == (not before[0], before[1])
    print('AXISMELD_VIEWPORT_SHOW_PASS', flush=True)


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
