# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise tool handoff through real toolbar buttons and the F2 Mesh Tools menu."""
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector
import numpy as np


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
PLANE = ((-2, -2, 0), (2, -2, 0), (2, 2, 0), (-2, 2, 0))


def settle(count=6):
    for _ in range(count):
        yield


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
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
        yield from move(0, 0)
        yield from tap('Z', ctrl=True)
        assert not win.modal_operators and state() == original, ('one Ctrl+Z', state())

    def click(x, y):
        yield from move(x, y)
        event('LEFTMOUSE')
        yield from settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from settle(3)
        expect('knife', KNIFE)

    def stroke(*, single=False):
        before = state()
        yield from move(0, 0)
        yield from tap('X', ctrl=True, shift=True)
        expect('knife')
        yield from click(-2, 1 if single else 0)
        if not single:
            yield from click(2, 0)
        # A third point is only a rubber-band preview. It must never be committed.
        yield from move(0, 2)
        assert state() == before

    yield from preset('AxisMeld_Maya_2026')
    with override():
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

    yield from move(0, 0)
    yield from tap('F2')
    scale = bpy.context.preferences.system.ui_scale
    header = next(r for r in area.regions if r.type == 'HEADER')
    tools = next(r for r in area.regions if r.type == 'TOOLS')
    # Factory English, Edit Mesh, F2. Coordinates use region origins, not window dimensions.
    header_xy = (header.x + round(490 * scale), header.y + header.height // 2)
    rows = {'select_box': 21, 'move': 97, 'rotate': 132, 'scale': 167}
    print('ENTRY_UI', scale, header_xy, (tools.x, tools.y, tools.width, tools.height), flush=True)

    def hover(x, y):
        assert area.x < x < area.x + area.width and area.y < y < area.y + area.height
        pointer[:] = x, y
        event('MOUSEMOVE', 'NOTHING')
        yield from settle(5)

    def toolbar(dest, *, cancel=False, source='knife', modal=KNIFE):
        x = tools.x + tools.width // 2
        y = tools.y + tools.height - round(rows[dest] * scale)
        print('TOOLBAR', source, dest, x, y, cancel, flush=True)
        before = state()
        yield from hover(x, y)
        expect(source, modal)
        assert state() == before, ('hover', dest, state())
        event('LEFTMOUSE')
        yield from settle(3)
        expect(source, modal)
        assert state() == before, ('press', dest, state())
        if cancel:
            yield from hover(x + round(125 * scale), y)
        event('LEFTMOUSE', 'RELEASE')
        yield from settle()
        if cancel:
            expect(source, modal)
            assert state() == before
        else:
            expect(dest)

    def capture(label):
        path = ART / ('entry-' + label + '.png')
        with override():
            bpy.ops.screen.screenshot(filepath=str(path))
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            width, height = image.size
            # Restrict the comparison to the popup interior below the header.
            pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
            x, y = header_xy
            return pixels[y-round(210*scale):y-round(45*scale), x:x+round(150*scale), :3].copy()
        finally:
            bpy.data.images.remove(image)

    def menu(cancel):
        label = 'cancel' if cancel else 'choose'
        before = state()
        yield from hover(*header_xy)
        expect('knife', KNIFE)
        base = capture(label + '-before')
        yield from tap('LEFTMOUSE')
        yield from settle()
        expect('knife', KNIFE)
        assert state() == before
        opened = capture(label + '-opened')
        changed = np.max(np.abs(opened - base), axis=2) > .005
        assert changed.mean() > .45, ('no Mesh Tools popup', changed.mean())
        # Real Append to Polygon row below the Tools section label.
        yield from hover(header_xy[0] + round(48 * scale), header_xy[1] - round(67 * scale))
        expect('knife', KNIFE)
        assert state() == before
        if cancel:
            yield from tap('ESC')
            expect('knife', KNIFE)
            assert state() == before
            closed = capture('cancel-closed')
            assert (np.max(np.abs(closed - base), axis=2) > .005).mean() < .12
        else:
            event('LEFTMOUSE')
            yield from settle(3)
            expect('knife', KNIFE)
            assert state() == before
            event('LEFTMOUSE', 'RELEASE')
            yield from settle()
            expect('poly_build')

    for dest in rows:
        yield from stroke()
        yield from toolbar(dest)
        check_split()
        if dest == 'move':
            # The next undo must still be this cut, even after an empty tool switch.
            committed = state()
            yield from stroke(single=True)
            yield from toolbar('select_box')
            assert state() == committed
        yield from undo()
    print('PASS four toolbar tools, pressed vs released, no empty undo', flush=True)

    yield from stroke()
    yield from toolbar('move', cancel=True)
    yield from move(0, 1)
    yield from tap('RET')
    expect('knife')
    check_split()
    yield from undo()
    print('PASS release outside button keeps pending cut', flush=True)

    yield from stroke()
    yield from menu(cancel=True)
    yield from move(0, 1)
    yield from tap('RET')
    expect('knife')
    check_split()
    yield from undo()
    print('PASS closing Mesh Tools with Esc keeps pending cut', flush=True)

    yield from stroke()
    yield from menu(cancel=False)
    check_split()
    yield from undo()
    print('PASS Mesh Tools -> Append to Polygon, one undo', flush=True)

    # Lock a non-zero displacement before entering the toolbar so cursor motion
    # cannot masquerade as the transform being applied by the button itself.
    km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    km.keymap_items.new('transform.translate', 'F13', 'PRESS')
    wm.keyconfigs.update()
    yield from move(1, 1)
    yield from tap('Q')
    yield from tap('F13')
    yield from tap('Y')
    event('TWO', unicode='2')
    event('TWO', 'RELEASE')
    yield from settle()
    preview = state()
    assert preview != original
    yield from toolbar('rotate', source='select_box', modal='TRANSFORM_OT_translate')
    assert state() == preview
    yield from undo()
    print('PASS numeric move -> toolbar Rotate, one undo', flush=True)
    # Bevel this plane's four corners. Check the actual preview survives the
    # toolbar click, then undo that one native operation without changing tools.
    km.keymap_items.new('mesh.bevel', 'F14', 'PRESS').properties.affect = 'VERTICES'
    wm.keyconfigs.update()
    yield from move(1, 1)
    yield from tap('Q')
    yield from tap('F14')
    event('ONE', unicode='1')
    event('ONE', 'RELEASE')
    yield from settle()
    preview = state()
    assert len(mesh().verts) == 8, preview
    yield from toolbar('scale', source='select_box', modal='MESH_OT_bevel')
    assert state() == preview
    yield from undo()
    print('PASS bevel -> toolbar Scale, preview preserved and one undo', flush=True)
    print('AXISMELD_TOOL_ENTRY_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
