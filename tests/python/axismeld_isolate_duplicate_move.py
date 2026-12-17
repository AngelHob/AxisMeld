# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe native Duplicate Move completion in two real local views.

Invoke the actual macros with the cursor in the left view. Drive the modal
transform with mouse motion and Enter or Escape. A parent/child pair must
move together before the left override can hide the copies. Inspect the
surviving IDs after Escape instead of assuming it undoes duplication.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('Requires the Windows private desktop runner')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    program = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(program.parent)
    root.mkdir(parents=True)
    script = Path(__file__).resolve()
    cmd = [str(program), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1', '--python',
           str(script)]
    log = root / 'events.log'
    result = run_private(cmd, isolated_environment(root), log, timeout=120)
    text = log.read_bytes()
    with program.open('rb') as stream:
        binary = hashlib.file_digest(stream, 'sha256').hexdigest()
    result.update(binary=binary, script=hashlib.sha256(script.read_bytes()).hexdigest(),
                  passed=(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                          and b'DUPLICATE_MOVE_OK' in text and b'Traceback' not in text
                          and text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text))
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(text[-3500:])
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
from mathutils import Vector

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.view.smooth_view = 0
NEW = 'axismeld_isolate_auto_new'


def settle(n=7):
    for _ in range(n):
        yield


def region(area):
    return next(r for r in area.regions if r.type == 'WINDOW')


def objects():
    return C.view_layer.objects


def selected():
    return {o.session_uid for o in objects() if o.select_get()}


def pick(active, *others):
    wanted = {active, *others}
    for obj in objects():
        obj.select_set(obj in wanted)
    objects().active = active
    assert selected() == {o.session_uid for o in wanted}


def geometry(ob):
    return (ob.name, ob.data.session_uid, ob.parent.session_uid if ob.parent else None,
            tuple(tuple(v.co) for v in ob.data.vertices), tuple(ob.matrix_world.translation))


def ids():
    return {obj.session_uid: obj for obj in objects()}


def suite():
    yield from settle(12)
    win = next(w for w in C.window_manager.windows if not w.parent)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from settle(10)
    assert C.window_manager.keyconfigs.active.name == preset
    initial = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)

    def panel(area):
        return C.temp_override(window=win, area=area, region=region(area))

    with panel(initial):
        assert C.mode == 'OBJECT' and set(objects().keys()) == {'Cube', 'Camera', 'Light'}
        for obj in list(objects()):
            bpy.data.objects.remove(obj, do_unlink=True)
        for name, x in (('Base', -1), ('Detail', 2), ('Reference', 3)):
            assert bpy.ops.mesh.primitive_cube_add(size=.9, location=(x, 0, 0)) == {'FINISHED'}
            objects().active.name = name
        base, child, marker = (objects()[name] for name in ('Base', 'Detail', 'Reference'))
        child.parent = base
        C.scene.tool_settings.use_snap = False
        C.view_layer.update()
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
    yield from settle(12)
    left, right = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)
    for area in (left, right):
        with panel(area):
            if area == left:
                pick(base, child)
            else:
                pick(marker)
            assert bpy.ops.view3d.localview(frame_selected=False, allow_empty=True) == {'FINISHED'}
            view = C.space_data
            view.show_gizmo = False
            view.region_3d.view_rotation = (1, 0, 0, 0)
            view.region_3d.view_perspective = 'ORTHO'
            view.region_3d.view_location = (0, 0, 0)
            view.region_3d.view_distance = 9
            assert getattr(view, NEW)
            setattr(view, NEW, False)
            area.tag_redraw()
    yield from settle()
    with panel(right):
        assert not getattr(C.space_data, NEW)
        setattr(C.space_data, NEW, True)
    yield from settle(10)
    originals = {base.session_uid, child.session_uid}
    others = {marker.session_uid}
    r = region(left)
    x, y = r.x + r.width // 2, r.y + r.height // 2
    assert r.width > 300 and r.height > 260

    def event(kind, value, dx=0, dy=0):
        win.event_simulate(type=kind, value=value, x=x + dx, y=y + dy)

    def modal():
        return [op.bl_idname for op in win.modal_operators if op.bl_idname in {
            'OBJECT_OT_duplicate_move', 'OBJECT_OT_duplicate_move_linked', 'TRANSFORM_OT_translate'}]

    def read(area):
        with panel(area):
            view = C.space_data
            assert C.mode == 'OBJECT' and view.local_view and not view.axismeld_isolate_auto_selected
            assert getattr(view, NEW) == (area == right)
            graph = C.view_layer.depsgraph
            bits = {o.session_uid for o in objects() if o.evaluated_get(graph).local_view_get(view)}
            visible = {o.session_uid for o in objects() if o.visible_get(view_layer=C.view_layer, viewport=view)}
            return bits, visible

    def verify_view(label, expected_modal, added=frozenset()):
        deadline = time.monotonic() + 3
        consecutive = 0
        yield from settle(6)
        while True:
            observed = modal()
            lhs, rhs = read(left), read(right)
            want = originals | added
            # Right-side explicit inclusion may occur during or after the macro.
            ok = lhs == (want, want) and rhs[0] == rhs[1] and others <= rhs[0] <= (others | added)
            ok = ok and observed == expected_modal
            consecutive = consecutive + 1 if ok else 0
            if consecutive >= 3 or time.monotonic() > deadline:
                print(label, 'modal', observed, 'left', lhs, 'right', rhs, 'selected', selected(), flush=True)
                assert consecutive >= 3, (label, observed, expected_modal, lhs, rhs, want, others)
                return
            yield

    yield from verify_view('ready', [])
    for linked, key in ((False, 'RET'), (True, 'ESC')):
        command = 'duplicate_move_linked' if linked else 'duplicate_move'
        expected = ['OBJECT_OT_' + command]
        with panel(left):
            pick(base, child)
        event('MOUSEMOVE', 'NOTHING')
        yield from settle(8)
        before = {uid: geometry(ob) for uid, ob in ids().items()}
        assert not modal()
        with panel(left):
            status = getattr(bpy.ops.object, command)('INVOKE_DEFAULT')
            assert status == {'RUNNING_MODAL'}, (command, status)
        yield from settle(3)
        created = set(ids()) - before.keys()
        assert len(created) == 2, (command, created, modal())
        yield from verify_view(command + ' started', expected, created)
        by_id = ids()
        parent_id, = (uid for uid in created if by_id[uid].parent is None)
        child_id, = created - {parent_id}
        pairs = ((parent_id, base), (child_id, child))

        def check_objects():
            current = ids()
            assert current.keys() == before.keys() | created
            assert all(geometry(current[k]) == v for k, v in before.items())
            assert current[child_id].parent == current[parent_id] and current[parent_id].parent is None
            assert all(not (ob.hide_get() or ob.hide_render or ob.hide_viewport) for ob in current.values())
            offsets = []
            for uid, source in pairs:
                copy = current[uid]
                assert (copy.data == source.data) == linked
                assert geometry(copy)[3] == geometry(source)[3]
                assert set(copy.users_collection) == set(source.users_collection)
                offsets.append(copy.matrix_world.translation - source.matrix_world.translation)
            assert (offsets[0] - offsets[1]).length < 1e-4, offsets
            return offsets[0]

        start = check_objects()
        assert start.length < 1e-4, start
        # Native Translate may temporarily deselect selected descendants.
        assert parent_id in selected() and selected() <= created and objects().active.session_uid == parent_id
        event('MOUSEMOVE', 'NOTHING', 52, 24)
        yield from settle(4)
        event('MOUSEMOVE', 'NOTHING', 100, 61)
        yield from verify_view(command + ' moving', expected, created)
        delta = check_objects()
        print(command, 'world displacement', tuple(delta), flush=True)
        assert delta.length > .05 and abs(delta.z) < 1e-4, delta
        event(key, 'PRESS', 100, 61)
        event(key, 'RELEASE', 100, 61)
        yield from settle(10)
        assert not modal(), (command, modal())
        remaining = set(ids()) - before.keys()
        print(command, key, 'remaining', remaining, flush=True)
        if remaining:
            assert remaining == created, (created, remaining)
            others.update(remaining)
            yield from verify_view(command + ' complete', [])
            final = check_objects()
            target = delta if key == 'RET' else Vector((0, 0, 0))
            assert (final - target).length < 1e-4, (final, target)
            assert selected() == created and objects().active.session_uid == parent_id
        else:
            assert key == 'ESC', command
            yield from verify_view(command + ' rolled back', [])
            assert {uid: geometry(ob) for uid, ob in ids().items()} == before
            assert selected() == originals and objects().active == base


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('DUPLICATE_MOVE_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6)
