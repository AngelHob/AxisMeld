# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise private, hidden Blender windows without OS input injection or desktop changes."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from axismeld_test_environment import isolated_environment


def windows_inventory():
    """Read monitor geometry and input class counts, never device IDs or window titles."""
    if sys.platform != 'win32':
        return {}
    user = ctypes.WinDLL('user32', use_last_error=True)
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                 ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    monitors = []

    @callback
    def monitor(handle, _dc, rect, _param):
        bounds = rect.contents
        monitors.append([bounds.left, bounds.top, bounds.right, bounds.bottom])
        return True

    if not user.EnumDisplayMonitors(None, None, monitor, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    monitors.sort(key=lambda r: (r[:2] != [0, 0], r))
    digitizer = user.GetSystemMetrics(94)  # SM_DIGITIZER
    result = {'monitors': monitors, 'digitizerReady': bool(digitizer & 0x80),
              'penReported': bool(digitizer & 0x0c), 'touchReported': bool(digitizer & 0x03),
              'maxTouches': user.GetSystemMetrics(95)}
    class RawInputDevice(ctypes.Structure):
        _fields_ = [('handle', wintypes.HANDLE), ('kind', wintypes.DWORD)]

    count = wintypes.UINT()
    size = ctypes.sizeof(RawInputDevice)
    if user.GetRawInputDeviceList(None, ctypes.byref(count), size) == 0:
        devices = (RawInputDevice * count.value)()
        returned = user.GetRawInputDeviceList(devices, ctypes.byref(count), size)
        if returned >= 0:
            result['rawInputEndpoints'] = {
                name: sum(item.kind == i for item in devices[:returned])
                for i, name in enumerate(('mouse', 'keyboard', 'otherHID'))}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--artifacts', required=True, type=Path)
    parser.add_argument('--profile', choices=('all', 'guard', 'standard', 'narrow', 'scaled', 'secondary', 'dock'),
                        default='all')
    parser.add_argument('--from-step', choices=('return', 'options', 'uv'), help='Resume an interrupted profile')
    args = parser.parse_args()
    if args.from_step:
        viewport = args.profile in {'standard', 'narrow', 'scaled', 'secondary'}
        if not ((viewport and args.from_step in {'return', 'options'}) or
                (args.profile == 'dock' and args.from_step in {'options', 'uv'})):
            parser.error('--from-step requires a viewport with return/options or dock with options/uv')
    directory = args.artifacts.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    binary = args.blender.resolve(strict=True)
    script = Path(__file__).with_name('axismeld_maya_dock_events.py' if args.profile == 'dock' else
                                      'axismeld_production_input_events.py')
    inventory = windows_inventory()
    monitors = inventory.get('monitors', [])
    with binary.open('rb') as source:
        digest = hashlib.file_digest(source, 'sha256').hexdigest()
    summary = {'binarySha256': digest, 'scriptSha256': hashlib.sha256(script.read_bytes()).hexdigest(),
               'inventory': inventory, 'results': {}, 'physicalAcceptanceChanged': False}
    print('INPUT_HOST', json.dumps(summary), flush=True)
    profiles = {'guard': (80, 80, 960, 640), 'standard': (48, 48, 1480, 900),
                'narrow': (64, 64, 960, 600), 'scaled': (56, 56, 1366, 768)}
    if len(monitors) > 1:
        left, _top, _right, _bottom = monitors[1]
        profiles['secondary'] = (left + 64, 64, 1280, 720)
    else:
        summary['results']['secondary'] = 'UNAVAILABLE'
    if args.profile == 'dock':
        profiles = {'dock': (32, 48, 1640, 900)}
    startup = None
    if sys.platform == 'win32':
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
    for name, geometry in profiles.items():
        if args.profile not in {'all', name}:
            continue
        output = directory / name
        output.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='input-', dir=directory) as folder:
            env = isolated_environment(folder)
            env['AXISMELD_TEST_ARTIFACTS'] = str(output)
            env['AXISMELD_INPUT_PROFILE'] = name
            env['AXISMELD_INPUT_START'] = args.from_step or 'full'
            env['AXISMELD_MONITORS'] = json.dumps(monitors)
            command = [str(binary), '--factory-startup', '--disable-autoexec', '--window-border',
                       '--window-geometry', *map(str, geometry)]
            if name != 'guard':
                command.append('--enable-event-simulate')
            command += ['--python-exit-code', '1', '--python', str(script)]
            run = subprocess.run(command, env=env, startupinfo=startup, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, timeout=150)
            (output / 'events.log').write_bytes(run.stdout)
            marker = b'AXISMELD_DOCK_PASS' if name == 'dock' else b'AXISMELD_PRODUCTION_INPUT_PASS'
            if args.from_step:
                marker = b'AXISMELD_DOCK_PARTIAL' if name == 'dock' else b'AXISMELD_PRODUCTION_INPUT_PARTIAL'
                summary['partialFrom'] = args.from_step
            passed = (not run.returncode and marker in run.stdout and
                      b'Traceback (most recent call last):' not in run.stdout)
            summary['results'][name] = ('PARTIAL' if args.from_step else 'PASS') if passed else 'FAIL'
            print(name, summary['results'][name], flush=True)
            if not passed:
                sys.stdout.buffer.write(run.stdout[-1800:])
                sys.stdout.buffer.flush()
    (directory / 'input.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    if 'FAIL' in summary['results'].values():
        raise SystemExit(1)


if __name__ == '__main__':
    main()
