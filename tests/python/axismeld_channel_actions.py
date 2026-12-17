# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private-desktop Channel Box label clicks, menu routing and Blender RNA actions."""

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
    result = run_private(cmd, isolated_environment(root), log, timeout=120)
    data = log.read_bytes()
    result['binarySha256'] = hashlib.sha256(binary.read_bytes()).hexdigest()
    result['cases'] = data.count(b'CHANNEL_CASE ')
    result['passed'] = (not result['returncode'] and not result['foreground'] and
                        b'AXISMELD_CHANNEL_ACTIONS_PASS' in data and b'Traceback' not in data)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from bl_ui import space_axismeld_dock as dock
from bpy_extras.anim_utils import action_get_channelbag_for_slot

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


def settle(n=6):
    for _ in range(n):
        yield


def curves(obj):
    data = obj.animation_data
    if not data or not data.action:
        return {}
    bag = action_get_channelbag_for_slot(data.action, data.action_slot)
    return {(fc.data_path, fc.array_index): [tuple(k.co) for k in fc.keyframe_points] for fc in bag.fcurves}


def suite():
    window = C.window
    assert window.workspace.get('axismeld_maya_layout')
    view = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    ui = next(r for r in view.regions if r.type == 'UI')
    assert ui.active_panel_category == 'Channel Box' and ui.width > 120
    a = bpy.data.objects['Cube']
    b = a.copy()
    C.scene.collection.objects.link(b)
    a.name, b.name = 'Source', 'Other'
    for obj in C.view_layer.objects:
        obj.select_set(obj in {a, b})
    C.view_layer.objects.active = a
    a.location, b.location = (3, 4, 5), (6, 7, 8)
    a.scale, b.scale = (2, 2, 2), (3, 3, 3)
    b.lock_location[1] = True
    b.driver_add('location', 2).driver.expression = '8.0'
    C.scene.tool_settings.use_keyframe_insert_auto = False
    C.view_layer.update()
    yield from settle(12)

    def override():
        return C.temp_override(window=window, area=view, region=ui)

    def screenshot(label):
        path = ROOT / (label + '.png')
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        assert path.stat().st_size > 0

    def token():
        with override():
            return dock._channel_token(C)

    def action(operation, mask=0, *, source=None, expected='FINISHED'):
        with override():
            result = bpy.ops.axismeld.channel_action('EXEC_DEFAULT', True, operation=operation,
                                                     token=source or token(), mask=mask)
        assert result == {expected}, (operation, result, expected)

    def tap(key, row=0, **mods):
        scale = C.preferences.system.ui_scale
        x = ui.x + (round(ui.width * .19) if row >= 0 else ui.width - round(70 * scale))
        y = ui.y + ui.height - round((71 + row * 20 if row >= 0 else 15) * scale)
        # An operator button invokes against window.eventstate after mouse release.
        # Simulate modifier keys themselves, not just flags on each mouse event.
        if mods.get('ctrl'):
            window.event_simulate(type='LEFT_CTRL', value='PRESS', x=x, y=y, ctrl=True)
            yield from settle(2)
        if mods.get('shift'):
            window.event_simulate(type='LEFT_SHIFT', value='PRESS', x=x, y=y, **mods)
            yield from settle(2)
        if key in {'LEFTMOUSE', 'RIGHTMOUSE', 'Z'}:
            window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y, **mods)
            yield from settle(3)
        for value in ('PRESS', 'RELEASE'):
            window.event_simulate(type=key, value=value, x=x, y=y, **mods)
            yield from settle(3)
        if mods.get('shift'):
            window.event_simulate(type='LEFT_SHIFT', value='RELEASE', x=x, y=y, ctrl=mods.get('ctrl', False))
        if mods.get('ctrl'):
            window.event_simulate(type='LEFT_CTRL', value='RELEASE', x=x, y=y)
        yield from settle()

    screenshot('before')
    for row, mods, expected in ((0, {}, 1), (2, {'ctrl': True}, 5), (4, {'shift': True}, 28),
                                (6, {'shift': True, 'ctrl': True}, 124), (0, {}, 1), (2, {'shift': True}, 7)):
        yield from tap('LEFTMOUSE', row, **mods)
        actual = dock._channel_selection.get(token())
        screenshot('select-' + str(expected))
        assert actual and actual[0] == expected, (row, mods, actual, expected)
        print('CHANNEL_CASE select', expected, flush=True)
    assert tuple(a.location) == (3, 4, 5) and tuple(b.location) == (6, 7, 8)

    observed = []

    def observe(self, context):
        observed.append(getattr(context, 'axismeld_channel_row', None))

    bpy.types.UI_MT_button_context_menu.append(observe)
    yield from tap('RIGHTMOUSE', 1)
    screenshot('right-click')
    bpy.types.UI_MT_button_context_menu.remove(observe)
    assert '1' in observed, observed
    yield from tap('END', 1)
    yield from tap('RET', 1)
    assert dock._channel_selection[token()][0] == 0
    print('CHANNEL_CASE context-menu-clear', flush=True)

    yield from tap('LEFTMOUSE', 0)
    yield from tap('LEFTMOUSE', 2, shift=True)
    assert dock._channel_selection[token()][0] == 7
    source = token()
    yield from tap('LEFTMOUSE', -1)
    screenshot('edit-menu')
    yield from tap('HOME', -1)
    yield from tap('DOWN_ARROW', -1)
    yield from tap('RET', -1)
    assert dock._channel_clipboard == {('location', 0): 3, ('location', 1): 4, ('location', 2): 5}
    print('CHANNEL_CASE header-copy', flush=True)
    assert bpy.ops.ed.undo_push(message='Channel Box fixture') == {'FINISHED'}
    action('RESET', 7 | (1 << 7))
    yield from settle()
    assert tuple(a.location) == (0, 0, 0) and tuple(b.location) == (0, 7, 8)
    assert tuple(a.scale) == (2, 1, 2) and tuple(b.scale) == (3, 1, 3)
    print('CHANNEL_CASE reset-lock-driver-scale', flush=True)
    yield from tap('Z', ctrl=True)
    a, b = bpy.data.objects['Source'], bpy.data.objects['Other']
    assert tuple(a.location) == (3, 4, 5) and tuple(b.location) == (6, 7, 8)
    assert tuple(a.scale) == (2, 2, 2) and tuple(b.scale) == (3, 3, 3)
    assert token() == source and dock._channel_selection.get(token()) == (7, 0), (token(), source)
    print('CHANNEL_CASE undo', flush=True)

    C.view_layer.objects.active = b
    a.select_set(False)
    action('RESET', 1, source=source, expected='CANCELLED')
    assert tuple(b.location) == (6, 7, 8)
    a.location[0] = 9
    action('PASTE')
    assert tuple(b.location) == (3, 7, 8) and a.location[0] == 9
    print('CHANNEL_CASE paste-snapshot-stale-menu', flush=True)
    a.select_set(True)
    C.view_layer.objects.active = a
    action('LOCK', 1 << 6)
    assert all(tuple(o.lock_scale) == (True, False, False) for o in (a, b))
    action('UNLOCK', 1 << 6)
    assert all(not any(o.lock_scale) for o in (a, b))
    print('CHANNEL_CASE lock-unlock', flush=True)

    C.scene.frame_set(1)
    yield from settle(10)
    yield from tap('LEFTMOUSE', 0)
    assert dock._channel_selection.get(token()) == (1, 0), (token(), dock._channel_selection)
    yield from tap('LEFTMOUSE', 2, shift=True)
    screenshot('pre-key')
    selected = dock._channel_selection.get(token())
    assert selected == (7, 0), (selected, token(), dock._channel_selection)
    yield from tap('LEFTMOUSE', -1)
    screenshot('key-menu')
    yield from tap('HOME', -1)
    yield from tap('RET', -1)
    screenshot('post-key')
    observed_keys = (curves(a), curves(b))
    assert observed_keys == ({('location', 0): [(1, 9)], ('location', 1): [(1, 4)], ('location', 2): [(1, 5)]},
                             {('location', 0): [(1, 3)]}), (observed_keys, tuple(a.location), tuple(b.location))
    print('CHANNEL_CASE header-key-selection', flush=True)
    C.scene.frame_set(10)
    C.scene.tool_settings.use_keyframe_insert_auto = True
    action('RESET', 1)
    assert curves(a)[('location', 0)] == [(1, 9), (10, 0)]
    assert curves(b)[('location', 0)] == [(1, 3), (10, 0)]
    assert curves(a)[('location', 1)] == [(1, 4)]
    print('CHANNEL_CASE autokey', flush=True)
    C.scene.tool_settings.use_keyframe_insert_auto = False
    data = a.animation_data
    bag = action_get_channelbag_for_slot(data.action, data.action_slot)
    bag.fcurves.find('location', index=1).lock = True
    action('RESET', 2, expected='CANCELLED')
    assert a.location[1] == 4 and b.location[1] == 7
    print('CHANNEL_CASE locked-curve', flush=True)
    C.scene.tool_settings.use_keyframe_insert_auto = True
    C.scene.tool_settings.auto_keying_mode = 'REPLACE_KEYS'
    action('RESET', 64)
    assert all(o.scale[0] == 1 and ('scale', 0) not in curves(o) for o in (a, b))
    C.scene.tool_settings.auto_keying_mode = 'ADD_REPLACE_KEYS'
    C.preferences.edit.use_keyframe_insert_available = True
    action('RESET', 128)
    assert all(o.scale[1] == 1 and ('scale', 1) not in curves(o) for o in (a, b))
    C.preferences.edit.use_keyframe_insert_available = False
    C.scene.tool_settings.use_keyframe_insert_auto = False
    print('CHANNEL_CASE auto-replace-and-available', flush=True)
    b.rotation_mode = 'QUATERNION'
    b.rotation_quaternion = (0, 1, 0, 0)
    a.rotation_euler[0] = .5
    action('RESET', 8)
    assert a.rotation_euler[0] == 0 and tuple(b.rotation_quaternion) == (0, 1, 0, 0)
    C.view_layer.objects.active = b
    b.lock_rotations_4d = False
    action('LOCK', 8 | 32, expected='CANCELLED')
    assert not b.lock_rotations_4d and not b.lock_rotation_w and not any(b.lock_rotation)
    b.lock_rotation = (True, True, True)
    action('RESET', 8, expected='CANCELLED')
    action('KEY', 8, expected='CANCELLED')
    assert b.rotation_quaternion[0] == 0 and ('rotation_quaternion', 0) not in curves(b)
    b.lock_rotation = (False, False, False)
    b.lock_rotations_4d = True
    action('LOCK', 8 | 32)
    assert b.lock_rotation_w and tuple(b.lock_rotation) == (False, True, False)
    assert not a.lock_rotation_w and not any(a.lock_rotation)
    action('UNLOCK', 8 | 32)
    assert not b.lock_rotation_w and not any(b.lock_rotation)
    C.view_layer.objects.active = a
    print('CHANNEL_CASE mixed-rotation-locks', flush=True)
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    yield from settle(10)
    yield from tap('RIGHTMOUSE', 1)
    screenshot('right-click-zh')
    yield from tap('ESC', 1)
    assert not window.modal_operators

    a.select_set(False)
    C.view_layer.objects.active = b
    data = b.animation_data
    data.nla_tracks.new().strips.new('Reference', 1, data.action.copy())
    data.action_blend_type = 'COMBINE'
    data.use_nla = True
    C.scene.frame_set(5)
    before = curves(b)
    quaternion = tuple(b.rotation_quaternion)
    action('KEY', 8, expected='CANCELLED')
    C.scene.tool_settings.use_keyframe_insert_auto = True
    action('RESET', 8, expected='CANCELLED')
    C.scene.tool_settings.use_keyframe_insert_auto = False
    b.lock_rotation[0] = True
    action('KEY', 120, expected='CANCELLED')
    assert curves(b) == before and tuple(b.rotation_quaternion) == quaternion
    b.lock_rotation[0] = False
    action('KEY', 120)
    after = curves(b)
    assert set(after) - set(before) == {('rotation_quaternion', i) for i in range(4)}, (before, after)
    assert all(len(after['rotation_quaternion', i]) == 1 for i in range(4)), after
    print('CHANNEL_CASE nla-quaternion', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_CHANNEL_ACTIONS_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.9)
