# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare existing Maya polySplit and AxisMeld Knife evidence. Never load either host."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import dist, isfinite
from pathlib import Path


LIMIT = .025
DOMAINS = ('POINT', 'EDGE', 'FACE')
GROUPS = {
    'Left corners': ('LeftCorners', 'POINT'),
    'Left side': ('LeftBoundary', 'EDGE'),
    'Bottom': ('BottomEdge', 'EDGE'),
    'Left plate': ('LeftFace', 'FACE'),
    'Island POINT': ('RightPoint', 'POINT'),
    'Island EDGE': ('RightEdge', 'EDGE'),
    'Island FACE': ('RightFace', 'FACE'),
}
SEAM_GROUPS = {
    'Seam ends': ('SeamEnds', 'POINT'),
    'Seam': ('Seam', 'EDGE'),
    'Panel A': ('PanelA', 'FACE'),
    'Panel B': ('PanelB', 'FACE'),
}
# E = edge with a directed fraction, F = point on a face. Each string is one command.
MODES = {
    'parallel-bends': ('EFE', 'EFE'),
    'cross-bend': ('EFEFE',),
    'mixed-bends': ('EE', 'EFE', 'EE'),
    'mixed-seam': ('EFEE',),
    'junction': ('EFE', 'EE', 'EE'),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def point(p):
    require(len(p) == 3 and all(type(v) in (int, float) and isfinite(v) for v in p), 'invalid point')
    return tuple(p)


def ring(seq):
    # Rotate, never reflect. For a pair this also ignores edge endpoint order.
    loop = tuple(seq)
    require(loop and len(set(loop)) == len(loop), 'empty or degenerate element')
    return min(loop[i:] + loop[:i] for i in range(len(loop)))


def boundary(loop):
    return {ring(pair) for pair in zip(loop, loop[1:] + loop[:1])}


def signed(loop):
    return sum(a[0]*b[1] - a[1]*b[0] for a, b in zip(loop, loop[1:] + loop[:1])) / 2


def distinct(values):
    result = list(values)
    require(len(set(result)) == len(result), 'duplicate component')
    return set(result)


def maya_geometry(data):
    mesh = data['mesh']
    points = list(map(point, mesh['points']))
    distinct(points)
    shapes = dict(POINT=[(p,) for p in points], EDGE=[ring(points[i] for i in e) for e in mesh['edges']],
                  FACE=[ring(points[i] for i in f) for f in mesh['faces']])
    for parts in shapes.values():
        distinct(parts)
    require(len(mesh['signedAreas']) == len(shapes['FACE']) and
            all(a > 0 and abs(a - signed(f)) < 1e-6 for f, a in zip(shapes['FACE'], mesh['signedAreas'])) and
            abs(sum(mesh['signedAreas']) - 12.5) < 1e-4, 'Maya winding or area')
    require({edge for loop in shapes['FACE'] for edge in boundary(loop)} == set(shapes['EDGE']),
            'Maya boundary')
    return points, shapes


def maya_members(data, shapes, catalog):
    require(set(data['sets']) == {name for name, _ in catalog.values()}, 'incomplete Maya sets')
    members = {}
    for label, (name, domain) in catalog.items():
        row = data['sets'][name]
        require(row['exists'] and row['type'] == 'objectSet' and row['text'] == 'gCharacterSet', name)
        require({d for d, parts in row['geometry'].items() if parts} == {domain}, name + ' domain')
        actual = distinct(ring(map(point, part)) for part in row['geometry'][domain])
        indices = row['indices'][domain]
        code = ('vtx', 'e', 'f')[DOMAINS.index(domain)]
        expected = [f'{code}[{i}]' for i in indices]
        require(sorted(expected) == sorted(x.rsplit('.', 1)[1] for x in row['selected']) and
                all(0 <= i < len(shapes[domain]) for i in indices) and
                distinct(shapes[domain][i] for i in indices) == actual, name + ' selection')
        if domain == 'FACE':
            require(abs(sum(map(signed, actual)) - row['faceArea']) < 1e-6, name + ' area')
        members[label] = actual
    return members


def closure(domain, members, shapes):
    # Blender's selection flush can select edges between points and faces bounded by edges.
    vertices = {(v,) for part in members for v in part}
    if domain == 'POINT':
        edges = {e for e in shapes['EDGE'] if all((v,) in vertices for v in e)}
    elif domain == 'EDGE':
        edges = members
    else:
        edges = set().union(*(boundary(f) for f in members))
    faces = {f for f in shapes['FACE'] if boundary(f) <= edges}
    return dict(POINT=vertices, EDGE=edges, FACE=faces)


def pair_geometry(frame, points, shapes):
    vertices, edges, faces = [[entry[0] for entry in seq] for seq in frame['geometry'][1:]]
    mapping = {}
    errors = []
    for coords in vertices:
        p, = map(point, coords)
        hits = [q for q in points if dist(p, q) <= LIMIT]
        require(len(hits) == 1 and p not in mapping, f'missing or ambiguous vertex {p}')
        mapping[p] = hits[0]
        errors.append(dist(p, hits[0]))
    require(distinct(mapping.values()) == set(points), 'incomplete vertex pairing')
    loops = {}
    face_errors = []
    measured = []
    for coords, area in frame['faces']:
        loop = tuple(map(point, coords))
        key = frozenset(loop)
        require(key not in loops and area > 0 and abs(signed(loop) - area) <= .0001, 'Knife winding or area')
        paired = ring(mapping[p] for p in loop)
        loops[key] = paired
        face_errors.append(abs(area - signed(paired)))
        measured.append(area)
    require(distinct(loops.values()) == set(shapes['FACE']) and abs(sum(measured) - 12.5) <= .0001,
            'oriented face loops or total area')

    def element(domain, coords):
        # Knife serializes unordered member keys. Recover winding only from the audited face table.
        part = tuple(map(point, coords))
        require(len(set(part)) == len(part), 'degenerate member')
        if domain == 'FACE':
            return loops[frozenset(part)]
        return ring(mapping[p] for p in part)

    for domain, rows in (('EDGE', edges), ('FACE', faces)):
        require(distinct(element(domain, coords) for coords in rows) == set(shapes[domain]), domain + ' topology')
    uses = Counter(e for f in shapes['FACE'] for e in boundary(f))
    require(distinct(element('EDGE', edge) for edge in frame['cuts']) == {e for e, n in uses.items() if n == 2},
            'cut edges')
    return element, dict(maxPositionError=max(errors), maxAreaError=max(face_errors),
                         maxArea=max(measured), totalArea=sum(measured))


def compare_stage(records, reference, count, invoke, tokens, catalog):
    frame, = [r for r in records if 'geometry' in r]
    require(frame['count'] == count, 'unexpected stroke count')
    points, shapes = maya_geometry(reference)
    element, result = pair_geometry(frame, points, shapes)
    members = maya_members(reference, shapes, catalog)
    resolved = [r for r in records if 'token' in r]
    actions = [r for r in records if 'status' in r]
    require(Counter(r['name'] for r in resolved) == Counter(catalog.keys()), 'missing or duplicate group')
    require(Counter(r['name'] for r in actions) == (Counter(catalog.keys()) if invoke else Counter()),
            'missing or extra selection actions')
    result['groups'] = groups = {}
    for row in resolved:
        name = row['name']
        maya_name, domain = catalog[name]
        require(row['domain'] == domain and row['token'] and tokens.setdefault(name, row['token']) == row['token'],
                'changed domain or token ' + name)
        actual = row.get('resolved', {})
        parts = distinct(element(domain, coords) for coords in actual.get(domain, ()))
        ok = (row['correct'] is True and 'rejected' not in row and row.get('outcome', 'exact') == 'exact' and
              set(actual) == {domain} and parts == members[name])
        groups[name] = dict(maya=maya_name, domain=domain, membersMatch=ok, count=len(parts),
                            missing=sorted(members[name] - parts), extra=sorted(parts - members[name]))
        if not ok:
            groups[name]['reason'] = row.get('rejected', row.get('outcome', 'wrong members'))
    require(len(set(tokens.values())) == len(catalog), 'ambiguous group token')
    for action in actions:
        name = action['name']
        domain = catalog[name][1]
        wanted = closure(domain, members[name], shapes)
        selected = action['selection']
        actual = selected['selected']
        matches = {d: distinct(element(d, part) for part in actual[d]) == wanted[d] for d in DOMAINS}
        active = selected['history'][-1] if selected['history'] else None
        ok = (action['status'] == ['FINISHED'] and action['correct'] is True and
              action.get('outcome', 'exact') == 'exact' and all(matches.values()) and
              selected['object'] == 'TwoPlates' and selected['mode'] == [d == domain for d in DOMAINS] and
              bool(active) and element(domain, active) in members[name] and
              selected['face'] == (active if domain == 'FACE' else None))
        groups[name].update(selectionMatch=ok, closure=matches, status=action['status'],
                            outcome=action.get('outcome', 'exact' if ok else 'failed'))
    result['passed'] = all(g['membersMatch'] and g.get('selectionMatch', True) for g in groups.values())
    return result


def compare(maya, knife, report, requested=None):
    def load(root, filename, lines=False):
        data = (root / filename).read_bytes()
        report['hashes'][('maya/' if root == maya else 'knife/') + filename] = sha256(data).hexdigest()
        return [json.loads(line) for line in data.splitlines()] if lines else json.loads(data)

    m, k = load(maya, 'result.json'), load(knife, 'result.json')
    require(m['passed'] is True and m['api'] == 20260200, 'Maya did not pass')
    require(set(m['stages']) == {'seed', 'ma', 'mb'} and all(
        s['returncode'] == s['foreground'] == 0 and s['samples'] > 0 for s in m['stages'].values()), 'Maya stages')
    require(k['returncode'] == k['foreground'] == k['reopenCode'] == 0 and k['samples'] > 0, 'Knife stages')
    mode = m.get('mode', 'bend' if 'bend' in m else 'straight')
    report.update(mode=mode, knifePassed=k['passed'], differences=k['differences'])
    require(mode in (*MODES, 'bend', 'straight') and requested in (None, mode), 'unexpected Maya mode')
    require(k.get('mode') == m.get('mode'), 'Knife mode differs from Maya')
    n = len(MODES[mode]) if mode in MODES else (1 if mode == 'bend' else 2)
    catalog = {**GROUPS, **SEAM_GROUPS} if mode in ('cross-bend', 'mixed-seam') else GROUPS
    if mode in MODES:
        require(len(m['strokes']) == n and 'bend' not in m, 'Maya stroke count')
        for i, stroke in enumerate(m['strokes'], 1):
            command = load(maya, f'seed/cut{i}.json')
            pattern = MODES[mode][i - 1]
            flag = 'ep' if pattern == 'EE' else 'insertpoint'
            require(command['mode'] == mode and command['stroke'] == stroke and
                    set(command).intersection({'ep', 'insertpoint'}) == {flag} and
                    len(command[flag]) == len(stroke) == len(pattern) and
                    len(command['hits']) == pattern.count('E'), 'unexpected polySplit input')
            hits = iter(command['hits'])
            for slot, (kind, entry, target) in enumerate(zip(pattern, command[flag], stroke)):
                if kind == 'F':
                    require(entry[1:] == target, 'incorrect polySplit face point')
                    continue
                hit = next(hits)
                fraction = hit['fraction']
                require(entry == [hit['edge'], fraction] and target == hit['requested'],
                        'incorrect polySplit edge hit')
                if mode == 'junction' and (i, slot) in ((2, 1), (3, 0)):
                    before = load(maya, f'seed/step{i-1}.json')['mesh']
                    reused = hit['reuseVertex']
                    require(fraction in (0, 1) and type(reused) is int and 0 <= reused < len(before['points']) and
                            hit['vertices'] == before['edges'][hit['edge']] and
                            hit['vertices'][int(fraction)] == reused and
                            target == m['strokes'][0][1] and
                            dist(point(before['points'][reused]), point(target)) <= 1e-5,
                            'cut must reuse the original bend vertex')
                else:
                    require(0 < fraction < 1 and 'reuseVertex' not in hit, 'expected an interior edge hit')
                interpolated = [a + fraction * (b - a) for a, b in zip(hit['start'], hit['end'])]
                require(dist(point(interpolated), point(target)) <= 1e-5, 'incorrect polySplit edge direction')
    require(set(m['files']) == {f'step{i}.{ext}' for i in range(1, n+1) for ext in ('ma', 'mb')}, 'Maya files')
    for name, digest in m['files'].items():
        require(sha256((maya / name).read_bytes()).hexdigest() == digest, 'changed ' + name)
    report['hashes']['knife/knife.blend'] = sha256((knife / 'knife.blend').read_bytes()).hexdigest()
    window = load(knife, 'members.jsonl', True)
    reopen = load(knife, 'reopen/members.jsonl', True)
    if mode in MODES:
        require(all(r.get('mode') == mode for r in window + reopen), 'mixed Knife modes')
    require(k['differences'] == load(knife, 'differences.json') + load(knife, 'reopen/differences.json'),
            'inconsistent Knife status')
    stages = [('before', 0), ('ready', 0)] + [(f'cut-{i}', i) for i in range(1, n+1)]
    stages += [(f'undo-{i}', i) for i in reversed(range(n))] + [(f'redo-{i}', i) for i in range(1, n+1)]
    require(list(dict.fromkeys(r['stage'] for r in window if r['stage'] != 'geometry')) == [s for s, _ in stages]
            and {r['stage'] for r in reopen} - {'geometry'} == {'reopen'}, 'incomplete Knife evidence')
    tokens = {}
    for stage, count in stages + [('reopen', n)]:
        rows = [r for r in (reopen if stage == 'reopen' else window) if r['stage'] == stage]
        # Every cut also has two independent Maya reopens. Compare both to the same Knife checkpoint.
        sources = ['seed', 'ma', 'mb'] if count and stage.startswith(('cut-', 'reopen')) else ['seed']
        references = {}
        for source in sources:
            reference = load(maya, f'{source}/step{count}.json')
            if mode in MODES:
                require(reference.get('mode') == mode, 'mixed Maya modes')
                require(sum(kind == 'polySplit' for _, kind in reference['history']) == count,
                        'unexpected polySplit history')
            try:
                invoke = stage in ('before', f'redo-{n}', 'reopen')
                references[source] = compare_stage(rows, reference, count, invoke, tokens, catalog)
            except (ValueError, TypeError, IndexError, KeyError) as exc:
                # A topology mismatch rules out member comparison here. Keep other checkpoints.
                references[source] = dict(passed=False, error=str(exc))
        report['stages'][stage] = references
    results = [entry for entries in report['stages'].values() for entry in entries.values()]
    for key in ('maxPositionError', 'maxAreaError', 'maxArea'):
        report[key] = max((r[key] for r in results if key in r), default=None)
    report['passed'] = k['passed'] is True and not k['differences'] and all(r['passed'] for r in results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('maya', 'knife', 'output'):
        parser.add_argument('--' + arg, type=Path, required=True)
    modes = parser.add_mutually_exclusive_group()
    for mode in MODES:
        modes.add_argument('--' + mode, dest='mode', action='store_const', const=mode)
    args = parser.parse_args()
    report = dict(passed=False, limit=LIMIT, hashes={}, stages={})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf8') as stream:
        try:
            compare(args.maya.resolve(strict=True), args.knife.resolve(strict=True), report, args.mode)
        except (OSError, ValueError, TypeError, IndexError, KeyError) as exc:
            report['error'] = str(exc)
        json.dump(report, stream, ensure_ascii=False, allow_nan=False, indent=2)
    print('CUT_PARITY', report['passed'], report.get('error', ''), args.output)
    if not report['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
