# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check a Maya workspace stroke without launching Maya."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import uuid


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(check, root, fixtures, data, logs):
    require(data == check.read(root / 'progress.json') and 'failure' not in data, 'Incomplete result')
    for key, script in [('script', 'workspace'), ('baseScript', 'duplicate')]:
        require(data[key] == digest(fixtures / ('axismeld_maya_knife_' + script + '.py')), key)
    require(data['api'] == 20260200 and data['hotkeys'] == 'Maya_Default' and data['toolkit'] is True and
            data['workspace'] == data['duplicate'] == 'observed' and data['scenario'] == 'workspace' and
            data['mode'] == 'direct' and data['sentDuplicate'] is False and data['cutFace'] is True and
            data['finishAfter'] is data['exactEdge'] is False, 'Wrong experiment')
    check.check_hover(data)
    phases = ['tool', *check.POINTS, 'preview', 'after-Q']
    stages = ['initial', *phases[:-1], 'away', 'returned', 'focused', 'after-Q']
    require(list(data['states']) == stages and [e['phase'] for e in data['events']] == phases, 'Stage order')
    expected = [('state', 'initial'), ('hover', 'center')]
    for phase in phases:
        if phase == 'after-Q':
            expected += [('switch', 'away'), ('state', 'away'), ('switch', 'returned'),
                         ('state', 'returned'), ('state', 'focused')]
        expected.append(('input', phase))
        if phase in check.POINTS + ['preview']:
            expected.append(('hover', phase))
        expected += [('action', phase), ('state', phase)]
    times = [e['time'] for e in logs]
    require(all(math.isfinite(t) for t in times) and times == sorted(times), 'Event time')
    require([(e['kind'], e['step']) for e in logs if e['kind'] not in
             ('layout', 'scheduled', 'shutdown', 'quit-pending')] == expected, 'Event order')
    for kind, rows in [('action', data['events']), ('hover', data['hover'])]:
        require([{k: v for k, v in e.items() if k not in ('kind', 'step', 'time')}
                 for e in logs if e['kind'] == kind] == rows, kind + ' log mismatch')
    require(all(e['phase'] == e['step'] for e in logs if e['kind'] == 'input'), 'Input phase')
    a, b = 'General', 'Modeling - Standard'
    require([(e['old'], e['target']) for e in logs if e['kind'] == 'switch'] == [(a, b), (b, a)], 'Switch')
    for event in data['events']:
        p = event['phase']
        commands = event['commands']
        require(not event.get('truncated') and not any(c.startswith('duplicate') for c in commands), p)
        cuts = [c for c in commands if c.startswith('dR_multiCut')]
        require(cuts == (['dR_multiCutPointCmd;'] if p in check.POINTS + ['after-Q'] else []), p + ' points')
        splits = [c for c in commands if c.startswith('polySplit ')]
        if p == 'after-Q':
            require(event['key'] == dict(letter='Q', ctrl=False) and len(splits) == 1 and
                    '"|Patch|PatchShape"' in splits[0] and commands.index(splits[0]) < commands.index(cuts[0]) <
                    commands.index('setToolTo "selectSuperContext";'), 'Q commit')
        else:
            require(not splits and 'key' not in event, 'Unexpected early input')
    states = data['states']
    initial = states['initial']
    pair, = check.visible(initial)
    original = initial['shapes']['|Patch|PatchShape']
    workspaces = {'preview': a, 'away': b, 'returned': a, 'focused': a, 'after-Q': a}
    for e in logs:
        if e['kind'] != 'state':
            continue
        p = e['step']
        row = states[p]
        cut = p == 'after-Q'
        require(all(row[k] == e[k] for k in ('selection', 'tool', 'panel', 'focus', 'masks', 'components',
                                            'objects', 'nextUndo', 'nextRedo', 'highlighted')), p + ' state log')
        require(row['components'] is True and row['masks']['polymeshFace'] is True and
                row['selection'] == ([] if cut else ['|Patch.f[0]']) and
                row['tool'] == ('selectSuperContext' if cut or p == 'initial' else 'nexMultiCutCtx1'), p + ' tool')
        if p in workspaces:
            require(row['workspace'] == workspaces[p] and row['geometry'] == ('bend' if cut else 'original'), p)
        if p in ('away', 'returned'):
            layouts = [l for l in logs if l['kind'] == 'layout' and l['step'] == p and l['time'] <= e['time']]
            require(layouts[-1]['repeats'] >= 4 and row['panel'] in row['visiblePanels'] and
                    layouts[-1]['panels'][row['panel']]['visible'] is True, p + ' stable')
        else:
            image = root / (p + '.png')
            require(image.read_bytes().startswith(b'\x89PNG\r\n\x1a\n') and
                    row['image'] == dict(file=image.name, sha256=digest(image)), p + ' screenshot')
        require(row['panel'] == data['panel'] and (p != 'focused' or row['focus'] == 'QmayaGLWidget'), p + ' focus')
        shapes = row['shapes']
        require(shapes.keys() == e['shapes'].keys() and len(shapes) == 1 + int(cut), p + ' shapes')
        for path, shape in shapes.items():
            require(all(shape[k] == e['shapes'][path][k] for k in
                        ('transform', 'uuid', 'vertices', 'edges', 'faces', 'intermediate')), p + ' identity log')
        require(set(check.visible(row)) == {pair}, p + ' UUID')
        shape = shapes['|Patch|PatchShape']
        require(not shape['intermediate'] and check.check_mesh(shape, cut, p)[:7] == original['points'], p + ' points')
        if cut:
            history, = [s for s in shapes.values() if s['intermediate']]
            require(history['transform'] == original['transform'] and str(uuid.UUID(history['uuid'])) not in pair and
                    check.check_mesh(history, False, p) == original['points'], p + ' history')
        else:
            require(shape == original, p + ' premature change')
    return dict(identity=pair, committedAt='after-Q', counts=[10, 11, 3])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    import axismeld_maya_knife_check as check
    root = args.root
    report = dict(behavior=False, process=dict(valid=False))
    try:
        logs = [json.loads(line) for line in (root / 'events.jsonl').read_text(encoding='utf8').splitlines()]
        report['process'] = check.process(root, logs)
        if report['process']['valid']:
            final = [i for i, e in enumerate(logs) if e['kind'] == 'state' and e['step'] == 'after-Q']
            shutdown = [i for i, e in enumerate(logs) if e['kind'] == 'shutdown']
            if len(final) != 1 or not shutdown or shutdown[0] <= final[0]:
                report['process'] = dict(valid=False, reason='invalid shutdown order')
            receipt = check.read(root / 'launcher.json')
            if not all(type(receipt[k]) is int for k in ('returncode', 'foreground', 'samples')):
                report['process'] = dict(valid=False, reason='incorrect counter types')
        report.update(verify(check, root, args.fixtures, check.read(root / 'result.json'), logs))
        report['behavior'] = True
    except (ValueError, KeyError, IndexError, TypeError, OSError, AttributeError) as exc:
        report['error'] = str(exc)
    print(json.dumps(report, ensure_ascii=False))
    return 1 if not report['behavior'] else 0 if report['process']['valid'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
