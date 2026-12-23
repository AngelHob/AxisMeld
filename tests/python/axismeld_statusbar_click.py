# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""RET-18: compare modal and idle report clicks using same-window image references."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback

PASS = 'AXISMELD_STATUSBAR_CLICK_PASS'


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--width', type=int, default=960)
    parser.add_argument('--height', type=int, default=760)
    parser.add_argument('--language', choices=('zh_HANS', 'en_US'), default='zh_HANS')
    parser.add_argument('--scale', type=float, default=1.0)
    args = parser.parse_args()
    if sys.platform != 'win32' or args.width < 800 or args.height < 640 or not 1 <= args.scale <= 2:
        parser.error('Use Windows, at least 800x640 and UI scale 1 to 2')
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
               '--window-border', '--window-geometry', '40', '40', str(args.width), str(args.height),
               '--enable-event-simulate', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    result = dict(passed=False, requestedWidth=args.width)
    try:
        with binary.open('rb') as stream:
            result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
        with tempfile.TemporaryDirectory(dir=out) as temp:
            env = isolated_environment(temp)
            env['AXISMELD_TEST_ARTIFACTS'] = str(out)
            env.update(AXM_CLICK_LANG=args.language, AXM_CLICK_SCALE=str(args.scale))
            result.update(run_private(command, env, log))
        text = log.read_text(encoding='utf8', errors='replace')
        print(text, flush=True)
        steps = json.loads((out / 'steps.json').read_text(encoding='utf8'))
        result['outcome'] = steps.get('outcome')
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and
                            PASS in text.splitlines() and 'Traceback' not in text and
                            steps.get('verdict') == 'PASS' and
                            all((out / (s + '.png')).stat().st_size
                                for s in ('reference', 'moving', 'hit', 'control', 'idle-hit', 'idle-info')))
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
prefs.view.language = os.environ['AXM_CLICK_LANG']
prefs.view.use_translate_interface = True
prefs.themes[0].user_interface.wcol_state.info = (1, 0, 1, 1)
steps = dict(reports=[], frames={})


class WM_OT_statusbar_click_probe(bpy.types.Operator):
    bl_idname = 'wm.statusbar_click_probe'
    bl_label = 'Status Bar Report Probe'

    def execute(self, context):
        steps['reports'].append(time.monotonic())
        self.report({'INFO'}, '已完成' if prefs.view.language == 'zh_HANS' else 'Done')
        return {'FINISHED'}


def wait(count):
    for _ in range(count):
        yield


def save():
    (OUT / 'steps.json').write_text(json.dumps(steps, indent=2), encoding='utf8')


def reference_parts(idle, ref, scale):
    # The button strip is invariant. The first changed glyph starts the measurement.
    changed = np.flatnonzero((np.abs(ref - idle) > 15).sum(axis=0) >= 2)
    assert changed.size, 'NO_STATUS_CHANGE'
    left = int(changed[0])
    ink = np.flatnonzero(ref.max(axis=0) > 70)
    gaps = [(int(a), int(b)) for a, b in zip(ink, ink[1:])
            if a > left + 35 * scale and b - a > 13 * scale]
    assert gaps and left > 3 * 20 * scale, ('NO_MEASUREMENT_BOUNDARY', left, gaps)
    end, keys = gaps[0]
    hints = ref[:, keys:keys + round(82 * scale)]
    assert (hints > 80).sum() > 30 and end > left, 'EMPTY_HINTS'
    steps['bands'] = dict(buttonEnd=left, numberEnd=end, shortcutStart=keys)
    return ref[:, :left], ref[:, left:end+1], hints


def match(bar, template, offset):
    strips = np.lib.stride_tricks.sliding_window_view(bar[:, offset:], template.shape[1], axis=1)
    errors = np.abs(strips - template[:, None, :]).mean(axis=(0, 2))
    return dict(x=offset + int(errors.argmin()), error=float(errors.min()))


def suite():
    win, wm = C.window, C.window_manager
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(8)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(18)
    prefs.view.ui_scale = float(os.environ['AXM_CLICK_SCALE'])
    yield from wait(16)
    assert space_axismeld_layout.is_maya(C) and win.screen.show_statusbar
    assert prefs.view.language == os.environ['AXM_CLICK_LANG']
    scale = prefs.system.ui_scale
    steps.update(size=[win.width, win.height], scale=scale, requestedScale=float(os.environ['AXM_CLICK_SCALE']),
                 language=prefs.view.language, initialWindow=win.as_pointer(), clicks={})
    if steps['requestedScale'] > 1:
        assert scale > 1, 'UI_SCALE_NOT_APPLIED'
    bpy.utils.register_class(WM_OT_statusbar_click_probe)
    keys = wm.keyconfigs.addon.keymaps.new('Window', space_type='EMPTY')
    keys.keymap_items.new('wm.statusbar_click_probe', 'F19', 'PRESS', head=True)
    translate = keys.keymap_items.new('transform.translate', 'F18', 'PRESS', head=True)
    translate.properties.constraint_axis = (True, False, False)
    wm.keyconfigs.update()
    original = win.view_layer.objects.active
    obj_name, start = original.name, original.location.copy()
    pos = [0, 0]

    def view():
        area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
        region, = (r for r in area.regions if r.type == 'WINDOW')
        return area, region

    def delta():
        obj = win.view_layer.objects.active
        assert obj.name == obj_name and obj.mode == 'OBJECT'
        return [round(v, 5) for v in obj.location - start]

    def send(key, value='PRESS', **kw):
        win.event_simulate(type=key, value=value, x=pos[0], y=pos[1], **kw)

    def move(x, y):
        pos[:] = [int(x), int(y)]
        send('MOUSEMOVE', 'NOTHING')
        yield from wait(4)

    def tap(key, **kw):
        send(key, **kw)
        yield from wait(2)
        send(key, 'RELEASE')
        yield from wait(5)

    def center():
        _, r = view()
        yield from move(r.x + r.width // 2, r.y + r.height // 2)

    def shot(label):
        path = OUT / (label + '.png')
        with C.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            image.colorspace_settings.name = 'Non-Color'
            w, h = image.size
            assert (w, h) == (win.width, win.height)
            buf = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(buf)
            rgb = (buf.reshape(h, w, 4)[:, :, :3] * 255).round().astype(np.uint8)
        finally:
            bpy.data.images.remove(image)
        headers = [hashlib.sha256(rgb[r.y:r.y+r.height, r.x:r.x+r.width].tobytes()).hexdigest()[:16]
                   for r in view()[0].regions if r.type in {'HEADER', 'TOOL_HEADER'} and r.height > 3]
        r, g, b = rgb[:round(21 * scale)].transpose(2, 0, 1)
        yy, xx = np.where((r > 210) & (g < 80) & (b > 210))
        hit = []
        if xx.size >= 35 * scale**2:
            hit = [int((xx.min() + xx.max()) // 2), int((yy.min() + yy.max()) // 2)]
        frame = dict(delta=delta(), headers=headers, mouse=list(pos), hit=hit, pixels=int(xx.size),
                     modal=[op.bl_idname for op in win.modal_operators], windows=len(wm.windows),
                     last=wm.operators[-1].bl_idname if wm.operators else None,
                     reportAge=time.monotonic() - steps['reports'][-1] if steps['reports'] else None)
        steps['frames'][label] = frame
        save()
        print(label, frame, flush=True)
        return frame, g.astype(np.int16)

    def begin(label):
        send('F18')
        send('F18', 'RELEASE')
        for _ in range(80):
            yield
            if any(op.bl_idname == 'TRANSFORM_OT_translate' for op in win.modal_operators):
                break
        else:
            shot(label + '-not-started')
            raise AssertionError('TRANSLATE_NOT_STARTED')
        send('ONE', unicode='1')
        send('ONE', 'RELEASE')
        for _ in range(80):
            yield
            if delta() == [1, 0, 0]:
                break
        yield from wait(4)
        frame, bar = shot(label)
        assert frame['modal'] and frame['delta'] == [1, 0, 0], 'NUMERIC_TRANSLATION'
        return frame, bar

    def click(label):
        steps['clicks'][label] = list(pos)
        save()
        yield from tap('LEFTMOUSE')
        yield from wait(10)
        frame, _ = shot(label + '-after')
        children = [w for w in wm.windows if w != win]
        if children:
            child, = children
            with C.temp_override(window=child):
                assert bpy.ops.screen.screenshot(filepath=str(OUT / (label + '-info.png'))) == {'FINISHED'}
                assert [a.type for a in child.screen.areas] == ['INFO'], 'WRONG_WINDOW'
                assert child.scene == win.scene
                assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
            yield from wait(10)
        if win.modal_operators:
            yield from tap('ESC')
        assert len(wm.windows) == 1 and not win.modal_operators
        if children:
            assert delta() == [0, 0, 0], 'INFO_ALSO_COMMITTED'
            return 'INFO'
        if frame['modal']:
            assert delta() == [0, 0, 0]
            return 'MODAL_HELD'
        assert delta() == [1, 0, 0] and frame['last'] == 'TRANSFORM_OT_translate', 'UNEXPECTED_COMMIT'
        area, region = view()
        with C.temp_override(window=win, area=area, region=region):
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from wait(10)
        restored, _ = shot(label + '-undo')
        assert restored['delta'] == [0, 0, 0] and not restored['modal'], 'NOT_ONE_UNDO'
        return 'CONFIRM_ONCE'

    yield from center()
    area, region = view()
    with C.temp_override(window=win, area=area, region=region):
        assert bpy.ops.ed.undo_push(message='Before report click') == {'FINISHED'}
    idle, idle_bar = shot('idle')
    ref, ref_bar = yield from begin('reference')
    yield from tap('ESC')
    assert not ref['hit'] and not idle['hit'] and delta() == [0, 0, 0]
    buttons, number, hints = reference_parts(idle_bar, ref_bar, scale)
    yield from center()
    yield from tap('F19')
    assert len(steps['reports']) == 1
    moving, bar = yield from begin('moving')
    assert moving['hit'], 'MISSING_MODAL_REPORT'
    n = match(bar, number, buttons.shape[1])
    k = match(bar, hints, buttons.shape[1])
    steps['matches'] = dict(number=n, shortcuts=k, buttons=bool(np.array_equal(bar[:, :buttons.shape[1]], buttons)))
    save()
    assert idle['headers'] and idle['headers'] == ref['headers'] == moving['headers'], 'HEADER_CHANGE'
    assert steps['matches']['buttons'] and max(n['error'], k['error']) < 3, 'CONTROLS_CHANGED'
    yield from move(*moving['hit'])
    hit, _ = shot('hit')
    assert hit['hit'] == pos and hit['modal'] and hit['delta'] == [1, 0, 0], 'MODAL_TARGET_MOVED'
    target = list(pos)
    steps['modalClick'] = yield from click('modal')
    save()

    while time.monotonic() - steps['reports'][0] < 5.4:
        yield
    yield from center()
    control, _ = yield from begin('control')
    assert not control['hit']
    yield from move(*target)
    plain, _ = shot('control-hit')
    assert not plain['hit'] and plain['modal'] and plain['delta'] == [1, 0, 0]
    steps['controlClick'] = yield from click('control')
    assert steps['controlClick'] != 'INFO' and steps['clicks']['modal'] == steps['clicks']['control']
    assert steps['modalClick'] in ('INFO', steps['controlClick']), 'DIFFERENT_MODAL_ROUTING'
    save()

    yield from center()
    yield from tap('F19')
    assert len(steps['reports']) == 2
    banner, _ = shot('idle-report')
    assert banner['hit'] and not banner['modal']
    yield from move(*banner['hit'])
    for i in range(3):
        hover, _ = shot('hover-' + str(i))
        assert hover['hit'], 'IDLE_REPORT_DISAPPEARED'
        if hover['hit'] == pos:
            break
        yield from move(*hover['hit'])
    resting, _ = shot('idle-hit')
    assert resting['hit'] == pos and not resting['modal'] and resting['delta'] == [0, 0, 0]
    steps['idleClick'] = yield from click('idle')
    assert steps['idleClick'] == 'INFO' and win.as_pointer() == steps['initialWindow']
    steps.update(verdict='PASS', outcome=steps['modalClick'])
    save()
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
