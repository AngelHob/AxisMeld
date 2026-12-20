# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read back simulated WM events and observe their effects in a disposable GUI."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_image_fixture import (
    menu_background_mask, observed_menu_rectangles, observed_radial_rectangles,
)

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
OUTPUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
PROFILE = os.environ['AXISMELD_INPUT_PROFILE']
START = os.environ.get('AXISMELD_INPUT_START', 'full')
assert START in {'full', 'return', 'options'}
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.view.show_tooltips = False
HOTBOX = 'VIEW3D_OT_axismeld_hotbox'
REPORT = {'profile': PROFILE, 'simulated': True, 'checks': []}
if START != 'full':
    REPORT['partialFrom'] = START


def record(message):
    print('INPUT', message, flush=True)
    REPORT['checks'].append(message)


def settle(count=6):
    for _ in range(count):
        yield


def center(rect):
    return (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2


def suite():
    win = bpy.context.window
    if PROFILE == 'guard':
        try:
            win.event_simulate(type='SPACE', value='PRESS', repeat=True)
        except RuntimeError as error:
            assert '--enable-event-simulate' in str(error), str(error)
            record('Simulation unavailable without the existing command-line gate')
            return
        raise AssertionError('Simulation unexpectedly enabled')

    from axismeld import hotbox_runtime
    wm = bpy.context.window_manager
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    prefs = bpy.context.preferences
    prefs.view.language = 'zh_HANS' if PROFILE in {'scaled', 'secondary'} else 'en_US'
    prefs.view.ui_scale = 1.5 if PROFILE == 'scaled' else 1
    theme = prefs.themes[0].user_interface
    for colors in (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item):
        colors.inner = colors.inner_sel = (.8, .04, .65, 1)
    yield from settle(14)
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    sidebar = next(r for r in area.regions if r.type == 'UI')
    origin = (region.x + region.width // 2, region.y + region.height // 2)
    pos = list(origin)
    scale = prefs.system.ui_scale
    REPORT.update(window=[win.x, win.y, win.width, win.height],
                  viewport=[region.width, region.height], scale=scale, language=prefs.view.language)
    print('WINDOW', REPORT, flush=True)
    if PROFILE == 'secondary':
        left, _, right, _ = json.loads(os.environ['AXISMELD_MONITORS'])[1]
        assert left <= win.x + win.width / 2 < right, REPORT
    if PROFILE == 'narrow':
        assert win.width <= 1024 and win.height <= 720
    if PROFILE == 'scaled':
        assert scale >= 1.49

    def override():
        return bpy.context.temp_override(window=win, area=area, region=region)

    def send(key, value='PRESS', point=None, *, device='NONE', pressure=1., repeat=False):
        if point is not None:
            pos[:] = map(round, point)
        event = win.event_simulate(type=key, value=value, x=pos[0], y=pos[1],
                                   tablet=device, pressure=pressure, repeat=repeat)
        assert event.is_repeat == repeat and event.is_tablet == (device != 'NONE')
        assert event.is_mouse_absolute == (device != 'NONE') and abs(event.pressure - pressure) < 1.e-5

    def pen(key, value='PRESS', point=None, pressure=.6):
        send(key, value, point, device='PEN', pressure=pressure)

    def modals():
        return [op.bl_idname for op in win.modal_operators]

    def tool():
        return win.workspace.tools.from_space_view3d_mode('OBJECT').idname

    def picture(tag):
        path = OUTPUT / (tag + '.png')
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            w, h = image.size
            return np.asarray(image.pixels[:], dtype=np.float32).reshape(h, w, 4)
        finally:
            bpy.data.images.remove(image)

    def observe(tag, directions=('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW')):
        pixels = picture(tag)
        ring = observed_radial_rectangles(pixels, scale, directions)
        columns = observed_menu_rectangles(menu_background_mask(pixels), 60 * scale, 60 * scale)
        print('OBSERVED', tag, ring['center'], columns, flush=True)
        return ring, columns

    def scene():
        return tuple((o.name, o.select_get(), tuple(map(tuple, o.matrix_world)))
                     for o in bpy.context.scene.objects)

    with override():
        hotbox_runtime.reload_settings(bpy.context, session={'schema_version': 1, 'settings': {
            'transparency': 0, 'appearance': {'theme_background': True, 'brightness': 0}}})
    initial = scene()
    slot = bpy.context.scene.transform_orientation_slots[1]
    slot.type = 'GLOBAL'
    if START == 'full':
        for kind, value, options in (('W', 'RELEASE', {'repeat': True}),
                                     ('LEFTMOUSE', 'PRESS', {'repeat': True}),
                                     ('W', 'PRESS', {'tablet': 'PEN'}),
                                     ('MOUSEMOVE', 'NOTHING', {'pressure': .2})):
            try:
                win.event_simulate(type=kind, value=value, **options)
            except RuntimeError:
                continue
            raise AssertionError(('Invalid event accepted', kind, value, options))
        plain = win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=origin[0], y=origin[1])
        assert not plain.is_repeat and not plain.is_tablet and not plain.is_mouse_absolute
        send('MOUSEMOVE', 'NOTHING', device='ERASER', pressure=0.)
        send('MOUSEMOVE', 'NOTHING')
        yield from settle()
        record('Guarded combinations, plain defaults and eraser hover')
        send('SPACE')
        yield from settle(17)
        assert modals() == [HOTBOX], modals()
        for _ in range(24):
            send('SPACE', repeat=True)
        yield from settle(2)
        assert modals() == [HOTBOX], modals()
        send('SPACE', 'RELEASE')
        yield from settle()
        assert not modals() and len([r for r in area.regions if r.type == 'WINDOW']) == 1
        record('24 Space repeats did not restart timing or toggle quad view')
        pen('MOUSEMOVE', 'NOTHING', origin, 0.)
        send('W')
        yield from settle()
        pen('LEFTMOUSE', pressure=.25)
        yield from settle()
        root, columns = observe('move')
        assert len(columns) == 1 and tool() == 'builtin.move' and modals() == [HOTBOX]
        for _ in range(16):
            send('W', repeat=True)
        yield from settle(4)
        assert observe('auto-repeat') == (root, columns)
        assert modals() == [HOTBOX] and scene() == initial
        record('16 W repeats kept one unchanged radial menu during a pen press')
        # Cross the submenu and reach a concrete parent action in one queue batch.
        pen('MOUSEMOVE', 'NOTHING', center(root['rects']['S']), .3)
        pen('MOUSEMOVE', 'NOTHING', center(root['rects']['NW']), .85)
        pen('LEFTMOUSE', 'RELEASE', pressure=0.)
        send('W', 'RELEASE')
        yield from settle()
        assert slot.type == 'LOCAL' and tool() == 'builtin.move' and not modals(), (slot.type, modals())
        record('Quick pen crossing executed the intended orientation once')
        for i in range(5):
            send('MOUSEMOVE', 'NOTHING', origin)
            send('W')
            send('LEFTMOUSE')
            send('LEFTMOUSE', 'RELEASE')
            send('W', 'RELEASE')
            yield from settle(3)
            assert not modals() and tool() == 'builtin.move' and scene() == initial, i
        record('Five fast press and release sequences left no modal owner')
    else:
        with override():
            assert bpy.ops.wm.tool_set_by_id(name='builtin.move') == {'FINISHED'}
        slot.type = 'LOCAL'
        yield from settle()
    if START != 'options':
        pen('MOUSEMOVE', 'NOTHING', origin, 0.)
        send('W')
        yield from settle()
        pen('LEFTMOUSE')
        yield from settle()
        root, columns = observe('second-move')
        pen('MOUSEMOVE', 'NOTHING', center(root['rects']['N']), .4)
        yield from settle(16)
        child, _ = observe('symmetry', ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W'))
        pen('MOUSEMOVE', 'NOTHING', center(child['rects']['W']), .55)
        yield from settle()
        west, southwest = child['rects']['W'], child['rects']['SW']
        # Follow the observed gap between rows, even for compact or scaled layouts.
        gap = west[1] - southwest[3]
        assert gap >= 3 * scale, (west, southwest)
        pen('MOUSEMOVE', 'NOTHING', (west[2] + 8 * scale, (west[1] + southwest[3]) / 2), .55)
        yield from settle()
        assert observe('returned') == (root, columns)
        pen('LEFTMOUSE', 'RELEASE', pressure=0.)
        send('W', 'RELEASE')
        yield from settle()
        assert slot.type == 'LOCAL' and not modals() and scene() == initial
        record('Stationary pen dwell and parent return preserved the selection')
    with override():
        area.spaces.active.show_region_ui = True
    yield from settle(15)
    sidebar.active_panel_category = 'Item'
    area.tag_redraw()
    yield from settle()
    assert sidebar.active_panel_category == 'Item'
    for expected in ('Tool', 'Item'):
        current = (region.x + max(70, (region.width - sidebar.width) // 2),
                   region.y + region.height // 2)
        pen('MOUSEMOVE', 'NOTHING', current, 0.)
        send('W')
        yield from settle()
        # Native dropdowns use the same diagnostic color. A tall W menu can
        # even touch the Playback button on a short timeline.
        existing = menu_background_mask(picture('before-options-' + expected))
        pen('LEFTMOUSE')
        yield from settle()
        pixels = picture('options-' + expected)
        columns = observed_menu_rectangles(menu_background_mask(pixels) & ~existing,
                                           60 * scale, 100 * scale)
        assert len(columns) == 1, columns
        x0, y0, x1, y1 = columns[0]
        assert abs((y1 - y0) / scale - (10 * 18 + 3 * 4.5)) <= 4, columns
        pen('MOUSEMOVE', 'NOTHING', ((x0 + x1) / 2, y0 + 9 * scale), .7)
        yield from settle(4)
        pen('LEFTMOUSE', 'RELEASE', pressure=0.)
        send('W', 'RELEASE')
        yield from settle(14)
        picture('sidebar-' + expected)
        assert area.spaces.active.show_region_ui and sidebar.active_panel_category == expected, (
            expected, sidebar.width, sidebar.active_panel_category, modals())
        assert not modals() and scene() == initial
    record('W tool options restored the visible Item tab and left scene data unchanged')


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        REPORT['passed'] = True
    except BaseException:
        REPORT['passed'] = False
        traceback.print_exc()
    (OUTPUT / 'input.json').write_text(json.dumps(REPORT, indent=2), encoding='utf-8')
    if not REPORT['passed']:
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    marker = 'AXISMELD_PRODUCTION_INPUT_PASS' if START == 'full' else 'AXISMELD_PRODUCTION_INPUT_PARTIAL'
    print(marker, PROFILE, START, flush=True)
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(tick, first_interval=1)
