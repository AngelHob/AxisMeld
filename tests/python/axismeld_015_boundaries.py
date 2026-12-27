# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Extra native point-data boundaries. AXISMELD_015_BOUNDARIES selects comma-separated cases."""

import importlib.util
import json
from math import isfinite
import os
from pathlib import Path
import sys
import tempfile
import traceback

import bmesh
import bpy
from mathutils import Vector


def helpers():
    path = Path(__file__).resolve().with_name('axismeld_015_keys.py')
    spec = importlib.util.spec_from_file_location('axismeld_015_keys', path)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


K = helpers()
C = bpy.context
OUT = Path(tempfile.mkdtemp(prefix='boundaries015-', dir=K.ART))
K.OUT = OUT
CHECK = bpy.ops.mesh.axismeld_check_point_data
EXTRUDE = bpy.ops.mesh.axismeld_extrude_faces


def preflight():
    assert CHECK.poll()
    assert CHECK('EXEC_DEFAULT') == {'FINISHED'}


def leave():
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def unknown():
    K.prepare('face', 'parent')
    valid = K.edit_snapshot()
    preflight()
    K.identical(valid, K.edit_snapshot())
    me = C.edit_object.data
    bm = bmesh.from_edit_mesh(me)
    shell = next(part for part in K.components(valid)
                 if not any(valid['points'][i][3] for i in part))
    edge = next(e for e in bm.edges if all(v.index in shell for v in e.verts))
    _, cut = bmesh.utils.edge_split(edge, edge.verts[0], .375)
    assert not cut.select
    bmesh.update_edit_mesh(me)
    del bm, edge, cut, _
    split = K.edit_snapshot()
    assert len(split['points']) == 25 and len(split['edges']) == 37
    assert split['meta'] == valid['meta'] and split['meta'][-2]
    assert sorted(map(len, K.components(split))) == [8, 8, 9]
    assert [f for f in split['faces'] if f[1]] == [f for f in valid['faces'] if f[1]]
    for op, args in ((CHECK, {}), (EXTRUDE, K.OPS['face'][1])):
        assert op.poll(), op.idname()
        assert op('EXEC_DEFAULT', **args) == {'CANCELLED'}, op.idname()
        K.identical(split, K.edit_snapshot())
        K.record('unknown', 'cancelled', operator=op.idname())
    leave()


UV = ('Archive', 'Editing', 'Render')


def corner_fixture(me):
    for name in UV:
        me.uv_layers.new(name=name, do_init=False)
    me.attributes.new('PointStamp', 'INT', 'POINT')
    me.attributes.new('FaceStamp', 'INT', 'FACE')
    me.attributes.new('CornerStamp', 'FLOAT', 'CORNER')
    for i, item in enumerate(me.attributes['PointStamp'].data):
        item.value = 100 + i
    for i, item in enumerate(me.attributes['FaceStamp'].data):
        item.value = 200 + i
    for i, item in enumerate(me.attributes['CornerStamp'].data):
        item.value = (i + 1) / 128
    for j, name in enumerate(UV):
        for i, datum in enumerate(me.uv_layers[name].uv):
            datum.vector = (j + (i + 1) / 128, -j - (i % 13) / 16)
    me.uv_layers.active_index = 1
    me.uv_layers[UV[2]].active_render = True
    me.update()


def corner_state(me):
    assert tuple(me.uv_layers.keys()) == UV
    assert me.uv_layers.active.name == UV[1]
    assert [u.name for u in me.uv_layers if u.active_render] == [UV[2]]
    for name, domain, kind in [('PointStamp', 'POINT', 'INT'), ('FaceStamp', 'FACE', 'INT'),
                               ('CornerStamp', 'CORNER', 'FLOAT')]:
        attr = me.attributes[name]
        assert (attr.domain, attr.data_type) == (domain, kind)
    faces = []
    for f in me.polygons:
        loops = []
        for i in f.loop_indices:
            v = me.loops[i].vertex_index
            uvs = tuple(tuple(me.uv_layers[name].uv[i].vector) for name in UV)
            assert all(isfinite(t) for uv in uvs for t in uv)
            loops.append((me.attributes['PointStamp'].data[v].value,
                          me.attributes['CornerStamp'].data[i].value, uvs))
        # Cyclic loop rotation does not change the face. Reversed winding does.
        face = min(tuple(loops[j:] + loops[:j]) for j in range(len(loops)))
        faces.append((me.attributes['FaceStamp'].data[f.index].value, face))
    return faces


def select_adjacent(me):
    bm = bmesh.from_edit_mesh(me)
    bm.faces.index_update()
    top, = [f for f in bm.faces if f.select]
    side, = [f for e in top.edges for f in e.link_faces if f.normal.x > .99]
    side.select_set(True)
    bmesh.update_edit_mesh(me)
    return {top.index, side.index}


def corners():
    initial = K.prepare('face', 'parent')
    leave()
    me = C.active_object.data
    corner_fixture(me)
    original = corner_state(me)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    edited = select_adjacent(me)
    untouched = [row for i, row in enumerate(original) if i not in edited]
    assert len(untouched) == 16
    preflight()
    assert EXTRUDE('EXEC_DEFAULT', True, thickness=.25, offset=0., divisions=2,
                   keep_faces_together=False) == {'FINISHED'}
    result = K.edit_snapshot()
    assert [len(result[k]) for k in ('points', 'edges', 'faces')] == [40, 68, 34]
    caps = [set(ids) for ids, flag, _ in result['faces'] if flag]
    assert len(caps) == 2 and not caps[0].intersection(caps[1])
    expected = []
    for axis in (0, 2):
        delta = Vector((0., 0., 0.))
        delta[axis] = .25
        expected.append({tuple(v + delta) for v in K.CO if v[axis] == 1})
    actual = [{result['points'][i][0] for i in cap} for cap in caps]
    assert all(cap in actual for cap in expected), actual
    leave()
    assert K.metadata(C.active_object) == initial['meta']
    final = corner_state(C.active_object.data)
    for face in untouched:
        assert final.count(face) == 1, ('unmodified corners', face)
    K.check_mix()
    K.record('corners', 'preserved', faces=len(untouched), uv=UV)


def shift_shell(snapshot):
    target, = [part for part in K.components(snapshot) if len(part) == 20]
    me = C.edit_object.data
    bm = bmesh.from_edit_mesh(me)
    bm.verts.ensure_lookup_table()
    for i in target:
        bm.verts[i].co += K.PENDING
    bmesh.update_edit_mesh(me, destructive=False)
    shifted = K.edit_snapshot()['points']
    for i in target:
        co, keys = shifted[i][:2]
        K.close(Vector(co) - Vector(keys[1]), K.PENDING, ('unflushed shift', i))


def check_repeat(data, meta):
    assert data['meta'] == meta
    assert [len(data[k]) for k in ('points', 'edges', 'faces')] == [44, 76, 38]
    target, = [part for part in K.components(data) if len(part) == 28]
    planned = {}
    for i in range(8):
        p, q, r, weights = K.sample(0, i, 1)
        for level in range(1 if i < 4 else 6):
            delta = Vector((0, 0, level * .125))
            planned[tuple(q + K.PENDING + delta)] = (p + delta, q + K.PENDING + delta,
                                                     r + K.PENDING + delta, weights)
    for i in target:
        if 'layers' in data:
            co, keys, groups, _, _ = data['points'][i]
            K.close(co, keys[1], ('active', i))
        else:
            co, groups = data['points'][i]
            keys = tuple(layer[i] for layer in data['shapes'])
            K.close(co, keys[0], ('mesh Basis', i))
        assert tuple(keys[1]) in planned, ('unexpected level', i, keys[1])
        want = planned.pop(tuple(keys[1]))
        assert [g for g, _ in groups] == [0, 1]
        for label, actual, expected in zip((*K.NAMES, 'weights'),
                                           (*keys, tuple(w for _, w in groups)), want):
            K.close(actual, expected, ('repeat', label, i))
    assert not planned


def repeat():
    with K.view():
        original = K.prepare('face', 'parent')
        assert bpy.ops.ed.undo_push(message='Before repeated extrusion') == {'FINISHED'}
        assert EXTRUDE('EXEC_DEFAULT', True, **K.OPS['face'][1]) == {'FINISHED'}
        first = K.edit_snapshot()
        K.verify(first, 'face', 'parent', original['meta'])
    yield from K.wait()
    with K.view():
        preflight()
        shift_shell(first)
        assert EXTRUDE('EXEC_DEFAULT', True, thickness=.25, offset=0., divisions=2,
                       keep_faces_together=True) == {'FINISHED'}
        second = K.edit_snapshot()
        check_repeat(second, original['meta'])
    for action, snapshot in [('undo', first), ('redo', second)]:
        yield from K.wait()
        with K.view():
            assert getattr(bpy.ops.ed, action)() == {'FINISHED'}
        yield from K.wait()
        with K.view():
            K.identical(snapshot, K.edit_snapshot())
    with K.view():
        leave()
        check_repeat(K.object_snapshot(), original['meta'])
        K.check_mix()
        K.record('repeat', 'verified', sections=[3, 2], shifted_points=20)


SPARSE = ({}, {1: .25}, {}, {0: 0.}, {}, {1: .5}, {0: .375, 1: 0.}, {0: 0.})


def sparse_inputs():
    bpy.ops.object.select_all(action='DESELECT')
    me = bpy.data.meshes.new('SparseWeights')
    me.from_pydata(K.CO, [], K.FACES)
    me.update()
    ob = bpy.data.objects.new('SparseWeights', me)
    C.collection.objects.link(ob)
    ob.select_set(True)
    C.view_layer.objects.active = ob
    for j, name in enumerate(('Pinned', 'Free')):
        group = ob.vertex_groups.new(name=name)
        for i, row in enumerate(SPARSE):
            if j in row:
                group.add([i], row[j], 'REPLACE')
    ob.vertex_groups[0].lock_weight = True
    assert [{g.group: g.weight for g in v.groups} for v in me.vertices] == list(SPARSE)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.mesh.select_mode(type='VERT')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.verts[6].select_set(True)
    bm.normal_update()
    bmesh.update_edit_mesh(me)


def check_sparse(vertices):
    assert C.active_object.data.shape_keys is None
    assert [(g.name, g.lock_weight) for g in C.active_object.vertex_groups] == [
        ('Pinned', True), ('Free', False)]
    assert len(vertices) == 17
    remaining = list(vertices)

    def take(position):
        hits = [i for i, (co, _) in enumerate(remaining) if (co - position).length < K.EPS]
        assert len(hits) == 1, (position, hits)
        return remaining.pop(hits[0])[1]

    tip = K.CO[6] + K.CO[6].normalized() * .3
    for i, old in enumerate(SPARSE):
        actual = take(tip if i == 6 else K.CO[i])
        assert actual == old, ('old membership', i, actual, old)
    for neighbor in (2, 5, 7):
        cut = K.CO[6].lerp(K.CO[neighbor], .125)
        for n in range(3):
            row = take(cut.lerp(tip, n / 3))
            factor = .125 * (1 - n / 3)
            assert set(row) <= {0, 1}
            want = tuple((1 - factor) * SPARSE[6].get(j, 0) +
                         factor * SPARSE[neighbor].get(j, 0) for j in (0, 1))
            K.close(tuple(row.get(j, 0) for j in (0, 1)), want, ('cut', neighbor, n))
    assert not remaining


def sparse():
    sparse_inputs()
    preflight()
    assert bpy.ops.mesh.axismeld_extrude_vertex_faces(
        'EXEC_DEFAULT', True, width=.25, length=.3, divisions=3) == {'FINISHED'}
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    deform = bm.verts.layers.deform.active
    assert not bm.verts.layers.shape.keys()
    check_sparse([(v.co.copy(), dict(v[deform].items())) for v in bm.verts])
    del bm, deform
    leave()
    check_sparse([(v.co.copy(), {g.group: g.weight for g in v.groups})
                  for v in C.active_object.data.vertices])
    K.record('sparse', 'verified', original=8, cuts=9)


CASES = {'unknown': unknown, 'corners': corners, 'repeat': repeat, 'sparse': sparse}


def suite():
    selected = list(dict.fromkeys(
        name.strip() for name in os.environ.get('AXISMELD_015_BOUNDARIES', ','.join(CASES)).split(',')))
    assert selected and set(selected) <= CASES.keys(), selected
    print('BOUNDARIES015_OUTPUT', OUT, flush=True)
    passed = []
    for name in selected:
        K.record(name, 'start')
        try:
            if name == 'repeat':
                yield from repeat()
            else:
                with K.view():
                    CASES[name]()
            with K.view():
                ob = C.active_object
                assert C.mode == 'OBJECT' and ob.name.startswith(('KeyCheck', 'SparseWeights'))
                me = ob.data
                bpy.data.objects.remove(ob, do_unlink=True)
                if not me.users:
                    bpy.data.meshes.remove(me)
                del ob, me
        except Exception:
            K.record(name, 'fail', traceback=traceback.format_exc())
            raise
        K.record(name, 'pass')
        passed.append(name)
        yield from K.wait(2)
    assert passed == selected
    (OUT / 'result.json').write_text(json.dumps(dict(selected=selected, passed=passed)), 'utf8')
    print('AXISMELD_015_BOUNDARIES_PASS', len(passed), flush=True)


if __name__ == '__main__':
    K.steps = suite()
    bpy.app.timers.register(K.tick, first_interval=1.)
