# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#96 and #97. Disposable factory window, offline, --enable-event-simulate."""
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d, region_2d_to_location_3d
from mathutils import Quaternion, Vector
import numpy as np

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT))
assert __debug__ and not bpy.app.background and not bpy.data.filepath and not bpy.app.online_access
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
C.preferences.edit.use_global_undo = True
C.preferences.edit.use_enter_edit_mode = False


def wait(n=5):
    for _ in range(n):
        yield


def suite():
    win, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    center = Vector((region.width // 2, region.height // 2))
    mouse = [int(center.x), int(center.y)]

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def send(button, value='PRESS', **kw):
        win.event_simulate(type=button, value=value, x=region.x + mouse[0], y=region.y + mouse[1], **kw)

    def move(point, **kw):
        mouse[:] = tuple(round(v) for v in point)
        send('MOUSEMOVE', 'NOTHING', **kw)
        yield from wait(3)

    def click(button, **kw):
        send(button, **kw)
        send(button, 'RELEASE', **kw)
        yield from wait()

    def modal(expected=None):
        actual = [op.bl_idname for op in win.modal_operators]
        assert actual == ([expected] if expected else []), (expected, actual)

    def screenshot(name):
        path = ART / (name + '.png')
        with view():
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        return path

    def verify_outline(points):
        # The rendered gold stroke must cover the placed base AND the edge to the cursor.
        image = bpy.data.images.load(str(screenshot('019-polygon-outline')), check_existing=False)
        try:
            w, h = image.size
            rgba = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(rgba)
            r, g, b = rgba.reshape(h, w, 4)[:, :, :3].transpose(2, 0, 1)
            gold = (r > .6) & (g > .4) & (g > b * 1.3) & (r >= g)
            for a, b in zip(points, points[1:] + points[:1]):
                samples = [a.lerp(b, float(t)) for t in np.linspace(.09, .91, 80)]
                coverage = []
                for p in samples:
                    x, y = region.x + round(p.x), region.y + round(p.y)
                    coverage.append(gold[y-2:y+3, x-2:x+3].any())
                print('OUTLINE', tuple(a), tuple(b), np.mean(coverage), flush=True)
                assert np.mean(coverage) > .95
        finally:
            bpy.data.images.remove(image)

    with view():
        for obj in tuple(C.scene.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        C.scene.cursor.location = (0, 0, 0)
        rv = C.region_data
        rv.view_rotation = Quaternion((1, 0, 0, 0))
        rv.view_location = (0, 0, 0)
        rv.view_perspective = 'PERSP'
        rv.view_distance = 6
        area.spaces.active.axismeld_snap_target = 'OFF'
        rv.update()
        assert bpy.ops.ed.undo_push(message='Before Create Polygon') == {'FINISHED'}
    yield from move(center)
    yield from wait(8)
    polygon = 'MESH_OT_axismeld_create_polygon'
    bevel = 'MESH_OT_bevel'
    with view():
        assert bpy.ops.mesh.axismeld_create_polygon('INVOKE_DEFAULT', True) == {'RUNNING_MODAL'}
    corners = [center + Vector(d) for d in ((-88, -65), (88, -65), (88, 65), (-88, 65))]
    targets = [region_2d_to_location_3d(region, rv, p, Vector((0, 0, 0))) for p in corners]
    for i, p in enumerate(corners[:3]):
        yield from move(p)
        yield from click('LEFTMOUSE')
        if i == 1:
            yield from click('RIGHTMOUSE')
        modal(polygon)
    yield from move(corners[-1])
    verify_outline(corners)
    for button, delta in (('LEFTMOUSE', (44, 24)), ('MIDDLEMOUSE', (18, 17)), ('RIGHTMOUSE', (-36, 9))):
        yield from move(center)
        old = rv.perspective_matrix.copy()
        send('LEFT_ALT', alt=True)
        send(button, alt=True)
        yield from wait(2)
        yield from move(center + Vector(delta), alt=True)
        # Releasing Alt first must never turn a dolly release into a polygon confirmation.
        send('LEFT_ALT', 'RELEASE')
        send(button, 'RELEASE')
        yield from wait()
        modal(polygon)
        assert old != rv.perspective_matrix, ('navigation', button)
        assert not win.scene.objects
    distance = rv.view_distance
    send('WHEELUPMOUSE')
    yield from wait()
    assert abs(rv.view_distance - distance) > 1e-5
    modal(polygon)
    yield from click('Z', ctrl=True)
    yield from click('Y', ctrl=True)
    yield from move(location_3d_to_region_2d(region, rv, targets[-1]))
    yield from click('LEFTMOUSE')
    modal(polygon)
    yield from move(center)
    screenshot('019-polygon-navigated')
    yield from click('RIGHTMOUSE')
    modal()
    obj, = win.scene.objects
    face, = obj.data.polygons
    assert tuple(face.vertices) == (0, 1, 2, 3)
    verts = [obj.matrix_world @ v.co for v in obj.data.vertices]
    errors = [(actual - target).length for actual, target in zip(verts, targets, strict=True)]
    assert max(errors[:3]) < 1e-4 and errors[3] < .04 and abs(verts[3].z) < 1e-4, (errors, verts)
    with view():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    assert not win.scene.objects
    print('PASS #96 navigation, point history, 4 corners, RMB and undo', errors, flush=True)

    with view():
        assert bpy.ops.mesh.axismeld_create_polygon('INVOKE_DEFAULT', True) == {'RUNNING_MODAL'}
    for dx in (-70, 0, 70):
        yield from move(center + Vector((dx, 0)))
        yield from click('LEFTMOUSE')
    yield from click('RIGHTMOUSE')
    modal(polygon)
    yield from click('ESC')
    modal()
    assert not win.scene.objects

    with view():
        bpy.ops.mesh.primitive_cube_add(size=2)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='EDGE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        edge, = (e for e in bm.edges if all(v.co.x > .9 and v.co.y > .9 for v in e.verts))
        edge.select_set(True)
        bm.select_history.add(edge)
        bmesh.update_edit_mesh(C.edit_object.data)
        del bm, edge
        assert bpy.ops.ed.undo_push(message='Before Bevel') == {'FINISHED'}

    def mesh():
        bm = bmesh.from_edit_mesh(win.view_layer.objects.active.data)
        return sorted(tuple(round(v, 5) for v in vert.co) for vert in bm.verts)

    def width():
        return 1 - max(x for x, y, _ in mesh() if y == 1)

    def drag(dx):
        yield from move(center)
        send('MIDDLEMOUSE')
        yield from wait(2)
        yield from move(center + Vector((dx, 0)))
        send('MIDDLEMOUSE', 'RELEASE')
        yield from wait()
        modal(bevel)

    yield from move(center)
    baseline = mesh()
    assert len(baseline) == 8
    yield from click('B', ctrl=True)
    modal(bevel)
    token = list(win.modal_operators)[0].as_pointer()
    initial = mesh()
    assert len(initial) == 10 and abs(width() - .1) < 1e-4, initial
    yield from move(center + Vector((-45, 20)))
    assert mesh() == initial
    yield from click('A')
    yield from drag(28)
    changed = mesh()
    amount = width()
    assert amount > .1 and len(changed) == 10, changed
    yield from click('S')
    yield from move(center + Vector((70, 30)))
    assert mesh() == changed
    yield from drag(72)
    multi = mesh()
    assert len(multi) > len(changed) and width() == amount, (amount, multi)
    yield from click('P')
    yield from drag(12)
    profile = mesh()
    assert len(profile) == len(multi) and width() == amount and profile != multi
    yield from click('A')
    yield from drag(-10)
    final = mesh()
    assert len(final) == len(multi) and 0 < width() < amount
    assert list(win.modal_operators)[0].as_pointer() == token
    screenshot('019-bevel')
    yield from click('RET')
    modal()
    assert mesh() == final
    with view():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    assert mesh() == baseline
    yield from click('B', ctrl=True)
    yield from drag(15)
    yield from click('ESC')
    modal()
    assert mesh() == baseline
    # A tool shortcut should accept the preview, then select the requested tool.
    yield from click('B', ctrl=True)
    yield from drag(18)
    preview = mesh()
    yield from click('W')
    yield from wait()
    modal()
    assert mesh() == preview and win.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.move'
    with view():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    assert mesh() == baseline
    print('PASS #97 default, MMB A/S/P/A, confirm, undo, Esc, W', amount, len(multi), flush=True)

    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('Blender', 'keyconfig'))
    yield from wait(10)
    with view():
        assert bpy.ops.mesh.bevel('INVOKE_DEFAULT', True, affect='EDGES') == {'RUNNING_MODAL'}
    assert mesh() == baseline
    yield from click('ESC')
    modal()
    assert mesh() == baseline
    print('AXISMELD_019_TOOLS_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1)
