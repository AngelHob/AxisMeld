# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Interaction state and event predicates. Inputs are loaded by check_interactions.py."""
import re

import axismeld_dock_audit as dock


CASES = {
    **dock.CASES,
    'shelfPage': ('shelf_duplicate_events', '', 'SHELF_DUPLICATE_OK'),
    'shelfNames': ('shelf_duplicate_events', '--names-only', 'SHELF_DUPLICATE_OK'),
    'shelfdrag': ('bar_controls_events', '--drag-conflict candidate', 'SHELF_DRAG_COMPLETE candidate'),
    'escapeOther': ('marking_escape', '--other-gestures', 'MARKING_ESCAPE_OK'),
    'escape': ('marking_escape', '', 'MARKING_ESCAPE_OK'),
    'closure': ('path_closure', '', 'PATH_CLOSURE_OK candidate'),
    'shelf': ('bar_controls_events', '--adjacent-only', 'AXISMELD_ADJACENT_PASS'),
    'targets': ('channel_actions', '--only targets', 'AXISMELD_CHANNEL_ACTIONS_PASS'),
    'mark': ('marking_edge', '', 'MARKING_EDGE_OK'),
    'time': ('time_bookmark_history', '', 'BOOKMARK_HISTORY_OK candidate'),
    'lasso': ('handoff_lasso', '', 'LASSO_HANDOFF_OK candidate'),
    'late': ('workspace_late_window', '', 'LATE_WINDOW_OK candidate'),
    'hide': ('masked_hide_snap', '', 'SNAP_DONE'),
    'direct': ('masked_membership', '--case direct', 'MASKED_MEMBERSHIP_DONE False'),
    'same': ('masked_membership', '--case same-tick', 'MASKED_MEMBERSHIP_DONE False'),
}
HELPERS = {
    'closure': 'isolate_path panel_isolate_window isolate_loop_events',
    'lasso': 'panel_isolate_window isolate_loop_events',
    'hide': 'masked_snap panel_isolate_window duplicate_scope isolate_snap_events monitor_runner test_environment',
    'direct': 'panel_isolate_window isolate_loop_events duplicate_scope',
}
HELPERS['same'] = HELPERS['direct']


def stages(rows, names):
    assert [v['stage'] for v in rows] == names.split(), names


def closure(rows):
    probes = {'gap-edge': ([4, 2], 3), 'gap-face': ([4, 12, 3], 11),
              'boundary-edges': ([[3, 4], [4, 12], [11, 12], [2, 3]], [3, 11]),
              'keep-face': ([11, 12, 19, 20, 4, 2], 3)}
    assert [r['case'] for r in rows] == list(probes) and len({r['session'] for r in rows}) == 1
    for r in rows:
        inputs, dst = probes[r['case']]
        domain = 'POINT' if isinstance(dst, int) else 'EDGE'
        assert r['ok'] is True and r['mode'] == 'candidate' and r['session'] > 0
        assert (r['inputs'], r['dst']) == (inputs, dst) and r['mask'] == [i for i in range(14) if i % 7 != 3]
        result = r['results']
        assert result['left']['before'] == result['right']['before']
        assert result['left']['actual'] == r['bounded'] != result['right']['actual']
        for side in ('left', 'right'):
            v = result[side]
            b, a = v['before'], v['after']
            assert v['ok'] is True and v['status'] == ['FINISHED']
            assert all(b[k] == a[k] for k in ('stable', 'active', 'seams', 'float_layers'))
            edges = [sorted(e) for e in b['stable']['edges']]
            assert len(edges) == 37 and len(b['stable']['faces']) == 14 and not b['stable']['hidden']
            def ref(item):
                return [domain, item if domain == 'POINT' else edges.index(item)]
            assert b['history'][-1] == ref(inputs[-1]) and a['history'] == b['history'][:-1] + [ref(dst)]
            keep_e, keep_f = set(), set()
            for state, items in ((b, inputs), (a, inputs + [dst])):
                if domain == 'POINT':
                    points = set(items)
                    for u in points:
                        for w in (u+1, u+8):
                            if w in points and (w == u+8 or u % 8 != 7):
                                if state is b or side == 'right' or u % 8 != 3 or w == u+8:
                                    keep_e.add((u, w))
                else:
                    keep_e = set(map(tuple, items))
                    points = {p for e in items for p in e}
                for i in range(14):
                    j = i + i//7
                    if state is b or side == 'right' or i % 7 != 3:
                        if {(j,j+1),(j,j+8),(j+1,j+9),(j+8,j+9)} <= keep_e:
                            keep_f.add(i)
                want = dict(POINT=sorted(points), EDGE=sorted(map(list, keep_e)), FACE=sorted(keep_f))
                sel = state['selection']
                assert all(0 <= n < 37 for n in sel['EDGE'])
                assert dict(sel, EDGE=sorted(edges[n] for n in sel['EDGE'])) == want, r['case']
            assert v['actual'] == v['expected'] == want


def shelf(rows):
    a, b = rows
    assert [a['action'], b['action']] == ['remove-after', 'restore']
    assert a['slot'] == b['slot'] == ['相邻移除', 0, 'move']
    assert a['items'] == ['move', '|', 'move'] and a['recovery'] == [1, '|', a['items']]
    assert b['items'] == ['move', '|', '|', 'move'] and b['recovery'] is None
    assert a['click'] != b['click'] and all(len(r['click']) == 2 and min(r['click']) > 0 for r in rows)


def targets(rows):
    stages(rows, 'original switched old-command new-command undo')
    a, b, c, d, e = rows
    assert c['result'] == ['CANCELLED'] and b['objects'] == c['objects'] == e['objects']
    assert all(re.fullmatch('[0-9a-f]{64}', r['targets']) for r in (b, d)) and b['targets'] != d['targets']
    assert len({o['uid'] for o in a['objects']}) == 3 and len({o['mesh'] for o in a['objects']}) == 1
    assert [o['name'] for o in a['objects']] == ['Source', 'Other', 'Replacement']
    assert a['objects'][1]['drivers'] == [['location', 2, '8.0']] and a['objects'][1]['locks'] == [False, True, False]
    for row in rows:
        assert row['actions'] == (['ReplacementAction', 'SourceAction'] if row is d else [])
        for i, (old, obj) in enumerate(zip(a['objects'], row['objects'], strict=True)):
            selected = i != (2 if row is a else 1)
            keys = [['location', 0, [[1., (3., 6., 11.)[i]]]]] if selected and row is d else []
            assert obj == dict(old, select=selected, keys=keys)


def mark(rows):
    seq = ('event event cancel cancel-boxes event cancel-uv cancel-uv-boxes event cancelled '
           'event event object object-boxes event object-uv object-uv-boxes event event event '
           'dispatch reopened vertex vertex-boxes event vertex-uv vertex-uv-boxes event dispatch finished')
    stages(rows, seq)
    commands = [['mode.object', ['FINISHED']], ['selection.vertex_mode', ['FINISHED']]]
    origin = rows[0]['pos']
    for i, r in enumerate(rows):
        assert r['commands'] == commands[:int(i >= 19)+int(i >= 27)]
        assert r['mode'] == ('OBJECT' if 19 <= i < 27 else 'EDIT_MESH')
        assert r['modals'] == ([] if i in (0,1,8,9,10,28) else ['VIEW3D_OT_axismeld_hotbox'])
        if r['stage'] == 'event':
            key = i in (1,7,10,16,18,26)
            assert r['kind'] == ('RIGHTMOUSE' if key else 'MOUSEMOVE')
            assert r['value'] == ('PRESS' if i in (1,10,18) else 'RELEASE' if key else 'NOTHING')
            assert (r['pos'] == origin) == (i in (0,1,7,9,10,17,18))
    for i in (3, 12, 22):
        boxes, sub = (set(map(tuple, rows[j]['boxes'])) for j in (i, i+3))
        assert boxes and sub - boxes
        for event, bounds in ((i+1, boxes), (i+4, sub)):
            if event != 7:
                x, y = rows[event]['pos']
                assert any(l < x < r and b < y < t for l,b,r,t in bounds)


def time_case(rows):
    stages(rows, 'animated undo-key revisit redo-key change undo-range redo-range')
    a, b, c, d, e, f, g = [r['history'] for r in rows]
    assert b == c and d == a and g == e and b['steps'] == a['steps'] and f['steps'] == e['steps']
    assert e['steps'][:-1] == a['steps'] and b['index']+1 == a['index'] == f['index'] == e['index']-1
    assert [h['redo'] for h in (a,b,c,d,e,f,g)] == [False, True, True, False, False, True, False]
    for i, r in enumerate(rows):
        assert r['preview'] == ([True,80,93] if i in (4,6) else [True,30,60])
        assert r['markers'] == [['[AM+31f] Take A',30], ['[AM+14f] Take B',80]]
        assert r['keys'] == [['location',0,33.,1.], ['location',0,52.,3.]][:1 if i in (1,2) else 2]
        if i in (1,2,4):
            assert (r['frame'],r['subframe']) == ((30,0.) if i == 2 else (84,.5))

def lasso(rows):
    assert len(rows) == 8
    empty = dict(POINT=[], EDGE=[], FACE=[])
    full = dict(POINT=list(range(24)), EDGE=list(range(37)), FACE=list(range(14)))
    for i, r in enumerate(rows):
        line = i < 4
        phase = i % 4
        assert r['mode'] == 'candidate'
        assert r['stage'] == ('line-' if line else 'triangle-') + ('drag','key','release','undo')[phase]
        assert r['tool'] == ('builtin.select_box' if not phase else 'builtin.move' if line else 'builtin.rotate')
        assert r['modal'] == (['VIEW3D_OT_select_lasso'] if not phase else [])
        points = r['points']
        assert points == rows[i-phase]['points'] and len(points) == 5
        if line:
            assert len({p[1] for p in points}) == 1 and len({p[0] for p in points}) == 5
        else:
            assert points[0] == points[-1] and points[3][1] > points[0][1]
        want = (full if phase < 3 else empty) if line else (dict(empty, POINT=[11]) if phase in (1,2) else empty)
        assert r['actual'] == r['expected'] == want


def late(rows):
    stages(rows, 'original activated opened settled general modeling')
    assert [r['pending'] for r in rows] == [False,True,True,False,False,False]
    assert [len(r['children']) for r in rows] == [1,1,2,1,1,1]
    original, old, opened, saved, general, modeling = [r['children'][0] for r in rows]
    assert original['labels'] == ['Original'] and old['screen'] != original['screen']
    assert all(original[k] == old[k] for k in ('window','stereo','bounds'))
    assert saved['labels'] == ['Opened after activation'] and saved['window'] != old['window']
    assert old in rows[2]['children'] and saved in rows[2]['children']
    assert rows[0]['main']['workspace'] != rows[1]['main']['workspace']
    for i,r in enumerate(rows):
        assert 'VIEW_3D' in r['main']['editors'] and r['main']['screen'] == rows[int(i not in (0,4))]['main']['screen']
        assert all(c['workspace'] == r['main']['workspace'] for c in r['children'])
    for actual, expected in ((general,original),(modeling,saved)):
        assert all(actual[k] == expected[k] for k in ('screen','workspace','bounds','editors','labels'))


def hide(rows):
    assert [r['stage'] for r in rows] == ['setup'] + [s+'-'+k for s in ('right','left')
                                                     for k in ('hit','hide','show','cancelled')]
    first = rows[0]
    assert first['copy']['independent'] and first['source']['selection'] == dict(POINT=[8], EDGE=[], FACE=[])
    assert first['copy']['vertices'] == first['source']['stable']['vertices']
    assert first['session'] > 0 and all(r['session'] == first['session'] for r in rows)
    for offset in (1,5):
        section = rows[offset:offset+3]
        assert section[0]['modal'] and len({r['modal'] for r in section}) == 1
        for i,r in enumerate(section):
            assert r['hidden'] == (i == 1) and r['visibleRight'] == (i != 1)
            assert r['onlySelectable'] is r['hideViewport'] is r['hideSelect'] is False
            assert all(r[k] == first[k] for k in ('uid','mesh')) and not r['errors']
            x,y,z = r['actual']
            assert r['scale'] > 40 and abs(z - (.32 if i == 1 else 1.5)) <= .0001
            assert max(abs(x - (-2.04,-1.74,-1.43)[i]), abs(y-3.16)) <= 2/r['scale']


def membership(rows):
    stages(rows, 'capture capture capture capture capture initial hidden unhidden removed later')
    shots = rows[5:]
    assert len({(r['session'],r['uid']) for r in shots}) == 1 and shots[0]['session'] > 0
    for i,r in enumerate(shots):
        assert rows[i]['values'] == {k:v for k,v in r.items() if k not in ('pixels','shapes')}
        assert r['faces'] == [0,1,7,8] and not r['nativeVisible'] and not r['localBit']
        assert r['hidden'] == (i == 1)
        expected = [2, 2 if i in (0,2) else 0, 7, 0 if i == 1 else 7]
        assert r['shapes'] == [{2:'west',0:'empty',7:'full'}[x] for x in expected]
        for values,n in zip(r['pixels'], expected, strict=True):
            bits = [1 if .12 < v <= 1 else 0 if 0 <= v < .06 else -1 for v in values]
            assert bits == ([1]*n + [0]*(7-n))*2


def shelfdrag(rows, *, after_control=False):
    expected = ['control', 'switch', 'edit', 'cross', 'second']
    assert [r['case'] for r in rows] == (expected[1:] if after_control else expected)
    first, second = rows[0]['sender'], rows[-1]['sender']
    assert first and second and first != second
    a, b = ['move','rotate','move','scale'], ['move','scale','move','rotate']
    for r in rows:
        case = r['case']
        assert r['sender'] == (second if case == 'second' else first)
        assert r['receiver'] == (second if case in ('cross','second') else first)
        assert r['source'] == ('同步编辑' if case == 'second' else '拖动来源')
        assert r['active'] == ('拖动来源' if case in ('control','edit') else '同步编辑')
        before = [a[:-1] if case == 'edit' else a, b]
        after = list(before)
        if case == 'control':
            after[0] = a[1:] + a[:1]
        if case == 'second':
            after[1] = b[1:] + b[:1]
        assert r['before'] == before and r['after'] == after, case
        changed = case in ('control', 'second')
        assert r['calls'] == ([['move', 0, -1, ['FINISHED']]] if changed else []), case


def escape(rows):
    seq = (
        'origin down cancel move esc cancel-guard up release cancel-clean '
        'origin down control move release dispatch control-released '
        'origin down restart move esc restart-guard release restart-clean '
        'origin down second move up second-after-old-release release dispatch second-released '
        'origin down tool move esc tool-guard release tool-clean '
        'origin w-down move-armed up move-after-old-release w-up finished'
    ).split()
    events = dict(origin=('MOUSEMOVE','NOTHING'), down=('RIGHTMOUSE','PRESS'),
                  move=('MOUSEMOVE','NOTHING'), release=('RIGHTMOUSE','RELEASE'),
                  esc=('ESC','PRESS'), up=('ESC','RELEASE'))
    events.update({'w-down':('W','PRESS'), 'w-up':('W','RELEASE')})
    hotbox = 'VIEW3D_OT_axismeld_hotbox'
    guard = hotbox + '_release_guard'
    commands = [['selection.vertex_mode',['FINISHED']], ['selection.face_mode',['FINISHED']]]
    origin = point = rows[0]['pos']
    assert len(origin) == 2 and min(origin) > 0
    count = planned = 0
    modals = []
    for i, (token, r) in enumerate(zip(seq, rows, strict=True)):
        if token == 'origin' and seq[i-1] in ('cancel-clean','restart-clean'):
            planned += 1
        if token == 'dispatch':
            count += 1
        if token in ('cancel','control','restart','second','tool','move-armed'):
            modals = [hotbox]
        elif token.endswith('-guard'):
            modals = [guard]
        elif token.endswith(('-clean','-released')) or token == 'finished':
            modals = []
        assert r['modals'] == modals and r['mode'] == 'EDIT_MESH', token
        assert r['commands'] == commands[:count] and r['expected'] == commands[:planned], token
        assert r['selection'] == dict(mask=[count == 1, False, count != 1],
                                     selected=[list(range(n)) for n in (8,12,6)]), token
        if token in events:
            assert r['stage'] == 'event' and (r['kind'], r['value']) == events[token], token
            if token == 'origin':
                point = origin
            if token == 'move':
                point = r['pos']
                assert len(point) == 2 and point != origin
                if seq[i-1] == 'control':
                    assert point[0] < origin[0]
                elif seq[i-1] == 'second':
                    assert point[1] < origin[1]
                else:
                    assert point[1] > origin[1]
            assert r['pos'] == point, token
        else:
            assert r['stage'] == token, token
    assert rows[-1]['tool'] == 'builtin.move'


def escape_other(rows):
    origin = rows[0]['pos']
    assert len(origin) == 2 and min(origin) > 0
    assert len(rows) == 38
    selection = dict(mask=[False, False, True], selected=[list(range(n)) for n in (8,12,6)])
    hotbox = ['VIEW3D_OT_axismeld_hotbox']
    guard = [hotbox[0] + '_release_guard']
    expected = []

    def record(stage, modals, **fields):
        expected.append(dict(stage=stage, mode='EDIT_MESH', selection=selection,
                             expected=[], commands=[], modals=modals, **fields))

    def event(kind, value, modals, pos=origin, **mods):
        record('event', modals, kind=kind, value=value, pos=pos, **mods)

    for label, key, shift in [('main','SPACE',False), ('modeling','RIGHTMOUSE',True)]:
        north = rows[len(expected)+3]['pos']
        assert len(north) == 2 and north[1] > origin[1] and abs(north[0]-origin[0]) <= 2
        event('MOUSEMOVE','NOTHING',[])
        event('RIGHTMOUSE','PRESS',[])
        record(label+'-cancel',hotbox)
        event('MOUSEMOVE','NOTHING',hotbox,north)
        event('ESC','PRESS',hotbox,north)
        record(label+'-cancel-guard',guard)
        event('RIGHTMOUSE','RELEASE',guard,north)
        record(label+'-cancel-clean',[])
        event('MOUSEMOVE','NOTHING',[])
        if shift:
            event('LEFT_SHIFT','PRESS',[],shift=True)
        event(key,'PRESS',[],shift=shift)
        record(label+'-armed',hotbox)
        event('ESC','RELEASE',hotbox,shift=shift)
        record(label+'-old-release',hotbox)
        event('ESC','PRESS',hotbox,shift=shift)
        record(label+'-fresh-cancel',guard)
        event('ESC','RELEASE',guard,shift=shift)
        event(key,'RELEASE',guard,shift=shift)
        if shift:
            event('LEFT_SHIFT','RELEASE',guard)
        record(label+'-clean',[])
    for i, (actual, wanted) in enumerate(zip(rows, expected, strict=True)):
        assert actual == wanted, (i, wanted['stage'], actual)


def shelf_names(rows):
    """Verify one press per action and distinguish a focused prompt from a native form."""
    assert rows[0]['stage'] == 'setup' and rows[0]['locale'] == 'zh_HANS'
    width, height = rows[0]['size']
    assert 900 <= width <= 1024 and height >= 650
    original = rows[0]['tabs']
    assert len(original) == len(set(original)) and 'Animation' in original
    observed, pending = [], None
    for r in rows:
        stage = r['stage']
        assert not r['modals']
        if stage != 'event':
            assert pending is None
            observed.append(stage)
            continue
        point, key, value = r['point'], r['key'], r['value']
        assert 0 <= point[0] < width and 0 <= point[1] < height
        if value == 'RELEASE':
            assert pending == (key, point)
            pending = None
        else:
            assert pending is None
            if key == 'MOUSEMOVE':
                assert value == 'NOTHING'
            else:
                assert value == 'PRESS'
                if len(key) == 1:
                    assert r['unicode'] == key.lower()
                pending = key, point
            observed.append(key)
    assert pending is None and re.fullmatch('[a-f0-9]{64}', rows[-1]['profile'])
    return ' '.join(observed)


def shelf_page(rows):
    menu = ('MOUSEMOVE LEFTMOUSE HOME DOWN_ARROW DOWN_ARROW RIGHT_ARROW '
            'HOME DOWN_ARROW DOWN_ARROW DOWN_ARROW')
    assert shelf_names(rows) == (
        f'setup {menu} cancel-editor RET cancel-name field ESC cancelled '
        f'{menu} copy-editor RET copy-name field R E V I E W typed RET '
        'after-enter confirmed reloaded verified')
    original = rows[0]['tabs']
    assert 'review' not in original
    copied = original.copy()
    copied.insert(copied.index('Animation') + 1, 'review')
    # Each input is logged before dispatch. The release already sees the committed name.
    assert (rows[-5]['key'], rows[-5]['value']) == ('RET', 'RELEASE')
    assert all(r['tabs'] == original and r['active'] == 'Animation' for r in rows[1:-5])
    assert all(r['tabs'] == copied and r['active'] == 'review' for r in rows[-5:])
    final = rows[-1]
    assert len(final['source']) == 8 and final['source'][-2:] == ['|', '|']
    assert final['copy'] == final['source'][:-1]


def shelf_prompts(rows):
    assert shelf_names(rows) == (
        'setup MOUSEMOVE create Q W E R NUMPAD_ENTER created C U S T O M I Z E D RET '
        'renamed D R A F T ESC cancel-create N A T I V E RET native-edit RET names-verified')
    start = rows[0]['tabs']
    assert not {'qwer','customized','draft'}.intersection(start)
    name = None
    for r in rows[1:]:
        if r.get('value') == 'RELEASE':
            if r['key'] == 'NUMPAD_ENTER':
                name = 'qwer'
            elif name == 'qwer' and r['key'] == 'RET':
                name = 'customized'
        assert r['tabs'] == (start + [name] if name else start)
        assert r['active'] == (name or 'Animation')
    assert rows[-1]['calls'] == [['native','kept']]


def observations(key, fetch, decode, image):
    if key in dock.CASES:
        return dock.observations(key, fetch, decode, image)
    name = dict(shelfPage='events.jsonl', shelfNames='events.jsonl', shelfdrag='drag.jsonl', escape='events.jsonl', escapeOther='events.jsonl', shelf='adjacent.json', targets='targets.jsonl', mark='events.jsonl',
                direct='diagnostics.jsonl', same='diagnostics.jsonl').get(key,'states.jsonl')
    raw = fetch(name).decode('utf-8-sig')
    rows = decode(raw) if key == 'shelf' else [decode(line) for line in raw.splitlines()]
    checker = dict(shelfPage=shelf_page, shelfNames=shelf_prompts,
                   shelfdrag=shelfdrag, escape=escape, escapeOther=escape_other, closure=closure, shelf=shelf, targets=targets, mark=mark, time=time_case,
                   lasso=lasso, late=late, hide=hide, direct=membership, same=membership)[key]
    checker(rows)
    marker = CASES[key][2]
    log = ('run.log' if key in ('shelf','shelfdrag') else 'events.log')
    data = fetch(log).decode('utf8','replace').replace('\r\n', '\n')
    assert data.rstrip().endswith('Blender quit') and data.splitlines().count(marker) == 1, marker
    assert not any(x in data for x in ('Traceback', 'Error: Python', 'BLI_assert failed', 'Not freed memory',
                                        'EXCEPTION_ACCESS_VIOLATION', 'Writing: ' + chr(39) + 'crash'))
    receipt = ('monitor.json' if key in ('shelf','shelfdrag') else 'result.json')
    result = decode(fetch(receipt))
    assert result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
    assert key == 'shelf' or result['passed'] is True
    shots = []
    if key in ('shelfPage', 'shelfNames'):
        assert result['names_only'] is (key == 'shelfNames')
        shots = (['create', 'created', 'renamed', 'cancel-create', 'native-edit'] if key == 'shelfNames'
                 else ['cancel-editor', 'cancel-name', 'cancelled', 'copy-editor', 'copy-name', 'typed',
                       'after-enter', 'confirmed', 'reloaded'])
    if key == 'shelfdrag':
        assert result['mode'] == 'candidate' and result['reproduced'] is False and 'BLI_assert' not in data
        shots = [r['case']+'-'+action for r in rows for action in ('press','release')]
    if key == 'escapeOther':
        shots = ['main-cancel','modeling-cancel']
    if key == 'escape':
        shots = ['cancel','control','restart','second','tool']
    if key == 'shelf':
        shots = [r['action']+'-'+k for r in rows for k in ('first','second','target','hover','result')]
        for r in rows:
            assert 'CLICK {} {} {}'.format(r['action'],*r['click']) in data.splitlines()
    if key == 'targets':
        assert result['only'] == key and result['cases'] == 3
        assert re.findall(r'(?m)^CHANNEL_CASE (.+)$',data) == ['unchanged-active-'+w for w in ('rejected','reopened','undo')]
        shots = ['targets-'+k for k in ('ab','ac','keyed','undo')]
    if key == 'mark':
        shots = [r['stage'][:-6] for r in rows if r['stage'].endswith('-boxes')]
    if key in ('closure','lasso','late','time'):
        assert result['mode'] == 'candidate'
        if key in ('closure','lasso'):
            assert result['candidate_passed'] is True and result['baseline_reproduced'] is False
        else:
            assert result['reproduced'] is False
    if key == 'closure':
        assert result['failures'] == []
    if key in ('targets','late'):
        assert result['stages'] == [r['stage'] for r in rows]
    if key in ('direct','same'):
        assert result['case'] == ('direct' if key=='direct' else 'same-tick')
        assert result['baseline'] is result['reproduced'] is False
        assert result['observed'] == {r['stage']:r['shapes'] for r in rows[5:]}
        shots = list(result['observed'])
    if key == 'hide':
        assert result['depths'] == {r['stage']:r['actual'][2] for r in rows if 'actual' in r}
        shots = list(result['depths'])
    for shot in shots:
        checksum = image(shot + '.png')
        if key == 'hide':
            assert checksum == next(r['image'] for r in rows if r['stage']==shot)
    return result
