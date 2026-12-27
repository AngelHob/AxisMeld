# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Frame two UV maps from the revised controller fixture with the UV Toolkit open."""

from pathlib import Path
import hashlib
import json
import os
import sys
import traceback

import bmesh
import bpy
from axismeld.uv_editor.navigation import visible_bounds

C = bpy.context
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
SCENE = Path(os.environ['FIELD_EXAMPLE']).resolve(strict=True)
DONE = {'FINISHED'}
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(OUT) and not SCENE.is_relative_to(OUT)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert bpy.app.axismeld_version == '0.1.16'
C.preferences.use_preferences_save = C.preferences.view.show_splash = False


def pause(n=5):
    for _ in range(n):
        yield


def view(win, area):
    r = area.axismeld_active_view_region if area.type == 'VIEW_3D' else None
    r = r or next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=win, area=area, region=r)


def corners():
    rows = []
    for obj in sorted(C.objects_in_mode_unique_data, key=lambda item: item.name):
        bm = bmesh.from_edit_mesh(obj.data)
        layer = bm.loops.layers.uv.active
        rows.extend((tuple(l[layer].uv), l.uv_select_vert, l[layer].pin_uv)
                    for face in bm.faces if not face.hide for l in face.loops)
    return rows


def check(win, area, name, image):
    with view(win, area):
        for ob in C.objects_in_mode_unique_data:
            layers = ob.data.uv_layers
            assert layers.find(name) >= 0
            layers.active_index = layers.find(name)
    yield from pause(8)
    with view(win, area):
        original = corners()
        assert len(original) == 1600
        assert any(uv[0] > 1 for uv, *_ in original) == name.startswith('Mask')
        r = C.region
        x, y = int(r.x + .4 * r.width), int(r.y + .55 * r.height)
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from pause()
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type='A', value=value, x=x, y=y)
        yield from pause()
    with view(win, area):
        r = C.region
        left, bottom, right, top = visible_bounds(C)
        assert C.space_data.show_region_ui and C.space_data.image.name == 'Controller · 2 to 1'
        assert any(region.type == 'UI' and region.width > 100 for region in area.regions)
        assert corners() == original
        pixels = [r.view2d.view_to_region(*uv, clip=False) for uv, *_ in original]
        xx, yy = zip(*pixels)
        clearance = [min(xx) - left, min(yy) - bottom, right - max(xx), top - max(yy)]
        assert bpy.ops.screen.screenshot_area(filepath=str(OUT / image)) == DONE
        print('FRAME_016', name, len(original), clearance, flush=True)
        assert min(clearance) >= 2, (name, clearance)
        return dict(corners=len(pixels), margins=clearance, sidebarVisible=True, unchanged=True)


def suite():
    meta = json.loads((SCENE.parent / 'result.json').read_bytes())
    assert meta['passed'] and meta['Field-016'] == hashlib.sha256(SCENE.read_bytes()).hexdigest()
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    assert bpy.ops.wm.open_mainfile(filepath=str(SCENE), load_ui=True, use_scripts=False) == DONE
    yield from pause(17)
    win, = (w for w in C.window_manager.windows if not w.parent)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    with view(win, area):
        assert bpy.ops.object.mode_set(mode='EDIT') == DONE
        assert len(C.objects_in_mode_unique_data) == 2
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from pause(19)
    child, = (w for w in C.window_manager.windows if w.parent)
    area = next(a for a in child.screen.areas if a.type == 'IMAGE_EDITOR')
    with view(child, area):
        C.space_data.image = bpy.data.images['Controller · 2 to 1']
        C.space_data.show_region_ui = True
    data = {}
    for layer, image in zip(meta['maps'], ('Print.png', 'Mask.png'), strict=True):
        data[layer] = yield from check(child, area, layer, image)
    assert len(data) == 2 and meta['Field-016'] == hashlib.sha256(SCENE.read_bytes()).hexdigest()
    (OUT / 'result.json').write_text(json.dumps(dict(passed=True, layers=data), indent=2), 'utf8')
    print('AXISMELD_016_FRAME_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        sys.stdout.flush()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1., persistent=True)
