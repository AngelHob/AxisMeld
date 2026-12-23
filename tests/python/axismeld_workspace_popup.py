# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check top-bar workspace and menu-set popups on an isolated Windows desktop."""
import os
from pathlib import Path
import sys
import traceback


def run():
    import argparse
    import hashlib
    import json
    import tempfile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--picker-only', action='store_true', help='Measure the workspace picker only')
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
    with tempfile.TemporaryDirectory(prefix='popup-', dir=output) as temp:
        env = isolated_environment(temp)
        env['AXISMELD_TEST_ARTIFACTS'] = str(output)
        env['AXISMELD_PICKER_ONLY'] = '1' if args.picker_only else '0'
        command = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--window-border', '--window-geometry', '80', '80', '1440', '900',
                   '--enable-event-simulate', '--python-exit-code', '1', '--python', str(script)]
        result = run_private(command, env, log)
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    text = log.read_text(encoding='utf-8', errors='replace')
    print(text, flush=True)
    result['pickerOnly'] = args.picker_only

    result['passed'] = (not result['returncode'] and not result['foreground'] and
                        ('AXISMELD_PICKER_PASS' if args.picker_only else 'AXISMELD_WORKSPACE_POPUP_PASS') in text and
                        'Traceback' not in text and 'property not found' not in text)
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    run()
    raise SystemExit(0)

import bpy
from bl_ui import space_axismeld_layout as ui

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
prefs.view.use_translate_interface = True


def wait(count=6):
    for _ in range(count):
        yield


class Items:
    """Observe the same callbacks as the menus, rejecting editable fields in the dropdown."""
    def __init__(self):
        self.operators = []

    def row(self, **kwargs):
        child = Items()
        child.operators = self.operators
        return child

    def operator(self, identifier, **kwargs):
        from types import SimpleNamespace
        op = SimpleNamespace(identifier=identifier, **kwargs)
        self.operators.append(op)
        return op

    def separator(self):
        pass

    def label(self, **kwargs):
        pass

    def menu(self, identifier, **kwargs):
        pass


def inspect_menu(menu, ctx):
    from types import SimpleNamespace
    items = Items()
    menu.draw(SimpleNamespace(layout=items), ctx)
    return items


def check_picker_width(path, scale, *, long_name=False):
    """Read the factory theme button and popup from the same captured frame."""
    import numpy as np

    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        image.colorspace_settings.name = 'Non-Color'
        width, height = image.size
        buffer = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(buffer)
        area = buffer.reshape(height, width, 4)[::-1, -round(430 * scale):-round(15 * scale), :3]
        rgb = np.rint(area[:round(298 * scale)] * 255).astype(np.int16)
    finally:
        bpy.data.images.remove(image)
    red, green, blue = rgb[round(4 * scale):round(20 * scale)].transpose(2, 0, 1)
    active = (blue - red > 52) & (blue > 100) & (blue - green > 30)
    button = np.flatnonzero(active.sum(axis=0) > 1)
    background = np.all(rgb[round(32 * scale):] == 24, axis=2)
    panel = np.flatnonzero(background.mean(axis=0) > 0.84)
    assert button.size > 40 and panel.size > 12, (path.name, button.size, panel.size)
    # Include the one-pixel outline on either side of the popup.
    trigger, popup = int(np.ptp(button)) + 1, int(np.ptp(panel)) + 3
    print('PICKER_WIDTH', path.name, trigger, popup, flush=True)
    assert abs(panel[-1] + 1 - button[-1]) <= 3 * scale, path.name
    if long_name:
        assert popup > trigger + 40 * scale, (path.name, trigger, popup)
    else:
        assert abs(popup - trigger) <= 12 * scale, (path.name, trigger, popup)


def suite():
    from bl_ui import space_axismeld_workspaces as ws
    ctx = bpy.context
    win = ctx.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(8)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(15)
    manager = ctx.window_manager
    scale = prefs.system.ui_scale
    workspace = win.workspace
    workspace.name = 'Maya.003'
    workspace['axismeld_builtin'] = 'GENERAL'
    identity = workspace.session_uid
    manager.axismeld_viewport_menus = 'MAYA'

    def shot(name):
        with ctx.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(ART / (name + '.png'))) == {'FINISHED'}

    def click(x, y):
        point = dict(x=round(x * scale) if x >= 0 else win.width + round(x * scale),
                     y=win.height - round(y * scale))
        for kind, value in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')):
            win.event_simulate(type=kind, value=value, **point)
            yield from wait(3)
        yield from wait(4)

    def escape():
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type='ESC', value=value)
        yield from wait()

    if os.environ['AXISMELD_PICKER_ONLY'] == '1':
        for value in (1.0, 1.5):
            prefs.view.ui_scale = value
            yield from wait(12)
            scale = prefs.system.ui_scale
            for lang in ('en_US', 'zh_HANS'):
                prefs.view.language = lang
                yield from wait(10)
                with ctx.temp_override(window=win):
                    items = inspect_menu(ui.AXISMELD_MT_general_workspace, ctx)
                    presets = [op for op in items.operators
                               if op.identifier == 'workspace.axismeld_workspace_profile' and op.action == 'PRESET']
                    assert [op.target for op in presets] == list(ws.PRESETS)
                    assert len({op.text for op in presets}) == len(presets)
                    assert ws._label(ctx, workspace) == presets[0].text
                    links = [op.target for op in items.operators if op.identifier == 'workspace.axismeld_workspace_menu_link']
                    assert set(links) == ws.menu_options.TARGETS and len(links) == len(set(links))
                yield from click(-75, 10)
                name = 'picker-' + lang + '-' + str(scale)
                shot(name)
                check_picker_width(ART / (name + '.png'), scale)
                if lang == 'zh_HANS' and scale == 1:
                    yield from click(-44, 36)
                    shot('gear')
                yield from escape()
                assert win.workspace.session_uid == identity and not win.modal_operators
        prefs.view.ui_scale = scale = 1.0
        yield from wait(12)
        with ctx.temp_override(window=win):
            assert bpy.ops.workspace.duplicate('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from wait(12)
        label = '制作镜头 Long Project Workspace 012'
        win.workspace.name = label
        with ctx.temp_override(window=win):
            rows = inspect_menu(ui.AXISMELD_MT_general_workspace, ctx).operators
            assert any(op.identifier == 'workspace.axismeld_choose_workspace' and op.name == label for op in rows)
        yield from click(-75, 10)
        shot('project-long')
        check_picker_width(ART / 'project-long.png', scale, long_name=True)
        yield from escape()
        print('AXISMELD_PICKER_PASS', flush=True)
        return

    expected = ('MODELING', 'RIGGING', 'ANIMATION', 'FX', 'RENDERING')

    def check_sets(active):
        with ctx.temp_override(window=win):
            rows = inspect_menu(ui.AXISMELD_MT_menu_set, ctx).operators
            assert all(row.data_path == 'window_manager.axismeld_viewport_menus' for row in rows)
            assert tuple(row.value for row in rows) == expected, rows
            assert [row.value for row in rows if row.icon == 'CHECKMARK'] == [active], rows
            assert ui._top_menu_set(ctx) == active
            assert win.workspace.session_uid == identity
        print('MENU_SET', active, manager.axismeld_viewport_menus, flush=True)

    for language in ('en_US', 'zh_HANS'):
        prefs.view.language = language
        yield from wait(10)
        with ctx.temp_override(window=win):
            items = inspect_menu(ui.AXISMELD_MT_general_workspace, ctx)
            ids = [op.identifier for op in items.operators]
            assert ids.count('workspace.duplicate') == ids.count('workspace.axismeld_rename_workspace') == 1
            profiles = [op for op in items.operators if op.identifier == 'workspace.axismeld_workspace_profile']
            assert [op.target for op in profiles if op.action == 'PRESET'] == list(ws.PRESETS)
            assert {'SAVE', 'RESET'} <= {op.action for op in profiles}
            links = [op.target for op in items.operators if op.identifier == 'workspace.axismeld_workspace_menu_link']
            assert links == [key for key in ws.PRESETS if key in ws.menu_options.TARGETS]
            assert ids[-1] == 'workspace.axismeld_rename_workspace'
        yield from click(-75, 10)
        shot('workspace-' + language)
        if language == 'zh_HANS':
            # Renaming follows all presets and project groups, so its absolute row varies.
            for key in ('END', 'RET'):
                for value in ('PRESS', 'RELEASE'):
                    win.event_simulate(type=key, value=value)
                    yield from wait(3)
            yield from wait()
            shot('rename-menu')
        yield from escape()
        assert workspace.name == 'Maya.003'

    check_sets('MODELING')
    yield from click(57, 40)
    shot('automatic')
    yield from escape()
    workspace['axismeld_builtin'] = 'ANIMATION'
    check_sets('ANIMATION')
    assert manager.axismeld_viewport_menus == 'MAYA'
    for n, key in enumerate(expected):
        yield from click(57, 40)
        if n == 0:
            shot('animation')
        yield from click(50, 62 + n * 20)
        assert manager.axismeld_viewport_menus == key, (n, key, manager.axismeld_viewport_menus)
        check_sets(key)
    manager.axismeld_viewport_menus = 'MAYA'
    check_sets('ANIMATION')
    with ctx.temp_override(window=win):
        op = bpy.ops.workspace.axismeld_rename_workspace
        assert op('INVOKE_DEFAULT', False) == {'RUNNING_MODAL'}
    yield from wait()
    shot('rename')
    yield from escape()
    assert workspace.name == 'Maya.003'
    with ctx.temp_override(window=win):
        assert op('EXEC_DEFAULT', False, token='stale', name='Wrong') == {'CANCELLED'}
        assert op('EXEC_DEFAULT', False, token=str(identity), name='  ') == {'CANCELLED'}
        assert op('EXEC_DEFAULT', False, token=str(identity), name='制作 (A)') == {'FINISHED'}
        assert workspace.name == '制作 (A)' and win.workspace.session_uid == identity
        # Exercise the actual duplicate route and keep project copies separate from saved profiles.
        workspace.name = 'Maya'
        workspace['axismeld_builtin'] = 'GENERAL'
    for _ in range(3):
        with ctx.temp_override(window=win):
            assert bpy.ops.workspace.duplicate('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from wait(9)
    with ctx.temp_override(window=win):
        assert win.workspace.name == 'Maya.003' and win.workspace.session_uid != identity
        items = inspect_menu(ui.AXISMELD_MT_general_workspace, ctx)
        projects = [op.name for op in items.operators if op.identifier == 'workspace.axismeld_choose_workspace']
        assert len(projects) == 3, projects
        print('PROJECTS', projects, flush=True)
    yield from click(-75, 10)
    shot('project-copies')
    yield from escape()
    print('AXISMELD_WORKSPACE_POPUP_PASS', flush=True)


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
