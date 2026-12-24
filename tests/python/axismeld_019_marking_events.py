# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#73. Compare observed button highlights with Q, W and RMB release results."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy
import numpy as np
from axismeld import hotbox_runtime

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_image_fixture import observed_radial_rectangles

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False


def wait(n=6):
    for _ in range(n):
        yield


def suite():
    win = C.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    C.preferences.view.ui_scale = float(os.environ.get('AM_HOTBOX_SCALE', 1))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(22)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    center = region.x + region.width // 2, region.y + region.height // 2
    scale = C.preferences.system.ui_scale
    theme = C.preferences.themes[0].user_interface
    for colors in (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item):
        colors.inner = (.8, .04, .65, 1)
        colors.inner_sel = (.04, .88, .88, 1)
    report = {'scale': scale, 'probes': []}

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def send(key, value='PRESS', xy=center):
        win.event_simulate(type=key, value=value, x=xy[0], y=xy[1])

    def capture(name):
        assert [op.bl_idname for op in win.modal_operators] == ['VIEW3D_OT_axismeld_hotbox']
        path = ART / (name + '.png')
        with view():
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            w, h = image.size
            data = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(data)
            return data.reshape(h, w, 4)[:, :, :3]
        finally:
            bpy.data.images.remove(image)

    with view():
        hotbox_runtime.reload_settings(C, session={'schema_version': 1, 'settings': {'transparency': 0}})
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_mode(type='EDGE') == {'FINISHED'}
        C.scene.transform_orientation_slots[1].type = 'GLOBAL'
    for key, directions, points in (
            ('Q', ('E', 'N', 'W', 'S'), [(95, 40, 'E')]),
            ('W', ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'), [(25, 30, 'NE'), (100, 120, 'NE')]),
            ('RMB', ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W'), [(36, 36, 'NE'), (80, 80, 'NE')])):
        send('MOUSEMOVE', 'NOTHING')
        yield from wait()
        trigger = 'RIGHTMOUSE' if key == 'RMB' else 'LEFTMOUSE'
        if key != 'RMB':
            send(key)
            yield from wait()
        send(trigger)
        yield from wait(10)
        before = capture(key)
        ring = observed_radial_rectangles(before, scale, directions)
        cx, cy = ring['center']
        for dx, dy, expected in points:
            pt = (round(cx + dx * scale), round(cy + dy * scale))
            send('MOUSEMOVE', 'NOTHING', pt)
            yield from wait(4)
            after = capture(f'{key}-{dx}-{dy}')
            scores = {}
            for slot, (a, b, c, d) in ring['rects'].items():
                diff = np.abs(after[b+1:d-1, a+2:c-2] - before[b+1:d-1, a+2:c-2])
                scores[slot] = float((diff.max(axis=2) > .16).mean())
            assert max(scores, key=scores.get) == expected and scores[expected] > .25, (key, pt, scores)
            assert all(v < .2 for k, v in scores.items() if k != expected), scores
            report['probes'].append(dict(key=key, offset=[dx, dy], highlight=expected, scores=scores))
        send(trigger, 'RELEASE', pt)
        yield from wait(8)
        if key != 'RMB':
            send(key, 'RELEASE', pt)
            yield from wait()
        assert not win.modal_operators
        if key == 'Q':
            assert C.workspace.tools.from_space_view3d_mode(C.mode).idname == 'builtin.select_lasso'
        elif key == 'W':
            assert C.scene.transform_orientation_slots[1].type == 'NORMAL'
            with view():
                assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
        else:
            assert C.mode == 'OBJECT'
        report[key] = 'release verified'
        (ART / 'marking019.json').write_text(json.dumps(report, indent=2), 'utf8')
    print('AXISMELD_019_MARKING_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .015
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
