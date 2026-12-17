# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Filter and frame transforms in a private Graph Editor window."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != 'win32':
        raise SystemExit('Windows and a private desktop are required')
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cmd = [str(binary), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-border', '--window-geometry', '70', '70', '1440', '900',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    env = isolated_environment(root)
    result = run_private(cmd, env, log, timeout=120)
    data = log.read_bytes()
    result['binarySha256'] = hashlib.sha256(binary.read_bytes()).hexdigest()
    result['cases'] = data.count(b'GRAPH_CASE ')
    result['passed'] = (not result['returncode'] and not result.get('foreground') and
                        b'AXISMELD_GRAPH_FLOW_PASS' in data and b'Traceback' not in data)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import graph_flow
from bpy_extras.anim_utils import action_get_channelbag_for_slot

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert not bpy.app.background and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.view.language = 'en_US'
C.preferences.edit.use_global_undo = True


def settle(n=6):
    for _ in range(n):
        yield


def suite():
    win = C.window
    assert win.workspace.get('axismeld_maya_layout')
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    obj = bpy.data.objects['Cube']
    C.view_layer.objects.active = obj
    obj.select_set(True)
    for key, prop in enumerate(graph_flow.AXES):
        for frame in (10, 40 + key * 150):
            obj.keyframe_insert(data_path=prop, frame=frame)
    data = obj.animation_data
    bag = action_get_channelbag_for_slot(data.action, data.action_slot)
    area.type = 'GRAPH_EDITOR'
    yield from settle(10)
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def override():
        return C.temp_override(window=win, area=area, region=region)

    def state():
        return [(fc.data_path, fc.array_index, fc.hide, fc.select, fc.lock, fc.mute,
                 [(tuple(k.co), tuple(k.handle_left), tuple(k.handle_right), k.select_control_point)
                  for k in fc.keyframe_points]) for fc in bag.fcurves]

    def run(prop, axis='', expected='FINISHED'):
        with override():
            result = bpy.ops.graph.axismeld_transform_filter(prop=prop, axis=axis)
            assert result == {expected}, (prop, axis, result)
            return {(fc.data_path, fc.array_index) for fc in C.visible_fcurves}

    def panel(label):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=region.x + region.width // 2,
                           y=region.y + region.height // 2)
        yield from settle(3)
        with override():
            assert bpy.ops.wm.call_panel(name='GRAPH_PT_filters', keep_open=True) == {'INTERFACE'}
        yield from settle()
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (label + '.png'))) == {'FINISHED'}
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type='ESC', value=value, x=region.x + region.width // 2,
                               y=region.y + region.height // 2)
        yield from settle()

    def width():
        v = region.view2d
        return v.region_to_view(region.width, 0)[0] - v.region_to_view(0, 0)[0]

    sheet = area.spaces.active.dopesheet
    sheet.show_only_selected = True
    bag.fcurves.find('location', index=0).lock = True
    bag.fcurves.find('location', index=1).hide = True
    bag.fcurves.find('location', index=2).select = False
    yield from settle()
    before = state()
    for language in ('en_US', 'zh_HANS'):
        C.preferences.view.language = language
        C.preferences.view.use_translate_interface = True
        yield from settle()
        sheet.filter_fcurve_name = 'None Existing'
        sheet.use_filter_invert = sheet.use_multi_word_filter = True
        original = graph_flow.search(sheet)
        assert run('location') == {('location', 0), ('location', 2)}
        assert run('location', 'X') == {('location', 0)}
        yield from settle()
        narrow = width()
        previous = graph_flow.search(sheet)
        assert run('location', 'Y', 'CANCELLED') == {('location', 0)}
        assert graph_flow.search(sheet) == previous
        print('GRAPH_CASE hidden-locked', language, flush=True)
        assert run('rotation_euler', 'Z') == {('rotation_euler', 2)}
        assert run('rotation_quaternion', 'W') == {('rotation_quaternion', 0)}
        assert run('scale') == {('scale', i) for i in range(3)}
        yield from settle()
        assert width() > narrow * 3, (width(), narrow)
        print('GRAPH_CASE frame-range', language, width(), narrow, flush=True)
        yield from panel(language)
        run('RESTORE')
        assert graph_flow.search(sheet) == original and sheet.show_only_selected
        assert state() == before
        print('GRAPH_CASE restore', language, flush=True)
    run('scale')
    tool_search = sheet.filter_fcurve_name
    sheet.filter_fcurve_name = 'Manual'
    run('RESTORE', expected='CANCELLED')
    assert sheet.filter_fcurve_name == 'Manual'
    # A previously observed mismatch must stay invalid even after a matching manual query.
    sheet.filter_fcurve_name = tool_search
    run('RESTORE', expected='CANCELLED')
    assert sheet.filter_fcurve_name == tool_search
    sheet.filter_fcurve_name = 'Manual'
    print('GRAPH_CASE manual-search', flush=True)
    C.preferences.view.language = 'en_US'
    yield from settle()
    other = next(a for a in win.screen.areas if a != area and a.type in {'OUTLINER', 'PROPERTIES', 'DOPESHEET_EDITOR'})
    other.type = 'GRAPH_EDITOR'
    yield from settle()
    other_region = next(r for r in other.regions if r.type == 'WINDOW')
    run('scale')
    with C.temp_override(window=win, area=other, region=other_region):
        second = C.space_data.dopesheet
        second.filter_fcurve_name = 'Independent'
        assert bpy.ops.graph.axismeld_transform_filter(prop='scale') == {'FINISHED'}
    run('RESTORE')
    assert sheet.filter_fcurve_name == 'Manual'
    with C.temp_override(window=win, area=other, region=other_region):
        assert bpy.ops.graph.axismeld_transform_filter(prop='RESTORE') == {'FINISHED'}
        assert second.filter_fcurve_name == 'Independent'
    print('GRAPH_CASE separate-editors', flush=True)
    obj['X Location'] = 4
    obj.keyframe_insert(data_path='["X Location"]', frame=1)
    yield from settle()
    run('location', 'X', 'CANCELLED')
    assert sheet.filter_fcurve_name == 'Manual'
    print('GRAPH_CASE ambiguous-name', flush=True)
    area.spaces.active.mode = 'DRIVERS'
    yield from settle()
    with override():
        assert not bpy.ops.graph.axismeld_transform_filter.poll()
    print('GRAPH_CASE drivers', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_GRAPH_FLOW_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.9)
