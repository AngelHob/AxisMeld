# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private Windows desktop test. The regular event simulator suppresses double-click detection."""

import ctypes as ct
from ctypes import wintypes as wt
import os

import bpy
from bl_ui import space_axismeld_layer_edit as edit


def _window_client(win):
    """Return a post function scoped to the current private test window."""
    if not __debug__ or not os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_'):
        raise RuntimeError('Use the private outliner test launcher')
    user = ct.WinDLL('user32', use_last_error=True)
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    thread = kernel.GetCurrentThreadId()
    owner = user.GetWindowThreadProcessId
    owner.argtypes = (wt.HWND, ct.POINTER(wt.DWORD))
    owner.restype = wt.DWORD
    visible = user.IsWindowVisible
    visible.argtypes = (wt.HWND,)
    rect = user.GetClientRect
    rect.argtypes = (wt.HWND, ct.POINTER(wt.RECT))
    post = user.PostMessageW
    post.argtypes = (wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
    visit = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    windows = user.EnumThreadWindows
    windows.argtypes = (wt.DWORD, visit, wt.LPARAM)
    found = []

    def owned(handle):
        pid = wt.DWORD()
        return owner(handle, ct.byref(pid)) == thread and pid.value == os.getpid()

    @visit
    def collect(handle, _data):
        bounds = wt.RECT()
        if owned(handle) and visible(handle) and rect(handle, ct.byref(bounds)):
            if (bounds.right, bounds.bottom) == (win.width, win.height):
                found.append(handle)
        return True

    assert windows(thread, collect, 0)
    handle, = found

    def send(message, x, y, flags=0):
        assert 0 < x < win.width and 0 < y < win.height and owned(handle)
        if not post(handle, message, flags, x | (y << 16)):
            raise ct.WinError(ct.get_last_error())

    return send


def double_click(context, root):
    yield from range(18)
    win, = context.window_manager.windows
    assert win.workspace.get('axismeld_maya_layout') and not bpy.data.filepath
    props, = (area for area in win.screen.areas if area.type == 'PROPERTIES')
    body, = (region for region in props.regions if region.type == 'WINDOW')
    assert props.spaces.active.context == 'AXISMELD_CHANNEL'
    collection, = win.scene.collection.children
    name, tag = collection.name, collection.color_tag
    send = _window_client(win)
    scale = context.preferences.system.ui_scale
    x = body.x + round(body.width * .54)
    y = win.height - 1 - (body.y + round(body.height * .26 - 83 * scale))
    seen = []
    operator = edit.OUTLINER_OT_axismeld_layer_properties
    draw = operator.draw

    def observe(self, ctx):
        if self.rename_only:
            seen.append(self.collection_name)
        return draw(self, ctx)

    move, down, up = 0x0200, 0x0201, 0x0202  # WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP
    operator.draw = observe
    try:
        send(move, x, y)
        yield from range(6)
        for _ in range(2):
            # A private desktop can post a leave between frames. Supply the
            # client position immediately before each down event.
            send(move, x, y)
            send(down, x, y, 1)  # MK_LBUTTON
            send(up, x, y)
            yield
        yield from range(12)
        with context.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(root / 'rename.png')) == {'FINISHED'}
        assert seen and set(seen) == {name}, seen
        assert (collection.name, collection.color_tag) == (name, tag)
        print('OUTLINER_CASE native double-click opened rename', name, flush=True)
    finally:
        operator.draw = draw
