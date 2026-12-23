# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check quick-selection popup ownership and undo with two pose armatures."""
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
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--language', choices=('en_US', 'zh_HANS'), default='en_US')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('Windows private desktop required')
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(binary.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_QUICK_LANGUAGE'] = args.language
    command = [str(binary), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-border', '--window-geometry', '30', '30', '1620', '960',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    result = run_private(command, env, log, timeout=150)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    result.update(language=args.language, cases=data.count(b'QUICK_CASE '))
    result['passed'] = (result['returncode'] == 0 and not result['foreground'] and result['samples'] > 0
                        and result['cases'] == 6 and b'POSE_QUICK_PASS' in data
                        and b'Traceback' not in data and b'Not freed memory blocks' not in data)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import hotbox_runtime as runtime, hotbox_sets as sets, menubar_runtime, pose_sets

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
LANGUAGE = os.environ['AXISMELD_QUICK_LANGUAGE']
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.edit.use_global_undo = True
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
PRIMARY = 'Rig_11AB'
TWIN = 'Rig_95F7'
LINKED = 'Rig_84C0'
LABEL = 'PrivateSet_B3C2'


def settle(n=10):
    for _ in range(n):
        yield


def passed(label):
    print('QUICK_CASE', label, flush=True)


def view():
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    return area, next(r for r in area.regions if r.type == 'WINDOW')


def override():
    area, region = view()
    return C.temp_override(window=win, area=area, region=region)


def event(key, value):
    _, region = view()
    win.event_simulate(type=key, value=value, x=region.x + region.width // 2, y=region.y + region.height // 2)


def group(obj, *names):
    entry = obj.selection_sets.add()
    entry.name = LABEL
    for name in names:
        entry.bone_ids.add().name = name


def fixture():
    assert bpy.ops.object.armature_add(enter_editmode=True) == {'FINISHED'}
    arm = C.object
    arm.name = PRIMARY
    arm.data.edit_bones[0].name = 'Target'
    for i, name in enumerate(('Hidden', 'Keep', 'Other'), 1):
        bone = arm.data.edit_bones.new(name)
        bone.head, bone.tail = (i, 0, 0), (i, 0, 1)
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    twin = arm.copy()
    twin.data = arm.data.copy()
    twin.name = TWIN
    C.collection.objects.link(twin)
    C.view_layer.update()
    twin.select_set(True)
    C.view_layer.objects.active = arm
    assert bpy.ops.object.mode_set(mode='POSE') == {'FINISHED'}
    for obj, chosen in ((arm, 'Keep'), (twin, 'Other')):
        for pb in obj.pose.bones:
            pb.select = pb.name == chosen
        obj.data.bones.active = obj.data.bones[chosen]
        group(obj, 'Target', 'Hidden')
        group(obj, 'Other')
        obj.active_selection_set = 1
    arm.pose.bones['Hidden'].hide = True
    assert len(C.selected_pose_bones) == 2 and pose_sets.multiple(C)
    first, second = pose_sets.rows(C)
    assert first[0] != second[0] and first[1] != second[1]


def snapshot():
    assert C.mode == 'POSE' and pose_sets.multiple(C)
    result = {}
    for obj in C.objects_in_mode:
        result[obj.name] = {
            'active': (obj.active_selection_set, obj.data.bones.active.name),
            'groups': tuple((g.name, tuple(g.bone_ids.keys()), g.is_selected) for g in obj.selection_sets),
            'selection': frozenset(pb.name for pb in obj.pose.bones if pb.select),
            'hidden': tuple((pb.name, pb.hide, pb.bone.hide_select) for pb in obj.pose.bones),
        }
    assert len(result) == 2
    return C.object.name, result


def privacy():
    assert runtime.recent.items() == initial_history
    # Existing context menus have a local active-object caption, independent of sets.
    tree = json.loads(runtime.snapshot(C))
    pending = list(tree['menus'])
    while pending:
        row = pending.pop()
        if row['id'] == 'context.component_menu.object' and row['label'] == C.object.name + '...':
            row['label'] = ''
        pending.extend(row['children'])
    payload = json.dumps(tree, ensure_ascii=False)
    private = [LABEL, PRIMARY, TWIN, LINKED, pose_sets.signature(C)]
    for token, _, _ in pose_sets.rows(C):
        private.append(token)
        private.extend(row[4] for row in pose_sets.details(C, token) if row[4])
    assert not any(key in payload for key in private)


def popup(label):
    event('MOUSEMOVE', 'NOTHING')
    yield from settle()
    with override():
        privacy()
        before = snapshot()
        result = runtime.dispatch(C, sets.SELECT)
        assert result in ({'INTERFACE'}, {'FINISHED'}), result
    yield from settle()
    with override():
        assert before == snapshot()
        path = ROOT / (label + '.png')
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'} and path.stat().st_size


def first():
    event('ONE', 'PRESS')
    event('ONE', 'RELEASE')
    yield from settle(14)
    with override():
        print('QUICK_RESULT', snapshot(), flush=True)
        assert not win.modal_operators and not win.screen.is_animation_playing
        privacy()


def history(before, after, owner):
    assert before != after
    for op, expected in ((bpy.ops.ed.undo, before), (bpy.ops.ed.redo, after)):
        with override():
            assert op() == {'FINISHED'}
        yield from settle(12)
        with override():
            actual = snapshot()
            assert actual == expected, (op.idname(), actual, expected)
            assert owner != pose_sets.signature(C)
            privacy()


def verify_target(before, selected):
    name, expected = before
    expected = dict(expected)
    expected[name] = dict(expected[name], selection=frozenset(selected))
    assert snapshot() == (name, expected), (snapshot(), expected)


def select_cases():
    with override():
        before = snapshot()
        owner = pose_sets.signature(C)
        assert bpy.ops.ed.undo_push(message='Before pose menu') == {'FINISHED'}
    yield from popup('primary')
    yield from first()
    with override():
        verify_target(before, {'Keep', 'Target'})
        after = snapshot()
    yield from history(before, after, owner)
    passed('duplicate menu selection, hidden member, undo and redo')

    with override():
        C.object.pose.bones['Target'].select = False
        old = pose_sets.signature(C)
        key = pose_sets.rows(C)[0][0]
        source = menubar_runtime.source_token(C)
    yield from popup('switch-owner')
    with override():
        C.view_layer.objects.active = C.scene.objects[TWIN]
        assert C.object.name == TWIN and pose_sets.signature(C) != old
        before = snapshot()
    yield from first()
    with override():
        assert before == snapshot()
        for action, token in (('SELECT', key), ('CREATE', '')):
            result = bpy.ops.pose.axismeld_pose_set('EXEC_DEFAULT', True, action=action, token=token,
                                               owners=old, source=source)
            assert result == {'CANCELLED'} and before == snapshot()
    passed('stale popup and explicit old owner rejected')

    yield from popup('twin')
    yield from first()
    with override():
        verify_target(before, {'Other', 'Target', 'Hidden'})
        C.view_layer.objects.active = C.scene.objects[PRIMARY]
        for pb in C.scene.objects[TWIN].pose.bones:
            pb.select = pb.name == 'Other'
    passed('new menu selects current armature only')


def create_cases():
    with override():
        arm = C.object
        arm.pose.bones['Keep'].select = False
        assert not C.selected_pose_bones_from_active_object and C.selected_pose_bones
        before = snapshot()
        assert runtime.dispatch(C, sets.CREATE) == {'CANCELLED'} and snapshot() == before
        arm.pose.bones['Keep'].select = True
    passed('foreign-only selection rejected')
    with override():
        owner = pose_sets.signature(C)
        before = snapshot()
        assert bpy.ops.ed.undo_push(message='Before pose quick creation') == {'FINISHED'}
        assert runtime.dispatch(C, sets.CREATE) == {'FINISHED'}
    yield from settle()
    with override():
        after = snapshot()
        print('QUICK_CREATED', after, flush=True)
        new = after[1][PRIMARY]['groups'][-1]
        assert new[0] and new[1] == ('Keep',)
        expected = dict(before[1])
        expected[PRIMARY] = dict(expected[PRIMARY], groups=expected[PRIMARY]['groups'] + (new,))
        assert after == (PRIMARY, expected)
        privacy()
    yield from history(before, after, owner)
    passed('direct creation, native data, undo and redo')


def linked_case():
    with override():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        data = C.scene.objects[PRIMARY].data
        path = ROOT / 'library.blend'
        bpy.data.libraries.write(str(path), {data})
        with bpy.data.libraries.load(str(path), link=True) as (_, output):
            output.armatures = [data.name]
        owner = bpy.data.objects.new(LINKED, output.armatures[0])
        C.scene.collection.objects.link(owner)
        C.view_layer.update()
        assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
        C.scene.objects[TWIN].select_set(True)
        owner.select_set(True)
        C.view_layer.objects.active = owner
        assert bpy.ops.object.mode_set(mode='POSE') == {'FINISHED'}
        group(owner, 'Target')
        owner.active_selection_set = 0
        owner.data.bones.active = owner.data.bones['Keep']
        for pb in owner.pose.bones:
            pb.select = pb.name == 'Keep'
        assert owner.data.library and not pose_sets.writable(C)
        assert C.selected_pose_bones_from_active_object
        before = snapshot()
        assert runtime.dispatch(C, sets.CREATE) == {'CANCELLED'} and snapshot() == before
    yield from settle()
    yield from popup('linked')
    yield from first()
    with override():
        verify_target(before, {'Keep', 'Target'})
    passed('linked armature inspect and recall, creation blocked')


def suite():
    global win, initial_history
    win = C.window
    C.preferences.view.language = LANGUAGE
    C.preferences.view.use_translate_interface = LANGUAGE == 'zh_HANS'
    yield from settle(18)
    with override():
        assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
        initial_history = runtime.recent.items()
        fixture()
    yield from settle(18)
    yield from select_cases()
    yield from create_cases()
    yield from linked_case()


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        print('POSE_QUICK_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=.9)
