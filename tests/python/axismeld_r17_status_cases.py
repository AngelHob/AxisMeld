# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private Windows R3 runner. Start from a draft already committed by the text field."""

import ctypes as c
from ctypes import wintypes as w
import os

import bpy
from bl_ui import space_axismeld_command as command


def _width(win, width):
    # Same ownership boundary as axismeld_maya_layout_events.resize_private_window.
    user = c.WinDLL('user32')
    callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    user.EnumWindows.argtypes = callback, w.LPARAM
    user.GetWindowThreadProcessId.argtypes = w.HWND, c.POINTER(w.DWORD)
    user.GetClientRect.argtypes = user.GetWindowRect.argtypes = w.HWND, c.POINTER(w.RECT)
    user.SetWindowPos.argtypes = w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT
    handles = []

    @callback
    def find(hwnd, _):
        pid, rect = w.DWORD(), w.RECT()
        user.GetWindowThreadProcessId(hwnd, c.byref(pid))
        if pid.value == os.getpid() and user.GetClientRect(hwnd, c.byref(rect)):
            if (rect.right, rect.bottom) == (win.width, win.height):
                handles.append(hwnd)
        return True

    assert user.EnumWindows(find, 0)
    hwnd, = handles
    frame = w.RECT()
    assert user.GetWindowRect(hwnd, c.byref(frame))
    assert user.SetWindowPos(hwnd, None, 0, 0, width + frame.right - frame.left - win.width,
                             frame.bottom - frame.top, 0x0016)


def _draft(api):
    ctx, win = bpy.context, api['win']
    wait, wm = api['wait'], ctx.window_manager
    workspace, original = win.workspace, win.width
    scale = ctx.preferences.system.ui_scale
    lock, bars = 'axismeld_layout_locked', 'axismeld_hidden_bars'
    saved = {key: workspace.get(key) for key in (lock, bars)}
    assert len(wm.windows) == 1 and original / scale > 1100 and win.screen.show_statusbar
    text = '选择 · Frame Selected'
    hidden = False
    try:
        with api['view']():
            draft = command._state(ctx)
            assert draft and draft.token and not draft.text
            old = draft.token
            wm.axismeld_command_query = text
            assert wm.axismeld_command_query == text
        _width(win, round(920 * scale))
        yield from wait(12)
        with api['view']():
            assert win.width / scale < 1100 and not wm.axismeld_command_query
            draft = command._state(ctx)
            assert draft and not draft.token and draft.text == text
            assert bpy.ops.wm.axismeld_status_query(token=old) == {'CANCELLED'}
        _width(win, original)
        yield from wait(12)
        with api['view']():
            assert win.width == original and wm.axismeld_command_query == text
            fresh = command._state(ctx).token
            assert fresh and fresh != old
            assert bpy.ops.wm.axismeld_status_query(token=old, discard=True) == {'CANCELLED'}
            assert wm.axismeld_command_query == text
            workspace[lock] = 0
            assert bpy.ops.screen.axismeld_bar(element='COMMAND') == {'FINISHED'}
            hidden = True
        yield from wait(8)
        with api['view']():
            from bl_ui import space_axismeld_layout as shell
            now = command._state(ctx)
            api['log']('R17_AFTER_HIDE', win.width, shell._hidden_bars(ctx), shell._BAR_BITS['COMMAND'],
                       win.screen.show_statusbar, now and (now.token, len(now.text)))
            api['grab']('command-hidden')
            assert now is None
            assert bpy.ops.screen.axismeld_bar(element='COMMAND') == {'FINISHED'}
            hidden = False
        yield from wait(8)
        with api['view']():
            reopened = command._state(ctx).token
            assert reopened and reopened != fresh and not wm.axismeld_command_query
            wm.axismeld_command_query = text
            assert bpy.ops.wm.axismeld_status_query(token=reopened, discard=True) == {'FINISHED'}
            assert not wm.axismeld_command_query
            api['log']('R17_STATUS_DRAFT', original, scale)
    finally:
        with api['view']():
            if hidden:
                bpy.ops.screen.axismeld_bar(element='COMMAND')
            for key, value in saved.items():
                if value is not None:
                    workspace[key] = value
                elif key in workspace:
                    del workspace[key]
            if win.width != original:
                _width(win, original)
    yield from wait(5)


def cases():
    return [('status_draft', _draft)]
