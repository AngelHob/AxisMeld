# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop only. AXISMELD_015_KEYS_CASES selects comma-separated cases or groups."""

import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

import bmesh
import bpy
from mathutils import Vector


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert ART.is_relative_to(ROOT)
ART.mkdir(parents=True, exist_ok=True)
OUT = None
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True

OPS = {
    'face': ('axismeld_extrude_faces', dict(thickness=.375, offset=0., divisions=3,
                                         keep_faces_together=True)),
    'tip': ('axismeld_extrude_vertex_faces', dict(width=.25, length=.3, divisions=2)),
    'bevel': ('axismeld_bevel_region_boundary', dict(offset=.125, segments=1, profile=.5)),
}
NAMES = ('Basis', 'Parent', 'Child')
CO = [Vector((x, y, z)) for z in (-1, 1) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
FACES = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5),
         (2, 3, 7, 6), (3, 0, 4, 7)]
FRAMES = {1: (0., 0.), 5: (1., 0.), 9: (1., 1.), 13: (.375, .625)}
EPS = 2.e-6


def view():
    win, = C.window_manager.windows
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=win, area=area, region=region)


def wait(n=5):
    for _ in range(n):
        yield


def record(case, phase, **fields):
    line = json.dumps(dict(case=case, phase=phase, **fields), ensure_ascii=False)
    with (OUT / 'events.jsonl').open('a', encoding='utf8') as f:
        print(line, file=f)
    print('KEYS015', line, flush=True)


def curves(owner):
    ad = owner.animation_data
    if not ad or not ad.action:
        return ()
    return (ad.action.name, ad.action_slot_handle,
            tuple((bag.slot_handle, fc.data_path, fc.array_index, fc.mute,
                   tuple((tuple(k.co), k.interpolation, tuple(k.handle_left), tuple(k.handle_right))
                         for k in fc.keyframe_points))
                  for layer in ad.action.layers for strip in layer.strips
                  for bag in strip.channelbags if bag.slot_handle == ad.action_slot_handle
                  for fc in bag.fcurves))


def metadata(ob):
    me = ob.data
    keys = me.shape_keys
    return (ob.active_shape_key_index, keys.use_relative,
            tuple((k.name, k.relative_key.name, k.lock_shape, k.mute, k.vertex_group,
                   k.slider_min, k.slider_max, k.value) for k in keys.key_blocks),
            tuple((g.name, g.lock_weight) for g in ob.vertex_groups), curves(keys), curves(me))


def edit_snapshot():
    ob = C.edit_object
    bm = bmesh.from_edit_mesh(ob.data)
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.index_update()
    shape = bm.verts.layers.shape
    deform = bm.verts.layers.deform.active
    return dict(meta=metadata(ob), layers=tuple(shape.keys()),
                points=[(tuple(v.co), tuple(tuple(v[layer]) for layer in shape.values()),
                         tuple(sorted(v[deform].items())), v.select, v.hide) for v in bm.verts],
                edges=[(tuple(v.index for v in e.verts), e.select, e.hide) for e in bm.edges],
                faces=[(tuple(v.index for v in f.verts), f.select, f.hide) for f in bm.faces],
                active=bm.faces.active.index if bm.faces.active else -1,
                history=[(type(el).__name__, el.index) for el in bm.select_history])


def object_snapshot():
    ob = C.active_object
    me = ob.data
    return dict(meta=metadata(ob), points=[(tuple(v.co),
                                            tuple(sorted((g.group, g.weight) for g in v.groups)))
                                           for v in me.vertices],
                shapes=[[tuple(p.co) for p in k.data] for k in me.shape_keys.key_blocks],
                edges=[tuple(e.vertices) for e in me.edges],
                faces=[tuple(f.vertices) for f in me.polygons])


def identical(before, after):
    for field in before:
        if before[field] != after[field]:
            a, b = before[field], after[field]
            if isinstance(a, (list, tuple)):
                assert len(a) == len(b), (field, len(a), len(b))
                for i, (x, y) in enumerate(zip(a, b)):
                    assert x == y, (field, i, x, y)
            raise AssertionError((field, a, b))


def close(a, b, label):
    assert len(a) == len(b) and all(abs(x - y) < EPS for x, y in zip(a, b)), (label, a, b)


def sample(shell, corner, active):
    pos = CO[corner] + Vector((0, 0, .00001 if shell == 2 else 0))
    tag = 8 * shell + corner + 1
    d = Vector((tag / 512, (tag % 5) / 128, -tag / 1024))
    e = Vector((-(tag % 7) / 256, tag / 1024, tag / 256))
    basis = pos - d if active else pos
    return (basis, basis + d, basis + d + e, Vector((tag / 32, 1 - tag / 32)))


def prepare(command, variant):
    assert C.mode == 'OBJECT'
    bpy.ops.object.select_all(action='DESELECT')
    C.scene.frame_set(1)
    active = int(variant != 'basis')
    order = [divmod((11 * i + 17) % 24, 8) for i in range(24)]
    rows = [sample(s, v, active) for s, v in order]
    faces = [tuple(order.index((s, v)) for v in face) for s in (1, 2, 0) for face in FACES]
    me = bpy.data.meshes.new('KeyCheck')
    me.from_pydata([r[0] for r in rows], [], faces)
    me.update()
    ob = bpy.data.objects.new('KeyCheck', me)
    C.collection.objects.link(ob)
    ob.select_set(True)
    C.view_layer.objects.active = ob
    for col, name in enumerate(('Upper', 'Lower')):
        group = ob.vertex_groups.new(name=name)
        for i, r in enumerate(rows):
            group.add([i], r[3][col], 'REPLACE')
    ob.vertex_groups[0].lock_weight = True
    _, parent, child = [ob.shape_key_add(name=k, from_mix=False) for k in NAMES]
    child.relative_key = parent
    for i, r in enumerate(rows):
        parent.data[i].co = r[1]
        child.data[i].co = r[2]
    for frame, (a, b) in FRAMES.items():
        parent.value, child.value = a, b
        for key in (parent, child):
            assert key.keyframe_insert(data_path='value', frame=frame)
    if variant == 'point':
        index = order.index((0, 6))
        assert me.vertices[index].keyframe_insert('co', frame=1)
        # A single action can contain both the Mesh and the Key slots.
        actual = [(path, axis) for _, path, axis, *_ in curves(me)[2]]
        assert sorted(actual) == [(f'vertices[{index}].co', axis) for axis in range(3)], actual
    if variant == 'absolute':
        me.shape_keys.use_relative = False
    if variant == 'locked':
        parent.lock_shape = True
    if variant == 'childlock':
        child.lock_shape = True
    if variant == 'cycle':
        parent.relative_key = child
        assert parent.relative_key == child and child.relative_key == parent
    ob.active_shape_key_index = active
    C.scene.frame_set(13)
    assert len(curves(me.shape_keys)[2]) == 2
    baseline = object_snapshot()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    tip = command == 'tip'
    bpy.ops.mesh.select_mode(type='VERT' if tip else 'FACE')
    assert tuple(C.tool_settings.mesh_select_mode) == (tip, False, not tip)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(me)
    bm.verts.ensure_lookup_table()
    if tip:
        elem = bm.verts[order.index((0, 6))]
    else:
        cap = {bm.verts[order.index((0, v))] for v in FACES[1]}
        elem = next(f for f in bm.faces if set(f.verts) == cap)
        bm.faces.active = elem
    elem.select_set(True)
    bm.select_history.add(elem)
    bm.normal_update()
    bmesh.update_edit_mesh(me)
    return baseline


def components(snapshot):
    links = [set() for _ in snapshot['points']]
    for edge in snapshot['edges']:
        u, v = edge[0] if 'layers' in snapshot else edge
        links[u].add(v)
        links[v].add(u)
    unseen = set(range(len(links)))
    parts = []
    while unseen:
        todo = {unseen.pop()}
        visited = set()
        while todo:
            v = todo.pop()
            visited.add(v)
            todo.update(links[v] & unseen)
            unseen.difference_update(todo)
        parts.append(visited)
    return sorted(parts, key=len)


def check_mix():
    for frame, (a, b) in FRAMES.items():
        C.scene.frame_set(frame)
        ob = C.active_object
        basis, parent, child = ob.data.shape_keys.key_blocks
        close((parent.value, child.value), (a, b), ('animated values', frame))
        evaluated = ob.evaluated_get(C.evaluated_depsgraph_get()).data
        assert len(evaluated.vertices) == len(basis.data)
        for i, v in enumerate(evaluated.vertices):
            p, q, r = basis.data[i].co, parent.data[i].co, child.data[i].co
            close(v.co, p + a * (q - p) + b * (r - q), ('mix', frame, i))


PENDING = Vector((.0625, -.125, .03125))


def expected(command, variant):
    active = int(variant != 'basis')
    rows = [sample(0, v, active) for v in range(8)]
    if variant == 'pending':
        rows = [(p, q + PENDING, r + PENDING, w) for p, q, r, w in rows]

    def moved(row, delta):
        p, q, r, w = row
        return p + delta, q + delta, r + delta, w

    def interp(a, b, t):
        return tuple(p.lerp(q, t) for p, q in zip(a, b))

    if command == 'face':
        return rows + [moved(row, Vector((0., 0., n * .125))) for row in rows[4:] for n in (1, 2, 3)]
    if command == 'tip':
        base = rows[6]
        tip = moved(base, CO[6].normalized() * .3)
        rings = []
        for neighbor in (2, 5, 7):
            cut = interp(base, rows[neighbor], .25 / 2.)
            rings.extend([cut, interp(cut, tip, .5)])
        rows[6] = tip
        return rows + rings
    result = rows[:4]
    for i in range(4, 8):
        x, y, _ = CO[i]
        result.append(moved(rows[i], Vector((-.125 * x, -.125 * y, 0))))
        result.append(moved(rows[i], Vector((0, 0, -.125))))
    return result


def verify(snapshot, command, variant, meta):
    assert snapshot['meta'] == meta, (snapshot['meta'], meta)
    active = meta[0]
    editing = 'layers' in snapshot
    small, thin, target = components(snapshot)
    assert len(small) == len(thin) == 8
    points = snapshot['points']
    if editing:
        assert snapshot['layers'] == NAMES, snapshot['layers']
        if command == 'tip':
            assert sum(p[3] for p in points) == 1
            selected, = [i for i, p in enumerate(points) if p[3]]
            assert selected in target
            close(points[selected][0], expected(command, variant)[6][active], 'selected tip')
        else:
            selected = [f for f, flag, _ in snapshot['faces'] if flag]
            assert len(selected) == (1 if command == 'face' else 4), selected
            assert all(set(f) <= target for f in selected)
    else:
        assert [len(k) for k in snapshot['shapes']] == [len(points)] * 3

    def read(i):
        if editing:
            co, keys, groups, _, _ = points[i]
            close(co, keys[active], ('edit co', i))
        else:
            co, groups = points[i]
            keys = [k[i] for k in snapshot['shapes']]
            close(co, keys[0], ('mesh Basis', i))
        assert [g for g, _ in groups] == [0, 1], (i, groups)
        return (*keys, tuple(w for _, w in groups))

    def check(part, rows):
        assert len(part) == len(rows), (len(part), len(rows))
        remaining = list(rows)
        for i in sorted(part):
            actual = read(i)
            # Within this component the analytical positions are distinct by construction.
            matches = [j for j, row in enumerate(remaining)
                       if (row[active] - Vector(actual[active])).length < EPS]
            assert len(matches) == 1, ('geometry', i, actual[active], [r[active] for r in remaining])
            row = remaining.pop(matches[0])
            for name, a, b in zip((*NAMES, 'weights'), actual, row):
                close(a, b, (name, i))

    if max(read(i)[active][2] for i in small) > 1.000005:
        small, thin = thin, small
    for shell, part in enumerate((small, thin), 1):
        check(part, [sample(shell, v, active) for v in range(8)])
    check(target, expected(command, variant))
    counts = {'face': (36, 60, 30), 'tip': (30, 48, 24), 'bevel': (28, 44, 22)}
    assert tuple(len(snapshot[k]) for k in ('points', 'edges', 'faces')) == counts[command]


SUCCESS = ('basis', 'parent', 'pending', 'reorder')
REJECT = ('absolute', 'point', 'locked', 'childlock', 'cycle')


def cases():
    menu = {}
    for command in OPS:
        for variant in SUCCESS + REJECT:
            name = command + '.' + variant
            menu[name] = {name, command, variant, 'success' if variant in SUCCESS else 'reject', 'all'}
    requested = set(os.environ.get('AXISMELD_015_KEYS_CASES', 'all').replace(' ', '').split(','))
    unknown = requested - set.union(*menu.values())
    assert not unknown, ('unknown case', unknown)
    return [name for name, labels in menu.items() if labels & requested]


def run(case):
    command, variant = case.split('.')
    name, args = OPS[command]
    record(case, 'prepare')
    with view():
        original = prepare(command, variant)
        op = getattr(bpy.ops.mesh, name)
        assert op.get_rna_type().identifier == 'MESH_OT_' + name
        if variant in SUCCESS:
            assert bpy.ops.ed.undo_push(message='Before ' + case) == {'FINISHED'}
    yield from wait()
    with view():
        before = edit_snapshot()
        assert before['layers'] == NAMES, before['layers']
        assert before['meta'] == original['meta']
        if variant in REJECT:
            poll = op.poll()
            if poll:
                status = op('EXEC_DEFAULT', True, **args)
                assert status == {'CANCELLED'}, (case, status)
            identical(before, edit_snapshot())
            record(case, 'cancelled' if poll else 'poll_rejected')
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            identical(original, object_snapshot())
            return
        if variant == 'reorder':
            me = C.edit_object.data
            bm = bmesh.from_edit_mesh(me)
            bm.verts.sort(key=lambda v: v.index, reverse=True)
            bm.verts.index_update()
            bmesh.update_edit_mesh(me)
            del bm, me
            assert edit_snapshot()['points'] == before['points'][::-1], 'BMesh permutation'
        if variant == 'pending':
            # No undo_push after this edit. It would flush offsets into the child layer.
            me = C.edit_object.data
            bm = bmesh.from_edit_mesh(me)
            part, = [s for s in components(before) if any(before['points'][i][3] for i in s)]
            bm.verts.ensure_lookup_table()
            for i in part:
                bm.verts[i].co += PENDING
            bmesh.update_edit_mesh(me, destructive=False)
            del bm, me
            probe = edit_snapshot()['points']
            for i in part:
                close(Vector(probe[i][0]) - Vector(probe[i][1][1]), PENDING, ('pending', i))
        record(case, 'execute')
        assert op.poll(), name
        assert op('EXEC_DEFAULT', True, **args) == {'FINISHED'}
        bmesh.update_edit_mesh(C.edit_object.data)
        after = edit_snapshot()
        verify(after, command, variant, original['meta'])
    yield from wait()
    for action, expected_state in [('undo', before), ('redo', after)]:
        record(case, action)
        with view():
            assert getattr(bpy.ops.ed, action)() == {'FINISHED'}
        yield from wait()
        with view():
            identical(expected_state, edit_snapshot())
    record(case, 'object')
    path = OUT / (case + '.blend')
    with view():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        saved = object_snapshot()
        verify(saved, command, variant, original['meta'])
        check_mix()
        identical(saved, object_snapshot())
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False) == {'FINISHED'}
    yield from wait()
    record(case, 'reopen', path=str(path))
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    yield from wait()
    assert Path(bpy.data.filepath).resolve() == path
    with view():
        identical(saved, object_snapshot())
        check_mix()


def suite():
    selected = cases()
    print('KEYS015_OUTPUT', OUT, flush=True)
    passed = []
    for case in selected:
        try:
            yield from run(case)
        except Exception:
            record(case, 'fail', traceback=traceback.format_exc())
            raise
        with view():
            ob = C.active_object
            assert C.mode == 'OBJECT' and ob.name.startswith('KeyCheck')
            me = ob.data
            bpy.data.objects.remove(ob, do_unlink=True)
            if not me.users:
                bpy.data.meshes.remove(me)
            del ob, me
        record(case, 'pass')
        passed.append(case)
        yield from wait(2)
    assert passed and passed == selected
    (OUT / 'result.json').write_text(json.dumps(dict(selected=selected, passed=passed)), 'utf8')
    print('AXISMELD_015_KEYS_PASS', len(passed), flush=True)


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


if __name__ == '__main__':
    OUT = Path(tempfile.mkdtemp(prefix='keys015-', dir=ART))
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1., persistent=True)
