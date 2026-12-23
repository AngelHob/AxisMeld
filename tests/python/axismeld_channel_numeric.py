# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise numeric input and undo through the Channel Box and the original Blender Item tab."""

import argparse
from copy import deepcopy
import hashlib
import json
import math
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
    parser.add_argument('--only', nargs='+', help='Run only the named case(s)')
    args = parser.parse_args()
    if args.only and len(set(args.only)) != len(args.only):
        parser.error('Duplicate cases')
    if sys.platform != 'win32':
        raise SystemExit('Windows and a private desktop are required')
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    command = [str(binary), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-border', '--window-geometry', '70', '70', '1440', '900',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    env = isolated_environment(root)
    env['AXISMELD_NUMERIC_ONLY'] = json.dumps(args.only or [])
    result = run_private(command, env, log, timeout=180)
    data = log.read_bytes()
    sample_path = root / 'samples.json'
    records = json.loads(sample_path.read_text(encoding='utf8')) if sample_path.exists() else []
    result['cases'] = len(records)
    result['undo'] = sum('undo' in case for case in records)
    result['redo'] = sum('redo' in case for case in records)
    result['failures'] = [case['case'] for case in records if not case['passed']]
    result['binarySha256'] = hashlib.sha256(binary.read_bytes()).hexdigest()
    result['passed'] = (bool(records) and not result['failures'] and not result['returncode'] and
                        (not args.only or sorted(case['case'] for case in records) == sorted(args.only)) and
                        not result['foreground'] and b'AXISMELD_CHANNEL_NUMERIC_PASS' in data and
                        b'Traceback' not in data)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from bpy_extras import anim_utils

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.view.language = 'en_US'
C.preferences.edit.use_global_undo = True

NAMES = ('Active', 'Other')
samples = []
failures = []
ONLY = set(json.loads(os.environ['AXISMELD_NUMERIC_ONLY']))


def settle(n=6):
    for _ in range(n):
        yield


def sidebar(window):
    if window.workspace.get('axismeld_maya_layout'):
        props = next((a for a in window.screen.areas if a.type == 'PROPERTIES' and
                      a.spaces.active.context == 'AXISMELD_CHANNEL'), None)
        if props:
            return props, next(r for r in props.regions if r.type == 'WINDOW')
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    return area, next(r for r in area.regions if r.type == 'UI')


def screenshot(window, label):
    area, ui = sidebar(window)
    path = ROOT / (label + '.png')
    with C.temp_override(window=window, area=area, region=ui):
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    assert path.stat().st_size > 0


def use_native_interface(window):
    # Follow the same opt-in route as a user switching to the Blender compatibility interface.
    with C.temp_override(window=window):
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield from settle(12)
    prefs, area = next((w, a) for w in C.window_manager.windows for a in w.screen.areas if a.type == 'PREFERENCES')
    with C.temp_override(window=prefs, area=area):
        assert bpy.ops.wm.axismeld_interface_mode(native=True) == {'FINISHED'}
    yield from settle(12)
    with C.temp_override(window=prefs, area=area):
        assert bpy.ops.wm.window_close() == {'FINISHED'}
    yield from settle(12)
    assert C.preferences.view.use_axismeld_blender_ui
    assert C.window_manager.keyconfigs.active.name == 'Blender'
    assert not window.workspace.get('axismeld_maya_layout')
    area, ui = sidebar(window)
    area.spaces.active.show_region_ui = True
    yield from settle(12)
    ui.active_panel_category = 'Item'
    yield from settle()


def reset_scene(*, locks=(), empty=False, driven=None, autokey=False, mixed=False, quaternion_4d=None):
    C.scene.tool_settings.use_keyframe_insert_auto = False
    for name in NAMES:
        bpy.data.objects[name].animation_data_clear()
    C.scene.frame_set(1)
    for ob in C.view_layer.objects:
        ob.select_set(not empty and ob.name in NAMES)
    C.view_layer.objects.active = bpy.data.objects['Active']
    for name, value in zip(NAMES, (1.0, 4.0)):
        ob = bpy.data.objects[name]
        ob.location = (value, 0.0, 0.0)
        ob.rotation_mode = 'QUATERNION' if quaternion_4d is not None or (mixed and name == 'Other') else 'XYZ'
        ob.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        ob.rotation_euler = (0.0, 0.0, 0.0)
        ob.scale = (1.0, 1.0, 1.0)
        ob.lock_location = (name in locks, False, False)
        ob.lock_rotation = (quaternion_4d is not None,) * 3
        ob.lock_rotation_w = False
        ob.lock_rotations_4d = name in (quaternion_4d or ())
    if autokey:
        for name in NAMES:
            assert bpy.data.objects[name].keyframe_insert(data_path='location', index=0, frame=1)
    # Existing Actions and drivers may coexist on the same axis. Keep the driving value
    # identical to the first key so any extra insertion is visible in the curve itself.
    if driven:
        fc = bpy.data.objects[driven].driver_add('location', 0)
        fc.driver.type = 'SCRIPTED'
        fc.driver.expression = '1.0' if driven == 'Active' else '4.0'
    if autokey:
        C.scene.frame_set(10)
        C.scene.tool_settings.use_keyframe_insert_auto = True
    C.view_layer.update()


def animation(ob):
    data = ob.animation_data
    curves = {}
    if data and data.action:
        bag = anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot)
        curves = {f'{fc.data_path}[{fc.array_index}]': [list(k.co) for k in fc.keyframe_points]
                  for fc in bag.fcurves}
    drivers = {f'{fc.data_path}[{fc.array_index}]': [fc.driver.expression, fc.is_valid]
               for fc in data.drivers} if data else {}
    return {'curves': curves, 'drivers': drivers}


def state():
    # Object references can change across undo. Always read the current Main.
    properties = ('location', 'rotation_euler', 'rotation_quaternion', 'scale',
                  'lock_location', 'lock_rotation', 'lock_scale')
    return {
        'active': C.view_layer.objects.active.name if C.view_layer.objects.active else None,
        'selected': sorted(o.name for o in C.selected_objects),
        'frame': C.scene.frame_current,
        'rotation_mode': {name: bpy.data.objects[name].rotation_mode for name in NAMES},
        'lock_rotations_4d': {name: bpy.data.objects[name].lock_rotations_4d for name in NAMES},
        'lock_rotation_w': {name: bpy.data.objects[name].lock_rotation_w for name in NAMES},
        'auto': C.scene.tool_settings.use_keyframe_insert_auto,
        'animation': {name: animation(bpy.data.objects[name]) for name in NAMES},
        'values': {name: {p: list(getattr(bpy.data.objects[name], p)) for p in properties} for name in NAMES},
    }


def create_fixture():
    a = bpy.data.objects['Cube']
    a.name = 'Active'
    b = a.copy()
    b.data = a.data.copy()
    b.name = 'Other'
    C.scene.collection.objects.link(b)
    reset_scene()


def point_for(ui, row):
    scale = C.preferences.system.ui_scale
    # The split Channel Box starts with a menu strip and the editable object name.
    if ui.type == 'WINDOW':
        x, y = .54, 98 + 20 * row
    else:
        x, y = (.39, 66) if ui.active_panel_category == 'Item' else (.545, 98 + 20 * row)
    return ui.x + round(ui.width * x), ui.y + ui.height - round(y * scale)


def send(window, point, kind, value='PRESS', **kwargs):
    window.event_simulate(type=kind, value=value, x=point[0], y=point[1], **kwargs)


def key(window, point, kind, char='', **mods):
    send(window, point, kind, **({'unicode': char} if char else {}), **mods)
    yield from settle(2)
    send(window, point, kind, 'RELEASE', **mods)
    yield from settle(2)


def operate(window, point, label, *, click_alt=False, content='7', finish='RET',
            reselect=False, drag=False, text_history=None):
    if click_alt:
        send(window, point, 'LEFT_ALT', alt=True)
        yield from settle(2)
    send(window, point, 'MOUSEMOVE', 'NOTHING', alt=click_alt)
    yield from settle(3)
    if drag:
        send(window, point, 'LEFTMOUSE', alt=click_alt)
        yield from settle(2)
        for dx in (10, 20, 40, 60):
            dest = (point[0] + dx, point[1])
            send(window, dest, 'MOUSEMOVE', 'NOTHING', alt=click_alt)
            yield from settle(3)
        send(window, dest, 'LEFTMOUSE', 'RELEASE', alt=click_alt)
        if click_alt:
            send(window, dest, 'LEFT_ALT', 'RELEASE')
        return
    yield from key(window, point, 'LEFTMOUSE', alt=click_alt)
    if reselect:
        # Simulated mouse presses do not synthesize GHOST double-clicks. Replace existing text.
        yield from key(window, point, 'LEFTMOUSE')
        yield from key(window, point, 'A', ctrl=True)
    if click_alt:
        send(window, point, 'LEFT_ALT', 'RELEASE')
        yield from settle(2)
    if content == 'browse':
        yield from key(window, point, 'LEFT_ARROW')
        yield from key(window, point, 'RIGHT_ARROW')
    else:
        for char in content:
            kind = {'7': 'SEVEN', '1': 'ONE', '-': 'MINUS', '/': 'SLASH', 'c': 'C', 'm': 'M'}[char]
            yield from key(window, point, kind, char)
    if text_history:
        yield from key(window, point, 'Z', ctrl=True)
        if text_history == 'redo':
            yield from key(window, point, 'Z', ctrl=True, shift=True)
    screenshot(window, label + '-editing')
    if finish == 'click-out':
        _, ui = sidebar(window)
        blank = ui.x + 50, ui.y + 50
        send(window, blank, 'MOUSEMOVE', 'NOTHING')
        yield from settle(2)
        yield from key(window, blank, 'LEFTMOUSE')
    elif finish == 'alt-return':
        send(window, point, 'LEFT_ALT', alt=True)
        yield from settle(2)
        yield from key(window, point, 'RET', alt=True)
        send(window, point, 'LEFT_ALT', 'RELEASE')
    else:
        yield from key(window, point, finish)


def run_case(window, label, expected, *, row=0, locks=(), autokey=False, driven=None, empty=False,
             native=False, mixed=False, quaternion_4d=None, redo=False, **operation):
    if ONLY and label not in ONLY:
        return
    reset_scene(locks=locks, autokey=autokey, driven=driven, empty=empty, mixed=mixed, quaternion_4d=quaternion_4d)
    yield from settle()
    assert bpy.ops.ed.undo_push(message='Channel fixture ' + label) == {'FINISHED'}
    before = state()
    assert before['active'] == 'Active' and before['selected'] == ([] if empty else list(NAMES))
    for name, value in zip(NAMES, (1.0, 4.0)):
        assert before['values'][name]['location'] == [value, 0.0, 0.0]
        if quaternion_4d is not None:
            assert row == 3 and before['rotation_mode'][name] == 'QUATERNION'
            assert before['values'][name]['rotation_quaternion'] == [1, 0, 0, 0]
            assert all(before['values'][name]['lock_rotation']) and not before['lock_rotation_w'][name]
            assert before['lock_rotations_4d'][name] == (name in quaternion_4d)
        if autokey:
            assert before['frame'] == 10 and before['auto']
            assert before['animation'][name]['curves'] == {'location[0]': [[1.0, value]]}
    if driven:
        expression = '1.0' if driven == 'Active' else '4.0'
        assert before['animation'][driven]['drivers'] == {'location[0]': [expression, True]}
    owner, ui = sidebar(window)
    if native:
        assert ui.type == 'UI' and ui.active_panel_category == 'Item'
    else:
        assert ui.type == 'WINDOW' and owner.spaces.active.context == 'AXISMELD_CHANNEL'
    assert ui.width > 120
    point = point_for(ui, row)
    if empty:
        # A deselected object may still be active. Its channels must no longer be drawn or editable.
        from bl_ui.space_axismeld_dock import _target
        assert _target(C) is None
        send(window, point, 'MOUSEMOVE', 'NOTHING')
        yield from settle(2)
        yield from key(window, point, 'LEFTMOUSE')
    else:
        yield from operate(window, point, label, **operation)
    yield from settle(8)
    after = state()
    screenshot(window, label + '-after')
    prop = 'rotation_quaternion' if quaternion_4d is not None else ('location', 'rotation_euler', 'scale')[row // 3]
    axis = row % 3
    observed = [after['values'][name][prop][axis] for name in NAMES]
    drag = operation.get('drag', False)
    if drag:
        expected = (observed[0], 4 + (observed[0] - 1) if operation.get('click_alt') else 4)
    wanted = deepcopy(before)
    if driven == 'Active' and not autokey:
        # The native driver expression editor only changes the active object's expression.
        wanted['animation']['Active']['drivers']['location[0]'][0] = operation['content']
    for name, value in zip(NAMES, expected):
        wanted['values'][name][prop][axis] = value
        if autokey and name != driven and name not in locks and value != before['values'][name][prop][axis]:
            wanted['animation'][name]['curves']['location[0]'].append([10.0, value])
    # Compare every untouched axis, lock, key, driver and selected object too.
    rounded = deepcopy(after)
    for name, value, actual in zip(NAMES, expected, observed):
        if math.isclose(value, actual, abs_tol=1e-6):
            rounded['values'][name][prop][axis] = value
    ok = rounded == wanted and (not drag or observed[0] > 1.0)
    record = dict(case=label, point=point, before=before, expected=wanted, after=after)
    if after != before:
        yield from key(window, point, 'Z', ctrl=True)
        yield from settle(8)
        record['undo'] = state()
        screenshot(window, label + '-undo')
        ok = ok and record['undo'] == before
        if redo:
            yield from key(window, point, 'Z', ctrl=True, shift=True)
            yield from settle(8)
            record['redo'] = state()
            screenshot(window, label + '-redo')
            if record['redo'] == after:
                yield from key(window, point, 'Z', ctrl=True)
                yield from settle(8)
            ok = ok and record['redo'] == after and state() == before
    record['passed'] = ok
    samples.append(record)
    if not ok:
        failures.append(label)
    (ROOT / 'samples.json').write_text(json.dumps(samples, indent=2), encoding='utf8')
    print('PASS' if ok else 'FAIL', label, observed, 'expected', expected, flush=True)


def suite():
    window = C.window
    assert window.workspace.get('axismeld_maya_layout')
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    create_fixture()
    yield from settle(12)
    screenshot(window, 'channel-box')
    yield from run_case(window, 'plain', (7, 7), redo=True)
    yield from run_case(window, 'text-undo', (1, 4), text_history='undo')
    yield from run_case(window, 'text-redo', (7, 7), text_history='redo')
    yield from run_case(window, 'driven', (7, 4), driven='Other')
    yield from run_case(window, 'driver-expression', (7, 4), driven='Active', content='7/1')
    # With an Action and driver on one axis, Blender displays the numeric field. Skip
    # the driven target and verify that its hidden curve never receives a new key.
    yield from run_case(window, 'autokey-other-driven', (7, 4), driven='Other', autokey=True)
    yield from run_case(window, 'autokey-active-driven', (1, 7), driven='Active', autokey=True)
    yield from run_case(window, 'reselect', (7, 7), reselect=True)
    yield from run_case(window, 'click-out', (7, 7), finish='click-out')
    yield from run_case(window, 'alt-click', (7, 4), click_alt=True)
    yield from run_case(window, 'alt-confirm', (7, 10), finish='alt-return')
    yield from run_case(window, 'drag', None, drag=True)
    yield from run_case(window, 'alt-drag', None, drag=True, click_alt=True)
    yield from run_case(window, 'escape', (1, 4), finish='ESC')
    yield from run_case(window, 'untouched', (1, 4), content='')
    yield from run_case(window, 'blur', (1, 4), content='', finish='click-out')
    yield from run_case(window, 'browse', (1, 4), content='browse', finish='click-out')
    yield from run_case(window, 'same-value', (1, 1), content='1')
    yield from run_case(window, 'centimetres', (.07, .07), content='7cm')
    yield from run_case(window, 'expression', (7, 7), content='7/1')
    yield from run_case(window, 'invalid', (1, 4), content='7/')
    yield from run_case(window, 'other-locked', (7, 4), locks=('Other',))
    yield from run_case(window, 'active-locked', (1, 7), locks=('Active',), redo=True)
    yield from run_case(window, 'alt-active-locked', (1, 4), locks=('Active',), click_alt=True)
    yield from run_case(window, 'all-locked', (1, 4), locks=NAMES)
    yield from run_case(window, 'rotate-z', (math.radians(7),) * 2, row=5)
    yield from run_case(window, 'rotate-mixed', (math.radians(7), 0), row=5, mixed=True)
    # Same visible locks (XYZ on, W off), opposite 4D modes. Test both the active field
    # and its selected peer. W = -1 keeps the quaternion normalized with XYZ unchanged.
    yield from run_case(window, 'rotate-w-active-xyz-locked', (1, -1), row=3, quaternion_4d=('Other',),
                        content='-1', redo=True)
    yield from run_case(window, 'rotate-w-other-xyz-locked', (-1, 1), row=3, quaternion_4d=('Active',),
                        content='-1', redo=True)
    yield from run_case(window, 'scale-y', (7, 7), row=7)
    yield from run_case(window, 'autokey', (7, 7), autokey=True, redo=True)
    yield from run_case(window, 'autokey-other-locked', (7, 4), autokey=True, locks=('Other',))
    yield from run_case(window, 'autokey-active-locked', (1, 7), autokey=True, locks=('Active',))
    yield from run_case(window, 'autokey-all-locked', (1, 4), autokey=True, locks=NAMES)
    yield from run_case(window, 'autokey-untouched', (1, 4), autokey=True, content='')
    yield from run_case(window, 'autokey-escape', (1, 4), autokey=True, finish='ESC')
    yield from run_case(window, 'autokey-invalid', (1, 4), autokey=True, content='7/')
    yield from run_case(window, 'empty', (1, 4), empty=True)
    if not ONLY or any(name.startswith('native-') for name in ONLY):
        yield from use_native_interface(window)
    yield from run_case(window, 'native-plain', (7, 4), native=True)
    yield from run_case(window, 'native-alt-click', (7, 7), native=True, click_alt=True)
    assert not failures, failures


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_CHANNEL_NUMERIC_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.9)
