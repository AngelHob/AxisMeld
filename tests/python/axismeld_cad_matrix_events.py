# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run via axismeld_cad_interaction_events.py, AM_CAD_MATRIX=all, curves, surfaces or native."""
import json
import os
from pathlib import Path
import runpy
from time import perf_counter

import bpy
from axismeld import cad_catalog, cad_commands, shelf_config
from bl_ui import space_axismeld_layout as layout, space_axismeld_shelf as shelf


ctx = bpy.context
profile = runpy.run_path(str(Path(__file__).with_name('axismeld_nurbs_proto.py')))['_profile']
ok = {'FINISHED'}


def select(*objects):
    bpy.ops.object.select_all(action='DESELECT')
    ctx.view_layer.update()
    for obj in objects:
        obj.select_set(True)
    ctx.view_layer.objects.active = objects[0]


def sheet(y=0, solid=False, thickness=.2):
    guides = [profile(bpy, 'Guide', y + offset) for offset in (0, 2)]
    select(*guides)
    assert bpy.ops.nproto.loft(inputs=json.dumps([[o.name, 'S0'] for o in guides])) == ok
    if solid:
        assert bpy.ops.nproto.thicken(distance=thickness, symmetric=True) == ok
    assert ctx.active_object.get('nproto_brep')
    return ctx.active_object


def fixture(key, page, *, thickness=.2):
    assert ctx.mode == 'OBJECT'
    for obj in list(ctx.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    ctx.window_manager.axismeld_shelf = page
    if not key.startswith('cad_') or key.startswith('cad_draw_'):
        assert bpy.ops.mesh.primitive_cube_add() == ok
    elif key == 'cad_from_blender_surface':
        assert bpy.ops.surface.primitive_nurbs_surface_surface_add() == ok
        sp = ctx.active_object.data.splines[0]
        sp.use_endpoint_u = sp.use_endpoint_v = True
    elif key == 'cad_smooth_surface':
        assert bpy.ops.surface.primitive_nurbs_surface_surface_add() == ok
        sp = ctx.active_object.data.splines[0]
        sp.use_endpoint_u = sp.use_endpoint_v = True
        sp.points[5].co.z += .5
        assert bpy.ops.nproto.from_blender_surface() == ok
    elif key in {'cad_project_curve', 'cad_untrim'}:
        target = sheet()
        line = profile(bpy, 'Cutter', 1)
        line.location.z = .5
        select(target, line)
        if key == 'cad_untrim':
            assert bpy.ops.nproto.trim(target=target.name, cutters=json.dumps([[line.name, 'S0']]),
                                       projection='VIEW', view_dir=(0, 0, -1), normal=(0, 0, 1),
                                       ref_point=(1.5, .4, 0)) == ok
            select(target)
    elif key.startswith('cad_boolean_'):
        one, two = sheet(solid=True), sheet(1, solid=True)
        two.location.x += 1
        two.location.z += .1
        select(one, two)
    elif key in {'cad_join', 'cad_intersect', 'cad_fillet', 'cad_surface_align'}:
        one, two = sheet(), sheet(2)
        if key in {'cad_intersect', 'cad_fillet'}:
            two.rotation_euler.x = 1.57
            two.location.y += 1
            two.location.z -= 3
        select(one, two)
    elif key in {'cad_iso_curve', 'cad_dup_edge', 'cad_offset_on_surface'} or (
            page == 'Surfaces' and key not in cad_catalog.SECTIONS['surfaces'][0][2] +
            cad_catalog.SECTIONS['surfaces'][1][2]):
        select(sheet(solid=key in {'cad_unjoin', 'cad_edge_fillet'}, thickness=thickness))
    elif key in {'cad_pipe', 'cad_planar', 'cad_extrude'}:
        assert bpy.ops.curve.primitive_nurbs_circle_add() == ok
    else:
        one = profile(bpy, 'A', 0)
        if key == 'cad_unjoin_curves':
            sp = one.data.splines.new('NURBS')
            sp.points.add(3)
            for i, point in enumerate(sp.points):
                point.co = (i, 1, 0, 1)
            sp.order_u = 4
            sp.use_endpoint_u = True
            select(one)
        elif key in {'cad_loft', 'cad_join_curves', 'cad_split_curves', 'cad_trim_curves',
                   'cad_fillet_curves', 'cad_align_curve', 'cad_blend_curve'}:
            two = profile(bpy, 'B', 2)
            if key == 'cad_join_curves':
                two.location = (3, -2, 0)
            elif key != 'cad_loft':
                two.rotation_euler.z = 1.57079632679
                two.location = (3, -1, 0)
            select(one, two)
        else:
            select(one)
    ctx.view_layer.update()


def routes(section):
    for name, groups in cad_catalog.SECTIONS.items():
        page = name.title()
        buttons = [shelf_config.action(item) for item in shelf.pages()[page]]
        if section in {'all', name} or section == 'extra' and name == 'surfaces':
            keys = [key for _, _, group in groups for key in group]
            assert len(keys) == len(set(keys)) == (19 if name == 'curves' else 30)
            for key in keys:
                if section == 'extra' and key not in {'cad_untrim', 'cad_project_curve', 'cad_smooth_surface'}:
                    continue
                yield page, key, 'menu'
                if key in buttons:
                    yield page, key, 'shelf'
        if section in {'all', 'native'}:
            for key in buttons:
                if key not in cad_commands.ITEMS and key != '|':
                    assert key in layout._PRIMITIVES, key
                    yield page, key, 'shelf'
            if name == 'curves':
                for key in ('nurbs', 'nurbs_circle'):
                    yield page, layout._PRIMITIVES[key][3], 'native'
            else:
                for kind in ('curve', 'circle', 'surface', 'cylinder', 'sphere', 'torus'):
                    yield page, 'surface.primitive_nurbs_surface_' + kind + '_add', 'native'


def state():
    return dict(objects=len(ctx.scene.objects), active=ctx.active_object.type if ctx.active_object else '',
                mode=ctx.mode, selected=len(ctx.selected_objects),
                modals=[o.bl_idname for o in ctx.window.modal_operators],
                bodies=sum('nproto_brep' in o for o in ctx.scene.objects),
                splines=sum(len(o.data.splines) for o in ctx.scene.objects if o.type in {'CURVE', 'SURFACE'}))


def matrix(view, case, gaps, record, launch, send, wait):
    section = os.environ['AM_CAD_MATRIX']
    rows = list(routes(section))
    assert rows
    region = view['region']
    x, y = region.x + region.width // 2, region.y + region.height // 2
    ctx.scene.nproto_settings.construction_history = True
    failures = []
    for page, key, route in rows:
        for repeat in range(2):
            case.update(route=route, repeat=repeat, key=key)
            with ctx.temp_override(**view):
                fixture(key, page)
                assert bpy.ops.ed.undo_push(message='Input ' + key) == ok
            send('MOUSEMOVE', x, y)
            yield from wait(3)
            gaps.clear()
            with ctx.temp_override(**view):
                before = state()
                names = sorted(ctx.scene.objects.keys())
                record('dispatch', **before)
                assert not before['modals']
                if key in cad_commands.ITEMS:
                    assert cad_commands.allowed(ctx, key), cad_commands.reason(ctx, key)
                t = perf_counter()
                if route == 'native':
                    namespace, name = key.split('.')
                    result = getattr(getattr(bpy.ops, namespace), name)('INVOKE_REGION_WIN', True)
                else:
                    result = launch(route, key, page)
                record('return', result=sorted(result), invoke_ms=(perf_counter() - t) * 1000, **state())
                assert result == ok, (key, route, result)
            yield from wait(2)
            with ctx.temp_override(**view):
                after = state()
                record('refresh', elapsed_ms=(perf_counter() - t) * 1000, **after)
                if key == 'cad_edit_cvs' and ctx.mode == 'EDIT_MESH':
                    assert bpy.ops.nproto.cvs_cancel() == ok
            for i in range(3):
                send('MOUSEMOVE', x + 10 * (i + 1), y)
                yield
            for i in range(2):
                send('ESC', x, y)
                yield from wait(2)
            with ctx.temp_override(**view):
                record('settled', max_gap_ms=max(gaps), **state())
                assert not state()['modals'] and ctx.mode == 'OBJECT'
                if not key.startswith('cad_'):
                    assert ctx.active_object.type in {'CURVE', 'SURFACE'} and len(ctx.scene.objects) == 2
                if after['objects'] != before['objects'] and not after['modals'] and key != 'cad_edit_cvs':
                    assert bpy.ops.ed.undo() == ok
                    record('undo', **state())
                    if sorted(ctx.scene.objects.keys()) != names or before != state():
                        failures.append(dict(case))
                        record('undo_mismatch', expected=before, actual=state())
            yield from wait(2)
    record('matrix_complete', routes=len(rows), failures=failures)
    assert not failures, failures
