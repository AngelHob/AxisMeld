# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the native pose set adapter and the actual Sets sidebar on a private Windows desktop."""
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
    parser.add_argument('--language', choices=('en_US', 'zh_HANS'), default='en_US')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('Windows private desktop required')
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(binary.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_EDITOR_LANGUAGE'] = args.language
    command = [str(binary), '--enable-event-simulate', '--window-border', '--window-geometry',
               '30', '30', '1620', '960', '--offline-mode', '--disable-autoexec',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    result = run_private(command, env, log, timeout=150)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    result.update(language=args.language, cases=data.count(b'POSE_EDITOR_CASE '))
    result['passed'] = (result['returncode'] == 0 and not result['foreground'] and result['samples'] > 0
                        and result['cases'] == 7 and b'POSE_EDITOR_PASS' in data
                        and b'Traceback' not in data and b'Not freed memory blocks' not in data)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import numpy as np
from axismeld import menubar_runtime, pose_sets
from bl_ui import space_axismeld_sets as editor

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
LANGUAGE = os.environ['AXISMELD_EDITOR_LANGUAGE']
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False


def passed(label):
    print('POSE_EDITOR_CASE', label, flush=True)


def settle(n=10):
    for _ in range(n):
        yield


def area():
    return max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)


def region(kind):
    return next(r for r in area().regions if r.type == kind)


def override():
    return C.temp_override(window=win, area=area(), region=region('WINDOW'))


def source():
    return menubar_runtime.source_token(C)


def token(index):
    return pose_sets.rows(C)[index][0]


def panel(action, parent=''):
    status = bpy.ops.object.axismeld_set_editor('EXEC_DEFAULT', source=source(), owners=pose_sets.signature(C),
                                         action=action, token=parent)
    assert status == {'FINISHED'}, (action, status)


def entries(index):
    state = editor.state(C)
    _, parent, title, members = editor._snapshots[state.name]
    assert state.token == parent == token(index) and title == pose_sets.rows(C)[index][1]
    assert tuple(members) == pose_sets.details(C, parent)
    return members


def edit(action, parent='', *, name='', member='', owners=None, expected='FINISHED'):
    before = snapshot()
    status = bpy.ops.pose.axismeld_pose_set('EXEC_DEFAULT', True, action=action, source=source(),
                                       token=parent, name=name, member=member,
                                       owners=owners if owners is not None else pose_sets.signature(C))
    assert status == {expected}, (action, status, expected)
    after = snapshot()
    if expected == 'CANCELLED':
        assert before == after
    elif action == 'SELECT':
        assert before[0] == after[0] and before[1][1] == after[1][1]
    else:
        assert before[1] == after[1] and before[0][1] == after[0][1]


def fixture():
    assert bpy.ops.object.armature_add(enter_editmode=True) == {'FINISHED'}
    rig = C.object
    rig.name = 'Primary'
    # Blender may translate newly created datablock names independently of the UI language.
    root, = rig.data.edit_bones
    print('POSE_FACTORY_BONE', LANGUAGE, repr(root.name), flush=True)
    root.name = 'Bone'
    for i, name in enumerate(('Needle', 'Locked', 'First', 'Second'), 1):
        bone = rig.data.edit_bones.new(name)
        bone.head, bone.tail = (i, 0, 0), (i, 0, 1)
    bpy.ops.object.mode_set(mode='OBJECT')
    twin = rig.copy()
    twin.data = rig.data.copy()
    twin.name = 'Twin'
    C.collection.objects.link(twin)
    C.view_layer.update()
    twin.select_set(True)
    C.view_layer.objects.active = rig
    assert bpy.ops.object.mode_set(mode='POSE') == {'FINISHED'}
    for obj in (rig, twin):
        for pb in obj.pose.bones:
            pb.select = False
        obj.data.bones.active = obj.data.bones['First']
        group = obj.selection_sets.add()
        group.name = 'Hands'
        group.bone_ids.add().name = 'Needle'
        obj.active_selection_set = 0
    for label, members in (('Hands', ('Bone', 'Needle', 'Locked')), ('Broken', ('Gone',))):
        group = rig.selection_sets.add()
        group.name = label
        for name in members:
            group.bone_ids.add().name = name
    rig.pose.bones['Needle'].hide = True
    rig.data.bones['Locked'].hide_select = True
    rig.pose.bones['First'].select = True
    twin.pose.bones['Second'].select = True
    rig.pose.bones['First'].keyframe_insert(data_path='location', frame=2)
    assert len(C.objects_in_mode) == 2 and len(C.selected_pose_bones) == 2


def snapshot():
    rigs = [bpy.data.objects[name] for name in ('Primary', 'Twin')]
    groups = tuple(tuple((g.name, tuple(g.bone_ids.keys()), g.is_selected) for g in obj.selection_sets)
                   for obj in rigs)
    bones = tuple((obj.active_selection_set, obj.data.bones.active.name,
                   tuple((pb.name, pb.select, pb.hide, pb.bone.hide_select) for pb in obj.pose.bones))
                  for obj in rigs)
    return groups, bones


def invariants():
    assert C.mode == 'POSE' and C.object.name == 'Primary'
    action = C.object.animation_data.action
    curves = [(curve.data_path, curve.array_index, [tuple(k.co) for k in curve.keyframe_points])
              for layer in action.layers for strip in layer.strips for bag in strip.channelbags
              for curve in bag.fcurves]
    keyconfig = C.window_manager.keyconfigs.active
    bindings = [(km.name, item.idname, item.type, item.value, item.active, item.shift, item.ctrl, item.alt)
                for km in keyconfig.keymaps if km.name in {'Pose', '3D View', '3D View Generic'}
                for item in km.keymap_items]
    assert curves and bindings
    tool = C.workspace.tools.from_space_view3d_mode('POSE', create=False)
    return tool.idname if tool else None, keyconfig.name, bindings, curves


def frame(label):
    path = ROOT / (label + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        width, height = image.size
        assert (width, height) == (win.width, win.height)
        values = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(values)
        return values.reshape(height, width, 4)[:, :, 1].copy()
    finally:
        bpy.data.images.remove(image)


def hit(label):
    # Same Add/Remove strip anchor as axismeld_editor_remove, with one line per pose member.
    ui = region('UI')
    assert ui.active_panel_category == 'Sets' and ui.width > 150
    index, = [i for i, row in enumerate(entries(1)) if row[:4] == ('Needle', 'BONE', 1, 1)]
    pixels = frame(label)
    strip = pixels[ui.y:ui.y + ui.height, ui.x + ui.width // 6:ui.x + ui.width * 3 // 4]
    level = np.median(strip, axis=1)
    base = np.median(level[:len(level) // 4])
    scale = C.preferences.system.ui_scale
    high = np.where(level > base + (level.max() - base) * .35)[0]
    runs = [r for r in np.split(high, np.where(np.diff(high) > 1)[0] + 1) if len(r) >= 10 * scale]
    assert runs, label
    center = ui.y + (runs[0][0] + runs[0][-1]) / 2
    x = round(ui.x + ui.width - 45 * scale)
    y = round(float(center) - (28 + index * 20) * scale)
    assert ui.x < x < ui.x + ui.width and ui.y < y < ui.y + ui.height
    print('POSE_HIT', label, x, y, scale, flush=True)
    return x, y, pixels


def hidden_row(cancel):
    label = 'cancel' if cancel else 'confirm'
    with override():
        old = token(1)
        member = entries(1)[1][4]
        before = snapshot()
        x, y, pixels = hit(label)
        assert bpy.ops.ed.undo_push(message='Before ' + label) == {'FINISHED'}
    for pos in (x - 100, x):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=pos, y=y)
        yield from settle(4)
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type='LEFTMOUSE', value=value, x=x, y=y)
        yield from settle(4)
    yield from settle()
    with override():
        box = np.s_[y - 20:y + 145, x - 290:x + 30]
        delta = np.count_nonzero(np.abs(frame(label + '-dialog')[box] - pixels[box]) > .05)
        assert delta > 1500 and snapshot() == before, (label, delta)
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type='ESC' if cancel else 'RET', value=value, x=x, y=y)
    yield from settle(14)
    with override():
        if cancel:
            assert snapshot() == before and entries(1)[1][4] == member
            passed('hidden row cancel')
            return
        after = snapshot()
        expected = list(before[0][0])
        expected[1] = ('Hands', ('Bone', 'Locked'), False)
        assert after == ((tuple(expected), before[0][1]), before[1]), after
        assert token(1) != old and len(entries(1)) == 2
        status = bpy.ops.object.axismeld_remove_set_member('INVOKE_DEFAULT', source=source(), token=old, member=member)
        assert status == {'CANCELLED'} and snapshot() == after
    for op, expected in ((bpy.ops.ed.undo, before), (bpy.ops.ed.redo, after)):
        with override():
            assert op() == {'FINISHED'}
        yield from settle()
        with override():
            assert snapshot() == expected and token(1) != old
            panel('INSPECT', token(1))
            entries(1)
        yield from settle()
    passed('hidden row confirm, stale invocation, undo and redo')


def suite():
    global win
    win = C.window
    C.preferences.view.language = LANGUAGE
    C.preferences.view.use_translate_interface = LANGUAGE == 'zh_HANS'
    yield from settle(14)
    with override():
        fixture()
    yield from settle()
    with override():
        baseline = invariants()
        initial = snapshot()
        panel('OPEN')
    yield from settle(16)
    with override():
        assert area().spaces.active.show_region_ui and region('UI').active_panel_category == 'Sets'
        assert editor.VIEW3D_PT_axismeld_sets.poll(C)
        rows = pose_sets.rows(C)
        assert rows[0][1] != rows[1][1] and rows[0][0] != rows[1][0]
        state = editor.state(C)
        state.query = 'hands'
        matches, count, page = editor.page_rows(C, state)
        assert matches == rows[:2] and count == 2 and page == 0
        panel('INSPECT', token(1))
        observed = entries(1)
        assert [r[3] for r in observed] == [0, 1, 1] and snapshot() == initial, (observed, snapshot(), initial)
    yield from settle()
    with override():
        frame('filtered')
        editor.state(C).query = ''
        panel('INSPECT', token(2))
        assert not entries(2)[0][4]
        edit('ADD', token(2), expected='CANCELLED')
        edit('SELECT', token(2), expected='CANCELLED')
        passed('open, filter, duplicate labels, invalid member')
        edit('CREATE', name='PoseTemporary')
        assert snapshot()[0][0][-1][:2] == ('PoseTemporary', ('First',))
        entries(3)
        C.object.pose.bones['First'].select = False
        C.object.pose.bones['Second'].select = True
        old = token(3)
        edit('ADD', old)
        assert snapshot()[0][0][-1][1] == ('First', 'Second') and len(entries(3)) == 2
        edit('REMOVE', old, expected='CANCELLED')
        edit('REMOVE', token(3))
        assert snapshot()[0][0][-1][1] == ('First',) and len(entries(3)) == 1
        edit('RENAME', token(3), name='Renamed')
        assert snapshot()[0][0][-1][0] == 'Renamed'
        entries(3)
        edit('DELETE', token(3))
        assert not editor.state(C).token and snapshot()[0] == initial[0]
        passed('create, add, stale remove, remove, rename and delete')
        C.object.pose.bones['First'].select = True
        C.object.pose.bones['Second'].select = False
        panel('INSPECT', token(1))
        edit('SELECT', token(1), member=entries(1)[0][4])
        assert [pb.name for pb in C.object.pose.bones if pb.select] == ['Bone', 'First']
        C.object.pose.bones['Bone'].select = False
        edit('SELECT', token(1))
        assert [pb.name for pb in C.object.pose.bones if pb.select] == ['Bone', 'First']
        C.object.pose.bones['Bone'].select = False
        assert snapshot() == initial
        passed('additive row and group select on active armature only')
        owner = pose_sets.signature(C)
        old = token(1)
        C.view_layer.objects.active = bpy.data.objects['Twin']
        edit('CREATE', name='Wrong Owner', owners=owner, expected='CANCELLED')
        edit('DELETE', old, expected='CANCELLED')
        C.view_layer.objects.active = bpy.data.objects['Primary']
        assert snapshot() == initial and invariants() == baseline
        panel('INSPECT', token(1))
        passed('stale armature and parent')
    yield from settle(14)
    yield from hidden_row(True)
    yield from hidden_row(False)
    with override():
        frame('after-redo')
        assert invariants() == baseline
        panel('CLOSE')
    yield from settle(14)
    with override():
        assert editor.state(C) is None and invariants() == baseline
        passed('close, active tool, pose bindings and keyframes')


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('POSE_EDITOR_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=.9)
