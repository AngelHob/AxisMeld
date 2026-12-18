# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the two workspace launchers in an isolated Maya-style window."""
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
    parser.add_argument('--menu-only', action='store_true')
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    exe, script = args.blender.resolve(strict=True), Path(__file__).resolve()
    env = isolated_environment(root)
    if args.menu_only:
        env['AXM_MENU_ONLY'] = '1'
    command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--enable-event-simulate', '--window-border', '--window-geometry', '20', '20',
               '1920', '1017', '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    info = run_private(command, env, log, timeout=85)
    text = log.read_text('utf8', errors='replace')
    print(text[-1250:])
    assert info['returncode'] == info['foreground'] == 0 and info['samples'] > 0
    assert text.rstrip().endswith('Blender quit') and 'WORKSPACE_MENU_OK' in text.splitlines()
    assert 'Traceback' not in text and 'BLI_assert' not in text


assert __debug__
sys.path.insert(0, str(Path(__file__).resolve().parent))
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import blf
from axismeld_hotbox_geometry_fixture import primary_titles, native_fixture_surface, native_page
from axismeld import hotbox_runtime as runtime
from axismeld.workflows.workspaces import WORKSPACE_MENU
from bl_ui import space_axismeld_menubar as bar, space_axismeld_workspaces as ws

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
ctx = bpy.context


def wait(n=7):
    for _ in range(n):
        yield


def window_state(win, selected):
    assert not ws._pending and ws._checked_preset(ctx) == selected
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with ctx.temp_override(window=win, area=area, region=region):
        menus = json.loads(runtime.snapshot(ctx))['menus']
        assert runtime.dispatch(ctx, 'workspace.delete_current_workspace') == {'CANCELLED'}
    windows = next(n for group in menus for n in group['children'] if n['id'] == 'common.windows')
    menu = next(n for n in windows['children'] if n['id'] == WORKSPACE_MENU)
    presets = {n['id'].split('.')[-1]: n['checked'] for n in menu['children']
               if n.get('indicator') == 'radio' and n['enabled']}
    assert set(presets) == {'general', 'modeling_standard', 'animation', 'rigging', 'rendering_standard'}, presets
    assert sum(presets.values()) == 1 and presets[{'GENERAL': 'general', 'MODELING': 'modeling_standard'}[selected]]
    return region, menus, windows, menu


def page(anchor, entries, bounds, target):
    indicator = any(n.get('indicator') for n in entries)
    widths = {}
    for n in entries:
        extra = 0 if n['kind'] == 'separator' else 20 + 20*indicator
        if n['kind'] != 'menu' and n['children']:
            extra += 24
        label = n['label']
        widths[label] = max(widths.get(label, 0), blf.dimensions(0, label)[0]+extra)
    rows = native_page(anchor, [n['label'] for n in entries], widths.__getitem__, bounds,
                       submenu_indices=[i for i, n in enumerate(entries) if n['kind'] == 'menu'])
    return next(rect for n, rect in zip(entries, rows['items']) if n['id'] == target)


def point(rect):
    x, y, w, h = rect
    return int(x+w/2), int(y+h/2)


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
    original = win.workspace
    region, menus, windows, menu = window_state(win, 'GENERAL')
    center = region.x+region.width//2, region.y+region.height//2
    bounds = (region.x, region.y, region.width, region.height)
    native_fixture_surface((0, 0, win.width, win.height))
    blf.size(0, prefs.ui_styles[0].widget.points)
    title = primary_titles(menus, center, 1, lambda s: blf.dimensions(0, s)[0]+20)['Windows']
    parent = page(title, windows['children'], bounds, WORKSPACE_MENU)
    model = page(parent, menu['children'], bounds, WORKSPACE_MENU + '.modeling_standard')
    print('WORKSPACE_PATH', center, point(title), point(parent), point(model), flush=True)

    def event(key, value, pos):
        win.event_simulate(type=key, value=value, x=pos[0], y=pos[1])
        yield from wait()

    def tap(key):
        for state in ('PRESS', 'RELEASE'):
            yield from event(key, state, center)

    if os.getenv('AXM_MENU_ONLY'):
        assert bpy.ops.axismeld.workspace_profile(action='PRESET', target='MODELING') == {'FINISHED'}
    else:
        yield from event('MOUSEMOVE', 'NOTHING', center)
        yield from event('SPACE', 'PRESS', center)
        assert 'VIEW3D_OT_axismeld_hotbox' in [op.bl_idname for op in win.modal_operators]
        yield from event('MOUSEMOVE', 'NOTHING', point(title))
        yield from event('LEFTMOUSE', 'PRESS', point(title))
        yield from event('MOUSEMOVE', 'NOTHING', point(parent))
        yield from wait(15)
        yield from event('MOUSEMOVE', 'NOTHING', point(model))
        yield from event('LEFTMOUSE', 'RELEASE', point(model))
        yield from event('SPACE', 'RELEASE', point(model))
    yield from wait(30)
    assert win.workspace != original and not win.screen.is_animation_playing, win.workspace.name
    region, *_ = window_state(win, 'MODELING')
    if not os.getenv('AXM_MENU_ONLY'):
        print('WORKSPACE_SPACE_OK', flush=True)
    center = region.x+region.width//2, region.y+region.height//2
    count = len(bpy.data.workspaces)
    menu_id = bar._MENU_NAMES[WORKSPACE_MENU]
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    with ctx.temp_override(window=win, area=area, region=region):
        assert bpy.ops.wm.call_menu(name=menu_id) in ({'INTERFACE'}, {'FINISHED'})
    yield from wait()
    yield from tap('HOME')
    if os.getenv('AXM_MENU_ONLY'):
        bpy.ops.screen.screenshot(filepath=str(ROOT/'menu.png'))
    yield from tap('RET')
    yield from wait(26)
    assert win.workspace == original and len(bpy.data.workspaces) == count, win.workspace.name
    region, *_ = window_state(win, 'GENERAL')
    print('WORKSPACE_MENU_RETURN_OK', flush=True)
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    file = ws._root() / 'workspaces.json'
    before = file.read_bytes() if file.exists() else None
    with ctx.temp_override(window=win, area=area, region=region):
        assert runtime.dispatch(ctx, 'workspace.save_current_workspace_as') == {'RUNNING_MODAL'}
    yield from wait()
    yield from tap('ESC')
    yield from tap('ESC')
    assert (file.read_bytes() if file.exists() else None) == before and not ws._current(win.workspace)
    print('WORKSPACE_MENU_OK', flush=True)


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
