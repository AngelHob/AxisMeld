# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#107. Real one-shot Multi-Cut. Analyze wires.json with axismeld_012_wires.py."""
import json
import os
from pathlib import Path
import sys
import traceback

def inspect_samples(folder):
    """Supplement the shared ordinary-stroke test with zone counts and a mirror control."""
    from PIL import Image
    data = json.loads((folder / 'wires.json').read_text('utf8'))
    report = json.loads((folder / 'wire-profiles.json').read_text('utf8'))
    assert not report['failures']
    zones = {}
    mirror = 'rear' in data
    assert len(data) == (6 if mirror else 10)
    for zone in ('upper', 'lower', 'ring'):
        readings = [report['readings'][stage][key] for stage, row in data.items()
                    for key, edge in row['edges'].items() if edge['zone'] == zone]
        zones[zone] = {'count': len(readings), 'max_gap': max(r['longest_gap'] for r in readings),
                       'min_band': min(r['band_fraction'] for r in readings)}
    probes = {}
    for stage, row in data.items():
        assert row['topology'] == [12, 20, 10] and not row['modal']
        assert len(row['edges']) + len(row['highlighted']) == 14
        if not mirror:
            continue
        x, y = row['pointer']
        with Image.open(folder / (stage + '.png')) as shot:
            image = shot.convert('RGB')
        y = image.height - 1 - y
        pixels = []
        for i in range(x - 8, x + 9):
            for j in range(y - 8, y + 9):
                r, g, b = image.getpixel((i, j))
                if r < 20 and g > 245 and b > 220:
                    pixels.append((r, g, b))
        probes[stage] = {'count': len(pixels), 'colors': sorted(set(pixels))}
    output = {'backend': data[next(iter(data))]['backend'], 'zones': zones, 'cyan': probes}
    (folder / 'cut-zones.json').write_text(json.dumps(output, indent=2), 'utf8')
    if mirror:
        assert probes['off']['count'] == 0
        assert all(probes[key]['count'] > 0 for key in ('rear', 'world', 'rear_vertex'))
    print('CUT_ZONES_PASS', output)


if 'bpy' not in sys.modules:
    assert __debug__ and len(sys.argv) == 2
    inspect_samples(Path(sys.argv[1]).resolve(strict=True))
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
assert not (ROOT / 'wires.json').exists()
ctx.preferences.view.show_splash = ctx.preferences.use_preferences_save = False


def settle(frames=5):
    for _ in range(frames):
        yield


def visible(mesh, region, rv):
    """Convex cube, identity object matrix, no face hidden or crossing the near plane."""
    topology = [len(g) for g in (mesh.verts, mesh.edges, mesh.faces)]
    assert topology == [12, 20, 10], topology
    assert sum(abs(v.co.z) < .02 for v in mesh.verts) == 4
    eye = rv.view_matrix.inverted().translation
    edges = {}
    for edge in mesh.edges:
        assert not edge.hide and len(edge.link_faces) == 2
        if not any(f.normal.dot(eye - f.calc_center_median()) > 0 for f in edge.link_faces):
            continue
        a, b = edge.verts
        label = ':'.join(sorted(''.join('0' if abs(x) < .02 else '+' if x > 0 else '-'
                                       for x in v.co) for v in edge.verts))
        ends = []
        for t in (.13, .87):
            p = location_3d_to_region_2d(region, rv, a.co.lerp(b.co, t))
            assert p and 8 < p.x < region.width - 8 and 8 < p.y < region.height - 8, p
            ends.append((region.x + p.x, region.y + p.y))
        z = (a.co.z + b.co.z) / 2
        edges[label] = {'ends': ends, 'soft': edge.smooth, 'selected': edge.select,
                        'zone': 'upper' if z > .1 else 'lower' if z < -.1 else 'ring'}
    assert len(edges) == 14, edges.keys()
    return topology, edges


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
    obj = bpy.data.objects['Cube']
    samples = {}
    pointer = []
    case = os.environ.get('AXISMELD_CUT_CASE', 'CUT')
    assert case in {'CUT', 'MIRROR', 'OVERLAP'}
    initial = space.clip_start
    direction = (7, -3, 3.1)
    orbit = (-5, 6, 4)

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    def view(axis, clip):
        space.clip_start = clip
        rv.view_location = (0, 0, 0)
        rv.view_rotation = (-Vector(axis)).to_track_quat('-Z', 'Y')
        rv.view_perspective = 'PERSP'
        rv.view_distance = 5.05
        area.tag_redraw()

    def event(key, value='PRESS', ctrl=False):
        win.event_simulate(type=key, value=value, x=pointer[0], y=pointer[1], ctrl=ctrl)

    def capture(name):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (name + '.png'))) == {'FINISHED'}

    def shot(name, ref='front', *, knife=False, raw=False, object_mode=False):
        yield from settle()
        with override():
            assert overlay.show_overlays and space.shading.type == 'SOLID' and not space.shading.show_xray
            assert ctx.mode == ('OBJECT' if object_mode else 'EDIT_MESH')
            tool = win.workspace.tools.from_space_view3d_mode(ctx.mode).idname
            modal = [op.bl_idname for op in win.modal_operators]
            assert 'MESH_OT_knife_tool' not in modal, modal
            if object_mode:
                assert not obj.select_get() and overlay.show_wireframes and not ctx.selected_objects
                bm = bmesh.new()
                try:
                    bm.from_mesh(obj.data)
                    bm.normal_update()
                    topology, edges = visible(bm, region, rv)
                finally:
                    bm.free()
            else:
                assert tool == ('builtin.knife' if knife else 'builtin.select_box'), tool
                topology, edges = visible(bmesh.from_edit_mesh(obj.data), region, rv)
            # Native knife can select its new edges. The dark-stroke checker must not
            # interpret an orange selected edge as a missing black one.
            highlighted = {k: e for k, e in edges.items() if e['selected']}
            assert not highlighted or (raw and all(e['zone'] == 'ring' for e in highlighted.values()))
            edges = {k: e for k, e in edges.items() if not e['selected']}
            samples[name] = {
                'edges': edges, 'highlighted': highlighted, 'topology': topology, 'styled': False,
                'reference': ref, 'backend': gpu.platform.backend_type_get(), 'tool': tool,
                'mode': ctx.mode, 'modal': modal, 'selected': obj.select_get(), 'pointer': list(pointer),
                'threshold': overlay.wireframe_threshold, 'wires': overlay.show_wireframes,
                'clip': space.clip_start, 'far': space.clip_end, 'matrix': [list(r) for r in rv.perspective_matrix],
                'select_mode': list(ctx.tool_settings.mesh_select_mode),
                'mirror_x': obj.data.use_mirror_x, 'world': space.axismeld_world_mirror_axis,
                'soft': ctx.tool_settings.use_proportional_edit,
                'xray_components': space.axismeld_xray_components,
            }
            capture(name)
            (ROOT / 'wires.json').write_text(json.dumps(samples, indent=2), 'utf8')
            print('CUT_VISIBLE', name, len(edges), tool, modal, flush=True)

    if case == 'OVERLAP':
        from axismeld_012_overlap import sample
        yield from sample(ctx, ROOT, win, area, region, space, obj, override, settle, capture, view, direction)
        return

    with override():
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_mode(type='EDGE')
        bpy.ops.mesh.select_all(action='DESELECT')
        assert not polygon_display.state(ctx, 'display.soft_hard_edges')[1]
        view(direction, initial)
        if case == 'MIRROR':
            assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
            bm = bmesh.from_edit_mesh(obj.data)
            vertical = [e for e in bm.edges if abs(e.verts[0].co.z-e.verts[1].co.z) > 1.99]
            bmesh.ops.subdivide_edges(bm, edges=vertical, cuts=1, use_grid_fill=True)
            bm.normal_update()
            for geometry in (bm.faces, bm.edges, bm.verts):
                for element in geometry:
                    element.select = False
            # From (7,-3,3.1) the rear vertical is hidden by the cube. Its X partner
            # on the right silhouette is visible without introducing a selected stroke.
            rear = next(e for e in bm.edges if all(v.co.x < 0 and v.co.y > 0 and v.co.z >= -.01
                                                   for v in e.verts))
            rear.select_set(True)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(obj.data, destructive=True)
            obj.data.use_mirror_x = True
        else:
            assert bpy.ops.wm.tool_set_by_id(name='builtin.knife') == {'FINISHED'}
    yield from settle(8)
    if case == 'MIRROR':
        with override():
            assert space.axismeld_soft_colors_supported()
            p = location_3d_to_region_2d(region, rv, Vector((1, 1, 0)))
            pointer[:] = region.x + round(p.x), region.y + round(p.y)
        # This field denotes the probe location here. Keep the real cursor away.
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=region.x+80, y=region.y+80)
        yield from shot('rear')
        space.axismeld_xray_components = True
        area.tag_redraw()
        yield from shot('rear_components')
        space.axismeld_xray_components = False
        obj.data.use_mirror_x = False
        area.tag_redraw()
        yield from shot('off')
        space.axismeld_world_mirror_axis = 'X'
        area.tag_redraw()
        yield from shot('world')
        with override():
            space.axismeld_world_mirror_axis = 'LOCAL'
            obj.data.use_mirror_x = True
            assert bpy.ops.mesh.select_mode(type='VERT') == {'FINISHED'}
            bpy.ops.mesh.select_all(action='DESELECT')
            bm = bmesh.from_edit_mesh(obj.data)
            src = next(v for v in bm.verts if v.co.x < 0 and v.co.y > 0 and abs(v.co.z) < .01)
            src.select_set(True)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(obj.data, destructive=False)
        yield from shot('rear_vertex')
        with override():
            ts = ctx.tool_settings
            ts.proportional_size = 1.1
            ts.use_proportional_edit = ts.use_proportional_connected = True
            area.tag_redraw()
        yield from shot('connected')
        overlay.show_overlays = False
        area.tag_redraw()
        yield from settle()
        with override():
            capture('front-clear')
        print('MIRROR_VISIBLE_PASS', len(samples), flush=True)
        return
    with override():
        p = location_3d_to_region_2d(region, rv, Vector((1, 1, 0)))
        pointer[:] = region.x + round(p.x), region.y + round(p.y)
    event('MOUSEMOVE', 'NOTHING')
    event('LEFT_CTRL', ctrl=True)
    event('MOUSEMOVE', 'NOTHING', ctrl=True)
    yield from settle()
    with override():
        capture('preview')
    event('LEFTMOUSE', ctrl=True)
    event('LEFTMOUSE', 'RELEASE', ctrl=True)
    yield from shot('ctrl', knife=True, raw=True)
    event('LEFT_CTRL', 'RELEASE')
    yield from shot('released', knife=True, raw=True)
    with override():
        bpy.ops.mesh.select_all(action='DESELECT')
    yield from shot('hover', knife=True)
    pointer[:] = region.x + region.width // 5, region.y + region.height // 4
    event('MOUSEMOVE', 'NOTHING')
    yield from shot('away', knife=True)
    with override():
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    yield from shot('exit')
    for ref, axis, clip in (('orbit', orbit, initial), ('near', direction, .001), ('normal', direction, .1)):
        view(axis, clip)
        yield from shot(ref, ref)
    with override():
        view(direction, initial)
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        bpy.ops.object.select_all(action='DESELECT')
        overlay.show_wireframes = True
        overlay.wireframe_threshold = 1.0
    yield from shot('object', object_mode=True)
    view(orbit, initial)
    yield from shot('object_orbit', 'orbit', object_mode=True)
    overlay.show_overlays = False
    for ref, axis, clip in (('front', direction, initial), ('orbit', orbit, initial),
                            ('near', direction, .001), ('normal', direction, .1)):
        view(axis, clip)
        yield from settle()
        with override():
            for stage, record in samples.items():
                if record['reference'] == ref:
                    assert record['matrix'] == [list(r) for r in rv.perspective_matrix], stage
            capture(ref + '-clear')
    print('CUT_VISIBLE_PASS', len(samples), flush=True)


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
