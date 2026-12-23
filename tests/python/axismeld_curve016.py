# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run inside an isolated factory window. No file loads or saves."""
import bpy
import json
import os
from pathlib import Path
from time import perf_counter
from statistics import median
from types import SimpleNamespace
from traceback import format_exc

from axismeld import cad_pick, surface_blend
from bpy_extras.view3d_utils import location_3d_to_region_2d

art = Path(os.environ['AXISMELD_TEST_ARTIFACTS'])
assert not bpy.data.filepath and not bpy.app.background
assert Path(bpy.app.tempdir).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']).resolve())
ctx = bpy.context
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False
stats = {}
# Resolve 0.1.5 names outside the timed code.
legacy = getattr(bpy.ops, 'axismeld')
modern = 'axismeld_poly_crossing' in dir(bpy.ops.curve)
crossing = bpy.ops.curve.axismeld_poly_crossing if modern else legacy.poly_crossing
fillet = bpy.ops.curve.axismeld_curve_fillet_segments if modern else legacy.curve_fillet_segments
stroke_nurbs = bpy.ops.curve.axismeld_stroke_nurbs if modern else legacy.stroke_nurbs
edges_to_curve = bpy.ops.mesh.axismeld_edges_to_curve if modern else legacy.edges_to_curve


def activate(*objects):
    if ctx.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    ctx.view_layer.objects.active = objects[0]
    ctx.view_layer.update()


def link(data):
    o = bpy.data.objects.new('Probe', data)
    ctx.collection.objects.link(o)
    ctx.view_layer.update()
    return o


def poly(coords):
    data = bpy.data.curves.new('Probe', 'CURVE')
    data.dimensions = '3D'
    s = data.splines.new('POLY')
    s.points.add(len(coords)-1)
    for p, co in zip(s.points, coords):
        p.co = (*co, 1)
    return link(data)


def case(name):
    if name == 'intersection':
        a = poly([(i-31.5, 0, 0) for i in range(65)])
        b = poly([(0, i-31.5, 0) for i in range(65)])
        return (a, b), lambda: crossing(action='MARK')
    if name == 'fillet':
        a, b = (poly([(0, 0, 0), p]) for p in [(2, 0, 0), (0, 2, 0)])
        return (a, b), lambda: fillet(radius=.5)
    if name == 'edges':
        data = bpy.data.meshes.new('Probe')
        data.from_pydata([(i*.01, 0, 0) for i in range(2048)],
                         [(i, i+1) for i in range(2047)], [])
        data.update()
        return (link(data),), lambda: edges_to_curve(show_options=False)
    if name == 'stroke':
        data = bpy.data.grease_pencils.new('Probe')
        layer = data.layers.new('Probe', set_active=True)
        drawing = layer.frames.new(ctx.scene.frame_current).drawing
        drawing.add_strokes([48])
        stroke = drawing.strokes[0]
        for i, p in enumerate(stroke.points):
            p.position = (i * .1, i * .01, max(0, i-20) * .05)
            p.radius = p.opacity = 1
        drawing.tag_positions_changed()
        return (link(data),), lambda: stroke_nurbs(radius=.01)
    if name == 'hull_kernel':
        o = poly([((i-16)*.1, 0, 0) for i in range(33)])
        xy = location_3d_to_region_2d(ctx.region, ctx.region_data, (.05, 0, 0))
        return (o,), lambda: cad_pick._hull(ctx, xy)
    surfaces = []
    for x in (-4, 1):
        bpy.ops.surface.primitive_nurbs_surface_surface_add(location=(x, 0, 0))
        o = ctx.active_object
        s = o.data.splines[0]
        s.use_endpoint_u = s.use_endpoint_v = True
        for i, p in enumerate(s.points):
            p.co = (i % 4, i // 4, 0, 1)
        surfaces.append(o)
    op = SimpleNamespace(first='U1', second='U0', strength=1, bias=.5, reverse=False,
                         projected=False, report=lambda *args: print(args))
    return surfaces, lambda: surface_blend._build(op, ctx, surfaces, None)


def execute(name):
    sources, call = case(name)
    times = []
    for i in range(5):
        activate(*sources)
        if name == 'edges':
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_mode(type='EDGE')
            bpy.ops.mesh.select_all(action='SELECT')
        before = set(bpy.data.objects)
        start = perf_counter()
        result = call()
        times.append((perf_counter() - start)*1000)
        assert result is True or result == {'FINISHED'}, (name, result)
        if name == 'hull_kernel':
            output = [j for j, p in enumerate(sources[0].data.splines[0].points) if p.select]
            assert len(output) == 2
        else:
            o, = set(bpy.data.objects) - before
            output = [list(o.location)]
            if o.data:
                for s in o.data.splines:
                    output.append([s.type, len(s.points), s.use_cyclic_u])
                    output.extend([list(p.co) for p in s.points])
                    for p in s.bezier_points:
                        output.extend([list(p.co), list(p.handle_left), list(p.handle_right)])
            bpy.data.objects.remove(o, do_unlink=True)
        if not i:
            first = output
        assert first == output, name
    stats[name] = dict(ms=times, median=median(times[1:]), maximum=max(times), output=first)


def run():
    area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with ctx.temp_override(area=area, region=region):
        for name in ('hull_kernel', 'intersection', 'fillet', 'stroke', 'blend_build', 'edges'):
            try:
                execute(name)
            except Exception:
                stats[name] = dict(error=format_exc())
            print(name, stats[name].get('error', stats[name].get('ms')), flush=True)
            (art/'curve016.json').write_text(json.dumps(stats, allow_nan=False), encoding='utf8')
            if ctx.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
    if any('error' in item for item in stats.values()):
        os._exit(1)
    print('AXISMELD_CURVE016_PASS', flush=True)
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(run, first_interval=1)
