# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private Windows Maya edit-mode pixel regressions for #107 and #103."""
import argparse
import json
import math
import os
from pathlib import Path
from statistics import median
import sys
import traceback

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))


def measure(image, points, reference=None):
    (x, y), (u, v) = points
    length = math.hypot(u - x, v - y)
    dx, dy = (u - x) / length, (v - y) / length
    contrast, colors = [], []
    for i in range(int(length)):
        def pixel(offset, source=image):
            px = math.floor(x + (i + .5) * dx - offset * dy)
            py = math.floor(y + (i + .5) * dy + offset * dx)
            return source.getpixel((px, image.height - 1 - py))
        center = [pixel(j) for j in (-2, -1, 0, 1, 2)]
        sides = [median(sum(pixel(sign * j)) / 3 for j in (6, 7, 8)) for sign in (-1, 1)]
        contrast.append(min(sides) - min(sum(c) / 3 for c in center))
        # Fix the sampling offset from the unselected wire. Picking by RGB in
        # each frame can switch to the neighboring face when the fill changes.
        offset = min(range(-2, 3), key=lambda j: sum(pixel(j, reference or image)))
        colors.append(pixel(offset))
    return {'length': length, 'contrast': contrast, 'rgb': [median(c) for c in zip(*colors)]}


def launch():
    from axismeld_monitor_runner import isolated_environment, run_private
    from PIL import Image
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--backend', choices=('vulkan', 'opengl'), required=True)
    args = parser.parse_args()
    assert __debug__ and sys.platform == 'win32'
    exe = args.blender.resolve(strict=True)
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(folder)
    env.update(LOCALAPPDATA=str(folder / 'local'), AXM_VIEW_BACKEND=args.backend)
    command = [str(exe), '--factory-startup', '--disable-autoexec', '--offline-mode', '--enable-event-simulate',
               '--gpu-backend', args.backend, '--window-geometry', '40', '40', '1600', '960',
               '--python-exit-code', '1', '--python', str(HERE)]
    log = folder / 'events.log'
    process = run_private(command, env, log, timeout=160)
    (folder / 'process.json').write_text(json.dumps(process), 'utf8')
    output = log.read_text('utf8', errors='replace')
    print(output[-2400:], flush=True)
    samples = json.loads((folder / 'samples.json').read_text('utf8'))
    results = {}
    with Image.open(folder / 'base.png') as base_image:
        reference = base_image.convert('RGB')
    for stage, sample in samples.items():
        with Image.open(folder / (stage + '.png')) as image:
            rgb = image.convert('RGB')
            row = {name: measure(rgb, pts, reference if 'fill' in sample else None) for name, pts in sample['edges'].items()}
            if 'fill' in sample:
                pixels = [rgb.getpixel((int(x) + i, rgb.height - 1 - int(y) + j))
                          for x, y in sample['fill'] for i in range(-3, 4) for j in range(-3, 4)]
                row['fill'] = [median(c) for c in zip(*pixels)]
            results[stage] = row
    failures = []
    for name, off in results['off'].items():
        threshold = max(16, median(off['contrast']) * .40)
        for stage in ('off', 'on'):
            edge = results[stage][name]
            hits = [c > threshold for c in edge['contrast']]
            coverage = sum(hits) / len(hits)
            cycles = sum(not a and b for a, b in zip(hits, hits[1:]))
            edge.update(threshold=threshold, coverage=coverage, cycles=cycles, median=median(edge['contrast']))
            valid = coverage > .92 if stage == 'off' else .25 < coverage < .90 and cycles >= 3
            if edge['length'] < 45 or not valid:
                failures.append((stage, name, coverage, cycles))
    for stage, expected in [('base', [0, 0, 0]), ('vertex', [4, 4, 1]), ('edge', [4, 4, 1]), ('face', [4, 4, 1])]:
        if samples[stage]['selected'] != expected:
            failures.append((stage, 'selection', samples[stage]['selected']))
        row = results[stage]
        delta = math.dist(row['fill'], results['base']['fill'])
        row['fill_delta'] = delta
        if not (delta > 35 if stage == 'face' else delta < 15):
            failures.append((stage, 'fill', delta))
        for name in samples[stage]['edges']:
            edge = row[name]
            r, g, b = edge['rgb']
            delta = math.dist(edge['rgb'], results['base'][name]['rgb'])
            edge['base_delta'] = delta
            if stage == 'edge':
                valid = delta > 75 and r > 145 and r - g > 35 and g - b > 15
            else:
                valid = delta < 45 and r - b < 45 and max(r, g, b) < 155
            if not valid:
                failures.append((stage, name, edge['rgb'], delta))
    for stage in ('off', 'on'):
        if samples[stage]['topology'] != [12, 20, 10, 10, 5]:
            failures.append((stage, 'topology', samples[stage]['topology']))
    (folder / 'pixels.json').write_text(json.dumps({'results': results, 'failures': failures}, indent=2), 'utf8')
    assert process['samples'] and process['foreground'] == process['returncode'] == 0, process
    assert 'AXM0111_OK' in output and not any(s in output for s in (
        'Traceback', 'BLI_assert', 'ERROR runtime property', 'Not freed memory', 'Error: Python:')), log
    assert not failures, failures
    print('AXM0111_PIXELS_OK', folder)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy
import bmesh
import gpu
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector
from axismeld import polygon_display
from axismeld_scene_fixture import ensure_factory_objects

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.app.background
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT) and not bpy.data.filepath
ctx = bpy.context
ctx.preferences.use_preferences_save = ctx.preferences.view.show_splash = False


def wait(count=8):
    for _ in range(count):
        yield


def check_seam_batches(obj):
    from axismeld.uv_editor import display, geometry, overlay
    from types import SimpleNamespace
    from unittest.mock import patch
    bm = bmesh.from_edit_mesh(obj.data)
    uv = bm.loops.layers.uv.verify()
    for i, face in enumerate(bm.faces):
        for corner, loop in enumerate(face.loops):
            loop[uv].uv = (i + .1 * (corner % 2), .1 * (corner // 2))
    bm.edges.ensure_lookup_table()
    cuts = tuple(overlay._cuts(bm, None))
    assert len(cuts) == 20
    tools = ctx.tool_settings
    tools.use_uv_select_sync = True
    tools.mesh_select_mode = (False, True, False)
    def pick(n):
        for e in bm.edges:
            e.select = False
        bm.edges[cuts[n][0]].select = True
    overlay._cache.clear()
    def vertices(shader, mode, data):
        assert mode == 'LINES'
        return tuple(data['pos'])
    with patch('gpu_extras.batch.batch_for_shader', vertices):
        for i in (0, 1, 0):
            pick(i)
            plain, chosen = overlay._batch(obj, None, True)
            assert len(plain) == 38 and chosen == cuts[i][1]
            whole, other = overlay._batch(obj, None, False)
            assert len(whole) == 40 and other is None
        overlay._cache.clear()
    uv_view = SimpleNamespace(show_stretch=False, show_faces=False)
    probes = {}
    m = geometry.UVMap(obj, tools, from_mesh=True)
    data = display._overlay_geometry([m], uv_view, None, {'border': True}, True, probes)
    assert len(data[0][1]) == 4
    pick(1)
    assert not display._borders_current([obj], probes, tools)
    tools.use_uv_select_sync = False
    bpy.ops.mesh.select_all(action='SELECT')
    tools.uv_select_mode = 'EDGE'
    for face in bm.faces:
        for loop in face.loops:
            loop.uv_select_edge = False
    bm.faces.ensure_lookup_table()
    bm.faces[0].loops[0].uv_select_edge = True
    m = geometry.UVMap(obj, tools)
    data = display._overlay_geometry([m], uv_view, None, {'border': True}, True, probes)
    assert len(data[0][1]) == 2 and display._borders_current([obj], probes, tools)
    bm.faces[0].loops[0].uv_select_edge = False
    bm.faces[0].loops[1].uv_select_edge = True
    assert not display._borders_current([obj], probes, tools)
    bpy.ops.mesh.select_all(action='DESELECT')
    print('AXM0111_SEAMS_OK', flush=True)


def suite():
    assert gpu.platform.backend_type_get().lower() == os.environ['AXM_VIEW_BACKEND']
    ensure_factory_objects()
    win = ctx.window
    preset = bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig')
    assert preset and bpy.utils.keyconfig_set(preset)
    yield from wait(10)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(23)
    area, = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    region = next(r for r in area.regions if r.type == 'WINDOW')
    view = area.spaces.active
    rv, overlay = view.region_3d, view.overlay
    theme = ctx.preferences.themes[0].view_3d
    theme.wire = theme.wire_edit = (.025, .025, .025)
    theme.vertex_select = theme.edge_select = theme.edge_mode_select = (1, .55, .015)
    theme.face_select = theme.face_mode_select = (1, .35, .015, .65)
    overlay.show_overlays = overlay.show_faces = True
    overlay.show_floor = overlay.show_ortho_grid = overlay.show_axis_x = overlay.show_axis_y = False
    overlay.show_cursor = view.show_gizmo = False
    overlay.show_wireframes = True
    overlay.wireframe_threshold = overlay.wireframe_opacity = 1.0
    view.shading.type, view.shading.light, view.shading.color_type = 'SOLID', 'FLAT', 'SINGLE'
    view.shading.single_color = (.65, .65, .65)
    view.shading.background_type, view.shading.background_color = 'VIEWPORT', (.45, .45, .45)
    view.shading.show_xray = view.shading.show_object_outline = False
    samples = {}
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    command = 'display.soft_hard_edges'

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    def project(co):
        p = location_3d_to_region_2d(region, rv, Vector(co))
        return (region.x + p.x, region.y + p.y)

    for cube in (True, False):
        verts = [(x, y, z) for z in ((-1, 0, 1) if cube else (0,)) for x, y in corners]
        faces = [(3, 2, 1, 0), (8, 9, 10, 11)] if cube else [(0, 1, 2, 3)]
        if cube:
            faces += [(k+i, k+(i+1)%4, k+4+(i+1)%4, k+4+i) for k in (0, 4) for i in range(4)]
        pairs = {'upper': (8, 9), 'middle': (4, 5), 'bottom': (0, 1), 'left': (0, 4), 'right': (6, 10)} if cube else {
            str(i): (i, (i+1)%4) for i in range(4)}
        with override():
            if ctx.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')
            for ob in tuple(ctx.visible_objects):
                ob.hide_set(True)
            mesh = bpy.data.meshes.new('0111 Components')
            mesh.from_pydata(verts, [], faces)
            for poly in mesh.polygons:
                poly.use_smooth = False
            mesh.update()
            obj = bpy.data.objects.new(mesh.name, mesh)
            ctx.collection.objects.link(obj)
            ctx.view_layer.objects.active = obj
            obj.select_set(True)
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='DESELECT')
            rv.view_perspective, rv.view_location, rv.view_distance = 'ORTHO', (0, 0, 0), 8
            rv.view_rotation = (-Vector((4, -7, 4))).to_track_quat('-Z', 'Y') if cube else Quaternion((1, 0, 0, 0))
            area.tag_redraw()
        yield from wait()
        xs, ys = zip(*(project(v) for v in verts))
        rv.view_distance *= max((max(xs)-min(xs))/region.width, (max(ys)-min(ys))/region.height) / .68
        for stage in (('off', 'on') if cube else ('base', 'vertex', 'edge', 'face')):
            with override():
                if polygon_display.state(ctx, command)[1] != (stage == 'on'):
                    assert bpy.ops.view3d.axismeld_polygon_guides(command=command) == {'FINISHED'}
                bpy.ops.mesh.select_all(action='DESELECT')
                mode = 'EDGE' if cube else {'base': 'VERT', 'vertex': 'VERT', 'edge': 'EDGE', 'face': 'FACE'}[stage]
                ctx.tool_settings.mesh_select_mode = tuple(m == mode for m in ('VERT', 'EDGE', 'FACE'))
                bm = bmesh.from_edit_mesh(mesh)
                bm.select_mode = {mode}
                bm.select_history.clear()
                bm.faces.active = None
                if not cube and stage != 'base':
                    for elem in {'VERT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[mode]:
                        elem.select_set(True)
                bm.select_flush_mode()
                bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
                area.tag_redraw()
            yield from wait(10)
            with override():
                bm = bmesh.from_edit_mesh(mesh)
                groups = (bm.verts, bm.edges, bm.faces)
                edges = {frozenset(v.index for v in e.verts) for e in bm.edges}
                row = {'selected': [sum(e.select for e in group) for group in groups], 'edges': {}}
                row['topology'] = [len(g) for g in groups] + [sum(len(f.verts) == 4 and not f.smooth for f in bm.faces),
                                   sum(frozenset(pair) in edges for pair in pairs.values())]
                for name, (a, b) in pairs.items():
                    row['edges'][name] = [project(Vector(verts[a]).lerp(Vector(verts[b]), t)) for t in (.16, .84)]
                if not cube:
                    row['fill'] = [project((x*.4, y*.4, 0)) for x, y in corners]
                assert bpy.ops.screen.screenshot(filepath=str(ROOT / (stage + '.png'))) == {'FINISHED'}
                samples[stage] = row
                (ROOT / 'samples.json').write_text(json.dumps(samples, indent=2), 'utf8')
        if cube:
            with override():
                check_seam_batches(obj)
    print('AXM0111_OK', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.8)
