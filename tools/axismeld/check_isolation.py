# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Serial Windows acceptance checks for viewport isolation, mesh separation and joining."""
import argparse
from contextlib import contextmanager
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
import sys


TESTS = Path(__file__).resolve().parents[2] / 'tests/python'
QUICK = ('defaults-switch', 'scope', 'directories-data', 'partition-boundary')
ISOLATION = {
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
JOIN = {
    'join-members': ('join_members',),
    'join-external': ('join_external', '--case', 'both'),
    'join-history': ('join_history',),
    'join-limits': ('join_limits', '--case', 'all'),
    'join-scale': ('join_scale', '--pieces', '64', '--columns', '1'),
    'join-chain': ('join_chain',),
}
ACTIVE = {
    'copy-active': ('copy_active', '--case', 'all'),
    'separate-active-plain': ('separate_active', '--case', 'plain', '--separate', 'LOOSE'),
    'separate-active-tagged': ('separate_active', '--case', 'tagged', '--separate', 'LOOSE'),
    'separate-active-selected': ('separate_active', '--case', 'tagged', '--separate', 'SELECTED'),
}
GROUPS = {'isolation': ISOLATION, 'join': JOIN, 'active': ACTIVE}
CHECKS = {**ISOLATION, **JOIN, **ACTIVE}
CHAIN = ['initial', 'join', 'duplicate', 'join-again', 'undo-2', 'undo-1', 'undo-0',
         'redo-1', 'redo-2', 'redo-3', 'rewind-2', 'rewind-1', 'rewind-0', 'save', 'reopen']
COPY_PATHS = ['copy', 'original', 'original_all', 'evaluated', 'to_mesh', 'whole']
COPY_CASES = {'existing': 'ArtistFace', 'edit': 'EditFace', 'none': None}
SEPARATE = ['object-before', 'enter', 'select-all', 'create-all', 'select-stripe', 'create-stripe',
            'select-sill', 'create-sill', 'select-bookmark', 'create-bookmark', 'before', 'separated', 'object-after']
LIMITS = {'label': 'LABEL', 'bookmark': 'LABEL', 'shared': 'SHARED', 'damaged': 'DATA',
          'unrelated': None, 'tagged': None, 'artist': None, 'damaged-prefix': 'DATA'}


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true', help='Show checks and exit (* = quick)')
    parser.add_argument('--blender', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--fixtures', type=Path, default=TESTS, help='Trusted checkout tests/python directory')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--only', action='extend', nargs='+', choices=CHECKS, metavar='NAME')
    group.add_argument('--group', choices=GROUPS)
    group.add_argument('--all', action='store_true')
    args = parser.parse_args(argv)
    if not args.list and not (args.blender and args.output):
        parser.error('--blender and --output are required')
    selected = args.only or GROUPS.get(args.group) or (CHECKS if args.all or args.list else QUICK)
    args.plan = list(dict.fromkeys(selected))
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
    elif module == 'join_chain':
        nested = 'runs', ('window', 'reopen')
    elif module == 'join_external':
        nested = 'cases', ('external', 'collision')
    elif module == 'join_limits':
        nested = 'runs', LIMITS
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
    if module == 'join_members':
        require(data.get('mode') == 'candidate' and data.get('candidate_passed') is True,
                'not a passing join candidate')
        require(data.get('steps') == ['initial', 'split', 'joined', 'reopen'] and data.get('failures') == {},
                'incomplete join members')
    if module == 'join_history':
        stages = ['initial', 'join', 'undo', 'redo', 'undo-again', 'branch', 'branch-undo', 'branch-redo']
        require(data.get('stages') == stages and data.get('errors') == {}, 'incomplete join history')
    if module == 'join_external':
        for key, row in rows.items():
            require(row.get('steps') == ['before', 'join', 'joined', 'reopen', 'done']
                    and row.get('errors') == {} and sha256_text(row.get('blend')), 'invalid external case ' + key)
    if module == 'join_limits':
        for key, row in rows.items():
            reason = LIMITS[key]
            trace = [reason] if reason else (['READY', 'COMMITTED'] if key == 'tagged' else [])
            statuses = (['ERROR'], ['CANCELLED']) if reason else (['FINISHED'],)
            require(row.get('trace') == trace and row.get('status') in statuses and row.get('errors') == [],
                    'unexpected join preflight ' + key)
    if module == 'join_chain':
        require(data.get('stages') == CHAIN and data.get('errors') == {}, 'incomplete chain')
        for key in ('blend', 'source'):
            value = rows['window'].get(key)
            require(sha256_text(value) and rows['reopen'].get(key) == value, 'chain mismatch ' + key)
    if module == 'copy_active':
        require(data.get('mode') == 'candidate' and data.get('candidate_passed') is True
                and data.get('differences') == [], 'invalid copy candidate')
    if module == 'separate_active':
        steps = [s for s in SEPARATE if flags[1] == 'tagged' or not s.startswith('create-')]
        require(data.get('stages') == steps and data.get('errors') == [] and data.get('active') == 'ArtistFace'
                and data.get('separate') == flags[3] and data.get('inspect_only') is False
                and data.get('separation_verified') is True, 'invalid active separation')
    if module == 'join_scale':
        measurement = data.get('measurement')
        require(isinstance(measurement, dict), 'missing join measurement')
        for field, expected in zip(flags[::2], flags[1::2]):
            key = field[2:]
            for source in (data, measurement):
                require(type(source.get(key)) is int and source[key] == int(expected), 'wrong ' + key)
        joined = measurement.get('joined')
        require(isinstance(joined, dict) and sha256_text(joined.get('sha256'))
                and joined == measurement.get('reopened') and sha256_text(measurement.get('file_sha256'))
                and measurement.get('handoff') and 'observation_error' not in measurement,
                'incomplete join scale measurement')
        handoff = measurement['handoff']
        require(isinstance(handoff, dict) and all(type(handoff.get(k)) is int and handoff[k] == 0
                for k in ('old', 'unexpected', 'layers', 'payload_bytes')), 'residual handoff layers')
        for phase in ('joined', 'reopened'):
            layers = measurement[phase].get('layers')
            require(type(layers) is int and layers == 6, 'wrong layer count ' + phase)


def sha256_text(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def verify_chain(rows, reference, checksum):
    require(isinstance(reference, list) and len(reference) == 2 and isinstance(reference[0], dict)
            and reference[0].get('checksum') == checksum and reference[1] == rows[0].get('state'),
            'chain reference mismatch')
    origin, original = reference[0].get('origin'), reference[0].get('ids')
    require(isinstance(origin, str) and len(origin) == 32 and isinstance(original, dict)
            and set(original) == set('ABD'), 'invalid chain origin')
    tokens = []
    for i, index in enumerate((0, 1, 2, 3, 2, 1, 0, 1, 2, 3, 2, 1, 0, 0, 0)):
        row = rows[i]
        labels = ('AB', 'A', 'AD', 'A')[index]
        ids, state = row.get('ids'), row.get('state')
        require(isinstance(ids, dict) and set(ids) == set(labels)
                and all(isinstance(v, list) and len(v) == 2 and all(type(n) is int and n > 0 for n in v)
                        for v in ids.values())
                and (row['stage'] == 'reopen' or all(ids[k] == original[k] for k in labels))
                and row.get('members') == [ids[k][0] for k in labels]
                and len(set(row['members'])) == len(labels), 'wrong chain identity ' + row['stage'])
        require(isinstance(state, dict) and state == rows[index].get('state')
                and isinstance(state.get('objects'), dict) and set(state['objects']) == set(labels),
                'chain history mismatch ' + row['stage'])
        links = state.get('links')
        require(isinstance(links, dict) and list(links.values()) == [origin], 'lost chain source')
        token = next(iter(links))
        names = ['Panel', 'Panel.001'][:len(labels)]
        require(len(token) == 32 and state.get('rows') == [[token, 'Pair', names]], 'wrong chain directory')
        tokens.append(token)
    require(tokens[0] == origin and tokens[1] != origin and tokens[3] not in tokens[:3]
            and original['B'][0] != original['D'][0], 'chain identity reuse')


def active_attribute(record, edit, expected, key='names'):
    require(isinstance(record, dict) and record.get('edit') is edit and 'active' in record
            and record['active'] == expected, 'wrong active attribute')
    names = record.get(key)
    require(isinstance(names, list) and all(isinstance(n, str) for n in names)
            and len(set(names)) == len(names) and {'ArtistPoint', 'ArtistFace'} <= set(names)
            and (expected is None or expected in names), 'missing attributes')
    index = -1 if expected is None else names.index(expected)
    require(type(record.get('index')) is int and record['index'] == index, 'wrong attribute index')
    return names


def verify_copy(row, case):
    require(row.get('case') == case, 'wrong copy case')
    source = COPY_CASES[case]
    names = active_attribute(row.get('source'), True, source)
    target = row.get('target')
    require(('EditFace' in names) == (case == 'edit') and isinstance(target, dict)
            and isinstance(target.get('names'), list), 'invalid copy attributes')
    expected = source if source in target['names'] else None
    names = active_attribute(target, False, expected)
    require('expected' in row and row['expected'] == expected and type(row.get('expected_index')) is int
            and row['expected_index'] == target['index'], 'wrong copy expectation')
    values = dict(ArtistPoint=list(range(6)), ArtistFace=[101, 202])
    if 'EditFace' in names:
        require(case == 'edit' and row['path'] != 'copy', 'unexpected edit layer')
        values['EditFace'] = [303, 404]
    elif row['path'] == 'whole':
        require(case != 'edit', 'lost edit layer')
    require(row.get('values') == values, 'incorrect copied data')


def verify_join_files(name, data, folder, tests):
    """Cross-check the launcher's receipt against the host's own evidence."""
    def checked(path):
        require(path.is_file() and path.resolve() == path, 'missing or redirected ' + str(path))
        return path

    def read(path):
        return json.loads(checked(path).read_bytes(), object_pairs_hook=unique)

    def log(work, marker):
        raw = checked(work / 'events.log').read_bytes()
        require(marker.encode() in raw and raw.rstrip().endswith(b'Blender quit')
                and not any(s in raw for s in (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed')),
                'invalid host log ' + str(work))

    def stages(work, expected, field, key='stage'):
        lines = checked(work / 'states.jsonl').read_text('utf8').splitlines()
        rows = [json.loads(line, object_pairs_hook=unique) for line in lines]
        require(all(isinstance(r, dict) for r in rows) and [r.get(key) for r in rows] == expected
                and all(r.get(field) == [] for r in rows if r[key] not in ('join', 'done')
                        or name != 'join-external'), 'invalid host stages ' + str(work))
        return rows

    if name == 'join-members':
        log(folder, 'JOIN_MEMBERS_OK candidate')
        rows = stages(folder, data['steps'], 'failures')
        require(all(r.get('mode') == 'candidate' for r in rows), 'baseline host stages')
    elif name == 'join-history':
        log(folder, 'JOIN_HISTORY_DONE')
        stages(folder, data['stages'], 'errors')
    elif name == 'join-external':
        for case, row in data['cases'].items():
            work = folder / case
            log(work, 'M116_OK ' + case)
            records = stages(work, row['steps'], 'errors')
            require(records[1].get('status') == ['FINISHED']
                    and records[-1].get('blend') == row['blend'] == digest(checked(work / 'joined.blend')),
                    'external join or saved file mismatch ' + case)
    elif name == 'join-limits':
        for case, row in data['runs'].items():
            work = folder / case
            log(work, 'M120_OK ' + case + ' ')
            state = read(work / 'state.json')
            require(isinstance(state, dict) and state.get('case') == case and state.get('passed') is True
                    and all(state.get(k) == row[k] for k in ('errors', 'trace', 'status')),
                    'preflight evidence mismatch ' + case)
    elif name == 'join-chain':
        for phase in ('window', 'reopen'):
            log(folder / phase, 'JOIN_CHAIN_DONE ' + phase)
        for key, file in (('source', 'synthetic.ma'), ('blend', 'restored.blend')):
            require(data['runs']['window'][key] == digest(checked(folder / file)), 'changed ' + file)
        rows = stages(folder, CHAIN, 'errors')
        verify_chain(rows, read(folder / 'reference.json'), data['runs']['window']['source'])
    elif name == 'copy-active':
        log(folder, 'COPY_ACTIVE_OK candidate 18')
        rows = stages(folder, COPY_PATHS * len(COPY_CASES), 'errors', 'path')
        for i, case in enumerate(COPY_CASES):
            for row in rows[i * len(COPY_PATHS):(i + 1) * len(COPY_PATHS)]:
                verify_copy(row, case)
    elif name in ACTIVE:
        log(folder, 'SEPARATE_ACTIVE_OK ' + data['case'] + ' run')
        for row in stages(folder, data['stages'], 'errors', 'step'):
            edit = row['step'] not in ('object-before', 'object-after')
            expected = {'Panels': edit}
            if row['step'] in ('separated', 'object-after'):
                expected['Panels.001'] = False
            objects = row.get('objects')
            require(row.get('mode') == ('EDIT_MESH' if edit else 'OBJECT')
                    and isinstance(objects, dict) and objects.keys() == expected.keys(), 'wrong separation state')
            for key, editing in expected.items():
                active_attribute(objects[key], editing, 'ArtistFace', 'order')
                require(objects[key].get('indexed') == 'ArtistFace', 'incorrect indexed attribute')
    elif name == 'join-scale':
        log(folder, 'JOIN_SCALE_OK')
        require(data.get('fixture') == digest(tests / 'axismeld_partition_scale.py'), 'scale fixture mismatch')
        measurement = data['measurement']
        require(measurement == read(folder / 'summary.json')
                and measurement['file_sha256'] == digest(checked(folder / 'joined.blend')),
                'join measurement or file mismatch')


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
            data = json.loads(raw, object_pairs_hook=unique)
            verify(name, data, binary, row['script'])
            if name in JOIN or name in ACTIVE:
                verify_join_files(name, data, folder, tests)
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
