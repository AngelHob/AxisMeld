# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run in an isolated factory background process with the bundled CAD kernel."""

import json
from pathlib import Path
import runpy

import bmesh
import bpy

from axismeld import cad_hotbox, cad_pick, cad_runtime, control_hotbox, hotbox_runtime
from bl_ui import space_axismeld_cad as cad

ctx = bpy.context
OK = {'FINISHED'}
NO = {'CANCELLED'}
profile = runpy.run_path(str(Path(__file__).with_name('axismeld_nurbs_proto.py')))['_profile']


def activate(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    ctx.view_layer.objects.active = obj


def check(shape):
    assert control_hotbox.rmb_domain(ctx) == shape, (ctx.active_object.name, ctx.mode, shape)
    if shape:
        s = hotbox_runtime.snapshot(ctx, include_empty_rmb=ctx.mode == 'OBJECT', include_workflows=False,
                                    component_actions=True, control_shape=shape)
        tree = json.loads(s)
        hotbox_runtime.validate_snapshot(tree)
        internal = next(n for n in tree['menus'] if n['id'] == 'internal')
        ring = next(n for n in internal['children'] if n['id'] == control_hotbox.ROOT)
        slots = {n['direction']: n['command'] for n in ring['children']}
        assert len(slots) == len(ring['children']) and all(v.startswith('control.cad_') for v in slots.values())
        assert slots['W'] == 'control.cad_cv' and slots['NE'] == 'control.cad_object'
        assert slots['E'] == 'control.cad_hull'
        print(shape, ctx.mode, slots, flush=True)


def run(key):
    command = 'control.cad_' + key
    root = control_hotbox.LIST if key == 'cancel' else control_hotbox.ROOT
    return hotbox_runtime.dispatch(ctx, command, polygon_row=root + '.cad_' + key)


def exercise():
    assert bpy.ops.mesh.primitive_cube_add() == OK
    cube = ctx.active_object
    assert cad_runtime.ensure(), cad_runtime.error()
    assert not cad.active(ctx)
    check(None)
    for o in ctx.scene.objects:
        if o.type in {'CAMERA', 'LIGHT'}:
            activate(o)
            check(None)
    hair = bpy.data.objects.new('Hair', bpy.data.hair_curves.new('Hair'))
    ctx.collection.objects.link(hair)
    ctx.view_layer.update()
    activate(hair)
    assert hair.type == 'CURVES'
    check(None)
    activate(cube)
    bpy.ops.curve.primitive_nurbs_curve_add()
    curve = ctx.active_object
    bpy.ops.surface.primitive_nurbs_surface_surface_add()
    surface = ctx.active_object
    for target in (curve, surface):
        activate(target)
        name = 'CAD_' + target.type
        check(name)
        cube.select_set(True)
        check(name)
        ctx.view_layer.objects.active = cube
        check(None)
        ctx.view_layer.objects.active = target
        assert run('cv') == OK and ctx.edit_object == target and cad.active(ctx)
        check(name)
        p = target.data.splines[0].points[0]
        initial = p.co.z
        p.co.z += .25
        target.data.update_tag()
        assert run('object') == OK and ctx.active_object == target and ctx.mode == 'OBJECT'
        assert cube.select_get()
        assert abs(target.data.splines[0].points[0].co.z - initial - .25) < 1e-5 and cad.active(ctx)
        check(name)
        assert bpy.ops.curve.axismeld_cad_mode(enable=False, source=cad._source(ctx)) == OK
    bpy.ops.object.select_all(action='DESELECT')
    guides = [profile(bpy, 'Guide', y) for y in (0, 2)]
    ctx.view_layer.update()
    for guide in guides:
        guide.select_set(True)
    ctx.view_layer.objects.active = guides[0]
    assert bpy.ops.nproto.loft(inputs=json.dumps([[g.name, 'S0'] for g in guides])) == OK
    body = ctx.active_object
    check('CAD_BREP')
    pkg = cad_hotbox.kernel()
    brep = pkg.store.get_brep(body)
    face = brep.faces()[0]
    (u0, v0), (u1, v1) = face.uv_domain()
    guides = cad_pick._isoparms(pkg, body, face, (u0 + u1) / 2, (v0 + v1) / 2)
    assert set(guides) == {'U', 'V'} and all(len(guide) >= 2 for guide in guides.values())
    for _ in range(10):
        assert cad_hotbox.valid_body(body) and 'cv' in cad_hotbox.capabilities(ctx, 'CAD_BREP')
        assert pkg.store.get_brep(body) is brep
    plain = bpy.data.objects.new(body.name + '_copy', body.data.copy())
    ctx.collection.objects.link(plain)
    ctx.view_layer.update()
    activate(plain)
    check(None)
    plain['nproto_brep'] = body['nproto_brep']
    plain['nproto_cage_of'] = body.name
    assert not cad_hotbox.valid_body(plain)
    check(None)
    for prop in (pkg.store.PROP_REV, pkg.pivot.PROP_SIG, pkg.store.PROP_DISP):
        plain[prop] = body[prop]
    plain.data.vertices[0].co.z += 1
    assert not cad_hotbox.valid_body(plain)
    plain.data.vertices[0].co.z -= 1
    for prop in (pkg.store.PROP_REV, pkg.pivot.PROP_SIG, pkg.store.PROP_DISP):
        del plain[prop]
    del plain['nproto_brep']
    del plain['nproto_cage_of']
    activate(body)
    plain.select_set(True)
    check('CAD_BREP')
    ctx.view_layer.objects.active = plain
    check(None)
    ctx.view_layer.objects.active = body
    assert run('cv') == OK and cad.active(ctx)
    check('CAD_CAGE')
    assert run('hull') == OK and tuple(ctx.tool_settings.mesh_select_mode) == (False, True, False)
    assert run('cv') == OK
    mesh = ctx.active_object.data
    bm = bmesh.from_edit_mesh(mesh)
    first = next(iter(bm.verts))
    first.select_set(True)
    initial = first.co.z
    first.co.z += .25
    bmesh.update_edit_mesh(mesh)
    assert run('object') == OK and ctx.active_object == body and ctx.mode == 'OBJECT'
    assert cad.active(ctx) and plain.select_get()
    check('CAD_BREP')
    assert run('cv') == OK
    vertex = next(iter(bmesh.from_edit_mesh(ctx.active_object.data).verts))
    assert abs(vertex.co.z - initial - .25) < 1e-5
    assert run('cancel') == OK and ctx.active_object == body and cad.active(ctx)
    activate(plain)
    check(None)
    assert run('cv') == NO
    activate(curve)
    assert bpy.ops.object.convert(target='MESH') == OK
    assert ctx.active_object.type == 'MESH'
    check(None)
    assert bpy.ops.curve.axismeld_cad_mode(enable=False, source=cad._source(ctx)) == OK
    check(None)


if __name__ == '__main__':
    assert bpy.app.background and bpy.app.factory_startup and not bpy.data.filepath
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    ctx.workspace['axismeld_maya_layout'] = 1
    area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with ctx.temp_override(area=area, region=region):
        exercise()
    print('AXISMELD_CAD_HOTBOX_PASS')
