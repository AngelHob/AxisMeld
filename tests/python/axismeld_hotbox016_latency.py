# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated GUI probe for #75. Draw callbacks measure a proxy, not screen presentation."""
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
import traceback

import bpy
from axismeld import hotbox_runtime

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = bpy.context.preferences.view.show_tooltips = False
HOTBOX = 'VIEW3D_OT_axismeld_hotbox'


def wait(count=5):
    for _ in range(count):
        yield


def suite():
    win = bpy.context.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(10)
    # Keep the same probe usable in the 0.1.5 comparison build.
    modern = 'axismeld_maya_layout' in dir(bpy.ops.workspace)
    layout = bpy.ops.workspace.axismeld_maya_layout if modern else getattr(bpy.ops, 'axismeld').maya_layout
    assert layout() == {'FINISHED'}
    yield from wait(16)
    area, = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    region = next(r for r in area.regions if r.type == 'WINDOW')
    sys.path.insert(0, str(Path(__file__).parent))
    theme = bpy.context.preferences.themes[0].user_interface
    for colors in (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item):
        colors.inner = colors.inner_sel = (.8, .04, .65, 1)
    with bpy.context.temp_override(window=win, area=area, region=region):
        hotbox_runtime.reload_settings(bpy.context, session={'schema_version': 1, 'settings': {
            'transparency': 0, 'appearance': {'theme_background': True, 'brightness': 0}}})
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
        if bpy.context.active_object is None:
            assert bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0)) == {'FINISHED'}
        assert bpy.context.active_object.type == 'MESH'
    yield from wait(10)
    cx, cy = region.x + region.width // 2, region.y + region.height // 2
    scale = bpy.context.preferences.system.ui_scale
    original = hotbox_runtime.snapshot
    snapshots, draws, timings = [], [], {}
    start = None

    def observe(*args, **kwargs):
        before = perf_counter()
        result = original(*args, **kwargs)
        if start is not None:
            snapshots.append({'ms': round((perf_counter() - before) * 1000, 3), 'chars': len(result)})
        return result

    def owners():
        return [op.bl_idname for op in win.modal_operators]

    def draw():
        if (start is not None and len(snapshots) > count and bpy.context.area == area and
                bpy.context.region == region and HOTBOX in owners()):
            draws.append(round((perf_counter() - start) * 1000, 3))


    def send(key, value='PRESS', dy=0, **modifiers):
        win.event_simulate(type=key, value=value, x=cx, y=cy + round(dy * scale), **modifiers)

    def capture(name):
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.screen.screenshot(filepath=str(ART / (name + '.png')))

    hotbox_runtime.snapshot = observe
    handle = bpy.types.SpaceView3D.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')
    try:
        for key in ('Q', 'W', 'E', 'R', 'SPACE'):
            send('MOUSEMOVE', 'NOTHING')
            yield from wait()
            for i in range(6):
                if key != 'SPACE' and not i:
                    send(key)
                    yield from wait(8)
                draws.clear()
                count = len(snapshots)
                start = perf_counter()
                send('SPACE' if key == 'SPACE' else 'LEFTMOUSE')
                while not draws or len(snapshots) <= count:
                    assert perf_counter() - start < 5, (key, i, owners(), snapshots)
                    yield
                start = None
                timings.setdefault(key, []).append(draws[0])
                yield from wait(6)
                if i == 0:
                    capture(key)
                if key == 'SPACE':
                    send('RIGHTMOUSE')
                    yield from wait(7)
                    if not i:
                        capture('views')
                    send('RIGHTMOUSE', 'RELEASE')
                    yield from wait(4)
                    send('SPACE', 'RELEASE')
                else:
                    send('LEFTMOUSE', 'RELEASE')
                yield from wait(6)
            if key != 'SPACE':
                send(key, 'RELEASE')
                yield from wait()
            assert not owners(), owners()
        if os.environ.get('AXISMELD_016'):
            for delay in (1, 80):
                send('SPACE')
                yield from wait(delay)
                send('RIGHTMOUSE')
                yield from wait(4)
                send('SPACE', 'RELEASE')
                yield from wait(4)
                send('MOUSEMOVE', 'NOTHING', 55)
                yield from wait(5)
                assert owners() == [HOTBOX], owners()
                capture('held-' + str(delay))
                send('MOUSEMOVE', 'NOTHING')
                send('RIGHTMOUSE', 'RELEASE')
                yield from wait(6)
                assert not owners() and not area.spaces.active.region_quadviews
            # Escape must consume the pending right release without navigating or reopening.
            rotation = tuple(region.data.view_rotation)
            send('SPACE')
            yield from wait()
            send('RIGHTMOUSE')
            yield from wait()
            send('SPACE', 'RELEASE')
            yield from wait()
            send('MOUSEMOVE', 'NOTHING', 55)
            yield from wait()
            send('ESC', 'PRESS', 55)
            send('ESC', 'RELEASE', 55)
            send('RIGHTMOUSE', 'RELEASE', 55)
            yield from wait(10)
            assert not owners() and tuple(region.data.view_rotation) == rotation
            assert not area.spaces.active.region_quadviews
        if os.environ.get('AXISMELD_016_PANEL'):
            # Legacy 100% transparency must not punch holes through the live menu.
            with bpy.context.temp_override(window=win, area=area, region=region):
                hotbox_runtime.reload_settings(bpy.context, session={'schema_version': 1, 'settings': {
                    'transparency': 100, 'appearance': {'theme_background': True, 'brightness': 0}}})
            def modeling(name):
                send('MOUSEMOVE', 'NOTHING')
                yield from wait()
                send('LEFT_SHIFT', shift=True)
                yield from wait()
                send('RIGHTMOUSE', shift=True)
                yield from wait(10)
                assert owners() == [HOTBOX], (name, owners())
                capture(name)
                send('RIGHTMOUSE', 'RELEASE', shift=True)
                yield from wait()
                send('LEFT_SHIFT', 'RELEASE')
                yield from wait()
                assert not owners(), owners()

            assert win.view_layer.objects.active.select_get()
            yield from modeling('modeling-center')
            view = area.spaces.active
            view.show_region_ui = True
            yield from wait(80)
            sidebar = next(r for r in area.regions if r.type == 'UI' and r.width > 32)
            cx = sidebar.x - round(32 * scale)
            cy = sidebar.y + sidebar.height // 2
            report_point = [cx, cy, sidebar.x, sidebar.width]
            (ART / 'panel-origin.json').write_text(json.dumps(report_point), 'utf8')
            for show in (False, True):
                view.show_region_ui = show
                yield from wait(80)
                yield from modeling(f'panel-{int(show)}-modeling')
                for key, button in [('Q', 'LEFTMOUSE'), ('SPACE', 'RIGHTMOUSE'), ('', 'RIGHTMOUSE')]:
                    send('MOUSEMOVE', 'NOTHING')
                    yield from wait()
                    if key:
                        send(key)
                        yield from wait(12)
                    send(button)
                    yield from wait(10)
                    assert owners() == [HOTBOX], (key, owners())
                    capture(f'panel-{int(show)}-{key or "component"}')
                    if show and key == 'SPACE':
                        send('SPACE', 'RELEASE')
                        yield from wait()
                        x = cx + round(105 * scale)
                        assert sidebar.x <= x < sidebar.x + sidebar.width
                        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=cy)
                        yield from wait()
                        assert owners() == [HOTBOX]
                        capture('panel-over')
                        win.event_simulate(type=button, value='RELEASE', x=x, y=cy)
                    else:
                        send(button, 'RELEASE')
                        yield from wait()
                        if key:
                            send(key, 'RELEASE')
                    yield from wait(14)
                    assert not owners(), (key, owners())
            assert view.show_region_ui
            # East over the N panel selects Side in the original viewport.
            from mathutils import Vector
            normal = region.data.view_rotation @ Vector((0, 0, 1))
            assert normal.x > .999 and region.data.view_perspective == 'ORTHO', tuple(normal)
    finally:
        bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
        hotbox_runtime.snapshot = original
    report = {'build': bpy.app.build_hash.decode(), 'scale': scale, 'snapshot': snapshots,
              'enqueue_to_draw_ms': {k: {'samples': v, 'first': v[0], 'median_repeat': median(v[1:]),
                                         'max_repeat': max(v[1:])} for k, v in timings.items()}}
    (ART / 'hotbox016.json').write_text(json.dumps(report, indent=2), 'utf8')
    print('AXISMELD_HOTBOX016_PASS', json.dumps(report), flush=True)


steps = suite()


def timer():
    try:
        next(steps)
        return .005
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(timer, first_interval=1)
