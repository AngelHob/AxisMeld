# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only validation of the 18 live Knife/duplicate cases. No host or fixture imports."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys


PLANS = {
    'close': 'anchor preview duplicate closed undo redo',
    'transition': 'seed preview duplicate first duplicate-2 escape',
    'sibling': ('anchor preview preview-poll preview-Z preview-Y duplicate copy-poll copy-Z copy-Y '
                'finish-Q released undo redo'),
    'occupied': 'initial preview guard cancel idle-copy undo redo',
    'free': 'initial preview duplicate escape undo redo',
    'scope-control': 'initial idle-copy undo redo',
    'scope-escape': 'initial preview duplicate escape undo redo',
    'segment': 'anchor preview duplicate local-1 local-2 replace finish-Q undo redo',
    'stroke': 'initial preview duplicate finish-Q undo-both redo-both',
    'escape': 'initial preview duplicate escape undo-escape redo-escape',
    'again': 'initial preview duplicate duplicate-2 finish-Q undo-both redo-both',
    'longer': 'initial preview duplicate point4 point5 continued finish-Q undo-both redo-both',
    'control': 'initial preview control-Q duplicate undo-copy undo-cut redo-cut redo-copy',
    'remap': 'initial preview cancel idle-copy',
    'modal': 'initial preview cancel idle-copy',
    'empty': 'initial preview guard committed undo',
    'move': 'initial translate duplicate undo-copy undo-move redo-move redo-copy',
    'override': 'initial preview guard committed undo select-all',
}
MARKERS = dict(close='CLOSE', transition='SAVE', sibling='SIBLING', segment='SEGMENT')
CONFLICT = {'occupied', 'free', 'scope-control', 'scope-escape'}
HANDOFF = {'stroke', 'escape', 'again', 'longer', 'control'}
DRIVER = 'axismeld_knife_duplicate_handoff.py'
HELPER = 'axismeld_panel_isolate_window.py'
KNIFE = 'MESH_OT_knife_tool'


def script(key):
    if key in HANDOFF:
        return DRIVER
    if key in CONFLICT:
        return 'axismeld_knife_duplicate_conflict.py'
    if key == 'segment':
        return 'axismeld_knife_segment_undo.py'
    if key in MARKERS:
        return 'axismeld_knife_duplicate_' + key + '.py'
    return 'axismeld_duplicate_guards.py'


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_json(text):
    def unique(pairs):
        obj = dict(pairs)
        need(len(obj) == len(pairs), 'duplicate JSON keys')
        return obj
    return json.loads(text, object_pairs_hook=unique)


def cycle(seq):
    return min(seq[i:] + seq[:i] for i in range(len(seq)))


def mesh_proof(obj, cut, extend, moved, selection):
    points = [(-2, -2), (2, -2), (2, 2), (-2, 2), (2.4, -.5), (3.3, -.5), (2.4, .5)]
    if moved:
        points[4:] = [(x, y+1) for x, y in points[4:]]
    faces = [(0, 1, 2, 3), (4, 5, 6)]
    if cut:
        points += [(-2, 0), (0, .55), (2, 0)]
        faces[0:1] = [(0, 1, 9, 8, 7), (2, 3, 7, 8, 9)]
        if extend:
            points += [(.65, -.5), (-.7, -2)]
            faces[0:1] = [(0, 11, 10, 9, 8, 7), (1, 9, 10, 11)]
    labels = []
    for xyz in obj['points']:
        hits = [i for i, (x, y) in enumerate(points)
                if math.dist(xyz, (x, y, 0)) <= (.025 if i >= 7 else .00001)]
        need(len(hits) == 1, 'unexpected coordinate')
        labels.append(hits[0])
    need(sorted(labels) == list(range(len(points))), 'point bijection')

    def indices(seq):
        need(all(type(i) is int and 0 <= i < len(labels) for i in seq), 'component index')
        return tuple(labels[i] for i in seq)

    def edges(loops):
        return {tuple(sorted(pair)) for f in loops for pair in zip(f, f[1:]+f[:1])}

    actual_faces = [cycle(indices(f)) for f in obj['faces']]
    actual_edges = [tuple(sorted(indices(e))) for e in obj['edges']]
    need(sorted(actual_faces) == sorted(map(cycle, faces)) and sorted(actual_edges) == sorted(edges(faces)),
         'directed face loops or edges')
    if selection is None:
        return
    selected = {'quad': faces[:-1], 'tri': faces[-1:], 'empty': [], 'all': faces}[selection]
    for values, lookup, expected in zip(obj['selection'], (labels, actual_edges, actual_faces),
                                        ({i for f in selected for i in f}, edges(selected), list(map(cycle, selected)))):
        need(all(type(i) is int and 0 <= i < len(lookup) for i in values)
             and sorted(lookup[i] for i in values) == sorted(expected), 'component selection')
    need(len(obj['selection']) == 3 and obj['hidden'] == [], 'hidden or missing domain')


def check_states(key, rows):
    initial = rows[0]
    name = initial['active']
    copies, cut, moved = 0, False, False
    snapshots = {}
    ids = {}
    before_undo = True
    for row in rows:
        stage = row['stage']
        if stage in ('duplicate', 'duplicate-2', 'idle-copy'):
            copies += 1
        if stage in ('finish-Q', 'control-Q', 'redo-cut', 'redo-both', 'committed'):
            cut = True
        if stage in ('translate', 'redo-move'):
            moved = True
        if stage.startswith('undo'):
            before_undo = False
            copies = 0
            if stage != 'undo-copy':
                cut = moved = False
        if stage in ('redo', 'redo-both', 'redo-escape', 'redo-copy'):
            copies = 2 if key == 'again' else 1
            cut = key in {'segment', 'sibling', 'stroke', 'again', 'longer', 'control'}
        live = stage in {'preview', 'guard', 'first', 'duplicate-2', 'local-1', 'local-2', 'replace', 'point4',
                         'point5', 'continued'} or (stage == 'duplicate' and key not in {'control', 'move'})
        modal = [KNIFE] if live else ['TRANSFORM_OT_translate'] if stage == 'translate' else []
        need(row['mode'] == 'EDIT_MESH' and row['mask'] == [False, False, True] and row['active'] == name
             and row['modal'] == modal, stage + ' edit/modal context')
        if live or stage == 'escape':
            need(row['tool'] == 'builtin.knife', stage + ' inactive knife')
        if stage in ('finish-Q', 'committed', 'control-Q'):
            need(row['tool'] == 'builtin.select_box', 'Q did not select')
        meshes = row['meshes']
        need(len(meshes) == 1 + copies and len({v['mesh'] for v in meshes.values()}) == len(meshes)
             and meshes.keys() == row['ids'].keys(), stage + ' wrong owners')
        flat = [i for pair in row['ids'].values() for i in pair]
        need(len(set(flat)) == 2*len(meshes) and all(type(i) is int and i > 0 for i in flat), stage+' ID reuse')
        if before_undo:
            need(all(row['ids'].get(k) == v for k, v in ids.items()), stage + ' replaced owner')
            ids = row['ids']
        selected = 'quad' if key in MARKERS or key.startswith('scope-') or key in HANDOFF - {'longer'} else 'tri'
        clear = cut and key in {'stroke', 'again', 'longer', 'segment', 'sibling'}
        if clear or key == 'empty':
            selected = 'empty'
        if stage == 'select-all':
            selected = 'all'
        for objname, obj in meshes.items():
            orig = objname == name
            need(obj['name'] == objname and obj['users'] == 1 and obj['selected'] is orig
                 and obj['mode'] == ('EDIT' if orig else 'OBJECT') and obj['location'] == [0, 0, 0],
                 stage+' role or transform')
            mesh_proof(obj, cut and (orig or key == 'control'), key == 'longer', moved, selected if orig else None)
            if clear and orig:
                need(obj['active'] is None and not obj['history'], stage+' stale selection')
            signature = (objname, cut and (orig or key == 'control'), moved, selected if orig else None)
            need(snapshots.setdefault(signature, obj) == obj, stage+' unexpected mesh change')
        signature = (copies, cut, moved, selected)
        need(snapshots.setdefault(signature, meshes) == meshes, stage+' inconsistent undo/redo')


INPUTS = dict(zip(PLANS, (
    'X D', 'X D D', 'X Z Y D Z Y Z Y', 'X A ESC A Z Y', 'X F18 ESC Z Y', 'ONE D Z Y',
    'ONE X D ESC Z Y', 'X D Z Z Z Y', 'X D Q Z Y', 'X D Z Y', 'X D D Q Z Y', 'X D Q Z Y',
    'X Q D Z Z Y Y', 'X D D', 'X D D', 'X D Q Z', 'F15 Y ONE D Z Z Y Y', 'X D Q Z D'), strict=True))


def history(key, result, states, read, lines, log):
    rows = lines('history.jsonl')
    need([e['stage'] for e in rows] == result['stages'], 'history order')
    if key != 'segment':
        prefix = 'SAVE_STATE ' if key == 'transition' else 'HISTORY '
        recorded = [line for line in log.splitlines() if line.startswith(prefix)]
        expected = []
        for row in rows:
            copy = dict(row)
            if 'steps' in copy:
                copy['steps'] = [tuple(s) for s in row['steps']]
            expected.append(prefix + str(copy))
        need(recorded == expected, 'history vs log')
    visible = {}
    base = rows[0]['active']
    for i, e in enumerate(rows):
        stage = e['stage']
        active = e['active']
        if key == 'transition':
            need(e['path'] == ('seed.blend' if i < 3 else 'first.blend') and e['saved'] is True, 'save path')
            visible[stage] = e['visible']
        else:
            need(0 <= active < len(e['steps']) and not e['steps'][active][2], stage + ' active history')
            visible[stage] = [name for name, _, hidden in e['steps'][:active+1] if not hidden]
            need(e.get('visible', visible[stage]) == visible[stage], 'inconsistent visible history')
        first = visible[rows[0]['stage']]
        committed = stage in {'closed', 'finish-Q', 'released', 'escape', 'redo'}
        need((visible[stage][:-1] if committed else visible[stage]) == first
             and ((active > base) if committed else active == base), stage+' history boundary')
        if key in {'sibling', 'close'}:
            windows = {win['child']: win['modal'] for win in e['windows']}
            need(len(windows) == len(e['windows']) == (1 if key == 'close' and i >= 3 else 2)
                 and windows[False] == [], 'window count/parent modal')
            pending = stage.startswith(('preview', 'copy-')) or stage == 'duplicate'
            need(windows.get(True, []) == ([KNIFE] if pending else []), stage+' child modal')
        if key in {'segment', 'sibling'}:
            pending = not committed and stage not in {'anchor', 'undo'}
            need(e['undo'] == e['history'] == (not pending) and (not pending or not e['redo']),
                 stage+' global undo/redo eligibility')
            if pending:
                need(e['steps'] == rows[0]['steps'], 'intervening global history')
        if stage == 'undo':
            need(e['redo'] is True, 'missing redo')
    need(visible == result['visible'], 'visible history result')
    if key == 'transition':
        need([e['dirty'] for e in rows] == result['dirty'] == [False, False, True, False, True, True], 'dirty flags')
        inventory = read('inventory.json')
        need(inventory == result['inventory'] and set(inventory) == {'seed.blend', 'first.blend'}, 'file inventory')
        for file in inventory:
            entry = inventory[file]
            meshes = states[file[:-6]]['meshes']
            need(sorted(obj['mesh'] for obj in meshes.values()) == entry['meshes']
                 and sorted([*meshes, 'Camera', 'Light']) == entry['objects'], 'saved objects')
    elif key == 'segment':
        matches = [e for e in read('bindings.json') if e['key'] == 'Z' and e['value'] in ('PRESS', 'ANY')
                   and e['modifier'] == 'NONE' and (e['any'] or (e['ctrl'] and not any(
                       e[k] for k in ('alt', 'shift', 'oskey', 'hyper'))))]
        need(len(matches) == 1 and matches[0]['action'] == 'UNDO' and not matches[0]['any'], 'local Z mapping')


def receipts(key, r, hashes, exe, log):
    need(type(r['returncode']) is int and r['returncode'] == 0 and type(r['foreground']) is int
         and r['foreground'] == 0 and type(r['samples']) is int and r['samples'] > 0, 'process result')
    need(r['passed'] is True, 'driver did not pass')
    if key in MARKERS:
        need(r['hashes'] == {k: hashes[k] for k in (exe, script(key), DRIVER, HELPER)}, 'binary or fixtures mismatch')
        marker = 'KNIFE_'+MARKERS[key]+'_OK'
        if key == 'sibling':
            need(r['case'] == 'both' and r['clearAfter'] is True, 'wrong sibling mode')
    else:
        need(r['binary'] == hashes[exe] and r['script'] == hashes[script(key)] and r['helper'] == hashes[HELPER],
             'binary or fixtures mismatch')
        if key in HANDOFF:
            flags = dict(control=key == 'control', cutFace=key != 'longer', repeat=key == 'again', escape=key == 'escape',
                       clearAfter=key not in ('control', 'escape'), continueCut=key == 'longer', observed=True)
            need(all(r[k] is v for k, v in flags.items()), 'wrong stroke case')
            marker = 'KNIFE_DUPLICATE_OK '+(key if key in ('control', 'escape') else 'direct')
        else:
            need(r['driver'] == hashes[DRIVER] and r['case'] == key, 'driver or case mismatch')
            marker = 'DUPLICATE_GUARD_OK '+key
    need(log.splitlines().count(marker) == 1 and log.rstrip().endswith('Blender quit') and
         not any(s in log for s in ('Traceback', 'Not freed memory blocks', 'Assertion failed')), 'unclean log')
    need(' '.join(re.findall(r'^INPUT (\S+)', log, re.M)) == INPUTS[key], 'input sequence')
    inputs = [line.split() for line in log.splitlines() if line.startswith('INPUT ')]
    for index, event in enumerate(inputs):
        button = event[1]
        if key in ('segment', 'sibling', 'close'):
            need(event[2] == str(button == 'X'), 'shift modifier')
        else:
            ctrl = button in ('X', 'Z', 'D', 'Y', 'ONE') and not (key == 'move' and index in (1, 2))
            need(event[2:4] == [str(ctrl), str(button == 'X')], 'key modifiers')
    if key in HANDOFF:
        need('CTRL_D_BINDING Mesh wm.axismeld_command edit.duplicate True' in log, 'invalid Ctrl+D target')
    if key in {'modal', 'remap'}:
        pattern = r'^MODAL_CTRL_D CANCEL -?\d+ '+('True' if key == 'modal' else 'False')+' True$'
        need(re.search(pattern, log, re.M), 'modal mapping')
    if key in {'empty', 'move', 'override', 'remap', 'modal'}:
        binding = ('mesh.select_all', '', None) if key == 'override' else ('wm.axismeld_command', 'edit.duplicate', key != 'empty')
        need('MESH_CTRL_D '+str([binding]) in log, 'active mesh keymap')


def scope_check(key, result, read, lines):
    b = read('bindings.json')
    scoped = key.startswith('scope-')
    need(b['key'] == ('D' if scoped else 'A' if key == 'occupied' else 'F18') and b['ctrl'] is scoped
         and b['operator'] == 'wm.axismeld_command' and b['command'] == 'edit.duplicate' and b['target'] is True,
         'ownership binding')
    if key == 'occupied':
        item, = b['modal']
        need(item['action'] == 'ANGLE_SNAP_TOGGLE' and not item['user'] and not item['modified'], 'inherited A')
    if key == 'free':
        need(not b['modal'], 'F18 already bound')
    if scoped:
        rows = lines('scope.jsonl')
        need([e['stage'] for e in rows] == result['stages'], 'scope order')
        for e in rows:
            need(e['local'] is True and e['session'] > 0 and e['faces'] == [0] and e['counts'] == [1, 2, 0, 0, 0],
                 e['stage']+' isolation lost')
            steps = e['history']
            need(0 <= e['active'] < len(steps) and steps[e['active']][0] == 'EDIT_MESH'
                 and not steps[e['active']][2], 'scope history')
            first = rows[0]['active']
            if e['stage'] in {'idle-copy', 'escape', 'redo'}:
                need(e['active'] > first, 'no duplicate step')
            else:
                need(e['active'] == first, 'unexpected scope history step')


def audit(folder, key, hashes, exe, files):
    need(folder.is_dir() and folder.resolve() == folder, 'missing case or redirected directory')

    def path(name):
        p = folder/name
        need(p.is_file() and p.resolve() == p, name+' missing or redirected')
        files[name] = digest(p)
        return p

    def text(name):
        return path(name).read_text('utf-8-sig')

    def read(name):
        return read_json(text(name))

    def lines(name):
        return [read_json(line) for line in text(name).splitlines()]

    result = read('result.json')
    log = text('events.log')
    receipts(key, result, hashes, exe, log)
    rows = lines('states.jsonl')
    need(PLANS[key].split() == result['stages'] == [r['stage'] for r in rows], 'unexpected stages')
    events = [line for line in log.splitlines() if line.startswith('STAGE ')]
    need(events == ['STAGE {} {} {} {} {}'.format(r['stage'], r['tool'], r['modal'], r['last'], list(r['meshes']))
                  for r in rows], 'states vs log')
    check_states(key, rows)
    states = {r['stage']: r for r in rows}
    if key in MARKERS:
        history(key, result, states, read, lines, log)
    if key in CONFLICT:
        scope_check(key, result, read, lines)
    if key == 'transition':
        for name, entry in result['inventory'].items():
            path(name)
            need(files[name] == entry['sha256'], 'saved .blend SHA256')
    if key in HANDOFF and result['cutFace'] and 'finish-Q' in states:
        need(result['selectedAfterQ'] == result['mayaHover01SelectionAfterQ'] == [], 'Q selection receipt')
    if key in HANDOFF:
        shots = {'preview', 'duplicate', 'duplicate-2', 'continued', 'finish-Q', 'escape'}
    elif key in CONFLICT:
        shots = {'preview', 'guard', 'duplicate', 'escape', 'undo', 'redo'}
    else:
        shots = {'close': {'duplicate', 'closed', 'undo'}, 'transition': {'duplicate', 'duplicate-2'},
               'segment': {'preview', 'duplicate', 'local-1', 'local-2', 'replace'},
               'sibling': {'duplicate', 'finish-Q', 'undo'}}.get(key, set())
    for stage in shots.intersection(states):
        png = path(stage+'.png').read_bytes()
        need(png.startswith(b'\x89PNG\r\n\x1a\n') and png.endswith(b'IEND\xaeB\x60\x82'), stage+' screenshot')
    need(all(digest(folder/k) == v for k, v in files.items()), 'evidence changed during check')
    return dict(stages=result['stages'], samples=result['samples'], driver=script(key))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'exe', 'fixtures'):
        parser.add_argument('--'+name, required=True, type=Path)
    parser.add_argument('--suffix', default='')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if not re.fullmatch('[A-Za-z0-9_-]*', args.suffix):
        parser.error('invalid suffix')
    root = args.root.resolve(strict=True)
    exe = args.exe.resolve(strict=True)
    paths = [exe]+[args.fixtures/k for k in sorted({HELPER, DRIVER, *map(script, PLANS)})]
    hashes = {p.name: digest(p) for p in paths}
    results = {}
    for key in PLANS:
        row = results[key] = dict(passed=False, files={})
        try:
            row.update(audit(root/(key+args.suffix), key, hashes, exe.name, row['files']))
            row['passed'] = True
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, OSError) as exc:
            row['error'] = str(exc)
        print(key, 'OK' if row['passed'] else 'FAIL '+row['error'])
    count = sum(row['passed'] for row in results.values())
    stable = all(digest(p) == hashes[p.name] for p in paths)
    report = dict(passed=stable and count == 18, root=str(root), suffix=args.suffix, binary=hashes[exe.name],
                hashes=hashes, stable=stable, count=count, cases=results)
    if args.output:
        with args.output.open('x', encoding='utf8') as out:
            json.dump(report, out, ensure_ascii=False, indent=2)
    print('Verified', count, 'of 18', 'stable' if stable else 'inputs changed')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
