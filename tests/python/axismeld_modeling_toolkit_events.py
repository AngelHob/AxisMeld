# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the Maya right toolkit with a private viewport, real buttons and native events."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    from axismeld_monitor_runner import isolated_environment, run_private
    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--buttons-only', action='store_true')
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    exe, script = args.blender.resolve(strict=True), Path(__file__).resolve()
    env = isolated_environment(root)
    if args.buttons_only:
        env['AXISMELD_BUTTONS_ONLY'] = '1'
    command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--enable-event-simulate', '--window-border', '--window-geometry', '20', '20',
               '1920', '1017', '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    info = run_private(command, env, log, timeout=85)
    text = log.read_text('utf8', errors='replace')
    print(text[-1250:])
    assert info['returncode'] == info['foreground'] == 0 and info['samples'] > 0
    assert text.rstrip().endswith('Blender quit') and 'TOOLKIT_OK' in text.splitlines()
    assert 'Traceback' not in text and 'BLI_assert' not in text


assert __debug__
sys.path.insert(0, str(Path(__file__).resolve().parent))
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import hotbox_runtime as runtime, menubar_runtime as menu
from bl_ui import space_axismeld_dock as dock

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
ctx = bpy.context


def wait(n=7):
    for _ in range(n):
        yield


def find_toggle(items):
    for node in items:
        if node.get('command') == 'display.modeling_toolkit':
            return node
        result = find_toggle(node.get('children', ()))
        if result:
            return result


def test():
    prefs = ctx.preferences
    prefs.view.show_tooltips = False
    prefs.view.language = 'en_US'
    win, = ctx.window_manager.windows
    preset = next(Path(p)/'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p)/'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(12)
    assert bpy.ops.axismeld.maya_layout() == {'FINISHED'}
    yield from wait(26)
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    ui = dock._sidebar(area)
    assert not area.axismeld_toolkit_detached
    left = area.spaces.active.show_region_toolbar
    page = 'display.show_modeling_toolkit'

    def view():
        return ctx.temp_override(window=win, area=area, region=region)

    def check(shown):
        assert not dock._pending and (dock._current(area) == dock._MODELING) == shown, dock._current(area)
        assert area.spaces.active.show_region_toolbar == left
        with view():
            row = find_toggle(json.loads(runtime.snapshot(ctx))['menus'])
            assert row and row['enabled'], row
            assert menu.state(ctx, 'command', row['command']) == ('checkbox', shown)
            assert row['label'] == ('Hide' if shown else 'Show') + ' Modeling Toolkit', row

    def shot(name):
        print('TOOLKIT', name, ui.x, ui.y, ui.width, ui.height, win.width, win.height, flush=True)
        with view():
            assert bpy.ops.screen.screenshot(filepath=str(ROOT/(name+'.png'))) == {'FINISHED'}

    def click(x, y):
        for key, value in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')):
            win.event_simulate(type=key, value=value, x=x, y=y)
            yield from wait(4)
        yield from wait(7)

    check(False)
    with view():
        token = menu.source_token(ctx)
        assert menu.run(ctx, 'command', page, token) == {'FINISHED'}
    yield from wait(15)
    check(True)
    shot('object')
    scale = prefs.system.ui_scale
    if 'AXISMELD_BUTTONS_ONLY' not in os.environ:
        with view():
            assert menu.run(ctx, 'command', page, token) == {'FINISHED'}
        yield from wait()
        assert dock._current(area) == dock._MODELING
        with view():
            assert runtime.dispatch(ctx, 'display.modeling_toolkit') == {'FINISHED'}
        yield from wait(18)
        check(False)
        yield from click(round(win.width-78*scale), round(win.height-39*scale))
        yield from wait(15)
        check(True)

    def hit(x, y):
        return click(round(ui.x+x*scale), round(ui.y+ui.height-y*scale))

    yield from hit(79, 47)
    assert ctx.mode == 'EDIT_MESH' and tuple(ctx.tool_settings.mesh_select_mode) == (True, False, False), tuple(ctx.tool_settings.mesh_select_mode)
    shot('edit')
    yield from hit(119, 47)
    assert tuple(ctx.tool_settings.mesh_select_mode) == (False, True, False)
    yield from hit(161, 47)
    assert tuple(ctx.tool_settings.mesh_select_mode) == (False, False, True)
    yield from hit(63, 303)
    tool = ctx.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
    assert tool and tool.idname == 'builtin.knife', tool.idname if tool else None
    assert area.spaces.active.show_region_toolbar == left
    shot('knife')
    yield from hit(33, 354)
    shot('more')
    print('TOOLKIT_OK', flush=True)


bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
steps = test()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1)
