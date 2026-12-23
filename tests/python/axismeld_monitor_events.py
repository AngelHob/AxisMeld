# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe native Windows monitor geometry from a private Blender desktop."""
import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import sys
import traceback

import bpy


class MonitorInfo(C.Structure):
    _fields_ = [('cb', W.DWORD), ('screen', W.RECT), ('work', W.RECT), ('flags', W.DWORD)]


user = C.WinDLL('user32', use_last_error=True)
kernel = C.WinDLL('kernel32', use_last_error=True)
tid = kernel.GetCurrentThreadId()
user.GetThreadDesktop.restype = W.HANDLE
user.GetUserObjectInformationW.argtypes = (W.HANDLE, W.INT, W.LPVOID, W.DWORD, W.LPVOID)
user.GetWindow.argtypes = (W.HWND, W.UINT)
user.GetWindow.restype = user.GetActiveWindow.restype = W.HWND
user.GetWindowThreadProcessId.argtypes = (W.HWND, C.POINTER(W.DWORD))
user.GetClassNameW.argtypes = (W.HWND, W.LPWSTR, W.INT)
user.IsWindowVisible.argtypes = (W.HWND,)
user.GetWindowRect.argtypes = user.GetClientRect.argtypes = (W.HWND, C.POINTER(W.RECT))
user.ClientToScreen.argtypes = (W.HWND, C.POINTER(W.POINT))
user.SetWindowPos.argtypes = (W.HWND, W.HWND, W.INT, W.INT, W.INT, W.INT, W.UINT)
user.SendMessageW.argtypes = (W.HWND, W.UINT, W.WPARAM, W.LPARAM)
user.SendMessageW.restype = W.LPARAM
user.GetMonitorInfoW.argtypes = (W.HANDLE, C.POINTER(MonitorInfo))
name = C.create_unicode_buffer(128)
assert user.GetUserObjectInformationW(user.GetThreadDesktop(tid), 2, name, C.sizeof(name), None)
assert name.value == os.environ['AXISMELD_TEST_DESKTOP'], 'Not on the disposable desktop'
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(root)
assert not bpy.app.background and not bpy.data.filepath
output = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
report = {'privateDesktop': True, 'physicalHotplug': False, 'checks': []}


def rect(value):
    return value.left, value.top, value.right, value.bottom


def work_areas():
    screens = []

    @C.WINFUNCTYPE(W.BOOL, W.HANDLE, W.HDC, C.POINTER(W.RECT), W.LPARAM)
    def visit(handle, _dc, _bounds, _data):
        info = MonitorInfo()
        info.cb = C.sizeof(info)
        if not user.GetMonitorInfoW(handle, C.byref(info)):
            return False
        screens.append((bool(info.flags & 1), rect(info.work)))
        return True

    assert user.EnumDisplayMonitors(None, None, visit, 0)
    return [r for _, r in sorted(screens, reverse=True)]


def owned(hwnd):
    pid = W.DWORD()
    return hwnd and user.GetWindowThreadProcessId(hwnd, C.byref(pid)) == tid and pid.value == os.getpid()


def handles():
    result = []

    @C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def collect(hwnd, _data):
        label = C.create_unicode_buffer(64)
        if (owned(hwnd) and user.IsWindowVisible(hwnd) and
                user.GetClassNameW(hwnd, label, len(label)) and label.value == 'GHOST_WindowClass'):
            result.append(hwnd)
        return True

    assert user.EnumThreadWindows(tid, collect, 0)
    return result


def bounds(hwnd):
    outer = W.RECT()
    assert owned(hwnd) and user.GetWindowRect(hwnd, C.byref(outer))
    return rect(outer)


def place(hwnd, x, y, width=620, height=450):
    # Only the disposable process's owned, non-main window may be repositioned.
    assert owned(hwnd) and owned(user.GetWindow(hwnd, 4))
    assert user.SetWindowPos(hwnd, None, x, y, width, height, 0x214)


def topology_event(hwnd):
    assert owned(hwnd) and owned(user.GetWindow(hwnd, 4))
    before = user.GetActiveWindow()
    primary = user.GetSystemMetrics(0) | (user.GetSystemMetrics(1) << 16)
    user.SendMessageW(hwnd, 0x007E, 32, primary)  # WM_DISPLAYCHANGE to this HWND only.
    assert before == user.GetActiveWindow()


def match_client(window, hwnd):
    origin = W.POINT()
    client = W.RECT()
    assert owned(hwnd) and user.ClientToScreen(hwnd, C.byref(origin))
    assert user.GetClientRect(hwnd, C.byref(client))
    expected = (origin.x, user.GetSystemMetrics(79) - origin.y - client.bottom, client.right, client.bottom)
    actual = (window.x, window.y, window.width, window.height)
    assert actual == expected, (actual, expected)


def record(tag, *values):
    print(tag, *values, flush=True)
    report['checks'].append([tag, *values])


def settle(n=8):
    for _ in range(n):
        yield


def detached_targets():
    """Use the real floating editor operator and its lower-left event coordinates."""
    context = bpy.context
    main = context.window
    parent, = handles()
    screens = work_areas()
    assert len(screens) >= 2, 'Two physical displays are required for this part of the suite'
    preset = next(Path(path) / 'AxisMeld_Maya_2026.py' for path in bpy.utils.preset_paths('keyconfig')
                  if (Path(path) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from settle()
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from settle(15)
    assert main.workspace.get('axismeld_maya_layout')
    workspace = main.workspace
    before = bounds(parent)
    far_left = min(screens, key=lambda s: s[0])
    cases = [('SECONDARY', screens[1], screens[1][0] + 1, (screens[1][1] + screens[1][3]) // 2),
             ('PRIMARY', screens[0], screens[0][2] - 1, (screens[0][1] + screens[0][3]) // 2),
             ('NEGATIVE', far_left, far_left[0] - 420, far_left[1] - 170)]
    for tag, work, x, y in cases:
        view, = (a for a in main.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in view.regions if r.type == 'WINDOW')
        with context.temp_override(window=main, area=view, region=region):
            assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
        yield from settle()
        view = max((a for a in main.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)
        region = next(r for r in view.regions if r.type == 'WINDOW')
        view.spaces.active.region_3d.view_distance = 27.5
        event_x = x - main.x
        event_y = user.GetSystemMetrics(79) - y - 1 - main.y
        with context.temp_override(window=main, area=view, region=region):
            assert bpy.ops.screen.axismeld_dock(
                action='FLOAT', index=0, x=event_x, y=event_y) == {'FINISHED'}
        yield from settle(12)
        child, = (w for w in context.window_manager.windows if w != main)
        hwnd, = (h for h in handles() if h != parent)
        match_client(child, hwnd)
        l, t, r, b = bounds(hwnd)
        assert work[0] <= (l + r) // 2 < work[2] and work[1] <= (t + b) // 2 < work[3]
        assert work[1] <= t and b <= work[3] + 20, (tag, work, (l, t, r, b))
        assert child.parent == main and bounds(parent) == before and main.workspace == workspace
        assert len(child.screen.areas) == 1 and child.screen.areas[0].type == 'VIEW_3D'
        assert child.screen.areas[0].spaces.active.region_3d.view_distance == 27.5
        record('FLOAT_' + tag, [event_x, event_y], [l, t, r, b], work)
        with context.temp_override(window=child):
            assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from settle(12)
        assert len(context.window_manager.windows) == 1


def suite():
    yield from settle()
    context = bpy.context
    win = context.window
    wm = context.window_manager
    main, = handles()
    screens = work_areas()
    assert screens
    report['workAreas'] = screens
    print('WORK_AREAS', screens, flush=True)
    original = bounds(main)
    match_client(win, main)
    assert bpy.ops.wm.window_new('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle(12)
    child, = (w for w in wm.windows if w != win)
    floating, = (h for h in handles() if h != main)
    assert child.parent == win and user.GetWindow(floating, 4) == main
    for index, work in enumerate(screens):
        place(floating, work[0] + 50, work[1] + 60)
        yield from settle()
        before = bounds(floating)
        assert before[:2] == (work[0] + 50, work[1] + 60), before
        match_client(child, floating)
        topology_event(floating)
        yield from settle()
        assert bounds(floating) == before, (before, bounds(floating))
        record('VISIBLE_UNCHANGED', index, before)
    # A legitimate negative position with a usable caption must not snap back.
    work = min(screens, key=lambda s: s[0])
    place(floating, work[0] - 110, work[1] + 90)
    yield from settle()
    before = bounds(floating)
    assert before[0] < 0
    topology_event(floating)
    yield from settle()
    assert bounds(floating) == before
    match_client(child, floating)
    record('NEGATIVE_UNCHANGED', before)
    for x, y, width, height in (
            (max(r[2] for r in screens) + 500, 200, 720, 500),
            (min(r[0] for r in screens) - 1400, 100, 720, 500),
            (200, min(r[1] for r in screens) - 120, 720, 500),
            (200, max(r[3] for r in screens) + 400, 3100, 1600)):
        place(floating, x, y, width, height)
        yield from settle()
        before = bounds(floating)
        assert before[:2] == (x, y), (before, x, y)
        topology_event(floating)
        yield from settle()
        after = bounds(floating)
        record('SIMULATED_REMOVAL', before, after)
        assert any(a <= after[0] < after[2] <= c and b <= after[1] < after[3] <= d
                   for a, b, c, d in screens), (after, screens)
        match_client(child, floating)
        assert bounds(main) == original and len(wm.windows) == 2
    with context.temp_override(window=child):
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle()
    assert len(wm.windows) == 1 and original == bounds(main)
    if os.environ['AXISMELD_WINDOW_ONLY'] != '1':
        yield from detached_targets()


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        report['passed'] = True
    except BaseException:
        traceback.print_exc()
        report['passed'] = False
    (output / 'monitors.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    if not report['passed']:
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    print('AXISMELD_MONITORS_PASS', flush=True)
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1.0)
