# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""First displayed workspace, legacy profiles and the opt-in Blender interface."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import traceback


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--click', action='store_true', help='Exercise real preference buttons at 100%% UI scale')
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    exe = args.blender.resolve(strict=True)
    startup = None
    if sys.platform == 'win32':
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
    for name in ('legacy', 'clean', 'compat', 'return', 'migrate', 'open'):
        profile = root / ('old' if name in {'legacy', 'migrate'} else 'new')
        profile.mkdir(exist_ok=True)
        env = isolated_environment(profile)
        env['AXISMELD_UI_STEP'] = name
        flags = ['--factory-startup'] if name == 'legacy' else []
        if args.click and name in {'clean', 'compat'}:
            flags.append('--enable-event-simulate')
            env['AXISMELD_CLICK_PREFS'] = '1'
        if name == 'open':
            flags.append(str(root / 'legacy.blend'))
        result = subprocess.run([str(exe), '--disable-autoexec', '--offline-mode',
                                 '--window-geometry', '30', '30', '1440', '900', *flags,
                                 '--python-exit-code', '1', '--python', str(Path(__file__).resolve())],
                                env=env, cwd=root, startupinfo=startup, capture_output=True, timeout=150)
        log = result.stdout + result.stderr
        (root / (name + '.log')).write_bytes(log)
        if (result.returncode or b'Traceback' in log or b'ERROR runtime property' in log or
                ('UI_PASS ' + name).encode() not in log):
            sys.stdout.buffer.write(log[-2800:])
            raise SystemExit('Failed: ' + name)
        print('PASS', name, flush=True)
        if name == 'legacy':
            original = {p: digest(p) for p in (root / 'legacy.blend', profile / 'user/config/startup.blend',
                                              profile / 'user/config/userpref.blend')}
    assert all(digest(path) == expected for path, expected in original.items())
    print('AXISMELD_INTERFACE_STARTUP_PASS', flush=True)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from bl_ui import space_axismeld_layout as layout
from bl_ui import space_axismeld_view as view
from axismeld.commands import PRESET_NAME

C = bpy.context
STEP = os.environ['AXISMELD_UI_STEP']
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).parent
CONFIG = Path(os.environ['BLENDER_USER_CONFIG'])
assert Path(bpy.utils.user_resource('CONFIG')).resolve() == (CONFIG / 'blender' if STEP == 'compat' else CONFIG)
assert not bpy.app.background
C.preferences.use_preferences_save = False
draws = []


def record(_self, context):
    if not context.window.parent:
        draws.append((context.workspace.name, layout.is_maya(context)))


bpy.types.TOPBAR_HT_upper_bar.append(record)


def settle(n=12):
    for _ in range(n):
        yield


def main_window():
    return next(w for w in C.window_manager.windows if not w.parent)


def snap(name, window):
    with C.temp_override(window=window):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (name + '.png'))) == {'FINISHED'}


def check(native, *, first=False):
    win = main_window()
    if first:
        assert draws and all(is_maya != native for _, is_maya in draws), draws[:8]
    assert C.preferences.view.use_axismeld_blender_ui == native
    assert C.window_manager.keyconfigs.active.name == ('Blender' if native else PRESET_NAME)
    assert layout._tagged(win.workspace) != native
    assert bpy.data.workspaces.get('Layout')
    if not native:
        assert sum(layout._tagged(ws) for ws in bpy.data.workspaces) == 1
        area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        with C.temp_override(window=win, area=area):
            assert view.compact(C) and layout.is_maya(C)
            assert area.spaces.active.show_region_header and area.spaces.active.show_region_tool_header
            assert not bpy.ops.wm.axismeld_interface_mode.poll()
    print('DISPLAY', STEP, win.workspace.name, C.window_manager.keyconfigs.active.name, draws[:2], flush=True)


def switch(native):
    main = main_window()
    before = sorted((o.name, tuple(o.location)) for o in bpy.data.objects)
    with C.temp_override(window=main):
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield from settle()
    prefs, area = next((w, a) for w in C.window_manager.windows for a in w.screen.areas if a.type == 'PREFERENCES')
    snap('preferences-' + STEP, prefs)
    if os.environ.get('AXISMELD_CLICK_PREFS') == '1':
        # Two equal-width buttons at the top of Interface > Display.
        x, y = round(prefs.width * (.73 if native else .46)), prefs.height - 45
        for event, value in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')):
            prefs.event_simulate(type=event, value=value, x=x, y=y)
            yield from settle(3)
    else:
        with C.temp_override(window=prefs, area=area):
            assert bpy.ops.wm.axismeld_interface_mode(native=native) == {'FINISHED'}
    from axismeld import interface_switch
    for _ in range(240):
        yield
        if not interface_switch._request and C.preferences.view.use_axismeld_blender_ui == native:
            break
    assert not interface_switch.last_error
    assert Path(bpy.utils.user_resource('CONFIG')).resolve() == (CONFIG / 'blender' if native else CONFIG)
    assert (CONFIG / '.axismeld-profile').read_bytes() == (b'B' if native else b'A')
    if native:
        C.preferences.view.language = 'zh_HANS'
        C.preferences.view.use_translate_interface = True
        C.preferences.view.show_splash = False
    yield from settle()
    check(native)
    assert sorted((o.name, tuple(o.location)) for o in bpy.data.objects) == before
    with C.temp_override(window=prefs, area=area):
        assert bpy.ops.wm.save_userpref() == {'FINISHED'}
        assert bpy.ops.wm.window_close() == {'FINISHED'}
    yield from settle()
    snap('switched-' + STEP, main)


def suite():
    yield from settle(8)
    win = main_window()
    if STEP == 'legacy':
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from axismeld_scene_fixture import ensure_factory_objects
        ensure_factory_objects()
        assert not C.preferences.view.use_axismeld_blender_ui and not layout._tagged(win.workspace)
        C.preferences.view.show_splash = False
        C.preferences.view.language = 'zh_HANS'
        C.preferences.view.use_translate_interface = True
        C.preferences.filepaths.save_version = 3
        assert bpy.ops.wm.save_userpref() == {'FINISHED'}
        C.active_object.name = 'Original'
        C.active_object.location.x = 17
        assert bpy.ops.wm.save_homefile('EXEC_DEFAULT') == {'FINISHED'}
        assert bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'legacy.blend'), check_existing=False) == {'FINISHED'}
        return
    check(STEP == 'compat', first=True)
    snap('startup-' + STEP, win)
    if STEP == 'clean':
        assert not C.scene.objects and not C.scene.collection.children
        assert not (CONFIG / 'startup.blend').exists() and not (CONFIG / 'userpref.blend').exists()
        win.workspace = bpy.data.workspaces['Layout']
        yield from settle()
        check(False)
        # Keymap changes alone are not permission to replace the workspace.
        assert layout._set_keymap(C, 'Blender')
        yield from settle()
        with C.temp_override(window=win):
            assert layout.is_maya(C)
        assert layout._set_keymap(C, PRESET_NAME)
        C.preferences.view.language = 'zh_HANS'
        C.preferences.view.use_translate_interface = True
        C.preferences.view.show_splash = False
        yield from settle()
        yield from switch(True)
    elif STEP == 'compat':
        assert {item.type for item in C.scene.objects} == {'MESH', 'LIGHT', 'CAMERA'}
        assert C.preferences.view.language == 'zh_HANS'
        draws.clear()
        assert bpy.ops.wm.open_mainfile(filepath=str(ROOT / 'legacy.blend')) == {'FINISHED'}
        yield from settle()
        check(True, first=True)
        yield from switch(False)
        assert bpy.data.objects['Original'].location.x == 17
    elif STEP == 'return':
        for _ in range(2):
            draws.clear()
            assert bpy.ops.wm.read_homefile('EXEC_DEFAULT') == {'FINISHED'}
            yield from settle()
            check(False, first=True)
    elif STEP in {'migrate', 'open'}:
        assert bpy.data.objects['Original'].location.x == 17
        assert C.preferences.view.language == 'zh_HANS'
        if STEP == 'migrate':
            assert C.preferences.filepaths.save_version == 3
        else:
            assert Path(bpy.data.filepath).resolve() == ROOT / 'legacy.blend'


steps = suite()


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        print('UI_PASS', STEP, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6, persistent=True)
