# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Drive actual Knife strokes and switch tools using the current mesh keymap."""
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_image_fixture import observed_radial_rectangles

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT))
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.view.show_tooltips = False
bpy.context.preferences.edit.use_global_undo = True

KNIFE = 'MESH_OT_knife_tool'
HOTBOX = 'VIEW3D_OT_axismeld_hotbox'
PLANE = ((-2, -2, 0), (2, -2, 0), (2, 2, 0), (-2, 2, 0))


def settle(count=6):
    for _ in range(count):
        yield


def suite():
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    from axismeld import hotbox_runtime
    win = bpy.context.window
    wm = bpy.context.window_manager
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    pointer = [region.x + region.width // 2, region.y + region.height // 2]

    def preset(name):
        path = next(Path(p) / (name + '.py') for p in bpy.utils.preset_paths('keyconfig')
                    if (Path(p) / (name + '.py')).exists())
        assert bpy.utils.keyconfig_set(str(path))
        yield from settle(12)
        assert wm.keyconfigs.active.name == name

    def override():
        return bpy.context.temp_override(window=win, area=area, region=region)

    def event(key, value='PRESS', **mods):
        win.event_simulate(type=key, value=value, x=pointer[0], y=pointer[1], **mods)

    def tap(key, *, ctrl=False, shift=False):
        # Queue press + release together: a switch may not depend on a later frame.
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        if len(key) == 1 and not ctrl:
            event(key, shift=shift, unicode=key if shift else key.lower())
        else:
            event(key, ctrl=ctrl, shift=shift)
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from settle()

    def move(x, y):
        pixel = location_3d_to_region_2d(region, region.data, Vector((x, y, 0)))
        assert pixel is not None and 0 < pixel.x < region.width and 0 < pixel.y < region.height
        pointer[:] = region.x + round(pixel.x), region.y + round(pixel.y)
        event('MOUSEMOVE', 'NOTHING')
        yield from settle(3)

    def expect(tool, modal=None):
        assert bpy.context.mode == 'EDIT_MESH' and bpy.context.active_object.name == name
        actual = win.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname
        owners = [op.bl_idname for op in win.modal_operators]
        assert (actual, owners) == ('builtin.' + tool, [modal] if modal else []), (tool, modal, actual, owners)

    def mesh():
        return bmesh.from_edit_mesh(bpy.context.active_object.data)

    def state():
        bm = mesh()

        def coord(v):
            return tuple(round(c, 5) for c in v.co)

        return (tuple(bpy.context.tool_settings.mesh_select_mode),
                sorted((coord(v), v.select, v.hide) for v in bm.verts),
                sorted((sorted(map(coord, e.verts)), e.select, e.hide) for e in bm.edges),
                sorted((sorted(map(coord, f.verts)), f.select, f.hide) for f in bm.faces))

    def check_split():
        bm = mesh()
        assert (len(bm.verts), len(bm.edges), len(bm.faces)) == (6, 7, 2), state()
        assert all(len(f.verts) == 4 for f in bm.faces)
        assert abs(sum(f.calc_area() for f in bm.faces) - 16) < 1e-5
        middle, = [e for e in bm.edges if len(e.link_faces) == 2]
        assert all(any((v.co - Vector((x, 0, 0))).length < .02 for v in middle.verts)
                   for x in (-2, 2)), state()

    def undo():
        yield from tap('Z', ctrl=True)
        assert not win.modal_operators and state() == original, ('one Ctrl+Z', state())

    def click(x, y, tool='knife'):
        yield from move(x, y)
        event('LEFTMOUSE')
        yield from settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from settle(3)
        expect(tool, KNIFE)

    def stroke(y=0, tool='knife'):
        before = state()
        yield from click(-2, y, tool)
        yield from click(2, y, tool)
        # A third point is only a rubber-band preview. It must never be committed.
        yield from move(0, 2)
        assert state() == before

    def ring(tag, directions):
        path = ART / (tag + '.png')
        with override():
            bpy.ops.screen.screenshot(filepath=str(path))
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            width, height = image.size
            pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
            return observed_radial_rectangles(pixels, bpy.context.preferences.system.ui_scale, directions)
        finally:
            bpy.data.images.remove(image)

    def activate(source='shortcut'):
        yield from move(0, 0)
        if source == 'hotbox':
            event('LEFT_SHIFT', shift=True)
            event('RIGHTMOUSE', shift=True)
            yield from settle(9)
            x0, y0, x1, y1 = ring('multi-cut', {'N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'})['rects']['W']
            pointer[:] = (x0 + x1) // 2, (y0 + y1) // 2
            event('MOUSEMOVE', 'NOTHING', shift=True)
            yield from settle()
            event('RIGHTMOUSE', 'RELEASE', shift=True)
            yield from settle(3)
            event('LEFT_SHIFT', 'RELEASE')
            yield from settle()
        else:
            if source == 'after K':
                expect('select_box')
                before = state()
                yield from tap('K')
                expect('select_box')
                assert state() == before
            yield from tap('X', ctrl=True, shift=True)
        expect('knife')

    yield from preset('AxisMeld_Maya_2026')
    case = os.environ.get('AXISMELD_TEST_SUITE', 'knife-return')
    from axismeld import adapter, modeling_tool_entries
    if case == 'knife-return':
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from settle(20)
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        pointer[:] = region.x + region.width // 2, region.y + region.height // 2
        with override():
            assert modeling_tool_entries.maya_tools_visible(bpy.context)
            assert adapter.available(bpy.context, 'tool.object_mesh_poly_build')[0]
    elif case == 'knife-layout-guard':
        with override():
            ctx = bpy.context
            assert not modeling_tool_entries.maya_tools_visible(ctx)
            assert not adapter.available(ctx, 'tool.object_mesh_poly_build')[0]
            obj = ctx.active_object
            obj.select_set(False)
            for command in ('tool.empty_poly_build', 'tool.empty_poly_build.options'):
                assert not adapter.available(ctx, command)[0]
            obj.select_set(True)
    theme = bpy.context.preferences.themes[0].user_interface
    for colors in (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item):
        colors.inner = colors.inner_sel = (.8, .04, .65, 1)
    with override():
        hotbox_runtime.reload_settings(bpy.context, session={'schema_version': 1, 'settings': {
            'transparency': 0, 'appearance': {'theme_background': True, 'brightness': 0}}})
        obj = bpy.context.active_object
        name = obj.name
        obj.data.clear_geometry()
        obj.data.from_pydata(PLANE, [], [(0, 1, 2, 3)])
        obj.data.update()
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.wm.tool_set_by_id(name='builtin.select_box')
        region.data.view_rotation = Quaternion((1, 0, 0, 0))
        region.data.view_location = Vector((0, 0, 0))
        region.data.view_distance = 10
        region.data.view_perspective = 'ORTHO'
    yield from settle(10)
    original = state()
    with override():
        bpy.ops.ed.undo_push(message='Original selected quad')

    if case == 'knife-layout-guard':
        with override():
            for command in ('tool.mesh_poly_build', 'tool.mesh_crease'):
                assert adapter.available(bpy.context, command) == (False, modeling_tool_entries.LAYOUT_HINT)
                assert not adapter.available(bpy.context, command + '.options')[0]
                assert not adapter.is_tool_target(bpy.context, command)
            assert modeling_tool_entries.append_tool(bpy.context) == 'builtin.poly_build'
            assert adapter.available(bpy.context, 'tool.mesh_append')[0]
        yield from activate()
        yield from stroke()
        yield from tap('Q', ctrl=True, shift=True)
        expect('knife', KNIFE)
        assert state() == original
        yield from tap('ESC')
        expect('knife')
        yield from tap('Q', ctrl=True, shift=True)
        expect('knife')
        assert state() == original
        print('AXISMELD_KNIFE_LAYOUT_GUARD_PASS', flush=True)
        return

    if case == 'tool-chain':
        def owners():
            return sorted(op.bl_idname for op in win.modal_operators)

        def choose(direction=None):
            yield from move(0, 0)
            event('LEFT_SHIFT', shift=True)
            event('RIGHTMOUSE', shift=True)
            yield from settle(9)
            assert owners() == sorted([HOTBOX, KNIFE]), owners()
            assert state() == original
            if direction:
                rect = ring('chain-' + direction, {'N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'})
                x0, y0, x1, y1 = rect['rects'][direction]
                pointer[:] = (x0 + x1) // 2, (y0 + y1) // 2
                event('MOUSEMOVE', 'NOTHING', shift=True)
                yield from settle()
                assert owners() == sorted([HOTBOX, KNIFE]) and state() == original
            event('RIGHTMOUSE', 'RELEASE', shift=True)
            yield from settle(3)
            event('LEFT_SHIFT', 'RELEASE')
            yield from settle()

        yield from activate()
        yield from stroke()
        event('RIGHTMOUSE')
        yield from settle()
        expect('knife')
        check_split()
        event('RIGHTMOUSE', 'RELEASE')
        yield from settle()
        yield from undo()
        print('PASS RMB commits on press, keeps Knife and one undo', flush=True)

        yield from stroke()
        yield from tap('ESC')
        expect('knife')
        assert state() == original
        print('PASS bare Esc cancels the edit and keeps Knife', flush=True)

        for hold in (3, 18):
            yield from stroke()
            event('SPACE')
            yield from settle(hold)
            assert owners() == sorted([HOTBOX, KNIFE]), owners()
            event('SPACE', 'RELEASE')
            yield from settle()
            expect('knife', KNIFE)
            assert state() == original and len([r for r in area.regions if r.type == 'WINDOW']) == 1
            yield from tap('RET')
            check_split()
            yield from undo()
            print('PASS Space', hold, 'ticks, no quad toggle and preview still committable', flush=True)

        # Center cancellation, an unavailable leaf and a topology operation must
        # never commit the stroke or change selection below an open menu.
        for direction in (None, 'E', 'NE'):
            yield from stroke()
            yield from choose(direction)
            expect('knife', KNIFE)
            assert state() == original
            yield from tap('RET')
            check_split()
            yield from undo()
            print('PASS browse Shift RMB', direction, 'then manually commit original stroke', flush=True)

        yield from stroke()
        yield from choose('NW')
        expect('select_circle')
        check_split()
        yield from undo()
        print('PASS Shift RMB to Paint Select and single undo', flush=True)

        yield from activate()
        yield from stroke()
        yield from choose('S')
        assert len(owners()) == 1 and 'extrude' in owners()[0].lower(), owners()
        assert len(mesh().verts) > 6
        yield from tap('Z')
        event('ONE', unicode='1')
        event('ONE', 'RELEASE')
        yield from settle()
        yield from tap('W')
        expect('move')
        extruded = state()
        assert len(mesh().verts) > 6 and max(v.co.z for v in mesh().verts) > .5, extruded
        yield from tap('Z', ctrl=True)
        check_split()
        cut = state()
        yield from undo()
        for expected in (cut, extruded):
            with override():
                assert bpy.ops.ed.redo() == {'FINISHED'}
            yield from settle()
            assert state() == expected
        print('PASS cut -> Shift RMB extrusion -> numeric move -> W, two undo and redo steps', flush=True)
        yield from activate()
        yield from click(-2, 1)
        yield from tap('ESC')
        assert state() == extruded and not owners()
        yield from tap('Z', ctrl=True)
        assert state() == cut
        yield from undo()
        print('PASS cancelling a subsequent stroke preserves both committed edits', flush=True)
        print('AXISMELD_TOOL_CHAIN_PASS', flush=True)
        return

    for key, target, source in (('Q', 'select_box', 'shortcut'), ('W', 'move', 'after K'),
                                ('E', 'rotate', 'hotbox'), ('R', 'scale', 'shortcut'),
                                ('Q', 'axismeld_quad_draw', 'shortcut')):
        yield from activate(source)
        yield from stroke()
        if target == 'select_box':
            with override():
                bpy.ops.screen.screenshot(filepath=str(ART / 'pending-cut.png'))
        quad_draw = target == 'axismeld_quad_draw'
        if quad_draw:
            with override():
                assert adapter.is_tool_target(bpy.context, 'tool.mesh_poly_build')
        yield from tap(key, ctrl=quad_draw, shift=quad_draw)
        expect(target)
        check_split()
        yield from undo()
        print('PASS', source, 'Knife ->', target, 'two quads and single Undo', flush=True)

    # Keep a real edit below the empty operations. A spurious Undo step anywhere
    # in this sequence would prevent the final Ctrl+Z from restoring the plane.
    yield from activate()
    yield from stroke()
    event('Q', unicode='q')
    yield from settle()
    expect('select_box', HOTBOX)
    check_split()
    yield from move(0, 0)
    event('LEFTMOUSE')
    yield from settle(8)
    ring('held-select', {'N', 'S', 'E', 'W'})
    event('LEFTMOUSE', 'RELEASE')
    event('Q', 'RELEASE')
    yield from settle()
    expect('select_box')
    split = state()
    for case in ('idle', 'one-point', 'undone', 'escape'):
        yield from activate()
        if case == 'one-point':
            yield from click(-2, 1)
            yield from move(2, 1)
        elif case in {'undone', 'escape'}:
            yield from stroke(y=1)
            if case == 'undone':
                yield from tap('Z', ctrl=True)
                expect('knife', KNIFE)
            else:
                yield from tap('ESC')
                expect('knife')
        yield from tap('Q')
        expect('select_box')
        assert state() == split, (case, state())
    yield from undo()
    print('PASS held Q ring, idle, single point, local undo and Esc leave no empty Undo', flush=True)

    yield from activate()
    # A confirmed cut below an empty confirmation must remain the very next undo.
    yield from stroke()
    yield from tap('NUMPAD_ENTER')
    expect('knife')
    check_split()
    split = state()
    for case, key in (('one-point', 'RET'), ('one-point', 'NUMPAD_ENTER'),
                      ('undone', 'RET')):
        yield from activate()
        if case == 'one-point':
            yield from click(-2, 1)
            yield from move(2, 1)
        else:
            yield from stroke(y=1)
            yield from tap('Z', ctrl=True)
            expect('knife', KNIFE)
        yield from tap(key)
        expect('knife')
        assert state() == split, (case, key, state())
        yield from tap('Q')
        expect('select_box')
    yield from undo()
    print('PASS Enter and keypad Enter skip empty cuts but keep a committed segment', flush=True)

    yield from activate()
    # Start at a corner so two adjacent reference edges are available.
    yield from click(-2, -2)
    yield from move(1, .5)
    for key in ('A', 'A', 'R'):
        yield from tap(key)
        expect('knife', KNIFE)
    yield from tap('ESC')
    expect('knife')
    assert state() == original
    yield from stroke()
    yield from tap('Q', shift=True)
    expect('select_box')
    check_split()
    yield from undo()
    print('PASS Shift+Q component selection confirms one cut with single Undo', flush=True)
    yield from activate()
    yield from stroke()
    yield from tap('RET')
    expect('knife')
    check_split()
    yield from undo()
    print('PASS relative-angle R and native Enter', flush=True)

    def binding():
        return next(item for item in wm.keyconfigs.user.keymaps['Mesh'].keymap_items
                    if item.idname == 'wm.axismeld_command' and item.properties.command == 'tool.select')

    binding().type = 'F13'
    wm.keyconfigs.update()
    yield from settle()
    yield from activate()
    yield from stroke()
    yield from tap('Q')
    expect('knife', KNIFE)
    yield from tap('F13')
    expect('select_box')
    check_split()
    yield from undo()
    binding().active = False
    wm.keyconfigs.update()
    yield from settle()
    yield from activate()
    yield from stroke()
    yield from tap('F13')
    expect('knife', KNIFE)
    yield from tap('ESC')
    expect('knife')
    assert state() == original
    wm.keyconfigs.user.keymaps['Mesh'].restore_to_default()
    yield from settle()
    yield from tap('Q')
    expect('select_box')
    print('PASS remapped and disabled Mesh Select shortcut', flush=True)

    yield from preset('Blender')
    yield from move(0, 0)
    yield from tap('K')
    expect('select_box', KNIFE)
    yield from stroke(tool='select_box')
    yield from tap('Q')
    expect('select_box', KNIFE)
    yield from tap('ESC')
    expect('select_box')
    assert state() == original
    print('PASS Blender preset retains native Knife ownership', flush=True)
    print('AXISMELD_KNIFE_RETURN_PASS', flush=True)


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
