# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline evidence checks for the four window-safety cases in check_knife.py."""
import ast
import hashlib
import json
import math
import re

from axismeld_knife_evidence import KNIFE, check_states, digest, need, read_json
from axismeld_knife_workspace_audit import check_png

CASES = ('occupied-layout', 'repeat-guard', 'rejected-fresh', 'rejected-cached')
OCC, REPEAT, FRESH, CACHED = CASES
ORIGINAL = ['Original', 'GLOBAL_UNDO', False]
INTERNAL = ['MemFile Internal (pre)', 'GLOBAL_UNDO', True]
WARNING = 'Finish or cancel the active cut before switching to this workspace'
WARNING_ZH = '当前刀线无法转到该工作区。请先按 Q 确认或按 Esc 放弃刀线。'


def scripts(key):
    driver = {OCC: 'occupied_layout', REPEAT: 'repeat_guard'}.get(key, 'new_preset')
    helpers = [driver, 'duplicate_handoff']
    if key in (OCC, REPEAT):
        helpers.append('duplicate_sibling')
        if key == OCC:
            helpers.append('workspace')
    else:
        helpers.extend(('preset_click', 'preset'))
    names = ['axismeld_knife_' + h + '.py' for h in helpers] + ['axismeld_panel_isolate_window.py']
    if key in (FRESH, CACHED):
        names.append('axismeld_hotbox_image_fixture.py')
    return names


def positive(values):
    return all(type(n) is int and n > 0 for n in values)


def repeat(result, states, polls, bindings):
    need(any(b['map'] == 'Screen' and b['operator'] == 'screen.repeat_last' and b['type'] == 'G'
             and b['value'] == 'PRESS' and not any(b[m] for m in ('shift', 'ctrl', 'alt', 'oskey'))
             for b in bindings), 'repeat binding')
    a = polls[0]
    first, second = a['windows']
    op = 'MESH_OT_subdivide'
    need(positive(first + second + [a['scene'], a['layer'], a['pointer']]) and
         all(i != j for i, j in zip(first, second, strict=True)) and len(first) == 2 and
         a['mode'] == 'EDIT_MESH' and a['operator'] == op and a['cuts'] == 1 and
         a['registered'] == [[op, a['pointer']]] and a['active'] == 3 and
         a['steps'] == [ORIGINAL, INTERNAL, ['Before adjustable subdivision', 'EDIT_MESH', False],
                        ['Subdivide', 'EDIT_MESH', False]], 'adjustable operation')
    obj = states[0]['meshes']['Cube']
    points = [(-2, -2), (2, -2), (2, 2), (-2, 2), (2.4, -.5), (3.3, -.5), (2.4, .5),
              (2.4, 0), (2.85, -.5), (2.85, 0)]
    faces = [[0, 1, 2, 3], [4, 8, 7], [7, 9, 6], [7, 8, 9], [8, 5, 9]]
    edges = {tuple(sorted(e)) for f in faces for e in zip(f, f[1:] + f[:1])}
    need(obj['mode'] == 'EDIT' and obj['selected'] is True and obj['users'] == 1 and
         obj['name'] == obj['mesh'] == 'Cube' and obj['location'] == [0, 0, 0] and
         all(math.dist(p, (*xy, 0)) < .00001 for p, xy in zip(obj['points'], points, strict=True))
         and obj['faces'] == faces and sorted(map(tuple, obj['edges'])) == sorted(edges)
         and obj['selection'] == [list(range(4, 10)), list(range(4, 13)), [1, 2, 3, 4]]
         and all(min(e) >= 4 for e in obj['edges'][4:]) and obj['history'] == [[2, 1]]
         and obj['active'] == [2, 1] and obj['hidden'] == [], 'subdivision geometry')
    ids = states[0]['ids']['Cube']
    need(positive(ids) and len(set(ids)) == len(ids) == 2, 'subdivision IDs')
    for row, state in zip(polls, states, strict=True):
        stage = row['stage']
        live = stage == 'preview'
        owner = row['owner']
        need((len(owner) == 1 and owner[0][0] == KNIFE and positive([owner[0][1]])
              and owner[0][1] != a['pointer']) if live else owner == [], 'knife owner')
        expected = dict.fromkeys('redo_last repeat_last repeat_history undo undo_history undo_redo'.split(),
                                 not live)
        expected.update(redo=False, subdivide=True)
        need(row == dict(a, stage=stage, owner=owner, polls=expected), stage + ' sibling repeat guard')
        need(state == dict(states[0], stage=stage, tool='builtin.select_box' if stage == 'ready'
                           else 'builtin.knife', modal=[], last=[op], mode='EDIT_MESH', active='Cube',
                           mask=[False, False, True], ids={'Cube': ids}, meshes={'Cube': obj}), stage + ' mesh')
    need(result['polls'] == {p['stage']: p['polls'] for p in polls} and result['allowed'] == []
         and result['reproduced'] is False, 'repeat receipt')


def history(key, states, rows):
    # Guard stages keep the same live preview as the existing sibling proof.
    guards = {'blocked', 'rejected', 'focused'}
    check_states('sibling', [dict(s, stage='guard') if s['stage'] in guards else s for s in states])
    first = rows[0]
    need(len(first['layout']) == 6 and positive(first['layout'] + [first['window'], first['scene'],
                                                                first['layer']]), 'source layout')
    anchor = 'Occupied layout anchor' if key == OCC else 'Knife isolated fresh preset'
    ids = states[-1]['ids']
    need(list(ids) == ['Cube', 'Cube.001'] and all(len(pair) == 2 for pair in ids.values()),
         'independent object and mesh IDs')
    for h, s in zip(rows, states, strict=True):
        stage = h['stage']
        live = stage in guards | {'preview', 'duplicate'}
        cut = stage == 'finish-Q'
        owners = ['Cube', 'Cube.001'] if stage in guards | {'duplicate', 'finish-Q'} else ['Cube']
        need(list(s['meshes']) == owners and all(s['meshes'][n]['mesh'] == n and
             s['ids'][n] == ids[n] for n in owners), stage + ' owner mapping')
        steps = [ORIGINAL]
        if stage != 'ready':
            if key != FRESH:
                steps.append(INTERNAL)
            steps.append([anchor, 'EDIT_MESH', False])
        if cut:
            steps.extend([INTERNAL, ['Knife Topology Tool', 'EDIT_MESH', False]])
        need(h['active'] == len(steps)-1 and h['steps'] == steps and h['visible'] ==
             [name for name, _, skip in steps if not skip] and h['redo'] is False and
             h['undo'] is (not live and stage != 'ready') and h['history'] is (not live)
             and h['dirty'] is (stage != 'ready'), stage + ' undo history')
        need(all(h[k] == first[k] for k in ('layout', 'workspace', 'window', 'scene', 'layer'))
             and h['mode'] == 'EDIT_MESH' and h['modal'] == s['modal'] and
             s['last'] == ([KNIFE] if cut else []) and s['active'] == 'Cube' and
             s['tool'] == ('builtin.knife' if live else 'builtin.select_box'), stage + ' context')
        if not cut:
            o = s['meshes']['Cube']
            need(o['history'] == [[2, 0]] and o['active'] == [2, 0], stage + ' original selection')
        if key != OCC:
            op = rows[2]['operators']
            need(h['graph'] == first['graph'] > 0 and h['menu'] == 'MAYA' and
                 h['shelf'] == 'Poly Modeling' and h['preset'] == 'GENERAL' and h['pending'] is False
                 and len(op) == 1 and positive(op) and h['operators'] == (op if live else []),
                 stage + ' preset context')


def occupied(result, rows, h):
    a = rows[0]
    source, target = a['windows']
    uid = str(target['workspace'])
    need(all(positive(w.values()) for w in a['windows']) and
         all(source[k] != target[k] for k in ('window', 'workspace', 'screen')) and
         all(w[k] == h[k] for w in a['windows'] for k in ('scene', 'layer')) and
         source['window'] == h['window'] and h['layout'][:2] == [source['workspace'], source['screen']]
         and source['screen'] in a['layouts'][str(source['workspace'])] and
         a['layouts'][uid] == [target['screen']] and
         sorted(i for group in a['layouts'].values() for i in group) == a['screens'] ==
         sorted(set(a['screens'])), 'target not exclusively occupied')
    for stage, row in zip(('occupied', 'before', 'blocked', 'committed'), rows, strict=True):
        need(row == dict(a, stage=stage), stage + ' occupied layout changed')
    need(result['warning'] is True and result['added'] == [] and result['target'] == uid
         and result['reproduced'] is False, 'occupied receipt')


def preset(key, result, rows, events, points):
    cached = key == CACHED
    source = rows[0]['layout']
    plan = ('STABLE PAGES ' + ('REQUEST STABLE REQUEST STABLE CACHED ' if cached else '') +
            'SCOPE BAR MATCH MATCH CLICK POPUP MATCH MATCH POPUP MATCH MATCH CLICK APPLY '
            'AFTER_APPLY PAGES OBSERVED BOUNDARY BOUNDARY CONTINUE COMPLETE')
    need([e['kind'] for e in events] == plan.split(), 'preset events or unexpected schedule')

    def group(*kinds):
        return [e for e in events if e['kind'] in kinds]

    need(result['case'] == key.split('-')[1] and result['cached'] == group('CACHED') and
         result['pages'] == group('AFTER_APPLY', 'PAGES', 'OBSERVED') and result['schedules'] == []
         and result['stages'] == [h['stage'] for h in rows] and
         result['visible'] == {h['stage']: h['visible'] for h in rows}, 'preset receipt')
    base = events[1]['pages']
    need(base['current'] == source[:2] and not base['pending'] and base['instance'] is None and
         [w[0] for w in base['workspaces'] if w[2] == 'GENERAL'] == [source[0]] and
         all(w[2] != 'MODELING' for w in base['workspaces']) and
         source[1] in dict(base['screens']), 'initial pages')
    layouts = [('GENERAL', source)]
    if cached:
        entry, = group('CACHED')
        page, target = entry['pages'], entry['target']
        layouts += [('MODELING', target), ('GENERAL', source)]
        reg = page['registry']
        need(entry['origin'] == source and positive(target) and len(target) == 6 and
             page['current'] == source[:2] and page['pending'] == [] and
             page['instance'] == target[0] != source[0] and target[1] != source[1] and
             [w[0] for w in page['workspaces'] if w[2] == 'MODELING'] == [target[0]] and
             [w for w in page['workspaces'] if w[2] != 'MODELING'] == base['workspaces'] and
             [s for s in page['screens'] if s[0] != target[1]] == base['screens'] and
             len(page['screens']) == len(base['screens']) + 1 and target[1] not in dict(base['screens'])
             and [[rows[0]['window'], 'MODELING'], target[0]] in reg['presets'] and
             target[0] in {item[0] for item in reg['live']} and reg['timer'] is False, 'cache identity')
        for i, e in enumerate(group('REQUEST')):
            need(e['source'] == layouts[i][1] and e['target'] == layouts[i+1][0]
                 and e['create'] is (i == 0), 'preflight return')
        base = page
    for e, (label, layout) in zip(group('STABLE'), layouts, strict=True):
        need(e['target'] == label and e['layout'] == layout and e['ticks'] >= 12 and e['draws'] >= 1,
             'unstable page')
    scope = group('SCOPE')[0]['scope']
    need(scope == [True, scope[1], [0]] and positive([scope[1]]), 'face isolation')
    bar, = group('BAR')
    popup, hover = group('POPUP')
    labels = popup['rows']
    need(bar['target'] == 'MODELING' and bar['label'] == labels['GENERAL'] == '常规'
         and labels['MODELING'] == '建模 - 标准'
         and hover['rows'] == labels and popup['stage'] == 'MODELING-popup'
         and hover['stage'] == 'MODELING-hover', 'menu labels')
    matches = group('MATCH')
    for m, stage in zip(matches, ('title', 'verify', 'popup-MODELING', 'popup-GENERAL',
                                  'hover-MODELING', 'hover-GENERAL'), strict=True):
        x, y = m['point']
        boxes = popup['boxes'] if stage.startswith('popup') else (
            hover['boxes'] if stage.startswith('hover') else [bar['rect']])
        need(m['stage'] == 'MODELING-' + stage and .75 < m['score'] <= 1 and
             m['label'] == labels['MODELING' if stage.endswith('MODELING') else 'GENERAL'] and
             m['boxes'] == boxes and any(l <= x < r and b <= y < t for l, b, r, t in boxes), 'glyph hit')
    need(result['clicks'] == ['MODELING-button', 'MODELING-item'], 'click order')
    for e, stage, (i, j) in zip(group('CLICK'), result['clicks'], [(0, 1), (2, 4)], strict=True):
        need(e['source'] == source and e['stage'] == stage and e['xy'] == matches[i]['point'] and
             max(abs(x-y) for x, y in zip(e['xy'], matches[j]['point'])) <= 2, 'click target')
    apply, after, seen = group('APPLY', 'AFTER_APPLY', 'OBSERVED')
    need(result['actions'] == [[apply['action'], apply['target']]] == [['PRESET', 'MODELING']] and
         after['error'] == (None if cached else ['_LayoutRejected', 'Workspace layout rejected']),
         'wrong refusal path')
    need(all(e['pages'] == base for e in events[events.index(apply):] if e['kind'] in
             ('APPLY', 'AFTER_APPLY', 'PAGES', 'OBSERVED', 'COMPLETE')) and
         seen['safe'] is True and seen['changed'] == seen['newPages'] == seen['newScreens'] == []
         and .75 <= seen['elapsed'] < math.inf and 0 <= group('PAGES')[1]['elapsed'] <= seen['elapsed'],
         'layout drift or insufficient observation')
    for e, stage in zip(group('BOUNDARY'), ('rejected', 'focused'), strict=True):
        need(e['stage'] == stage and all(e[k] is True for k in
             ('edit', 'elements', 'scene', 'operator', 'geometry', 'stack', 'blocked')), stage + ' boundary')
    cont, = group('CONTINUE')
    xy = cont['points']
    need(cont['key'] == 'Q' and len(xy) == len(set(map(tuple, xy))) == 4 and
         xy[0] == points['X'] and xy[-1] == points['Q'], 'continued stroke')


def timeline(key, log, states, rows, extra):
    need(log.rstrip().endswith('Blender quit') and not re.search(
        r'Traceback|assert(?:ion)? failed|BLI_assert|EXCEPTION_|Not freed memory|^Error:|_FAIL',
        log, re.M | re.I), 'exit or error log')
    path, actual, notes, points = [], [], [], {}
    stage_index = 0
    for line in log.splitlines():
        word, _, payload = line.partition(' ')
        if word in ('WORKSPACE', 'POLL'):
            actual.append(json.loads(json.dumps(ast.literal_eval(payload))))
            path.append(word)
        elif word == 'STAGE':
            need(stage_index < len(states), 'extra STAGE')
            s = states[stage_index]
            stage_index += 1
            need(payload == f"{s['stage']} {s['tool']} {s['modal']} {s['last']} {list(s['meshes'])}",
                 'state trace')
            path.append('@' + s['stage'])
        elif word == 'INPUT':
            button, ctrl, shift, xy = payload.split(' ', 3)
            need(ctrl == str(button in ('ONE', 'X', 'D')) and shift == str(button == 'X'), 'modifiers')
            points[button] = read_json(xy)
            need(len(points[button]) == 2 and positive(points[button]), 'input location')
            path.append(button)
        elif word == 'LAYOUTS':
            stage, _, ids = payload.partition(' ')
            row, = [e for e in extra if e.get('stage') == stage and 'windows' in e]
            need(read_json(ids) == [row['windows'][1]['screen']], 'layout trace')
            path.append(stage)
        elif word.startswith('KNIFE_'):
            path.append(line)
        elif 'WARNING ' + WARNING in line:
            path.append('warning')
        elif 'WARNING ' + WARNING_ZH in line:
            path.append('warning-zh')
        elif word in {e.get('kind') for e in extra} or word in ('SCHEDULE', 'STOP'):
            notes.append(dict(kind=word, **json.loads(json.dumps(ast.literal_eval(payload)))))
            path.append(word)
    need(actual == rows, 'history trace')
    if key == REPEAT:
        expected = 'POLL @ready X POLL @preview ESC POLL @released KNIFE_REPEAT_COMPLETE KNIFE_SIBLING_OK'
    elif key == OCC:
        expected = ('occupied ONE WORKSPACE @isolated X D WORKSPACE @duplicate before warning blocked '
                    'WORKSPACE @blocked Q WORKSPACE @finish-Q committed KNIFE_OCCUPIED_COMPLETE KNIFE_SIBLING_OK')
    else:
        need(notes == extra, 'progress trace')
        expected = ('STABLE PAGES ' + ('REQUEST STABLE REQUEST STABLE CACHED ' if key == CACHED else '') +
                    'WORKSPACE @ready WORKSPACE @anchor ONE SCOPE X WORKSPACE @preview D WORKSPACE @duplicate '
                    'BAR MATCH MATCH CLICK POPUP MATCH MATCH POPUP MATCH MATCH CLICK APPLY warning-zh AFTER_APPLY PAGES '
                    'OBSERVED WORKSPACE @rejected BOUNDARY WORKSPACE @focused BOUNDARY CONTINUE Q WORKSPACE '
                    '@finish-Q COMPLETE KNIFE_REFUSAL_OK')
    need(path == expected.split(), 'event order')
    if key != REPEAT:
        need(points['ONE'] == points['X'] != points['D'] == points['Q'], 'input continuity')
    return points


def audit(folder, key, hashes, exe, files):
    need(key in CASES and folder.resolve(strict=True) == folder, 'invalid case or directory')

    def raw(name):
        path = folder / name
        need(path.resolve(strict=True) == path, 'redirected ' + name)
        data = path.read_bytes()
        files[name] = hashlib.sha256(data).hexdigest()
        return data

    def lines(name):
        return [read_json(line) for line in raw(name + '.jsonl').decode('utf-8-sig').splitlines()]

    result = read_json(raw('result.json').decode('utf-8-sig'))
    names = scripts(key)
    need(result['hashes'] == {n: hashes[n] for n in [exe, *names]}, 'host or script hashes')
    need(result['passed'] is True and not result.get('launchError') and positive([result['samples']])
         and all(type(result[k]) is int and result[k] == 0 for k in ('foreground', 'returncode')), 'launcher')
    states = lines('states')
    rows = lines('polls' if key == REPEAT else 'history')
    stages = {OCC: 'isolated duplicate blocked finish-Q', REPEAT: 'ready preview released'}.get(
        key, 'ready anchor preview duplicate rejected focused finish-Q').split()
    need([s['stage'] for s in states] == [h['stage'] for h in rows] == stages, 'stage sequence')
    extra = lines('layouts') if key == OCC else [] if key == REPEAT else lines('progress')
    points = timeline(key, raw('events.log').decode('utf-8-sig'), states, rows, extra)
    if key == REPEAT:
        repeat(result, states, rows, read_json(raw('bindings.json').decode('utf-8-sig')))
    else:
        history(key, states, rows)
        if key == OCC:
            occupied(result, extra, rows[0])
        else:
            preset(key, result, rows, extra, points)
            for shot in ('MODELING-bar', 'MODELING-title-hover', 'MODELING-popup', 'MODELING-hover',
                         'MODELING-closed', 'duplicate', 'rejected', 'focused', 'finish-Q'):
                check_png(raw(shot + '.png'))
    need(all(digest(folder / name) == value for name, value in files.items()), 'evidence changed')
    return dict(stages=stages, samples=result['samples'], driver=names[0])
