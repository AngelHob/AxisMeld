# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#93: private desktop input test for the native mesh Sculpt brush controls."""
import json
import math
import os
from pathlib import Path
import sys
import traceback

import bpy

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_native_brush_fixture import activate, check_retirement

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
RADIAL = 'WM_OT_radial_control'
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False


def wait(n=4):
    for _ in range(n):
        yield


def suite():
    check_retirement()
    win = C.window
    path = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(path))
    C.preferences.view.ui_scale = float(os.environ.get('AM_SCULPT_SCALE', 1))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(20)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width//2, region.y + region.height//2
    scale = C.preferences.system.ui_scale
    report = {'scale': scale, 'events': []}

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def event(key, value='PRESS', dx=0, dy=0):
        win.event_simulate(type=key, value=value, x=x+dx, y=y+dy)

    def motion(dx=0, dy=0):
        event('MOUSEMOVE', 'NOTHING', dx, dy)

    def owner(expected=None):
        got = [op.bl_idname for op in win.modal_operators]
        assert got == ([expected] if expected else []), (expected, got)

    def save():
        (ART / 'sculpt_keys017.json').write_text(json.dumps(report, indent=2), 'utf8')

    config = C.window_manager.keyconfigs.active
    holds = [(km.name, k.type, k.properties.data_path_primary, k.properties.release_confirm)
             for km in config.keymaps for k in km.keymap_items
             if k.idname == 'wm.radial_control' and k.properties.axismeld_hold]
    assert sorted(holds) == [('Sculpt', 'B', 'tool_settings.sculpt.brush.size', True),
                             ('Sculpt', 'M', 'tool_settings.sculpt.brush.strength', True)], holds
    report['bindings'] = holds
    with view():
        assert bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2) == {'FINISHED'}
        obj = C.active_object
        mesh = tuple(v.co[:] for v in obj.data.vertices)
        assert bpy.ops.object.mode_set(mode='SCULPT') == {'FINISHED'}
    yield from wait(10)
    with view():
        brush = activate(C, 'Draw')
        unified = C.tool_settings.sculpt.unified_paint_settings
        brush.use_locked_size = 'VIEW'
    yield from wait(8)

    def values():
        return [(p.size, p.strength) for p in (brush, unified)]

    def trial(key, shared, dx, button=None, mouse_first=False, escape=False, back=False):
        motion()
        yield from wait()
        before = values()
        idx = int(shared)
        field = int(key == 'M')
        print('SCULPT_KEYS017_TRIAL', key, shared, dx, button, mouse_first, escape, back, flush=True)
        event(key)
        yield from wait()
        owner(RADIAL)
        if button:
            event(button)
            yield from wait()
            owner(RADIAL)
        motion(dx)
        yield from wait()
        owner(RADIAL)
        assert values() == before, (before, values())
        if back:
            motion()
            dx = 0
            yield from wait()
        if shared and button == 'LEFTMOUSE' and not escape:
            with view():
                assert bpy.ops.screen.screenshot(filepath=str(ART / (key+'.png'))) == {'FINISHED'}
        final_x = dx
        if mouse_first:
            event(button, 'RELEASE', dx)
            yield from wait()
            owner(RADIAL)
            final_x = dx + 17
            motion(final_x)
            yield from wait()
            assert values() == before
        if escape:
            event('ESC', dx=final_x)
            event('ESC', 'RELEASE', final_x)
            yield from wait()
            owner()
        event(key, 'RELEASE', final_x)
        yield from wait()
        owner()
        if button and not mouse_first:
            event(button, 'RELEASE', final_x)
            yield from wait()
            owner()
        after = values()
        assert after[1-idx] == before[1-idx] and after[idx][1-field] == before[idx][1-field]
        expected = before[idx][field]
        if not escape and dx:
            expected = (max(1, expected + 2*dx) if key == 'B'
                        else min(1., max(0., expected + dx/(165*scale))))
        assert math.isclose(after[idx][field], expected, abs_tol=1e-6), (before, after, expected)
        assert C.tool_settings.sculpt.brush == brush
        report['events'].append(dict(key=key, shared=shared, delta=dx, button=button,
                                     mouse_first=mouse_first, escape=escape, back=back,
                                     before=before, after=after))
        save()

    for shared in (False, True):
        with view():
            brush.use_unified_size = brush.use_unified_strength = shared
            brush.size, brush.strength = 91, .437
            unified.size, unified.strength = 113, .513
        yield from wait(6)
        for key in ('B', 'M'):
            yield from trial(key, shared, 0)
            yield from trial(key, shared, 24, 'LEFTMOUSE', mouse_first=True)
            yield from trial(key, shared, -12, 'MIDDLEMOUSE')
            yield from trial(key, shared, -13, 'LEFTMOUSE', escape=True)
            yield from trial(key, shared, 25, back=True)
            yield from trial(key, shared, -8)
            yield from trial(key, shared, -200)
    with view():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        assert tuple(v.co[:] for v in obj.data.vertices) == mesh
        C.tool_settings.use_proportional_edit_objects = False
    yield from wait(8)
    motion()
    yield from wait()
    event('B')
    yield from wait()
    owner('VIEW3D_OT_axismeld_soft_selection')
    event('B', 'RELEASE')
    yield from wait(8)
    owner()
    assert C.tool_settings.use_proportional_edit_objects
    report.update(unchanged_mesh=True, object_soft_selection=True)
    save()
    print('SCULPT_KEYS017_PASS', len(report['events']), flush=True)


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
