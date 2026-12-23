# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Drive Knife with actual window events and measure cut vertices in projected pixels.

On Windows run with --blender <exe> --output <new directory>. The private
desktop runner isolates the profile and enables simulated events.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import traceback

KNIFE = 'MESH_OT_knife_tool'
MAYA = 'AxisMeld_Maya_2026'
# name, entry, geometry, horizontal offset in UI pixels, expected landing.
CASES = (
    ('outline6', 'shortcut', 'outline', 6, 'edge'),
    ('outline12', 'K', 'outline', 12, 'edge'),
    ('end12', 'shortcut', 'exit', 12, 'edge'),
    ('perspective12', 'shortcut', 'perspective', 12, 'edge'),
    ('other-object', 'shortcut', 'multi', 12, 'edge'),
    ('inside12', 'shortcut', 'split', 12, 'edge'),
    ('visible', 'tool', 'split', 4, 'edge'),
    ('dense', 'shortcut', 'dense', 5, 'edge'),
    ('occluded', 'shortcut', 'overlap', 12, 'edge'),
    ('free', 'shortcut', 'split', 36, 'raw'),
    ('ignore', 'shortcut', 'ignore', 7, 'raw'),
    ('midpoint', 'shortcut', 'midpoint', 7, 'middle'),
    ('native', 'native', 'split', 12, 'raw'),
    ('native-ignore', 'native', 'ignore', 7, 'raw'),
    ('native-midpoint', 'native', 'midpoint', 7, 'middle'),
)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--endpoint', action='store_true', help='Only the 2 px first-step regression')
    parser.add_argument('--preview', action='store_true', help='Check actual hover screenshots before clicking')
    args = parser.parse_args()
    if sys.platform != 'win32':
        raise SystemExit('The private desktop runner requires Windows')
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    binary = args.blender.resolve(strict=True)
    target = args.output.resolve()
    target.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(target)
    env['AXISMELD_TEST_ARTIFACTS'] = str(target)
    env['AXISMELD_KNIFE_ENDPOINT'] = str(int(args.endpoint))
    env['AXISMELD_KNIFE_PREVIEW'] = str(int(args.preview or args.endpoint))
    # Exercise the normal AxisMeld startup with an empty isolated profile. Factory
    # startup may put Blender's first-run popup over the viewport before the timer.
    command = [str(binary), '--offline-mode', '--disable-autoexec',
               '--enable-event-simulate', '--window-geometry', '80', '80', '1680', '980',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = target / 'run.log'
    result = run_private(command, env, log)
    output = log.read_bytes()
    sys.stdout.buffer.write(output)
    evidence = target / 'knife-edges.json'
    records = json.loads(evidence.read_text('utf8')) if evidence.exists() else []
    result['passed'] = (not result['returncode'] and b'Traceback' not in output and
                        b'AXISMELD_KNIFE_EDGE_PASS' in output and
                        [r['case'] for r in records if r['passed']] ==
                        (['endpoint2'] if args.endpoint else [case[0] for case in CASES]))
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    (target / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print(result)
    if not result['passed']:
        raise SystemExit(1)


def settle(count=5):
    for _ in range(count):
        yield


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    import bmesh
    import bpy
    from bpy_extras.view3d_utils import location_3d_to_region_2d, region_2d_to_origin_3d, region_2d_to_vector_3d
    from mathutils import Quaternion, Vector, geometry as geom

    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
    art = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', root))
    assert not bpy.app.background and os.environ.get('AXISMELD_TEST_DESKTOP')
    assert not bpy.data.filepath and not bpy.app.online_access
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    C = bpy.context
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = False
    C.preferences.view.show_tooltips = False
    C.preferences.edit.use_global_undo = True
    art.mkdir(parents=True, exist_ok=True)
    results = []
    preview = os.environ.get('AXISMELD_KNIFE_PREVIEW') == '1'
    if preview:
        # Isolate just the edge and snap point in screenshots, independent of the mesh color.
        theme = C.preferences.themes[0].user_interface
        theme.gizmo_a = (1, 0, 1)
        theme.gizmo_secondary = (0, 1, 1)
    win = C.window
    wm = C.window_manager
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    center = [region.width // 2, region.height // 2]
    pointer = [region.x + center[0], region.y + center[1]]
    scale = C.preferences.system.ui_scale
    side = int(min(210 * scale, region.width * .25, region.height * .32))
    assert side > 85 * scale, (region.width, region.height, scale)
    high = round(side * .58)
    target_name = C.active_object.name
    guard_name = 'Knife active companion'
    assert guard_name not in bpy.data.objects

    def override():
        return C.temp_override(window=win, area=area, region=region)

    def event(key, value='PRESS', **mods):
        win.event_simulate(type=key, value=value, x=pointer[0], y=pointer[1], **mods)

    def tap(key, ctrl=False, shift=False):
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        if len(key) == 1 and not ctrl:
            event(key, unicode=key.lower())
        else:
            event(key, ctrl=ctrl, shift=shift)
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from settle()

    def move(x, y, **mods):
        pointer[:] = region.x + center[0] + x, region.y + center[1] + y
        event('MOUSEMOVE', 'NOTHING', **mods)
        yield from settle(3)

    def tool():
        return win.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname

    def owners():
        return [op.bl_idname for op in win.modal_operators]

    def project(co):
        p = location_3d_to_region_2d(region, region.data, co)
        return (round(p.x - center[0], 3), round(p.y - center[1], 3), round(co.z, 4))

    def marker(tag, expected, shown, report):
        import numpy as np
        path = art / (tag + '.png')
        with override():
            bpy.ops.screen.screenshot(filepath=str(path))
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            width, height = image.size
            pixels = np.empty(width * height * 4, dtype=np.float32)
            image.pixels.foreach_get(pixels)
            pixels = pixels.reshape(height, width, 4)
            x = region.x + center[0] + expected[0]
            y = region.y + center[1] + expected[1]
            w, h = round(5 * scale), round(33 * scale)
            r, g, b = pixels[y - h:y + h, x - w:x + w, :3].transpose(2, 0, 1)
            edge = (r > .65) & (b > .65) & (g < .15)
            point = (r < .15) & (g > .65) & (b > .65)
            ep, pp = int(edge.sum()), int(point[h - w:h + w].sum())
            if tag.startswith('endpoint2'):
                # Source point is a colored disk. Exclude a full-height edge highlight.
                cy, cx = np.nonzero(point[h - w:h + w])
                mid = region.y + center[1]
                r, g, b = pixels[mid - w:mid + w, x - w:x + w, :3].transpose(2, 0, 1)
                full = int(((r < .15) & (g > .65) & (b > .65)).sum())
                centroid = ([expected[0] + float(cx.mean()) + .5 - w,
                             expected[1] + float(cy.mean()) + .5 - w] if pp else None)
                report[tag] = dict(center=centroid, midEdgePixels=full, diskPixels=pp)
                assert full == 0 and pp >= 4 and math.dist(expected, centroid) < 1.5, report[tag]
        finally:
            bpy.data.images.remove(image)
        ok = (ep >= 8 and pp >= 4) if shown else (ep == 0 and pp == 0)
        report.setdefault('preview', {})[tag] = dict(
            expected=expected, shown=shown, edgePixels=ep, pointPixels=pp, passed=ok)

    def state(obj_name=target_name):
        bm = bmesh.from_edit_mesh(bpy.data.objects[obj_name].data)

        def coord(v):
            return tuple(round(x, 6) for x in v.co)

        return (tuple(C.tool_settings.mesh_select_mode),
                sorted((coord(v), v.select, v.hide) for v in bm.verts),
                sorted((sorted(map(coord, e.verts)), e.select, e.hide) for e in bm.edges),
                sorted((sorted(map(coord, f.verts)), f.select, f.hide) for f in bm.faces))

    def geometry(layout, dx):
        # Align fixture edges to integer window pixels, including odd-sized regions.
        origin = location_3d_to_region_2d(region, region.data, Vector((0, 0, 0)))
        unit = location_3d_to_region_2d(region, region.data, Vector((1, 0, 0))).x - origin.x
        coords, faces = [], []

        def grid(xs, ys, z):
            start = len(coords)
            for y in ys:
                for x in xs:
                    pixel = (x + center[0], y + center[1])
                    if layout == 'perspective':
                        # Project the pixel back onto a slanted plane, preserving the same
                        # screen-space targets while the left and right edges differ in depth.
                        ray = region_2d_to_origin_3d(region, region.data, pixel)
                        direction = region_2d_to_vector_3d(region, region.data, pixel)
                        coords.append(geom.intersect_line_plane(
                            ray, ray + direction, Vector((0, 0, 0)), Vector((.45, 0, 1))))
                    else:
                        coords.append(((pixel[0] - origin.x) / unit, (pixel[1] - origin.y) / unit, z))
            for j in range(len(ys) - 1):
                for i in range(len(xs) - 1):
                    k = start + j * len(xs) + i
                    faces.append((k, k + 1, k + 1 + len(xs), k + len(xs)))

        if layout == 'dense':
            w, h = round(20 * scale), round(16 * scale)
            grid([-side, -w, 0, w, side], [-side, -h, h, side], 0)
        elif layout == 'guard':
            grid([-side / 3, side / 3], [1.1 * side, 1.35 * side], 0)
        elif layout in {'outline', 'exit', 'perspective', 'multi'}:
            grid([-side, side], [-side, side], 0)
        else:
            grid([-side, 0, side], [-side, side], 0)
            if layout == 'overlap':
                # Back boundary exactly beneath the requested click must not attract or be cut.
                grid([-side, -dx, side], [-side, side], -1)
        return coords, faces

    def test(case, report):
        name, entry, layout, offset, landing = case
        dx = round(offset * scale)
        native = entry == 'native'
        multi = layout == 'multi'
        preset = 'Blender' if native else MAYA
        if owners():
            yield from tap('ESC')
        assert not owners(), owners()
        if wm.keyconfigs.active.name != preset or not results:
            path = next(Path(p) / (preset + '.py') for p in bpy.utils.preset_paths('keyconfig')
                        if (Path(p) / (preset + '.py')).exists())
            assert bpy.utils.keyconfig_set(str(path))
            yield from settle(12)
        assert wm.keyconfigs.active.name == preset
        with override():
            if C.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            obj = bpy.data.objects[target_name]
            C.view_layer.objects.active = obj
            obj.select_set(True)
            if guard_name in bpy.data.objects:
                guard = bpy.data.objects[guard_name]
                guard.select_set(False)
                guard.hide_set(True)
            obj.matrix_world.identity()
            region.data.view_rotation = Quaternion((1, 0, 0, 0))
            region.data.view_location = Vector((0, 0, 0))
            region.data.view_distance = 10
            region.data.view_perspective = 'PERSP' if layout == 'perspective' else 'ORTHO'
            area.spaces.active.shading.type = 'SOLID'
            area.spaces.active.shading.show_xray = False
            area.spaces.active.overlay.show_overlays = True
        yield from settle(6)
        coords, faces = geometry(layout, dx)
        report['projection'] = region.data.view_perspective
        if layout == 'perspective':
            assert region.data.is_perspective and abs(coords[0].z - coords[1].z) > .1
            report['depths'] = [round(co.z, 4) for co in coords]
        with override():
            obj = C.active_object
            obj.data.clear_geometry()
            obj.data.from_pydata(coords, [], faces)
            obj.data.update()
            if multi:
                guard = bpy.data.objects.new(guard_name, bpy.data.meshes.new(guard_name))
                C.scene.collection.objects.link(guard)
                guard_coords, guard_faces = geometry('guard', 0)
                guard.data.from_pydata(guard_coords, [], guard_faces)
                guard.data.update()
                guard.select_set(True)
                C.view_layer.objects.active = guard
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_mode(type='FACE')
            bpy.ops.mesh.select_all(action='DESELECT' if name == 'endpoint2' else 'SELECT')
            if name == 'endpoint2':
                win.workspace['axismeld_maya_layout'] = 1
                area.spaces.active.show_gizmo = True
            bpy.ops.wm.tool_set_by_id(name='builtin.select_box')
        yield from settle(8)
        original = state()
        if multi:
            report['activeMesh'] = C.active_object.name
            report['cutMesh'] = target_name
            assert C.active_object.name == guard_name and bpy.data.objects[target_name].mode == 'EDIT'
            guard_before = state(guard_name)
        before = [len(s) for s in original[1:]]
        start_positions = {row[0] for row in original[1]}
        report.update(entry=entry, preset=preset, layout=layout, offsetPx=dx, before=before,
                      scale=scale, view=[region.width, region.height], sidePx=side)
        with override():
            bpy.ops.ed.undo_push(message='Knife edge fixture ' + name)

        yield from move(0, 0)
        if preview and name == 'native':
            with override():
                bpy.ops.wm.tool_set_by_id(name='builtin.knife')
            yield from settle()
            yield from move(-4, -high)
            marker('native-tool', (0, -high), False, report)
            assert not owners() and state() == original
            with override():
                bpy.ops.wm.tool_set_by_id(name='builtin.select_box')
            yield from settle()
            yield from move(0, 0)
        if entry == 'tool':
            with override():
                assert bpy.ops.wm.tool_set_by_id(name='builtin.knife') == {'FINISHED'}
            yield from settle()
        elif entry in ('K', 'native'):
            yield from tap('K')
        else:
            yield from tap('X', ctrl=True, shift=True)
        report.update(startTool=tool(), startModal=owners())
        assert tool() == ('builtin.select_box' if native else 'builtin.knife'), ('Tool not activated', tool())
        assert owners() == ([KNIFE] if native else []), owners()

        # A horizontal outside stroke intersects the edge even without a snap.
        # Use a diagonal instead, then test the actual Y of the boundary cut.
        outline = layout in {'outline', 'exit', 'perspective', 'multi'}
        if layout == 'exit':
            points = [(-side, -high), (side + dx, high)]
            target = (side, high)
        elif outline:
            points = [(-side - dx, -high), (side, high)]
            target = (-side, -high)
        else:
            y = 0 if layout == 'dense' else -high
            h = round(8 * scale) if layout == 'dense' else high
            points = [(-side, h), (-dx, y), (side, h)]
            target = (0, 0) if landing == 'middle' else (-dx if landing == 'raw' else 0, y)
        if name == 'endpoint2':
            assert preview and not C.preferences.view.use_axismeld_blender_ui
            props = win.workspace.tools.from_space_view3d_mode('EDIT_MESH').operator_properties('mesh.knife_tool')
            props.axismeld_snap_first = True
            props.axismeld_snap_step = 'TENTH'
            props.axismeld_maya_modifiers = True
            props.axismeld_edge_color = (0, 1, 1)
            props.axismeld_vertex_color = (0, 1, 0)
            props.only_selected = False
            yield from settle(6)
            seam = sorted(project(Vector(co))[:2] for co in coords if abs(project(Vector(co))[0]) < .1)
            seam.sort(key=lambda pt: pt[1])
            assert len(seam) == 2 and abs(seam[0][1] + side) < .1 and abs(seam[1][1] - side) < .1
            points = [(0, 2 - side), (side, high)]
            target = (0, round(-.8 * side))
            report.update(seam=seam, tenthPx=-.8 * side, pointerPx=points[0])
            assert math.dist(points[0], target) > 10 * scale
            km = wm.keyconfigs.user.keymaps['3D View Tool: Edit Mesh, Knife']
            assert any(k.active and k.idname == 'mesh.axismeld_knife_dissolve' and
                       k.type == 'DEL' and k.value == 'PRESS' for k in km.keymap_items)
            yield from move(*points[0])
            yield from settle(5)
            with override():
                assert bpy.ops.mesh.axismeld_knife_dissolve.poll()
            marker('endpoint2-delete', target, True, report)
            yield from tap('DEL')
            report['deleteUnchanged'] = not owners() and state() == original
            assert report['deleteUnchanged']
            yield from move(side // 2, 0)
            yield from move(*points[0])
            yield from settle(5)
            marker(name, target, True, report)
        modifier = None
        if layout in {'ignore', 'midpoint'}:
            modifier = 'ctrl' if (layout == 'ignore') == native else 'shift'
            report['modifier'] = modifier
            # Move just inside the opposite boundary. The restored ordinary snap must
            # finish on the edge, away from its midpoint, after the modifier is released.
            points[-1] = (side - round(5 * scale), high)
        report.update(clicks=points, target=target)
        if preview and not native and not modifier and layout != 'exit' and name != 'endpoint2':
            yield from move(*points[0 if outline else 1])
            marker(name, target, landing == 'edge', report)
            if name == 'outline12':
                region.data.view_distance = 15
                yield from settle()
                marker('zoom-away', target, False, report)
                region.data.view_distance = 10
                yield from settle()
                marker('zoom-back', target, True, report)
                other = next(a for a in win.screen.areas if a.type != 'VIEW_3D' and a.height > 100)
                pointer[:] = other.x + other.width // 2, other.y + other.height // 2
                event('MOUSEMOVE', 'NOTHING')
                yield from settle()
                marker('leave-viewport', target, False, report)
                yield from move(*points[0])
                event('LEFT_SHIFT', shift=True)
                yield from move(points[0][0], points[0][1] + 1, shift=True)
                marker('before-shift', target, False, report)
                event('LEFT_SHIFT', 'RELEASE')
                yield from move(*points[0])
                marker('back-to-viewport', target, True, report)
            if name == 'inside12':
                # Invalidate coordinate caches without changing any topology counts or the tool.
                obj = C.active_object
                bm = bmesh.from_edit_mesh(obj.data)
                seam = [(v, v.co.copy()) for v in bm.verts if abs(project(v.co)[0]) < .1]
                assert len(seam) == 2
                shift = round(60 * scale)
                try:
                    for vert, co in seam:
                        vert.co.x = co.x + shift * (coords[2][0] - coords[0][0]) / (2 * side)
                    bmesh.update_edit_mesh(obj.data, destructive=False)
                    yield from settle()
                    marker('seam-away', target, False, report)
                    yield from move(shift - dx, -high)
                    marker('seam-moved', (shift, -high), True, report)
                finally:
                    for vert, co in seam:
                        vert.co = co
                    bmesh.update_edit_mesh(obj.data, destructive=False)
                yield from settle()
                yield from move(*points[1])
                marker('seam-back', target, True, report)
            assert not owners() and state() == original
        for i, xy in enumerate(points):
            mods = {modifier: True} if modifier and i == 1 else {}
            if mods:
                event('LEFT_' + modifier.upper(), **mods)
                yield from settle(2)
            yield from move(*xy, **mods)
            event('LEFTMOUSE', **mods)
            yield from settle(2)
            event('LEFTMOUSE', 'RELEASE', **mods)
            yield from settle(3)
            if mods:
                event('LEFT_' + modifier.upper(), 'RELEASE')
                yield from settle(2)
            assert owners() == [KNIFE], owners()
        assert state() == original
        yield from tap('Q')
        report.update(qTool=tool(), qModal=owners())
        if native:
            assert owners() == [KNIFE] and state() == original
            yield from tap('RET')
        assert not owners() and tool() == 'builtin.select_box', (tool(), owners())
        current = state()
        after = [len(s) for s in current[1:]]
        bm = bmesh.from_edit_mesh(bpy.data.objects[target_name].data)
        added = [project(v.co) for v in bm.verts if tuple(round(x, 6) for x in v.co) not in start_positions]
        rear = [v for v in added if layout == 'overlap' and v[2] < 0]
        error = min((math.dist(pt[:2], target) for pt in added if pt not in rear), default=None)
        report.update(after=after, newVertices=added, targetErrorPx=error, backAdded=len(rear))
        if multi:
            report['activeUnchanged'] = state(guard_name) == guard_before
        changed = current != original or (multi and not report['activeUnchanged'])
        if changed:
            yield from tap('Z', ctrl=True)
        report['undo'] = changed and not owners() and state() == original
        if multi:
            report['undo'] &= state(guard_name) == guard_before
            assert report['activeUnchanged']
        assert report['undo'], 'No cut or one undo failed to restore the original topology and selection'
        assert after[2] > before[2] and not rear
        assert error is not None and error < 1.1, (error, target)
        if name == 'endpoint2':
            first = min(added, key=lambda pt: math.dist(pt[:2], target))
            report['previewErrorPx'] = math.dist(first[:2], report[name]['center'])
            assert after == [8, 10, 3] and abs(first[1] - report['tenthPx']) < .2
            assert report['previewErrorPx'] < 1.5
        if modifier:
            assert any(math.dist(pt[:2], (side, high)) < 1.1 for pt in added), 'Snap not restored'
        if outline:
            assert after == [6, 7, 2]
        elif landing in {'edge', 'middle'}:
            assert not any(math.dist(pt[:2], points[1]) < 1.1 for pt in added), 'Off-edge vertex remained'
        if preview and name == 'outline12':
            yield from tap('K')
            yield from move(*points[0])
            marker('undo-hover', target, True, report)
            yield from tap('Q')
            marker('after-q', target, False, report)
            assert not owners() and state() == original
        assert all(item['passed'] for item in report.get('preview', {}).values()), report.get('preview')

    endpoint = os.environ.get('AXISMELD_KNIFE_ENDPOINT') == '1'
    for case in ((('endpoint2', 'tool', 'split', 2, 'first'),) if endpoint else CASES):
        report = {'case': case[0], 'passed': False}
        try:
            yield from test(case, report)
            report['passed'] = True
        except Exception as exc:
            report['failure'] = repr(exc)
            traceback.print_exc()
        results.append(report)
        (art / 'knife-edges.json').write_text(json.dumps(results, indent=2), 'utf8')
        print('KNIFE_EDGE', json.dumps(report), flush=True)
    failed = [r['case'] for r in results if not r['passed']]
    if failed:
        print('AXISMELD_KNIFE_EDGE_FAIL', failed, flush=True)
        if os.environ.get('AXISMELD_KNIFE_DIAGNOSTIC') != '1':
            raise AssertionError(failed)
    else:
        print('AXISMELD_KNIFE_EDGE_PASS', flush=True)


def run():
    import bpy
    assert os.environ.get('AXISMELD_TEST_DESKTOP')
    bpy.context.preferences.use_preferences_save = False
    bpy.context.preferences.view.show_splash = False
    steps = suite()

    def tick():
        try:
            next(steps)
            return .025
        except StopIteration:
            bpy.ops.wm.quit_blender()
        except Exception:
            traceback.print_exc()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)
        return None

    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    if 'bpy' in sys.modules:
        run()
    else:
        launch()
