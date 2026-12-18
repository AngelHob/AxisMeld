# SPDX-License-Identifier: GPL-2.0-or-later
"""Run isolated viewport edge cases serially. Use audit --help for offline verification."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
from zlib import crc32

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_isolation as serial
from check_isolation import digest, require

CHECKS = {
    'path': ('isolate_path',), 'linked': ('isolate_linked',),
    'poly': ('isolate_polybuild',), 'safety': ('polybuild_safety',),
    'asymmetric': ('polybuild_safety', '--asymmetric'),
    'xray-key': ('isolate_xray', '--route', 'auto'),
    'xray-setting': ('isolate_xray', '--route', 'setting'),
    'poly-xray': ('isolate_polybuild', '--xray'),
    'depth': ('polybuild_safety', '--depth'),
    'depth-xray': ('polybuild_safety', '--depth', '--xray'),
}
DEFAULT = list(CHECKS)[:8]
GROUPS = {'grid': DEFAULT[:2], 'poly': DEFAULT[2:5], 'xray': DEFAULT[5:], 'depth': list(CHECKS)[8:]}
MODES = {'safety': 'adjacent', 'asymmetric': 'asymmetric', 'depth': 'depth', 'depth-xray': 'depth'}
DELETE = 'MESH_OT_polybuild_delete_at_cursor'
PANEL = 'axismeld_panel_isolate_window.py'
GRID = 'axismeld_isolate_loop_events.py'
POLY = 'axismeld_isolate_polybuild.py'


def identify(exe, tests):
    sources = serial.sources(exe, tests)
    sources['edges'] = digest(Path(__file__))
    sources['helpers'].update({s: digest(tests / s) for s in (PANEL, GRID, POLY)})
    require(sources['scripts'] and all(sources['helpers'].values()), 'incomplete runtime or fixtures')
    return sources


def fixture(tests, filename):
    # Only the trusted checkout, never a path from the receipt. Skip the __main__ launcher.
    return SimpleNamespace(**runpy.run_path(str(tests / filename)))


def grid_check(name, tests, rows):
    grid = fixture(tests, GRID)
    module = fixture(tests, 'axismeld_' + CHECKS[name][0] + '.py')
    linked = name == 'linked'
    if linked:
        module.check.__globals__['grid'] = grid
    require(len(rows) == len(module.CASES) == (15 if linked else 22), 'grid case count')
    for row, (kind, domain, *flags) in zip(rows, module.CASES):
        key = kind + '-' + domain
        mask = [i for i in range(14) if i != 3] if kind == 'detour' else list(grid.MASK)
        results = row['results']
        require(row['case'] == key and row['mask'] == mask and row['ok'] is True
                and row['mode'] == 'candidate' and set(results) == (
                    {'left'} if kind == 'crease' else {'left', 'right'}), key)
        left, right = results['left'], results.get('right')
        for side, record in results.items():
            before = record['before']
            require(before == left['before'] and before['stable'] == record['after']['stable']
                    and list(map(tuple, before['stable']['faces'])) == grid.FACES, key)
            if linked:
                require(record['ok'] is True and module.check(record, kind, domain, side == 'left')
                        and record['index'] == left['index'], key)
                if kind == 'key':
                    require(len(record['pixel']) == 2 and min(record['pixel']) > 0, key)
        if linked:
            continue
        require(flags == [row['options']], key)
        if right:
            require(right['status'] == ['FINISHED'], key)
            if key == 'gap-FACE':
                require(right['after']['selection']['FACE'] == [2, 3, 4], key)
            if kind == 'seam':
                require(len(right['after']['seams']) >= 3, key)
        if kind.startswith('inside'):
            require(left == right and left['before'] != left['after'], key)
        elif kind == 'detour':
            ids = left['after']['selection'][domain]
            require(left['status'] == ['FINISHED'] and left['after'] != right['after']
                    and (ids == [2, 4, 9, 10, 11] if domain == 'FACE'
                         else len(set(ids)) == 6 and {2, 5, 11, 12}.issubset(ids)), key)
        else:
            require(left['status'] == ['CANCELLED'] and left['before'] == left['after'], key)


def xray_check(name, data, rows, log):
    stages = 'initial isolated xray xray-side xray-box solid-again solid-box solid-side right-side exit'.split()
    faces = [[0, 3], [0, 3], [0, 3], [], [0, 3], [0, 3], [0], [], [2], [2]]
    entry = rows[0]['entry']
    key = name == 'xray-key'
    require(data['completed'] is True and data['baseline'] is False and data['failures'] == {}
            and data['route'] == CHECKS[name][-1] and (entry in ('Alt+X', 'Alt+Z') if key else entry == 'setting')
            and [r['stage'] for r in rows] == stages and b'XRAY_DRAW True ' in log
            and b'XRAY_DRAW False ' in log, 'wrong X-Ray route, draw or stages')
    session = rows[1]['views'][0]['session']
    require(type(session) is int and session > 0, 'empty X-Ray session')
    for i, (row, selected) in enumerate(zip(rows, faces)):
        ids = [4*f+j for f in selected for j in range(4)]
        require(row['entry'] == entry and row['errors'] == [] and row['expected'] == selected
                and row['actual'] == dict(POINT=ids, EDGE=ids, FACE=selected), stages[i])
        for view, side in zip(row['views'], ('left', 'right'), strict=True):
            local = side == 'left' and 1 <= i <= 8
            c = view['contrast']
            require(view['side'] == side and view['local'] is local and view['xray'] is (local and 2 <= i <= 4)
                    and view['session'] == (session if local else 0)
                    and view['mask'] == ([0, 3] if local else [])
                    and view['counts'] == ([2, 4, 0, 0, int(i == 8)] if local else [])
                    and c['rear'] > .1 and all((c[k] < .06 if local else c[k] > .1)
                                              for k in ('front', 'side', 'control')), stages[i] + ' ' + side)
    return stages


def depth_check(module, case, state, hover, check):
    wanted, hits, center, delete = {'notch': ([104], [], 104, None), 'back': ([101], [100, 101], 100, 101),
                                    'front': ([102, 103], [103, 102], 102, 103)}[case]
    rings, edges, coords = module.geometry(state)
    before = hover['before']
    local, session, mask = hover['scope']
    depths, distances = hover['depths'], hover['distances']
    require(module.geometry(before) == (rings, edges, coords) and local is True and session > 0
            and [before['stable']['attrs']['FACE'][i] for i in mask] == wanted
            and hover['hits'] == hits == list(map(int, sorted(depths, key=depths.get)))
            and hover['centroid'] == center == int(min(distances, key=distances.get))
            and set(map(int, distances)) == set(rings) and check['deleted'] == delete
            and Counter(t for t, _ in hover['looptris']) == {k: len(v)-2 for k, v in rings.items()}
            and all(len(set(tri)) == 3 and set(tri).issubset(rings[t]) for t, tri in hover['looptris']), case)
    if delete is None:
        require(check['state'] == before and check['scope'] == hover['scope'], case)
    else:
        removed = set(rings.pop(delete))
        require(check['operator'] == DELETE and not check['state']['stable']['hidden']
                and module.geometry(check['state']) == (rings, {k: v for k, v in edges.items() if removed.isdisjoint(v)},
                                                        {k: v for k, v in coords.items() if k not in removed}), case)


def poly_check(name, tests, data, rows):
    mode = MODES.get(name, 'candidate')
    cases = {'candidate': ['outside', 'inside'], 'asymmetric': ['asymmetric'],
             'adjacent': 'stale vertex create-rejected seam ordinary blank'.split(),
             'depth': ['notch', 'back', 'front']}[mode]
    start = rows[0]
    state = start['state']
    ids = state['stable']['attrs']['FACE']
    require(data['cases'] == cases and len(rows) == 1 + 2*len(cases) and start['stage'] == 'fixture'
            and all(row['mode'] == mode for row in rows) and data['xray'] is start['xray'] is ('--xray' in CHECKS[name])
            and ids == ([100, 101, 102, 103, 104] if mode == 'depth' else [100, 101]), 'fixture or case mismatch')
    if mode == 'depth':
        module = fixture(tests, 'axismeld_polybuild_safety.py')
    elif name in MODES:
        xs = [-1, 0, 3] if name == 'asymmetric' else [-2, 0, 2]
        require(state['stable']['vertices'] == [[x, y, 0] for y in (-1, 1) for x in xs]
                and sorted(state['stable']['edges'][start['shared_edge']]) == [1, 4], 'shared edge fixture')
    else:
        require(list(map(tuple, state['stable']['vertices'])) == fixture(tests, POLY).POINTS, 'poly fixture')
    empty = [False, 0, []]
    ordinary = None
    for case, hover, result in zip(cases, rows[1::2], rows[2::2], strict=True):
        require(hover['stage'] == 'hover' and result['stage'] == ('click' if mode == 'candidate' else 'check')
                and hover['case'] == result['case'] == case and result['ok'] is True
                and len(hover['pixel']) == 2 and min(hover['pixel']) > 0, case)
        after = result['state']
        geo = after['stable']
        if mode == 'depth':
            depth_check(module, case, state, hover, result)
            state = after
            continue
        if mode == 'candidate':
            scope = start['scope']
            require(scope[0] is True and scope[1] > 0 and scope[2] == [0] and hover['scope'] == scope, case)
            if case == 'outside':
                require(state == after and result['scope'] == scope, case)
            else:
                require(result['operator'] == DELETE and geo['attrs']['FACE'] == [101] and len(geo['edges']) == 4
                        and len(geo['faces']) == 1 and sorted(geo['vertices']) == sorted(state['stable']['vertices'][4:]), case)
            continue
        scope = rows[2]['scope']
        protected = case not in ('ordinary', 'blank')
        require(scope[0] is True and scope[1] > 0 and scope[2] == [0]
                and result['scope'] == (scope if protected else empty)
                and hover['scope'] == (scope if protected and case != 'stale' else empty)
                and result['status'] == {'stale': ['CANCELLED'], 'create-rejected': ['CANCELLED'],
                                         'blank': ['FINISHED']}.get(case), case)
        if protected:
            require(state == after, case)
        elif case == 'ordinary':
            require(result['operator'] == DELETE and geo['attrs']['FACE'] == [100] and len(geo['edges']) == 4
                    and start['shared_edge']+100 in geo['attrs']['EDGE'] and len(geo['faces']) == 1
                    and sorted(geo['vertices']) == sorted(state['stable']['vertices'][j] for j in (0, 1, 3, 4)), case)
            ordinary = geo
        else:
            added = [p for p in geo['vertices'] if p not in ordinary['vertices']]
            require(len(geo['vertices']) == 5 and len(added) == 1
                    and after['selection']['POINT'] == [geo['vertices'].index(added[0])]
                    and all(abs(a-b) < .05 for a, b in zip(added[0], (1, 0, 0), strict=True))
                    and all(geo[k] == ordinary[k] for k in ('faces', 'edges')), case)
    return cases


def png(blob, label):
    require(blob.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'), label)
    pos, image = 8, False
    while pos < len(blob):
        end = pos + 8 + int.from_bytes(blob[pos:pos+4], 'big')
        kind = blob[pos+4:pos+8]
        require(end + 4 <= len(blob) and crc32(blob[pos+4:end]) == int.from_bytes(blob[end:end+4], 'big'), label)
        image |= kind == b'IDAT' and end > pos + 8
        pos = end + 4
        if kind == b'IEND':
            break
    require(image and pos == len(blob) and kind == b'IEND', label)


def evidence(name, folder, tests, binary, script):
    manifest = {}

    def fetch(label):
        path = folder / label
        require(path.resolve(strict=True) == path, 'redirected ' + label)
        blob = path.read_bytes()
        manifest[label] = sha256(blob).hexdigest()
        return blob

    def decode(blob):
        return json.loads(blob, object_pairs_hook=serial.unique)

    try:
        data = decode(fetch('result.json'))
        require(data['passed'] is True and type(data['samples']) is int and data['samples'] > 0
                and all(type(data[k]) is int and data[k] == 0 for k in ('returncode', 'foreground')), 'failed process')
        require(data['binary'] == binary and data['script'] == script, 'binary or script changed')
        rows = [decode(s) for s in fetch('states.jsonl').splitlines()]
        log = fetch('events.log')
        marker = 'XRAY_SCOPE_COMPLETE'
        shots = []
        if name in MODES:
            require(data['mode'] == MODES[name] and data['failed'] == []
                    and data['helpers'] == {k: digest(tests/k) for k in (PANEL, POLY)}, 'safety inputs')
            shots = poly_check(name, tests, data, rows)
            marker = 'POLYBUILD_SAFETY_OK ' + MODES[name]
        else:
            require(data['baseline_reproduced'] is False, 'baseline')
            if not name.startswith('xray-'):
                require(data['mode'] == 'candidate' and data['candidate_passed'] is True
                        and data['failures'] == [], 'candidate required')
            if name in ('path', 'linked'):
                require(data['helpers'] == {k[9:-3]: digest(tests/k) for k in (PANEL, GRID)}, 'grid helpers')
                grid_check(name, tests, rows)
                marker = 'ISOLATE_' + name.upper() + '_OK candidate'
            else:
                require(data['helper'] == digest(tests/PANEL), 'panel helper')
                if name.startswith('xray-'):
                    shots = xray_check(name, data, rows, log)
                else:
                    shots = poly_check(name, tests, data, rows)
                    marker = 'POLYBUILD_OK candidate'
        require(log.rstrip().endswith(b'Blender quit') and marker.encode() in log.splitlines()
                and not any(s in log for s in (b'Traceback', b'Assertion failed', b'BLI_assert failed',
                                                b'Not freed memory blocks')), 'invalid log')
        for stage in shots:
            png(fetch(stage + '.png'), stage)
    except (AssertionError, TypeError, IndexError, KeyError, AttributeError, StopIteration) as exc:
        raise ValueError(f'{name} malformed evidence: {exc}') from exc
    return sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()


def audit(argv):
    parser = argparse.ArgumentParser(description='Read-only verification. Raw cases cannot seed reuse.')
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=serial.TESTS)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--case', nargs=2, metavar=('NAME', 'FOLDER'))
    group.add_argument('--batch', type=Path)
    args = parser.parse_args(argv)
    exe, tests = args.blender.resolve(strict=True), args.fixtures.resolve(strict=True)
    require(exe.suffix.lower() == '.exe', 'expected executable')
    binary = digest(exe)
    if args.case:
        name, path = args.case
        require(name in CHECKS, 'unknown case')
        script = digest(tests / ('axismeld_' + CHECKS[name][0] + '.py'))
        print('Raw case only:', name, evidence(name, Path(path).resolve(strict=True), tests, binary, script))
        return
    root = args.batch.resolve(strict=True)
    batch = serial.previous(root, root.parent)
    data = json.loads((root/'result.json').read_bytes(), object_pairs_hook=serial.unique)
    require(data['passed'] is True and data['blender'] == str(exe) and data['plan'] == list(batch['rows'])
            and data['plan'] in (DEFAULT, list(CHECKS)), 'incomplete batch')
    report = dict(binary=binary, sources=identify(exe, tests))
    for name, prior in batch['rows'].items():
        module, *flags = CHECKS[name]
        path = tests / ('axismeld_' + module + '.py')
        command = [sys.executable, '-I', '-B', '-X', 'utf8', str(path), '--blender', str(exe),
                   '--output', str(root/name), *flags, '--fixtures', str(tests)]
        row = dict(name=name, script=digest(path), command=command)
        require('error' not in prior and type(prior['reused']) is bool
                and (prior['reused'] or prior['source'] == str(root/name)), 'inconsistent run ' + name)
        if not serial.reuse(batch, report, row, tests, evidence):
            raise ValueError(name + ': ' + row['rerun_reason'])
        print(name, row['receipt'])
    require(digest(exe) == binary and identify(exe, tests) == report['sources'], 'inputs changed during audit')


def main(argv):
    try:
        require(__debug__, 'assertions required')
        if argv[:1] == ['audit']:
            audit(argv[1:])
            return 0
        args = serial.parse(argv, checks=CHECKS, groups=GROUPS, quick=DEFAULT, description=__doc__)
        if args.list:
            for name in args.plan:
                print('*' if name in DEFAULT else ' ', name, *CHECKS[name])
            return 0
        require(sys.platform == 'win32', 'Windows required')
        with serial.exclusive():
            return 0 if serial.run(args, checks=CHECKS, fixture_cases=CHECKS, identify=identify, verify_case=evidence) else 1
    except (OSError, RuntimeError, ValueError, TypeError, IndexError, KeyError, AttributeError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
