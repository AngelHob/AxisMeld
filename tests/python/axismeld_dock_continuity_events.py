# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check folded dock groups and neighboring editors in a disposable UI session."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import traceback


def main():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    width, height = os.environ.get('AXISMELD_TEST_WINDOW_SIZE', '1920x1017').split('x')
    startup = None
    if os.name == 'nt':
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
    result = subprocess.run(
        [str(args.blender.resolve()), '--offline-mode', '--disable-autoexec', '--factory-startup',
         '--window-border', '--window-geometry', '20', '20', width, height,
         '--enable-event-simulate', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())],
        env=isolated_environment(root), startupinfo=startup, capture_output=True, timeout=180)
    log = result.stdout + result.stderr
    (root / 'run.log').write_bytes(log)
    sys.stdout.buffer.write(log)
    if result.returncode or b'AXISMELD_DOCK_CONTINUITY_PASS' not in log or b'Traceback' in log:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    main()
    raise SystemExit(0)


import bpy

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
C = bpy.context
assert not bpy.app.background and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)


def settle(count=5):
    for _ in range(count):
        yield


def dock(area, action, index=0, allowed=True):
    with C.temp_override(window=C.window, area=area):
        result = bpy.ops.screen.axismeld_dock(action=action, index=index)
    assert result == ({'FINISHED'} if allowed else {'CANCELLED'}), (action, index, result)
    yield from settle()


def click(area, side='TOP', offset=38):
    scale = C.preferences.system.ui_scale
    x, y = (offset, 9) if side == 'TOP' else (9, offset)
    point = dict(x=area.x + round(x * scale), y=area.y + area.height - round(y * scale))
    for button, value in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')):
        C.window.event_simulate(type=button, value=value, **point)
        yield from settle(3)
        if value == 'PRESS':
            assert any(op.bl_idname == 'SCREEN_OT_axismeld_dock' for op in C.window.modal_operators)
    yield from settle()


def editor(kind):
    area, = (a for a in C.window.screen.areas if a.type == kind)
    return area


def bounds(area):
    return area.x, area.y, area.width, area.height


def layout():
    return [(a.type, bounds(a)) for a in C.window.screen.areas]


def report(label):
    print('DOCK', label, layout(), flush=True)


def save(name):
    path = ROOT / name
    assert not path.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), relative_remap=False) == {'FINISHED'}


def reopen(name):
    assert bpy.ops.wm.open_mainfile(filepath=str(ROOT / name), load_ui=True, use_scripts=False) == {'FINISHED'}
    yield from settle(14)


def default_side(out, view, timeline):
    original = layout()
    height, width, time = view.height, view.width, bounds(timeline)
    yield from click(out)
    report('fold left column')
    assert bounds(timeline) == time and view.height == height and view.width > width
    yield from click(out, 'LEFT')
    assert layout() == original, layout()
    # The full-width timeline must keep its own top edge.
    yield from click(timeline)
    assert timeline.height < time[3] and view.width == width and view.height > height, layout()
    yield from click(timeline)
    assert layout() == original, layout()


def locked_group(out, view, timeline):
    original = layout()
    yield from dock(out, 'DUPLICATE')
    out.spaces.active.display_mode = 'SCENES'
    yield from dock(out, 'SELECT', 1)
    initial_mode = out.spaces.active.display_mode
    assert initial_mode != 'SCENES'
    yield from click(out)
    save('group.blend')
    yield from reopen('group.blend')
    out = editor('OUTLINER')
    assert out.width < 80 * C.preferences.system.ui_scale, layout()
    folded = layout()
    with C.temp_override(window=C.window, area=out):
        assert bpy.ops.workspace.axismeld_layout_lock() == {'FINISHED'}
    yield from settle()
    yield from dock(out, 'TOGGLE', allowed=False)
    yield from click(out, 'LEFT', 115)
    assert out.spaces.active.display_mode == 'SCENES' and layout() == folded
    with C.temp_override(window=C.window, area=out):
        assert bpy.ops.workspace.axismeld_layout_lock() == {'FINISHED'}
    yield from settle()
    yield from click(out, 'LEFT')
    assert out.spaces.active.display_mode == initial_mode and layout() == original, layout()
    # The original top strip was restored, so clicking its second tab works.
    yield from click(out, 'TOP', 115)
    assert out.spaces.active.display_mode == 'SCENES' and layout() == original


def renumber(out, view, timeline):
    width = out.width
    yield from dock(out, 'ALIGN_LEFT')
    yield from dock(out, 'TOGGLE')
    with C.temp_override(window=C.window, area=timeline):
        assert bpy.ops.screen.area_close() == {'FINISHED'}
    yield from settle(10)
    save('renumbered.blend')
    yield from reopen('renumbered.blend')
    out = editor('OUTLINER')
    yield from dock(out, 'TOGGLE')
    report('restore after native close')
    assert out.width == width, (out.width, width)


def two_columns(out, view, timeline):
    with C.temp_override(window=C.window, area=view):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.6) == {'FINISHED'}
    yield from settle(10)
    view, right = sorted((a for a in C.window.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)
    right.spaces.active.lens = 77
    widths = out.width, view.width, right.width
    yield from dock(out, 'ALIGN_LEFT')
    yield from dock(right, 'ALIGN_RIGHT')
    yield from dock(out, 'TOGGLE')
    yield from dock(right, 'TOGGLE')
    assert out.width < widths[0] and right.width < widths[2]
    yield from dock(timeline, 'CLOSE')
    assert len(C.window.screen.areas) == 3, layout()
    yield from dock(right, 'TOGGLE')
    yield from dock(out, 'TOGGLE')
    report('restore both columns')
    assert (out.width, view.width, right.width) == widths, widths
    assert right.spaces.active.lens == 77 and view.spaces.active.lens == 35


def sole_group(out, view, timeline):
    yield from dock(timeline, 'CLOSE')
    yield from dock(out, 'ALIGN_LEFT')
    yield from dock(out, 'TOGGLE')
    yield from dock(view, 'CLOSE')
    report('last group')
    assert len(C.window.screen.areas) == 1
    yield from dock(out, 'DUPLICATE')
    assert len(out.spaces) == 2
    yield from dock(out, 'CLOSE')
    yield from dock(out, 'CLOSE', allowed=False)
    assert len(out.spaces) == 1


def resize_private_window(win, width, height):
    # Only this isolated process's sole main window, before creating any children.
    import ctypes as c
    from ctypes import wintypes as w

    api = c.WinDLL('user32', use_last_error=True)
    callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    api.EnumWindows.argtypes = (callback, w.LPARAM)
    api.GetWindowThreadProcessId.argtypes = (w.HWND, c.POINTER(w.DWORD))
    api.GetClientRect.argtypes = (w.HWND, c.POINTER(w.RECT))
    api.GetWindowRect.argtypes = (w.HWND, c.POINTER(w.RECT))
    api.SetWindowPos.argtypes = (w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT)
    handles = []

    @callback
    def find(hwnd, _):
        pid, rect = w.DWORD(), w.RECT()
        api.GetWindowThreadProcessId(hwnd, c.byref(pid))
        if pid.value == os.getpid() and api.GetClientRect(hwnd, c.byref(rect)):
            if (rect.right, rect.bottom) == (win.width, win.height):
                handles.append(hwnd)
        return True

    assert api.EnumWindows(find, 0)
    hwnd, = handles
    frame = w.RECT()
    assert api.GetWindowRect(hwnd, c.byref(frame))
    outer_width = width + frame.right - frame.left - win.width
    outer_height = height + frame.bottom - frame.top - win.height
    # Preserve focus, position and z-order.
    assert api.SetWindowPos(hwnd, None, 0, 0, outer_width, outer_height, 0x0002 | 0x0004 | 0x0010)
    yield from settle(10)
    assert (win.width, win.height) == (width, height), (win.width, win.height, width, height)


def resize_folded(out, view, timeline):
    yield from dock(out, 'ALIGN_LEFT')
    yield from resize_private_window(C.window, 980, 670)
    C.preferences.view.ui_scale = 1.5
    yield from settle(14)
    # The native layout scaled the expanded editor before it was folded.
    # Measure the shared boundary, including the native border, at this point.
    report('before folding small window')
    width = view.x - out.x
    yield from dock(out, 'TOGGLE')
    yield from resize_private_window(C.window, 1920, 1017)
    C.preferences.view.ui_scale = 1.0
    yield from settle(14)
    report('enlarged window')
    # When the old strip grew, it exposed part of the live toolbar. A click
    # there would silently change the active tool even though the dock was closed.
    with C.temp_override(window=C.window):
        path = ROOT / 'resized-strip.png'
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    regions = [(region.type, region.width) for region in out.regions]
    assert all(size <= 1 for _, size in regions), regions
    yield from click(out, 'LEFT')
    report('after reopening large window')
    assert view.x - out.x == width and out.x + out.width <= view.x, layout()
    assert any(r.type == 'TOOLS' and r.width > 1 for r in out.regions)


def suite():
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = False
    C.preferences.view.show_tooltips = False
    C.preferences.view.language = 'en_US'
    cfg = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
               if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(cfg))
    yield from settle(10)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from settle(16)
    editor('VIEW_3D').spaces.active.lens = 35
    save('initial.blend')
    failures = []
    cases = [default_side, locked_group, renumber, two_columns, sole_group]
    if os.name == 'nt':
        cases.append(resize_folded)
    for case in cases:
        yield from reopen('initial.blend')
        report(case.__name__)
        try:
            yield from case(editor('OUTLINER'), editor('VIEW_3D'), editor('DOPESHEET_EDITOR'))
        except AssertionError:
            traceback.print_exc()
            failures.append(case.__name__)
    assert not failures, failures
    print('AXISMELD_DOCK_CONTINUITY_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.7, persistent=True)
