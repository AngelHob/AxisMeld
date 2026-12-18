# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only check_isolation.run verifier. Only tests is trusted executable input."""
import ast
import hashlib
import importlib.util
import json
import math
import re

CASES = ('copy-save', 'copy-history', 'copy-object', 'copy-material', 'copy-membership',
         'copy-flip', 'copy-replace', 'copy-snap', 'copy-individual', 'copy-object-xray', 'copy-material-xray')
WEST, EAST = [0, 1, 7, 8], [1, 2, 3, 8, 9, 10]
ROUTE = ('0 D', '1 Z', '0 Y', '0 Z', '1 D', '0 ONE', '1 Z', '0 Y')


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def module(tests, name):
    file = tests / ('axismeld_' + name + '.py')
    need(file.resolve(strict=True) == file, 'redirected helper')
    spec = importlib.util.spec_from_file_location(name, file)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def matrix(y=0, z=0):
    return [[1, 0, 0, 0], [0, 1, 0, y], [0, 0, 1, z], [0, 0, 0, 1]]


def duplicate(obj, stable, z=0):
    need(obj['name'] == 'Panel.001' and obj['independent'] is True and obj['selected'] is False and
         obj['mode'] == 'OBJECT' and all(obj[k] == stable[k] for k in ('vertices', 'faces', 'attrs'))
         and obj['edges'] == [sorted(edge) for edge in stable['edges']] and
         all(math.dist(a, b) < 1e-6 for a, b in zip(obj['matrix'], matrix(3, z), strict=True)),
         'duplicate data or displacement')


def footprint(driver, row, masks, targets, history=False):
    stage = row['stage']
    for v, mask in zip(row['views'], masks, strict=True):
        local = bool(mask) or (stage == 'reopened' and v is row['views'][0])
        need(v['mask'] == mask and v['local'] is local and bool(v['session']) == local, stage+' scope')
        if history:
            need(v['members'] == (['Panel'] if local else []) and
                 v['counts'] == ([len(mask), 14, 0, 0, 0] if local else []), stage+' local members')
    need(not row['failures'] and row['targets'] == targets, stage+' targets')
    for points, values, expected in zip(row['sites'], row['pixels'], targets, strict=True):
        need(len(points) == len(driver.SITES)+1 and all(0 <= x <= 1 for x in values) and
             not driver.judge(values, expected), stage+' contrast')


def saved(d, r, rows):
    require_order(rows, ['ordinary', 'isolated', 'separated', 'reopened'])
    a, b, c, e = rows
    need(b['source'] == c['source'] and b['source']['selection']['FACE'] == [1] and
         c['copies'] == e['copies'] and e['views'][0]['visible'] == ['Panel'] and
         c['source']['matrix'] == e['source']['matrix'] == matrix() and
         all(c['source']['stable'][k] == e['source']['stable'][k]
             for k in ('vertices', 'edges', 'faces', 'attrs', 'hidden')), 'reopen persistence')
    obj, = c['copies']
    duplicate(obj, c['source']['stable'])
    for row in rows:
        stage = row['stage']
        separated = stage == 'separated'
        mask = WEST if stage in ('isolated', 'separated') else []
        moved = stage in ('separated', 'reopened')
        need(row['mode'] == ('reopen' if stage == 'reopened' else 'save') and
             len(row['copies']) == int(moved) and row['calls'] == (
                 [dict(command='edit.duplicate', left=True, result=['FINISHED'])] if separated else []),
             stage+' save route')
        footprint(d, row, [mask, []], ['west' if mask else 'full', 'west' if separated else 'empty',
                                       'full', 'full' if moved else 'empty'])


def history(d, r, rows, log):
    names = d.stages('all')
    require_order(rows, names)
    need(r['stages'] == names and r['failures'] == {}, 'history receipt')
    inputs = ['PIXELS ordinary {}', 'PIXELS isolated {}']
    for stage, action in zip(names[2:], ROUTE, strict=True):
        inputs.extend(['INPUT '+action, 'PIXELS '+stage+' {}'])
    need([s for s in log.splitlines() if s.startswith(('INPUT ', 'PIXELS '))] == inputs, 'input sequence')
    anchor = rows[0]
    original = anchor['ids']['Panel']
    need(anchor['source']['selection']['FACE'] == [1] and anchor['source']['matrix'] == matrix(),
         'source selection')
    base = anchor['stack']['steps']
    need(base[-1] == ['EDIT_MESH', d.ANCHOR, False] and base[0] == ['GLOBAL_UNDO', 'Original', False],
         'anchor step')
    current = None
    for i, row in enumerate(rows):
        stage = row['stage']
        start, undo = stage in ('copy', 'branch'), stage in ('undo', 'fork', 'exit-undo')
        moved = i >= 2 and not undo
        steps = base if i < 2 else base + [['GLOBAL_UNDO', 'MemFile Internal (pre)', True],
                                           ['EDIT_MESH', 'Duplicate Whole Objects', False]]
        active = len(steps if moved else base)-1
        need(row['stack'] == dict(steps=steps, index=active, redo=undo,
                                  visible=[s[1] for s in steps[:active+1] if not s[2]]) and
             row['mode'] == 'all' and row['source'] == anchor['source'] and row['ids']['Panel'] == original
             and len(row['copies']) == int(moved) and len(row['ids']) == 1+int(moved), stage+' stack/owners')
        need(row['calls'] == ([dict(command='edit.duplicate', area=True, result=['FINISHED'])] if start else []),
             stage+' dispatch')
        if moved:
            obj, = row['copies']
            duplicate(obj, row['source']['stable'])
            pair = row['ids'][obj['name']]
            need(len(set(pair + original)) == 4 and all(n > 0 for n in pair + original), 'copy identity')
            if start:
                need(current is None or set(pair).isdisjoint(current[0]), 'branch reused discarded IDs')
                current = pair, obj
            need((pair, obj) == current, stage+' restored wrong copy')
        allowed = [matrix()] if start else [matrix(), matrix(3)] if stage in ('redo','exit-redo') else [None]
        need(row['beforeProbe'] in allowed, stage+' pre-probe')
        masks = [[], []] if not i else [([] if stage.startswith('exit') else WEST), EAST]
        targets = [list(mask or d.FULL) if moved or not offset else [] for mask in masks for offset in (0, 1)]
        footprint(d, row, masks, targets, True)


def membership(d, r, rows):
    names = list(d.STAGES)
    require_order(rows, ['capture']*len(names) + names)
    frames = rows[len(names):]
    need(r['observed'] == {e['stage']: e['shapes'] for e in frames}, 'membership receipt')
    for cap, row in zip(rows, frames):
        expect = {k: v for k, v in row.items() if k not in ('pixels', 'shapes')}
        need(cap['values'] == expect and row['faces'] == WEST and row['uid'] == frames[0]['uid'] > 0
             and row['session'] == frames[0]['session'] > 0 and row['evaluated'] > 0 and
             row['shapes'] == list(map(d.shape, row['pixels'])) and d.matches(row, False)
             and (row['stage'] != 'added' or row['shapes'][1] == 'full'), row['stage']+' membership')


def validity(d, r, rows):
    require_order(rows, ['setup', 'capture', 'coords', 'capture', 'capture', 'changed', 'capture', 'capture',
                         *d.FRAMES])
    setup, moved, changed = rows[0], rows[2]['mesh'], rows[5]['mesh']
    source = setup['mesh']
    need(setup['case'] == r['case'] and setup['session'] > 0 and setup['aa'] == '8' and
         len(source['faces']) == 14 and len(source['corners']) == 56 and
         moved == dict(source, xyz=[[x+.75, y, z] for x, y, z in source['xyz']]), 'coordinate update')
    if r['case'] == 'flip':
        old = moved['faces'][-1]
        need(changed['faces'] == moved['faces'][:-1]+[[old[0], *old[:0:-1]]] and
             all(changed[k] == moved[k] for k in ('uid', 'xyz', 'edges')) and len(changed['corners']) == 56
             and changed['corners'][:52] == moved['corners'][:52], 'last face did not reverse')
    else:
        need(changed['uid'] != moved['uid'] and changed == dict(moved, uid=changed['uid']), 'mesh replacement')
    for cap, frame in zip([e for e in rows if e['stage'] == 'capture'], rows[8:], strict=True):
        need(cap == dict(stage='capture', name=frame['stage'], before=frame['before'], after=frame['after'])
             and frame['verdict'] == d.verdict(frame) == 'passed', frame['stage']+' redraw')
    need(r['frames'] == dict.fromkeys(d.FRAMES, 'passed') and r['last'] == rows[-1], 'frame receipt')


def pick(d, r, rows, *, xray=False):
    case = r['case']
    material = case == 'material'
    samples = d.XRAY_SAMPLES if xray else d.SAMPLES
    shots = ('isolated', 'restored') + (('solid-before', 'solid-again') if xray else ())
    toggles = [(i, e) for i, e in enumerate(rows) if e['stage'] == 'xray']
    if xray:
        need([i for i, _ in toggles] == [1, 4 + 3*d.XRAY_OFF], 'X-Ray order')
        on, off = [e for _, e in toggles]
        need(r['xray'] == [on, off] and on['enabled'] is True and off['enabled'] is False
             and on['key'] == off['key'] in ('X', 'Z') and on['session'] == off['session']
             and all(type(e[k]) is int and e[k] > 0 for e in (on, off) for k in ('session', 'draws')),
             'X-Ray switches')
        rows = [e for e in rows if e['stage'] != 'xray']
    else:
        need(not toggles and 'xray' not in r, 'unexpected X-Ray')
    require_order(rows, ['duplicate'] + (['crypto', 'hashes'] if material else ['header', 'button']) +
                  ['begin', 'invoke', 'sample']*len(samples) + [s for s in shots for _ in range(2)])
    obj = rows[0]
    need(obj == r['duplicate'] and len({obj['uid'], obj['source'], obj['mesh']}) == 3 and
         obj['name'] == 'Panel.001' and obj['matrix'] == matrix(3) and obj['selection']['FACE'] == [0]
         and obj['history'] == [['FACE', 0]], 'picker duplicate')
    if material:
        need(rows[1]['source'] == 'RENDER' and rows[1]['layer'].endswith('.CryptoMaterial'), 'crypto target')
        lookup = rows[2]['values']
    else:
        x, y, w, h = rows[1]['bounds']
        u, v = rows[2]['xy']
        need(x <= u < x+w and y <= v < y+h, 'object picker button')
    offsets = {}
    for i, (side, site) in enumerate(samples):
        start, modal, end = rows[3+i*3:6+i*3]
        need((end.get('xray_left') is (i < d.XRAY_OFF)) if xray else 'xray_left' not in end,
             'X-Ray sample state')
        op = 'UI_OT_eyedropper_color' if material else 'UI_OT_eyedropper_id'
        need(modal['status'] == ['RUNNING_MODAL'] and modal['modal'] == [op] and
             start['side'] == end['side'] == side and start['site'] == end['site'] == site
             and start['xy'] == end['xy'], 'picker operation')
        offset = tuple(x-y for x, y in zip(end['xy'], obj['sites'][site], strict=True))
        need(offsets.setdefault(side == 'right', offset) == offset, 'picker site')
        want = d.wanted(case, side, site, False)
        need(end['actual'] == end['expected'] == want, 'picked wrong target')
        if want is None:
            need(not end['entries'], 'unexpected pick')
        elif material:
            (label, value), = end['entries']
            need(label in ('', want) and lookup[str(value)] == want, 'wrong material hash')
        else:
            expected = [obj['name'], obj['uid']] if want == 'COPY' else ['Panel', obj['source']]
            need(end['entries'] == [expected], 'wrong object ID')
    pixels = rows[-2*len(shots):]
    need(offsets[True][0] > offsets[False][0] and
         [e['side'] for e in pixels] == [s for shot in shots for s in
                                        ('restored' if shot == 'restored' else 'left', 'right')] and
         all(e['probes'] == list(d.PROBES) for e in pixels) and not d.pixel_failures(pixels, False)
         and r['samplesChecked'] == len(samples) and r['mismatches'] == r['pixelFailures'] == []
         and r['last'] == pixels[-1], 'paired viewport contrast')
    return shots


def snap(d, r, rows, individual, compare):
    cases = list(d.plan('all') if individual else d.plan('all', False))
    length = 4 if individual else 3
    require_order(rows, ['isolated', 'moved']+(['start']+['preview']*(length-2)+['cancelled'])*len(cases))
    moved = rows[1]
    duplicate(moved['copy'], moved['state']['stable'], d.OFFSET[2])
    need(moved['baseline'] is False and moved['state']['selection']['POINT'] == ([8, 9] if individual else [8])
         and r['trials'] == [e for e in rows if e['stage'] == 'preview'] and r['failures'] == {}, 'snap setup')
    for e in rows[:2]:
        left, right = e['scopes']['left'], e['scopes']['right']
        need(left['local'] and left['members'] == ['Panel'] and left['mask'] == [0, 2] and
             not right['local'] and not right['mask'] and not right['members'], 'snap scope')
    for i, (name, mode, side, *params) in enumerate(cases):
        start, *previews, end = rows[2+i*length:2+(i+1)*length]
        need(start['name'] == end['name'] == name and start['owners'] == ['TRANSFORM_OT_translate']
             and end['scopes'] == moved['scopes'], 'snap start or cancel')
        for j, e in enumerate(previews):
            scale = e['pixels_per_unit']
            need(40 < scale < math.inf and e['owners'] == start['owners'] and e['scopes'] == end['scopes']
                 and e['errors'] == [] and e['pixel'] != start['pixel'], 'native translate')
            if individual:
                cursor = d.DRAGS[j]
                wanted = d.prediction(mode, side, False, cursor)
                need(start['mode'] == d.MODES[mode] and e['name'] == f'{name}-{j}' and
                     e['cursor'] == list(cursor) and e['expected'] == wanted and
                     not d.compare(wanted, e['actual'], scale), 'individual surface hit')
            else:
                need(e['cursor'] == list(d.cursor_xy(name, params[0])) and d.gap_valid(name, e['gap_px']),
                     'snap cursor or visible-neighbor distance')
                need(e['name'] == name and e['target'] == list(params[0]) and len(e['actual']) == 3
                     and not compare(mode, params[0], e['actual'], scale), 'snap target')


def require_order(rows, expected):
    need([x['stage'] for x in rows] == expected, 'incomplete or reordered stages')


def trace(log, rows, prefix):
    actual = []
    for line in log.splitlines():
        if line.startswith(prefix):
            stage, payload = line.split(' ', 1) if isinstance(prefix, tuple) else line[len(prefix):].split(' ', 1)
            actual.append(dict(stage=stage, **json.loads(json.dumps(ast.literal_eval(payload)))))
    need(actual == rows, 'trace and receipt disagree')


def process(status, log, marker):
    need(status['returncode'] == status['foreground'] == 0 and type(status['samples']) is int and
         status['samples'] > 0 and log.rstrip().endswith('Blender quit') and log.splitlines().count(marker) == 1
         and not re.search(r'Traceback|BLI_assert|assertion failed|EXCEPTION_|Not freed memory|^Error:|_FAIL',
                           log, re.M | re.I), marker+' failed or missing')


def evidence(key, folder, tests, binary, script):
    try:
        return _audit(key, folder, tests, binary, script)
    except (AssertionError, SyntaxError, ArithmeticError, RecursionError, LookupError, TypeError, AttributeError) as exc:
        raise ValueError('invalid masked-copy evidence: ' + str(exc)) from exc


def _audit(key, folder, tests, binary, script):
    need(key in CASES and folder.resolve(strict=True) == folder, 'unknown case or redirected folder')
    kind = key.removeprefix('copy-').removesuffix('-xray')
    driver = {'save': 'copy', 'flip': 'validity', 'replace': 'validity',
              'material': 'render_pick', 'object': 'render_pick'}.get(kind, kind)
    name = 'masked_'+driver
    path = tests / ('axismeld_'+name+'.py')
    need(path.is_file(), 'missing driver')
    proof = module(tests, 'knife_evidence')
    need(proof.digest(path) == script, 'driver changed')
    d = module(tests, name)
    png = module(tests, 'knife_workspace_audit').check_png
    files = {}

    def read(filename, *, text=False):
        p = folder / filename
        need(p.resolve(strict=True) == p and p.is_file(), 'missing or redirected '+filename)
        data = p.read_bytes()
        files[filename] = hashlib.sha256(data).hexdigest()
        return data.decode('utf-8-sig') if text else data

    def records(filename):
        lines = read(filename, text=True)
        need(lines.endswith('\n'), 'partial trace')
        return [proof.read_json(x) for x in lines.splitlines()]

    def image(stem, checksum=None):
        filename = stem+'.png'
        png(read(filename))
        need(checksum is None or files[filename] == checksum, 'image changed '+filename)

    r = proof.read_json(read('result.json', text=True))
    need(r['passed'] is True and r['binary'] == binary and r['script'] == script and not r.get('error')
         and not r.get('launchError') and not r.get('reproduced'), 'failed run or driver mismatch')
    if driver == 'membership':
        need(r['case'] == 'separate', 'membership branch')
    else:
        need(r['case'] == ('all' if driver in ('history', 'individual', 'snap') else kind), 'partial case')
    if driver in ('copy', 'render_pick', 'membership', 'snap', 'individual'):
        need(r['baseline'] is False, 'baseline')
    if driver in ('copy', 'snap', 'individual'):
        need(r['candidate_passed'] is True and r['baseline_reproduced'] is False, 'not candidate')
    if driver == 'copy':
        need(set(r['runs']) == {'save', 'reopen'}, 'missing reopen')
        all_rows = []
        for step in ('save', 'reopen'):
            log = read(step+'/events.log', text=True)
            process(r['runs'][step], log, 'MASKED_COPY_OK '+step)
            rows = records(step+'/states.jsonl')
            require_order(rows, ['reopened'] if step == 'reopen' else ['ordinary', 'isolated', 'separated'])
            need(not r['runs'][step]['failures'] and
                 [s for s in log.splitlines() if s.startswith('MASKED_COPY ')] ==
                 [f"MASKED_COPY {e['stage']} {e['targets']} {{}}" for e in rows], 'copy trace')
            for row in rows:
                image(step+'/'+row['stage'])
            all_rows.extend(rows)
        saved(d, r, all_rows)
        read('save/masked.blend')
        need(files['save/masked.blend'] == r['project'], 'changed project')
    else:
        more = {'history': ('isolate_loop_events', 'monitor_runner', 'test_environment'),
                'render_pick': ('masked_pick',), 'membership': ('isolate_loop_events',),
                'validity': ('isolate_loop_events',)}.get(driver, ('isolate_snap_events',))
        helpers = ['axismeld_'+h+'.py' for h in ('panel_isolate_window', 'duplicate_scope', *more)]
        need(r['helpers'] == {h: proof.digest(tests/h) for h in helpers}, 'helper hashes')
        log = read('events.log', text=True)
        marker = {'history': 'MASKED_HISTORY_OK all', 'render_pick': 'MOVED_PICK_DONE '+kind+' False',
                  'membership': 'MASKED_MEMBERSHIP_DONE False',
                  'validity': 'MASKED_VALIDITY_DONE '+kind}.get(driver, 'SNAP_DONE')
        process(r['process'] if driver == 'history' else r, log, marker)
        if driver in ('history', 'individual', 'snap'):
            rows = records('states.jsonl')
            if driver == 'history':
                history(d, r, rows, log)
                for row in rows:
                    need(row['image'], 'missing history image hash')
                    image(row['stage'], row['image'])
            else:
                trace(log, rows, ('isolated ', 'moved ', 'start ', 'preview ', 'cancelled '))
                snap(d, r, rows, driver == 'individual', module(tests, 'isolate_snap_events').compare)
                for row in r['trials']:
                    need(row['image'], 'missing snap image hash')
                    image(row['name'], row['image'])
        else:
            rows = records('diagnostics.jsonl')
            trace(log, rows, {'render_pick': 'PICK ', 'validity': 'VALIDITY ', 'membership': 'MEMBERSHIP '}[driver])
            if driver == 'membership':
                membership(d, r, rows)
                shots = d.STAGES
            elif driver == 'validity':
                validity(d, r, rows)
                shots = d.FRAMES
            else:
                shots = pick(d, r, rows, xray=key.endswith('-xray'))
            for shot in shots:
                image(shot)
    need(all(proof.digest(folder/k) == v for k, v in files.items()), 'evidence changed during audit')
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
