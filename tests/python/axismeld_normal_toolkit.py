# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated factory CPU checks. The modal picker is exercised in the separate event runner."""
from contextlib import contextmanager
from math import pi
from unittest.mock import patch

import bmesh
import bpy
from mathutils import Vector

from axismeld import face_corners, normal_toolkit as tools

ctx = bpy.context


@contextmanager
def picker():
    # Only stub the interactive hand-off. All BMesh, attribute and normal operations
    # (including resolving the two sides of the same vertex) are real.
    selected = [None]

    def choose(context, pairs):
        assert context == ctx
        selected[0] = frozenset(pairs)
        return True

    with patch.object(face_corners, 'selected_loops', lambda c: selected[0], create=True), \
            patch.object(face_corners, 'set_loops', choose, create=True):
        yield selected


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError('Unsafe or stale edit was not rejected')


def directions(obj):
    return tools.read_normals(obj)[0]


def assert_same(first, second):
    assert first.keys() == second.keys()
    for k, v in first.items():
        assert (second[k] - v).length < .00001, (k, v, second[k])


def check_dynamic():
    mesh = bpy.data.meshes.new('Dynamic split normals')
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    mesh.update()
    obj = bpy.data.objects.new('Dynamic subject', mesh)
    ctx.collection.objects.link(obj)
    key = (0, 0)
    direction = Vector((1, 0, 0))
    tools.write_normals(obj, {key: direction})
    mesh.vertices[2].co.z = 1
    mesh.update()
    expected = Vector((0, -1, 1)).normalized()
    assert mesh.corner_normals[0].vector == direction
    assert mesh.corner_normals[1].vector.dot(expected) > .99999, 'Unlocked corner kept a stale normal'
    tools.write_normals(obj, {k: direction for k in directions(obj)})
    mesh.vertices[2].co.z = 2
    mesh.update()
    assert all(n.vector == direction for n in mesh.corner_normals)
    # Foreign attributes must not be implicitly converted to an AxisMeld mask.
    for kind, domain, value in [('INT', 'CORNER', 2), ('FLOAT', 'CORNER', 0), ('INT', 'POINT', 0), (None, None, 0)]:
        mesh.attributes.remove(mesh.attributes['axismeld_normal_locked'])
        if kind:
            flag = mesh.attributes.new('axismeld_normal_locked', kind, domain)
            flag.data[0].value = value
        mesh.vertices[2].co.z += 1
        mesh.update()
        assert all(n.vector == direction for n in mesh.corner_normals), (kind, domain)
    flag = mesh.attributes.new('axismeld_normal_locked', 'INT', 'CORNER')
    mesh.vertices[2].co.z = 1
    mesh.update()
    assert all(n.vector.dot(expected) > .99999 for n in mesh.corner_normals)


def check():
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    mesh = bpy.data.meshes.new('Two perpendicular faces')
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 2, 0), (0, 2, 0), (0, 0, 1), (1, 0, 1)],
                     [], [(0, 1, 2, 3), (1, 0, 4, 5)])
    mesh.update()
    obj = bpy.data.objects.new('Normal subject', mesh)
    ctx.collection.objects.link(obj)
    bpy.ops.object.select_all(action='DESELECT')
    ctx.view_layer.objects.active = obj
    obj.select_set(True)
    obj.rotation_euler.z = pi / 2
    obj.scale = (2, 1, 3)
    ctx.view_layer.update()
    baseline = directions(obj)
    count = len(bpy.data.meshes)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='EDGE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(mesh)
    edge, = [e for e in bm.edges if e.is_manifold]
    edge.select_set(True)
    geometry = tuple(tuple(v.co) for v in bm.verts)
    with picker() as selected:
        def perform(action):
            tools.perform(ctx, action)
            assert ctx.mode == 'EDIT_MESH' and ctx.edit_object == obj
            assert len(bpy.data.meshes) == count
            assert tuple(tuple(v.co) for v in bmesh.from_edit_mesh(mesh).verts) == geometry

        perform('LONG')
        assert selected[0] == {(0, 0), (0, 1)}
        perform('SHORT')
        assert selected[0] == {(1, 0), (1, 1)}
        perform('SMALL_FACE')
        values, locked = tools.read_normals(obj)
        assert locked == {(0, 0), (0, 1), (1, 0), (1, 1)}
        assert all(values[key].y > .99999 for key in locked)
        perform('LARGE_FACE')
        assert all(directions(obj)[key].z > .99999 for key in locked)
        tools.write_normals(obj, {}, unlock=locked)
        assert_same(directions(obj), baseline)
        first, other = (0, 0), (1, 1)
        selected[0] = frozenset({first})
        for axis in 'XYZ':
            for sign in ('POS', 'NEG'):
                perform(sign + '_' + axis)
                values, locked = tools.read_normals(obj)
                assert locked == {first}
                world = (obj.matrix_world.to_3x3().inverted().transposed() @ values[first]).normalized()
                assert abs(world['XYZ'.index(axis)] - (1 if sign == 'POS' else -1)) < 1e-5
                assert values[other] == baseline[other]
        perform('AWAY')
        before = directions(obj)[first]
        perform('TOWARD')
        assert directions(obj)[first].dot(before) < -.99999
        perform('POS_Z')
        perform('REMEMBER')
        assert selected[0] == frozenset()
        selected[0] = frozenset({other})
        perform('APPLY')
        values, locked = tools.read_normals(obj)
        assert values[first] == values[other] and locked == {first}
        perform('REMEMBER')
        selected[0] = frozenset({first})
        bm = bmesh.from_edit_mesh(mesh)
        v = next(iter(bm.verts))
        v.co.z = .1
        reject(tools.perform, ctx, 'APPLY')
        v.co.z = 0
        perform('UNLOCK')
        assert not tools.read_normals(obj)[1]
        assert_same(directions(obj), baseline)
        selected[0] = frozenset({first, other})
        perform('AVERAGE')
        values, locked = tools.read_normals(obj)
        assert values[first] == values[other] and locked == {first, other}
        selected[0] = frozenset({first})
        perform('UNLOCK')
        values, locked = tools.read_normals(obj)
        assert values[first] == baseline[first] and locked == {other}
        reject(tools.write_normals, obj, {(0, 0): Vector((0, 0, 0))})
        reject(tools.write_normals, obj, {(100, 0): Vector((1, 0, 0))})
        assert_same(directions(obj), values)
        selected[0] = frozenset({other})
        perform('UNLOCK')
        selected[0] = None
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(mesh)
        f = next(iter(bm.faces))
        f.select_set(True)
        bm.faces.active = f
        perform('BEVEL')
        assert directions(obj)[first].y > .99999
        perform('SMOOTH')
        assert .6 < directions(obj)[first].y < .8
        perform('INFLATE')
        assert directions(obj)[first].x < 0
        perform('FLAT')
        assert directions(obj)[first].z > .99999
        perform('FACE_LOOP')
        assert mesh.total_face_sel == 2
        perform('FACE_RING')
        assert mesh.total_face_sel == 1
        for f in bm.faces:
            f.smooth = True
        perform('SOFT')
        assert mesh.total_edge_sel == 1
        perform('HARD')
        assert mesh.total_edge_sel == 6
    bpy.ops.object.mode_set(mode='OBJECT')
    values, locked = tools.read_normals(obj)
    assert locked == {(0, i) for i in range(4)}
    tools.write_normals(obj, {}, unlock=locked)
    assert mesh.attributes.get('custom_normal') is None
    assert mesh.attributes.get('axismeld_normal_locked') is None
    mesh.normals_split_custom_set([(0, 1, 0)] * len(mesh.loops))
    original = directions(obj)
    tools.write_normals(obj, {(0, 0): Vector((0, 0, 1))})
    assert_same(directions(obj), {**original, (0, 0): Vector((0, 0, 1))})
    clone = obj.copy()
    ctx.collection.objects.link(clone)
    reject(tools.write_normals, obj, {(0, 0): Vector((1, 0, 0))})
    assert len(bpy.data.meshes) == count
    check_dynamic()
    print('AXISMELD_NORMAL_TOOLKIT_PASS', flush=True)


if __name__ == '__main__':
    check()
