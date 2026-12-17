# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Window checks for mode-switch hotbox triggers and native UI input ownership."""
import argparse
import json
import os
from pathlib import Path
import sys
from time import perf_counter
import traceback

TOOLS = {'Q': 'builtin.select_box', 'W': 'builtin.move', 'E': 'builtin.rotate', 'R': 'builtin.scale'}
HOTBOX = 'VIEW3D_OT_axismeld_hotbox'


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(args.blender.resolve(strict=True)), '--offline-mode', '--disable-autoexec',
           '--enable-event-simulate', '--window-geometry', '20', '20', '1620', '960',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    result = run_private(cmd, isolated_environment(root), log, timeout=120)
    data = log.read_bytes()
    path = root / 'cases.jsonl'
    result['completed'] = len(path.read_text('utf8').splitlines()) if path.exists() else 0
    result['passed'] = (result['returncode'] == 0 and result['samples'] > 0 and result['foreground'] == 0 and
                        b'GUARDS_COMPLETE' in data and b'Traceback' not in data and
                        b'Not freed memory blocks' not in data and result['completed'] == 16)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print(result)
    if not result['passed']:
        sys.stdout.buffer.write(data[-1600:])
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import numpy as np
from axismeld import adapter, hotbox_runtime
sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_image_fixture import menu_background_mask, observed_menu_rectangles, observed_radial_rectangles

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
popup = []


class VIEW3D_PT_guard_probe(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Guard'
    bl_label = 'Input'

    def draw(self, context):
        self.layout.prop(context.scene, 'guard_probe', text='')


class WM_OT_guard_probe(bpy.types.Operator):
    bl_idname = 'wm.guard_probe'
    bl_label = 'Input guard probe'

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        self.layout.label(text='Dialog active')
        popup.append(context.region_popup.type)

    def execute(self, context):
        popup.append('EXECUTED')
        return {'FINISHED'}

    def cancel(self, context):
        popup.append('CANCELLED')


def suite():
    win = C.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    ui = next(r for r in area.regions if r.type == 'UI')
    center = region.x + region.width // 2, region.y + region.height // 2
    point = center
    scale = C.preferences.system.ui_scale
    C.preferences.view.language = 'en_US'
    C.preferences.view.use_translate_interface = False
    bpy.utils.keyconfig_set(str(next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                                     if (Path(p) / 'AxisMeld_Maya_2026.py').exists())))

    def override():
        return C.temp_override(window=win, area=area, region=region)

    def event(kind, value='PRESS', **kwargs):
        win.event_simulate(type=kind, value=value, x=point[0], y=point[1], **kwargs)

    def tap(kind, **kwargs):
        event(kind, **kwargs)
        event(kind, 'RELEASE')

    def record(case, key, **details):
        row = dict(case=case, key=key, mode=C.mode, **details)
        print('GUARD', row, flush=True)
        with (ROOT / 'cases.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(row), file=stream)

    def pixels(name):
        path = ROOT / (name + '.png')
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            width, height = image.size
            return np.asarray(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
        finally:
            bpy.data.images.remove(image)

    def field(name):
        mask = menu_background_mask(pixels(name))
        boxes = observed_menu_rectangles(mask[:, ui.x:ui.x + ui.width], 60 * scale, 6 * scale)
        boxes = [b for b in boxes if ui.y < b[1] < ui.y + ui.height and b[3] - b[1] < 30 * scale]
        assert len(boxes) == 1, (name, boxes)
        left, bottom, right, top = boxes[0]
        return ui.x + (left + right) // 2, (bottom + top) // 2, ui.x + right

    def guarded(key):
        assert not win.screen.is_animation_playing
        event(key, **({'unicode': ' '} if key == 'SPACE' else {}))
        for phase in ('down', 'up'):
            yield .18
            ops = [op.bl_idname for op in win.modal_operators]
            print('INPUT', key, phase, ops, win.screen.is_animation_playing, flush=True)
            assert HOTBOX not in ops and not win.screen.is_animation_playing
            if phase == 'down':
                event(key, 'RELEASE')

    theme = C.preferences.themes[0].user_interface
    for colors in (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item):
        colors.inner = colors.inner_sel = (.8, .04, .65, 1)
    with override():
        hotbox_runtime.reload_settings(C, session={'schema_version': 1, 'settings': {
            'transparency': 0, 'appearance': {'theme_background': True, 'brightness': 0}}})
    yield .8
    original = adapter.run
    switches = []

    def observe(context, command, *args, **kwargs):
        result = original(context, command, *args, **kwargs)
        if command == 'selection.toggle_component':
            switches.append(perf_counter())
        return result

    adapter.run = observe
    event('MOUSEMOVE', 'NOTHING')
    yield .3
    assert C.mode == 'OBJECT'
    for key in (*TOOLS, 'RIGHTMOUSE'):
        for mode in ('EDIT_MESH', 'OBJECT'):
            assert not win.modal_operators and not win.screen.is_animation_playing
            switches.clear()
            tap('F8')
            deadline = perf_counter() + 1
            while not switches and perf_counter() < deadline:
                yield .001
            assert len(switches) == 1 and C.mode == mode, (key, mode, C.mode)
            elapsed = round((perf_counter() - switches[0]) * 1000, 2)
            event(key)
            yield .22
            ops = [op.bl_idname for op in win.modal_operators]
            print('TRIGGER', mode, key, elapsed, ops, flush=True)
            assert ops == [HOTBOX] and elapsed <= 100
            if key in TOOLS:
                assert C.workspace.tools.from_space_view3d_mode(mode).idname == TOOLS[key]
            else:
                observed_radial_rectangles(pixels('ring-' + mode), scale, ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W'))
                tap('ESC')
                yield .1
            event(key, 'RELEASE')
            yield .35
            assert not win.modal_operators and not win.screen.is_animation_playing and C.mode == mode
            record('immediate', key, queued_ms=elapsed)

    tap('F8')
    yield .4
    assert C.mode == 'EDIT_MESH'
    adapter.run = original
    bpy.utils.register_class(WM_OT_guard_probe)
    for key in ('SPACE', 'RIGHTMOUSE'):
        popup.clear()
        with override():
            assert bpy.ops.wm.guard_probe('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
        yield .3
        assert popup and set(popup) == {'TEMPORARY'}, popup
        pixels('popup-' + key)
        yield from guarded(key)
        if 'CANCELLED' not in popup:
            tap('ESC')
            yield .3
        assert 'CANCELLED' in popup and 'EXECUTED' not in popup, popup
        record('popup', key, events=popup)
    bpy.utils.unregister_class(WM_OT_guard_probe)

    theme.wcol_text.inner = theme.wcol_text.inner_sel = (.8, .04, .65, 1)
    bpy.types.Scene.guard_probe = bpy.props.StringProperty(options={'TEXTEDIT_UPDATE'})
    bpy.utils.register_class(VIEW3D_PT_guard_probe)
    area.spaces.active.show_region_ui = True
    yield .5
    ui.active_panel_category = 'Guard'
    yield .5
    assert ui.active_panel_category == 'Guard'
    x, y, right = field('initial')
    point = (x, y)
    event('MOUSEMOVE', 'NOTHING')
    yield .12
    tap('LEFTMOUSE')
    yield .12
    tap('A', unicode='a')
    yield .12
    assert C.scene.guard_probe == 'a', C.scene.guard_probe
    yield from guarded('SPACE')
    tap('B', unicode='b')
    yield .12
    assert C.scene.guard_probe == 'a b', C.scene.guard_probe
    record('text', 'SPACE', value=C.scene.guard_probe)
    pixels('editing')
    yield from guarded('RIGHTMOUSE')
    record('text', 'RIGHTMOUSE')
    tap('ESC')
    yield .2
    tap('ESC')
    yield .4

    point = right - round(6 * scale), y + round(31 * scale)
    event('MOUSEMOVE', 'NOTHING')
    yield .12
    event('LEFTMOUSE')
    yield .15
    for index, key in enumerate(('SPACE', 'RIGHTMOUSE')):
        distance = round((90 + index * 60) * scale)
        point = center[0], y + round(31 * scale) - distance
        event('MOUSEMOVE', 'NOTHING')
        yield .3
        moved = y - field('drag-' + key)[1]
        assert abs(moved - distance) <= 6 * scale, (moved, distance)
        yield from guarded(key)
        record('drag', key, displacement=moved)
    event('LEFTMOUSE', 'RELEASE')
    yield .6
    assert abs(field('settled')[1] - y) <= 4 * scale
    assert not win.modal_operators and not win.screen.is_animation_playing and C.mode == 'EDIT_MESH'
    bpy.utils.unregister_class(VIEW3D_PT_guard_probe)
    del bpy.types.Scene.guard_probe
    print('GUARDS_COMPLETE', flush=True)


steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1)
