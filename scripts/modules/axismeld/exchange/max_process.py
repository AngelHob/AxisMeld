# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Start the local Max CLI on a new Windows desktop without switching desktops."""

from contextlib import ExitStack
import ctypes as C
from ctypes import wintypes as W
import subprocess
import sys
import uuid


class _StartupInfo(C.Structure):
    _fields_ = [
        ('cb', W.DWORD), ('reserved', W.LPWSTR), ('desktop', W.LPWSTR), ('title', W.LPWSTR),
        ('x', W.DWORD), ('y', W.DWORD), ('width', W.DWORD), ('height', W.DWORD),
        ('xchars', W.DWORD), ('ychars', W.DWORD), ('fill', W.DWORD), ('flags', W.DWORD),
        ('show', W.WORD), ('count', W.WORD), ('padding', W.LPVOID),
        ('stdin', W.HANDLE), ('stdout', W.HANDLE), ('stderr', W.HANDLE)]


class _ProcessInfo(C.Structure):
    _fields_ = [('process', W.HANDLE), ('thread', W.HANDLE), ('pid', W.DWORD), ('tid', W.DWORD)]


def run_private(command, directory, env, timeout):
    """subprocess.STARTUPINFO does not forward lpDesktop. SW_HIDE alone cannot prevent focus theft."""
    if sys.platform != 'win32':
        raise OSError('3ds Max requires Windows')

    user = C.WinDLL('user32', use_last_error=True)
    kernel = C.WinDLL('kernel32', use_last_error=True)
    user.CreateDesktopW.argtypes = (W.LPCWSTR, W.LPCWSTR, W.LPVOID, W.DWORD, W.DWORD, W.LPVOID)
    user.CreateDesktopW.restype = W.HANDLE
    user.CloseDesktop.argtypes = (W.HANDLE,)
    kernel.CreateProcessW.argtypes = (W.LPCWSTR, W.LPWSTR, W.LPVOID, W.LPVOID, W.BOOL, W.DWORD,
                                      W.LPVOID, W.LPCWSTR, C.POINTER(_StartupInfo), C.POINTER(_ProcessInfo))
    kernel.WaitForSingleObject.argtypes = (W.HANDLE, W.DWORD)
    kernel.WaitForSingleObject.restype = W.DWORD
    kernel.GetExitCodeProcess.argtypes = (W.HANDLE, C.POINTER(W.DWORD))
    kernel.TerminateProcess.argtypes = (W.HANDLE, W.UINT)
    kernel.CloseHandle.argtypes = (W.HANDLE,)

    name = 'AxisMeldMax_' + uuid.uuid4().hex
    startup = _StartupInfo(cb=C.sizeof(_StartupInfo), desktop=name, flags=subprocess.STARTF_USESHOWWINDOW,
                           show=subprocess.SW_HIDE)
    info = _ProcessInfo()
    block = C.create_unicode_buffer(''.join(k + '=' + v + '\0' for k, v in sorted(
        env.items(), key=lambda item: item[0].upper())))
    line = C.create_unicode_buffer(subprocess.list2cmdline(command))
    flags = 0x400 | subprocess.CREATE_NO_WINDOW  # CREATE_UNICODE_ENVIRONMENT
    with ExitStack() as cleanup:
        desktop = user.CreateDesktopW(name, None, None, 0, 0x0002, None)  # DESKTOP_CREATEWINDOW
        if not desktop:
            raise C.WinError(C.get_last_error())
        cleanup.callback(user.CloseDesktop, desktop)
        # No inherited handles. Max writes its own log via -log.
        if not kernel.CreateProcessW(command[0], line, None, None, False, flags, block,
                                     str(directory), C.byref(startup), C.byref(info)):
            raise C.WinError(C.get_last_error())
        cleanup.callback(kernel.CloseHandle, info.process)
        cleanup.callback(kernel.CloseHandle, info.thread)
        try:
            wait = kernel.WaitForSingleObject(info.process, int(timeout * 1000))
            if wait == 258:  # WAIT_TIMEOUT
                raise subprocess.TimeoutExpired(command, timeout)
            if wait != 0:
                raise C.WinError(C.get_last_error())
            code = W.DWORD()
            if not kernel.GetExitCodeProcess(info.process, C.byref(code)):
                raise C.WinError(C.get_last_error())
            return code.value
        except BaseException:
            # Never look up Max by name or PID. The handle belongs only to this job.
            if kernel.WaitForSingleObject(info.process, 0) != 0:
                kernel.TerminateProcess(info.process, 1)
                kernel.WaitForSingleObject(info.process, 5000)
            raise
