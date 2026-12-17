# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Serial Windows acceptance checks for viewport isolation and mesh separation."""
import argparse
from contextlib import contextmanager
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
import sys


TESTS = Path(__file__).resolve().parents[2] / 'tests/python'
QUICK = ('defaults-switch', 'scope', 'directories-data', 'partition-boundary')
CHECKS = {
    'defaults-switch': ('isolate_defaults', '--case', 'switch'),
    'defaults-factory': ('isolate_defaults', '--case', 'factory'),
    'scope': ('isolate_scope',),
    'scope-disabled': ('isolate_scope', '--disabled'),
    'panel-window': ('panel_isolate_window',),
    'directories-data': ('face_bookmark_directories', '--case', 'data'),
    'directories-window': ('face_bookmark_directories', '--case', 'window'),
    'directories-copies': ('face_bookmark_directories', '--case', 'copies'),
    'directories-data-shared': ('face_bookmark_directories', '--case', 'data', '--shared'),
    'directories-window-shared': ('face_bookmark_directories', '--case', 'window', '--shared'),
    'menu': ('face_bookmark_menu',),
    'recall': ('face_bookmark_recall', '--case', 'recall'),
    'reopen': ('face_bookmark_recall', '--case', 'reopen'),
    'lifecycle': ('face_bookmark_lifecycle', '--case', 'all'),
    'union': ('face_bookmark_union',),
    'handoff-panes': ('isolate_handoff', '--case', 'panes'),
    'handoff-objects': ('isolate_handoff', '--case', 'objects'),
    'picking': ('panel_component_picking', '--case', 'both'),
    'cache': ('panel_isolate_cache', '--case', 'all'),
    'snap': ('isolate_snap_events', '--case', 'all'),
    'loop': ('isolate_loop_events',),
    'loopcut': ('isolate_loopcut_events', '--case', 'all', '--route', 'both'),
    'knife-normal': ('isolate_knife_events', '--case', 'normal'),
    'knife-through': ('isolate_knife_events', '--case', 'through'),
    'knife-control': ('isolate_knife_events', '--case', 'through', '--control'),
    'materials-gl': ('isolate_materials', '--gpu-backend', 'opengl'),
    'materials-vk': ('isolate_materials', '--gpu-backend', 'vulkan'),
    'loopcut-members': ('loopcut_members',),
    'loopcut-attributes': ('loopcut_attributes', '--case', 'both'),
    **{'separate-' + case: ('separate_groups', '--case', case) for case in ('selected', 'loose', 'material')},
    'partition-boundary': ('partition_boundary',),
    'partition-history': ('partition_history',),
    **{'partition-shared-' + owner: ('partition_shared', '--owner', owner)
       for owner in ('source', 'linked', 'alias')},
    **{'partition-object-' + case: ('partition_object', '--case', case) for case in ('material', 'loose')},
    'partition-members': ('partition_members',),
    'partition-scale': ('partition_scale', '--pieces', '64'),
}


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true', help='Show checks and exit (* = quick)')
    parser.add_argument('--blender', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--fixtures', type=Path, default=TESTS, help='Trusted checkout tests/python directory')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--only', action='extend', nargs='+', choices=CHECKS, metavar='NAME')
    group.add_argument('--all', action='store_true')
    args = parser.parse_args(argv)
    if not args.list and not (args.blender and args.output):
        parser.error('--blender and --output are required')
    args.plan = list(dict.fromkeys(args.only or (CHECKS if args.all or args.list else QUICK)))
    return args


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), 'duplicate JSON keys')
    return obj


def verify(name, data, binary, script):
    module, *flags = CHECKS[name]
    require(isinstance(data, dict) and data.get('passed') is True, 'missing or false passed')
    for field, expected in (('binary', binary), ('script', script)):
        require(data.get(field) == expected, field + ' SHA-256 mismatch')
    nested = None
    if module == 'face_bookmark_directories':
        require(data.get('shared') is ('--shared' in flags), 'wrong shared mode')
        nested = 'stages', ('save', 'reload') if flags[1] == 'data' else (flags[1],)
    elif module == 'face_bookmark_recall':
        nested = 'stages', ('save', 'reopen') if name == 'reopen' else ('recall',)
    elif module == 'loopcut_members':
        nested = 'runs', ('save', 'reopen')
    elif module == 'panel_isolate_cache':
        nested = 'cases', ('loop', 'skin')
    elif module in {'separate_groups', 'partition_object'}:
        nested = 'cases', (flags[1],)
    if nested:
        key, expected = nested
        rows = data.get(key)
        require(isinstance(rows, dict) and set(rows) == set(expected), 'wrong or incomplete ' + key)
    else:
        rows = {name: data}
    for key, status in rows.items():
        require(isinstance(status, dict), 'invalid status ' + key)
        for field in ('returncode', 'foreground', 'samples'):
            value = status.get(field)
            require(type(value) is int and (value > 0 if field == 'samples' else value == 0),
                    f'{key}: {field}={value!r}')
        if nested and nested[0] in {'cases', 'runs'}:
            field = 'matched' if module == 'separate_groups' else 'passed'
            require(status.get(field) is True, 'failed case ' + key)
    if module == 'loopcut_members':
        require(rows['save'].get('blend') and rows['save']['blend'] == rows['reopen'].get('blend'),
                'save / reopen file mismatch')
    if module in {'isolate_loop_events', 'isolate_loopcut_events', 'separate_groups'}:
        require(data.get('candidate_passed') is True, 'not a passing candidate')
    if module == 'isolate_materials':
        require(data.get('requested') == data.get('backend') == flags[1], 'wrong GPU backend')
    if module == 'isolate_knife_events':
        require(data.get('control') is ('--control' in flags), 'wrong knife control')
    if module == 'isolate_scope':
        require(data.get('mode') == ('disabled' if flags else 'default'), 'wrong scope')
    if module == 'panel_isolate_window':
        require(data.get('mode') == 'filtered', 'unexpected baseline')
    if '--case' in flags and not nested and module != 'isolate_loopcut_events':
        require(data.get('case') == flags[1], 'wrong case')
    if module == 'partition_shared':
        require(data.get('owner') == flags[1], 'wrong mesh owner')
    if module == 'partition_scale':
        require(data.get('pieces') == int(flags[1]), 'wrong scale')


def run(args):
    exe = args.blender.resolve(strict=True)
    tests = args.fixtures.resolve(strict=True)
    root = args.output.resolve()
    require(exe.is_file() and exe.suffix.lower() == '.exe', 'expected Windows executable')
    require(not root.is_relative_to(exe.parent), 'output must be outside the program directory')
    root.mkdir(parents=True, exist_ok=False)
    binary = digest(exe)
    report = dict(passed=False, blender=str(exe), binary=binary, plan=args.plan, runs=[])

    def checkpoint():
        temp = root / 'pending.json'
        temp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf8')
        temp.replace(root / 'result.json')

    for name in args.plan:
        module, *flags = CHECKS[name]
        path = tests / ('axismeld_' + module + '.py')
        folder = root / name
        command = [sys.executable, '-I', '-B', '-X', 'utf8', str(path),
                   '--blender', str(exe), '--output', str(folder), *flags]
        row = dict(name=name, command=command, passed=False)
        report['runs'].append(row)
        checkpoint()
        print(f'[{len(report["runs"])}/{len(args.plan)}] {name}', flush=True)
        try:
            row['script'] = digest(path)
            require(not folder.exists() and not folder.is_symlink(), 'existing case directory')
            with (root / (name + '.log')).open('xb') as log:
                child = subprocess.run(command, cwd=tests, stdin=subprocess.DEVNULL, stdout=log,
                                       stderr=subprocess.STDOUT, check=False)
            row['returncode'] = child.returncode
            require(child.returncode == 0, f'launcher exit {child.returncode}')
            receipt = folder / 'result.json'
            require(receipt.is_file() and receipt.resolve() == receipt, 'missing or redirected result.json')
            raw = receipt.read_bytes()
            verify(name, json.loads(raw, object_pairs_hook=unique), binary, row['script'])
            require(digest(exe) == binary, 'executable changed during run')
            row['passed'] = True
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            row['error'] = str(exc)
            print(f'{name}: {exc} ({root})', file=sys.stderr)
            return False
        finally:
            checkpoint()
    report['passed'] = True
    checkpoint()
    print(f'PASS {len(args.plan)} ({root})')
    return True


@contextmanager
def exclusive():
    # A second invocation in the same Windows session must not overlap a live batch.
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    ctypes.set_last_error(0)
    handle = kernel.CreateMutexW(None, False, r'Local\AxisMeldIsolationChecks')
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    try:
        require(error != 183, 'another isolation batch is running')
        yield
    finally:
        kernel.CloseHandle(handle)


def main(argv=None):
    args = parse(argv)
    if args.list:
        for name in args.plan:
            print('*' if name in QUICK else ' ', name, *CHECKS[name])
        return 0
    try:
        require(sys.platform == 'win32', 'Windows required')
        with exclusive():
            return 0 if run(args) else 1
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
