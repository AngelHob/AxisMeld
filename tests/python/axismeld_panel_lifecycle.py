# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Save and reopen generated viewport layouts in independent Blender GUI processes.

python axismeld_panel_lifecycle.py --blender <executable> --output <new directory>
Use --preset Blender for the native shortcut control or --mode focus for just the regression.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

from axismeld_test_environment import isolated_environment

MODES = ('focus', 'maximize', 'normal', 'focus-hidden')
EVENTS = Path(__file__).resolve().with_name('axismeld_panel_lifecycle_events.py')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run_step(binary, root, preset, mode, action):
    name = mode + '-' + action
    folder = root / name
    folder.mkdir()
    blend = root / (mode + '.blend')
    env = isolated_environment(folder)
    (folder / 'cache').mkdir()
    env.update(AXISMELD_LIFECYCLE_MODE=mode, AXISMELD_LIFECYCLE_ACTION=action,
               AXISMELD_LIFECYCLE_PRESET=preset, BLENDER_USER_CACHE=str(folder / 'cache'),
               PYTHONNOUSERSITE='1')
    startup = None
    if sys.platform == 'win32':
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
    cmd = [binary, '--factory-startup', '--disable-autoexec', '--offline-mode',
           '--enable-event-simulate', '--window-border', '--window-geometry', '100', '100', '1400', '900']
    before = None
    if action != 'save':
        # A normal startup file argument exercises Blender's own load-UI behavior.
        before = digest(blend)
        cmd.append(blend)
    cmd.extend(['--python-exit-code', '1', '--python', EVENTS])
    log = folder / 'run.log'
    start = time.monotonic()
    with log.open('xb') as out:
        try:
            result = subprocess.run(cmd, env=env, cwd=folder, startupinfo=startup, timeout=120,
                                    stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)
            code = result.returncode
        except subprocess.TimeoutExpired:
            code = 'timeout'
    elapsed = round(time.monotonic() - start, 2)
    content = log.read_text(encoding='utf-8', errors='replace')
    after = digest(blend) if blend.is_file() and blend.stat().st_size else None
    clean = code == 0 and 'Blender quit' in content and 'Traceback (most recent call last):' not in content
    passed = (clean and 'AXISMELD_LIFECYCLE_PASS' in content and after is not None and
              (before is None or before == after))
    print('PASS' if passed else 'FAIL', name, elapsed, log, flush=True)
    if not passed:
        print('\n'.join(content.splitlines()[-16:]), flush=True)
    return {'passed': passed, 'exit': code, 'runtime_seconds': elapsed, 'exited_cleanly': clean,
            'loaded_consistent': 'LOAD_OK' in content if action != 'save' else None,
            'restored': 'RESTORED_OK' in content if action in ('restore', 'browser') else None,
            'blend_sha256': after, 'log_sha256': digest(log)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--mode', choices=MODES, action='append')
    parser.add_argument('--preset', choices=('AxisMeld_Maya_2026', 'Blender'), default='AxisMeld_Maya_2026')
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cases = {}
    summary = {'binary': str(binary), 'sha256': digest(binary), 'test_sha256': digest(EVENTS),
               'preset': args.preset, 'cases': cases}
    for mode in dict.fromkeys(args.mode or MODES):
        actions = ('save', 'restore') if mode == 'normal' else ('save', 'restore', 'close', 'browser')
        for action in actions:
            result = run_step(binary, root, args.preset, mode, action)
            cases[mode + '-' + action] = result
            if action == 'save' and not result['passed']:
                break
    summary['passed'] = all(row['passed'] for row in cases.values())
    (root / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    if not summary['passed']:
        return 1
    print('AXISMELD_PANEL_LIFECYCLE_PASS', args.preset, len(cases))
    return 0


if __name__ == '__main__':
    sys.exit(main())
