# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""RET-18: observe one live report across numeric translation in a Chinese window."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback

PASS = 'AXISMELD_STATUSBAR_EDGES_PASS'


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--width', type=int, default=960)
    args = parser.parse_args()
    if sys.platform != 'win32' or args.width < 800:
        parser.error('Use Windows and at least 800 pixels')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    log = out / 'events.log'
    if log.exists() or (out / 'steps.json').exists():
        parser.error('Choose a fresh output directory')
    command = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--window-border', '--window-geometry', '40', '40', str(args.width), '760',
               '--enable-event-simulate', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    result = dict(passed=False, requestedWidth=args.width)
    try:
        with binary.open('rb') as stream:
            result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
        with tempfile.TemporaryDirectory(dir=out) as temp:
            env = isolated_environment(temp)
            env['AXISMELD_TEST_ARTIFACTS'] = str(out)
            result.update(run_private(command, env, log))
        text = log.read_text(encoding='utf8', errors='replace')
        print(text, flush=True)
        steps = json.loads((out / 'steps.json').read_text(encoding='utf8'))
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and
                            PASS in text.splitlines() and 'Traceback' not in text and
                            steps.get('verdict') == 'PASS' and
                            all((out / (s + '.png')).stat().st_size
                                for s in ('reference', 'idle', 'report', 'moving', 'cancel')))
    except Exception as exc:
        result['error'] = repr(exc)
        raise
    finally:
        (out / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    return 0 if result['passed'] else 1


if 'bpy' not in sys.modules:
    raise SystemExit(launch())

import bpy
import numpy as np
from bl_ui import space_axismeld_layout

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.app.background and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
prefs = C.preferences
prefs.use_preferences_save = prefs.view.show_splash = prefs.view.show_tooltips = False
prefs.view.language = 'zh_HANS'
prefs.view.use_translate_interface = True
prefs.themes[0].user_interface.wcol_state.info = (1, 0, 1, 1)
steps = dict(reports=[], frames={})


class WM_OT_statusbar_edges_probe(bpy.types.Operator):
    bl_idname = 'wm.statusbar_edges_probe'
    bl_label = 'Status Bar Report Probe'

    def execute(self, context):
        steps['reports'].append(time.monotonic())
        self.report({'INFO'}, '已完成')
        return {'FINISHED'}


def wait(count):
    for _ in range(count):
        yield


def save():
    (OUT / 'steps.json').write_text(json.dumps(steps, indent=2), encoding='utf8')


def suite():
    win = C.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(8)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(18)
    assert space_axismeld_layout.is_maya(C) and win.screen.show_statusbar
    assert prefs.view.language == 'zh_HANS'
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
    view, = (r for r in area.regions if r.type == 'WINDOW')
    scale = prefs.system.ui_scale
    steps.update(size=[win.width, win.height], scale=scale, language=prefs.view.language)
    obj = C.active_object
    start = obj.location.copy()
    bpy.utils.register_class(WM_OT_statusbar_edges_probe)
    keys = C.window_manager.keyconfigs.addon.keymaps.new('Window', space_type='EMPTY')
    keys.keymap_items.new('wm.statusbar_edges_probe', 'F19', 'PRESS', head=True)
    move = keys.keymap_items.new('transform.translate', 'F18', 'PRESS', head=True)
    move.properties.constraint_axis = (True, False, False)
    C.window_manager.keyconfigs.update()

    def event(key, **kw):
        for value in (('NOTHING',) if key == 'MOUSEMOVE' else ('PRESS', 'RELEASE')):
            win.event_simulate(type=key, value=value, x=view.x + view.width // 2,
                               y=view.y + view.height // 2, **(kw if value == 'PRESS' else {}))

    shortcut = None

    def shot(name):
        nonlocal shortcut
        path = OUT / (name + '.png')
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            image.colorspace_settings.name = 'Non-Color'
            w, h = image.size
            assert (w, h) == (win.width, win.height)
            pixels = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(pixels)
            rgb = (pixels.reshape(h, w, 4)[:, :, :3] * 255).round().astype(np.uint8)
        finally:
            bpy.data.images.remove(image)

        def digest(part):
            return hashlib.sha256(part.tobytes()).hexdigest()[:16]

        headers = [digest(rgb[r.y:r.y+r.height, r.x:r.x+r.width]) for r in area.regions
                   if r.type in {'HEADER', 'TOOL_HEADER'} and r.height > 3]
        bar = rgb[:round(21 * scale)]
        red, green, blue = bar.transpose(2, 0, 1)
        columns = np.where((red > 210) & (blue > 210) & (green < 80))[1]
        frame = dict(headers=headers, buttons=digest(bar[:, :round(212 * scale)]),
                     feedback=digest(bar[:, round(228 * scale):round(350 * scale)]),
                     marker=int(columns.size), x=[int(columns.min()), int(columns.max())] if columns.size else [],
                     delta=list(obj.location - start), modal=[op.bl_idname for op in win.modal_operators],
                     age=time.monotonic() - steps['reports'][0] if steps['reports'] else None)
        if name == 'reference':
            shortcut = green[:, round(399 * scale):round(482 * scale)].astype(np.int16)
            assert (shortcut > 80).sum() > 30, 'SHORTCUT_REFERENCE_EMPTY'
        if name == 'moving':
            # The native confirm/cancel row can move horizontally when the banner is present.
            start_x = round(350 * scale)
            strips = np.lib.stride_tricks.sliding_window_view(
                green[:, start_x:], shortcut.shape[1], axis=1)
            errors = np.abs(strips - shortcut[:, None, :]).mean(axis=(0, 2))
            frame.update(shortcutX=start_x + int(errors.argmin()), shortcutError=float(errors.min()))
        steps['frames'][name] = frame
        print(name, frame, flush=True)
        save()
        return frame

    def translate(label):
        event('F18')
        for _ in range(80):
            yield
            if any(op.bl_idname == 'TRANSFORM_OT_translate' for op in win.modal_operators):
                break
        else:
            raise AssertionError('TRANSLATE_NOT_STARTED')
        event('ONE', unicode='1')
        for _ in range(80):
            yield
            if abs(obj.location.x - start.x - 1) < 1e-5:
                break
        yield from wait(4)
        frame = shot(label)
        event('ESC')
        yield from wait(6)
        return frame

    event('MOUSEMOVE')
    yield from wait(10)
    reference = yield from translate('reference')
    assert not reference['marker'] and reference['modal'] and abs(reference['delta'][0] - 1) < 1e-5
    assert (obj.location - start).length < 1e-6 and not win.modal_operators
    idle = shot('idle')
    event('F19')
    yield from wait(8)
    before = shot('report')
    during = yield from translate('moving')
    after = shot('cancel')
    assert len(steps['reports']) == 1 and after['age'] < 4.5, 'REPORT_TIMER_OR_DISPATCH'
    assert not idle['marker'] and min(before['marker'], after['marker']) > 35, 'REPORT_CONTROL_NOT_VISIBLE'
    assert during['modal'] and not after['modal'] and abs(during['delta'][0] - 1) < 1e-5, 'NUMERIC_INPUT'
    assert (obj.location - start).length < 1e-6, 'CANCEL_FAILED'
    failures = []
    if during['marker'] < min(before['marker'], after['marker']) * .75:
        failures.append('REPORT_CLIPPED' if during['marker'] else 'REPORT_OFFSCREEN')
    if not before['headers'] or before['headers'] != during['headers'] or before['headers'] != after['headers']:
        failures.append('HEADER_CHANGED')
    if not before['buttons'] == during['buttons'] == after['buttons']:
        failures.append('BUTTON_STRIP_CHANGED')
    if not before['feedback'] == after['feedback'] != during['feedback'] == reference['feedback']:
        failures.append('FEEDBACK_NOT_RESTORED_OR_UNCHANGED')
    if during['shortcutError'] > 3:
        failures.append('SHORTCUT_PREFIX_CHANGED_OR_MISSING')
    steps['verdict'] = ','.join(failures) or 'PASS'
    save()
    assert not failures, failures
    print(PASS, flush=True)


sequence = suite()


def tick():
    try:
        next(sequence)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        steps['error'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
