# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the moving distance label and unchanged modal hints in an isolated Maya viewport."""
import hashlib
import os
from pathlib import Path
import sys
import traceback


def run():
    import argparse
    import json
    import tempfile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('The desktop replay requires Windows')
    script = Path(__file__).resolve()
    sys.path[:0] = [str(script.parent), str(Path.cwd() / 'tests' / 'python')]
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    log = output / 'events.log'
    width, height = os.environ.get('AXISMELD_TEST_WINDOW_SIZE', '1520x920').split('x')
    if int(width) < 900 or int(height) < 720:
        parser.error('Use at least 900x720 for the full distance label')
    with tempfile.TemporaryDirectory(prefix='transform-readout-', dir=output) as temp:
        env = isolated_environment(temp)
        env['AXISMELD_TEST_ARTIFACTS'] = str(output)
        command = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--window-border', '--window-geometry', '80', '80', width, height,
                   '--enable-event-simulate', '--python-exit-code', '1', '--python', str(script)]
        result = run_private(command, env, log)
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    text = log.read_text(encoding='utf-8', errors='replace')
    print(text, flush=True)
    result['passed'] = (not result['returncode'] and 'AXISMELD_TRANSFORM_READOUT_PASS' in text and
                        'Traceback' not in text)
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    run()
    raise SystemExit(0)


from array import array
import bpy
from bl_ui import space_axismeld_layout as layout

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert os.environ.get('AXISMELD_TEST_DESKTOP')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
prefs = bpy.context.preferences
prefs.use_preferences_save = False
prefs.view.show_splash = False
prefs.view.show_tooltips = False
prefs.view.language = 'en_US'


def wait(count=6):
    for _ in range(count):
        yield


def suite():
    context = bpy.context
    win = context.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(8)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(18)
    assert layout.is_maya(context)
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
    scale = prefs.system.ui_scale
    view, = (r for r in area.regions if r.type == 'WINDOW')
    side = next((r for r in area.regions if r.type == 'UI' and r.width > 1), None)
    right = min(view.x + view.width, side.x) if side else view.x + view.width
    center = (view.x + right) // 2
    y = view.y + view.height // 2
    assert right - view.x > 450 * scale and view.height > 200 * scale
    cube = context.active_object
    original = tuple(cube.location)
    context.scene.unit_settings.system = 'METRIC'
    area.spaces.active.show_gizmo = False

    def event(key, offset, value='PRESS'):
        win.event_simulate(type=key, value=value, x=center + offset, y=y)

    def shot(name, visible):
        path = str(ART / (name + '.png'))
        assert bpy.ops.screen.screenshot(filepath=path) == {'FINISHED'}
        image = bpy.data.images.load(path, check_existing=False)
        try:
            width, height = image.size
            assert (width, height) == (win.width, win.height)
            pixels = array('f', [0]) * (width * height * 4)
            image.pixels.foreach_get(pixels)
            white = []
            for row in range(round(28 * scale), round(88 * scale)):
                start = (view.y + row) * width
                for x in range(center - round(215 * scale), center + round(215 * scale)):
                    index = 4 * (start + x)
                    if min(pixels[index:index + 3]) > .72:
                        white.append((x, row))
            print(name, 'center', center, 'scale', scale, 'white', len(white), flush=True)
            if visible:
                assert len(white) > 60
                xs, ys = zip(*white)
                print('bounds', min(xs), max(xs), min(ys), max(ys), flush=True)
                assert max(xs) - min(xs) > 130 * scale
                assert abs((min(xs) + max(xs)) / 2 - center) <= 8 * scale
                assert abs((min(ys) + max(ys)) / 2 - 58 * scale) <= 4 * scale
            else:
                assert len(white) < 20, 'Unexpected white text in the viewport after transform'
            # Modal shortcuts remain present, but changing distance should not rewrite them.
            status = hashlib.sha256()
            for row in range(round(20 * scale)):
                start = 4 * (row * width + round(295 * scale))
                status.update(pixels[start:start + 4 * round(370 * scale)])
            return white, status.digest()
        finally:
            bpy.data.images.remove(image)

    for confirm in (False, True):
        area.spaces.active.overlay.show_overlays = not confirm
        event('MOUSEMOVE', 0, 'NOTHING')
        yield from wait(10)
        tag = 'confirm' if confirm else 'cancel'
        _, idle = shot(tag + '-before', False)
        with context.temp_override(window=win, area=area, region=view):
            assert bpy.ops.transform.translate('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
        yield from wait(4)
        samples = []
        for offset in (31, 75):
            event('MOUSEMOVE', offset, 'NOTHING')
            yield from wait(8)
            assert win.modal_operators and tuple(cube.location) != original
            samples.append(shot(tag + '-' + str(offset), True))
        assert samples[0][0] != samples[1][0], 'Readout did not follow the transform'
        assert idle != samples[0][1] == samples[1][1], 'Check duplicate distance or missing modal hints'
        for value in ('PRESS', 'RELEASE'):
            event('RET' if confirm else 'ESC', 75, value)
        yield from wait(10)
        assert not win.modal_operators
        assert (tuple(cube.location) != original) == confirm
        shot(tag + '-after', False)
    print('AXISMELD_TRANSFORM_READOUT_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.0)
