# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Background regressions for isolated Smart Extrude. Run offline with factory startup."""

import math
from statistics import median
from time import perf_counter

import bmesh
import bpy
from mathutils import Matrix

from axismeld import smart_extrude_geometry as geo


C = bpy.context
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert bpy.app.axismeld_exact_boolean
op = bpy.ops.mesh.axismeld_smart_extrude
mats = [bpy.data.materials.new(name) for name in ('Body', 'Cap')]


def plate(*, second=False, concave=False, whole=False, scale=(1, 1, 1)):
    if C.edit_object:
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    bpy.ops.mesh.primitive_cube_add()
    obj = C.object
    obj.scale = scale
    for mat in mats:
        obj.data.materials.append(mat)
    obj.data.uv_layers.new(name='Second')
    obj.data.uv_layers.active_index = 1
    obj.data.uv_layers[1].active_render = True
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bm = mesh()
    if not whole:
        bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=3, use_grid_fill=True)
    if second:
        bmesh.ops.create_cube(bm, size=2, matrix=Matrix.Translation((0, 0, -3)))
    bm.normal_update()
    for seq in (bm.faces, bm.edges, bm.verts):
        for elem in seq:
            elem.select = False
    for f in bm.faces:
        x, y, z = f.calc_center_median()
        if z > .99 and max(abs(x), abs(y)) < .5 and (not concave or x < 0 or y < 0):
            f.select_set(True)
            f.material_index = 1
            bm.faces.active = f
        for l in f.loops:
            p = l.vert.co
            for i, layer in enumerate(bm.loops.layers.uv.values()):
                l[layer].uv = (p.x * (1 + i) + i, p.y * (1 + i) + i)
    bmesh.update_edit_mesh(obj.data)
    return obj


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def inventory():
    return (tuple(tuple(sorted(x.session_uid for x in getattr(bpy.data, key)))
                  for key in ('scenes', 'objects', 'collections', 'meshes', 'materials')),
            tuple(col.session_uid for col in C.object.users_collection),
            tuple(C.object.data.materials), C.tool_settings.transform_pivot_point,
            tuple(C.tool_settings.mesh_select_mode), C.object.data.uv_layers.active_index)


def check_volume(bm, expected):
    geo._closed(bm)
    assert abs(bm.calc_volume() - expected) < 3e-5, (bm.calc_volume(), expected)


def reject(**kwargs):
    before = inventory(), geo._stamp(mesh())
    assert op(**kwargs) == {'CANCELLED'}, kwargs
    assert before == (inventory(), geo._stamp(mesh()))


def geometry():
    bpy.ops.mesh.primitive_cube_add(location=(0, 0, -1.5))
    neighbor = C.object
    for d, volume, kwargs in (
        (.5, 8.5, {}), (-.5, 7.5, {}), (-3, 6, {}),
        (-6, 12, dict(second=True)), (.5, 8.375, dict(concave=True)),
        (.5, 8.25, dict(scale=(.5, 3, 2))), (.5, 8.25, dict(scale=(-1, 3, 2))),
        (.5, 10, dict(whole=True)),
    ):
        obj = plate(**kwargs)
        before = inventory()
        assert op(distance=d) == {'FINISHED'}, (d, kwargs)
        bm = mesh()
        check_volume(bm, volume)
        assert bm.select_mode == {'FACE'} and before == inventory()
        assert bm.loops.layers.uv.keys() == ['UVMap', 'Second']
        assert len(neighbor.data.polygons) == 6 and tuple(neighbor.location) == (0, 0, -1.5)
        cap = [f for f in bm.faces if f.select]
        assert bool(cap) == (d > -2) and all(f.material_index == 1 for f in cap)
        assert not bm.faces.layers.int.get(geo._CAP)
        if cap:
            assert bm.faces.active in cap
        for f in cap:
            for l in f.loops:
                for i, layer in enumerate(bm.loops.layers.uv.values()):
                    uv = l[layer].uv
                    assert abs(uv.x - (l.vert.co.x * (1 + i) + i)) < 1e-5
                    assert abs(uv.y - (l.vert.co.y * (1 + i) + i)) < 1e-5
        if not kwargs and d == .5:
            walls = [f for f in bm.faces if f.material_index and not f.select]
            assert walls and all(len({tuple(l[layer].uv) for l in f.loops}) >= 3
                                 for f in walls for layer in bm.loops.layers.uv.values())
        bpy.ops.object.mode_set(mode='OBJECT')
        assert obj.data.uv_layers.active_index == 1 and obj.data.uv_layers[1].active_render
        assert not obj.data.validate(verbose=True, clean_customdata=False)


def continuity():
    plate()
    initial = geo._stamp(mesh()), inventory()
    session = geo.Session(C)
    times = []
    for i in range(1, 13):
        start = perf_counter()
        params = (i / 10, .05, .1, 1, 0, 0, 0)
        result = session.solve(C, params)
        times.append(round(1000 * (perf_counter() - start), 3))
        assert session.solve(C, params) is result
        check_volume(result, 8 + i / 10)
    print('Smart Extrude ms per solve', times, 'median', median(times), 'max', max(times))
    for params in ((.5, .1, .1, .8, .15, .05, .05), (0, 0, 0, 1, 0, .2, 0),
                   (.03, 0, 0, 1, 0, .2, .1)):
        last = session.solve(C, params)
        assert any(f.select for f in last.faces)
        if params[0] == 0:
            check_volume(last, 8)
    for params in ((0, .1, 0, 1, 0, .2, 0), (0, 0, 0, 1, 0, 0, 0),
                   (math.nan, 0, 0, 1, 0, 0, 0), (.2, 0, 0, -1, 0, 0, 0)):
        try:
            session.solve(C, params)
        except ValueError:
            assert session.result is last
        else:
            raise AssertionError(params)
    assert initial == (geo._stamp(mesh()), inventory())
    mesh().faces.active.select_set(False)
    try:
        session.commit(C)
    except ValueError:
        check_volume(mesh(), 8)
    else:
        raise AssertionError('changed selection accepted')
    plate()
    try:
        session.commit(C)
    except ValueError:
        check_volume(mesh(), 8)
    else:
        raise AssertionError('changed object accepted')


def invalid():
    obj = plate(whole=True)
    reject(distance=-3)
    reject(distance=1e-9)
    reject(distance=0)
    reject(scale=0)
    obj.scale.z = 0
    C.view_layer.update()
    reject()
    obj.scale.z = 1
    C.view_layer.update()
    copy = obj.copy()
    C.scene.collection.objects.link(copy)
    reject()
    bpy.data.objects.remove(copy, do_unlink=True)
    bm = mesh()
    next(f for f in bm.faces if not f.select).hide_set(True)
    reject()
    bpy.ops.mesh.reveal(select=False)
    bm.faces.layers.int.new('component_membership')
    reject()
    obj = plate()
    bpy.ops.mesh.select_all(action='SELECT')
    reject()
    bpy.ops.mesh.select_all(action='DESELECT')
    reject()
    obj = plate(whole=True)
    bpy.ops.object.mode_set(mode='OBJECT')
    obj.shape_key_add(name='Basis')
    bpy.ops.object.mode_set(mode='EDIT')
    reject()
    plate()
    bm = mesh()
    bmesh.ops.delete(bm, geom=[next(f for f in bm.faces if not f.select)], context='FACES')
    reject()


def guards():
    from contextlib import contextmanager
    from types import SimpleNamespace
    from unittest.mock import patch

    plate()
    before = geo._stamp(mesh()), inventory()
    with patch.object(geo, 'bpy', SimpleNamespace(context=C, app=SimpleNamespace())):
        reject()
    reject(distance=1e20)
    reject(rotation=math.pi)
    reject(tilt_y=math.pi / 2)
    reject(scale=1e8)
    scene = geo._scene

    @contextmanager
    def interrupted():
        with scene() as (tmp, link):
            def fail(mesh):
                link(mesh)
                raise RuntimeError('injected link failure')
            yield tmp, fail

    with patch.object(geo, '_scene', interrupted):
        reject(distance=.25)
    assert before == (geo._stamp(mesh()), inventory())
    mesh().faces.layers.int.new(geo._CAP)
    reject(distance=.25)

    obj = plate(second=True, scale=(1.311, .73, 2.17))
    bm = mesh()
    bmesh.ops.transform(bm, matrix=Matrix.Rotation(.29, 4, 'Z'), verts=list(bm.verts))
    bm.normal_update()
    fixed = sorted(tuple(v.co) for v in bm.verts if v.co.z < -1.5)
    assert op(distance=.37, scale=.82, rotation=.1) == {'FINISHED'}
    assert fixed == sorted(tuple(v.co) for v in mesh().verts if v.co.z < -1.5)
    assert obj.data.uv_layers.active_index == 1

    obj = plate()
    bm = mesh()
    base = next(f for f in bm.faces if f.normal.z < -.9)
    base.edges[0].seam = True
    base.edges[0].smooth = False
    for layer in bm.loops.layers.uv.values():
        for loop in base.loops:
            loop[layer].pin_uv = True
    assert op(distance=.12) == {'FINISHED'}
    bm = mesh()
    assert any(e.seam and not e.smooth for e in bm.edges)
    for layer in bm.loops.layers.uv.values():
        assert sum(l[layer].pin_uv for f in bm.faces for l in f.loops) == 4
    print('AXISMELD_013_EXTRUDE_GUARDS_PASS', flush=True)


def rollback():
    from unittest.mock import patch

    plate()
    bm = mesh()
    bm.select_history.add(bm.faces.active)
    before = geo._stamp(bm), inventory(), tuple(f.index for f in bm.select_history)
    update = bmesh.update_edit_mesh
    calls = []

    def fail_once(*args, **kwargs):
        calls.append(True)
        if len(calls) == 1:
            raise RuntimeError('injected commit failure')
        return update(*args, **kwargs)

    with patch.object(bmesh, 'update_edit_mesh', fail_once):
        assert op(distance=-.75) == {'CANCELLED'}
    assert len(calls) == 2
    assert before == (geo._stamp(mesh()), inventory(), tuple(f.index for f in mesh().select_history))
    print('AXISMELD_013_EXTRUDE_ROLLBACK_PASS', flush=True)


def overlap():
    plate(second=True)
    bm = mesh()
    for v in bm.verts:
        if v.co.z < -1.5:
            v.co.x += .27
            v.co.z += 1.43
    bm.normal_update()
    reject(distance=.3)
    plate(concave=True)
    assert op(distance=.1, tilt_x=.4) == {'FINISHED'}
    bm = mesh()
    interpolation = 0
    for face in bm.faces:
        if not face.select:
            continue
        for l in face.loops:
            interpolation += abs(l.vert.co.z - 1) < 1e-5
            for i, layer in enumerate(bm.loops.layers.uv.values()):
                assert abs(l[layer].uv.x - (l.vert.co.x * (1 + i) + i)) < 1e-5
                assert abs(l[layer].uv.y - (l.vert.co.y * (1 + i) + i)) < 1e-5
    assert interpolation
    plate(second=True, scale=(-.9, .83, 2.4))
    assert op(distance=-14, scale=.86, rotation=.07) == {'FINISHED'}
    assert not any(f.select for f in mesh().faces)
    print('AXISMELD_013_EXTRUDE_INTERSECTION_PASS', flush=True)


overlap()
rollback()
guards()
geometry()
continuity()
invalid()
print('AXISMELD_013_EXTRUDE_PASS', flush=True)
