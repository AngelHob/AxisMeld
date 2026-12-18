# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Audit seven workspace handoffs without launching a host. --fixtures must be trusted."""
import argparse
import ast
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
import sys
import zlib


CASES = ('workspace-preview', 'workspace-duplicate', 'destination', 'pin', 'ambiguous',
         'preset-cached', 'preset-fresh')
KNIFE = 'MESH_OT_knife_tool'
PAIR = 'REQUEST ARRIVED '
FLOW = {
    'workspace': PAIR * 4 + 'AWAY ' + PAIR + 'CONTINUE RESOLVED',
    'preset': 'STABLE REQUEST STABLE BOUNDARY REQUEST STABLE BOUNDARY CONTINUE CONTINUE',
    'ambiguous': 'DESTINATION ' + PAIR * 3 + 'REQUEST_BLOCK DISPATCH ' + PAIR,
    'pin': 'PAGE PAGE ' + (PAIR + 'PAGE ') * 3 + 'REQUEST_BLOCK DISPATCH ' + (PAIR + 'PAGE ') * 2,
    'destination': (PAIR + 'PROJECTION ') * 2 + 'DISPLACEMENT ' + PAIR + 'PROJECTION ' +
                   'MOVE ' * 5 + PAIR + 'PROJECTION PROJECTION MOVE PROJECTION MOVE MOVE',
}
IMAGES = {'workspace': 'before returned', 'destination': 'duplicate destination continued finish-Q',
          'preset': 'duplicate away returned finish-Q undo'}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def plan(key):
    route, _, case = key.partition('-')
    stages = ['ready']
    if case != 'fresh':
        if key != 'pin':
            stages.append('preflight-away')
        stages.append('preflight-return')
    stages.extend(['anchor', 'preview'])
    if case != 'preview':
        stages.append('duplicate')
    stages.extend({
        'workspace': 'away returned finish-Q undo redo',
        'preset': 'away returned finish-Q undo',
        'pin': 'blocked finish-Q after-Q-return',
        'ambiguous': 'blocked finish-Q after-Q-away undo',
        'destination': 'destination point4 point5 continued finish-Q undo redo',
    }[route].split())
    return stages


def check_states(key, states, histories, progress, mesh_proof):
    names = plan(key)
    preset = key.startswith('preset-')
    preview = key == 'workspace-preview'
    first, other = histories[0], (progress[1] if key == 'pin' else
                                  histories[names.index('away' if preset else 'preflight-away')])
    layouts = first['layout'], other['layout']
    need(all(len(row) == 6 and all(type(x) is int and x > 0 for x in row) for row in layouts)
         and all(a != b for a, b in zip(*layouts)) and first['workspace'] != other['workspace'], 'layouts')
    initial = [['Original', 'GLOBAL_UNDO', False]]
    hidden = [['MemFile Internal (pre)', 'GLOBAL_UNDO', True]]
    anchor = initial + ([] if key == 'preset-fresh' else hidden) + [
        ['Knife preset anchor' if preset else 'Knife workspace anchor', 'EDIT_MESH', False]]
    final = anchor + ([] if preview else hidden) + [['Knife Topology Tool', 'EDIT_MESH', False]]
    ids = states[names.index('preview' if preview else 'duplicate')]['ids']
    values = [v for pair in ids.values() for v in pair]
    need(len(set(values)) == len(values) == 2 * len(ids) and
         all(type(v) is int and v > 0 for v in values), 'object and data IDs')
    for i, (stage, state, h) in enumerate(zip(names, states, histories, strict=True)):
        target = (stage in ('preflight-away', 'away', 'after-Q-away') or
                  (key == 'ambiguous' and stage == 'undo') or
                  (key == 'destination' and i >= names.index('destination')))
        pre = i < names.index('anchor')
        finished = i >= names.index('finish-Q')
        cut = finished and stage != 'undo'
        pending = i >= names.index('preview') and not finished
        copied = not preview and i >= names.index('duplicate') and stage != 'undo'
        modal = [KNIFE] if pending else []
        steps = initial if pre else final if finished else anchor
        active = len(final if cut else initial if pre else anchor) - 1
        need(state['stage'] == h['stage'] == stage and h['layout'] == layouts[target] and
             h['workspace'] == (other if target else first)['workspace'] and
             h['window'] == first['window'] and h['scene'] == first['scene'] and
             (stage in ('undo', 'redo') or h['layer'] == first['layer']), stage + ' context')
        need(h['steps'] == steps and h['active'] == active and
             h['visible'] == [s[0] for s in steps[:active+1] if not s[2]] and
             h['undo'] is (not pre and not pending) and h['redo'] is (stage == 'undo') and
             h['history'] is (not pending), stage + ' stack')
        if preset:
            owner = histories[names.index('preview')]['operators']
            need(len(owner) == 1 and owner[0] > 0 and h['operators'] == (owner if pending else [])
                 and h['pending'] is False and h['preset'] == ('MODELING' if target else 'GENERAL')
                 and h['menu'] == ('MODELING' if target else 'MAYA') and h['shelf'] == 'Poly Modeling'
                 and (stage == 'undo' or h['graph'] == first['graph']), stage + ' preset')
        tool = 'builtin.knife' if pending else 'builtin.select_box'
        need(state['modal'] == h['modal'] == modal and state['tool'] == tool and
             state['last'] == ([KNIFE] if cut and stage != 'redo' else []) and
             state['mode'] == h['mode'] == 'EDIT_MESH' and state['mask'] == [False, False, True] and
             state['active'] == 'Cube', stage + ' operator')
        objects = ['Cube', 'Cube.001'] if copied else ['Cube']
        need(list(state['meshes']) == objects and state['ids'] == {o: ids[o] for o in objects},
             stage + ' meshes')
        for name, obj in state['meshes'].items():
            source = name == 'Cube'
            need(obj['name'] == obj['mesh'] == name and obj['selected'] is source and
                 obj['mode'] == ('EDIT' if source else 'OBJECT') and obj['users'] == 1 and
                 obj['location'] == [0, 0, 0], stage + ' object')
            empty = cut and not preview
            mesh_proof(obj, source and cut, key == 'destination', False,
                       ('empty' if empty else 'quad') if source else None)
            if source:
                need(obj['active'] == (None if empty else [2, 0]) and
                     obj['history'] == ([] if empty else [[2, 0]]), stage + ' selection history')
    return first, other


def check_route(key, progress, first, other, keys):
    route = key.split('-')[0]
    flow = FLOW[route]
    if key == 'preset-cached':
        flow = 'STABLE REQUEST STABLE REQUEST ' + flow
    need([p['kind'] for p in progress] == flow.split(), 'progress order')

    def rows(kind):
        return [p for p in progress if p['kind'] == kind]

    a, b = first['layout'], other['layout']
    if route == 'preset':
        for i, p in enumerate(rows('STABLE')):
            need(p['layout'] == (b if i % 2 else a) and p['ticks'] >= 12 and p['draws'] >= 1
                 and p['target'] == ('MODELING' if i % 2 else 'GENERAL'), 'stable preset')
        for i, p in enumerate(rows('REQUEST')):
            need(p['source'] == (b if i % 2 else a) and p['create'] is (i == 0) and
                 p['target'] == ('GENERAL' if i % 2 else 'MODELING'), 'preset creation')
        for p, stage in zip(rows('BOUNDARY'), ['away', 'returned']):
            need(p['stage'] == stage and all(p[k] is True for k in
                 'edit elements scene operator geometry stack blocked'.split()), 'preset boundary')
        q, z = rows('CONTINUE')
        need(q['key'] == 'Q' and z['key'] == 'Ctrl+Z' and len(q['points']) == 4 and
             q['points'][0] == keys['X'] and q['points'][-1] == keys['D'] == keys['Q'] == keys['Z'],
             'preset events')
        return
    for i, (p, arrival) in enumerate(zip(rows('REQUEST'), rows('ARRIVED'), strict=True)):
        src, dest = (first, other) if i % 2 else (other, first)
        need(p['target'] == dest['workspace'] == arrival['current'] and
             p['current'] == src['workspace'] and p['uid'] == dest['layout'][0] and
             arrival['layout'] == dest['layout'], 'workspace request')
    if route == 'workspace':
        need(rows('AWAY')[0]['status'] == 'pending' and rows('CONTINUE')[0]['key'] == 'Q' and
             rows('RESOLVED')[0]['outcome'] == 'cut', 'pending handoff')
    elif route in ('ambiguous', 'pin'):
        p = rows('REQUEST_BLOCK')[0]
        need(p['source'] == a and p['target'] == b and len(p['owner']) == 1 and
             p['owner'][0][0] == KNIFE and p['owner'][0][1] > 0 and
             rows('DISPATCH')[0]['result'] == ['FINISHED'], 'blocked dispatch')
        if route == 'ambiguous':
            dst = rows('DESTINATION')[0]
            x, y = dst['areas']
            need(dst['layout'] == b and b[2:] in [x, y] and len(x) == len(y) == 4 and
                 all(u != v and min(u, v) > 0 for u, v in zip(x, y)), 'ambiguous areas')
        else:
            need(first['scene'] != other['scene'] and first['layer'] != other['layer'], 'pin scene')
            stages = 'source pin-set automatic-return preflight-away preflight-return after-Q-away after-Q-return'
            for p, stage in zip(rows('PAGE'), stages.split(), strict=True):
                pinned = stage in ('pin-set', 'preflight-away', 'after-Q-away')
                target = other if pinned else first
                objects = ['Camera', 'Cube', 'Light'] + (['Cube.001'] if stage == 'after-Q-return' else [])
                need(p['stage'] == stage and p['pinned'] is pinned and p['modal'] == [] and
                     p['windowScene'] == p['scene'] == target['scene'] and p['layer'] == target['layer']
                     and p['workspace'] == target['workspace'] and p['layout'] == target['layout'] and
                     p['mode'] == ('EDIT_MESH' if stage in ('preflight-return', 'after-Q-return') else 'OBJECT')
                     and p['objects'] == ([] if pinned else sorted(objects)), 'page ' + stage)
    else:
        projections = rows('PROJECTION')
        start, end = (p['pixels'] for p in projections[:2])
        for i, p in enumerate(projections):
            need(p['stage'] == 'ready preflight-away preflight-return destination before-4 before-5'.split()[i]
                 and p['layout'] == (a if i in (0, 2) else b) and len(p['pixels']) == 12 and
                 p['pixels'] == (start if i in (0, 2) else end), 'projection')
        distances = [math.dist(start[i], end[i]) for i in (-2, -1)]
        need(distances == rows('DISPLACEMENT')[0]['pixels'] and min(distances) >= 40, 'displacement')
        moves = rows('MOVE')
        need([m['xy'] for m in moves] == [[-2, 0], [-2, 0], [0, .55], [2, 0], [0, -2],
                                         [.65, -.5], [-.7, -2], [-1.4, 2]] and
             [m['layout'] for m in moves] == [a]*5 + [b]*3 and
             [m['pixel'] for m in moves] == [keys['X']] + start[7:10] + [keys['D']] + end[-2:] +
             [keys['Q']] and keys['Q'] == keys['Z'] == keys['Y'], 'destination pointer')


def check_log(key, log, states, histories, progress):
    route = key.split('-')[0]
    need(log.rstrip().endswith('Blender quit') and not re.search(
        r'Traceback|assert(?:ion)? failed|BLI_assert|EXCEPTION_|Not freed memory|^Error:|_FAIL',
        log, re.M | re.I), 'exit or error log')
    events, expected, keys, history, notes, markers = [], [], {}, [], [], []
    timeline = []
    kinds = set(' '.join(FLOW.values()).split())
    for line in log.splitlines():
        word, _, payload = line.partition(' ')
        if word in kinds or word.startswith(('KNIFE_', 'PIN_')):
            timeline.append(word)
        if word == 'STAGE':
            timeline.append(payload.split()[0])
        if word in kinds or word == 'WORKSPACE':
            row = json.loads(json.dumps(ast.literal_eval(payload)))
            if word == 'WORKSPACE':
                history.append(row)
                events.append(row['stage'])
            else:
                notes.append(dict(kind=word, **row))
        elif word == 'INPUT':
            name, ctrl, shift, pos = payload.split(' ', 3)
            need(ctrl == str(name != 'Q') and shift == str(name == 'X'), 'key modifiers')
            keys[name] = json.loads(pos)
            need(len(keys[name]) == 2 and all(type(n) is int and n >= 0 for n in keys[name]), 'pointer')
            events.append(name)
        elif word == 'STAGE':
            events.append(payload)
        elif word.startswith(('KNIFE_', 'PIN_')):
            markers.append(line)
    need(history == histories and progress == notes, 'log/JSONL disagreement')
    before = {'preview': 'X', 'duplicate': 'D', 'finish-Q': 'Q'}
    if route in ('destination', 'preset'):
        before['undo'] = 'Z'
    if route == 'destination':
        before['redo'] = 'Y'
    for s in states:
        if s['stage'] in before:
            expected.append(before[s['stage']])
        expected.extend([s['stage'], ' '.join(map(str, (s['stage'], s['tool'], s['modal'],
                                                      s['last'], list(s['meshes']))))])
    need(events == expected, 'events and input order')
    required = ['KNIFE_' + route.upper() + '_OK']
    if route == 'pin':
        required.insert(0, 'PIN_PREFLIGHT_OK')
    if route == 'destination':
        required.append('KNIFE_WORKSPACE_OK')
    need(markers == required, 'completion markers')
    start = 'preview' if key == 'workspace-preview' else 'duplicate'
    transition = {
        'workspace': 'REQUEST ARRIVED away AWAY REQUEST ARRIVED returned CONTINUE',
        'pin': 'REQUEST_BLOCK DISPATCH blocked',
        'ambiguous': 'REQUEST_BLOCK DISPATCH blocked',
        'destination': ('REQUEST ARRIVED destination PROJECTION PROJECTION MOVE point4 '
                        'PROJECTION MOVE point5 MOVE continued'),
        'preset': 'REQUEST STABLE away BOUNDARY REQUEST STABLE returned BOUNDARY CONTINUE',
    }[route]
    need(timeline[timeline.index(start)+1:timeline.index('finish-Q')] == transition.split()
         and timeline[-1] == required[-1], 'switch outside active cut')
    if route in ('pin', 'ambiguous'):
        warning = 'WARNING Finish or cancel the active cut before switching to this workspace'
        # Native preflight now vetoes synchronously, before the request returns.
        need(log.count(warning) == 1 and log.index('REQUEST_BLOCK ') < log.index(warning) <
             log.index('DISPATCH ') < log.index('STAGE blocked '), 'missing preflight warning')
    return keys


def check_png(data):
    need(data.startswith(b'\x89PNG\r\n\x1a\n') and data[12:16] == b'IHDR', 'PNG header')
    i, image = 8, False
    while i < len(data):
        end = i + 8 + int.from_bytes(data[i:i+4], 'big')
        need(end + 4 <= len(data) and zlib.crc32(data[i+4:end]) ==
             int.from_bytes(data[end:end+4], 'big'), 'PNG checksum')
        kind = data[i+4:i+8]
        image |= kind == b'IDAT' and end > i + 8
        i = end + 4
        if kind == b'IEND':
            need(i == len(data) and image, 'PNG content')
            return
    raise ValueError('incomplete PNG')


def scripts(key):
    route = key.split('-')[0]
    driver = 'workspace_' + route if route in ('pin', 'ambiguous') else route
    files = {'axismeld_knife_' + driver + '.py', 'axismeld_knife_duplicate_handoff.py',
             'axismeld_panel_isolate_window.py'}
    if route != 'preset':
        files.add('axismeld_knife_workspace.py')
    return files


def audit(folder, key, hashes, exe, proof, files):
    def data(name):
        path = folder / name
        need(path.resolve(strict=True) == path, 'redirected evidence ' + name)
        content = path.read_bytes()
        files[name] = hashlib.sha256(content).hexdigest()
        return content

    def rows(name):
        return [proof.read_json(line) for line in data(name + '.jsonl').decode().splitlines()]

    result = proof.read_json(data('result.json').decode())
    need(result['passed'] is True and not result.get('launchError') and
         all(type(result[k]) is int for k in ('foreground', 'returncode', 'samples')) and
         result['returncode'] == result['foreground'] == 0 and result['samples'] > 0, 'launcher')
    expected = {name: hashes[name] for name in scripts(key) | {exe}}
    need(result['hashes'] == expected, 'hashes: ' + ', '.join(
        sorted(k for k in set(result['hashes']) | set(expected) if result['hashes'].get(k) != expected.get(k))))
    route, _, case = key.partition('-')
    need(result.get('case') == (case or ('destination' if key == 'destination' else None)) and
         (key != 'pin' or result['preflight'] is True), 'case identity')
    states, histories, progress = map(rows, ('states', 'history', 'progress'))
    need(result['stages'] == plan(key) and
         result['visible'] == {h['stage']: h['visible'] for h in histories}, 'receipt stages')
    first, other = check_states(key, states, histories, progress, proof.mesh_proof)
    keys = check_log(key, data('events.log').decode(), states, histories, progress)
    check_route(key, progress, first, other, keys)
    images = {}
    for stem in IMAGES.get(route, 'before blocked destination').split():
        name = stem + '.png'
        check_png(data(name))
        images[name] = files[name]
    if route == 'destination':
        need(result['images'] == images, 'image hashes')
    need(all(proof.digest(folder / name) == value for name, value in files.items()), 'evidence changed')
    return dict(stages=plan(key), samples=result['samples'], inputs=keys, visible=result['visible'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ('root', 'exe', 'fixtures', 'output'):
        parser.add_argument('--' + k, type=Path, required=True)
    parser.add_argument('--suffix', default='')
    args = parser.parse_args()
    need(re.fullmatch('[0-9]*', args.suffix), 'numeric suffix required')
    root = args.root.resolve(strict=True)
    folders = {k: root / (k + args.suffix) for k in CASES}
    need(all(folder not in args.output.resolve().parents for folder in folders.values()), 'report inside evidence')
    helper = args.fixtures / 'axismeld_knife_evidence.py'
    names = set.union(*(scripts(k) for k in CASES)) | {
        helper.name, 'axismeld_monitor_runner.py', 'axismeld_test_environment.py'}
    paths = [args.exe, Path(__file__)] + [args.fixtures / n for n in sorted(names)]

    def snapshot():
        result = {}
        for path in paths:
            with path.open('rb') as stream:
                result[path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
        return result

    hashes = snapshot()
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('knife_proof', helper)
    proof = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(proof)
    results = {}
    for key, folder in folders.items():
        item = results[key] = dict(files={}, passed=False)
        try:
            item.update(audit(folder, key, hashes, args.exe.name, proof, item['files']))
            item['passed'] = True
        except Exception as exc:
            item['error'] = f'{type(exc).__name__}: {exc}'
        print(key, item.get('error', 'OK'))
    stable = hashes == snapshot()
    passed = stable and all(item['passed'] for item in results.values())
    with args.output.open('x', encoding='utf-8') as out:
        json.dump(dict(passed=passed, stable=stable, hashes=hashes, suffix=args.suffix,
                       cases=results), out, indent=2)
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
