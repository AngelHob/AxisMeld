# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shift-RMB on a face, then on the extruded rim. Observe the actual popup, not layout constants."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_image_fixture import menu_background_mask, observed_menu_rectangles

C = bpy.context
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert OUT.is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']).resolve())
C.preferences.use_preferences_save = C.preferences.view.show_splash = False


def wait(n=6):
    for _ in range(n):
        yield


def first_row(path):
    # Test-only menu colors let us find the actual column, including under UI scaling.
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        width, height = image.size
        pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
    finally:
        bpy.data.images.remove(image)
    scale = C.preferences.system.ui_scale
    columns = observed_menu_rectangles(menu_background_mask(pixels), 110 * scale, 58 * scale)
    assert columns, path
    left, lower, right, upper = columns[0]
    text = pixels[lower:upper, left + 5:right - round(22 * scale), 1]
    bands = np.flatnonzero((text > .24).sum(axis=1) >= 2)
    groups = np.split(bands, np.flatnonzero(np.diff(bands) > 2 * scale) + 1)
    glyphs = [row for row in groups if len(row) >= 3 * scale]
    assert glyphs, (columns, bands)
    first = glyphs[-1]
    return (left + right) // 2, lower + int((first[0] + first[-1]) / 2)


def suite():
    win = C.window
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    origin = region.x + region.width // 2, region.y + region.height * 2 // 3
    ui = C.preferences.themes[0].user_interface
    for style in (ui.wcol_menu, ui.wcol_menu_back, ui.wcol_menu_item):
        style.inner = style.inner_sel = (.8, .04, .65, 1)

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def send(key, value='PRESS', point=origin, shift=False):
        win.event_simulate(type=key, value=value, x=point[0], y=point[1], shift=shift)
        yield from wait()

    def active():
        return [op.bl_idname for op in win.modal_operators]

    def mesh():
        return bmesh.from_edit_mesh(C.edit_object.data)

    def state():
        bm = mesh()
        return (len(bm.verts), len(bm.edges), len(bm.faces), round(bm.calc_volume(), 5))

    def open_menu(name):
        before = state()
        yield from send('MOUSEMOVE', 'NOTHING')
        yield from send('LEFT_SHIFT', shift=True)
        yield from send('RIGHTMOUSE', shift=True)
        assert 'VIEW3D_OT_axismeld_hotbox' in active(), active()
        with view():
            point = first_row(OUT / (name + '.png'))
        print('FIRST_RENDERED_ROW', name, point, flush=True)
        yield from send('MOUSEMOVE', 'NOTHING', point, True)
        yield from send('RIGHTMOUSE', 'RELEASE', point, True)
        yield from send('LEFT_SHIFT', 'RELEASE', point)
        assert active() == ['MESH_OT_axismeld_smart_' + name], active()
        assert state() == before

    def key(name):
        yield from send(name)
        yield from send(name, 'RELEASE')

    with view():
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = mesh()
        top = max(bm.faces, key=lambda f: f.normal.z)
        top.select_set(True)
        bm.faces.active = top
        bmesh.update_edit_mesh(C.edit_object.data)
    yield from wait()
    start = state()
    yield from open_menu('extrude')
    for letter in ('PERIOD', 'THREE', 'SEVEN', 'FIVE', 'Q'):
        yield from key(letter)
    raised = state()
    assert not active() and raised[3] == 9.5, (active(), raised)
    with view():
        assert bpy.ops.mesh.select_mode(type='EDGE') == {'FINISHED'}
        assert sum(e.select for e in mesh().edges) == 4
    yield from wait()
    yield from open_menu('bevel')
    yield from key('RET')
    finished = state()
    assert not active() and finished[2] > raised[2] and start[3] < finished[3] < raised[3], finished
    with view():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    assert state() == raised
    (OUT / 'chain.json').write_text(json.dumps(dict(start=start, raised=raised, finished=finished)), 'utf8')
    print('AXISMELD_013_CHAIN_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
