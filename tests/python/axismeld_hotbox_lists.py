# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Drive Space, actual list rows, then the first native menu item in an isolated window."""
import argparse
import hashlib
import json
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
    env = isolated_environment(output)
    command = [str(args.blender.resolve(strict=True)), '--offline-mode', '--disable-autoexec',
               '--enable-event-simulate', '--window-geometry', '20', '20', '1620', '960',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = output / 'events.log'
    if os.name == 'nt':
        from axismeld_monitor_runner import run_private
        result = run_private(command, env, log, timeout=120)
    else:
        with log.open('wb') as stream:
            code = subprocess.run(command, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=120).returncode
        result = dict(returncode=code, samples=None, foreground=None)
    content = log.read_bytes()
    with args.blender.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    result['cases'] = [line for line in log.read_text('utf8', errors='replace').splitlines()
                       if line.startswith('LIST_PASS ')]
    result['passed'] = (not result['returncode'] and b'Traceback' not in content and
                        (os.name != 'nt' or (result['foreground'] == 0 and result['samples'] > 0)) and
                        b'AXISMELD_HOTBOX_LISTS_PASS' in content and len(result['cases']) == 12)
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        sys.stdout.buffer.write(content[-3500:])
        raise SystemExit('Window check failed')
    print('AXISMELD_HOTBOX_LISTS_PASS')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy
import blf
from axismeld import hotbox_runtime as runtime, viewport_presets as presets, view_isolation as isolation
from bl_ui import space_axismeld_view as ui

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_geometry_fixture import primary_titles, native_fixture_surface, native_page

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.background and ui._preset_file().resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False


def settle(count=6):
    for _ in range(count):
        yield


def suite():
    win = C.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))
    yield from settle(12)
    center = (region.x + region.width // 2, region.y + region.height // 2)
    position = list(center)
    scale = C.preferences.system.ui_scale
    view = area.spaces.active
    cube = bpy.data.objects['Cube']
    label = '视窗_A7'
    observed = []
    dispatch = runtime.dispatch

    def track(context, command, **kwargs):
        result = dispatch(context, command, **kwargs)
        observed.append((command, result))
        return result

    runtime.dispatch = track

    def override():
        return C.temp_override(window=win, area=area, region=region)

    def event(kind, value='PRESS'):
        win.event_simulate(type=kind, value=value, x=position[0], y=position[1])

    def move(rect):
        x, y, w, h = rect
        position[:] = [int(x + w / 2), int(y + h / 2)]
        event('MOUSEMOVE', 'NOTHING')
        yield from settle()

    def send(command, title, *groups, cancel=False):
        yield from move((*center, 0, 0))
        with override():
            snapshot = runtime.snapshot(C)
        assert label not in snapshot
        menus = json.loads(snapshot)['menus']
        pane = next(node for node in menus if node['id'] == 'pane')
        parent = next(node for node in pane['children'] if node['label'] == title)
        blf.size(0, C.preferences.ui_styles[0].widget.points * scale)
        anchor = primary_titles(menus, center, scale, lambda t: blf.dimensions(0, t)[0] / scale + 20)[title]
        native_fixture_surface((0, 0, win.width, win.height))
        start = len(observed)
        event('SPACE')
        yield from settle(8)
        yield from move(anchor)
        event('LEFTMOUSE')
        yield from settle()
        for target in (*groups, 'panel.' + command):
            children = parent['children']
            widths = {}
            state = any(item.get('indicator') for item in children)
            for item in children:
                extra = 0 if item['kind'] == 'separator' else 20 + 20 * state
                if item['kind'] != 'menu' and item['children']:
                    extra += 24
                text = item['label']
                widths[text] = max(widths.get(text, 0), blf.dimensions(0, text)[0] / scale + extra)
            page = native_page(anchor, [item['label'] for item in children], widths.__getitem__,
                               (region.x, region.y, region.width, region.height), scale,
                               submenu_indices=[i for i, item in enumerate(children) if item['kind'] == 'menu'])
            index = next(i for i, item in enumerate(children) if item['id'] == target)
            parent, anchor = children[index], page['items'][index]
            assert parent['enabled'], parent
            yield from move(anchor)
            yield from settle(15)
        event('LEFTMOUSE', 'RELEASE')
        yield from settle()
        event('SPACE', 'RELEASE')
        yield from settle()
        with override():
            shot = ROOT / (command + ('-cancel' if cancel else '') + '.png')
            assert bpy.ops.screen.screenshot(filepath=str(shot)) == {'FINISHED'}
        assert observed[start:] == [(command, {'FINISHED'})], observed
        key = 'ESC' if cancel else 'ONE'
        event(key)
        event(key, 'RELEASE')
        yield from settle(10)
        assert command not in runtime.recent.items()

    def popup(command, suffix, key='ESC'):
        # Exercise the same live dispatch and native numeric keys independently of translated geometry.
        yield from move((*center, 0, 0))
        with override():
            assert runtime.dispatch(C, command) == {'FINISHED'}
        yield from settle()
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / f'{command}-{suffix}.png')) == {'FINISHED'}
        event(key)
        event(key, 'RELEASE')
        yield from settle(10)
        assert command not in runtime.recent.items()

    commands = ('view.bookmark_list', 'display.preset_list', 'display.isolation_list')
    initial = (view.region_3d.view_distance, presets.snapshot(view))
    for command in commands:
        yield from popup(command, 'empty')
        assert initial == (view.region_3d.view_distance, presets.snapshot(view))
        assert not view.local_view and not ui._preset_file().exists()
        assert not isolation.bookmarks(C.scene) and not getattr(C.scene, ui.views.BOOKMARKS)
        print('LIST_PASS empty', command, flush=True)

    with override():
        view.region_3d.view_distance = 12
        assert bpy.ops.view3d.axismeld_view_bookmark(action='CREATE', name=label) == {'FINISHED'}
        view.region_3d.view_distance = 5
        flags = presets.snapshot(view)
        revision = presets.load(ui._preset_file(), flags)[1]
        flags['light'] = False
        presets.edit(ui._preset_file(), flags, label, revision)
        assert view.show_object_viewport_light
    yield from send('view.bookmark_list', 'View', 'maya.pane.view.bookmarks', cancel=True)
    assert view.region_3d.view_distance == 5
    print('LIST_PASS space cancel view', flush=True)
    yield from send('view.bookmark_list', 'View', 'maya.pane.view.bookmarks')
    assert view.region_3d.view_distance == 12
    print('LIST_PASS space view', flush=True)
    yield from popup('display.preset_list', 'cancel')
    assert view.show_object_viewport_light and not presets.current(view)
    print('LIST_PASS cancel preset', flush=True)
    yield from send('display.preset_list', 'Show')
    assert presets.snapshot(view) == flags and presets.current(view) == label
    print('LIST_PASS space preset', flush=True)
    with override():
        assert bpy.ops.view3d.localview(frame_selected=False) == {'FINISHED'}
        assert set(isolation.current(C)) == {cube}
        assert bpy.ops.view3d.axismeld_isolation_bookmark(action='CREATE', name=label) == {'FINISHED'}
        cube.local_view_set(view, False)
        assert not isolation.current(C)
    yield from popup('display.isolation_list', 'cancel')
    with override():
        assert not isolation.current(C) and cube.select_get()
    print('LIST_PASS cancel isolation', flush=True)
    group = 'maya.pane.show.isolate_select'
    yield from send('display.isolation_list', 'Show', group, group + '.bookmarks')
    with override():
        assert set(isolation.current(C)) == {cube} and cube.select_get() and not win.modal_operators
    print('LIST_PASS space isolation', flush=True)
    second = '视窗_B8'
    with override():
        view.region_3d.view_distance = 19
        assert bpy.ops.view3d.axismeld_view_bookmark(action='CREATE', name=second) == {'FINISHED'}
        view.region_3d.view_distance = 6
        alternative = dict(flags, camera=False, light=True)
        presets.edit(ui._preset_file(), alternative, second, presets.load(ui._preset_file(), flags)[1])
        isolation.edit(bpy.data, C.scene, 'CREATE', name=second, members=(bpy.data.objects['Light'],))
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    yield from settle(12)
    with override():
        snapshot = runtime.snapshot(C)
        assert label not in snapshot and second not in snapshot
        assert all(text in snapshot for text in ('载入独立显示书签…', '应用视口预设…', '编辑书签…'))
    yield from popup('view.bookmark_list', 'zh', 'TWO')
    assert view.region_3d.view_distance == 19
    print('LIST_PASS zh second view', flush=True)
    yield from popup('display.preset_list', 'zh', 'TWO')
    assert presets.snapshot(view) == alternative and presets.current(view) == second
    print('LIST_PASS zh second preset', flush=True)
    yield from popup('display.isolation_list', 'zh', 'TWO')
    with override():
        # Isolate Select is a multi-check list. The second check joins the first group.
        assert set(isolation.current(C)) == {cube, bpy.data.objects['Light']} and cube.select_get()
        assert len(isolation.checked(C)) == 2
    yield from popup('display.isolation_list', 'zh-remove', 'TWO')
    with override():
        assert set(isolation.current(C)) == {cube} and cube.select_get()
        assert len(isolation.checked(C)) == 1
    print('LIST_PASS zh second isolation', flush=True)
    print('AXISMELD_HOTBOX_LISTS_PASS', observed, flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1)
