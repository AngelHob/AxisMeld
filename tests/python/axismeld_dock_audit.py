# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline evidence predicates for the private desktop dock checks."""
import re
from struct import unpack


CASES = {
    'dockRight': ('dock_popup_target', '--case right', 'POPUP_TARGET_OK candidate'),
    'dockStale': ('dock_popup_target', '--case stale', 'POPUP_TARGET_OK candidate'),
    'dockBoundary': ('dock_boundary', '', 'BOUNDARY_OK'),
}
HELPERS = ('docking_events', 'bar_controls_events', 'dock_audit')
BOUNDARY = ('maya-edge', 'locked-edge', 'locked-strip', 'locked-view', 'blender-edge', 'blender-view')
SHOTS = ('idle', 'press', 'open', 'first', 'second', 'last', 'hover', 'result')
EDGE = 'SCREEN_OT_area_options'
DOCK = 'SCREEN_OT_axismeld_dock'
HOTBOX = 'VIEW3D_OT_axismeld_hotbox'


def route(text):
    return re.findall(r'Handle event 3 win \S+ op (\w+)', text)


def between(data, first, last):
    return data.split('CAPTURE '+first+'\n', 1)[1].split('CAPTURE '+last+'\n', 1)[0]


def check_commands(data, expected):
    actual = re.findall(r'(?m)\| (Started|Finished|Cancelled:) bpy\.ops\.screen\.axismeld_dock\((.*)\)$', data)
    assert actual == [(status, args) for args, end in expected for status in ('Started', end)], actual


def action(name, index=0):
    return f"action='{name}', index={index}, x=0, y=0", 'Finished'


def valid_xy(pair, size):
    assert len(pair) == 2 and all(type(i) is int and 0 < i < limit for i, limit in zip(pair, size))


def boundary(rows, data, result, hashes, size):
    assert [r['case'] for r in rows] == list(BOUNDARY)
    assert set(result['routes']) == set(BOUNDARY)
    check_commands(data, [action('DUPLICATE'), action('ALIGN_LEFT'), ('', 'Finished')])
    lock = 'Finished bpy.ops.workspace.axismeld_layout_lock()'
    assert data.count(lock) == 1 and lock in between(data, 'maya-edge-press', 'locked-edge-idle')
    assert rows[0]['point'] == rows[1]['point'] == rows[4]['point']
    assert rows[0]['point'][0] < rows[2]['point'][0] < min(rows[i]['point'][0] for i in (3, 5))
    assert len(set(hashes[k+'-press'] for k in BOUNDARY)) == len(BOUNDARY)
    for row in rows:
        case = row['case']
        valid_xy(row['point'], size)
        assert set(row['polls']) == {'area_split', 'area_join', 'area_swap'}
        assert all(v is (not case.startswith('locked-')) for v in row['polls'].values())
        assert row['modals'] == ([HOTBOX] if case == 'locked-view' else [])
        n, total = row['changed'], row['screen_changed']
        assert type(n) is type(total) is int and 0 <= n <= total <= size[0]*size[1]
        assert (n < 250 if case == 'locked-strip' else n > 1000)
        assert (hashes[case+'-idle'] != hashes[case+'-press']) or total == 0
        text = between(data, case+'-idle', case+'-press')
        calls = route(text)
        assert result['routes'][case] == calls, case
        if case.endswith('-edge'):
            assert calls == [EDGE] and 'Started bpy.ops.screen.area_options()' in text
            assert 'SCREEN_OT_area_options(), handled,' in text and 'Cancelled: bpy.ops.screen.area_options' not in text
        elif case == 'locked-strip':
            assert calls in ([DOCK], [EDGE, DOCK]) and 'Finished bpy.ops.screen.axismeld_dock()' in text
            assert EDGE not in calls or 'SCREEN_OT_area_options(), un-handled,' in text
        elif case == 'locked-view':
            assert calls == ['WM_OT_axismeld_command', HOTBOX]
            assert 'Started bpy.ops.wm.axismeld_command(command="context.component_hotbox"' in text
        else:
            assert calls == ['WM_OT_call_menu']
            assert 'Started bpy.ops.wm.call_menu(name="VIEW3D_MT_object_context_menu")' in text
    assert route(data) == [op for k in BOUNDARY for op in result['routes'][k]]


def menu_command(text, point, count):
    state, = re.findall(r"""Started bpy\.ops\.screen\.axismeld_dock\(action='CLOSE', menu_state="(\d+:\d+)",""", text)
    n, value = map(int, state.split(':'))
    assert n == count and 0 < value < 2**64
    x, y = point
    return f"""action='CLOSE', menu_state="{state}", group=False, index=1, x={x}, y={y}"""


def popup(rows, data, result, hashes, size, right):
    stages = ['control-open', 'control-result']
    if not right:
        stages += ['stale-open', 'shifted', 'stale-result', 'fresh-open', 'fresh-result']
    assert result['case'] == ('right' if right else 'stale')
    assert result['mode'] == 'candidate' and result['reproduced'] is False
    assert result['stages'] == [r['stage'] for r in rows] == stages
    traces = []
    for row in rows:
        views = row['views']
        assert all(type(v) is int and v > 0 for v in views.values())
        assert len(set(views.values())) == len(views)
        assert views['77'] == row['active'] == rows[0]['active']
        record = dict(stage=row['stage'], views={int(k): v for k, v in views.items()}, active=row['active'])
        if row['stage'] != 'shifted':
            field = 'point' if row['stage'].endswith('-open') else 'click'
            valid_xy(row[field], size)
            record[field] = tuple(row[field])
        traces.append('POPUP '+repr(record))
    assert traces == [s for s in data.splitlines() if s.startswith('POPUP ')]
    initial = rows[0]['views']
    assert set(initial) == {'35', '52', '77'}
    assert rows[1]['views'] == {k: initial[k] for k in ('52', '77')}
    point = rows[0]['point']
    assert (point[0] > size[0]//2) == right
    if not right:
        old = rows[2]['views']
        assert set(old) == set(initial) and old['35'] == initial['52']
        assert rows[2]['point'] == rows[5]['point'] == point
        assert rows[3]['views'] == rows[4]['views'] == rows[5]['views'] == {k: old[k] for k in ('52', '77')}
        assert rows[6]['views'] == {'77': initial['77']}
    assert re.search(r'Handle event 1 win \S+ op SCREEN_OT_axismeld_dock', data)
    commands = [action('DUPLICATE')]*2 + [action('ALIGN_RIGHT' if right else 'ALIGN_LEFT'), ('', 'Cancelled:')]
    expected_route = []
    menus = []
    for case in (('control',) if right else ('control', 'stale', 'fresh')):
        ids = {k: hashes[case+'-'+k] for k in SHOTS}
        assert ids['last'] == ids['hover'] and ids['press'] == ids['open']
        assert len({ids[k] for k in ('idle', 'first', 'second', 'last', 'result')}) == 5
        assert ids['press'] not in (ids['idle'], ids['result'])
        press = between(data, case+'-idle', case+'-press')
        calls = route(press)
        assert calls in ([DOCK], [EDGE, DOCK]) and 'Finished bpy.ops.screen.axismeld_dock()' in press
        assert EDGE not in calls or 'SCREEN_OT_area_options(), un-handled,' in press
        expected_route.extend(calls)
        if case == 'stale':
            commands += [action('SELECT', 1), action('DUPLICATE'), action('SELECT', 3)]
            assert "Finished bpy.ops.screen.axismeld_dock(action='CLOSE', index=1, x=0, y=0)" in between(
                data, 'stale-open', 'stale-first')
        commands.append(('', 'Finished'))
        if case == 'stale':
            commands.append(action('CLOSE', 1))
        command = menu_command(between(data, case+'-hover', case+'-result'), point, 2 if case == 'fresh' else 3)
        assert command not in menus
        menus.append(command)
        commands.append((command, 'Cancelled:' if case == 'stale' else 'Finished'))
    assert route(data) == expected_route
    check_commands(data, commands)


def observations(key, fetch, decode, image):
    assert __debug__ and key in CASES
    result = decode(fetch('result.json'))
    assert result['passed'] is True and result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
    rows = [decode(line) for line in fetch('states.jsonl').decode('utf-8-sig').splitlines()]
    data = fetch('events.log').decode('utf8', 'replace').replace('\r\n', '\n')
    assert data.rstrip().endswith('Blender quit') and data.splitlines().count(CASES[key][2]) == 1
    assert not any(x in data for x in ('Traceback', 'Error: Python', 'BLI_assert', 'Not freed memory',
                                        'EXCEPTION_ACCESS_VIOLATION', "Writing: 'crash"))
    assert data.count('Finished bpy.ops.workspace.axismeld_maya_layout()') == 1
    if key == 'dockBoundary':
        cases, suffixes = BOUNDARY, ('idle', 'press')
    else:
        cases, suffixes = (('control',) if key == 'dockRight' else ('control', 'stale', 'fresh')), SHOTS
    shots = [k+'-'+suffix for k in cases for suffix in suffixes]
    assert re.findall(r'(?m)^CAPTURE (.+)$', data) == shots
    assert re.findall(r'Finished bpy\.ops\.screen\.screenshot\(filepath=".*[\\/]([\w-]+)\.png"\)', data) == shots
    hashes = {k: image(k+'.png') for k in shots}
    size, = {unpack('>II', fetch(k+'.png')[16:24]) for k in shots}
    assert min(size) > 0
    if key == 'dockBoundary':
        boundary(rows, data, result, hashes, size)
    else:
        popup(rows, data, result, hashes, size, key == 'dockRight')
    return result
