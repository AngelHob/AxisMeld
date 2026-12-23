# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ctrl+Shift+RMB in a disposable Maya workspace, using only observed button locations."""
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
import numpy as np
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_image_fixture import menu_background_mask, observed_menu_rectangles, observed_radial_rectangles

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
CASE = os.environ.get('AXISMELD_MESH_MENU_CASE', 'entry')
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT))
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.view.show_tooltips = False

HOTBOX = 'VIEW3D_OT_axismeld_hotbox'
CARDINAL = {'N', 'E', 'S', 'W'}
ALL = CARDINAL | {'NW', 'NE', 'SW', 'SE'}
CHORD = dict(ctrl=True, shift=True)


def settle(count=5):
    for _ in range(count):
        yield


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    from axismeld import hotbox_runtime, modeling_tool_entries

    win = bpy.context.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from settle(12)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from settle(20)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    scale = bpy.context.preferences.system.ui_scale
    theme = bpy.context.preferences.themes[0].user_interface
    if CASE != 'chinese':
        for colors in (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item):
            colors.inner = colors.inner_sel = (.8, .04, .65, 1)

    def override():
        return bpy.context.temp_override(window=win, area=area, region=region)

    with override():
        assert modeling_tool_entries.maya_tools_visible(bpy.context)
        hotbox_runtime.reload_settings(bpy.context, session={'schema_version': 1, 'settings': {
            'style': 'center', 'rows': [], 'transparency': 0,
            'appearance': {'theme_background': True, 'brightness': 0}}})
        # The factory cube would occlude the boundary used by the Append stroke.
        for other in bpy.context.visible_objects:
            other.hide_set(True)
        bpy.ops.mesh.primitive_plane_add()
        obj = bpy.context.active_object
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='SELECT')
        rv = bpy.context.region_data
        rv.view_perspective = 'ORTHO'
        rv.view_rotation = Quaternion((1, 0, 0, 0))
        rv.view_location = (0, 0, 0)
        rv.view_distance = 6
    yield from settle(10)
    center = region.x + region.width // 2, region.y + region.height // 2
    pointer = list(center)

    def mesh():
        assert bpy.context.mode == 'EDIT_MESH' and bpy.context.active_object == obj
        bm = bmesh.from_edit_mesh(obj.data)
        indices = {v: i for i, v in enumerate(bm.verts)}
        return (tuple(bpy.context.tool_settings.mesh_select_mode),
                tuple((tuple(v.co), v.select, v.hide) for v in bm.verts),
                tuple((tuple(indices[v] for v in e.verts), e.select, e.hide) for e in bm.edges),
                tuple((tuple(indices[v] for v in f.verts), f.select, f.hide) for f in bm.faces))

    original = mesh()

    def current():
        return win.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)

    def expect(name):
        assert current().idname == 'builtin.' + name, (name, current().idname)
        assert mesh() == original, name

    def activate(name):
        with override():
            assert bpy.ops.wm.tool_set_by_id(name='builtin.' + name) == {'FINISHED'}
        yield from settle()
        expect(name)

    def event(key, value='PRESS', point=None, **mods):
        if point is not None:
            pointer[:] = map(round, point)
        win.event_simulate(type=key, value=value, x=pointer[0], y=pointer[1], **mods)

    def owners():
        return [op.bl_idname for op in win.modal_operators]

    under = []

    def branch_rects(pixels, directions):
        # Sparse branches can lack N or S. They open around the observed dwell
        # point in this roomy viewport, with the parent hidden.
        boxes = observed_menu_rectangles(menu_background_mask(pixels), 28 * scale, 13 * scale)
        found = {}
        for rect in boxes:
            x0, y0, x1, y1 = rect
            x = ((x0 + x1) / 2 - pointer[0]) / scale
            y = ((y0 + y1) / 2 - pointer[1]) / scale
            if y1 - y0 > 27 * scale or abs(y) > 80 or abs(x) > 250:
                continue
            d = ('N' if y > 16 else 'S' if y < -16 else '')
            d += ('E' if x > 20 else 'W' if x < -20 else '')
            if d:
                assert d not in found, (boxes, pointer)
                found[d] = rect
        assert set(found) == directions, (directions, found, boxes, pointer)
        return found

    def capture(name, directions):
        path = ART / ('mesh-current-' + name + '.png')
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        print('SCREENSHOT', path, flush=True)
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            width, height = image.size
            pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
            if not {'N', 'S'} <= directions:
                return branch_rects(pixels, directions)
            return observed_radial_rectangles(pixels, scale, directions)['rects']
        finally:
            bpy.data.images.remove(image)

    def gap(rects, row=''):
        return (rects[row + 'E'][0] - rects[row + 'W'][2]) / scale

    if CASE != 'chinese':
        # Compare the rendered inner edges to the existing Views menu.
        event('MOUSEMOVE', 'NOTHING', center)
        event('SPACE')
        yield from settle(16)
        event('LEFTMOUSE')
        yield from settle(8)
        views = capture('views', ALL - {'NE'})
        assert gap(views) > gap(views, 'S') + 20 and gap(views, 'S') > 50
        event('LEFTMOUSE', 'RELEASE')
        yield from settle(3)
        event('SPACE', 'RELEASE')
        yield from settle()
        assert not owners(), owners()

    def press():
        event('MOUSEMOVE', 'NOTHING', center)
        yield from settle(2)
        event('LEFT_CTRL', ctrl=True)
        event('LEFT_SHIFT', **CHORD)
        event('RIGHTMOUSE', **CHORD)
        yield from settle(7)

    def begin(name, directions):
        yield from press()
        assert sorted(owners()) == sorted([HOTBOX] + under), (name, owners())
        rects = capture(name, directions)
        for row in ('', 'N', 'S'):
            if {row + 'W', row + 'E'} <= directions:
                assert abs(gap(rects, row) - gap(views, 'S' if row else '')) <= 3, (name, row, rects, views)
        return rects

    def hover(rects, direction, dwell=3):
        x0, y0, x1, y1 = rects[direction]
        event('MOUSEMOVE', 'NOTHING', ((x0 + x1) / 2, (y0 + y1) / 2), **CHORD)
        yield from settle(dwell)
        assert sorted(owners()) == sorted([HOTBOX] + under), owners()

    def release():
        event('RIGHTMOUSE', 'RELEASE', **CHORD)
        yield from settle(3)
        event('LEFT_SHIFT', 'RELEASE', ctrl=True)
        event('LEFT_CTRL', 'RELEASE')
        yield from settle()
        assert owners() == under, owners()
        assert mesh() == original

    def stroke(name, directions, direction):
        rects = yield from begin(name, directions)
        yield from hover(rects, direction)
        yield from release()

    def choose(name, directions, parent, children, direction):
        rects = yield from begin(name, directions)
        yield from hover(rects, parent, dwell=12)
        child = capture(name + '-child', children)
        for row in ('', 'N', 'S'):
            if {row + 'W', row + 'E'} <= children:
                assert abs(gap(child, row) - gap(views, 'S' if row else '')) <= 3, (name, child)
        yield from hover(child, direction)
        yield from release()

    owner = 'MESH_OT_axismeld_append_polygon'

    def click(x, y):
        point = location_3d_to_region_2d(region, rv, Vector((x, y, 0)))
        assert point and 0 < point.x < region.width and 0 < point.y < region.height, point
        point = region.x + point.x, region.y + point.y
        event('MOUSEMOVE', 'NOTHING', point)
        yield from settle(3)
        event('LEFTMOUSE')
        yield from settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from settle(3)

    def pending(count, divisions=1):
        ops = [op for op in win.modal_operators if op.bl_idname == owner]
        assert len(ops) == 1, owners()
        props = ops[0].properties
        assert (props.axismeld_menu_points, props.divisions) == (count, divisions), (
            props.axismeld_menu_points, props.divisions)
        assert mesh() == original

    def revert():
        nonlocal obj
        event('LEFT_CTRL', ctrl=True)
        event('Z', ctrl=True)
        event('Z', 'RELEASE', ctrl=True)
        event('LEFT_CTRL', 'RELEASE')
        yield from settle(8)
        obj = bpy.context.active_object
        assert mesh() == original

    def entry():
        yield from activate('bevel')
        bevel = current().operator_properties('mesh.bevel')
        bevel.offset_type = 'OFFSET'
        bevel.offset = .123
        bevel.segments = 2
        before = bevel.offset
        yield from begin('bevel-center', ALL)
        yield from release()
        rects = yield from begin('bevel-escape', ALL)
        yield from hover(rects, 'E')
        event('ESC', **CHORD)
        event('ESC', 'RELEASE', **CHORD)
        yield from settle()
        # Escape dismisses the menu. The guard must still pair the held mouse release.
        assert owners() == ['VIEW3D_OT_axismeld_hotbox_release_guard'], owners()
        yield from release()
        expect('bevel')
        assert (bevel.offset_type, bevel.offset, bevel.segments) == ('OFFSET', before, 2)
        yield from stroke('bevel-percent', ALL, 'E')
        expect('bevel')
        assert (bevel.offset_type, bevel.offset, bevel.segments) == ('PERCENT', before, 2)
        rects = yield from begin('bevel-stale', ALL)
        yield from hover(rects, 'W')
        bevel.offset_type = 'WIDTH'
        yield from release()
        expect('bevel')
        assert bevel.offset_type == 'WIDTH'
        rects = yield from begin('bevel-count', ALL)
        yield from hover(rects, 'N', dwell=12)
        child = capture('bevel-segments', CARDINAL | {'SW', 'SE'})
        yield from hover(child, 'E')
        assert bevel.segments == 2
        yield from release()
        assert bevel.segments == 3
        print('PASS Bevel center, Escape, native Percent, preserved offset, stale parameter, segments', flush=True)

        yield from activate('inset_faces')
        inset = current().operator_properties('mesh.inset')
        inset.use_individual = False
        inset.use_outset = False
        yield from stroke('inset', CARDINAL, 'S')
        expect('inset_faces')
        assert inset.use_individual and not inset.use_outset
        yield from stroke('inset-outset-disabled', CARDINAL, 'N')
        assert inset.use_individual and not inset.use_outset
        print('PASS Inset individual and blocked outward', flush=True)

        yield from activate('axismeld_append')
        with override():
            assert modeling_tool_entries.append_tool(bpy.context) == 'builtin.axismeld_append'
            assert bpy.ops.mesh.axismeld_append_polygon.poll()
        append = current().operator_properties('mesh.axismeld_append_polygon')
        append.divisions = 1
        append.planar = True
        rects = yield from begin('append', CARDINAL)
        yield from hover(rects, 'W', dwell=12)
        child = capture('append-divisions', CARDINAL)
        yield from hover(child, 'E')
        assert append.divisions == 1
        yield from release()
        expect('axismeld_append')
        assert append.divisions == 3 and append.planar
        yield from stroke('append-planar', CARDINAL, 'S')
        expect('axismeld_append')
        assert append.divisions == 3 and not append.planar
        print('PASS Append child divisions and planar toggle, no Poly Build fallback', flush=True)

        yield from activate('extrude_region')
        directions = CARDINAL | {'SW'}
        for direction, tool in (('E', 'along_normals'), ('S', 'individual'), ('W', 'manifold'),
                                ('SW', 'to_cursor'), ('N', 'region'), ('N', 'region')):
            yield from stroke(current().idname.removeprefix('builtin.') + '-' + direction, directions, direction)
            expect('extrude_' + tool)
        rects = yield from begin('extrude-stale', directions)
        yield from hover(rects, 'E')
        yield from activate('inset_faces')
        yield from release()
        expect('inset_faces')
        assert current().operator_properties('mesh.inset').use_individual
        print('PASS five native Extrude tools, same-tool selection and stale source', flush=True)

        # Native Poly Build is distinct from Append even when the mesh is eligible.
        yield from activate('poly_build')
        yield from press()
        assert HOTBOX not in owners(), owners()
        yield from release()
        expect('poly_build')

        yield from activate('extrude_region')
        rects = yield from begin('extrude-empty', CARDINAL | {'SW'})
        p = rects['SW']
        event('MOUSEMOVE', 'NOTHING', (2 * center[0] - (p[0] + p[2]) / 2, (p[1] + p[3]) / 2), **CHORD)
        yield from settle()
        yield from release()
        expect('extrude_region')
        yield from activate('bevel')
        bevel = current().operator_properties('mesh.bevel')
        bevel.offset_type = 'WIDTH'
        yield from begin('beyond', ALL)
        event('MOUSEMOVE', 'NOTHING', (center[0] - 265, center[1]), **CHORD)
        yield from settle()
        yield from release()
        assert bevel.offset_type == 'DEPTH'
        print('PASS actual missing direction, outward extension', flush=True)

    def options():
        yield from activate('bevel')
        bevel = current().operator_properties('mesh.bevel')
        bevel.affect = 'EDGES'
        bevel.miter_outer = 'SHARP'
        yield from choose('miter', ALL, 'S', {'W', 'S', 'E'}, 'E')
        assert bevel.miter_outer == 'ARC'
        bevel.affect = 'VERTICES'
        yield from stroke('vertex-no-miter', ALL, 'S')
        assert bevel.miter_outer == 'ARC'
        bevel.affect = 'EDGES'
        bevel.segments = 1
        steps = CARDINAL | {'SW', 'SE'}
        for direction, value in (('SW', 1), ('SE', 2), ('SW', 1)):
            yield from choose('step-' + direction + '-' + str(bevel.segments), ALL, 'N', steps, direction)
            assert bevel.segments == value, bevel.segments
        print('PASS bevel miter, vertex restriction and count boundaries', flush=True)

        yield from activate('axismeld_append')
        append = current().operator_properties('mesh.axismeld_append_polygon')
        append.uv_mode = 'NONE'
        append.corners = 4
        append.limit_points = False
        for direction, mode in (('W', 'UNITIZE'), ('N', 'NORMALIZE'), ('E', 'NONE')):
            yield from choose('uv-' + direction, CARDINAL, 'N', {'W', 'N', 'E'}, direction)
            assert append.uv_mode == mode
        cap = {'W', 'NW', 'N', 'NE', 'E'}
        for direction, count in (('NW', 4), ('NE', 6), ('W', 3), ('N', 5), ('E', 0)):
            yield from choose('cap-' + direction, CARDINAL, 'E', cap, direction)
            assert append.limit_points == bool(count) and append.corners == (count or 5)
        print('PASS three texture modes and every corner limit, preserved last count', flush=True)

        yield from activate('inset_faces')
        inset = current().operator_properties('mesh.inset')
        inset.use_individual = False
        inset.use_outset = False
        inset.use_even_offset = True
        inset.use_relative_offset = False
        for direction in ('N', 'W', 'E'):
            yield from stroke('inset-option-' + direction, CARDINAL, direction)
        assert inset.use_outset and inset.use_relative_offset and not inset.use_even_offset
        print('PASS inset outward, relative and even offset', flush=True)

    def outline():
        nonlocal under
        # Draw on the lower border of the isolated plane using event coordinates.
        # The menu and a live polygon must share one pending stroke, even across Escape.
        yield from activate('axismeld_append')
        append = current().operator_properties('mesh.axismeld_append_polygon')
        append.divisions = 1
        append.planar = True
        append.limit_points = False
        append.uv_mode = 'NONE'
        # Scripted fixture creation is outside the normal UI undo stack.
        with override():
            assert bpy.ops.ed.undo_push(message='Before Append on test plane') == {'FINISHED'}
        yield from click(0, -1)
        pending(2)
        event('RIGHTMOUSE')
        event('RIGHTMOUSE', 'RELEASE')
        yield from settle()
        assert not owners() and mesh() == original
        yield from click(0, -1)
        pending(2)
        yield from click(0, -1.7)
        pending(3)
        under = [owner]
        rects = yield from begin('append-pending-escape', CARDINAL)
        yield from hover(rects, 'S')
        event('ESC', **CHORD)
        event('ESC', 'RELEASE', **CHORD)
        yield from settle()
        assert sorted(owners()) == sorted(under + ['VIEW3D_OT_axismeld_hotbox_release_guard']), owners()
        yield from release()
        pending(3)
        assert append.planar
        rects = yield from begin('append-pending-edit', CARDINAL)
        yield from hover(rects, 'W', dwell=12)
        child = capture('append-pending-divisions', CARDINAL)
        yield from hover(child, 'N')
        pending(3)
        yield from release()
        pending(3, 2)
        assert append.divisions == 2
        event('RET')
        event('RET', 'RELEASE')
        yield from settle(8)
        assert not owners(), owners()
        result = mesh()
        assert len(result[1]) == 7 and sorted(len(f[0]) for f in result[3]) == [4, 5], result
        yield from revert()
        print('PASS Append plain right cancel, menu Escape, pending corners, divided face and Ctrl+Z', flush=True)

    def constraints():
        nonlocal original, under
        # A fourth corner off the original plane must survive a temporary conflict.
        # The two open borders belong to the same mesh but have different slopes.
        with override():
            bm = bmesh.from_edit_mesh(obj.data)
            bm.faces.new([bm.verts.new(v) for v in ((-1, -2.3, .45), (1, -2.3, 0),
                                                    (1, -1.8, 0), (-1, -1.8, .45))])
            bm.normal_update()
            bmesh.update_edit_mesh(obj.data)
            del bm
            assert bpy.ops.ed.undo_push(message='Before joining two borders') == {'FINISHED'}
        yield from settle()
        original = mesh()
        yield from activate('axismeld_append')
        append = current().operator_properties('mesh.axismeld_append_polygon')
        append.divisions = 1
        append.planar = False
        append.limit_points = False
        append.uv_mode = 'NONE'
        yield from click(0, -1)
        pending(2)
        yield from click(-1, -1.8)
        pending(3)
        yield from click(1, -1.8)
        pending(4)
        under = [owner]
        cap = {'W', 'NW', 'N', 'NE', 'E'}
        yield from choose('too-many-corners', CARDINAL, 'E', cap, 'W')
        assert not append.limit_points
        yield from stroke('non-planar', CARDINAL, 'S')
        assert not append.planar
        pending(4)

        def redo_point():
            event('LEFT_CTRL', ctrl=True)
            event('LEFT_SHIFT', **CHORD)
            event('Z', **CHORD)
            event('Z', 'RELEASE', **CHORD)
            event('LEFT_SHIFT', 'RELEASE', ctrl=True)
            event('LEFT_CTRL', 'RELEASE')
            yield from settle()

        event('BACK_SPACE')
        event('BACK_SPACE', 'RELEASE')
        yield from settle()
        pending(3)
        yield from stroke('planar-after-back', CARDINAL, 'S')
        assert append.planar
        yield from redo_point()
        pending(3)
        yield from stroke('planar-off', CARDINAL, 'S')
        assert not append.planar
        yield from choose('cap-after-back', CARDINAL, 'E', cap, 'W')
        assert append.limit_points and append.corners == 3
        yield from redo_point()
        pending(3)
        yield from choose('cap-off', CARDINAL, 'E', cap, 'E')
        assert not append.limit_points
        yield from redo_point()
        pending(4)
        yield from choose('pending-uv', CARDINAL, 'N', {'W', 'N', 'E'}, 'W')
        assert append.uv_mode == 'UNITIZE'
        event('RET')
        event('RET', 'RELEASE')
        yield from settle(8)
        assert not owners(), owners()
        result = mesh()
        assert len(result[1]) == 8 and len(result[3]) == 3, result
        bm = bmesh.from_edit_mesh(obj.data)
        uv = bm.loops.layers.uv.active
        bridge = next(f for f in bm.faces if sum(len(e.link_faces) == 2 for e in f.edges) == 2)
        assert uv and len({tuple(loop[uv].uv) for loop in bridge.loops}) == 4
        del uv, bridge, bm
        yield from revert()
        print('PASS non-coplanar and count guards, restored redo point, live UVs and Ctrl+Z', flush=True)

    def geometry():
        nonlocal original
        # Select the shared edge of two quads. The active native tools must
        # consume the workspace settings when invoked by the mouse.
        with override():
            bpy.ops.mesh.select_mode(type='EDGE')
            bpy.ops.mesh.select_all(action='DESELECT')
            bm = bmesh.from_edit_mesh(obj.data)
            ends = [e for e in bm.edges if abs(e.verts[0].co.y - e.verts[1].co.y) < 1e-6]
            assert len(ends) == 2
            bmesh.ops.subdivide_edges(bm, edges=ends, cuts=1, use_grid_fill=True)
            for v in bm.verts:
                if v.co.x > .5:
                    v.co.z = .55
            bm.normal_update()
            shared = [e for e in bm.edges if len(e.link_faces) == 2]
            assert len(shared) == 1 and len(bm.faces) == 2
            shared[0].select_set(True)
            bmesh.update_edit_mesh(obj.data)
            del ends, shared, bm
        yield from settle(6)
        original = mesh()

        def drag(tool, dx=42):
            with override():
                assert bpy.ops.ed.undo_push(message='Before ' + tool) == {'FINISHED'}
            x, y = center[0] + 145, center[1] + 89
            event('MOUSEMOVE', 'NOTHING', (x, y))
            yield from settle()
            event('MIDDLEMOUSE')
            yield from settle(2)
            for delta in (dx // 4, dx // 2, dx):
                event('MOUSEMOVE', 'NOTHING', (x + delta, y))
                yield from settle(2)
            assert len(owners()) == 1 and owners()[0].startswith('MESH_OT_'), owners()
            print('DRAG', tool, owners(), flush=True)
            event('MIDDLEMOUSE', 'RELEASE')
            yield from settle(8)
            assert not owners(), owners()
            result = mesh()
            print('RESULT', tool, [len(g) for g in result[1:]], flush=True)
            assert result != original, tool
            return result

        def shelf(name):
            with override():
                assert bpy.ops.wm.axismeld_shelf_action(key=name) == {'FINISHED'}
            yield from settle()
            expect(name)

        yield from shelf('bevel')
        bevel = current().operator_properties('mesh.bevel')
        bevel.affect = 'EDGES'
        bevel.offset_type = 'OFFSET'
        bevel.segments = 1
        rects = yield from begin('bevel-edge', ALL)
        yield from hover(rects, 'N', dwell=12)
        child = capture('bevel-edge-count', CARDINAL | {'SW', 'SE'})
        yield from hover(child, 'E')
        yield from release()
        assert bevel.segments == 3
        result = yield from drag('bevel')
        assert len(result[3]) == 5, result
        yield from revert()
        print('PASS Shelf bevel, three real strips, Ctrl+Z', flush=True)

        with override():
            bpy.ops.mesh.select_mode(type='FACE')
            bpy.ops.mesh.select_all(action='SELECT')
        yield from settle(6)
        original = mesh()
        yield from shelf('inset_faces')
        inset = current().operator_properties('mesh.inset')
        inset.use_individual = False
        inset.use_outset = False
        inset.use_even_offset = True
        inset.use_relative_offset = False
        for individual, nverts in ((True, 14), (False, 12)):
            yield from stroke('inset-geometry-' + str(individual), CARDINAL, 'S')
            assert current().operator_properties('mesh.inset').use_individual == individual
            result = yield from drag('inset-' + str(individual), dx=-22)
            assert len(result[1]) == nverts, result
            yield from revert()
        print('PASS Shelf inset, separate and joined borders, Ctrl+Z', flush=True)

        yield from shelf('extrude_region')
        for direction, target, nverts in (('E', 'along_normals', 12), ('S', 'individual', 14)):
            yield from stroke('extrude-geometry-' + target, CARDINAL | {'SW'}, direction)
            expect('extrude_' + target)
            result = yield from drag('extrude-' + target)
            assert len(result[1]) == nverts, result
            selected = [set(f[0]) for f in result[3] if f[1]]
            assert len(selected) == 2 and len(selected[0] & selected[1]) == (2 if direction == 'E' else 0)
            yield from revert()
        print('PASS Shelf extrude, joined normals and individual faces, Ctrl+Z', flush=True)

    def chinese():
        from types import SimpleNamespace
        from bl_ui.space_axismeld_layout import WM_OT_axismeld_shelf_action
        from bl_ui import space_axismeld_toolkit_keys as tk
        from axismeld.tool_hotbox import CURRENT_TOOL_HOTBOX
        prefs = bpy.context.preferences.view
        prefs.language = 'zh_HANS'
        prefs.use_translate_interface = True
        yield from settle(12)
        print('LOCALE', bpy.app.translations.locale, flush=True)
        assert bpy.app.translations.locale.startswith('zh')
        for name in ('bevel', 'extrude_region', 'inset_faces'):
            props = SimpleNamespace(key=name, recent='', axismeld_shelf_index=12, axismeld_toolbox_button=False,
                                    axismeld_shelf_tool=True, axismeld_double_command='')
            with override():
                desc = WM_OT_axismeld_shelf_action.description(bpy.context, props)
                key = tk.mesh_menu_shortcut(bpy.context, 'builtin.' + name)
                print(name, repr(desc), repr(key), flush=True)
                assert key == 'Ctrl+Shift+右键' and '当前工具菜单' in desc and key in desc
        configs = bpy.context.window_manager.keyconfigs
        for name in ('bevel', 'inset_faces', 'extrude_region', 'extrude_manifold', 'extrude_individual',
                     'extrude_along_normals', 'extrude_to_cursor'):
            yield from activate(name)
            with override():
                definition = tk.item_from_id(bpy.context, 'VIEW_3D', current().idname)
                km_name = definition.keymap[0]
                rows = tuple(tk._tool_rows(bpy.context, current(), tk._items(configs.user, km_name), configs))
                text = '挤出到游标' if name == 'extrude_to_cursor' else '拖动编辑'
                assert ('中键', text) in rows, (name, km_name, rows)
        print('PASS toolkit middle mouse hints for seven native tools', flush=True)
        roots = ('bevel', 'extrude_region', 'inset_faces', 'axismeld_append', 'knife')
        for name in roots:
            yield from activate(name)
            yield from press()
            assert owners() == [HOTBOX], (name, owners())
            path = ART / (name + '-zh.png')
            with override():
                assert bpy.ops.screen.screenshot_area(filepath=str(path)) == {'FINISHED'}
            print('CAPTURE', name, path, flush=True)
            yield from release()
            expect(name)
        with override():
            item = next(item for km, item in tk._items(configs.user, 'Mesh')
                        if getattr(item.properties, 'command', '') == CURRENT_TOOL_HOTBOX)
            original_type = item.type
            try:
                item.type = 'MIDDLEMOUSE'
                assert tk.mesh_menu_shortcut(bpy.context, 'builtin.bevel') == 'Ctrl+Shift+中键'
                item.active = False
                assert not tk.mesh_menu_shortcut(bpy.context, 'builtin.bevel')
            finally:
                item.active = True
                item.type = original_type
        print('PASS Chinese tooltips, four menu renders and pre-existing Knife', flush=True)

    cases = {'entry': entry, 'options': options, 'outline': outline, 'constraints': constraints,
             'geometry': geometry, 'chinese': chinese}
    yield from cases[CASE]()
    print('AXISMELD_MESH_CURRENT_MENUS_PASS', CASE, flush=True)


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
