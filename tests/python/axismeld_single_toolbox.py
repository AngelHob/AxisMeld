# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated, serial UI regression for legacy files with two open 3D toolbars.

Run with system Python and --blender <new AxisMeld.exe> --output <new directory>.
Pass --legacy-blender <previous AxisMeld.exe> to author the fixture with an older build.
"""
from copy import deepcopy
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--legacy-blender', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    current = args.blender.resolve(strict=True)
    previous = (args.legacy_blender or current).resolve(strict=True)
    source = root / 'legacy.blend'
    for stage in ('save', 'raw', 'reopen', 'readback'):
        profile = root / stage
        profile.mkdir()
        env = isolated_environment(profile)
        env['AXISMELD_TOOLBOX_STEP'] = stage
        exe = previous if stage in {'save', 'readback'} else current
        flags = ['--factory-startup'] if stage == 'raw' else []
        if stage != 'save':
            flags.append(str(root / 'new.blend' if stage == 'readback' else source))
        cmd = [str(exe), '--disable-autoexec', '--offline-mode',
               '--window-geometry', '30', '30', '1540', '940', *flags,
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
        logfile = root / (stage + '.log')
        if sys.platform == 'win32':
            from axismeld_monitor_runner import run_private
            status = run_private(cmd, env, logfile, 120)['returncode']
        else:
            with logfile.open('wb') as out:
                status = subprocess.run(cmd, env=env, cwd=root, stdout=out,
                                        stderr=subprocess.STDOUT, timeout=120).returncode
        log = logfile.read_bytes()
        if status or b'Traceback' in log or ('TOOLBOX_PASS ' + stage).encode() not in log:
            sys.stdout.buffer.write(log[-3000:])
            raise SystemExit('Failed: ' + stage)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if stage == 'save':
            initial = digest
        assert digest == initial
        print('PASS', stage, exe, digest, flush=True)
    print('AXISMELD_SINGLE_TOOLBOX_PASS', flush=True)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from bl_ui import space_axismeld_layout as ui
from bl_ui import space_axismeld_workspaces as workspaces
from axismeld.workflows.workspaces import preset

C = bpy.context
STAGE = os.environ['AXISMELD_TOOLBOX_STEP']
PROFILE = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ROOT = PROFILE.parent
assert not bpy.app.background and __debug__
assert Path(bpy.utils.user_resource('CONFIG')).resolve() == PROFILE / 'user/config'
C.preferences.use_preferences_save = False


def settle(n=12):
    for _ in range(n):
        yield


def views(window):
    return sorted((a for a in window.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)


def region(area, kind):
    return next(r for r in area.regions if r.type == kind)


def apply(window, layout, name):
    with C.temp_override(window=window):
        assert bpy.ops.workspace.axismeld_layout('EXEC_DEFAULT', False, name=name,
                                                layout=json.dumps(layout)) == {'FINISHED'}
    yield from settle()
    assert window.workspace.name == name and ui._tagged(window.workspace)


def check(window, label, expected, *, toolbox=True):
    items = views(window)
    states = [a.spaces.active.show_region_toolbar for a in items]
    widths = [region(a, 'TOOLS').width for a in items]
    print('TOOLBOX_STATE', label, window.workspace.name, states, widths, flush=True)
    rails = [r for a in window.global_areas if a.type == 'TOPBAR'
             for r in a.regions if r.type == 'TOOLS']
    assert states == expected
    visible = [False] * len(items) if toolbox and rails else expected
    assert [w > 1 for w in widths] == visible, (widths, visible)
    if toolbox:
        if not rails and STAGE == 'save':
            # Actual earlier build creates a tools region inside the Outliner.
            outline = next(a for a in window.screen.areas if a.type == 'OUTLINER')
            assert region(outline, 'TOOLS').width > 1
        else:
            left, = rails
            assert window.axismeld_toolbox_visible and left.width > 1
            assert left.x + left.width <= min(a.x for a in window.screen.areas)
            assert all(r.width <= 1 for a in window.screen.areas if a.type == 'OUTLINER'
                       for r in a.regions if r.type == 'TOOLS')
            assert left.y < items[0].y and left.height > items[0].height
        assert all(a.spaces.active.show_region_tool_header for a in items)
    with C.temp_override(window=window):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (label + '.png'))) == {'FINISHED'}


def pair():
    plan = preset('GENERAL', 1540, 820)['main']
    view = next(a for a in plan['areas'] if a['spaces'][0]['type'] == 'VIEW_3D')
    view['spaces'][0].update(tools=True, tools_width=44, sidebar='')
    right = deepcopy(view)
    view['w'] //= 2
    right['x'] += view['w']
    right['w'] -= view['w']
    plan['areas'].append(right)
    return plan


def suite():
    yield from settle()
    window = next(w for w in C.window_manager.windows if not w.parent)
    source = ROOT / 'legacy.blend'
    print('TOOLBOX_BUILD', STAGE, bpy.app.binary_path, bpy.app.build_hash, flush=True)
    if STAGE == 'save':
        assert not bpy.data.filepath and not source.exists()
        yield from apply(window, pair(), 'LegacyTwoViews')
        # Also allow a current build to author the old double-toolbar state by hand.
        for area in views(window):
            area.spaces.active.show_region_toolbar = True
        yield from settle()
        check(window, 'saved', [True, True])
        captured = workspaces._capture_screen(C, window)
        assert [s['tools'] for a in captured['areas'] for s in a['spaces']
                if s['type'] == 'VIEW_3D'] == [True, True]
        (ROOT / 'layout.json').write_text(json.dumps(captured, indent=2), encoding='utf8')
        with C.temp_override(window=window):
            assert bpy.ops.wm.save_as_mainfile(filepath=str(source)) == {'FINISHED'}
        return

    if STAGE == 'readback':
        assert Path(bpy.data.filepath).resolve() == ROOT / 'new.blend'
        assert window.workspace.name == 'RestoredTwoViews'
        assert not any(r.type == 'TOOLS' for a in window.global_areas for r in a.regions) or (
            hasattr(ui, 'TOPBAR_PT_axismeld_toolbox') and window.axismeld_toolbox_visible)
        assert len(views(window)) == 2 and sum(a.type == 'OUTLINER' for a in window.screen.areas) == 1
        assert sum(a.type == 'TOPBAR' and any(r.type == 'HEADER' for r in a.regions)
                   for a in window.global_areas) == 1
        with C.temp_override(window=window):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / 'readback.png')) == {'FINISHED'}
        return
    assert Path(bpy.data.filepath).resolve() == source
    assert window.workspace.name == 'LegacyTwoViews'
    if STAGE == 'raw':
        # Factory diagnostics use Blender's default keymap. Read back the stored
        # flags independently, before the regular AxisMeld session is launched.
        assert bpy.app.factory_startup and C.window_manager.keyconfigs.active.name == 'Blender'
        check(window, 'raw', [True, True], toolbox=False)
        return
    assert not bpy.app.factory_startup
    with C.temp_override(window=window):
        assert ui.is_maya(C)
    check(window, 'reopened', [True, True])
    plan = json.loads((ROOT / 'layout.json').read_text(encoding='utf8'))
    yield from apply(window, plan, 'RestoredTwoViews')
    check(window, 'restored', [True, True])
    left, right = views(window)
    right.spaces.active.show_region_toolbar = False
    yield from settle()
    check(window, 'manual', [True, False])
    left.spaces.active.show_region_toolbar = False
    yield from settle()
    # Switching editors does not remove or relocate the window's tool box.
    outline = next(a for a in window.screen.areas if a.type == 'OUTLINER')
    outline.type = 'PROPERTIES'
    yield from settle()
    check(window, 'without-left', [False, False])
    with C.temp_override(window=window, area=left, region=region(left, 'WINDOW')):
        assert bpy.ops.view3d.axismeld_m3_modeling_toolbar('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle()
    assert not window.axismeld_toolbox_visible
    hidden = workspaces._capture_screen(C, window)
    assert hidden['toolbox'] is False
    assert not any(s['type'] == 'OUTLINER' and 'tools' in s for a in hidden['areas'] for s in a['spaces'])
    with C.temp_override(window=window):
        assert bpy.ops.workspace.axismeld_toolbox('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle()
    outline.type = 'OUTLINER'
    yield from settle()
    check(window, 'returned', [False, False])
    with C.temp_override(window=window):
        assert bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'new.blend'), copy=True) == {'FINISHED'}
    yield from apply(window, hidden, 'HiddenWithoutOutliner')
    assert not window.axismeld_toolbox_visible
    with C.temp_override(window=window):
        assert bpy.ops.workspace.axismeld_toolbox('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle()
    check(window, 'restored-no-outliner', [False, False])
    with C.temp_override(window=window):
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield from settle()
    prefs, area = next((w, a) for w in C.window_manager.windows for a in w.screen.areas if a.type == 'PREFERENCES')
    with C.temp_override(window=prefs, area=area):
        assert bpy.ops.wm.axismeld_interface_mode(native=True) == {'FINISHED'}
    yield from settle()
    with C.temp_override(window=prefs, area=area):
        assert bpy.ops.wm.window_close() == {'FINISHED'}
    yield from settle()
    assert not ui._tagged(window.workspace) and C.preferences.view.use_axismeld_blender_ui
    assert C.window_manager.keyconfigs.active.name == 'Blender'
    for area in views(window):
        area.spaces.active.show_region_toolbar = True
    yield from settle()
    assert views(window)
    check(window, 'compat', [True] * len(views(window)), toolbox=False)


steps = suite()


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        print('TOOLBOX_PASS', STAGE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6)
