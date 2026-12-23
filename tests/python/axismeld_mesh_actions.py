# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run inside a fresh background AxisMeld process. Repeat --only NAME to select cases."""
import argparse
import json
import sys
import traceback
from array import array
from contextlib import contextmanager
from math import isfinite
from types import SimpleNamespace

import bmesh
import bpy
from mathutils import Vector
from axismeld import bridge_faces, crease_tool, menubar_runtime, modeling_adapter as adapter, wedge_face

C = bpy.context


def require(value, detail):
    if not value:
        raise AssertionError(detail)


def log(**evidence):
    print('MESH_ACTION ' + json.dumps(evidence, sort_keys=True), flush=True)


def strip(n=1):
    return ([(x, y, 0) for y in (0, 1) for x in range(n + 1)],
            [(x, x + 1, x + n + 2, x + n + 1) for x in range(n)])


def cubes(*centers):
    verts, faces = [], []
    for z in centers or (0,):
        start = len(verts)
        verts.extend((x, y, z + h) for h in (-1, 1)
                     for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
        sides = [(i, j, j + 4, i + 4) for i, j in ((0, 1), (1, 2), (2, 3), (3, 0))]
        faces.extend(tuple(start + i for i in loop) for loop in [(3, 2, 1, 0), (4, 5, 6, 7), *sides])
    return verts, faces


def edit():
    return bmesh.from_edit_mesh(C.edit_object.data)


@contextmanager
def fixture(data, mode, indices):
    bpy.ops.object.select_all(action='DESELECT')
    mesh = bpy.data.meshes.new("ActionProbe")
    obj = bpy.data.objects.new("ActionProbe", mesh)
    try:
        mesh.from_pydata(data[0], [], data[1])
        mesh.update()
        C.scene.collection.objects.link(obj)
        obj.select_set(True)
        C.view_layer.objects.active = obj
        C.view_layer.update()
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type=mode)
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = edit()
        seq = {'VERT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[mode]
        for i, item in enumerate(seq):
            if (indices(item) if callable(indices) else i in indices):
                item.select_set(True)
        bm.select_flush_mode()
        bm.normal_update()
        bmesh.update_edit_mesh(mesh, destructive=False)
        yield
        require(C.edit_object == obj and obj.data == mesh, 'Unexpected target change')
    finally:
        if obj.mode == 'EDIT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.data.objects.remove(obj, do_unlink=True)
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)


def stamp():
    bm = edit()
    flags = lambda e: (e.select, e.hide)
    ids = {v: i for i, v in enumerate(bm.verts)}
    return (tuple((tuple(v.co), flags(v)) for v in bm.verts),
            tuple((tuple(ids[v] for v in e.verts), flags(e), e.seam, e.smooth) for e in bm.edges),
            tuple((tuple(ids[v] for v in f.verts), flags(f), f.material_index, f.smooth) for f in bm.faces))


def perform(key, expected, *, closed=False, execute=None, **options):
    if expected is None:
        next(iter(edit().faces)).smooth = True
        before = stamp()
    route = 'adapter'
    if execute:
        route = 'execute'
        result = execute()
    elif options:
        route = 'resolved'
        call = adapter.resolve(C, key)
        result = adapter.operation(call)('EXEC_DEFAULT', False, **(dict(call.kwargs) | options))
    else:
        result = adapter.run(C, key, invoke=False)
    bm = edit()
    counts = tuple(map(len, (bm.verts, bm.edges, bm.faces)))
    log(command=key, route=route, result=sorted(result), counts=counts, expected=expected,
        selected=[sum(e.select for e in seq) for seq in (bm.verts, bm.edges, bm.faces)])
    if expected is None:
        require(result == {'CANCELLED'} and stamp() == before, 'Rejection changed mesh or did not cancel')
        return
    require(result == {'FINISHED'} and counts == expected, (key, result, counts, expected))
    require(all(isfinite(x) for v in bm.verts for x in v.co) and
            all(e.calc_length() > 1e-6 for e in bm.edges) and
            all(f.calc_area() > 1e-7 for f in bm.faces), 'Degenerate output')
    if closed:
        require(all(e.is_manifold and e.is_contiguous for e in bm.edges), 'Open or flipped shell')
    return bm


def extrude():
    key = 'mesh.extrude_vertex_faces'
    with fixture(cubes(), 'VERT', {6}):
        bm = perform(key, (11, 18, 9), closed=True)
        tip, = [v for v in bm.verts if v.select]
        require(abs((tip.co - Vector((1, 1, 1))).length - .2) < 1e-5 and
                len(tip.link_faces) == 3 and all(len(f.verts) == 3 for f in tip.link_faces),
                'Expected three triangles around moved tip')
        require(set(cubes()[0]) - {tuple(v.co) for v in bm.verts} == {(1, 1, 1)}, 'Moved neighbors')
    with fixture(strip(), 'VERT', {0}):
        perform(key, None)


def bevel():
    key = 'mesh.bevel_region_boundary'
    with fixture(cubes(), 'FACE', {1}):
        bm = perform(key, (12, 20, 10), closed=True)
        require(set(cubes()[0][:4]) <= {tuple(v.co) for v in bm.verts}, 'Moved bottom')
        require(sum(f.select and min(v.co.z for v in f.verts) > .9 for f in bm.faces) >= 4,
                'Missing selected top bevel')
    with fixture(strip(), 'FACE', {0}):
        perform(key, None)


def mirror():
    key = 'mesh.mirror_faces'
    for merge in (False, True):
        with fixture(strip(), 'FACE', {0}):
            bm = (perform(key + '.options', (6, 7, 2), merge=True) if merge
                  else perform(key, (8, 8, 2)))
            require(sorted((f.calc_center_median().x, f.select) for f in bm.faces) ==
                    [(.5, False), (1.5, True)], 'Wrong mirror side or selection')
            require(all(f.normal.z > .99 for f in bm.faces) and
                    sum(e.is_manifold for e in bm.edges) == int(merge), 'Wrong winding or seam')
    with fixture(strip(), 'FACE', {0}):
        perform(key + '.options', None, plane='CUSTOM', offset=.5)


def wedge():
    key = 'mesh.wedge_face.options'
    for valid in (True, False):
        with fixture(cubes() if valid else strip(2), 'FACE', {int(valid)}):
            call = adapter.resolve(C, key)
            require(call.operator == 'mesh.axismeld_wedge_face_options', key)
            state = SimpleNamespace(_original=wedge_face._snapshot(C), hinge='0',
                                    angle=60., steps=2, report=print, **dict(call.kwargs))
            require(state._original and state.show_options, 'Missing hinge snapshot')
            hinge = {corner[2] for corner in state._original[3][:2]}
            bm = perform(key, (12, 22, 12) if valid else None, closed=True,
                         execute=lambda: wedge_face.MESH_OT_axismeld_wedge_face_options.execute(state, C))
            if valid:
                cap, = [f for f in bm.faces if f.select]
                require(len(cap.verts) == 4 and hinge <= {tuple(v.co) for v in cap.verts} and
                        sum(v.co.z > 1.0001 for v in bm.verts) == 4 and
                        sum(len(f.verts) == 3 for f in bm.faces) == 4, 'Incorrect hinge fan')


def bridge():
    key = 'mesh.bridge_faces'
    with fixture(cubes(-2, 2), 'FACE', {1, 6}):
        bm = perform(key, (16, 28, 14), closed=True)
        spans = [f for f in bm.faces if {v.co.z for v in f.verts} == {-1, 1}]
        require(len(spans) == 4 and set(spans) == {f for f in bm.faces if f.select} and
                abs(bm.calc_volume() - 24) < 1e-5, 'Bridge caps or selection incorrect')
    with fixture(cubes(-2, 2), 'FACE', {1, 7}):
        perform(key, None)


def split(ring):
    key = 'selection.ring_split' if ring else 'mesh.connect_components'
    xs = {1} if ring else {0, 1}
    with fixture(strip(3), 'EDGE', lambda e: e.verts[0].co.x == e.verts[1].co.x in xs):
        bm = perform(key, (12, 17, 6) if ring else (10, 13, 4))
        cuts = sorted(tuple(sorted(tuple(v.co) for v in e.verts)) for e in bm.edges if e.select)
        require(cuts == [((x, .5, 0), (x + 1, .5, 0)) for x in range(3 if ring else 1)], cuts)
        require(sum(len(f.verts) == 5 for f in bm.faces) == int(not ring), 'Wrong split scope')
    with fixture(strip(3), 'EDGE', lambda e: any(v.co.length == 0 for v in e.verts)):
        perform(key, None)


def crease():
    for mode, kind, name in [('VERT', 'vertices', 'crease_vert'), ('EDGE', 'edges', 'crease_edge')]:
        with fixture(strip(), mode, {0, 2}):
            key = 'mesh.interactive_crease_' + kind + '.options'
            call = adapter.resolve(C, key)
            domain = dict(call.kwargs)['domain']
            require(call.operator == 'mesh.axismeld_crease_components' and
                    domain == ('POINT' if mode == 'VERT' else 'EDGE'), key)
            token = menubar_runtime.source_token(C)
            source = menubar_runtime._from_token(C, token, True)
            if not source:
                require(min(C.region.width, C.region.height, C.area.width, C.area.height) <= 1,
                        'Unexpected failure to resolve visible source')
            before = stamp()
            for relative, expected in ((False, .625), (True, 1.)):
                captured = crease_tool._capture(C, domain)
                if source:
                    state = SimpleNamespace(_token=token, _state=captured, _tool_state=None, _extend=False,
                                            domain=domain, report=print,
                                            weight=.625, relative=relative, delta=.75,
                                            _reject=lambda context: {'CANCELLED'})
                    result = crease_tool.MESH_OT_axismeld_crease_components.execute(state, C)
                    require(result == {'FINISHED'}, result)
                else:
                    # No UI region in some background builds. Only claim native layer I/O here.
                    _, items, weights = captured
                    require(crease_tool._write(C.edit_object.data, domain, items, weights,
                                               array('f', [expected]) * len(items)), 'Layer write')
                bm = edit()
                seq = bm.verts if mode == 'VERT' else bm.edges
                layer = seq.layers.float[name]
                values = [item[layer] for item in seq]
                require(values == [expected, 0., expected, 0.] and stamp() == before, values)
                log(command=key, route='execute' if source else 'data_only', values=values)


CASES = dict(extrude=extrude, bevel=bevel, mirror=mirror, wedge=wedge, bridge=bridge,
             connect=lambda: split(False), ring=lambda: split(True), crease=crease)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--only', choices=CASES, action='append')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    require(bpy.app.background and not bpy.data.filepath and C.mode == 'OBJECT',
            'Use a fresh background process with --factory-startup')
    for module in (wedge_face, bridge_faces, crease_tool):
        for cls in module.classes:
            if not getattr(cls, 'is_registered', False):
                bpy.utils.register_class(cls)
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    C.workspace['axismeld_maya_layout'] = 1
    C.preferences.view.use_axismeld_blender_ui = False
    C.tool_settings.use_mesh_automerge = False
    results = {}
    log(version=bpy.app.version_string, executable=bpy.app.binary_path, region=[region.width, region.height])
    with C.temp_override(area=area, region=region):
        for name, case in CASES.items():
            if args.only and name not in args.only:
                continue
            log(case=name, phase='start')
            try:
                case()
                results[name] = True
            except Exception:
                traceback.print_exc()
                results[name] = False
            log(case=name, ok=results[name])
    log(results=results)
    if not all(results.values()):
        raise RuntimeError('Failed mesh actions: ' + ', '.join(k for k, ok in results.items() if not ok))


if __name__ == '__main__':
    main()
