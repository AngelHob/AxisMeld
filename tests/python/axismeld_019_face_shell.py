# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#95. Real Windows double-click detection, private desktop and factory data only."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_outliner_double_click import _window_client

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
C.preferences.use_preferences_save = C.preferences.view.show_splash = False


def suite():
    win = C.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from range(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from range(22)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    send = _window_client(win)
    send(0x0006, 1, 1, 1)  # Notify only our private GHOST window of activation.
    C.preferences.inputs.mouse_double_click_time = 450
    results = {}

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def mesh():
        return bmesh.from_edit_mesh(C.active_object.data)

    def check(name, expected):
        assert C.mode == 'EDIT_MESH' and tuple(C.tool_settings.mesh_select_mode) == (False, False, True)
        faces = mesh().faces
        selected = [f for f in faces if f.select]
        counts = [sum(f.calc_center_median().x < 2 for f in selected),
                  sum(f.calc_center_median().x >= 2 for f in selected), len(faces)]
        results[name] = counts
        print('FACE_SHELL', name, counts, flush=True)
        assert counts == expected, (name, counts, expected)
        assert not any(f.hide for f in selected)

    def click(world, count=2):
        with view():
            local = location_3d_to_region_2d(region, C.region_data, Vector(world))
            assert local and 0 < local.x < region.width and 0 < local.y < region.height, local
            x, y = region.x + round(local.x), win.height - region.y - round(local.y) - 1
        send(0x0200, x, y)
        yield from range(4)
        for _ in range(count):
            send(0x0200, x, y)
            send(0x0201, x, y, 1)
            send(0x0202, x, y)
            yield
        yield from range(12)

    with view():
        # The Maya startup can be empty or have no active object.
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete()
        assert bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0)) == {'FINISHED'}
        assert len(C.active_object.data.polygons) == 6
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_mode(type='FACE') == {'FINISHED'}
        bpy.ops.mesh.select_all(action='DESELECT')
        bpy.ops.wm.tool_set_by_id(name='builtin.select_box')
        C.preferences.view.smooth_view = 0
        bpy.ops.view3d.view_axis(type='FRONT')
        C.region_data.view_distance = 12.0
        C.region_data.view_location = (1.0, 0, 0)
        C.space_data.shading.show_xray = False
        C.space_data.show_gizmo = False
        km = C.window_manager.keyconfigs.active.keymaps['Mesh']
        print('DOUBLE_ROWS', [i.idname for i in km.keymap_items if i.type == 'LEFTMOUSE' and
                              i.value == 'DOUBLE_CLICK' and not i.shift and not i.alt and not i.ctrl], flush=True)
    yield from range(16)
    hit = (.23, -1, .19)
    yield from click(hit, 1)
    check('single', [1, 0, 6])
    with view():
        bpy.ops.mesh.select_all(action='DESELECT')
    # Keep the next gesture outside of the OS double-click interval.
    yield from range(30)
    yield from click(hit)
    check('closed', [6, 0, 6])
    with view():
        bpy.ops.mesh.primitive_cube_add(location=(4, 0, 0))
        bpy.ops.mesh.select_all(action='DESELECT')
        for edge in mesh().edges:
            edge.seam = True
            edge.smooth = False
        bmesh.update_edit_mesh(C.active_object.data, loop_triangles=False, destructive=False)
    yield from range(20)
    yield from click(hit)
    check('first_island', [6, 0, 12])
    yield from range(17)
    yield from click((4.23, -1, .19))
    check('replace_island', [0, 6, 12])
    with view():
        assert bpy.ops.screen.screenshot(filepath=str(ART / 'second-island.png')) == {'FINISHED'}
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from range(12)
    check('undo', [0, 1, 12])
    with view():
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from range(12)
    check('redo', [0, 6, 12])
    with view():
        bpy.ops.mesh.select_all(action='DESELECT')
        back = max((f for f in mesh().faces if f.calc_center_median().x < 2), key=lambda f: f.calc_center_median().y)
        back.hide_set(True)
        bmesh.update_edit_mesh(C.active_object.data, loop_triangles=False, destructive=False)
    yield from range(12)
    yield from click(hit)
    check('explicitly_hidden', [5, 0, 12])
    with view():
        bpy.ops.mesh.select_mode(type='EDGE')
        assert not bpy.ops.mesh.axismeld_select_face_shell.poll()
        bpy.ops.mesh.select_mode(type='VERT')
        assert not bpy.ops.mesh.axismeld_select_face_shell.poll()
    (ART / 'face-shell.json').write_text(json.dumps(results, indent=2), encoding='utf8')
    print('AXISMELD_019_FACE_SHELL_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .02
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
