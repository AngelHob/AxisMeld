# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated Maya hover checks. Run from the private desktop, without --factory-startup."""
import ctypes
import json
import os
from pathlib import Path
import sys
import time
import traceback

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector

from axismeld import polygon_display, preselection

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False


def cursor():
    # Read the cursor of this test thread only. A headless desktop may have no native handle.
    if os.name != 'nt':
        return 'unknown'
    user = ctypes.windll.user32
    user.GetCursor.restype = ctypes.c_void_p
    handle = user.GetCursor()
    if not handle:
        return None

    class IconInfo(ctypes.Structure):
        _fields_ = [('icon', ctypes.c_int), ('x', ctypes.c_uint), ('y', ctypes.c_uint),
                    ('mask', ctypes.c_void_p), ('color', ctypes.c_void_p)]

    # GHOST may load scaled or custom bitmaps. Comparing shared cursor handles
    # to LoadCursorW misses those. Read only the hotspot and free both copies.
    info = IconInfo()
    if not user.GetIconInfo(ctypes.c_void_p(handle), ctypes.byref(info)):
        return None
    for bitmap in (info.mask, info.color):
        if bitmap:
            ctypes.windll.gdi32.DeleteObject(ctypes.c_void_p(bitmap))
    return (handle, info.x, info.y)


def translate_cursor(window, context, point, observe=None):
    """Drive the actual modal operator. A private trigger bypasses only gizmo picking."""
    def mesh(name, vertices, faces=()):
        data = bpy.data.meshes.new(name)
        data.from_pydata(vertices, [], faces)
        data.update()
        obj = bpy.data.objects.new(name, data)
        window.scene.collection.objects.link(obj)
        return obj

    window.scene.objects['Cube'].hide_set(True)
    mesh('CursorTarget', [(1, -1, 1.5), (2, -1, 1.5), (1, 1, 1.5)], [(0, 1, 2)])
    probe = mesh('CursorProbe', [(0, 0, 1)])
    with context():
        C.view_layer.objects.active = probe
        probe.select_set(True)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        C.tool_settings.mesh_select_mode = (True, False, False)
        assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    settings = window.scene.tool_settings
    settings.use_snap_translate = True
    settings.snap_target = 'CENTER'
    settings.use_snap_nonedit = True
    km = C.window_manager.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    trigger = km.keymap_items.new('transform.translate', 'F20', 'PRESS')
    xy = point(0, 0)

    def position():
        return next(iter(bmesh.from_edit_mesh(probe.data).verts)).co.copy()

    def event(stage, key=None, value=None, target=None):
        if target:
            xy.update(point(*target))
        print('CURSOR_STAGE', stage, flush=True)
        if not key:
            window.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
        else:
            for val in ((value,) if value else ('PRESS', 'RELEASE')):
                window.event_simulate(type=key, value=val, **xy)
        yield from range(4)
        if observe is not None:
            observe(stage)
        print('CURSOR_RESULT', stage, tuple(position()), flush=True)

    try:
        for kind, target in (('VERTEX', (1.04, -.96)), ('EDGE', (1.04, .05)), ('FACE', (1.3, -.3))):
            settings.snap_elements = {kind}
            settings.use_snap = kind != 'VERTEX'
            yield from event(kind + '_idle', target=(0, 0))
            yield from event(kind + '_begin', 'F20')
            assert any(op.bl_idname == 'TRANSFORM_OT_translate' for op in window.modal_operators)
            if kind == 'VERTEX':
                yield from event('V_down', 'V', 'PRESS')
            yield from event(kind + '_hit', target=target)
            assert abs(position().z - 1.5) < .02
            if kind == 'VERTEX':
                yield from event('V_release', 'V', 'RELEASE')
                assert abs(position().z - 1) < .02
            elif kind == 'EDGE':
                yield from event('EDGE_leave', target=(-1, 0))
                assert abs(position().z - 1) < .02
                yield from event('EDGE_reenter', target=target)
                assert abs(position().z - 1.5) < .02
            confirm = kind == 'FACE'
            yield from event(kind + '_finish', 'RET' if confirm else 'ESC')
            assert not window.modal_operators
            assert abs(position().z - (1.5 if confirm else 1)) < .02
    finally:
        km.keymap_items.remove(trigger)
    print('AXISMELD_TRANSLATE_CURSOR_STAGES_PASS', flush=True)


def suite():
    window = C.window
    assert window.workspace.get('axismeld_maya_layout')
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    area = max((a for a in window.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    view = area.spaces.active
    rv = view.region_3d
    assert view.axismeld_preselection
    view.shading.type = 'SOLID'
    view.shading.show_xray = False
    view.overlay.show_overlays = True
    view.overlay.show_outline_selected = True
    view.show_gizmo = False
    rv.view_perspective = 'ORTHO'
    rv.view_rotation = Quaternion((1, 0, 0, 0))
    rv.view_location = Vector((0, 0, 0))
    rv.view_distance = 7
    rv.update()
    yield from range(12)
    cube = window.scene.objects['Cube']
    data = {}

    def context():
        return C.temp_override(window=window, area=area, region=region)

    def point(x, y):
        uv = location_3d_to_region_2d(region, rv, Vector((x, y, 1)))
        assert 0 < uv.x < region.width and 0 < uv.y < region.height
        return dict(x=round(uv.x + region.x), y=round(uv.y + region.y))

    def state():
        if cube.mode == 'EDIT':
            bm = bmesh.from_edit_mesh(cube.data)
            return [sum(e.select for e in seq) for seq in (bm.verts, bm.edges, bm.faces)]
        return sorted(o.name for o in window.scene.objects if o.select_get())

    def shot(name, target=None):
        before = state()
        if target is not None:
            window.event_simulate(type='MOUSEMOVE', value='NOTHING', **point(*target))
        yield from range(7)
        assert state() == before and not window.modal_operators
        data[name] = {'selection': before, 'cursor': cursor(), 'point': point(*target) if target else None}
        print('HOVER', name, data[name], flush=True)
        with context():
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (name + '.png'))) == {'FINISHED'}
        yield from range(2)

    if os.environ.get('AXISMELD_CURSOR_TRANSLATE') == '1':
        yield from translate_cursor(window, context, point)
        return

    if os.environ.get('AXISMELD_CURSOR_ONLY') == '1':
        assert os.name == 'nt'
        observations = {}
        with context():
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        yield from range(6)
        for i, tool in enumerate(('builtin.select_box', 'builtin.move', 'builtin.rotate', 'builtin.scale')):
            with context():
                bpy.ops.wm.tool_set_by_id(name=tool)
                assert window.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == tool
            yield from range(4)
            window.event_simulate(type='MOUSEMOVE', value='NOTHING', **point(.2 + .1 * i, .3))
            yield from range(5)
            observations[tool] = cursor()
        refs = {}
        for mode in ('CROSSHAIR', 'DEFAULT'):
            window.cursor_set(mode)
            refs[mode] = cursor()
        print('CURSOR_THREAD_SAMPLES', observations, refs, flush=True)
        if not all(refs.values()) or refs['CROSSHAIR'] == refs['DEFAULT']:
            print('CURSOR_UNRESOLVED: indistinguishable thread references', flush=True)
        else:
            assert all(value == refs['DEFAULT'] for value in observations.values())
            print('AXISMELD_CURSOR_ARROW_PASS', flush=True)
        print('AXISMELD_CURSOR_SAMPLE_PASS', flush=True)
        return

    cube.select_set(False)
    far = (2.2, 1.5)
    center = (.3, .32)
    yield from shot('empty', far)
    yield from shot('object', center)
    # Synthetic events do not receive WM's native INBETWEEN_MOUSEMOVE coalescing.
    for i in range(32):
        window.event_simulate(type='MOUSEMOVE', value='NOTHING', **point(-1.6 + i * .1, .3))
    yield from shot('object_leave', far)
    cube.select_set(True)
    yield from range(5)
    yield from shot('selected', center)
    cube.select_set(False)
    view.shading.show_xray = True
    yield from range(5)
    yield from shot('xray', (.25, .2))
    view.shading.show_xray = False
    with context():
        assert preselection.run(C, preselection.TOGGLE) == {'FINISHED'}
    yield from range(4)
    yield from shot('disabled', center)
    with context():
        assert preselection.run(C, preselection.TOGGLE) == {'FINISHED'}
    blocker = bpy.data.objects.new('Restricted', cube.data.copy())
    window.scene.collection.objects.link(blocker)
    blocker.location = (.3, .32, 3)
    blocker.scale = (.45,) * 3
    blocker.hide_select = True
    yield from range(6)
    yield from shot('restricted', (.35, .38))
    blocker.hide_set(True)
    yield from range(6)
    yield from shot('unblocked', center)
    cube.select_set(True)
    with context():
        C.view_layer.objects.active = cube
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    yield from range(8)
    for mode, target in (('VERT', (1, 1)), ('EDGE', (1, .1)), ('FACE', center)):
        with context():
            expected = tuple(mode == domain for domain in ('VERT', 'EDGE', 'FACE'))
            if tuple(C.tool_settings.mesh_select_mode) != expected:
                assert bpy.ops.mesh.select_mode(type=mode) == {'FINISHED'}
            assert tuple(C.tool_settings.mesh_select_mode) == expected
        yield from range(5)
        yield from shot(mode.lower(), target)
        yield from shot(mode.lower() + '_leave', far)
    with context():
        assert bpy.ops.mesh.select_mode(type='EDGE') == {'FINISHED'}
        assert bpy.ops.wm.tool_set_by_id(name='builtin.move') == {'FINISHED'}
    yield from range(6)
    yield from shot('move_edge', (1, -.1))
    with context():
        assert bpy.ops.view3d.axismeld_polygon_guides(command='display.soft_hard_edges') == {'FINISHED'}
        assert polygon_display.state(C, 'display.soft_hard_edges')[1]
    yield from range(5)
    yield from shot('style_edge', (1, -.25))
    yield from shot('style_leave', far)
    with context():
        assert bpy.ops.view3d.axismeld_polygon_guides(command='display.soft_hard_edges') == {'FINISHED'}
        assert bpy.ops.mesh.hide(unselected=True) == {'FINISHED'}
    yield from shot('hidden')
    yield from shot('hidden_move', (1, .15))
    if os.environ.get('AXISMELD_HOVER_GRID') == '1':
        with context():
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            cube.select_set(False)
            cube.hide_set(True)
            assert bpy.ops.mesh.primitive_grid_add(
                x_subdivisions=320, y_subdivisions=320, size=2, location=(0, 0, 1)) == {'FINISHED'}
            grid = C.active_object
            grid.select_set(False)
        yield from range(10)
        yield from shot('grid_object', center)
        # End-to-end timer intervals include dispatch, redraw and the 35 ms timer.
        # They are not GPU timings. Bound the number of batches on a slow machine.
        intervals = []
        for batch in range(4):
            start = time.perf_counter()
            for i in range(48):
                x = (i - 24) / 30
                window.event_simulate(type='MOUSEMOVE', value='NOTHING', **point(x, .15 * batch))
            yield
            intervals.append(round((time.perf_counter() - start) * 1000, 1))
            assert not grid.select_get()
            if intervals[-1] > 2000:
                break
        print('HOVER_GRID', len(grid.data.polygons), 'faces, batches of 48 (ms)', intervals, flush=True)
        yield from shot('grid_leave', far)
    # Calibrate only after the observations, in the isolated test window.
    if os.name == 'nt':
        window.cursor_set('CROSSHAIR')
        cross = cursor()
        window.cursor_set('DEFAULT')
        arrow = cursor()
        print('HOVER_CURSOR_REFERENCE', arrow, cross, flush=True)
        if arrow and cross and arrow != cross:
            for record in data.values():
                record['cursor'] = {arrow: 'arrow', cross: 'cross'}.get(record['cursor'], 'other')
    data['bounds'] = [point(-1, -1), point(1, 1)]
    (ROOT / 'hover.json').write_text(json.dumps(data, indent=2), encoding='utf8')
    print('AXISMELD_HOVER_STATE_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    bpy.app.timers.register(tick, first_interval=1)
