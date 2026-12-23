# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare native and Maya transform buttons, their text, hover bounds and real popovers."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


def main():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    width, height = os.environ.get('AXISMELD_TEST_WINDOW_SIZE', '1920x1000').split('x')
    startup = None
    if os.name == 'nt':
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
    result = subprocess.run(
        [str(args.blender.resolve()), '--offline-mode', '--disable-autoexec', '--factory-startup',
         '--window-border', '--window-geometry', '20', '20', width, height,
         '--enable-event-simulate', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())],
        env=env, startupinfo=startup, capture_output=True, timeout=180)
    log = result.stdout + result.stderr
    (root / 'run.log').write_bytes(log)
    sys.stdout.buffer.write(log)
    if result.returncode or b'AXISMELD_VIEWPORT_TRANSFORM_PASS' not in log or b'Traceback' in log:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    main()
    raise SystemExit(0)


import bpy
import numpy as np
from bl_ui import space_axismeld_shelf as shelf, space_axismeld_view as strip


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
C = bpy.context
assert not bpy.app.background and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert shelf.path().is_relative_to(ROOT) and not shelf.path().exists()


def wait(frames=4):
    for _ in range(frames):
        yield


def shot(name, *, pixels=False):
    path = ROOT / (name + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    print('CAPTURE', name, flush=True)
    if pixels:
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            image.colorspace_settings.name = 'Non-Color'
            w, h = image.size
            assert (w, h) == (C.window.width, C.window.height)
            data = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(data)
            return np.rint(data.reshape(h, w, 4)[::-1, :, :3] * 255).astype(np.int16)
        finally:
            bpy.data.images.remove(image)


def changes(first, second):
    """Visible changed column spans in a live header, ignoring single-pixel edge noise."""
    mask = np.max(abs(first - second), axis=-1) > 4
    columns = np.flatnonzero(mask.sum(axis=0) >= 5)
    groups = np.split(columns, np.flatnonzero(np.diff(columns) > 2) + 1)
    return [(int(group[0]), int(group[-1])) for group in groups if len(group) >= 4]


def glyphs(rgb, bounds):
    # Compare actual character strokes independently of the two different
    # button background colors. Trim antialiasing and the surrounding padding.
    left, right = bounds
    mask = np.min(rgb[:, left:right + 1], axis=-1) > 144
    yy, xx = np.nonzero(mask)
    assert len(xx) > 30, (bounds, 'missing text')
    return mask[yy.min():yy.max() + 1, xx.min():xx.max() + 1]


def overlap(native, maya):
    # A one-pixel difference in the outermost glyph need not move the rest.
    h, w = np.maximum(native.shape, maya.shape)
    a = np.zeros((h + 4, w + 4), dtype=bool)
    b = np.zeros_like(a)
    a[2:2 + native.shape[0], 2:2 + native.shape[1]] = native
    b[2:2 + maya.shape[0], 2:2 + maya.shape[1]] = maya
    hits = max(np.count_nonzero(a & np.roll(b, (i, j), (0, 1))) for i in range(-2, 3) for j in range(-2, 3))
    return round(2 * hits / (int(native.sum()) + int(maya.sum())), 3)


def exercise(win, area, region, tag, mode):
    tools = C.tool_settings
    slot = C.scene.transform_orientation_slots[0]
    header = next(r for r in area.regions if r.type == 'HEADER')
    scale = C.preferences.system.ui_scale
    prop = 'use_proportional_edit_objects' if mode == 'OBJECT' else 'use_proportional_edit'
    other = 'use_proportional_edit' if mode == 'OBJECT' else 'use_proportional_edit_objects'
    tools.use_snap = False
    tools.use_proportional_edit_objects = False
    tools.use_proportional_edit = False

    def event(kind, x, value='PRESS'):
        win.event_simulate(type=kind, value=value, x=header.x + x, y=header.y + header.height // 2)
        yield from wait(3)

    def click(x):
        yield from event('MOUSEMOVE', x, 'NOTHING')
        yield from event('LEFTMOUSE', x)
        yield from event('LEFTMOUSE', x, 'RELEASE')

    def capture(label):
        rgb = shot(tag + '-' + label, pixels=True)
        top = win.height - header.y - header.height
        return rgb[top:top + header.height, header.x:header.x + header.width].copy()

    # Dismiss any first-run overlays before measuring hover feedback.
    yield from event('ESC', 121)
    yield from event('ESC', 121, 'RELEASE')
    if tag.startswith('maya') and header.width < round(665 * scale):
        for _ in range(7):
            yield from event('WHEELDOWNMOUSE', header.width // 2)
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=region.x + region.width // 2,
                       y=region.y + region.height // 2)
    yield from wait()

    idle = {}
    for label in ('global', 'custom', 'mix'):
        tools.snap_elements = {'VERTEX', 'EDGE'} if label == 'mix' else {'INCREMENT'}
        slot.type = 'GLOBAL' if label == 'global' else '自定义坐标系'
        yield from wait(5)
        idle[label] = capture(label)

    # Locate both real toggles by their changed fills, not by offsets from
    # the window edge. The falloff control becomes enabled with the second.
    tools.use_snap = True
    setattr(tools, prop, True)
    yield from wait()
    active = capture('enabled')
    toggles = changes(idle['mix'], active)
    assert len(toggles) == 2, (tag, 'snap and proportional editing', toggles)
    snap, proportional = [left + round(9 * scale) for left, _right in toggles]
    positions = {'orientation': snap - round(100 * scale), 'pivot': snap - round(30 * scale),
                 'mix': (snap + proportional) // 2, 'falloff': proportional + round(25 * scale)}
    widths = {}
    bounds = {}
    for name, x in positions.items():
        yield from event('MOUSEMOVE', x, 'NOTHING')
        spans = changes(active, capture('hover-' + name))
        matches = [(a, b) for a, b in spans if a <= x <= b]
        assert len(matches) == 1, (tag, name, x, spans)
        a, b = bounds[name] = matches[0]
        widths[name] = b - a + 1
    widths['toggle_distance'] = proportional - snap
    widths['group'] = bounds['falloff'][1] - bounds['orientation'][0] + 1
    print('WIDTHS', tag, header.width, widths, flush=True)

    # The Chinese global and custom labels occupy the same selector.
    # Use their changed pixels to isolate the label from the arrow and borders.
    text = changes(idle['global'], idle['custom'])
    assert text and text[-1][1] - text[0][0] > 48 * scale, (tag, text)
    labels = {name: glyphs(idle[name], (text[0][0], text[-1][1])) for name in ('global', 'custom')}
    a, b = bounds['mix']
    labels['mix'] = glyphs(idle['mix'], (a, b - round(13 * scale)))

    yield from click(snap)
    assert not tools.use_snap and getattr(tools, prop)
    yield from click(proportional)
    assert not getattr(tools, prop) and not getattr(tools, other)
    yield from click(proportional)
    assert getattr(tools, prop) and not getattr(tools, other)
    yield from click(snap)
    assert tools.use_snap and tools.snap_elements == {'VERTEX', 'EDGE'}

    for name, panel in (('orientation', bpy.types.VIEW3D_PT_transform_orientations),
                        ('mix', bpy.types.VIEW3D_PT_snapping),
                        ('falloff', bpy.types.VIEW3D_PT_proportional_edit)):
        drawn = []

        def record(self, context):
            drawn.append((context.area.as_pointer(), context.mode))

        panel.append(record)
        try:
            x = positions[name]
            yield from click(x)
            yield from wait()
            expected = 'OBJECT' if mode == 'OBJECT' else 'EDIT_MESH'
            assert (area.as_pointer(), expected) in drawn, (tag, name, drawn)
            shot(tag + '-popover-' + name)
            yield from event('ESC', x)
            yield from event('ESC', x, 'RELEASE')
        finally:
            panel.remove(record)
    return widths, labels


def suite():
    win = C.window
    prefs = C.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = False
    prefs.view.show_tooltips = False
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    yield from wait(10)
    references = {}
    report = {}
    for kind in ('native', 'maya'):
        if kind == 'maya':
            cfg = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                       if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
            assert bpy.utils.keyconfig_set(str(cfg))
            yield from wait(10)
            assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
            yield from wait(18)
        area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        area.spaces.active.show_region_tool_header = True
        yield from wait(8)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            assert strip.compact(C) == (kind == 'maya')
            if kind == 'native':
                assert bpy.ops.transform.create_orientation(name='自定义坐标系', use=True) == {'FINISHED'}
        for mode in ('OBJECT', 'EDIT'):
            with C.temp_override(window=win, area=area, region=region):
                assert bpy.ops.object.mode_set(mode=mode) == {'FINISHED'}
            yield from wait()
            tag = kind + '-' + mode
            widths, labels = yield from exercise(win, area, region, tag, mode)
            report[tag] = {'widths': widths}
            if kind == 'native':
                references[mode] = widths, labels
                continue
            baseline, reference = references[mode]
            # Native transparent headers have a one-pixel unfilled outline on each side.
            for name, value in widths.items():
                assert abs(value - baseline[name]) <= 2, (tag, name, value, baseline[name])
            scores = {label: overlap(reference[label], mask) for label, mask in labels.items()}
            print('LABELS', tag, scores, flush=True)
            assert min(scores.values()) >= .80, (tag, scores)
            report[tag]['label_match'] = scores
        with C.temp_override(window=win, area=area, region=region):
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        yield from wait()
    (ROOT / 'measurements.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print('AXISMELD_VIEWPORT_TRANSFORM_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.7, persistent=True)
