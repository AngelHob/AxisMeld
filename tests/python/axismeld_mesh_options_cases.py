# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Background geometry and transaction cases. Dialog interaction and undo require a window."""

import argparse
from collections import Counter
from contextlib import contextmanager
import json
import sys
from types import SimpleNamespace

import bmesh
import bpy
from mathutils import Vector

from axismeld import convert_preview, edges_to_curve, make_hole_copy

C = bpy.context


def require(ok, detail):
    if not ok:
        raise AssertionError(detail)


def inventory():
    return tuple(frozenset(item.session_uid for item in group)
                 for group in (bpy.data.objects, bpy.data.meshes, bpy.data.curves))


def output(before, kind):
    objects, meshes, curves = inventory()
    new, = (ob for ob in bpy.data.objects if ob.session_uid not in before[0])
    require(new.type == kind and objects == before[0] | {new.session_uid}, 'Unexpected object change')
    require(meshes == before[1] | ({new.data.session_uid} if kind == 'MESH' else set()) and
            curves == before[2] | ({new.data.session_uid} if kind == 'CURVE' else set()) and
            new.data.users == 1 and new in C.collection.objects[:], 'Unexpected output data or leaked IDs')
    return new


@contextmanager
def fixture(vertices, faces, mode=None, choose=None):
    before = inventory()
    bpy.ops.object.select_all(action='DESELECT')
    mesh = bpy.data.meshes.new('MeshOptionsProbe')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(mesh.name, mesh)
    C.collection.objects.link(obj)
    obj.location = (3, -4, 7)
    obj.scale = (2, 3, 2)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    try:
        if mode:
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_mode(type=mode, use_extend=False)
            bpy.ops.mesh.select_all(action='DESELECT')
            bm = bmesh.from_edit_mesh(mesh)
            for item in (bm.edges if mode == 'EDGE' else bm.faces):
                if choose is None or choose(item):
                    item.select_set(True)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(mesh, destructive=False)
        yield obj
    finally:
        if C.mode == 'EDIT_MESH':
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob in list(bpy.data.objects):
            if ob.session_uid not in before[0]:
                bpy.data.objects.remove(ob, do_unlink=True)
        for group, keep in zip((bpy.data.meshes, bpy.data.curves), before[1:]):
            for item in list(group):
                if item.session_uid not in keep and not item.users:
                    group.remove(item)


def edit_state(obj):
    require(C.mode == 'EDIT_MESH' and C.active_object == C.edit_object == obj and
            tuple(C.selected_objects) == (obj,), 'Source selection or mode changed')
    bm = bmesh.from_edit_mesh(obj.data)
    return (obj.data.session_uid, tuple(map(tuple, obj.matrix_world)), tuple(C.tool_settings.mesh_select_mode),
            tuple((tuple(v.co), v.select, v.hide) for v in bm.verts),
            tuple((tuple(v.index for v in e.verts), e.select, e.hide, e.seam) for e in bm.edges),
            tuple((tuple(v.index for v in f.verts), f.select, f.hide, f.material_index) for f in bm.faces))


def edges():
    # Two internal shared edges and a disconnected ring. The third spoke creates a fork.
    verts = [(x, y, 0) for y in range(3) for x in range(3)] + [(4, 0, 1), (5, 0, 1), (5, 1, 1), (4, 1, 1)]
    faces = [(i, i + 1, i + 4, i + 3) for i in (0, 1, 3, 4)] + [(9, 10, 11, 12)]
    pairs = {(1, 4), (4, 7), (9, 10), (10, 11), (11, 12), (9, 12)}

    def chosen(edge):
        return tuple(sorted(v.index for v in edge.verts)) in pairs

    with fixture(verts, faces, 'EDGE', chosen) as obj:
        original = edit_state(obj)
        world = [obj.matrix_world @ Vector(p) for p in verts]
        for order in (0, 3, 4):
            ids = inventory()
            if not order:
                status = bpy.ops.mesh.axismeld_edges_to_curve('EXEC_DEFAULT', False)
            else:
                op = SimpleNamespace(show_options=True, nurbs=True, order=order, report=print)
                status = edges_to_curve.MESH_OT_axismeld_edges_to_curve._apply(op, C, edges_to_curve._capture(C))
            require(edit_state(obj) == original, 'Curve extraction changed source')
            if order == 4:
                require(status == {'CANCELLED'} and inventory() == ids, 'Short NURBS path partially published')
                continue
            require(status == {'FINISHED'}, status)
            result = output(ids, 'CURVE')
            got = []
            require(sorted((s.use_cyclic_u, len(s.points)) for s in result.data.splines) ==
                    [(False, 3), (True, 4)], 'Wrong spline closure or size')
            for s in result.data.splines:
                require(s.type == ('NURBS' if order else 'POLY'), s.type)
                if order:
                    require(s.order_u == order and s.use_endpoint_u != s.use_cyclic_u and
                            all(p.weight == 1 for p in s.points), 'Wrong order, endpoints or weights')
                chain = []
                for p in s.points:
                    co = result.matrix_world @ Vector(p.co[:3])
                    index, = (i for i, ref in enumerate(world) if (ref - co).length < 1e-5)
                    chain.append(index)
                if s.use_cyclic_u:
                    chain.append(chain[0])
                got.extend(tuple(sorted(ab)) for ab in zip(chain, chain[1:]))
            require(Counter(got) == Counter(pairs), got)
        pairs.add((3, 4))
    with fixture(verts, faces, 'EDGE', chosen) as obj:
        before = inventory(), edit_state(obj)
        require(bpy.ops.mesh.axismeld_edges_to_curve('EXEC_DEFAULT', False) == {'CANCELLED'} and
                (inventory(), edit_state(obj)) == before, 'Fork accepted or source changed')
    return 'edges_to_curve EXEC + NURBS _apply'


def preview():
    with fixture([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [(0, 1, 2, 3)]) as obj:
        mod = obj.modifiers.new('Source', 'SUBSURF')
        mod.levels = 1
        mod.render_levels = 3
        mod.show_render = False
        tag = obj.data.attributes.new('.axm_probe', 'INT', 'POINT')
        tag.data[0].value = 37
        C.view_layer.update()
        require(convert_preview._target(C, False) == obj, 'No eligible preview source')
        op = SimpleNamespace(show_options=True, custom=True, level=2, triangles=True,
                             shading='FLAT', placement='RIGHT')
        ids = inventory()
        stale = convert_preview._stamp(C, obj)
        obj.data.vertices[0].co.x -= .125
        obj.data.update()
        C.view_layer.update()
        original = convert_preview._stamp(C, obj)
        require(stale != original, 'Same-count source edit went undetected')
        # Force the late transaction guard after temporary evaluation and linking.
        try:
            convert_preview._publish(C, obj, op, stale)
        except ValueError:
            pass
        else:
            raise AssertionError('Published with an expired source stamp')
        require(inventory() == ids and C.active_object == obj and tuple(C.selected_objects) == (obj,)
                and convert_preview._stamp(C, obj) == original, 'Rollback left data or changed the source')
        count = convert_preview._publish(C, obj, op, original)
        result = output(ids, 'MESH')
        require(count == len(result.data.polygons) == 32 and len(result.data.vertices) == 25 and
                all(len(p.vertices) == 3 and not p.use_smooth for p in result.data.polygons), count)
        require(result.hide_render and not result.modifiers and C.active_object == result and
                tuple(C.selected_objects) == (result,) and
                min((result.matrix_world @ v.co).x for v in result.data.vertices) >
                max((obj.matrix_world @ v.co).x for v in obj.data.vertices), 'Wrong placement or selection')
        require(convert_preview._stamp(C, obj) == original and obj.data.attributes['.axm_probe'].data[0].value == 37
                and not result.data.attributes.get('.axm_probe'), 'Source or tracking layer changed')
    return 'convert_preview _publish + stale stamp rollback'


def hole():
    outer = [(-2, -2, 0), (2, -2, 0), (2, 2, 0), (-2, 2, 0)]
    inner = [(-1, -1, 2), (1, -1, 2), (1, 1, 2), (-1, 1, 2)]
    cls = make_hole_copy.MESH_OT_axismeld_m3_make_hole_copy
    for tilted in (False, True):
        if tilted:
            inner[1:3] = [(1, -1, 3), (1, 1, 3)]
        with fixture(outer + inner, [(0, 1, 2, 3), (4, 5, 6, 7)], 'FACE') as obj:
            ids, original = inventory(), edit_state(obj)
            op = SimpleNamespace(poll=cls.poll, report=print, _start=make_hole_copy._source(C),
                                 show_options=True, plane='MIDDLE', offset=.25)
            status = cls.execute(op, C)
            require(edit_state(obj) == original, 'Hole changed the source')
            if tilted:
                require(status == {'CANCELLED'} and inventory() == ids, 'Tilted contours published')
                continue
            require(status == {'FINISHED'}, status)
            result = output(ids, 'MESH')
            C.view_layer.update()
            polys = result.data.polygons
            require(result.hide_render and len(polys) == 8 and all(len(p.vertices) == 3 for p in polys)
                    and abs(sum(p.area for p in polys) - 72) < 1e-4, 'Unexpected annulus area or topology')
            coords = [result.matrix_world @ v.co for v in result.data.vertices]
            require(all(abs(v.z - 9.25) < 1e-5 for v in coords), 'Incorrect projection plane or offset')
            bounds = Counter(tuple(sorted(e)) for p in polys for e in p.edge_keys)
            lines = {frozenset(tuple(round(c, 4) for c in coords[i][:2]) for i in e)
                     for e, n in bounds.items() if n == 1}
            expected = {frozenset((3 + 2*x, -4 + 3*y) for x, y, _ in (a, b))
                        for ring in (outer, inner) for a, b in zip(ring, ring[1:] + ring[:1])}
            require(lines == expected, 'Outer or inner boundary missing')
    return 'm3_make_hole_copy execute + tilted rejection'


def main():
    cases = {'edges': edges, 'preview': preview, 'hole': hole}
    parser = argparse.ArgumentParser()
    parser.add_argument('--only', choices=cases, action='append')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    require(bpy.app.background and not bpy.data.filepath and C.mode == 'OBJECT',
            'Use --background --factory-startup in a fresh process')
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(area=area, region=region):
        for name in args.only or cases:
            print('MESH_OPTIONS start', name, flush=True)
            if name == 'edges':
                for cls in edges_to_curve.classes:
                    require(cls.is_registered, 'Missing registered operator ' + cls.bl_idname)
            route = cases[name]()
            print('MESH_OPTIONS ' + json.dumps(dict(case=name, route=route, ok=True)), flush=True)


if __name__ == '__main__':
    main()
