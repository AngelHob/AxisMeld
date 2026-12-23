# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check transform measurements without obscuring 3D View controls."""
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
    width, height = os.environ.get('AXISMELD_TEST_WINDOW_SIZE', '1320x822').split('x')
    if int(width) < 900 or int(height) < 720:
        parser.error('Use at least 900x720 for the full length tool hints')
    with tempfile.TemporaryDirectory(prefix='view-status-', dir=output) as temp:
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
    warning = "AXISMELD_MT_general_workspace' is a menu item with unsupported"
    result['passed'] = (not result['returncode'] and 'AXISMELD_VIEWPORT_STATUS_PASS' in text and
                        'Traceback' not in text and warning not in text)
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

    middle = (view.x + view.width // 2, view.y + view.height // 2)

    def event(key, dx=0, dy=0):
        for value in (('NOTHING',) if key == 'MOUSEMOVE' else ('PRESS', 'RELEASE')):
            win.event_simulate(type=key, value=value, x=middle[0] + dx, y=middle[1] + dy)

    def capture(label):
        yield from wait(8)
        path = str(ART / (label + '.png'))
        assert bpy.ops.screen.screenshot(filepath=path) == {'FINISHED'}
        image = bpy.data.images.load(path, check_existing=False)
        try:
            w, h = image.size
            pixels = array('f', [0]) * (w * h * 4)
            image.pixels.foreach_get(pixels)

            def strip(x, y, width, height):
                digest = hashlib.sha256()
                for row in range(max(0, y), min(h, y + height)):
                    start = (row * w + x) * 4
                    digest.update(pixels[start:start + 4 * width])
                return digest.hexdigest()[:12]

            headers = tuple(strip(r.x, r.y, r.width, r.height)
                            for r in area.regions if r.type in {'HEADER', 'TOOL_HEADER'} and r.height > 3)
            assert headers
            bottom = strip(round(105 * scale), 0, w // 3, round(19 * scale))
            view_bottom = strip(view.x + view.width // 4, view.y, view.width // 2, round(44 * scale))
            print(label, headers, bottom, view_bottom, flush=True)
            return headers, bottom, view_bottom
        finally:
            bpy.data.images.remove(image)

    event('MOUSEMOVE')
    baseline = yield from capture('00-base')
    area.header_text_set('Dx: 1.0000 m   Dy: 0.0000 m   Dz: 1.0000 m   (1.4142 m)')
    status = yield from capture('01-feedback')
    area.header_text_set(None)
    cleared = yield from capture('02-clear')
    assert baseline[0] == status[0] == cleared[0]
    assert baseline[1] == cleared[1] != status[1]
    obj = context.active_object
    with context.temp_override(window=win, area=area, region=view):
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
    yield from wait()
    for name in ('translate', 'rotate', 'resize'):
        event('MOUSEMOVE', 62, 35)
        before = yield from capture(name + '-before')
        with context.temp_override(window=win, area=area, region=view):
            assert getattr(bpy.ops.transform, name)('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
        yield from wait()
        event('MOUSEMOVE', 150, -38)
        moving = yield from capture(name + '-moving')
        event('RET' if name == 'resize' else 'ESC', 150, -38)
        yield from wait(6)
        event('MOUSEMOVE', 62, 35)
        done = yield from capture(name + '-done')
        assert before[0] == moving[0] == done[0], (name, 'header')
        assert before[1] == done[1] != moving[1], (name, 'status bar')
    with context.temp_override(window=win, area=area, region=view):
        bpy.ops.object.mode_set(mode='OBJECT')
    assert context.active_object == obj
    win.screen.show_statusbar = False
    yield from wait(12)
    hidden = yield from capture('hidden')
    area.header_text_set('Dx: 1.0000 m   Dy: 0.0000 m   Dz: 1.0000 m')
    overlay = yield from capture('hidden-moving')
    area.header_text_set(None)
    restored = yield from capture('hidden-clear')
    assert hidden[0] == overlay[0] == restored[0]
    assert hidden[2] == restored[2] != overlay[2]
    win.screen.show_statusbar = True
    print('AXISMELD_VIEWPORT_STATUS_PASS', flush=True)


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
