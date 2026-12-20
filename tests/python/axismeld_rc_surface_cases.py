# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""L04 private R3 host: native PMP copy on a doubly bounded planar surface."""

from time import perf_counter

import bpy
import numpy as np


_SECTORS = 640
_TARGET = 1.5


def _annulus(ctx, bands):
    # Unit radial steps and chords of about 0.79 to 1.41. At this target
    # inner chords qualify for collapse even with the new diagonal length
    # constraint (sqrt(1 + (2 * .80)^2) < 4/3 * target). No initial splits.
    n = _SECTORS
    angle = np.arange(n) * (2 * np.pi / n)
    circle = np.stack((np.cos(angle), np.sin(angle), np.zeros(n)), axis=1)
    points = ((80 + np.arange(bands + 1))[:, None, None] * circle).reshape(-1, 3).astype('f')
    i = np.arange(bands * n)
    j = np.where(i % n == n - 1, i + 1 - n, i + 1)
    tris = np.stack((i, i + n, j + n, i, j + n, j), axis=1).reshape(-1, 3)
    mesh = bpy.data.meshes.new('RC annular surface')
    mesh.from_pydata(points.tolist(), [], tris.tolist())
    mesh.update()
    mesh.materials.append(bpy.data.materials.new('RC annulus source'))
    mesh.uv_layers.new(name='RC UV', do_init=False)
    uv = (points[tris.ravel(), :2] / 320 + .5).astype('f')
    mesh.attributes['RC UV'].data.foreach_set('vector', uv.ravel())
    ids = mesh.attributes.new('RC index', 'INT', 'POINT')
    ids.data.foreach_set('value', np.arange(len(points), dtype='i'))
    obj = bpy.data.objects.new('RC annulus', mesh)
    ctx.collection.objects.link(obj)
    obj.location = (4.5, -2.25, 9)
    obj.scale = (1.5,) * 3
    for item in ctx.selected_objects:
        item.select_set(False)
    obj.select_set(True)
    ctx.view_layer.objects.active = obj
    ctx.view_layer.update()
    return obj, points


def _values(items, prop, width, dtype='i'):
    buf = np.empty(len(items) * width, dtype=dtype)
    items.foreach_get(prop, buf)
    return buf.reshape(-1, width)


def _source(ctx, name):
    obj = ctx.scene.objects[name]
    assert ctx.active_object == obj and ctx.selected_objects == [obj] and ctx.mode == 'OBJECT'
    mesh = obj.data
    return (obj.session_uid, mesh.session_uid, mesh.name, tuple(map(tuple, obj.matrix_world)),
            obj.hide_render, obj.display_type, tuple(c.name for c in obj.users_collection),
            tuple(m.name for m in mesh.materials), tuple(mesh.uv_layers.keys()),
            _values(mesh.vertices, 'co', 3, 'f').tobytes(),
            _values(mesh.edges, 'vertices', 2).tobytes(),
            _values(mesh.loops, 'vertex_index', 1).tobytes(),
            _values(mesh.polygons, 'loop_start', 1).tobytes(),
            _values(mesh.polygons, 'material_index', 1).tobytes(),
            _values(mesh.attributes['RC UV'].data, 'vector', 2, 'f').tobytes(),
            _values(mesh.attributes['RC index'].data, 'value', 1).tobytes())


def _inspect(mesh, reference):
    points = _values(mesh.vertices, 'co', 3, 'f').astype('d')
    assert np.isfinite(points).all() and np.max(np.abs(points[:, 2])) < 1e-5
    starts = _values(mesh.polygons, 'loop_start', 1).ravel()
    assert np.array_equal(starts, np.arange(0, len(mesh.loops), 3))
    tris = _values(mesh.loops, 'vertex_index', 1).reshape(-1, 3)
    assert len(points) - len(mesh.edges) + len(tris) == 0
    xyz = points[tris]
    sides = np.roll(xyz, -1, axis=1) - xyz
    squared = np.sum(sides ** 2, axis=2)
    twice_area = np.cross(sides[:, 0], sides[:, 1])[:, 2]
    quality = 2 * np.sqrt(3) * twice_area / squared.sum(axis=1)
    assert np.all(quality > 1e-6), float(quality.min())

    # Match opposite half-edges by vertex index, then compare the remaining
    # directed segments in exact local coordinates, independent of renumbering.
    a = tris.ravel().astype('int64')
    b = np.roll(tris, -1, axis=1).ravel().astype('int64')
    keys = a * len(points) + b
    assert len(np.unique(keys)) == len(keys)
    boundary = ~np.isin(b * len(points) + a, keys, assume_unique=True, kind='sort')
    actual = {(tuple(points[u]), tuple(points[v])) for u, v in zip(a[boundary], b[boundary])}
    inner, outer = reference[:_SECTORS], reference[-_SECTORS:]
    expected = {(tuple(ring[k]), tuple(ring[(k + step) % _SECTORS]))
                for ring, step in ((inner, -1), (outer, 1)) for k in range(_SECTORS)}
    assert boundary.sum() == len(actual) == 2 * _SECTORS and actual == expected
    return (float(twice_area.sum() / 2), float(squared.sum()), float(squared.max() ** .5),
            float(quality.min()), float(np.median(quality)))


def _exercise(api, limit):
    ctx = bpy.context
    with api['view']():
        assert ctx.mode == 'OBJECT'
        active = ctx.active_object.name if ctx.active_object else None
        selected = [o.name for o in ctx.selected_objects]
        obj, points = _annulus(ctx, 63 if limit else 50)
        name, mesh_name, material = obj.name, obj.data.name, obj.data.materials[0].name
    try:
        yield from api['wait'](4)
        with api['view']():
            op = bpy.ops.mesh.axismeld_uniform_copy
            assert op.poll() and len(points) < 50000
            count = len(obj.data.polygons)
            assert count == (80640 if limit else 64000)
            metrics = _inspect(obj.data, points)
            area, cost, longest = metrics[:3]
            assert area < 80000 * _TARGET ** 2 and cost < 900000 * _TARGET ** 2
            assert longest < 4 / 3 * _TARGET and metrics[3] > .75
            api['log']('RC_REMESH_INPUT', len(points), count, _TARGET, metrics)
            source = _source(ctx, name)
            objects, meshes = set(bpy.data.objects.keys()), set(bpy.data.meshes.keys())
            if not limit:
                assert bpy.ops.ed.undo_push(message='RC annulus baseline') == {'FINISHED'}
            start = perf_counter()
            result = op('EXEC_DEFAULT', True, target_length=_TARGET, iterations=1)
            api['log']('RC_REMESH_EXEC', count, result, round(perf_counter() - start, 4))
            assert result == ({'CANCELLED'} if limit else {'FINISHED'}), result
            ctx.view_layer.update()
            assert _source(ctx, name) == source
            if not limit:
                added, = set(bpy.data.objects.keys()) - objects
                copy = ctx.scene.objects[added]
                mesh = copy.data
                assert set(bpy.data.meshes.keys()) == meshes | {mesh.name} and mesh.name not in meshes
                assert copy.display_type == 'WIRE' and copy.hide_render and not copy.select_get()
                assert copy.users == mesh.users == 1 and copy.matrix_world == obj.matrix_world
                assert not mesh.materials and not mesh.uv_layers and 'RC index' not in mesh.attributes
                assert len(mesh.vertices) < len(points) and len(mesh.polygons) < count
                output = _inspect(mesh, points)
                assert abs(output[0] - area) < area * 1e-6
                api['log']('RC_REMESH_OUTPUT', len(mesh.vertices), len(mesh.polygons),
                           'directed rings', _SECTORS, _SECTORS, output)
                assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from api['wait'](8)
        with api['view']():
            assert set(bpy.data.objects.keys()) == objects and set(bpy.data.meshes.keys()) == meshes
            assert _source(ctx, name) == source
            api['log']('RC_REMESH_SOURCE_INTACT', 'limit' if limit else 'one undo')
    finally:
        # Reacquire by name after Undo. The runner owns only this generated fixture.
        with api['view']():
            if name in bpy.data.objects:
                bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
            for collection, key in ((bpy.data.meshes, mesh_name), (bpy.data.materials, material)):
                if key in collection and not collection[key].users:
                    collection.remove(collection[key])
            for key in selected:
                ctx.view_layer.objects[key].select_set(True)
            ctx.view_layer.objects.active = ctx.view_layer.objects[active] if active else None
            ctx.view_layer.update()


def cases():
    return [('remesh_annulus', lambda api: _exercise(api, False)),
            ('remesh_limit', lambda api: _exercise(api, True))]
