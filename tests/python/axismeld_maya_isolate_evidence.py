"""Offline audit of an existing Maya selection probe. Never launch Maya or change the evidence."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from uuid import UUID

DOMAINS = {'face': ('f', 15, 7), 'edge': ('e', 38, 15), 'point': ('vtx', 24, 14)}
CLOSURES = {
    'face': ([7], [15, 16, 18, 26], [8, 9, 14, 15]),
    'edge': ([1, 2, 3, 6, 7, 8], [2, 3, 4, 5, 6, 7, 9, 13, 14, 15, 16, 17, 18, 20, 24, 26, 28],
             [1, 2, 3, 4, 7, 8, 9, 10, 13, 14, 15, 16]),
    'point': ([6, 7, 11, 12], [13, 14, 15, 16, 18, 24, 25, 26, 27, 29, 34, 35],
              [7, 8, 9, 13, 14, 15, 19, 20, 21]),
}
COMMANDS = ('SelectAll', 'InvertSelection', 'select-all')
VIEW = 'View Selected'
OBJECTS = ['|Control', '|Patch']


def require(ok, where):
    if not ok:
        raise ValueError(where)


def paths(domain, indices):
    return sorted(f'|Patch.{DOMAINS[domain][0]}[{i}]' for i in indices)


def filtered(raw):
    if raw is None:
        return None
    out = []
    for item in raw:
        match = re.fullmatch(r'Patch\.f\[(\d+)(?::(\d+))?\]', item)
        require(match, f'filtered entry {item}')
        lo, hi = int(match[1]), int(match[2] or match[1])
        require(0 <= lo <= hi < 15, 'filtered bounds')
        out.extend(range(lo, hi + 1))
    return sorted(out)


class Trace:
    def __init__(self, events, data):
        self.p, self.o = data['primary'], data['other']
        require(self.p != self.o, 'panels')
        times = [e['time'] for e in events]
        require(times == sorted(times), 'event order')
        kinds = {'startup', 'commands', 'state', 'click', 'signal', 'checks', 'command', 'shutdown', 'quit-pending'}
        self.rows = iter(e for e in events if e['kind'] in kinds)
        require(self.take('startup', 'startup')['api'] == 20260200, 'Maya API')
        self.take('commands', 'fixtures', data['commands'])

    def take(self, kind, step, expected=None):
        event = next(self.rows, {})
        require((event.get('kind'), event.get('step')) == (kind, step), f'{step} missing {kind}')
        if expected is not None:
            payload = {k: v for k, v in event.items() if k not in ('kind', 'step', 'time')}
            require(payload == expected, f'{step} {kind} payload')
        return event

    def click(self, step, action):
        for kind in ('click', 'signal'):
            e = self.take(kind, step)
            require(e['panel'] == self.p and e['text'] == action, step)
        require(type(e['checked']) is bool, step)
        return e['checked']

    def state(self, step, s, domain, indices, on, objects=None):
        self.take('state', step, s)
        require(s['focus'] == self.p and s['componentMode'] and not s['objectMode'], step + ' focus')
        require(s['mask'] == {k: k == domain for k in DOMAINS}, step + ' mask')
        require(s['visibility'] == {'Control': True, 'Patch': True}, step + ' visibility')
        require(s['selection'] == (objects or paths(domain, indices)), step + ' selection')
        owners = {'components': {} if objects else {'|Patch': {domain: indices}}, 'objects': objects or [], 'other': []}
        require(s['byOwner'] == owners, step + ' classification')
        require(s['panels'][self.o] == dict(on=False, node=None, members=[], filtered=None), step + ' secondary')
        panel = s['panels'][self.p]
        require(panel['on'] is on, step + ' isolate')
        if not on:
            require(not panel['members'] and not panel['node'], step + ' residual members')
        return panel


def compare(trace, domain, name, case):
    _, size, seed = DOMAINS[domain]
    prefix = f'{domain}-{name}-'
    ref = {kind: paths(kind, ids) for kind, ids in zip(DOMAINS, CLOSURES[domain])}
    require(case['reference'] == ref and case['exitBy'] == VIEW, prefix + 'reference')
    inside = set(ref[domain])
    summary = {}
    api = name == 'select-all'
    ids = [i for i in range(size) if name != 'InvertSelection' or i != seed]

    def after(step, state, isolated, counts, key):
        objects = None
        if api:
            objects = OBJECTS
            if isolated:
                extra = [x for x in state['selection'] if x not in OBJECTS]
                require(all(re.fullmatch(r'groupId\d+', x) for x in extra), step + ' extra nodes')
                objects = sorted(OBJECTS + extra)
        panel = trace.state(step, state, domain, ids, isolated, objects)
        if isolated:
            require(panel == case['on']['panels'][trace.p], step + ' changed scope')
        selection = state['selection']
        split = {'inside': [x for x in selection if x in inside], 'outside': [x for x in selection if x not in inside]}
        require(split == counts, step + ' component coverage')
        summary[key] = objects or dict(total=len(selection), outside=len(split['outside']))

    trace.state(prefix + 'before', case['before'], domain, [seed], False)
    require(trace.click(prefix + 'on', VIEW), prefix + 'on signal')
    panel = trace.state(prefix + 'on', case['on'], domain, [seed], True)
    require(panel['members'] == ref['face'] and filtered(panel['filtered']) == CLOSURES[domain][0], prefix + 'faces')
    for branch in ('isolated', 'control'):
        active = branch == 'isolated'
        step, run = prefix + branch, case[branch]
        if not active:
            require(not trace.click(prefix + 'off', VIEW), prefix + 'off signal')
            after(prefix + 'off', case['off'], False, case['afterExitVsIsolatedTopology'], 'after_exit')
            trace.state(step, case['reset'], domain, [seed], False)
        require(run['status'] == 'completed' and run['before'] == case['on' if active else 'reset'], step)
        trace.state(step, run['before'], domain, [seed], active)
        trace.take('command', step, dict(name=name, route='api' if api else 'runtime'))
        after(step, run['after'], active, run['vsIsolatedTopology'], branch)
    return summary


def union(trace, data):
    targets = {'SetA': paths('face', [6, 7]), 'SetB': paths('face', [7, 8])}
    require(data['status'] == 'observed' and data['manual'] == '|Patch.f[0]' and data['targets'] == targets, 'targets')
    groups = data['groups']
    require({k: v['members'] for k, v in groups.items()} == targets, 'bookmark members')
    require(len({UUID(v['uuid']) for v in groups.values()}) == 2, 'bookmark identity')
    trace.state('union-fixtures', data['before'], 'face', [0], False)
    actions = [VIEW, 'SetA', 'SetB', 'SetA', 'SetB']
    require([s['action'] for s in data['steps']] == actions, 'action order')
    steps, wanted = [], set()
    for i, row in enumerate(data['steps']):
        action = actions[i]
        label = f'union-{i}-{action}'
        signal = trace.click(label, action)
        if i:
            wanted.symmetric_difference_update([action])
        panel = trace.state(label, row['state'], 'face', [0], True)
        checked = []
        for view in (trace.p, trace.o):
            buttons = row['checks'][view]
            trace.take('checks', f'union-{i}-checks-{view}', dict(panel=view, action=action, checks=buttons))
            require(buttons.keys() == targets.keys(), label)
            for key, button in buttons.items():
                require(button['checkable'] and button['enabled'] and type(button['checked']) is bool, label)
                if button['checked']:
                    require(view == trace.p, label + ' secondary checked')
                    checked.append(key)
        actual = filtered(panel['filtered'])
        expected = sorted({x for key in wanted for x in targets[key]}) or [data['manual']]
        matches = set(checked) == wanted and actual is not None and paths('face', actual) == expected
        expected_signal = action == VIEW or action in wanted
        steps.append(dict(step=i + 1, action=action, signal=signal, checked=sorted(checked),
                          filtered=panel['filtered'], faces=actual, expected=sorted(wanted),
                          expected_faces=expected, matches=matches, signal_matches_plan=signal == expected_signal))
    mismatch = [s['step'] for s in steps if not s['matches']]
    proof = [s['step'] for s in steps if s['checked'] == sorted(targets) and s['faces'] == [6, 7, 8]]
    return dict(steps=steps, union_observed=bool(proof), union_steps=proof,
                first_B_unchecked_null=not steps[2]['checked'] and steps[2]['filtered'] is None,
                full_sequence_matches=not mismatch, mismatched_steps=mismatch)


def termination(trace, receipt):
    rest = list(trace.rows)
    require(rest and rest[0]['kind'] == 'shutdown' and all(e['kind'] == 'quit-pending' for e in rest[1:]),
            'unexpected events or missing shutdown')
    pending = [dict(seconds=round(e['time'] - rest[0]['time'], 3), modal=e['modal'], checksum=e['checksum'])
               for e in rest[1:]]
    if receipt is None:
        status = 'unknown_no_receipt'
    elif receipt.get('error'):
        status = 'timeout' if receipt['error'].strip().endswith('RuntimeError: GUI timed out') else 'launcher_error'
    elif receipt.get('returncode') == 0 and receipt.get('samples', 0) > 0 and receipt.get('foreground') is False:
        status = 'clean_exit'
    else:
        status = 'unconfirmed_or_failed'
    return dict(shutdown_requested=True, pending=pending, checksum_dialog_observed=any(
        e['checksum'] and e['modal'] == 'QDialog' for e in rest), checksum_accepted=None,
        launcher_status=status, returncode=(receipt or {}).get('returncode'))


def verify(data, progress, events, receipt):
    require(data == progress and data['selection'] == 'observed', 'result/progress')
    trace = Trace(events, data)
    for name in COMMANDS:
        cmd = data['commands'][name]
        api = name == 'select-all'
        require(cmd['available'] and cmd['route'] == ('api' if api else 'runtime') and
                cmd['call'] == ('maya.cmds.select(all=True)' if api else name), name)
        if not api:
            require(re.fullmatch('[0-9a-f]{64}', cmd['sha256']), name + ' digest')
    cases = {}
    for domain, (_, _, seed) in DOMAINS.items():
        require(data['seeds'][domain] == paths(domain, [seed])[0], domain)
        cases[domain] = {name: compare(trace, domain, name, data['cases'][domain][name]) for name in COMMANDS}
    return dict(primary=trace.p, secondary=trace.o, events=Counter(e['kind'] for e in events), cases=cases,
                commands=data['commands'], seeds=data['seeds'], secondary_unchanged=True,
                face_union=union(trace, data['faceUnion']), exit=termination(trace, receipt))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', '--evidence', required=True, type=Path, help='existing probe output (read-only)')
    folder = parser.parse_args().output
    hashes = {}

    def read(name):
        raw = (folder / name).read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        text = raw.decode('utf-8-sig')
        return [json.loads(line) for line in text.splitlines()] if name.endswith('.jsonl') else json.loads(text)

    try:
        report = verify(read('result.json'), read('progress.json'), read('events.jsonl'),
                        read('launcher.json') if (folder / 'launcher.json').exists() else None)
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        parser.exit(1, f'Evidence error: {error}\n')
    print(json.dumps(dict(report, sha256=hashes), indent=2))


if __name__ == '__main__':
    main()
