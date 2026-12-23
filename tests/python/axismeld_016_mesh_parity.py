# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run on both the previous and candidate factory build. Compare AXM_KERNEL_RESULTS."""
import json
import time
from types import SimpleNamespace

import bmesh
import bpy
from mathutils import Matrix, Vector
from axismeld import edge_flow, face_corners, mesh_flip, normal_toolkit, normal_transfer
from axismeld import pick_walk, quad_geometry, transform_components

values, timings = {}, {}


def sample(name, function):
    start = time.perf_counter()
    for _ in range(20):
        value = function()
    timings[name] = (time.perf_counter()-start) * 50000
    return value


def vec(p):
    return [round(f, 5) + 0. for f in p]


def run():
    data = bpy.data.meshes.new("Grid")
    data.from_pydata([(x, y, .2*(x == 0)+.1*(x == 1)) for y in range(5) for x in range(-2, 3)],
                     [], [(i, i+1, i+6, i+5) for i in range(20) if i%5 != 4])
    data.update()
    ob = bpy.data.objects.new("Grid", data)
    bpy.context.collection.objects.link(ob)
    bm = bmesh.new()
    bm.from_mesh(data)
    bm.normal_update()
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    bm.faces.index_update()
    for f in bm.faces:
        f.select_set(True)
    edges = [bm.edges.get((bm.verts[i], bm.verts[i+5])) for i in range(2, 20, 5)]
    for name, function in (
        ('flow', lambda: edge_flow.fit_points(bm, edges, .8)),
        ('relax', lambda: quad_geometry.relax_targets({v: .9 for v in bm.verts}, .7)),
        ('flip', lambda: mesh_flip._plan(bm, 0)),
    ):
        result = sample(name, function)
        assert result
        values[name] = sorted((v.index, vec(p)) for v, p in result.items())
    result = sample('walk', lambda: pick_walk._adjacent(bm, edges, True))
    assert result
    values['walk'] = [sorted(v.index for v in e.verts) for e in result]
    loops = {(f.index, i): l for f in bm.faces for i, l in enumerate(f.loops)}
    for action in ('SMOOTH', 'INFLATE', 'FLAT', 'BEVEL'):
        result = sample(action, lambda: normal_toolkit._face_directions(bpy.context, loops, action))
        values[action] = sorted((k, vec(v)) for k, v in result.items())
    result = sample('transfer', lambda: normal_transfer._sample(ob, ob, 'WORLD'))
    values['transfer'] = sorted((k, vec(v)) for k, v in result.items())
    s = SimpleNamespace(grid={(0, 0): [(0, 1), (0, 2)]},
                        visible={(0, 1): (4, 5, 1), (0, 2): (4, 5, 0)}, radius=10., anchor=(3, 3))
    values['pick'] = sample('pick', lambda: face_corners._point(s, (4, 5)))
    assert values['pick'] == (0, 2)
    bm.free()
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(data)
    rows = [(f, tuple(f.verts), tuple(tuple(v.co) for v in f.verts),
             *transform_components._frame(2, f, tuple(f.verts), Matrix.Identity(3))) for f in bm.faces]
    op = SimpleNamespace(x=.25, y=0., z=.1, angle=.08, factor=.95, axis='Z', pivot='CENTER')
    assert transform_components._apply(data, 2, rows, Matrix.Identity(3), op)
    values['transform'] = [vec(v.co) for v in bm.verts]
    print('AXM_KERNEL_RESULTS', json.dumps(values, sort_keys=True))
    print('AXM_KERNEL_MICROSECONDS', json.dumps(timings, sort_keys=True))


if __name__ == '__main__':
    run()
