# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One case per fresh background process. Exercise dialog services, not UI or undo."""

import argparse
from contextlib import nullcontext
import json
import sys
from types import MethodType, SimpleNamespace
from unittest.mock import patch

import bmesh
import bpy

from axismeld import boolean_copy_options, color_set_options, combine_options, extrude_options, menubar_runtime

C = bpy.context


def require(condition, detail):
    if not condition:
        raise AssertionError(detail)


class DialogContext:
    """Only replace presentation. Keep the real source, dependencies and operators."""
    window_manager = SimpleNamespace(windows=C.window_manager.windows,
                                     invoke_props_dialog=lambda op, **kwargs: {'RUNNING_MODAL'})

    def __getattr__(self, name):
        return getattr(C, name)


def dialog(cls, **values):
    op = SimpleNamespace(report=print, **values)
    for key in ('_join', 'apply', 'execute'):
        if hasattr(cls, key):
            setattr(op, key, MethodType(getattr(cls, key), op))
    if hasattr(cls, 'allowed'):
        op.allowed = cls.allowed
    status = cls.invoke(op, DialogContext(), None)
    require(status == {'RUNNING_MODAL'}, (cls.bl_idname, status))
    return op


def pair():
    objects = []
    for location in ((0, 0, 0), (.7, .8, .9)):
        bpy.ops.mesh.primitive_cube_add(size=2, location=location)
        objects.append(C.active_object)
    objects[0].select_set(True)
    C.view_layer.objects.active = objects[0]
    C.view_layer.update()
    return objects


def state():
    return (C.active_object.session_uid, len(bpy.data.meshes),
            tuple(sorted((o.session_uid, o.data.session_uid, o.select_get(), tuple(map(tuple, o.matrix_world)),
                          tuple(tuple(v.co) for v in o.data.vertices), tuple(tuple(f.vertices) for f in o.data.polygons))
                         for o in C.scene.objects if o.type == 'MESH')))


def combine():
    a, b = pair()
    cls = combine_options.MESH_OT_axismeld_combine_options
    op = dialog(cls)
    require(op.target == str(a.session_uid) and len(op._choices) == 2, 'Bad default survivor')
    b['Artist'] = 37
    before = state()
    require(op.execute(C) == {'CANCELLED'} and state() == before, 'Accepted stale custom properties')
    op = dialog(cls)
    require(op.target == str(b.session_uid) and len(op._choices) == 1, 'Unprotected custom properties')
    expected = sorted(tuple(round(x, 5) for x in o.matrix_world @ v.co) for o in (a, b) for v in o.data.vertices)
    removed, pivot = a.session_uid, b.matrix_world.copy()
    require(op.execute(C) == {'FINISHED'}, 'Join failed')
    C.view_layer.update()
    require(all(o.session_uid != removed for o in bpy.data.objects) and C.active_object == b and
            tuple(C.selected_objects) == (b,) and b['Artist'] == 37 and b.matrix_world == pivot and
            len(b.data.polygons) == 12, 'Incorrect survivor, pivot or selection')
    require(sorted(tuple(round(x, 5) for x in b.matrix_world @ v.co) for v in b.data.vertices) == expected,
            'World coordinates changed')
    return {'survivor': b.name, 'vertices': len(expected)}


def strip(mode):
    if C.mode == 'EDIT_MESH':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    mesh = bpy.data.meshes.new('TwoQuads')
    mesh.from_pydata([(x, y, 0) for y in range(2) for x in range(3)], [], [(0, 1, 4, 3), (1, 2, 5, 4)])
    mesh.update()
    if mode == 'EDGE':
        attr = mesh.color_attributes.new('Artist', 'BYTE_COLOR', 'CORNER')
        mesh.color_attributes.active_color = attr
    obj = bpy.data.objects.new(mesh.name, mesh)
    C.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type=mode)
    bpy.ops.mesh.select_all(action='SELECT' if mode == 'FACE' else 'DESELECT')
    return bmesh.from_edit_mesh(mesh)


def extrude():
    cls = extrude_options.MESH_OT_axismeld_extrude_options
    C.tool_settings.use_mesh_automerge = False
    result = {}
    for method, distance, count in [('REGION', .5, 6), ('INDIVIDUAL', -.25, 8)]:
        bm = strip('FACE')
        op = dialog(cls, method='AXIS', distance=distance)
        op.axis = 'X'
        before = tuple((tuple(v.co), v.select) for v in bm.verts)
        require(op.execute(C) == {'CANCELLED'} and len(bm.faces) == 2 and len(bm.edges) == 7 and
                tuple((tuple(v.co), v.select) for v in bm.verts) == before, 'Flat extrusion changed mesh')
        op = dialog(cls, method=method, distance=distance)
        require(op.execute(C) == {'FINISHED'}, method)
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        caps = [f for f in bm.faces if all(abs(v.co.z - distance) < 1e-5 for v in f.verts)]
        require(len(caps) == 2 and all(f.select for f in caps) and
                all(f.calc_area() > 1e-6 for f in bm.faces), (method, len(caps)))
        result[method] = len({v for f in caps for v in f.verts})
        require(result[method] == count, result)
    return result


def boolean():
    a, b = pair()
    cls = boolean_copy_options.OBJECT_OT_axismeld_boolean_copy_options
    options = dict(operation='CUT_OUT', reverse=True, solid_display=True)
    stale = dialog(cls, **options)
    b.location.x += .05
    C.view_layer.update()
    before = state()
    require(stale.execute(C) == {'CANCELLED'} and state() == before, 'Stale cutter transform accepted')
    ids = {o.session_uid for o in bpy.data.objects}
    require(dialog(cls, **options).execute(C) == {'FINISHED'}, 'Reversed cut-out failed')
    C.view_layer.update()
    copy, = (o for o in bpy.data.objects if o.session_uid not in ids)
    now = state()
    require(now[0] == before[0] and now[1] == before[1] + 1 and
            tuple(s for s in now[2] if s[0] in ids) == before[2], 'Input or active selection changed')
    require(copy.hide_render and not copy.select_get() and copy.display_type == 'SOLID' and
            copy.matrix_world == b.matrix_world and copy.data.polygons, 'Wrong display or surface role')
    # The retained patch is on the three lower sides of B, inside A, without caps.
    for face in copy.data.polygons:
        points = [copy.matrix_world @ copy.data.vertices[i].co for i in face.vertices]
        require(all(max(map(abs, p)) <= 1.00001 for p in points) and
                any(all(abs(p[k] - (b.location[k] - 1)) < 1e-5 for p in points) for k in range(3)),
                'Wrong surface, cut side or unexpected cap')
    x, y, z = (2 - d for d in b.location)
    area = sum(p.area for p in copy.data.polygons)
    require(abs(area - (x*y + y*z + z*x)) < 1e-4, area)
    return {'area': area, 'surface': b.name, 'cutter': a.name}


def color():
    bm = strip('EDGE')
    layer = bm.loops.layers.color['Artist']
    shared, = (e for e in bm.edges if len(e.link_faces) == 2)
    shared.select_set(True)
    bm.select_flush_mode()
    for i, loop in enumerate(loop for f in bm.faces for loop in f.loops):
        loop[layer] = tuple((base + i) / 255 for base in (5, 34, 90, 170))
    mesh = C.edit_object.data
    bmesh.update_edit_mesh(mesh, destructive=False)

    def samples():
        return [(loop.vert.select, tuple(round(c * 255) for c in loop[layer]))
                for f in bm.faces for loop in f.loops]

    before = samples()
    cls = color_set_options.MATERIAL_OT_axismeld_apply_color_options
    op = dialog(cls, channels=(False, True, False, False), color=(1., 1., 0., 0.))
    require(op.execute(C) == {'FINISHED'}, 'Color assignment failed')
    require(sum(s for s, _ in before) == 4 and samples() ==
            [(s, (r, 255 if s else g, b, a)) for s, (r, g, b, a) in before],
            'Wrong shared-edge corners, alpha or untouched RGB bytes')
    return {'green_only': 4}


def main():
    cases = {'combine': combine, 'extrude': extrude, 'boolean': boolean, 'color': color}
    parser = argparse.ArgumentParser()
    parser.add_argument('--only', choices=cases, required=True)
    key = parser.parse_args(sys.argv[sys.argv.index('--')+1:]).only
    require(bpy.app.background and not bpy.data.filepath and C.mode == 'OBJECT', 'Fresh factory background only')
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(area=area, region=region):
        # Headless startup may have a real window/area pair but no computed pixel dimensions.
        visible = menubar_runtime._visible
        fallback = not (visible(area) and visible(region))
        size = patch.object(menubar_runtime, '_visible', lambda item: item in (area, region) or visible(item))
        print('MESH_DIALOG', key, 'headless_size_override', fallback, flush=True)
        with size if fallback else nullcontext():
            require(menubar_runtime._from_token(C, menubar_runtime.source_token(C), True), 'Missing source')
            evidence = cases[key]()
    print('MESH_DIALOG ' + json.dumps(dict(case=key, ok=True, evidence=evidence)), flush=True)


if __name__ == '__main__':
    main()
