# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#22 / #50. Windows client-only cursor bitmaps and OS window captures on an isolated desktop."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_private_window import capture_client, cursor_pixels, private_client
from axismeld_scene_fixture import ensure_factory_objects

ctx = bpy.context
out = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and Path(bpy.app.tempdir).resolve().is_relative_to(out)
ctx.preferences.view.show_splash = ctx.preferences.use_preferences_save = ctx.preferences.view.show_tooltips = False


def run():
    ensure_factory_objects()
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from range(12)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from range(16)
    win = ctx.window
    hwnd, width, height = private_client()
    assert (win.width, win.height) == (width, height), (win.width, win.height, width, height)
    area, = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    region = next(r for r in area.regions if r.type == 'WINDOW')
    view = area.spaces.active
    rv = view.region_3d
    scale = ctx.preferences.system.ui_scale
    cx, cy = region.x + region.width//2, region.y + region.height//2 + round(100*scale)

    def context():
        return ctx.temp_override(window=win, area=area, region=region)

    def event(key, value='PRESS', x=0, y=0, **mods):
        win.event_simulate(type=key, value=value, x=cx+round(x*scale), y=cy+round(y*scale), **mods)

    if os.environ.get('AM_WINDOWS', 'both') in {'both', 'capture'}:
        measure = {}
        stages = ('root',) if os.environ.get('AM_CAPTURE_ROOT_ONLY') == '1' else ('root', 'shell')
        for stage in stages:
            event('MOUSEMOVE', 'NOTHING')
            yield from range(5)
            event('RIGHTMOUSE')
            yield from range(8)
            if stage == 'shell':
                event('MOUSEMOVE', 'NOTHING', 104)
                yield from range(10)
                event('MOUSEMOVE', 'NOTHING', 104, -56)
            else:
                event('MOUSEMOVE', 'NOTHING', -104)
            yield from range(6)
            for key in ('OSKEY', 'LEFT_SHIFT', 'S'):
                event(key, 'PRESS', *([104, -56] if stage == 'shell' else [-104, 0]),
                      oskey=True, shift=key != 'OSKEY')
            for key in ('S', 'LEFT_SHIFT', 'OSKEY'):
                event(key, 'RELEASE', oskey=key != 'OSKEY', shift=key == 'S')
            event('MOUSEMOVE', 'NOTHING', 0, 150)
            yield from range(6)
            assert [op.bl_idname for op in win.modal_operators] == ['VIEW3D_OT_axismeld_hotbox']
            tones = capture_client(hwnd, width, height, out / (stage+'.bmp'))
            whole = capture_client(hwnd, width, height, out / (stage+'-whole.bmp'), whole=True)
            assert whole > 30, (stage, whole)
            with context():
                assert bpy.ops.screen.screenshot(filepath=str(out / (stage+'.png'))) == {'FINISHED'}
            measure[stage] = tones
            print('OS_CAPTURE', stage, tones, flush=True)
            event('RIGHTMOUSE', 'RELEASE', 0, 150)
            yield from range(7)
            assert not win.modal_operators and ctx.mode == 'OBJECT' and ctx.active_object.name == 'Cube'
            for suffix, entire in (('', False), ('-whole', True)):
                name = stage + '-released' + suffix + '.bmp'
                capture_client(hwnd, width, height, out / name, whole=entire)
                assert (out / name).read_bytes() != (out / (stage + suffix + '.bmp')).read_bytes()
        (out / 'frames.json').write_text(json.dumps({'tones': measure, 'center': [cx, cy], 'scale': scale}))
        assert all(tones > 30 for tones in measure.values()), measure
    if os.environ.get('AM_WINDOWS', 'both') in {'both', 'cursor'}:
        from axismeld_hover_events import translate_cursor
        view.shading.type = 'SOLID'
        view.shading.show_xray = False
        view.overlay.show_overlays = True
        view.show_gizmo = False
        rv.view_perspective = 'ORTHO'
        rv.view_rotation = Quaternion((1, 0, 0, 0))
        rv.view_location = Vector((0, 0, 0))
        rv.view_distance = 7
        rv.update()
        yield from range(10)

        def point(x, y):
            uv = location_3d_to_region_2d(region, rv, Vector((x, y, 1)))
            assert 0 < uv.x < region.width and 0 < uv.y < region.height
            return dict(x=round(uv.x + region.x), y=round(uv.y + region.y))

        observed = {}

        def observe(stage):
            observed[stage] = cursor_pixels(hwnd)

        yield from translate_cursor(win, context, point, observe)
        reference = {}
        for name in ('CROSSHAIR', 'DEFAULT'):
            win.cursor_set(name)
            reference[name] = cursor_pixels(hwnd)
        (out / 'cursor.json').write_text(json.dumps({'observed': observed, 'reference': reference}, indent=2))
        assert len(set(reference.values())) == 2, reference
        failed = [key for key, digest in observed.items() if digest != reference[
            'CROSSHAIR' if key.endswith(('_hit', '_reenter')) else 'DEFAULT']]
        assert not failed, failed
        print('NATIVE_CURSOR_PASS', len(observed), flush=True)
    print('WINDOWS012_STAGES', flush=True)


steps = run()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.8)
