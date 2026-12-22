# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the bundled CAD runtime or a legacy extension in an isolated Windows x64 profile."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

TESTS = Path(__file__).resolve().parent
MARKERS = {
    'workflow': 'AXISMELD_NURBS_OK',
    'canopy': 'AXISMELD_CANOPY_OK',
    'events': 'AXISMELD_NURBS_EVENTS_PASS',
}
ARCHIVE = 'nurbs_modeling-axismeld.zip'


def _enable(bpy, root):
    # Only install the exact output of the verified local preparer in this test profile.
    archive = root / ARCHIVE
    if hashlib.sha256(archive.read_bytes()).hexdigest() != os.environ['AXISMELD_NURBS_DIGEST']:
        raise RuntimeError('Local NURBS Proto archive changed after preparation')
    repo, = [r for r in bpy.context.preferences.extensions.repos if r.module == 'user_default' and r.enabled]
    location = Path(repo.directory).resolve()
    target = location / 'nurbs_modeling'
    if (not location.is_relative_to(root) or target.exists() or target.is_symlink()
            or hasattr(bpy.types.WindowManager, 'nproto_view')):
        raise RuntimeError(f'Expected an empty, isolated NURBS Proto repository in {root}')
    result = bpy.ops.extensions.package_install_files(
        'EXEC_DEFAULT', filepath=str(archive), repo=repo.module, enable_on_install=True)
    module = 'bl_ext.user_default.nurbs_modeling'
    if result != {'FINISHED'} or module not in sys.modules:
        raise RuntimeError(f'Could not install NURBS Proto in test profile: {result}')
    if not Path(sys.modules[module].__file__).resolve().is_relative_to(target):
        raise RuntimeError('NURBS Proto loaded from outside the test repository')
    return module


def _inside(bpy):
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    case = os.environ['AXISMELD_NURBS_CASE']
    if (not __debug__ or not bpy.app.factory_startup or case not in MARKERS
            or not Path(bpy.app.tempdir).resolve().is_relative_to(root)
            or bpy.app.background != (case != 'events')):
        raise RuntimeError('Run the standalone NURBS integration test in a fresh profile')
    builtin = os.environ['AXISMELD_NURBS_BUILTIN'] == '1'
    if case == 'events':
        enable = None if builtin else lambda: _enable(bpy, root)
        runpy.run_path(str(TESTS / 'axismeld_nurbs_events.py'))['start'](enable)
        return
    if builtin:
        from axismeld import cad_runtime
        assert cad_runtime.ensure(), cad_runtime.error()
        module = 'axismeld_nurbs'
    else:
        module = _enable(bpy, root)
    if case == 'workflow':
        runpy.run_path(str(TESTS / 'axismeld_nurbs_proto.py'))['run'](root / 'run', module=module)
    else:
        example = runpy.run_path(str(TESTS / 'axismeld_nurbs_canopy.py'))['example']
        result = example(bpy, module, root / 'demo')
        with (root / 'demo.json').open('x', encoding='utf-8') as stream:
            json.dump(result, stream, indent=2, allow_nan=False)
        print(MARKERS['canopy'], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True, help='AxisMeld.exe')
    provider = parser.add_mutually_exclusive_group(required=True)
    provider.add_argument('--archive', type=Path, help='Original Windows x64 release ZIP')
    provider.add_argument('--builtin', action='store_true', help='Test the shipped CAD files without installation')
    parser.add_argument('--output', type=Path, required=True, help='New test directory')
    parser.add_argument('--case', choices=MARKERS, required=True)
    args = parser.parse_args()
    program = args.blender.resolve(strict=True)
    root = args.output.absolute()
    root.mkdir(parents=True, exist_ok=False)
    root = root.resolve(strict=True)
    digest = ''
    if not args.builtin:
        prepare = runpy.run_path(str(TESTS.parents[1] / 'tools/axismeld/prepare_nurbs_proto.py'))['prepare']
        digest = prepare(args.archive.resolve(strict=True), root / ARCHIVE)
    sys.path.insert(0, str(TESTS))
    from axismeld_test_environment import isolated_environment

    env = isolated_environment(root)
    env.update(AXISMELD_NURBS_CASE=args.case, AXISMELD_NURBS_DIGEST=digest,
               AXISMELD_NURBS_BUILTIN=str(int(args.builtin)),
               LOCALAPPDATA=str(root), PYTHONUTF8='1')
    log = root / 'events.log'
    command = [str(program), '--factory-startup', '--offline-mode', '--disable-autoexec']
    script = ['--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    if args.case == 'events':
        from axismeld_monitor_runner import run_private

        command += ['--enable-event-simulate', '--window-border', '--window-geometry', '55', '50', '1600', '950']
        result = run_private(command + script, env, log, timeout=240)
        if result['foreground'] or not result['samples']:
            raise RuntimeError(f'Private desktop verification failed: {log}')
        code = result['returncode']
    else:
        with log.open('xb') as stream:
            result = subprocess.run(command + ['--background'] + script, env=env, timeout=240,
                                    stdout=stream, stderr=subprocess.STDOUT)
        code = result.returncode
    text = log.read_text(encoding='utf-8', errors='replace')
    if code or MARKERS[args.case] not in text.splitlines() or 'Traceback' in text:
        raise RuntimeError(f'{args.case} failed (exit {code}), see {log}')
    print(MARKERS[args.case], log)


if 'bpy' in sys.modules:
    import bpy
    _inside(bpy)
elif __name__ == '__main__':
    main()
