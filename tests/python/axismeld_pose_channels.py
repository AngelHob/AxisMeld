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
    parser.add_argument('--background', action='store_true')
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
    if args.background:
        import subprocess
        cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
        with log.open('wb') as stream:
            process = subprocess.run(cmd, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
        result = {'returncode': process.returncode, 'background': True}
    else:
        result = run_private(cmd, env, log, timeout=120)
    data = log.read_bytes()
    result['binarySha256'] = hashlib.sha256(binary.read_bytes()).hexdigest()
    result['cases'] = data.count(b'CHANNEL_CASE ')
    result['passed'] = (not result['returncode'] and not result.get('foreground') and
                        b'AXISMELD_POSE_CHANNELS_PASS' in data and b'Traceback' not in data)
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
assert not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
if not bpy.app.background:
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


def fixture():
    bpy.ops.object.armature_add(enter_editmode=True)
    rig = C.active_object
    rig.name = 'PoseFixture'
    for i, name in enumerate(('手.L"\\R', 'Other'), 1):
        bone = rig.data.edit_bones.new(name)
        bone.head, bone.tail = (i, 0, 0), (i, 1, 0)
    bpy.ops.object.mode_set(mode='POSE')
    a, b, other = rig.pose.bones
    rig.data.bones.active = a.bone
    a.select = b.select = True
    other.select = False
    a.location, b.location, other.location = (3, 4, 5), (6, 7, 8), (9, 9, 9)
    b.lock_location[1] = True
    b.driver_add('location', 2).driver.expression = '8.0'
    C.scene.tool_settings.use_keyframe_insert_auto = False
    C.view_layer.update()
    assert set(C.selected_pose_bones_from_active_object) == {a, b}
    return a, b, other


def background():
    from axismeld import channel_actions as ch
    a, b, other = fixture()
    rig = C.active_object

    def run(op, mask, expected):
        result = ch.apply_selected(C, op, ch.fields(a, mask))
        assert result.changed == expected, (op, result)
        print('CHANNEL_CASE', op, result, flush=True)

    a.lock_rotations_4d = False
    b.lock_rotations_4d = True
    run('LOCK', 8, 1)
    assert not a.lock_rotation_w and b.lock_rotation_w
    run('UNLOCK', 8, 1)
    run('LOCK', 1, 2)
    run('RESET', 1, 0)
    run('UNLOCK', 1, 2)
    run('RESET', 7, 4)
    assert tuple(b.location) == (0, 7, 8) and tuple(other.location) == (9, 9, 9)
    run('KEY', 7, 4)
    assert set(curves(rig)) == {(a.path_from_id('location'), i) for i in range(3)} | {
        (b.path_from_id('location'), 0)}
    data = rig.animation_data
    bag = action_get_channelbag_for_slot(data.action, data.action_slot)
    bag.groups[b.name].lock = True
    b.scale.x = 2
    C.scene.tool_settings.use_keyframe_insert_auto = True
    run('RESET', 128, 0)
    assert b.scale.x == 2 and len(curves(rig)) == 4
    C.scene.tool_settings.use_keyframe_insert_auto = False
    bag.fcurves.find(a.path_from_id('location'), index=0).lock = True
    before = curves(rig)
    run('KEY', 1, 0)
    duplicate = rig.copy()
    C.scene.collection.objects.link(duplicate)
    C.view_layer.update()
    run('KEY', 2, 0)
    duplicate.animation_data_clear()
    data.nla_tracks.new().strips.new('Ref', 1, data.action)
    run('KEY', 2, 0)
    assert curves(rig) == before
    library = ROOT / 'library.blend'
    bpy.data.libraries.write(str(library), {duplicate})
    with bpy.data.libraries.load(str(library), link=True) as (_, content):
        content.objects = [duplicate.name]
    linked = content.objects[0]
    assert linked.library
    assert ch.apply(linked.pose.bones, 'RESET', [('scale', 0)]).skipped == 3
    assert linked.pose.bones[b.name].scale.x == 2
    print('CHANNEL_CASE linked-rig', flush=True)
    path = ROOT / 'pose.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False) == {'FINISHED'}
    rig = bpy.data.objects['PoseFixture']
    assert curves(rig) == before
    a, b, other = rig.pose.bones
    assert tuple(other.location) == (9, 9, 9) and b.lock_location[1] and b.scale.x == 2
    assert rig.animation_data.drivers.find(b.path_from_id('location'), index=2)
    print('CHANNEL_CASE reopen', flush=True)
    multi_pose_autokey()
    constraint_slots()
    print('AXISMELD_POSE_CHANNELS_PASS', flush=True)


def multi_pose_autokey():
    """Two separate armatures with matching bone names and existing object and bone keys."""
    from axismeld import channel_actions as ch
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.armature_add(enter_editmode=True)
    first = C.active_object
    bone = first.data.edit_bones.new('Control')
    bone.head, bone.tail = (2, 0, 0), (2, 1, 0)
    bpy.ops.object.mode_set(mode='OBJECT')
    second = first.copy()
    second.data = first.data.copy()
    C.scene.collection.objects.link(second)
    second.select_set(True)
    C.view_layer.objects.active = first
    bpy.ops.object.mode_set(mode='POSE')
    for i, owner in enumerate((first, second), 1):
        owner.location = (i, 2, 3)
        owner.keyframe_insert(data_path='location', frame=1)
        a, b = owner.pose.bones
        owner.data.bones.active = a.bone
        a.select, b.select = True, False
        a.location, b.location = (4, i, 6), (7, 8, i)
        b.keyframe_insert(data_path='location', frame=1)
    C.scene.frame_set(9)
    a, b = first.pose.bones
    twin = second.pose.bones[a.name]
    assert set(C.selected_pose_bones) == {a, twin}
    assert C.active_pose_bone == a and C.selected_pose_bones_from_active_object == [a]

    def protected_values():
        return [tuple(item.location) for item in (first, second, b, *second.pose.bones)]

    values = protected_values()
    original = curves(first)
    other = curves(second)
    assert len(original) == len(other) == 6
    C.scene.tool_settings.use_keyframe_insert_auto = True
    C.preferences.edit.use_keyframe_insert_available = True
    result = ch.apply_selected(C, 'PASTE', {('location', 0): 5})
    assert result.changed == result.failed_keys == 1 and a.location.x == 5
    assert protected_values() == values and curves(first) == original and curves(second) == other
    print('CHANNEL_CASE multi-pose-existing-only', flush=True)
    C.preferences.edit.use_keyframe_insert_available = False
    for op, x, frame in (('RESET', 0, 9), ('PASTE', 12, 10)):
        C.scene.frame_set(frame)
        result = ch.apply_selected(C, op, {('location', 0): x})
        assert result.changed == 1 and not result.failed_keys, result
        assert tuple(a.location) == (x, 1, 6) and protected_values() == values
        keyed = curves(first)
        points = keyed.pop((a.path_from_id('location'), 0))
        assert points[-1] == (frame, x) and len(points) == frame - 8
        assert keyed == original and curves(second) == other
        print('CHANNEL_CASE multi-pose-autokey', op, flush=True)
    C.scene.tool_settings.use_keyframe_insert_auto = False


def constraint_slots():
    from axismeld import channel_actions as ch
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.armature_add(enter_editmode=True)
    rig = C.active_object
    other = rig.data.edit_bones.new('Unused')
    other.head, other.tail = (1, 0, 0), (1, 0, 1)
    bpy.ops.object.mode_set(mode='POSE')
    bone, other = rig.pose.bones
    rig.data.bones.active = bone.bone
    bone.select, other.select = True, False
    for item in (rig, bone):
        item.location.x = 1
        item.keyframe_insert(data_path='location', index=0, frame=1)
    data = rig.animation_data
    independent = data.action.slots.new(id_type='OBJECT', name='Constraint')
    for mode in ('POSE', 'OBJECT'):
        bpy.ops.object.mode_set(mode=mode)
        target = rig if mode == 'OBJECT' else rig.pose.bones[0]
        for source in (rig, rig.pose.bones[1]):
            constraint = source.constraints.new('ACTION')
            constraint.target = bpy.data.objects['Cube']
            constraint.action = data.action
            constraint.action_slot = data.action_slot
            constraint.mute = True
            C.scene.frame_set(C.scene.frame_current + 1)
            target.location.x = 8
            before = curves(rig)
            assert list(data.action_slot.users()) == [rig]
            for op in ('KEY', 'RESET', 'PASTE'):
                C.scene.tool_settings.use_keyframe_insert_auto = op != 'KEY'
                result = ch.apply_selected(C, op, {('location', 0): 5})
                assert result.changed == 0 and target.location.x == 8 and curves(rig) == before, (mode, op, result)
                assert result.shared_constraint == 1
            constraint.action_slot = independent
            C.view_layer.update()
            result = ch.apply_selected(C, 'RESET', [('location', 0)])
            assert result.changed == 1 and not result.failed_keys and target.location.x == 0, result
            assert curves(rig) != before and constraint.action_slot == independent
            C.scene.tool_settings.use_keyframe_insert_auto = False
            print('CHANNEL_CASE constraint-slot', mode, source.name, flush=True)
            source.constraints.remove(constraint)


def suite():
    window = C.window
    assert window.workspace.get('axismeld_maya_layout')
    view = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    ui = next(r for r in view.regions if r.type == 'UI')
    assert ui.active_panel_category == 'Channel Box' and ui.width > 120
    a, b, other = fixture()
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
            result = bpy.ops.ui.axismeld_channel_action('EXEC_DEFAULT', True, operation=operation,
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
    action('RESET', 7)
    yield from settle()
    assert tuple(a.location) == (0, 0, 0) and tuple(b.location) == (0, 7, 8)
    assert tuple(other.location) == (9, 9, 9)
    yield from tap('Z', ctrl=True)
    a, b, other = C.active_object.pose.bones
    assert tuple(a.location) == (3, 4, 5) and tuple(b.location) == (6, 7, 8)
    assert token() == source and dock._channel_selection[token()] == (7, 0)
    yield from tap('Z', ctrl=True, shift=True)
    a, b, other = C.active_object.pose.bones
    assert tuple(a.location) == (0, 0, 0) and tuple(b.location) == (0, 7, 8)
    print('CHANNEL_CASE pose-undo-redo', flush=True)
    C.active_object.data.bones.active = b.bone
    action('RESET', 7, source=source, expected='CANCELLED')
    assert token() != source
    action('PASTE')
    assert tuple(b.location) == (3, 7, 8) and tuple(other.location) == (9, 9, 9)
    action('KEY', 7)
    assert set(curves(C.active_object)) == {(a.path_from_id('location'), i) for i in range(3)} | {
        (b.path_from_id('location'), 0)}
    screenshot('pose-keys')
    print('CHANNEL_CASE pose-keys', flush=True)


if not bpy.app.background:
    steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_POSE_CHANNELS_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if bpy.app.background:
    background()
else:
    bpy.app.timers.register(tick, first_interval=.9)
