# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use a fresh factory process, --python-exit-code 1 --python this_file."""
import math
import time

import bmesh
import bpy
from bl_ui.space_axismeld_toolkit_modeling import parameters
from mathutils import Vector

ctx = bpy.context
mesh = bpy.ops.mesh
state = ctx.window_manager.axismeld_modeling


def make(coords, edges=(), faces=()):
    if ctx.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    data = bpy.data.meshes.new('Toolkit fixture')
    data.from_pydata(coords, edges, faces)
    data.update()
    ob = bpy.data.objects.new(data.name, data)
    ctx.collection.objects.link(ob)
    bpy.ops.object.select_all(action='DESELECT')
    ctx.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    mesh.select_mode(type='VERT')
    mesh.select_all(action='SELECT')
    bm = bmesh.from_edit_mesh(data)
    bm.verts.ensure_lookup_table()
    return bm


def coords(bm):
    return [v.co.copy() for v in bm.verts]


def check(result):
    assert result == {'FINISHED'}, result


def main():
    chain = [(i, (i % 2) * 0.75, 0) for i in range(7)]
    edges = [(i, i+1) for i in range(6)]
    state.power, state.repeat, state.uniform = 2, 3, True
    bm = make(chain, edges)
    t = time.perf_counter()
    check(mesh.axismeld_edge_smooth(**parameters(state, 'smooth')))
    print('smooth_seconds', time.perf_counter() - t)
    a = coords(bm)
    assert a[0] == Vector(chain[0]) and a[-1] == Vector(chain[-1])
    assert a[1].y < 0.75
    bm = make(chain, edges)
    check(mesh.axismeld_edge_smooth(power=2, repeat=3, uniform=True))
    assert coords(bm) == a
    check(bpy.ops.wm.axismeld_modeling_options(action='reset'))
    assert state.power == state.repeat == 1 and state.uniform
    check(mesh.axismeld_straighten_vertices(endpoints=True, equidistant=True))
    assert all((v.co-Vector((i, 0, 0))).length < 1e-5 for i, v in enumerate(bm.verts))
    check(mesh.axismeld_modeling_capture(target='ENDS'))
    assert {round(state.pos1.x), round(state.pos2.x)} == {0, 6}

    bm = make([(0, 0, 1), (2, 0, 1), (0, 1, 1), (1, 2, 5)])
    bm.verts[3].select_set(False)
    check(mesh.axismeld_modeling_capture(target='POSITION'))
    mesh.select_all(action='SELECT')
    state.mode = 'PLANE'
    check(mesh.axismeld_straighten_vertices(**parameters(state, 'straight')))
    assert all(abs(v.co.z - 1) < 1e-6 for v in bm.verts)
    before = coords(bm)
    assert mesh.axismeld_straighten_vertices(mode='PLANE', pos3=(0, 0, 0)) == {'CANCELLED'}
    assert before == coords(bm)
    check(mesh.axismeld_straighten_vertices(mode='LINE_2D', endpoints=False, axis='Z',
                                            pos1=(0, 0, 0), pos2=(3, 0, 0)))
    assert all(v.co.y == 0 and v.co.z == 1 for v in bm.verts)

    arc = [(math.cos(i*math.radians(35)), math.sin(i*math.radians(35)), 0) for i in range(9)]
    bm = make(arc, [(i, i+1) for i in range(8)])
    check(mesh.axismeld_modeling_capture(target='ANGLE'))
    check(mesh.axismeld_modeling_capture(target='DIAMETER'))
    assert abs(math.degrees(state.angle)-280) < 1e-3 and abs(state.diameter-2) < 1e-4
    mesh.select_all(action='DESELECT')
    bm.verts[3].select_set(True)
    anchor = bm.verts[3].co.copy()
    check(mesh.axismeld_modeling_capture(target='PRIORITY'))
    mesh.select_all(action='SELECT')
    state.angle, state.diameter = math.pi, 4
    check(mesh.axismeld_circle_vertices(**parameters(state, 'circle')))
    assert bm.verts[3].co == anchor
    center = (bm.verts[0].co+bm.verts[8].co)/2
    assert all(abs((v.co-center).length - 2) < 1e-4 for v in bm.verts)
    bm = make(arc, [(i, (i+1) % 9) for i in range(9)])
    check(mesh.axismeld_circle_vertices(diameter=6, regular=True))
    center = sum(coords(bm), Vector())/9
    assert all(abs((v.co-center).length - 3) < 1e-4 for v in bm.verts)

    bm = make([(i, j, 0) for j in range(9) for i in range(9)], faces=[
        (i, i+1, i+10, i+9) for i in range(72) if i % 9 != 8])
    mesh.select_mode(type='EDGE')
    seed = bm.edges.get((bm.verts[40], bm.verts[41]))
    state.loop_jump, state.ring_jump = 1, 0
    assert parameters(state, 'loop')['jump'] != parameters(state, 'ring')['jump']
    for mode in ('LOOP', 'RING'):
        found = []
        for reverse in (True, False):
            mesh.select_all(action='DESELECT')
            seed.select_set(True)
            check(mesh.axismeld_select_loop_ring(mode=mode, repeat=3, jump=1,
                                                 reverse=reverse, max_count=2))
            extra = [e for e in bm.edges if e.select and e != seed]
            assert len(extra) == 1
            mid = lambda e: sum((v.co for v in e.verts), Vector())/2
            delta = mid(extra[0])-mid(seed)
            assert abs(delta[mode == 'RING']) == 2
            found.append(delta)
        assert found[0] == -found[1]
    print('AXISMELD_016_MODELING_PASS')


if __name__ == '__main__':
    main()
