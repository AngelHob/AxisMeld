# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""MWK-08: two real viewports, original/evaluated identity, recent targets and data undo."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT)).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
OK = {'FINISHED'}


def wait(count=8):
    for _ in range(count):
        yield


def note(stage, **data):
    with (ART / 'multilive.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **data), ensure_ascii=False), file=stream)
    print('MULTILIVE', stage, flush=True)


def key(obj):
    return obj.session_uid, obj.data.session_uid


def rows(view, history=False):
    raw = view.axismeld_quad_history() if history else view.axismeld_quad_references(validate=True)
    result = []
    for i, row in enumerate(raw.splitlines(), start=int(history)):
        slot, obj, mesh, status, label = row.split(' ', 4)
        assert int(slot) == i and status in {'OK', 'MISSING', 'HIDDEN', 'EDIT', 'UNAVAILABLE'}, raw
        result.append(((int(obj), int(mesh)), status, label))
    if not history:
        assert len(result) == view.axismeld_quad_reference_count()
    return result


def make(name, mesh=None):
    if mesh is None:
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
        mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    C.scene.collection.objects.link(obj)
    return obj


def select(obj):
    for other in list(C.selected_objects):
        other.select_set(False)
    obj.select_set(True)
    C.view_layer.objects.active = obj


def evaluate():
    C.view_layer.update()
    return C.evaluated_depsgraph_get()


def suite():
    win = next(w for w in C.window_manager.windows if not w.parent)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == OK
        yield from wait(24)

    def view(area, kind='WINDOW'):
        region = next(r for r in area.regions if r.type == kind)
        return C.temp_override(window=win, area=area, region=region)

    initial = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    other_ids = {a.as_pointer() for a in win.screen.areas if a != initial}
    with view(initial):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == OK
    yield from wait(12)
    left, right = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D' and a.as_pointer() not in other_ids),
                         key=lambda a: a.x)
    if os.environ.get('AXISMELD_014_UNDO_ONLY') == '1':
        with view(left):
            first = make('First')
            shared = make('Second', first.data)
            spare = make('Spare')
            evaluate()
        with view(right):
            assert C.space_data.axismeld_quad_reference_add(*key(spare))
        yield from check_undo(view, left, right, shared, spare)
        return
    with view(left):
        v = C.space_data
        assert rows(v) == rows(v, True) == []
        static = make('Single Live')
        first = make('First')
        shared = make('Second', first.data)
        modified = make('Evaluated')
        modified.modifiers.new('Solidify', 'SOLIDIFY').thickness = .1
        spare = make('Spare')
        empty = make('Empty', bpy.data.meshes.new('Empty'))
        graph = evaluate()
        assert len(modified.evaluated_get(graph).data.polygons) > len(modified.data.polygons)
        select(static)
        assert bpy.ops.view3d.axismeld_live() == OK
        static.select_set(False)
        evaluate()
        assert v.axismeld_live_reference() == v.axismeld_live_object() == static
        live = v.axismeld_live_history()
        assert live and not rows(v)
        select(first)
        assert v.axismeld_quad_reference_add(*key(first))
        assert first.select_get() and not v.axismeld_quad_reference_add(*key(first))
        assert v.axismeld_quad_reference_add(*key(shared))
        assert v.axismeld_quad_reference_add(*key(modified))
        assert not v.axismeld_quad_reference_add(*key(empty))
        assert not v.axismeld_quad_reference_add(first.session_uid, modified.data.session_uid)
        assert v.axismeld_quad_reference_at(-1) is None and v.axismeld_quad_reference_at(3) is None
        assert v.axismeld_quad_reference() == v.axismeld_live_object() == static
        assert v.axismeld_live_history() == live
        assert [v.axismeld_quad_reference_at(i) for i in range(3)] == [first, shared, modified]
        first.name = '模型 甲\n\t\u2028' + '绘制' * 18
        expected = first.name.replace('\n', ' ').replace('\t', ' ').replace('\u2028', ' ')
        assert rows(v)[0] == (key(first), 'OK', expected)
        note('selected-shared-evaluated-legacy', rows=rows(v))
    with view(left, 'HEADER'):
        assert C.space_data.axismeld_quad_reference_count() == 3
        assert len(C.space_data.axismeld_quad_references(validate=False).splitlines()) == 3
    with view(right):
        peer = C.space_data
        assert rows(peer) == rows(peer, True) == []
        assert not v.axismeld_quad_references_clear() and v.axismeld_quad_reference_count() == 0
        assert peer.axismeld_quad_reference_add(*key(spare))
        assert peer.axismeld_quad_reference_at(0) == spare
        assert not peer.axismeld_quad_reference_active() and not peer.axismeld_live_history()
        assert peer.axismeld_live_object() is None and peer.axismeld_live_reference() is None
    with view(left):
        assert v.axismeld_quad_reference_count() == 3
        shared.hide_set(True)
        evaluate()
        assert rows(v)[1][1] == 'HIDDEN' and v.axismeld_quad_reference_at(1) is None
        assert v.axismeld_quad_reference_count() == 3
        shared.hide_set(False)
        evaluate()
        select(first)
        assert bpy.ops.object.mode_set(mode='EDIT') == OK
        evaluate()
        assert [row[1] for row in rows(v)] == ['EDIT', 'EDIT', 'OK']
        assert v.axismeld_quad_reference_add(*key(spare))
        assert v.axismeld_quad_references_add_selected() == -1
        assert bpy.ops.object.mode_set(mode='OBJECT') == OK
        evaluate()
        assert v.axismeld_quad_reference_remove(3, *key(spare))
        assert not v.axismeld_quad_reference_remove(0, *key(shared))
        assert not v.axismeld_quad_reference_remove(1, *key(first))
        previous = key(modified)
        old_name = modified.name
        bpy.data.objects.remove(modified, do_unlink=True)
        impostor = make(old_name)
        evaluate()
        assert key(impostor) != previous and rows(v)[2] == (previous, 'MISSING', '')
        assert not v.axismeld_quad_reference_remove(2, *key(impostor))
        assert v.axismeld_quad_reference_remove(2, *previous)
        assert [r[0] for r in rows(v)] == [key(first), key(shared)]
        assert v.axismeld_quad_references_clear() and not v.axismeld_quad_references_clear()
        assert v.axismeld_quad_reference() == static and v.axismeld_live_object() == static
        assert v.axismeld_live_history() == live
        note('two-views-hidden-edit-shared-delete-same-name', history=rows(v, True))
        group = [make(f'{i:02d} ' + '多字节参考' * 10, spare.data) for i in range(33)]
        evaluate()
        nonmesh = bpy.data.objects.new('Skip helper', None)
        C.scene.collection.objects.link(nonmesh)
        evaluate()
        select(group[0])
        assert v.axismeld_quad_reference_add(*key(group[0]))
        group[2].select_set(True)
        group[1].select_set(True)
        nonmesh.select_set(True)
        empty.select_set(True)
        unchanged = rows(v), rows(v, True)
        assert v.axismeld_quad_references_add_selected() == -1
        assert (rows(v), rows(v, True)) == unchanged
        empty.select_set(False)
        order = [key(o) for o in C.view_layer.objects if o in (group[1], group[2])]
        assert v.axismeld_quad_references_add_selected() == 2
        assert [row[0] for row in rows(v)] == [key(group[0]), *order]
        assert v.axismeld_quad_references_add_selected() == 0
        assert all(o.select_get() for o in (nonmesh, *group[:3]))
        for obj in group[3:]:
            obj.select_set(True)
        unchanged = rows(v), rows(v, True)
        assert v.axismeld_quad_references_add_selected() == -1
        assert (rows(v), rows(v, True)) == unchanged
        assert v.axismeld_quad_references_clear()
        select(static)
        static.select_set(False)
        note('batch-ineligible-duplicate-mixed-order-overflow', added=2)
        for obj in group[:32]:
            assert v.axismeld_quad_reference_add(*key(obj))
        assert not v.axismeld_quad_reference_add(*key(group[32]))
        assert rows(v) == [(key(obj), 'OK', obj.name) for obj in group[:32]]
        assert rows(v, True) == [(key(obj), 'OK', obj.name) for obj in group[31:23:-1]]
        assert v.axismeld_quad_references_clear()
        assert not v.axismeld_quad_restore(1, *key(group[30]))
        assert v.axismeld_quad_restore(2, *key(group[30]))
        assert not v.axismeld_quad_restore(2, *key(group[30]))
        assert v.axismeld_quad_reference_at(0) == group[30] and rows(v, True)[0][0] == key(group[30])
        assert len(rows(v, True)) == 8
        assert v.axismeld_quad_references_clear()
        note('capacity-and-recent', maximum=len(group)-1, history=rows(v, True))
    yield from check_undo(view, left, right, shared, spare)


def check_undo(view, left, right, shared, spare):
    with view(left):
        v = C.space_data
        shared_key = key(shared)
        peer_key = key(spare)
        assert v.axismeld_quad_reference_add(*shared_key)
        assert bpy.ops.ed.undo_push(message='Multi Live original data') == OK
        shared.data = shared.data.copy()
        evaluate()
        assert rows(v) == [(shared_key, 'MISSING', '')]
        assert bpy.ops.ed.undo_push(message='Multi Live replaced data') == OK
        assert bpy.ops.ed.undo() == OK
    yield from wait()
    with view(left):
        evaluate()
        current = C.space_data
        assert rows(current) == [(shared_key, 'OK', 'Second')]
        assert key(current.axismeld_quad_reference_at(0)) == shared_key
        assert rows(current, True)[0] == (shared_key, 'OK', 'Second')
        assert bpy.ops.ed.redo() == OK
    yield from wait()
    with view(left):
        evaluate()
        assert rows(C.space_data) == [(shared_key, 'MISSING', '')]
        assert rows(C.space_data, True)[0] == (shared_key, 'MISSING', '')
        assert C.space_data.axismeld_quad_reference_remove(0, *shared_key)
    with view(right):
        evaluate()
        assert rows(C.space_data) == [(peer_key, 'OK', 'Spare')]
    note('undo-redo-other-view-preserved')
    with view(left):
        assert bpy.ops.ed.undo() == OK
    yield from wait()
    with view(left):
        evaluate()
        assert rows(C.space_data) == []
        assert rows(C.space_data, True)[0] == (shared_key, 'OK', 'Second')
        assert C.space_data.axismeld_quad_restore(1, *shared_key)
        assert rows(C.space_data) == [(shared_key, 'OK', 'Second')]
    note('recent-only-undo-restore')
    print('AXISMELD_014_MULTILIVE_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
