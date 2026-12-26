# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Geometry and history checks for AM_CAD_MATRIX=inplace in the isolated CAD window driver."""
from hashlib import sha256
import json
from math import dist, isfinite
from time import perf_counter

import bpy
from axismeld import cad_commands
from axismeld_cad_matrix_events import fixture, state


ctx = bpy.context
ok = {'FINISHED'}
INPLACE = ('cad_smooth_curve', 'cad_extend_curve', 'cad_rebuild_surface', 'cad_smooth_surface', 'cad_untrim')


def make_input(key, page):
    # A flat loft can refit without moving any display vertex. Use a non-flat
    # 4 x 4 single face for both commands. The trim fixture builds a real cut.
    fixture('cad_smooth_surface' if key == 'cad_rebuild_surface' else key, page)
    if key == 'cad_smooth_curve':
        sp = ctx.active_object.data.splines[0]
        sp.points.add(3)
        for i, (y, w) in enumerate(zip((0., .2, -.6, 1.3, -.2, .1, 0.), (1., 1., .75, 1.25, 1., 1., 1.))):
            sp.points[i].co = (i, y, 0., w)
        sp.order_u = 4
        sp.use_endpoint_u = True
    elif key == 'cad_extend_curve':
        ctx.scene.cursor.location = (0, 0, 0)
    ctx.view_layer.update()


def snapshot():
    from axismeld_nurbs import features, kernel, store
    ctx.view_layer.update()
    obj = ctx.active_object
    assert obj and ctx.mode == 'OBJECT' and not ctx.window.modal_operators
    values = dict(active=obj.name, scene=sorted((o.name, o.type) for o in ctx.scene.objects),
                  selected=sorted(o.name for o in ctx.selected_objects),
                  transform=tuple(tuple(r) for r in obj.matrix_world))
    assert values['selected'] == [obj.name], values
    if obj.type == 'CURVE':
        sp, = obj.data.splines
        assert sp.type == 'NURBS'
        points = tuple(tuple(p.co) for p in sp.points)
        assert points and all(len(p) == 4 and p[3] > 0 and all(map(isfinite, p)) for p in points)
        values.update(points=points, spline=(sp.type, sp.order_u, sp.use_endpoint_u, sp.use_bezier_u, sp.use_cyclic_u))
    else:
        assert obj.type == 'MESH' and store.is_nurbs(obj)
        text = obj[store.PROP_BREP]
        body = store.brep_from_text(text)
        assert body.face_count() == 1 and not body.is_manifold_solid()
        ext = kernel.load().blender_ext
        data = ext.surface_cvs(body.faces()[0].surface())
        net = {k: data[k] for k in ('degree_u', 'degree_v', 'count_u', 'count_v',
                                    'knots_u', 'knots_v', 'points', 'weights')}
        # Detach the native control data before destroying the kernel object.
        net = json.loads(json.dumps(net, allow_nan=False))
        assert len(net['points']) == net['count_u'] * net['count_v']
        vertices = tuple(tuple(v.co) for v in obj.data.vertices)
        faces = tuple(tuple(p.vertices) for p in obj.data.polygons)
        assert text and vertices and faces
        ys = [(obj.matrix_world @ v.co).y for v in obj.data.vertices]
        values.update(brep=text, net=net, vertices=vertices, faces=faces, width=max(ys) - min(ys),
                      natural=store.is_natural(obj), untrim=obj.get(store.PROP_UNTRIM),
                      untrim_natural=obj.get(store.PROP_UNTRIM + '_natural'),
                      history=tuple(e['op'] for e in features.stack(obj)), stack=obj.get(features.PROP_STACK))
    return values


def evidence(values):
    # The assertions below compare full stored values, not hashes.
    out = values.copy()
    for name in ('brep', 'vertices', 'faces', 'untrim', 'stack'):
        data = out.get(name)
        if data is not None:
            encoded = data if isinstance(data, str) else json.dumps(data, allow_nan=False, separators=(',', ':'))
            out[name] = dict(count=len(data), sha256=sha256(encoded.encode()).hexdigest())
    return out


def changed(key, before, after):
    for field in ('scene', 'active', 'selected', 'transform'):
        assert before[field] == after[field], field
    if key == 'cad_smooth_curve':
        a, b = before['points'], after['points']
        assert before['spline'] == after['spline'] and len(a) == len(b) == 7, 'spline'
        assert [p[3] for p in a] == [p[3] for p in b], 'weights'
        assert a[:2] + a[-2:] == b[:2] + b[-2:], 'G1'
        assert max(dist(a[i][:3], b[i][:3]) for i in (2, 3, 4)) > 1e-5, 'inner CV'
        assert max(p[1] for p in b) < max(p[1] for p in a), 'peak'
    elif key == 'cad_extend_curve':
        a, b = before['points'], after['points']
        assert a[0][:3] == (0., 0., 0.) and a[-1][:3] == (3., 0., 0.)
        assert dist(b[0][:3], (-.5, 0., 0.)) < 1e-4 and dist(b[-1][:3], (3., 0., 0.)) < 1e-5, 'ends'
        assert all(abs(p[1]) + abs(p[2]) < 1e-6 for p in b), 'line'
    else:
        assert before['brep'] != after['brep'], 'unchanged BRep'
        assert before['vertices'] != after['vertices'], 'unchanged display'
        a, b = before['net'], after['net']
        if key == 'cad_untrim':
            assert not before['natural'] and after['natural'], 'natural boundary'
            assert 'trim' in before['history'] or before['untrim'], 'missing trim'
            assert 'trim' not in after['history'] and not after['untrim'], 'remaining trim'
            assert abs(before['width'] - 1) < .002 and abs(after['width'] - 2) < .002, 'sheet width'
        else:
            assert before['natural'] and after['natural']
            assert (a['count_u'], a['count_v']) == (4, 4), 'source dimensions'
            if key == 'cad_rebuild_surface':
                assert (b['degree_u'], b['degree_v'], b['count_u'], b['count_v']) == (3, 3, 7, 7), 'rebuilt net'
            else:
                assert key == 'cad_smooth_surface'
                assert all(a[k] == b[k] for k in a if k != 'points'), 'net metadata'
                delta = [dist(p, q) for p, q in zip(a['points'], b['points'])]
                interior = {5, 6, 9, 10}
                assert max(delta[i] for i in interior) > 1e-6, 'interior'
                assert max(d for i, d in enumerate(delta) if i not in interior) < 1e-7, 'boundary'


def matrix(view, case, gaps, record, launch, send, wait, *, route="menu"):
    failures = []
    region = view['region']
    x, y = region.x + region.width // 2, region.y + region.height // 2
    ctx.scene.nproto_settings.construction_history = True
    assert route in {'menu', 'shelf'}
    keys = INPLACE if route == 'menu' else tuple(key for key in INPLACE if key != 'cad_smooth_surface')
    for key in keys:
        page = 'Curves' if key.endswith('_curve') else 'Surfaces'
        case.update(key=key, route=route, repeat=0)
        with ctx.temp_override(**view):
            make_input(key, page)
        send('MOUSEMOVE', x, y)
        yield from wait(6)
        gaps.clear()
        with ctx.temp_override(**view):
            assert cad_commands.allowed(ctx, key), cad_commands.reason(ctx, key)
            assert bpy.ops.ed.undo_push(message='Input ' + key) == ok
            before = snapshot()
            record('dispatch', geometry=evidence(before), **state())
            t = perf_counter()
            result = launch(route, key, page)
            record('return', result=sorted(result), invoke_ms=(perf_counter() - t) * 1000, **state())
            assert result == ok, (key, result)
        yield from wait(6)
        with ctx.temp_override(**view):
            after = snapshot()
            record('refresh', geometry=evidence(after), max_gap_ms=max(gaps), **state())
        try:
            changed(key, before, after)
        except AssertionError as exc:
            failures.append((key, 'change', str(exc)))
            record('change_mismatch', reason=str(exc))
            # A no-op may not own an undo step. Never step into the preceding case.
            if before == after:
                continue
        for stage, operation, expected in (('undo', 'undo', before), ('redo', 'redo', after),
                                           ('undo_again', 'undo', before)):
            with ctx.temp_override(**view):
                assert getattr(bpy.ops.ed, operation)() == ok, (key, stage)
            yield from wait(6)
            with ctx.temp_override(**view):
                actual = snapshot()
                different = sorted(k for k in expected.keys() | actual.keys() if expected.get(k) != actual.get(k))
                record(stage, geometry=evidence(actual), different=different, **state())
                if actual != expected:
                    failures.append((key, stage, different))
    record('matrix_complete', routes=len(keys), failures=failures)
    assert not failures, failures
