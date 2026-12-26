# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read the private test window only. No desktop switch, cursor warp, input injection or clipboard."""
import ctypes as ct
from ctypes import wintypes as wt
from contextlib import contextmanager
import hashlib
import os
import struct


def _proc(lib, name, result, *args):
    func = getattr(lib, name)
    func.restype = result
    func.argtypes = args
    return func


user = ct.WinDLL('user32', use_last_error=True)
gdi = ct.WinDLL('gdi32', use_last_error=True)
kernel = ct.WinDLL('kernel32', use_last_error=True)
HANDLE = wt.HANDLE
thread_id = _proc(kernel, 'GetCurrentThreadId', wt.DWORD)
owner = _proc(user, 'GetWindowThreadProcessId', wt.DWORD, HANDLE, ct.POINTER(wt.DWORD))
client = _proc(user, 'GetClientRect', wt.BOOL, HANDLE, ct.POINTER(wt.RECT))
visible = _proc(user, 'IsWindowVisible', wt.BOOL, HANDLE)
send = _proc(user, 'SendMessageW', ct.c_ssize_t, HANDLE, wt.UINT, wt.WPARAM, wt.LPARAM)
get_cursor = _proc(user, 'GetCursor', HANDLE)
get_dc = _proc(user, 'GetDC', HANDLE, HANDLE)
release_dc = _proc(user, 'ReleaseDC', ct.c_int, HANDLE, HANDLE)
draw_cursor = _proc(user, 'DrawIconEx', wt.BOOL, HANDLE, ct.c_int, ct.c_int, HANDLE,
                    ct.c_int, ct.c_int, wt.UINT, HANDLE, wt.UINT)
print_window = _proc(user, 'PrintWindow', wt.BOOL, HANDLE, HANDLE, wt.UINT)
new_dc = _proc(gdi, 'CreateCompatibleDC', HANDLE, HANDLE)
close_dc = _proc(gdi, 'DeleteDC', wt.BOOL, HANDLE)
new_dib = _proc(gdi, 'CreateDIBSection', HANDLE, HANDLE, ct.c_void_p, wt.UINT, ct.POINTER(ct.c_void_p),
                HANDLE, wt.DWORD)
select = _proc(gdi, 'SelectObject', HANDLE, HANDLE, HANDLE)
delete = _proc(gdi, 'DeleteObject', wt.BOOL, HANDLE)
flush = _proc(gdi, 'GdiFlush', wt.BOOL)


def _owned(hwnd):
    pid = wt.DWORD()
    return owner(hwnd, ct.byref(pid)) == thread_id() and pid.value == os.getpid()


def private_client():
    name = os.environ['AXISMELD_TEST_DESKTOP']
    desktop = _proc(user, 'GetThreadDesktop', HANDLE, wt.DWORD)(thread_id())
    query = _proc(user, 'GetUserObjectInformationW', wt.BOOL, HANDLE, ct.c_int, ct.c_void_p, wt.DWORD,
                  ct.POINTER(wt.DWORD))
    buf, used = ct.create_unicode_buffer(128), wt.DWORD()
    if not (name.startswith('AxisMeldTest_') and query(desktop, 2, buf, ct.sizeof(buf), ct.byref(used))
            and buf.value == name):
        raise RuntimeError('A separate, named test desktop is required')
    visit = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    windows = _proc(user, 'EnumThreadWindows', wt.BOOL, wt.DWORD, visit, wt.LPARAM)
    found = []

    @visit
    def collect(hwnd, _):
        bounds = wt.RECT()
        if _owned(hwnd) and visible(hwnd) and client(hwnd, ct.byref(bounds)):
            found.append((bounds.right * bounds.bottom, hwnd, bounds.right, bounds.bottom))
        return True

    if not windows(thread_id(), collect, 0) or not found:
        raise RuntimeError('No private client')
    return max(found)[1:]


@contextmanager
def bitmap(hwnd, width, height):
    if not _owned(hwnd) or not 0 < width <= 8192 or not 0 < height <= 8192:
        raise ValueError('Invalid private bitmap')
    src = get_dc(hwnd)
    dc = new_dc(src) if src else None
    raw = ct.c_void_p()
    header = struct.pack('<IiiHHIIiiII', 40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
    dib = new_dib(src, header, 0, ct.byref(raw), None, 0) if dc else None
    old = select(dc, dib) if dib else None
    try:
        if not old or not raw.value:
            raise ct.WinError(ct.get_last_error())
        yield dc, raw, width * height * 4
    finally:
        if old:
            select(dc, old)
        if dib:
            delete(dib)
        if dc:
            close_dc(dc)
        if src:
            release_dc(hwnd, src)


def cursor_pixels(hwnd):
    if not _owned(hwnd):
        raise RuntimeError('Not the test client')
    # Deliver the same WM_SETCURSOR that Windows sends on client movement.
    # GHOST resolves both custom and OEM cursors before User32 exposes the handle.
    send(hwnd, 0x0020, hwnd, (0x0200 << 16) | 1)
    handle = get_cursor()
    if not handle:
        raise RuntimeError('No Win32 cursor')
    digest = hashlib.sha256()
    with bitmap(hwnd, 48, 48) as (dc, raw, size):
        for tone in (0, 255):
            ct.memset(raw, tone, size)
            if not draw_cursor(dc, 0, 0, handle, 48, 48, 0, None, 3) or not flush():
                raise ct.WinError(ct.get_last_error())
            pixels = ct.string_at(raw, size)
            digest.update(pixels)
    return digest.hexdigest()


def capture_client(hwnd, width, height, path, *, whole=False):
    # Compare forced composition with a normal full PrintWindow call. Crop the
    # latter to the same client rect. The HDC only receives this process's HWND.
    left = top = 0
    full_width, full_height = width, height
    if whole:
        if not _owned(hwnd):
            raise RuntimeError('Not the test window')
        bounds, origin = wt.RECT(), wt.POINT()
        rect = _proc(user, 'GetWindowRect', wt.BOOL, HANDLE, ct.POINTER(wt.RECT))
        screen = _proc(user, 'ClientToScreen', wt.BOOL, HANDLE, ct.POINTER(wt.POINT))
        if not rect(hwnd, ct.byref(bounds)) or not screen(hwnd, ct.byref(origin)):
            raise ct.WinError(ct.get_last_error())
        full_width, full_height = bounds.right - bounds.left, bounds.bottom - bounds.top
        left, top = origin.x - bounds.left, origin.y - bounds.top
        assert 0 <= left <= full_width-width and 0 <= top <= full_height-height
    with bitmap(hwnd, full_width, full_height) as (dc, raw, size):
        # PW_CLIENTONLY | PW_RENDERFULLCONTENT for the client, zero for the full window.
        if not print_window(hwnd, dc, 0 if whole else 3) or not flush():
            raise ct.WinError(ct.get_last_error())
        if whole:
            data = b''.join(ct.string_at(raw.value+4*(y*full_width+left), width*4)
                            for y in range(top, top+height))
        else:
            data = ct.string_at(raw, size)
    path.write_bytes(struct.pack('<2sIHHIIiiHHIIiiII', b'BM', 54+len(data), 0, 0, 54, 40,
                                 width, -height, 1, 32, 0, len(data), 0, 0, 0, 0) + data)
    return len(set(data[::64]))
