# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Extra complete point and handle sequences. Imported by the isolated interaction driver."""
import os
from contextlib import ExitStack
from importlib.machinery import ExtensionFileLoader, SourceFileLoader
from time import perf_counter
from unittest.mock import patch

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

from axismeld import cad_runtime, shelf_config
from bl_ui import space_axismeld_shelf as shelf
from axismeld_cad_matrix_events import fixture, profile as guide, select, sheet, state


ctx = bpy.context
ok = {'FINISHED'}
edge_reject = os.environ.get('AM_CAD_EDGE_SOLID') == 'reject'
edge_solid = edge_reject or os.environ.get('AM_CAD_EDGE_SOLID') == '1'


def profile(enter, record):
    """One cold entry only. Collect exclusive module times without loading any other add-ons."""
    timings = {}
    nesting = []

    def traced(fn, label):
        def timed(*args, **kwargs):
            nesting.append(0.)
            t = perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                dt = perf_counter() - t
                own = dt - nesting.pop()
                if nesting:
                    nesting[-1] += dt
                key = label or args[0].name
                timings[key] = timings.get(key, 0.) + 1000 * own
        return timed

    with ExitStack() as stack:
        for owner, name, label in ((SourceFileLoader, 'exec_module', ''),
                                   (ExtensionFileLoader, 'create_module', ''),
                                   (cad_runtime, '_package', 'package_checks'),
                                   (cad_runtime, '_register', 'register'),
                                   (bpy.utils, 'register_class', 'register_class')):
            stack.enter_context(patch.object(owner, name, traced(getattr(owner, name), label)))
        t = perf_counter()
        assert enter() == ok
        elapsed = (perf_counter() - t) * 1000
    record('profile', elapsed=elapsed, exclusive_ms=timings)


def sketch(key, confirm, center, send, record):
    from axismeld_nurbs import draw
    x, y = center
    points = [(x - 160, y), (x - 70, y + 105), (x + 45, y + 110), (x + 140, y - 40)]
    if key == 'cad_draw_line':
        points = [points[0], points[-1]]
    elif key in {'cad_draw_arc', 'cad_draw_ellipse'}:
        points = [points[0], points[-1], (x - 100, y + 120)]
    for index, point in enumerate(points):
        send('MOUSEMOVE', *point)
        yield
        preview = draw.sketch_overlay
        vertices = sum(map(len, preview['curves']))
        record('hover', point=index, vertices=vertices, cvs=len(preview['cvs']))
        if index == len(points) - 1:
            assert vertices > 1, key
            if not confirm:
                send('ESC', *point)
                return
        send('LEFTMOUSE', *point)
        yield
    if key not in {'cad_draw_arc', 'cad_draw_ellipse'}:
        send('RET', *point)


def drag(view, key, confirm, send, record):
    from axismeld_nurbs import draw
    region = view['region']
    win = view['window']

    def project(co):
        with ctx.temp_override(**view):
            pos = location_3d_to_region_2d(region, ctx.region_data, Vector(co))
        assert pos is not None
        return pos + Vector((region.x, region.y))

    preview = draw.pick_overlay['preview']
    assert preview and preview['handles'], (key, str(preview)[:120])
    handle = preview['handles'][0]
    start = project(handle['pos'])
    direction = handle.get('dir')
    axis = project(Vector(handle['pos']) + Vector(direction)) - start if direction is not None else Vector((1, 1))
    if key == 'cad_revolve':
        axis = project(handle['head_from']) - start
    if key == 'cad_offset_on_surface' and axis.y < 0:
        axis.negate()  # Picked lower edge of the fixture. Offset into the sheet.
    assert axis.length > .01
    x, y = map(round, start)
    send('MOUSEMOVE', x, y)
    yield
    win.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=y)
    yield
    for i in range(1, 5):
        amount = i if key in {'cad_fillet', 'cad_edge_fillet'} else i * 4
        x, y = map(round, start + axis.normalized() * amount)
        send('MOUSEMOVE', x, y)
        yield
        pv = draw.pick_overlay['preview']
        current = project(pv['handles'][0]['pos'])
        record('drag', shift=(current - start).length, lines=len(pv.get('lines', ())))
    assert (current - start).length > 1, key
    win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=x, y=y)
    yield
    if confirm and key == 'cad_edge_fillet':
        from axismeld_nurbs import jobs
        original = jobs.run
        errors = []

        def observe(operation, *args, **kwargs):
            record('kernel_call', operation=operation, radius=kwargs.get('radius'),
                   mids=str(kwargs.get('edge_mids')))
            try:
                result = original(operation, *args, **kwargs)
            except Exception as exc:
                record('kernel_error', reason=str(exc))
                errors.append(str(exc))
                raise
            record('kernel_result', info=str(result[0])[:500])
            return result

        with patch.object(jobs, 'run', observe):
            send('RET', x, y)
            yield
        if edge_reject:
            assert len(errors) == 1 and 'surface is not a B-spline surface' in errors[0]
            assert 'shared edge' in errors[0] or '共用边' in errors[0]
        return
    send('RET' if confirm else 'ESC', x, y)


def geometry():
    def shape(obj):
        if obj.type == 'CURVE':
            return tuple(tuple(tuple(p.co) for p in s.points) for s in obj.data.splines)
        return obj.get('nproto_brep')

    return {o.name: shape(o) for o in ctx.scene.objects}


def pick_fixture(key):
    if key in {'cad_trim', 'cad_split'}:
        target = ctx.active_object
        cutter = guide(bpy, 'Cutter', 1.)
        cutter.location.z = .25
        select(target, cutter)
        return
    if key == 'cad_revolve':
        for i, p in enumerate(ctx.active_object.data.splines[0].points):
            p.co = (1.5, 0, i * .8 - 1, 1)
        ctx.view_layer.update()
        return
    if key == 'cad_sweep':
        path = ctx.active_object
        assert bpy.ops.curve.primitive_nurbs_circle_add(radius=.35, rotation=(0, 1.57079632679, 0)) == ok
        select(path, ctx.active_object)
        return
    if key not in {'cad_boundary', 'cad_square', 'cad_network', 'cad_loft_rails'}:
        return
    for obj in list(ctx.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for i, coords in enumerate((((0, 0), (3, 0)), ((3, 0), (3, 2)),
                                ((3, 2), (0, 2)), ((0, 2), (0, 0)))):
        a, b = map(Vector, coords)
        obj = guide(bpy, f'Guide{i}', 0)
        for j, p in enumerate(obj.data.splines[0].points):
            p.co = (*a.lerp(b, j / 3), 0, 1)
    select(obj)


def pick(view, key, confirm, send, wait, record):
    from axismeld_nurbs import draw
    region = view['region']
    coords = [(1.5, 0), (3, 1), (1.5, 2), (0, 1)]
    if key == 'cad_trim':
        coords = [(1.4, .35), (1.4, 1.)]
    elif key == 'cad_split':
        coords = []
        x, y = region.x + region.width // 2, region.y + region.height // 2
    elif key == 'cad_loft_rails':
        coords = coords[::2] + coords[1::2]
    elif key in {'cad_dup_edge', 'cad_extend', 'cad_offset_on_surface'}:
        coords = coords[:1]
    elif key == 'cad_surface_align':
        coords = [(1.4, 2.)]
    elif key == 'cad_edge_fillet':
        coords = [(1.4, 0., .5 if edge_solid else 0.)]
    elif key == 'cad_trim_curves':
        coords = [(.4, 0)]
    elif key == 'cad_align_curve':
        coords = [(.25, 0), (1, 1.5)]
    elif key == 'cad_fillet_curves':
        coords = [(.35, 0), (1, .8), (.6, .45)]
    for i, xy in enumerate(coords):
        with ctx.temp_override(**view):
            p = location_3d_to_region_2d(region, ctx.region_data, Vector(xy).to_3d())
        assert p is not None
        x, y = round(p.x) + region.x, round(p.y) + region.y
        send('MOUSEMOVE', x, y)
        yield from wait(2)
        ov = draw.pick_overlay
        record('pick', xy=xy, hover=ov.get('hover') is not None,
               picked=len(ov.get('picked') or ()), curves=len(draw.sketch_overlay['curves']))
        if not confirm and i == len(coords) - 1 and len(coords) > 1 and key != 'cad_trim':
            send('ESC', x, y)
            return
        send('LEFTMOUSE', x, y)
        yield from wait(2)
    if key in {'cad_trim', 'cad_split'}:
        if key == 'cad_trim':
            send('RET', x, y)
            yield from wait(3)
        regions = draw.pick_overlay['regions']
        record('preview_regions', count=len(regions))
        assert len(regions) >= 2
        send('RET' if confirm else 'ESC', x, y)
        return
    if key in {'cad_surface_align', 'cad_edge_fillet', 'cad_offset_on_surface', 'cad_dup_edge', 'cad_trim_curves',
               'cad_network', 'cad_loft_rails'}:
        send('RET' if confirm or key in {'cad_edge_fillet', 'cad_offset_on_surface'} else 'ESC', x, y)
        yield from wait(2)
    if key in {'cad_extend', 'cad_offset_on_surface', 'cad_edge_fillet'}:
        yield from drag(view, key, confirm, send, record)


def check_readout(view, record, wait):
    from axismeld_nurbs import measureinfo
    from bl_ui import space_axismeld_cad as cad
    wm = ctx.window_manager
    assert not wm.axismeld_cad_live_measurements
    with patch.object(measureinfo, 'body_reading', wraps=measureinfo.body_reading) as read:
        with ctx.temp_override(**view):
            fixture('cad_thicken', 'Surfaces')
            body = ctx.active_object
            assert not measureinfo.enabled(ctx)
            assert cad.active(ctx)
            ctx.area.tag_redraw()
        yield from wait(6)
        assert not read.called
        record('default_no_read')
        with ctx.temp_override(**view):
            # Same entry as the existing Analyze panel.
            assert measureinfo.current(ctx)['sheets']
            assert read.call_count == 1 and measureinfo.enabled(ctx)
            ctx.area.tag_redraw()
        yield from wait(4)
        assert read.call_count == 1
        with ctx.temp_override(**view):
            body.location.x += .25
            ctx.view_layer.update()
            assert not measureinfo.enabled(ctx)
            wm.axismeld_cad_live_measurements = True
            assert measureinfo.enabled(ctx)
            ctx.area.tag_redraw()
        yield from wait(8)
        with ctx.temp_override(**view):
            assert read.call_count == 2
            wm.axismeld_cad_live_measurements = False
            guide_obj = guide(bpy, 'Curve', 9.)
            select(guide_obj)
            assert measureinfo.enabled(ctx)
            body.location.x += .25
            select(body, guide_obj)
            assert not measureinfo.enabled(ctx)
            record('live_readout', calls=read.call_count)


def edit_controls(view, case, record, launch, wait):
    import bmesh
    from bl_ui import space_axismeld_cad as cad
    key = 'cad_edit_cvs'
    for route in ('menu', 'shelf'):
        for confirm in (False, True):
            case.update(key=key, route=route, confirm=confirm)
            with ctx.temp_override(**view):
                fixture(key, 'Surfaces')
                original = geometry()
                assert bpy.ops.ed.undo_push(message='Before CAD CV editing') == ok
                assert launch(route, key, 'Surfaces') == ok
                assert cad.active(ctx) and ctx.mode == 'EDIT_MESH'
                mesh = ctx.edit_object.data
                bm = bmesh.from_edit_mesh(mesh)
                for v in bm.verts:
                    v.select_set(False)
                first = next(iter(bm.verts))
                first.select_set(True)
                z = first.co.z
                bmesh.update_edit_mesh(mesh)
                assert bpy.ops.transform.translate('EXEC_DEFAULT', True, value=(0, 0, .25)) == ok
            yield from wait(12)
            with ctx.temp_override(**view):
                bm = bmesh.from_edit_mesh(ctx.edit_object.data)
                assert abs(next(iter(bm.verts)).co.z - z - .25) < 1e-5
                record('cv_preview', **state())
                decision = 'cvs_done' if confirm else 'cvs_cancel'
                assert bpy.ops.curve.axismeld_cad_command('EXEC_DEFAULT', True, key=decision, source=cad._source(ctx)) == ok
            yield from wait(5)
            with ctx.temp_override(**view):
                record('apply' if confirm else 'cancel', **state())
                assert ctx.mode == 'OBJECT' and ctx.active_object.get('nproto_brep')
                assert (geometry() != original) == confirm
                if confirm:
                    # Blender can have separate steps for the native edit buffer,
                    # translating the control point and leaving edit mode.
                    for _ in range(3):
                        assert bpy.ops.ed.undo() == ok
                        record('undo', **state())
                        if ctx.mode == 'OBJECT' and geometry() == original:
                            break
                    assert ctx.mode == 'OBJECT' and geometry() == original
                record('restored')
            yield from wait(4)


def exercise(section, view, case, gaps, record, launch, send, wait):
    if section == 'readout':
        yield from check_readout(view, record, wait)
        return
    if section == 'edit':
        yield from edit_controls(view, case, record, launch, wait)
        return
    choices = {
        'draw': 'draw_curve draw_ep draw_line draw_arc draw_ellipse',
        'drag': 'offset_curve offset thicken extrude pipe',
        'paths': 'revolve sweep',
        'cut': 'trim split',
        'join': 'fillet edge_fillet surface_align',
        'patch': 'boundary square network loft_rails',
        'pick': 'dup_edge extend offset_on_surface',
        'corners': 'trim_curves align_curve fillet_curves',
    }
    region = view['region']
    center = region.x + region.width // 2, region.y + region.height // 2
    names = choices[section].split()
    only = set(os.environ['AM_CAD_ONLY'].split(',')) if os.environ.get('AM_CAD_ONLY') else set(names)
    assert only <= set(names), (only, names)
    for name in names:
        if name not in only:
            continue
        key = 'cad_' + name
        page = ('Curves' if section in {'draw', 'corners'} or
                name in {'offset_curve', 'dup_edge', 'offset_on_surface'} else 'Surfaces')
        buttons = [shelf_config.action(item) for item in shelf.pages()[page]]
        for route in (('menu', 'shelf') if key in buttons else ('menu',)):
            for confirm in (False, True):
                case.update(key=key, route=route, confirm=confirm)
                with ctx.temp_override(**view):
                    if key == 'cad_edge_fillet' and not edge_solid:
                        # A shared edge between two B-spline faces. Thicken's
                        # generated side faces can be analytic instead.
                        fixture('cad_thicken', page)
                        first, second = ctx.active_object, sheet(-2)
                        second.rotation_euler.x = 1.57079632679
                        select(first, second)
                        assert bpy.ops.nproto.join() == ok
                        ctx.view_layer.update()
                    else:
                        fixture(key, page, thickness=1.0 if key == 'cad_edge_fillet' else .2)
                    pick_fixture(key)
                    if section in {'patch', 'pick', 'corners', 'cut'}:
                        ctx.region_data.view_rotation = (1, 0, 0, 0)
                        ctx.region_data.view_perspective = 'ORTHO'
                        ctx.region_data.view_location = (1.5, 1, 0)
                        ctx.region_data.view_distance = 6
                        ctx.area.tag_redraw()
                    assert bpy.ops.ed.undo_push(message='Before ' + key) == ok
                send('MOUSEMOVE', *center)
                yield from wait(4)
                gaps.clear()
                with ctx.temp_override(**view):
                    before = state()
                    original = geometry()
                    record('dispatch', **before)
                    assert launch(route, key, page) == ok
                yield from wait(2)
                assert ctx.window.modal_operators
                if section == 'draw':
                    yield from sketch(key, confirm, center, send, record)
                elif section in {'drag', 'paths'} or name == 'fillet':
                    yield from drag(view, key, confirm, send, record)
                else:
                    yield from pick(view, key, confirm, send, wait, record)
                yield from wait(4)
                with ctx.temp_override(**view):
                    final = state()
                    rejected = confirm and key == 'cad_edge_fillet' and edge_reject
                    record('rejected' if rejected else 'apply' if confirm else 'cancel', max_gap_ms=max(gaps), **final)
                    assert not final['modals']
                    if rejected:
                        from axismeld_menu_palette_events import shot
                        shot(ctx.window, 'edge-fillet-error')
                        assert before == final and original == geometry()
                        record('retained')
                        continue
                    if confirm:
                        assert original != geometry(), (key, final)
                        if name not in {'align_curve', 'trim_curves', 'extend', 'trim', 'surface_align', 'edge_fillet'}:
                            assert final['objects'] > before['objects'], (key, final)
                        if page == 'Curves':
                            assert ctx.active_object.type == 'CURVE' and ctx.active_object.data.splines
                        else:
                            assert ctx.active_object.get('nproto_brep')
                        assert bpy.ops.ed.undo() == ok
                    assert before == state() and original == geometry(), (key, before, state())
                    record('restored')
                yield from wait(2)
