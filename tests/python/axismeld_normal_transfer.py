# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with Blender -b --factory-startup --offline-mode in a disposable profile."""
import bpy
from mathutils import Vector

assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
from axismeld import normal_transfer as nt
from axismeld.normal_corner_data import read_normals, write_normals

ctx = bpy.context
points = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
polys = [(0, 1, 2), (0, 2, 3)]


def mesh(name, pts=points, faces=polys):
    data = bpy.data.meshes.new(name)
    data.from_pydata(pts, [], faces)
    ob = bpy.data.objects.new(name, data)
    ctx.collection.objects.link(ob)
    data.update()
    return ob


def uv(obj, delta=0.0):
    layer = obj.data.uv_layers.active or obj.data.uv_layers.new(name='Map')
    for loop, value in zip(obj.data.loops, layer.uv):
        x, y = obj.data.vertices[loop.vertex_index].co.xy
        value.vector = (x + delta, y)


def select(*objects):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:
        ob.select_set(True)
    ctx.view_layer.objects.active = objects[-1]
    ctx.view_layer.update()


def equal(v, expected):
    assert (Vector(v) - Vector(expected).normalized()).length < 1e-4, (v, expected)


def reject(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    raise AssertionError(('expected refusal', function, args))


def shape(o):
    return tuple(tuple(v.co) for v in o.data.vertices), tuple(tuple(p.vertices) for p in o.data.polygons)


src, dst = mesh('source'), mesh('destination')
original = (shape(src), shape(dst))
left = Vector((1, 0, 1)).normalized()
right = Vector((0, 1, 1)).normalized()
write_normals(src, {(i, j): (left, right)[i] for i in range(2) for j in range(3)})
select(src, dst)
reject(nt.transfer, ctx, 'UV')
assert nt.HISTORY not in dst and not read_normals(dst)[1]
assert nt.transfer(ctx, 'WORLD') == (6, 6)
values, locks = read_normals(dst)
equal(values[0, 0], left)
equal(values[1, 0], right)
assert len(locks) == 6
# The nearest triangle may be sampled in the interior, not only at source vertices.
small = mesh('subtriangle', [(0.5, 0.25, 0), (0.75, 0.25, 0), (0.75, 0.5, 0)], [(0, 1, 2)])
write_normals(src, {(0, 1): right})
select(src, small)
assert nt.transfer(ctx, 'WORLD') == (3, 3)
equal(read_normals(small)[0][0, 0], left * .75 + right * .25)
write_normals(src, {(0, 1): left})
uv(src)
uv(dst)
src.scale = (1, 2, 3)
dst.scale = (-2, 1, 1)
dst.location.x = 20
select(src, dst)
assert nt.transfer(ctx, 'UV') == (6, 6)
values = read_normals(dst)[0]
equal(values[0, 0], (-2, 0, 1/3))
equal(values[1, 0], (0, .5, 1/3))
select(dst)
src.name = 'renamed'
assert nt.transfer(ctx, 'UV') == (6, 6)
uv(dst, 8.0)
reject(nt.transfer, ctx, 'UV')
assert values == read_normals(dst)[0]
uv(dst)
dst['untouched'] = 'keep'
existing = dst.modifiers.new('keep', 'BEVEL')
nt.clear_history(dst)
assert nt.HISTORY not in dst and dst['untouched'] == 'keep' and dst.modifiers[0] == existing
assert values == read_normals(dst)[0]
reject(nt.transfer, ctx, 'UV')
reject(nt.clear_history, dst)
select(src, dst)
dst[nt.HISTORY] = 'existing user value'
reject(nt.transfer, ctx, 'WORLD')
assert dst[nt.HISTORY] == 'existing user value'
del dst[nt.HISTORY]
# A malformed history from a custom/earlier file cannot break menu drawing
# or be overwritten on the next transfer.
dst[nt.HISTORY] = {'format': nt._RECORD, 'source': src, 'space': [123, 456]}
assert nt.reason(ctx, 'WORLD') == 'A different custom property uses the normal transfer history name'
reject(nt.transfer, ctx, 'WORLD')
assert list(dst[nt.HISTORY]['space']) == [123, 456]
dst[nt.HISTORY] = {'format': nt._RECORD, 'source': 'some custom data', 'space': 'UV'}
reject(nt.clear_history, dst)
assert dst[nt.HISTORY]['source'] == 'some custom data'
del dst[nt.HISTORY]
assert nt.transfer(ctx, 'UV') == (6, 6)
select(dst)
ctx.collection.objects.unlink(src)
assert nt.reason(ctx, 'UV')
reject(nt.transfer, ctx, 'UV')
assert read_normals(dst)[0] == values
ctx.collection.objects.link(src)
nt.clear_history(dst)
select(src, dst)
dst.scale.z = 0
ctx.view_layer.update()
reject(nt.transfer, ctx, 'WORLD')
dst.scale.z = 1
ctx.view_layer.update()
copy = dst.copy()
ctx.collection.objects.link(copy)
copy.select_set(False)
reject(nt.transfer, ctx, 'UV')
assert not nt.HISTORY in dst and values == read_normals(dst)[0]
assert original == (shape(src), shape(dst))
equal(read_normals(src)[0][0, 0], left)
# Face-local mirrored directions. Two adjacent faces share a vertex on both sides.
sides = [(x + 1, y, z) for x, y, z in points]
sym = mesh('mirror', sides + [(-x, y, z) for x, y, z in sides],
           polys + [(6, 5, 4), (7, 6, 4)])
select(sym)
write_normals(sym, {(0, 0): left, (1, 0): right})
assert nt.mirror(ctx, 'X', False) == 2
v, keys = read_normals(sym)
assert keys == {(0, 0), (1, 0), (2, 2), (3, 2)}
equal(v[2, 2], (-1, 0, 1))
equal(v[3, 2], right)
assert nt.mirror(ctx, 'X', True) == 2
assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
bpy.ops.mesh.select_all(action='SELECT')
assert nt.mirror(ctx, 'X', False) == 2
assert ctx.mode == 'EDIT_MESH'
bpy.ops.mesh.select_all(action='DESELECT')
reject(nt.mirror, ctx, 'X', False)
bpy.ops.object.mode_set(mode='OBJECT')
degenerate = mesh('bad', [(0, 0, 0)] * 3, [(0, 1, 2)])
select(degenerate, sym)
reject(nt.transfer, ctx, 'WORLD')
assert not any('Normal Toolkit Snapshot' in m.name for m in bpy.data.meshes)
print('AXISMELD_NORMAL_TRANSFER_PASS')
