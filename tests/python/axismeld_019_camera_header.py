# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#94. Click the visible viewport controls in an isolated 1600-pixel Windows window."""
import os
from pathlib import Path
import sys
import traceback

import bpy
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
    C.preferences.view.language = 'en_US'
    C.preferences.view.show_tooltips = False
    header = next(r for r in area.regions if r.type == 'HEADER')
    view = area.spaces.active

    def override():
        return C.temp_override(window=win, area=area, region=region)

    def shot(name):
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(ART / (name + '.png'))) == {'FINISHED'}

    def click(x, y):
        for value in ('NOTHING', 'PRESS', 'RELEASE'):
            win.event_simulate(type='MOUSEMOVE' if value == 'NOTHING' else 'LEFTMOUSE',
                               value=value, x=int(x), y=int(y))
            yield from range(4 if value == 'NOTHING' else 2)
        yield from range(10)

    with override():
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete()
        bpy.ops.object.camera_add()
        camera = C.active_object
        camera.name = 'Camera_B_long_shot_name_for_framing'
        bpy.ops.mesh.primitive_cube_add()
        model = C.active_object
        assert C.mode == 'OBJECT' and view.region_3d.view_perspective != 'CAMERA'
    yield from range(14)
    print('HEADER', header.x, header.y, header.width, header.height,
          [(r.type, r.y, r.height) for r in area.regions if 'HEADER' in r.type],
          C.preferences.system.ui_scale, flush=True)
    assert C.preferences.system.ui_scale == 1.0
    x, y = header.x + 35, header.y + header.height // 2
    button = header.x + 110
    shot('01-free')
    yield from click(x, y)
    shot('02-menu')
    yield from click(x + 12, y - 46)
    shot('03-camera')
    assert view.region_3d.view_perspective == 'CAMERA' and view.camera == camera and view.lock_camera
    assert C.view_layer.objects.active == model and model.select_get() and not camera.select_get()
    yield from click(button, y)
    shot('04-select')
    assert C.view_layer.objects.active == camera and camera.select_get() and not model.select_get()
    assert view.camera == camera and view.lock_camera and len(C.scene.objects) == 2
    yield from click(x, y)
    yield from click(x + 12, y - 26)
    assert view.region_3d.view_perspective != 'CAMERA' and not view.lock_camera
    assert C.view_layer.objects.active == camera
    yield from click(button, y)
    shot('05-create')
    assert len(C.scene.objects) == 3 and view.camera != camera and view.lock_camera
    assert C.view_layer.objects.active == view.camera
    print('AXISMELD_019_CAMERA_HEADER_PASS', flush=True)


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
