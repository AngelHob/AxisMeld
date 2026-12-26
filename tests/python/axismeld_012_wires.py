# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#107. Native cut, undo and redo in a solid perspective view, then inspect the visible strokes."""
import json
import math
import os
from pathlib import Path
from statistics import median
import sys
import traceback


def profile(image, reference, ends):
    (x, y), (u, v) = ends
    length = math.hypot(u-x, v-y)
    dx, dy = (u-x)/length, (v-y)/length
    values = []
    for i in range(int(length)):
        def difference(offset):
            px = int(x + (i + .5)*dx - offset*dy)
            py = int(y + (i + .5)*dy + offset*dx)
            pair = (px, image.height-1-py)
            return (sum(reference.getpixel(pair)) - sum(image.getpixel(pair))) / 3
        # Compare with the exact same projected surface without overlays.
        # This separates real strokes from shading discontinuities and silhouettes.
        values.append(max(difference(j) for j in range(-2, 3)))
    hits = [v >= 9 for v in values]
    # Thin anti-aliased silhouettes may miss individual samples. A missing side
    # leaves whole sections empty. Use the interior of each screen-space interval.
    span = 6
    bands = [any(hits[i:i+span]) for i in range(0, len(hits)-span+1, span)]
    longest = max(map(len, ''.join('1' if h else '0' for h in hits).split('1')))
    return {'n': len(hits), 'visible': round(sum(hits)/len(hits), 3),
            'band_fraction': sum(bands)/len(bands), 'longest_gap': longest,
            'cycles': sum(a and not b for a, b in zip(hits, hits[1:])), 'contrast': round(median(values), 2)}


def inspect(folder):
    from PIL import Image
    shots = json.loads((folder / 'wires.json').read_text('utf8'))
    report = {}
    failed = []
    for stage, record in shots.items():
        with Image.open(folder / (stage + '.png')) as shot:
            rgb = shot.convert('RGB')
        with Image.open(folder / (record['reference'] + '-clear.png')) as shot:
            reference = shot.convert('RGB')
        rows = report[stage] = {}
        for label, data in record['edges'].items():
            result = rows[label] = profile(rgb, reference, data['ends'])
            if record['styled'] and data['soft']:
                valid = result['cycles'] >= 2 and .20 < result['visible'] < .94
            else:
                valid = result['band_fraction'] >= .95 and result['longest_gap'] <= 8 and result['contrast'] > 9
            if not valid:
                failed.append((stage, label, result))
    summary = {'stages': len(shots), 'edges': sum(len(r) for r in report.values()),
               'failures': failed, 'readings': report}
    (folder / 'wire-profiles.json').write_text(json.dumps(summary, indent=2), 'utf8')
    print('STROKES', len(shots), summary['edges'], len(failed), failed[:4])
    assert not failed, folder


if 'bpy' not in sys.modules:
    assert __debug__ and len(sys.argv) == 2
    inspect(Path(sys.argv[1]).resolve(strict=True))
    raise SystemExit(0)

import bmesh
import bpy
import gpu
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector
from axismeld import polygon_display
sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_scene_fixture import ensure_factory_objects

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
ctx = bpy.context
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.app.background
ctx.preferences.view.show_splash = ctx.preferences.use_preferences_save = False
STYLE = 'display.soft_hard_edges'


def settle(frames=5):
    for _ in range(frames):
        yield


def edge_id(verts):
    return ':'.join(sorted(''.join('0' if abs(x) < .01 else '+' if x > 0 else '-' for x in v.co) for v in verts))


def main():
    ensure_factory_objects()
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from settle(8)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from settle(16)
    win = ctx.window
    area, = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    region = next(r for r in area.regions if r.type == 'WINDOW')
    space = area.spaces.active
    rv, overlay = space.region_3d, space.overlay
    samples = {}

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    def set_view(direction):
        rv.view_location = (0, 0, 0)
        rv.view_rotation = (-Vector(direction)).to_track_quat('-Z', 'Y')
        rv.view_perspective = 'PERSP'
        rv.view_distance = 5.05
        area.tag_redraw()

    def shot(name, split=True, styled=False):
        with override():
            assert ctx.mode == 'EDIT_MESH' and overlay.show_overlays
            assert space.shading.type == 'SOLID' and not space.shading.show_xray
            if polygon_display.state(ctx, STYLE)[1] != styled:
                assert bpy.ops.view3d.axismeld_polygon_guides(command=STYLE) == {'FINISHED'}
            area.tag_redraw()
        yield from settle()
        with override():
            edges = {}
            obj = ctx.edit_object
            mesh = bmesh.from_edit_mesh(obj.data)
            topology = [len(g) for g in (mesh.verts, mesh.edges, mesh.faces)]
            assert topology == ([12, 20, 10] if split else [8, 12, 6]), (name, topology)
            eye = rv.view_matrix.inverted().translation
            for edge in mesh.edges:
                assert not edge.hide
                if not any(f.normal.dot(eye-f.calc_center_median()) > 0 for f in edge.link_faces):
                    continue
                a, b = edge.verts
                ends = []
                for t in (.13, .87):
                    p = location_3d_to_region_2d(region, rv, a.co.lerp(b.co, t))
                    assert p and 8 < p.x < region.width-8 and 8 < p.y < region.height-8, p
                    ends.append((region.x+p.x, region.y+p.y))
                edges[edge_id(edge.verts)] = {'ends': ends, 'soft': edge.smooth}
            assert len(edges) == (14 if split else 9), (len(edges), edges.keys())
            ref = 'orbit' if name == 'orbit' else ('after' if split else 'initial')
            samples[name] = {'edges': edges, 'topology': topology, 'styled': styled, 'reference': ref,
                             'backend': gpu.platform.backend_type_get(), 'threshold': overlay.wireframe_threshold,
                             'clip': space.clip_start, 'wires': overlay.show_wireframes}
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (name+'.png'))) == {'FINISHED'}
            (ROOT / 'wires.json').write_text(json.dumps(samples, indent=2), 'utf8')
            print('WIRE', name, topology, len(edges), flush=True)

        clear = ROOT / (ref + '-clear.png')
        if not clear.exists():
            overlay.show_overlays = False
            area.tag_redraw()
            yield from settle()
            with override():
                assert bpy.ops.screen.screenshot(filepath=str(clear)) == {'FINISHED'}
            overlay.show_overlays = True
            area.tag_redraw()
            yield from settle()

    direction = (7, -3, 3.1)
    with override():
        ctx.view_layer.objects.active = bpy.data.objects['Cube']
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='EDGE')
        bpy.ops.mesh.select_all(action='DESELECT')
        set_view(direction)
        bpy.ops.ed.undo_push(message='Initial topology')
    yield from shot('before', split=False)
    with override():
        bm = bmesh.from_edit_mesh(ctx.edit_object.data)
        vertical = next(e.index for e in bm.edges if abs(e.verts[0].co.z-e.verts[1].co.z) > 1.99)
        result = bpy.ops.mesh.loopcut_slide(
            MESH_OT_loopcut={'number_cuts': 1, 'object_index': 0, 'edge_index': vertical},
            TRANSFORM_OT_edge_slide={'value': 0.0})
        assert result == {'FINISHED'}, result
        bpy.ops.mesh.select_all(action='DESELECT')
        bpy.ops.ed.undo_push(message='Real loop cut')
    yield from shot('cut')
    with override():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from settle()
    yield from shot('undo', split=False)
    with override():
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from settle()
    yield from shot('redo')
    with override():
        set_view((5, -6, 4))
    yield from shot('orbit')
    with override():
        set_view(direction)
        bm = bmesh.from_edit_mesh(ctx.edit_object.data)
        for e in bm.edges:
            if edge_id(e.verts) in ('+-+:+-0', '+++:+-+', '+-+:--+'):
                e.smooth = False
        bmesh.update_edit_mesh(ctx.edit_object.data, loop_triangles=False, destructive=False)
    yield from shot('classified', styled=True)
    yield from shot('ordinary')
    with override():
        overlay.show_wireframes = True
    yield from shot('overlay')
    with override():
        def center():
            mesh = bmesh.from_edit_mesh(ctx.edit_object.data)
            for edge in mesh.edges:
                if edge_id(edge.verts) == '+-+:+-0':
                    return sum((location_3d_to_region_2d(region, rv, v.co) for v in edge.verts),
                               Vector((0, 0))) / 2
            raise AssertionError('upper vertical absent')
        p = center()
        result = bpy.ops.view3d.select(location=(round(p.x), round(p.y)), deselect_all=True)
        assert 'FINISHED' in result, result
        chosen = [edge_id(e.verts) for e in bmesh.from_edit_mesh(ctx.edit_object.data).edges if e.select]
        assert chosen == ['+-+:+-0'], chosen
    print('WIRE012_PASS', len(samples), chosen, flush=True)


steps = main()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.7)
