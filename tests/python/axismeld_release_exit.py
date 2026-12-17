# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise Windows GUI and background shutdown with redirected output."""

import sys
from pathlib import Path


def fixture():
    import atexit
    import bpy

    def leave():
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')

    def exit_pre(*_args):
        print('EXIT_PRE', flush=True)

    bpy.app.handlers.exit_pre.append(exit_pre)
    atexit.register(print, 'PY_ATEXIT', flush=True)
    if not bpy.app.background:
        bpy.app.timers.register(leave, first_interval=0.5)
    print('ENTER_BACKGROUND' if bpy.app.background else 'ENTER_WINDOW', flush=True)


def main():
    import argparse
    import hashlib
    import json

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    choices = ('window', 'quiet', 'background')
    parser.add_argument('--case', action='append', choices=choices)
    args = parser.parse_args()
    folder = args.output.resolve()
    folder.mkdir()
    exe = args.blender.resolve(strict=True)
    with exe.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    results = {}
    for name in args.case or choices:
        root = folder / name
        root.mkdir()
        flags = {'quiet': ['--quiet'], 'window': [], 'background': ['--background']}[name]
        log = root / 'events.log'
        cmd = [str(exe), *flags, '--factory-startup', '--disable-autoexec', '--python-exit-code', '1',
               '--python', str(Path(__file__).resolve())]
        state = run_private(cmd, isolated_environment(root), log, timeout=60)
        lines = log.read_text('utf8', errors='replace').splitlines()
        expected = ['ENTER_BACKGROUND' if name == 'background' else 'ENTER_WINDOW', 'EXIT_PRE', 'PY_ATEXIT']
        if name != 'quiet':
            expected.append('Blender quit')
        actual = [line for line in lines if line in {'ENTER_WINDOW', 'ENTER_BACKGROUND',
                                                     'EXIT_PRE', 'PY_ATEXIT', 'Blender quit'}]
        state.update(expected=expected, actual=actual)
        state['passed'] = (not state['returncode'] and not state['foreground'] and actual == expected and
                           not any('Traceback' in line for line in lines))
        results[name] = state
        print(name, state, flush=True)
    result = dict(sha256=digest, cases=results)
    (folder / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not all(row['passed'] for row in results.values()):
        raise SystemExit('Incomplete shutdown log')
    print('AXISMELD_RELEASE_EXIT_PASS', digest)


if __name__ == '__main__':
    if 'bpy' in sys.modules:
        fixture()
    else:
        main()
