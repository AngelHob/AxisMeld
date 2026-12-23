# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare the rendered AxisMeld help line after real UI events, with tooltips disabled."""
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
    with tempfile.TemporaryDirectory(prefix='status-help-', dir=output) as temp:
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
    result['passed'] = (not result['returncode'] and 'AXISMELD_STATUS_HELP_PASS' in text and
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
    original = win.workspace
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(8)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(18)
    assert layout.is_maya(context)
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
    scale = prefs.system.ui_scale
    assert win.axismeld_toolbox_visible
    tools, = (r for a in win.global_areas if a.type == 'TOPBAR' for r in a.regions if r.type == 'TOOLS')
    assert tools.width > 1 and tools.height > 1
    assert not any(r.type == 'TOOLS' and r.width > 1 and r.height > 1 for r in area.regions)
    view, = (r for r in area.regions if r.type == 'WINDOW')
    middle = (view.x + view.width // 3, view.y + view.height // 3)

    def toolbox(index):
        return tools.x + tools.width // 2, tools.y + tools.height - round((22 + 31 * index) * scale)

    def active():
        tool = win.workspace.tools.from_space_view3d_mode(context.mode, create=False)
        return tool.idname, tool.idname_fallback, context.tool_settings.workspace_tool_type

    def signature():
        return (len(bpy.data.objects), tuple(obj.name for obj in context.selected_objects),
                tuple(context.active_object.location), win.workspace.as_pointer(), active())

    def sample(name, point):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=point[0], y=point[1])
        yield from wait(8)
        filename = str(ART / (name + '.png'))
        assert bpy.ops.screen.screenshot(filepath=filename) == {'FINISHED'}
        image = bpy.data.images.load(filename, check_existing=False)
        try:
            width, height = image.size
            pixels = array('f', [0]) * (width * height * 4)
            image.pixels.foreach_get(pixels)
            # Ignore the command buttons and the right-aligned version / memory counters.
            digest = hashlib.sha256()
            for y in range(round(20 * scale)):
                start = 4 * (y * width + round(295 * scale))
                digest.update(pixels[start:start + 4 * round(370 * scale)])
            print(name, digest.hexdigest()[:12], point, active(), flush=True)
            return digest.digest()
        finally:
            bpy.data.images.remove(image)

    before = signature()
    move = yield from sample('01-move', toolbox(1))
    rotate = yield from sample('02-rotate', toolbox(2))
    again = yield from sample('03-back', toolbox(1))
    assert move != rotate and move == again, 'Moving across adjacent tool buttons must update the help line'
    assert before == signature() and not win.modal_operators
    # Cross adjacent shelf and viewport controls, including the separator after camera/ortho.
    def shelf(index):
        return round((56 + index * 34) * scale), win.height - round(97 * scale)

    def header(x):
        return area.x + round(x * scale), area.y + area.height - round(34 * scale)

    def status(x):
        return round(x * scale), win.height - round(39 * scale)

    for strip, first, second in (
            ('status', status(141), status(163)), ('snap', status(297), status(319)),
            ('shelf', shelf(0), shelf(1)), ('view', header(18), header(38)),
            ('shading', header(135), header(154))):
        left = yield from sample(strip + '-1', first)
        right = yield from sample(strip + '-2', second)
        assert left != right and left == (yield from sample(strip + '-3', first)), strip
    assert before == signature() and not win.modal_operators
    win.workspace.status_text_set('Explicit workspace status takes priority')
    try:
        locked = yield from sample('04-locked', toolbox(2))
        assert locked != rotate and locked == (yield from sample('05-locked', toolbox(1)))
    finally:
        win.workspace.status_text_set(None)
    assert before == signature()
    initial = yield from sample('06-select', middle)
    results = {initial}
    for key, tool_id in (('W', 'move'), ('E', 'rotate'), ('R', 'scale')):
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type=key, value=value, x=middle[0], y=middle[1])
            yield from wait(4)
        result = yield from sample(key, middle)
        assert active()[0] == 'builtin.' + tool_id and not win.modal_operators
        assert result not in results, 'The help line must reflect the active tool'
        results.add(result)
    with context.temp_override(window=win, area=area, region=view):
        assert bpy.ops.transform.translate('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
    yield from wait(4)
    assert win.modal_operators
    modal = yield from sample('modal', middle)
    assert modal != result
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type='ESC', value=value, x=middle[0], y=middle[1])
    yield from wait(8)
    assert not win.modal_operators
    assert tuple(context.active_object.location) == before[2]
    assert (yield from sample('modal-end', middle)) == result
    drag = context.tool_settings.workspace_tool_type
    context.tool_settings.workspace_tool_type = 'DEFAULT' if drag == 'FALLBACK' else 'FALLBACK'
    assert (yield from sample('07-drag', middle)) != result
    context.tool_settings.workspace_tool_type = drag
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    yield from wait(10)
    assert (yield from sample('08-zh', toolbox(1))) != move
    win.workspace = original
    yield from wait(12)
    assert not layout.is_maya(context)
    print('AXISMELD_STATUS_HELP_PASS', flush=True)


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
