# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline verification of Maya Multi-Cut duplicate probes. Never launches a host."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import uuid


BASE = [(-2, -2, 0), (2, -2, 0), (2, 2, 0), (-2, 2, 0), (2.4, -.5, 0), (3.3, -.5, 0), (2.4, .5, 0)]
BEND = [(-2, 0, 0), (0, .55, 0), (2, 0, 0)]
ORIGINAL = [(0, 1, 2, 3), (4, 5, 6)]
SPLIT = [(0, 1, 9, 8, 7), (2, 3, 7, 8, 9), (4, 5, 6)]
POINTS = ['point1', 'point2', 'point3']


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(file):
    return json.loads(file.read_text(encoding='utf-8-sig'))


def cycle(face):
    return min(face[i:] + face[:i] for i in range(len(face)))


def check_mesh(shape, cut, stage):
    ref = BASE + BEND if cut else BASE
    loops = SPLIT if cut else ORIGINAL
    edges = {tuple(sorted((a, b))) for f in loops for a, b in zip(f, f[1:] + f[:1])}
    for field, values, count in [('vertices', 'points', len(ref)), ('edges', 'lines', len(edges)),
                                 ('faces', 'loops', len(loops))]:
        require(shape[field] == len(shape[values]) == count, stage + ' wrong ' + field)
    labels = []
    for xyz in shape['points']:
        hits = [i for i, p in enumerate(ref) if math.dist(xyz, p) <= (1e-5 if i < 7 else .025)]
        require(len(hits) == 1, stage + ' wrong coordinates')
        labels.append(hits[0])
    require(len(set(labels)) == len(ref), stage + ' duplicate vertex')

    def mapped(indices):
        require(all(type(i) is int and 0 <= i < len(ref) for i in indices), stage + ' invalid index')
        return tuple(labels[i] for i in indices)

    require(sorted(tuple(sorted(mapped(line))) for line in shape['lines']) == sorted(edges), stage + ' edges')
    require(sorted(cycle(mapped(f)) for f in shape['loops']) == sorted(map(cycle, loops)), stage + ' face loops')
    return [shape['points'][labels.index(i)] for i in range(len(ref))]


def visible(state):
    rows = {}
    transforms = set()
    ids = set()
    for path, shape in state['shapes'].items():
        require(type(shape['intermediate']) is bool, 'Invalid intermediate flag')
        if shape['intermediate']:
            continue
        pair = tuple(str(uuid.UUID(shape[field])) for field in ('transform', 'uuid'))
        require(len(set(pair)) == 2 and not ids.intersection(pair) and all(uuid.UUID(i).int for i in pair),
                'Reused object/shape identity')
        ids.update(pair)
        parent = path.rpartition('|')[0]
        require(parent and parent not in transforms, 'Ambiguous visible DAG owner')
        transforms.add(parent)
        rows[pair] = shape
    return rows


def check_hover(data):
    clicks = data['clicks']
    require([item['label'] for item in clicks] == POINTS + ['preview'], 'Missing click')
    edge = 1.99 if data['cutFace'] and not data['exactEdge'] else 2.0
    for i, (item, pos) in enumerate(zip(clicks, [[-edge, 0], [0, .55], [edge, 0], [0, -2]])):
        require(item['world'] == pos and item['click'] is (i < 3), 'Unexpected projected target')
        w, h = item['viewport']
        require(0 < item['pixel'][0] < w and 0 < item['pixel'][1] < h, 'Offscreen target')
    traces = data['hover']
    require([row['label'] for row in traces] == ['center'] + POINTS + ['preview'], 'Hover order')
    for i, trace in enumerate(traces):
        p = trace['pixel']
        if i:
            require(p == clicks[i-1]['pixel'], 'Inconsistent click position')
        events = trace['events']
        def matches(phase, kind, buttons, button):
            return [j for j, ev in enumerate(events) if ev['phase'] == phase and ev['kind'] == kind
                    and ev['local'] == p and ev['modifiers'] == 0
                    and ev['buttons'] == buttons and ev['button'] == button]
        target = matches('target', 'MouseMove', 0, 0)
        require(len(matches('qt-test', 'MouseMove', 0, 0)) == trace['testHits'], 'Incorrect QTest count')
        require(len(target) == trace['target']['hits'] == 1 and trace['target']['sent'] is True,
                'Missing explicit hover')
        if 1 <= i <= 3:
            press = matches('press', 'MouseButtonPress', 1, 1)
            up = matches('release', 'MouseButtonRelease', 0, 1)
            require(len(press) == len(up) == 1 and target[0] < press[0] < up[0], 'Missing ordered mouse click')
        else:
            require(not any(e['kind'].startswith('MouseButton') for e in events), 'Unexpected mouse button')
    return [row['testHits'] for row in traces]


def process(root, logs):
    result = {'valid': False, 'checksumDialog': any(row.get('checksum') is True for row in logs)}
    try:
        status = read(root / 'launcher.json')
        if 'error' in status:
            result['reason'] = 'timeout' if 'GUI timed out' in str(status['error']) else 'launcher error'
        elif not (status['returncode'] == status['foreground'] == 0 and status['samples'] > 0):
            result['reason'] = 'unsuccessful private run'
        elif result['checksumDialog'] or not any(e['kind'] == 'shutdown' for e in logs):
            result['reason'] = 'checksum dialog or no shutdown record'
        elif any((root / name).exists() for name in ('shutdown-error.json', 'failure.json')):
            result['reason'] = 'host error'
        else:
            result['valid'] = True
    except (KeyError, ValueError, TypeError, OSError):
        result['reason'] = 'no valid launcher receipt'
    return result


def verify(root, data, logs, expect, report):
    require(data['api'] == 20260200 and data['hotkeys'] == 'Maya_Default' and data['toolkit'] is True,
            'Unexpected Maya runtime')
    require(data['duplicate'] == 'observed' and 'failure' not in data, 'Incomplete observation')
    report['mode'] = data['mode']
    events = data['events']
    commands = {e['phase']: e['commands'] for e in events}
    report['pointCommands'] = [[c for c in commands[p] if c.startswith('dR_multiCut')] for p in POINTS]
    require(report['pointCommands'] == [['dR_multiCutPointCmd;']] * 3, 'Not three Multi-Cut points')
    control = expect == 'control'
    scenario = data.get('scenario', 'single')
    repeat, cancel = scenario == 'repeat', scenario == 'cancel'
    require(scenario in ('single', 'repeat', 'cancel') and
            (expect == 'direct' or scenario == ('single' if control else expect)), 'Scenario mismatch')
    require(data['mode'] == ('control' if control else 'direct') and data['finishAfter'] is (not control),
            'Wrong control or Q placement')
    require(type(data['cutFace']) is bool and type(data['exactEdge']) is bool, 'Invalid input flags')
    require(len(data['script']) == 64 and all(c in '0123456789abcdef' for c in data['script']), 'Bad digest')
    report.update(scenario=scenario, driverSHA256=data['script'], cutFace=data['cutFace'])
    require(read(root / 'progress.json') == data, 'Progress mismatch')
    q = 'control-Q' if control else 'post-duplicate-Q'
    phases = ['initial', 'tool', *POINTS, 'preview']
    duplicates = ['ctrl-D', 'ctrl-D2'] if repeat else ['ctrl-D']
    finish = 'post-duplicate-Escape' if cancel else q
    if control:
        phases += [q, 'ctrl-D', 'undo1', 'undo2']
    else:
        phases += duplicates + [finish, 'undo1']
        if cancel:
            phases.append('post-undo-Q')
    states = data['states']
    require(list(states) == phases and [e['phase'] for e in events] == phases[1:], 'Unexpected stages')
    require(not any(e.get('truncated') for e in events), 'Command log truncated')
    require([k for k in commands for c in commands[k] if c == 'duplicate "-rr";'] == duplicates
            and [k for k in commands for c in commands[k] if c == 'undo;']
            == [k for k in phases if k.startswith('undo')], 'Missing or repeated native command')
    splits = [k for k in commands for c in commands[k] if c.startswith('polySplit ')]
    require(splits == ([] if cancel else [q]), 'Unexpected split or missing Q split')
    require('dR_multiCutPointCmd;' in commands[finish], 'Missing cut completion')
    require(all('setToolTo "selectSuperContext";' in commands[k] for k in phases if k.endswith('-Q')),
            'Missing Q command')
    keys = {}
    for e in events:
        phase = e['phase']
        if phase in duplicates:
            letter = 'D'
        elif phase.startswith('undo'):
            letter = 'Z'
        elif phase.endswith('-Q'):
            letter = 'Q'
        elif phase.endswith('-Escape'):
            letter = 'Escape'
        else:
            require('key' not in e, 'Unexpected keyboard input')
            continue
        keys[phase] = dict(letter=letter, ctrl=letter in ('D', 'Z'))
    logged = {e['phase']: e['key'] for e in events if 'key' in e}
    historical = data['script'] in {
        '1f813f4c9dfd81fcfa48b7822a139bf0388027901ae4ea76a07805b6f03f45b8',
        '17acf669662b1f2fc422b603ff765c997444597276b66b59e79e01f415303ce2',
    }
    require(logged == keys or (historical and not logged), 'QTest key mismatch')
    report.update(keys=keys, keyEvidence='QtTest request + commands' if logged else 'historical phases + commands')
    for kind, source in [('hover', data['hover']), ('action', events)]:
        rows = [{k: v for k, v in e.items() if k not in ('kind', 'time', 'step')}
                for e in logs if e['kind'] == kind]
        require(rows == source, kind + ' trace mismatch')
    report['testHits'] = check_hover(data)
    report['targetHits'] = [row['target']['hits'] for row in data['hover']]
    trace = [e for e in logs if e['kind'] == 'state']
    require([e['step'] for e in trace] == phases, 'Mismatched logged states')
    seen = {}
    for stage, event in zip(phases, trace):
        row = states[stage]
        for k in ('tool', 'selection', 'nextUndo', 'nextRedo', 'panel', 'components', 'masks'):
            require(row[k] == event[k], stage + ' event mismatch ' + k)
        require(set(row['shapes']) == set(event['shapes']) and
                all(all(row['shapes'][path][key] == value for key, value in item.items())
                    for path, item in event['shapes'].items()), stage + ' shape log mismatch')
        image = row['image']
        require(image['file'] == stage + '.png', stage + ' image path')
        path = root / image['file']
        require(path.resolve().parent == root, 'External image')
        blob = path.read_bytes()
        require(blob.startswith(b'\x89PNG\r\n\x1a\n') and hashlib.sha256(blob).hexdigest() == image['sha256'],
                stage + ' PNG mismatch')
        seen[stage] = visible(row)
    report['pngCount'] = len(phases)
    original, = seen['initial']
    copies = []
    for phase in duplicates:
        new, = set(seen[phase]) - {original, *copies}
        copies.append(new)
    report.update(original=original, copy=copies[0], copies=copies,
                  intermediateOnQ=0 if cancel else len(states[q]['shapes']) - len(seen[q]))
    active = states['tool']['tool']
    require('multicut' in active.lower(), 'Not in Multi-Cut')
    selected = ['|Patch.f[0]' if data['cutFace'] else '|Patch.f[1]']
    ref = {}
    expected = {original}
    cut = False
    tool = 'selectSuperContext'
    for stage in phases:
        if stage == 'tool':
            tool = active
        if stage.endswith('-Q'):
            tool = 'selectSuperContext'
            cut = not cancel
        if stage in duplicates:
            expected.add(copies[duplicates.index(stage)])
        if stage.startswith('undo'):
            expected = {original}
            cut = control and stage == 'undo1'
        meshes = seen[stage]
        require(set(meshes) == expected, stage + ' identity mismatch')
        for uid, shape in meshes.items():
            is_cut = cut and (uid == original or control)
            xyz = check_mesh(shape, is_cut, stage)
            require(ref.setdefault(is_cut, xyz) == xyz, stage + ' coordinates changed')
        state = states[stage]
        require(state['tool'] == tool, stage + ' wrong tool')
        if not (control and cut):
            require(state['selection'] == ([] if cut else selected) and state['components'] is True
                    and state['masks']['polymeshFace'] is True, stage + ' wrong face selection')
        if stage in duplicates:
            require(state['queueEmpty'] is False, stage + ' missing undo record')
    require(states[finish]['nextUndo'] == 'mtkCutPoint' and states[finish]['queueEmpty'] is False,
            'Missing mtkCutPoint boundary')
    require(states['initial']['queueEmpty'] is True, 'Setup history not empty')
    for stage in (['undo1', 'post-undo-Q'] if cancel else [phases[-1]]):
        final = states[stage]
        require(final['queueEmpty'] is True and final['nextRedo'] == 'mtkCutPoint'
                and final['nextUndo'] == '', stage + ' undo boundary')
    report.update(landed=[] if cancel else ref[True][-3:], qSelection=None if cancel else states[q]['selection'],
                  selectionAfterFinish=states[finish]['selection'], cutOnCopy=control,
                  oneUndoRestoresBoth=not control and not cancel, undoSteps=2 if control else 1)


def check(root, expect):
    report = dict(directory=root.name, evidence=False, process={'valid': False})
    try:
        logs = [json.loads(line) for line in (root / 'events.jsonl').read_text('utf8').splitlines()]
        report['process'] = process(root, logs)
        verify(root, read(root / 'result.json'), logs, expect, report)
        report['evidence'] = True
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError) as error:
        report['error'] = str(error)
        return report, 1
    return report, 0 if report['process']['valid'] else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directories', type=Path, nargs='+')
    parser.add_argument('--expect', choices=('direct', 'control', 'single', 'repeat', 'cancel'), default='direct')
    args = parser.parse_args()
    codes = set()
    for root in args.directories:
        report, code = check(root.resolve(), args.expect)
        print(json.dumps(report, ensure_ascii=False))
        codes.add(code)
    return 1 if 1 in codes else 2 if 2 in codes else 0


if __name__ == '__main__':
    raise SystemExit(main())
