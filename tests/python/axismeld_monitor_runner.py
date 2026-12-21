# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Windows viewport checks. Never switch the interactive desktop."""
import argparse
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

from axismeld_test_environment import isolated_environment


def run_private(command, env, log, timeout=120):
    # Python's subprocess.STARTUPINFO does not forward lpDesktop. SW_HIDE alone
    # cannot keep a GUI application from taking foreground focus on startup.
    import msvcrt
    import os
    import time

    # Optional out-of-tree record. Keep it independent of Blender's stdout.
    evidence = os.environ.get('AXISMELD_TEST_TRACE')
    trace = None
    if evidence:
        folder = Path(evidence)
        if not folder.is_absolute() or not folder.is_dir() or (folder / 'STOP').exists():
            raise RuntimeError('Invalid or stopped test trace directory')
        trace = folder / 'processes.jsonl'

    def record(stage, **fields):
        if trace is not None:
            event = dict(stage=stage, timeNs=time.time_ns(), pid=info.pid, **fields)
            try:
                with trace.open('a', encoding='utf8') as stream:
                    print(json.dumps(event), file=stream)
            except OSError as exc:
                # A diagnostic failure must not release a running child from the timeout guard.
                print('Process trace failed:', exc, file=sys.stderr)

    class Startup(C.Structure):
        _fields_ = [
            ('cb', W.DWORD), ('reserved', W.LPWSTR), ('desktop', W.LPWSTR), ('title', W.LPWSTR),
            ('x', W.DWORD), ('y', W.DWORD), ('width', W.DWORD), ('height', W.DWORD),
            ('xchars', W.DWORD), ('ychars', W.DWORD), ('fill', W.DWORD), ('flags', W.DWORD),
            ('show', W.WORD), ('count', W.WORD), ('padding', W.LPVOID),
            ('stdin', W.HANDLE), ('stdout', W.HANDLE), ('stderr', W.HANDLE)]

    class Process(C.Structure):
        _fields_ = [('process', W.HANDLE), ('thread', W.HANDLE), ('pid', W.DWORD), ('tid', W.DWORD)]

    user = C.WinDLL('user32', use_last_error=True)
    kernel = C.WinDLL('kernel32', use_last_error=True)
    user.CreateDesktopW.argtypes = (W.LPCWSTR, W.LPCWSTR, W.LPVOID, W.DWORD, W.DWORD, W.LPVOID)
    user.CreateDesktopW.restype = W.HANDLE
    user.CloseDesktop.argtypes = (W.HANDLE,)
    user.GetForegroundWindow.restype = W.HWND
    user.GetWindowThreadProcessId.argtypes = (W.HWND, C.POINTER(W.DWORD))
    kernel.CreateProcessW.argtypes = (W.LPCWSTR, W.LPWSTR, W.LPVOID, W.LPVOID, W.BOOL, W.DWORD,
                                      W.LPVOID, W.LPCWSTR, C.POINTER(Startup), C.POINTER(Process))
    kernel.WaitForSingleObject.argtypes = (W.HANDLE, W.DWORD)
    kernel.WaitForSingleObject.restype = W.DWORD
    kernel.GetExitCodeProcess.argtypes = (W.HANDLE, C.POINTER(W.DWORD))
    kernel.TerminateProcess.argtypes = (W.HANDLE, W.UINT)
    kernel.CloseHandle.argtypes = (W.HANDLE,)
    name = 'AxisMeldTest_' + uuid.uuid4().hex
    desktop = user.CreateDesktopW(name, None, None, 0, 0x000F01FF, None)
    if not desktop:
        raise C.WinError(C.get_last_error())
    info = Process()
    try:
        startup = Startup()
        startup.cb = C.sizeof(startup)
        startup.desktop = name
        startup.flags = subprocess.STARTF_USESTDHANDLES
        variables = dict(env, AXISMELD_TEST_DESKTOP=name)
        block = C.create_unicode_buffer(''.join(k + '=' + v + '\0' for k, v in sorted(
            variables.items(), key=lambda item: item[0].upper())))
        line = C.create_unicode_buffer(subprocess.list2cmdline(command))
        with open(os.devnull, 'rb') as blank, log.open('wb') as output:
            startup.stdin = msvcrt.get_osfhandle(blank.fileno())
            startup.stdout = startup.stderr = msvcrt.get_osfhandle(output.fileno())
            os.set_handle_inheritable(startup.stdin, True)
            os.set_handle_inheritable(startup.stdout, True)
            if not kernel.CreateProcessW(command[0], line, None, None, True, 0x400 | 0x08000000,
                                         block, None, C.byref(startup), C.byref(info)):
                raise C.WinError(C.get_last_error())
        record('created')
        end = time.monotonic() + timeout
        samples = active = 0
        while True:
            result = kernel.WaitForSingleObject(info.process, 10)
            if result == 0:
                break
            if result != 258:
                raise C.WinError(C.get_last_error())
            pid = W.DWORD()
            user.GetWindowThreadProcessId(user.GetForegroundWindow(), C.byref(pid))
            samples += 1
            active += int(pid.value == info.pid)
            if time.monotonic() >= end or active:
                record('foreground' if active else 'timeout', samples=samples)
                kernel.TerminateProcess(info.process, 1)
                kernel.WaitForSingleObject(info.process, 5000)
                raise RuntimeError('Unexpected foreground activation' if active else 'GUI timed out')
        code = W.DWORD()
        if not kernel.GetExitCodeProcess(info.process, C.byref(code)):
            raise C.WinError(C.get_last_error())
        record('exited', returncode=code.value, samples=samples, foreground=active)
        return {'returncode': code.value, 'samples': samples, 'foreground': active}
    finally:
        if info.thread:
            kernel.CloseHandle(info.thread)
        if info.process:
            kernel.CloseHandle(info.process)
        user.CloseDesktop(desktop)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--artifacts', required=True, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--window-only', action='store_true', help='Only test an existing native window')
    mode.add_argument('--mesh-menu', choices=('entry', 'options', 'outline', 'constraints', 'geometry', 'chinese'),
                      help='Run only the specified Ctrl+Shift+RMB scenario')
    mode.add_argument('--shift-menu', action='store_true',
                      help='Check Shift+RMB snapshot counts, targeting, selection and first-draw time')
    mode.add_argument('--viewport-check', choices=('properties', 'sidebar', 'frame', 'local-views'),
                      help='Test native editors and sidebar access, F, or Space in an isolated view')
    args = parser.parse_args()
    if sys.platform != 'win32':
        raise SystemExit('This suite needs Windows')
    binary = args.blender.resolve(strict=True)
    output = args.artifacts.resolve()
    output.mkdir(parents=True, exist_ok=True)
    script = Path(__file__).with_name('axismeld_modeling_hotbox_latency.py' if args.shift_menu else
                                     'axismeld_mesh_current_menus.py' if args.mesh_menu else
                                     'axismeld_monitor_events.py')
    marker = 'AXISMELD_MONITORS_PASS'
    geometry = ['80', '80', '1350', '860']
    log = output / 'events.log'
    with tempfile.TemporaryDirectory(prefix='geometry-', dir=output) as temp:
        env = isolated_environment(temp)
        env['AXISMELD_TEST_ARTIFACTS'] = str(output)
        env['AXISMELD_WINDOW_ONLY'] = str(int(args.window_only))
        if args.viewport_check:
            script_name, marker = {
                'properties': ('properties_sidebar', 'AXISMELD_PROPERTIES_SIDEBAR_PASS'),
                'sidebar': ('native_sidebar_events', 'AXISMELD_NATIVE_SIDEBAR_PASS'),
                'frame': ('viewport_input', 'AXISMELD_VIEWPORT_INPUT_PASS frame'),
                'local-views': ('viewport_input', 'AXISMELD_VIEWPORT_INPUT_PASS local-views'),
            }[args.viewport_check]
            script = Path(__file__).with_name('axismeld_' + script_name + '.py')
            env['AXISMELD_VIEWPORT_CHECK'] = args.viewport_check
            geometry = ['55', '50', '1600', '950']
        elif args.shift_menu:
            marker = 'AXISMELD_SHIFT_MENU_PASS'
            geometry = ['55', '50', '1600', '950']
        elif args.mesh_menu:
            env['AXISMELD_MESH_MENU_CASE'] = args.mesh_menu
            marker = 'AXISMELD_MESH_CURRENT_MENUS_PASS ' + args.mesh_menu
            geometry = ['55', '50', '1600', '950']
        cmd = [str(binary), '--factory-startup', '--disable-autoexec', '--enable-event-simulate',
               '--window-border', '--window-geometry', *geometry,
               '--python-exit-code', '1', '--python', str(script)]
        result = run_private(cmd, env, log)
    with binary.open('rb') as f:
        result['binarySha256'] = hashlib.file_digest(f, 'sha256').hexdigest()
    text = log.read_text(encoding='utf8', errors='replace')
    print(text, flush=True)
    passed = not result['returncode'] and marker in text and 'Traceback' not in text
    if args.mesh_menu:
        result['meshMenu'] = args.mesh_menu
    if args.viewport_check:
        result['viewportCheck'] = args.viewport_check
    result['passed'] = passed
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print(result)
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
