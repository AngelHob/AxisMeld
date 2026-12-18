# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Serial Windows acceptance checks for viewport isolation, point sets, mesh separation and joining."""
import argparse
from contextlib import contextmanager
from hashlib import file_digest, sha256
import json
import math
from pathlib import Path
import subprocess
import sys


TESTS = Path(__file__).resolve().parents[2] / 'tests/python'
QUICK = ('defaults-switch', 'scope', 'directories-data', 'partition-boundary')
ISOLATION = {
    'defaults-switch': ('isolate_defaults', '--case', 'switch'),
    'defaults-factory': ('isolate_defaults', '--case', 'factory'),
    'scope': ('isolate_scope',),
    'scope-disabled': ('isolate_scope', '--disabled'),
    'panel-window': ('panel_isolate_window',),
    'directories-data': ('face_bookmark_directories', '--case', 'data'),
    'directories-window': ('face_bookmark_directories', '--case', 'window'),
    'directories-copies': ('face_bookmark_directories', '--case', 'copies'),
    'directories-data-shared': ('face_bookmark_directories', '--case', 'data', '--shared'),
    'directories-window-shared': ('face_bookmark_directories', '--case', 'window', '--shared'),
    'menu': ('face_bookmark_menu',),
    'recall': ('face_bookmark_recall', '--case', 'recall'),
    'reopen': ('face_bookmark_recall', '--case', 'reopen'),
    'lifecycle': ('face_bookmark_lifecycle', '--case', 'all'),
    'union': ('face_bookmark_union',),
    'handoff-panes': ('isolate_handoff', '--case', 'panes'),
    'handoff-objects': ('isolate_handoff', '--case', 'objects'),
    'picking': ('panel_component_picking', '--case', 'both'),
    'cache': ('panel_isolate_cache', '--case', 'all'),
    'snap': ('isolate_snap_events', '--case', 'all'),
    'loop': ('isolate_loop_events',),
    'loopcut': ('isolate_loopcut_events', '--case', 'all', '--route', 'both'),
    'knife-normal': ('isolate_knife_events', '--case', 'normal'),
    'knife-through': ('isolate_knife_events', '--case', 'through'),
    'knife-control': ('isolate_knife_events', '--case', 'through', '--control'),
    'materials-gl': ('isolate_materials', '--gpu-backend', 'opengl'),
    'materials-vk': ('isolate_materials', '--gpu-backend', 'vulkan'),
    'loopcut-members': ('loopcut_members',),
    'loopcut-attributes': ('loopcut_attributes', '--case', 'both'),
    **{'separate-' + case: ('separate_groups', '--case', case) for case in ('selected', 'loose', 'material')},
    'partition-boundary': ('partition_boundary',),
    'partition-history': ('partition_history',),
    **{'partition-shared-' + owner: ('partition_shared', '--owner', owner)
       for owner in ('source', 'linked', 'alias')},
    **{'partition-object-' + case: ('partition_object', '--case', case) for case in ('material', 'loose')},
    'partition-members': ('partition_members',),
    'partition-scale': ('partition_scale', '--pieces', '64'),
}
JOIN = {
    'join-members': ('join_members',),
    'join-external': ('join_external', '--case', 'both'),
    'join-history': ('join_history',),
    'join-limits': ('join_limits', '--case', 'all'),
    'join-scale': ('join_scale', '--pieces', '64', '--columns', '1'),
    'join-chain': ('join_chain',),
}
ACTIVE = {
    'copy-active': ('copy_active', '--case', 'all'),
    'separate-active-plain': ('separate_active', '--case', 'plain', '--separate', 'LOOSE'),
    'separate-active-tagged': ('separate_active', '--case', 'tagged', '--separate', 'LOOSE'),
    'separate-active-selected': ('separate_active', '--case', 'tagged', '--separate', 'SELECTED'),
}
POINTS = {
    'point-selection': ('point_selection', '--case', 'both'),
    'point-core': ('new_point_layer', '--case', 'core'),
    'point-bounds': ('new_point_layer', '--case', 'bounds'),
    'recall-points': ('recall_points',),
    'dense-edit': ('dense_edit', '--points', '100000'),
}
LAYERS = {
    'live-layer': ('live_layer',),
    'live-layer-plain': ('live_layer', '--plain'),
    'layer-publish': ('layer_publish', '--case', 'all'),
    'sparse-user': ('sparse_user', '--case', 'all'),
    'owned-layer': ('owned_layer',),
}
PUBLISH = {
    'reopened-clean': ['created', 'reopened', 'write', 'committed', 'done'],
    'reopened-swap': ['created', 'reopened', 'write', 'replaced', 'committed', 'done'],
    'rollback': ['created', 'write', 'replaced', 'write', 'restored', 'done'],
    'no-borrow': ['created', 'replaced', 'validated', 'created-second', 'independent', 'done'],
}
SPARSE = {'before': [], 'planned': ['plan', 'retry'], 'tentative': ['plan', 'confirm', 'status=0', 'retry']}
OWNED = [case + '-' + op for case in ('alternating', 'zero', 'partial', 'edge', 'face')
         for op in ('DELETE', 'UPDATE')] + [case + '-DELETE' for case in
                                          ('shared-damage', 'shared-clean', 'clean-p', 'clean-e', 'clean-f')]
_CREATED = ['created-corner', 'created-rim', 'created-cap']
_DELETED = ['deleted-corner', 'deleted-rim', 'deleted-cap']
LIVE = {
    'directories': [*_CREATED, 'bookmark', *_DELETED, 'last-release'],
    'native': ['large', 'ordinary', 'deleted-ends'],
    'replace': [*_CREATED, 'rebuilt', 'duplicated', 'original-deleted', *_DELETED],
    'replace-user': [*_CREATED, 'rebuilt', 'duplicated', 'recreated', 'original-deleted', *_DELETED],
    'same-update': [*_CREATED, 'recreated', 'updated', *_DELETED],
    'rename': [*_CREATED, 'renamed-back', 'recreated-rna', *_DELETED],
    'copy-from': [*_CREATED, 'copied'],
    'reenter': [*_CREATED, 'before-exit', 'expired', 'returned', 'returned-read'],
}
GROUPS = {'isolation': ISOLATION, 'join': JOIN, 'active': ACTIVE, 'points': POINTS, 'layers': LAYERS}
CHECKS = {**ISOLATION, **JOIN, **ACTIVE, **POINTS, **LAYERS}
SELECTION = {
    'data': ['outside', 'lower', 'flags', 'swapped', 'hidden-group', 'mixed', 'upper'],
    'window': [label + '-' + action for label in ('Base', 'Borrow') for action in ('before', 'create', 'undo', 'redo')],
}
RECALL = ['bounds', 'reject', 'ordered', 'empty', 'dense', 'mixed', 'partial', 'one-empty', 'unavailable', 'broken']
# Fixed V1 fixture tokens, masks and little-endian float triples.
POINT_LAYERS = {
    'core': dict(members=70298, refused=30, rollback=True,
                 mixed='b1fdc2c8af79f10ff60b592ff6f9640153aecb38e9c7f3e58cf8ab16ce8f72c3',
                 full='597a874471c32e21be712a5687b7dad533d1c0aadbbccc333df6dca0ac1d7a07'),
    'bounds': {'99999': 'refused', '1000001': 'refused',
               '1000000': '96f8a12e8c23a639bb6f004fb4dbd92d57bc34f3007eab8fed2884396171159f'},
}
CHAIN = ['initial', 'join', 'duplicate', 'join-again', 'undo-2', 'undo-1', 'undo-0',
         'redo-1', 'redo-2', 'redo-3', 'rewind-2', 'rewind-1', 'rewind-0', 'save', 'reopen']
COPY_PATHS = ['copy', 'original', 'original_all', 'evaluated', 'to_mesh', 'whole']
COPY_CASES = {'existing': 'ArtistFace', 'edit': 'EditFace', 'none': None}
SEPARATE = ['object-before', 'enter', 'select-all', 'create-all', 'select-stripe', 'create-stripe',
            'select-sill', 'create-sill', 'select-bookmark', 'create-bookmark', 'before', 'separated', 'object-after']
LIMITS = {'label': 'LABEL', 'bookmark': 'LABEL', 'shared': 'SHARED', 'damaged': 'DATA',
          'unrelated': None, 'tagged': None, 'artist': None, 'damaged-prefix': 'DATA'}


def parse(argv, *, checks=CHECKS, groups=GROUPS, quick=QUICK, description=__doc__):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--list', action='store_true', help='Show checks and exit (* = quick)')
    parser.add_argument('--blender', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--reuse', type=Path, help='Recheck completed cases from a trusted local batch')
    parser.add_argument('--fixtures', type=Path, default=TESTS, help='Trusted checkout tests/python directory')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--only', action='extend', nargs='+', choices=checks, metavar='NAME')
    group.add_argument('--group', choices=groups)
    group.add_argument('--all', action='store_true')
    args = parser.parse_args(argv)
    if not args.list and not (args.blender and args.output):
        parser.error('--blender and --output are required')
    selected = args.only or groups.get(args.group) or (checks if args.all or args.list else quick)
    args.plan = list(dict.fromkeys(selected))
    return args


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), 'duplicate JSON keys')
    return obj


def verify(name, data, binary, script):
    module, *flags = CHECKS[name]
    require(isinstance(data, dict) and data.get('passed') is True, 'missing or false passed')
    for field, expected in (('binary', binary), ('script', script)):
        require(data.get(field) == expected, field + ' SHA-256 mismatch')
    nested = None
    if module == 'face_bookmark_directories':
        require(data.get('shared') is ('--shared' in flags), 'wrong shared mode')
        nested = 'stages', ('save', 'reload') if flags[1] == 'data' else (flags[1],)
    elif module == 'face_bookmark_recall':
        nested = 'stages', ('save', 'reopen') if name == 'reopen' else ('recall',)
    elif module == 'loopcut_members':
        nested = 'runs', ('save', 'reopen')
    elif module == 'point_selection':
        nested = 'runs', SELECTION
    elif module == 'layer_publish':
        nested = 'runs', PUBLISH
    elif module == 'join_chain':
        nested = 'runs', ('window', 'reopen')
    elif module == 'join_external':
        nested = 'cases', ('external', 'collision')
    elif module == 'join_limits':
        nested = 'runs', LIMITS
    elif module == 'panel_isolate_cache':
        nested = 'cases', ('loop', 'skin')
    elif module in {'separate_groups', 'partition_object'}:
        nested = 'cases', (flags[1],)
    if nested:
        key, expected = nested
        rows = data.get(key)
        require(isinstance(rows, dict) and set(rows) == set(expected), 'wrong or incomplete ' + key)
    elif module == 'new_point_layer':
        rows = {name: data.get('process')}
    else:
        rows = {name: data}
    for key, status in rows.items():
        require(isinstance(status, dict), 'invalid status ' + key)
        for field in ('returncode', 'foreground', 'samples'):
            value = status.get(field)
            require(type(value) is int and (value > 0 if field == 'samples' else value == 0),
                    f'{key}: {field}={value!r}')
        if nested and nested[0] in {'cases', 'runs'}:
            field = 'matched' if module == 'separate_groups' else 'passed'
            require(status.get(field) is True, 'failed case ' + key)
    if name in LAYERS:
        verify_layers(name, data)
    if module == 'loopcut_members':
        require(rows['save'].get('blend') and rows['save']['blend'] == rows['reopen'].get('blend'),
                'save / reopen file mismatch')
    if module in {'isolate_loop_events', 'isolate_loopcut_events', 'separate_groups'}:
        require(data.get('candidate_passed') is True, 'not a passing candidate')
    if module == 'isolate_materials':
        require(data.get('requested') == data.get('backend') == flags[1], 'wrong GPU backend')
    if module == 'isolate_knife_events':
        require(data.get('control') is ('--control' in flags), 'wrong knife control')
    if module == 'isolate_scope':
        require(data.get('mode') == ('disabled' if flags else 'default'), 'wrong scope')
    if module == 'panel_isolate_window':
        require(data.get('mode') == 'filtered', 'unexpected baseline')
    if '--case' in flags and not nested and module not in {'isolate_loopcut_events', 'sparse_user'}:
        require(data.get('case') == flags[1], 'wrong case')
    if module == 'point_selection':
        require(data.get('case') == 'both' and all(rows[k].get('steps') == v for k, v in SELECTION.items()),
                'incomplete point selection')
    if module == 'new_point_layer':
        checks = data.get('checks')
        require(checks == POINT_LAYERS[flags[1]] and checks.get('rollback', True) is True, 'point layer mismatch')
    if module == 'recall_points':
        require(data.get('steps') == RECALL, 'incomplete point recall')
    if module == 'dense_edit':
        require(type(data.get('points')) is int and data['points'] == int(flags[1]), 'wrong edit size')
        verify_dense(data.get('report'))
    if module == 'partition_shared':
        require(data.get('owner') == flags[1], 'wrong mesh owner')
    if module == 'partition_scale':
        require(data.get('pieces') == int(flags[1]), 'wrong scale')
    if module == 'join_members':
        require(data.get('mode') == 'candidate' and data.get('candidate_passed') is True,
                'not a passing join candidate')
        require(data.get('steps') == ['initial', 'split', 'joined', 'reopen'] and data.get('failures') == {},
                'incomplete join members')
    if module == 'join_history':
        stages = ['initial', 'join', 'undo', 'redo', 'undo-again', 'branch', 'branch-undo', 'branch-redo']
        require(data.get('stages') == stages and data.get('errors') == {}, 'incomplete join history')
    if module == 'join_external':
        for key, row in rows.items():
            require(row.get('steps') == ['before', 'join', 'joined', 'reopen', 'done']
                    and row.get('errors') == {} and sha256_text(row.get('blend')), 'invalid external case ' + key)
    if module == 'join_limits':
        for key, row in rows.items():
            reason = LIMITS[key]
            trace = [reason] if reason else (['READY', 'COMMITTED'] if key == 'tagged' else [])
            statuses = (['ERROR'], ['CANCELLED']) if reason else (['FINISHED'],)
            require(row.get('trace') == trace and row.get('status') in statuses and row.get('errors') == [],
                    'unexpected join preflight ' + key)
    if module == 'join_chain':
        require(data.get('stages') == CHAIN and data.get('errors') == {}, 'incomplete chain')
        for key in ('blend', 'source'):
            value = rows['window'].get(key)
            require(sha256_text(value) and rows['reopen'].get(key) == value, 'chain mismatch ' + key)
    if module == 'copy_active':
        require(data.get('mode') == 'candidate' and data.get('candidate_passed') is True
                and data.get('differences') == [], 'invalid copy candidate')
    if module == 'separate_active':
        steps = [s for s in SEPARATE if flags[1] == 'tagged' or not s.startswith('create-')]
        require(data.get('stages') == steps and data.get('errors') == [] and data.get('active') == 'ArtistFace'
                and data.get('separate') == flags[3] and data.get('inspect_only') is False
                and data.get('separation_verified') is True, 'invalid active separation')
    if module == 'join_scale':
        measurement = data.get('measurement')
        require(isinstance(measurement, dict), 'missing join measurement')
        for field, expected in zip(flags[::2], flags[1::2]):
            key = field[2:]
            for source in (data, measurement):
                require(type(source.get(key)) is int and source[key] == int(expected), 'wrong ' + key)
        joined = measurement.get('joined')
        require(isinstance(joined, dict) and sha256_text(joined.get('sha256'))
                and joined == measurement.get('reopened') and sha256_text(measurement.get('file_sha256'))
                and measurement.get('handoff') and 'observation_error' not in measurement,
                'incomplete join scale measurement')
        handoff = measurement['handoff']
        require(isinstance(handoff, dict) and all(type(handoff.get(k)) is int and handoff[k] == 0
                for k in ('old', 'unexpected', 'layers', 'payload_bytes')), 'residual handoff layers')
        for phase in ('joined', 'reopened'):
            layers = measurement[phase].get('layers')
            require(type(layers) is int and layers == 6, 'wrong layer count ' + phase)


def sha256_text(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def verify_chain(rows, reference, checksum):
    require(isinstance(reference, list) and len(reference) == 2 and isinstance(reference[0], dict)
            and reference[0].get('checksum') == checksum and reference[1] == rows[0].get('state'),
            'chain reference mismatch')
    origin, original = reference[0].get('origin'), reference[0].get('ids')
    require(isinstance(origin, str) and len(origin) == 32 and isinstance(original, dict)
            and set(original) == set('ABD'), 'invalid chain origin')
    tokens = []
    for i, index in enumerate((0, 1, 2, 3, 2, 1, 0, 1, 2, 3, 2, 1, 0, 0, 0)):
        row = rows[i]
        labels = ('AB', 'A', 'AD', 'A')[index]
        ids, state = row.get('ids'), row.get('state')
        require(isinstance(ids, dict) and set(ids) == set(labels)
                and all(isinstance(v, list) and len(v) == 2 and all(type(n) is int and n > 0 for n in v)
                        for v in ids.values())
                and (row['stage'] == 'reopen' or all(ids[k] == original[k] for k in labels))
                and row.get('members') == [ids[k][0] for k in labels]
                and len(set(row['members'])) == len(labels), 'wrong chain identity ' + row['stage'])
        require(isinstance(state, dict) and state == rows[index].get('state')
                and isinstance(state.get('objects'), dict) and set(state['objects']) == set(labels),
                'chain history mismatch ' + row['stage'])
        links = state.get('links')
        require(isinstance(links, dict) and list(links.values()) == [origin], 'lost chain source')
        token = next(iter(links))
        names = ['Panel', 'Panel.001'][:len(labels)]
        require(len(token) == 32 and state.get('rows') == [[token, 'Pair', names]], 'wrong chain directory')
        tokens.append(token)
    require(tokens[0] == origin and tokens[1] != origin and tokens[3] not in tokens[:3]
            and original['B'][0] != original['D'][0], 'chain identity reuse')


def active_attribute(record, edit, expected, key='names'):
    require(isinstance(record, dict) and record.get('edit') is edit and 'active' in record
            and record['active'] == expected, 'wrong active attribute')
    names = record.get(key)
    require(isinstance(names, list) and all(isinstance(n, str) for n in names)
            and len(set(names)) == len(names) and {'ArtistPoint', 'ArtistFace'} <= set(names)
            and (expected is None or expected in names), 'missing attributes')
    index = -1 if expected is None else names.index(expected)
    require(type(record.get('index')) is int and record['index'] == index, 'wrong attribute index')
    return names


def verify_copy(row, case):
    require(row.get('case') == case, 'wrong copy case')
    source = COPY_CASES[case]
    names = active_attribute(row.get('source'), True, source)
    target = row.get('target')
    require(('EditFace' in names) == (case == 'edit') and isinstance(target, dict)
            and isinstance(target.get('names'), list), 'invalid copy attributes')
    expected = source if source in target['names'] else None
    names = active_attribute(target, False, expected)
    require('expected' in row and row['expected'] == expected and type(row.get('expected_index')) is int
            and row['expected_index'] == target['index'], 'wrong copy expectation')
    values = dict(ArtistPoint=list(range(6)), ArtistFace=[101, 202])
    if 'EditFace' in names:
        require(case == 'edit' and row['path'] != 'copy', 'unexpected edit layer')
        values['EditFace'] = [303, 404]
    elif row['path'] == 'whole':
        require(case != 'edit', 'lost edit layer')
    require(row.get('values') == values, 'incorrect copied data')


def verify_dense(report):
    require(isinstance(report, dict) and report.get('phase') == 'done' and report.get('points') == 100000
            and type(report.get('descendant_bytes')) is int and report['descendant_bytes'] == 12 * 100001
            and type(report.get('hidden_missed')) is int and report['hidden_missed'] == 1
            and report.get('refused') == {'UPDATE': 'COMPONENT_EMPTY', 'REMOVE': 'LAST'}
            and all(sha256_text(report.get(k)) for k in ('directory', 'identity', 'sha256', 'sets', 'evidence')),
            'invalid dense edit report')
    counts = {'create.Anchor': 66666, 'create.Work': 80000, 'add': 89999, 'remove': 70000, 'update': 85714}
    edits = report.get('edits')
    require(isinstance(edits, dict) and edits.keys() == counts.keys()
            and all(isinstance(edits[k], dict) and edits[k].get('count') == n and sha256_text(edits[k].get('sha256'))
                    for k, n in counts.items()), 'incorrect edited groups')
    timing = report.get('ms')
    required = {'recall', 'COMPONENT_EMPTY', 'empty.members', 'LAST', *counts, *(k + '.members' for k in counts)}
    final = dict(Anchor=edits['create.Anchor'], Work=edits['update'])
    for stage in ('reordered', 'split', 'reopened'):
        require(report.get(stage) == final, 'dense edit identity mismatch ' + stage)
        required.update(f'{stage}.{key}.members' for key in final)
    require(isinstance(timing, dict) and required <= timing.keys()
            and all(type(ms) in (float, int) and 0 <= ms < math.inf for ms in timing.values()), 'invalid edit timings')


def verify_selection(data, window):
    outside, lower, flags, swapped, hidden, mixed, upper = data
    require(outside.get('count') == 99999 and lower.get('count') == 100000
            and all(lower.get(k) is True for k in ('detached', 'expired', 'empty'))
            and upper.get('count') == 1000000 and upper.get('beyond') == 1000001, 'selection bounds')
    require(flags.get('indices') == [0, 7, 84321, 99999] and swapped.get('indices') == [0, 7, 84320, 99999]
            and all(sha256_text(row.get(k)) for k in ('bits', 'state', 'artist') for row in (flags, swapped))
            and flags['bits'] != swapped['bits'] and flags['artist'] == swapped['artist']
            and hidden.get('token') and mixed.get('token') and mixed.get('points') == [17], 'wrong selection')
    snapshots = [{k: v for k, v in r.items() if k != 'step'} for r in window]
    for i in (0, 4):
        before, after, undo, redo = snapshots[i:i+4]
        require(before == undo and after == redo and before.get('directory') != after.get('directory')
                and before.get('flags') == after.get('flags')
                and all(sha256_text(r.get(k)) for r in (before, after) for k in ('directory', 'flags', 'artist')),
                'point selection history mismatch')
    empty, base, prior, both = (snapshots[i] for i in (0, 1, 4, 5))
    require(empty.get('layers') == empty.get('tokens') == {}
            and isinstance(base.get('layers'), dict) and len(base['layers']) == 1
            and all(sha256_text(h) for h in base['layers'].values())
            and base['layers'] == prior.get('layers') == both.get('layers')
            and base['directory'] == prior['directory']
            and isinstance(both.get('tokens'), dict) and set(both['tokens']) == {'Base', 'Borrow'}
            and both['tokens']['Base'] != both['tokens']['Borrow']
            and prior.get('tokens') == base.get('tokens') == {'Base': both['tokens']['Base']},
            'point layer not shared')


def verify_recall(rows):
    require(rows[0].get('sizes') == [99999, 100000, 100003, 1000000, 1000001] and rows[1].get('invalid') == 13
            and [row.get('selected') for row in rows[2:5]] == [7, 0, 33334]
            and [row.get('expected') for row in rows[-2:]] == ['UNAVAILABLE', 'TOPOLOGY'], 'point recall cases')
    for row, missed, writes in [(rows[6], 2, [[100000, [12, 15]], [100003, [11, 15]]]),
                                 (rows[7], 4, [[100000, [11, 15]], [100003, []]])]:
        require(row.get('missed') == missed and row.get('writes') in (writes, writes[::-1]), 'wrong point writes')
    for i, row in enumerate(rows[1:], 1):
        states = [row.get('state')] if i <= 5 else row.get('states')
        require(isinstance(states, list) and len(states) == (1 if i <= 5 else 2)
                and all(isinstance(s, dict) and sha256_text(s.get('catalog'))
                        and all(isinstance(s.get(k), list) and len(s[k]) == 3 and sha256_text(s[k][0])
                                and sha256_text(s[k][1]) for k in ('verts', 'edges', 'faces')) for s in states),
                'invalid point recall state ' + row['step'])


def verify_layers(name, data):
    require('exception' not in data, 'layer launcher exception')
    if name == 'owned-layer':
        require(data.get('complete') is True and data.get('baseline') is False and data.get('reopened') == OWNED
                and data.get('issues') == data.get('removed') == [], 'invalid owned layer candidate')
    elif name == 'layer-publish':
        require(data.get('case') == 'all', 'partial publication')
        for case, steps in PUBLISH.items():
            run = data['runs'][case]
            require(run.get('steps') == steps and run.get('errors') == [] and 'exception' not in run,
                    'invalid publication ' + case)
    else:
        expected = {'live-layer': list(LIVE), 'live-layer-plain': ['ordinary-copy'], 'sparse-user': list(SPARSE)}
        require(data.get('checks') == expected[name] and data.get('errors') == [], 'wrong layer mode or cases')
        if name == 'sparse-user':
            require(data.get('case', 'all') == 'all' and sha256_text(data.get('fixture')), 'sparse case or fixture')


def verify_layer_files(name, data, folder, tests):
    def checked(path):
        require(path.is_file() and path.resolve() == path, 'missing or redirected ' + str(path))
        return path

    def host(work, marker, sequence):
        log = checked(work / 'events.log').read_bytes()
        require(marker.encode() in log.splitlines() and log.rstrip().endswith(b'Blender quit')
                and not any(s in log for s in (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed')),
                'invalid layer log ' + str(work))
        records = [json.loads(line, object_pairs_hook=unique)
                   for line in checked(work / 'states.jsonl').read_text('utf8').splitlines()]
        require(all(isinstance(r, dict) and not r.get('errors') and not r.get('issues') for r in records)
                and [(r.get('case'), r.get('step')) for r in records] == sequence, 'layer stages ' + str(work))
        return records

    def modules(row, extra=()):
        keys = ('component_sets', 'component_cleanup', 'component_tracking', 'component_evidence', *extra)
        found = row.get('modules')
        require(isinstance(found, dict) and set(found) == {'axismeld.' + k for k in keys}
                and all(map(sha256_text, found.values())), 'missing layer module hashes')
        return found

    require(data['script'] == digest(checked(tests / ('axismeld_' + LAYERS[name][0] + '.py'))),
            'layer script changed')
    if name == 'live-layer-plain':
        first, _ = host(folder, 'M155_OK', [('ordinary-copy', k) for k in ('begin', 'checked')])
        require(isinstance(first.get('version'), str) and first['version'] and isinstance(first.get('build'), str)
                and first['build'], 'missing plain build')
    elif name == 'sparse-user':
        require(data['fixture'] == digest(checked(tests / 'axismeld_sparse_guard.py')), 'sparse fixture changed')
        rows = host(folder, 'SPARSE_USER_OK', [(c, k) for c in SPARSE for k in ('start', 'route', 'checked')])
        for i, (case, middle) in enumerate(SPARSE.items()):
            first, route, end = rows[i*3:i*3+3]
            require(route.get('events') == ['native', *middle, 'commit', 'done'], 'sparse route ' + case)
            key, names, labels = first.get('key'), end.get('names'), end.get('labels')
            require(isinstance(key, str) and key.endswith('_e') and isinstance(names, list) and len(names) == 4
                    and all(isinstance(n, str) and n.startswith('.axm_') for n in names)
                    and len(set(names)) == 4 and key in names and isinstance(labels, list) and len(labels) == 12
                    and all(type(x) is int for x in labels) and sorted(labels) == [0]*10 + [1, 2 if i == 2 else 1],
                    'sparse labels ' + case)
            update = route.get('update')
            if i:
                require(isinstance(update, list) and len(update) == 3 and update[1:] == [1, 2]
                        and type(update[0]) is int and 8 <= update[0] < 12
                        and labels[update[0]] == update[2 if i == 2 else 1], 'wrong sparse restoration')
            else:
                require('update' in route and update is None, 'unexpected sparse plan')
    elif name == 'layer-publish':
        signature = None
        for case, steps in PUBLISH.items():
            work = folder / case
            rows = host(work, 'LAYER_PUBLISH_OK ' + case, [(case, k) for k in steps])
            start, end = rows[0], rows[-1]
            current = modules(start, ('set_management',))
            require(signature in (None, current), 'publication modules changed')
            signature = current
            require(all(sha256_text(r.get('directory')) and isinstance(r.get('hashes'), dict)
                        and all(map(sha256_text, r['hashes'].values())) and isinstance(r.get('tokens'), list)
                        for r in rows) and len(start['tokens']) == 1 and start.get('active') == end.get('active') == 'Artist',
                    'publication snapshots ' + case)
            if case.startswith('reopened'):
                require(rows[1].get('file') == digest(checked(work / 'before.blend'))
                        and rows[1]['directory'] == start['directory'] and rows[1]['hashes'] == start['hashes']
                        and end['tokens'] == [] and end['directory'] == rows[2]['directory'] != start['directory'],
                        'reopened publication ' + case)
            if case == 'reopened-clean':
                require(not end['hashes'], 'unreleased original')
                continue
            swap = rows[steps.index('replaced')]
            key = swap.get('replacement')
            require(isinstance(key, str) and key in swap['hashes'] and end['hashes'].get(key) == swap['hashes'][key],
                    'replacement lost ' + case)
            if case == 'rollback':
                require(rows[1]['directory'] != start['directory'] == rows[3]['directory'] == end['directory']
                        and end['tokens'] == start['tokens'] and end['hashes'] == {**start['hashes'], key: swap['hashes'][key]},
                        'incomplete rollback')
            if case == 'no-borrow':
                require(len(rows[3]['tokens']) == 2 and len(end['tokens']) == 1 and end['tokens'] != start['tokens']
                        and len(end['hashes']) == 2, 'missing independent layer')
    elif name == 'owned-layer':
        sequence = [('startup', 'start')]
        for case in OWNED:
            sequence.extend((case, k) for k in ('begin', 'original', 'before'))
            if case.startswith('shared-'):
                sequence.append((case, 'first-release'))
            sequence.append((case, 'edited'))
        sequence += [('file', 'saved'), *((c, 'reopened') for c in OWNED), ('file', 'done')]
        rows = host(folder, 'M152_COMPLETE 0', sequence)
        modules(rows[0])
        require(rows[0].get('mode') == 'candidate' and rows[-1].get('issues') == 0, 'baseline or failed layers')
        table = {(r['case'], r['step']): r for r in rows}
        require(table['file', 'saved'].get('sha256') == digest(checked(folder / 'owned.blend')), 'owned blend')
        for case in OWNED:
            original, before, edited, opened = (table[case, k] for k in ('original', 'before', 'edited', 'reopened'))
            layer = before.get('layer')
            clean = case.startswith(('clean-', 'shared-clean'))
            action = case.rsplit('-', 1)[1]
            require(before.get('action') == action and isinstance(layer, dict) and sha256_text(layer.get('sha256'))
                    and isinstance(original.get('layer'), dict) and sha256_text(original['layer'].get('sha256'))
                    and original['layer'].get('key') == layer.get('key') and (original['layer'] == layer) == clean
                    and isinstance(edited.get('tokens'), list) and len(edited['tokens']) == int(action == 'UPDATE')
                    and edited['tokens'] == opened.get('tokens') and 'layer' in edited and 'layer' in opened
                    and edited['layer'] == opened['layer'] == (None if clean else layer), 'owned values ' + case)
            for r in (edited, opened):
                require(isinstance(r.get('names'), list) and (not r['names'] if clean else layer.get('key') in r['names']),
                        'owned names ' + case)
            if case.startswith('shared-'):
                require(table[case, 'first-release'].get('layer') == layer, 'premature shared release')
    else:
        sequence = [('startup', 'start')]
        for case, steps in LIVE.items():
            sequence.extend((case, k) for k in ('begin', *steps, 'checked'))
        sequence.extend(('file', k) for k in ('saved', 'reopened-before-recall', 'reopened'))
        rows = host(folder, 'M155_OK', sequence)
        modules(rows[0], ('face_bookmarks',))
        require(rows[-3].get('sha256') == digest(checked(folder / 'live.blend')), 'live blend')
        table = {}
        for row in rows:
            step, case = row['step'], row['case']
            if step in ('start', 'begin', 'checked', 'expired', 'saved'):
                continue
            if step == 'rebuilt':
                mapping = row.get('mapping')
                require(isinstance(mapping, dict) and len(mapping) == 3 and all(k != v for k, v in mapping.items()),
                        'missing storage rebuild')
                continue
            values, flags, held = row.get('values'), row.get('flags'), row.get('referenced')
            explicit = row.get('explicit')
            require(isinstance(values, dict) and isinstance(flags, dict) and flags.keys() == values.keys()
                    and isinstance(explicit, dict) and explicit.keys() == values.keys()
                    and all(explicit[k] is (not flag and case not in ('file', 'reenter')) for k, flag in flags.items())
                    and all(map(sha256_text, values.values())) and all(type(v) is bool for v in flags.values())
                    and isinstance(held, list) and all(isinstance(k, str) and k in flags for k in held),
                    'invalid live layer snapshot ' + step)
            if step.startswith('created-') or step in ('bookmark', 'large', 'duplicated', 'before-exit'):
                require(flags and all(flags.values()), 'unowned live layer')
            if step in ('recreated', 'returned', 'returned-read', 'reopened-before-recall', 'reopened'):
                require(flags and not any(flags.values()), 'unexpected live ownership')
            if step in ('renamed-back', 'recreated-rna', 'copied', 'ordinary'):
                require(sum(explicit.values()) == (2 if step == 'recreated-rna' else 1), 'wrong user flags')
            table[case, step] = values
        before = table['reenter', 'before-exit']
        require(before == table['reenter', 'returned'] == table['reenter', 'returned-read']
                == table['file', 'reopened-before-recall'] == table['file', 'reopened'], 'changed live evidence')
        require(not table['directories', 'last-release'] and not table['replace', 'deleted-cap']
                and table['replace-user', 'original-deleted'] == table['replace-user', 'deleted-cap']
                and table['same-update', 'recreated'] == table['same-update', 'deleted-cap'], 'live layer cleanup')


def verify_join_files(name, data, folder, tests):
    """Cross-check the launcher's receipt against the host's own evidence."""
    def checked(path):
        require(path.is_file() and path.resolve() == path, 'missing or redirected ' + str(path))
        return path

    def read(path):
        return json.loads(checked(path).read_bytes(), object_pairs_hook=unique)

    def log(work, marker):
        raw = checked(work / 'events.log').read_bytes()
        require(marker.encode() in raw and raw.rstrip().endswith(b'Blender quit')
                and not any(s in raw for s in (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed')),
                'invalid host log ' + str(work))

    def stages(work, expected, field, key='stage'):
        lines = checked(work / 'states.jsonl').read_text('utf8').splitlines()
        rows = [json.loads(line, object_pairs_hook=unique) for line in lines]
        require(all(isinstance(r, dict) for r in rows) and [r.get(key) for r in rows] == expected
                and all((r.get(field) if field else r.get('errors', [])) == [] for r in rows if r[key] not in ('join', 'done')
                        or name != 'join-external'), 'invalid host stages ' + str(work))
        return rows

    if name == 'point-selection':
        for case in SELECTION:
            log(folder / case, 'M145_OK ' + case)
        verify_selection(*(stages(folder / k, steps, None, 'step') for k, steps in SELECTION.items()))
    elif name in ('point-core', 'point-bounds'):
        log(folder, 'NEW_POINTS_OK')
        require(data['checks'] == read(folder / 'checks.json'), 'point layer checks mismatch')
    elif name == 'recall-points':
        log(folder, 'M148_OK')
        verify_recall(stages(folder, RECALL, None, 'step'))
    elif name == 'dense-edit':
        log(folder, 'DENSE_EDIT_OK 100000 ')
        require(data['report'] == read(folder / 'summary.json')
                and data['report']['sha256'] == digest(checked(folder / 'edited.blend')), 'dense edit file mismatch')
    elif name == 'join-members':
        log(folder, 'JOIN_MEMBERS_OK candidate')
        rows = stages(folder, data['steps'], 'failures')
        require(all(r.get('mode') == 'candidate' for r in rows), 'baseline host stages')
    elif name == 'join-history':
        log(folder, 'JOIN_HISTORY_DONE')
        stages(folder, data['stages'], 'errors')
    elif name == 'join-external':
        for case, row in data['cases'].items():
            work = folder / case
            log(work, 'M116_OK ' + case)
            records = stages(work, row['steps'], 'errors')
            require(records[1].get('status') == ['FINISHED']
                    and records[-1].get('blend') == row['blend'] == digest(checked(work / 'joined.blend')),
                    'external join or saved file mismatch ' + case)
    elif name == 'join-limits':
        for case, row in data['runs'].items():
            work = folder / case
            log(work, 'M120_OK ' + case + ' ')
            state = read(work / 'state.json')
            require(isinstance(state, dict) and state.get('case') == case and state.get('passed') is True
                    and all(state.get(k) == row[k] for k in ('errors', 'trace', 'status')),
                    'preflight evidence mismatch ' + case)
    elif name == 'join-chain':
        for phase in ('window', 'reopen'):
            log(folder / phase, 'JOIN_CHAIN_DONE ' + phase)
        for key, file in (('source', 'synthetic.ma'), ('blend', 'restored.blend')):
            require(data['runs']['window'][key] == digest(checked(folder / file)), 'changed ' + file)
        rows = stages(folder, CHAIN, 'errors')
        verify_chain(rows, read(folder / 'reference.json'), data['runs']['window']['source'])
    elif name == 'copy-active':
        log(folder, 'COPY_ACTIVE_OK candidate 18')
        rows = stages(folder, COPY_PATHS * len(COPY_CASES), 'errors', 'path')
        for i, case in enumerate(COPY_CASES):
            for row in rows[i * len(COPY_PATHS):(i + 1) * len(COPY_PATHS)]:
                verify_copy(row, case)
    elif name in ACTIVE:
        log(folder, 'SEPARATE_ACTIVE_OK ' + data['case'] + ' run')
        for row in stages(folder, data['stages'], 'errors', 'step'):
            edit = row['step'] not in ('object-before', 'object-after')
            expected = {'Panels': edit}
            if row['step'] in ('separated', 'object-after'):
                expected['Panels.001'] = False
            objects = row.get('objects')
            require(row.get('mode') == ('EDIT_MESH' if edit else 'OBJECT')
                    and isinstance(objects, dict) and objects.keys() == expected.keys(), 'wrong separation state')
            for key, editing in expected.items():
                active_attribute(objects[key], editing, 'ArtistFace', 'order')
                require(objects[key].get('indexed') == 'ArtistFace', 'incorrect indexed attribute')
    elif name == 'join-scale':
        log(folder, 'JOIN_SCALE_OK')
        require(data.get('fixture') == digest(tests / 'axismeld_partition_scale.py'), 'scale fixture mismatch')
        measurement = data['measurement']
        require(measurement == read(folder / 'summary.json')
                and measurement['file_sha256'] == digest(checked(folder / 'joined.blend')),
                'join measurement or file mismatch')


def sources(exe, tests):
    """Identify shipped scripts independently of the EXE. Ignore mutable cache files."""
    runtime = sha256()
    count = 0
    for folder in sorted(exe.parent.iterdir()):
        version = folder.name.split('.')
        if len(version) != 2 or not all(n.isdecimal() for n in version):
            continue
        root = folder / 'scripts'
        if not root.is_dir():
            continue
        for path in sorted(root.rglob('*.py')):
            require(path.resolve() == path, 'redirected runtime script')
            runtime.update(path.relative_to(exe.parent).as_posix().encode('utf8') + b'\0')
            runtime.update(bytes.fromhex(digest(path)))
            count += 1
    helpers = ('axismeld_monitor_runner.py', 'axismeld_test_environment.py')
    return dict(runtime=runtime.hexdigest(), scripts=count, driver=digest(Path(__file__)),
                python=sys.version, helpers={h: digest(tests / h) if (tests / h).is_file() else None for h in helpers})


def previous(directory, output):
    if not directory:
        return {}
    base = directory.resolve(strict=True)
    require(not output.is_relative_to(base), 'output must not change earlier evidence')
    path = base / 'result.json'
    require(path.is_file() and path.resolve() == path, 'invalid previous batch path')
    batch = json.loads(path.read_bytes(), object_pairs_hook=unique)
    require(isinstance(batch, dict) and isinstance(batch.get('runs'), list), 'invalid previous batch')
    rows = {}
    for row in batch['runs']:
        require(isinstance(row, dict) and isinstance(row.get('name'), str) and row['name'] not in rows,
                'missing or duplicate previous case name')
        rows[row['name']] = row
    return dict(sources=batch.get('sources'), binary=batch.get('binary'), rows=rows)


def evidence(name, folder, tests, binary, script):
    receipt = folder / 'result.json'
    require(receipt.is_file() and receipt.resolve() == receipt, 'missing or redirected result.json')
    raw = receipt.read_bytes()
    data = json.loads(raw, object_pairs_hook=unique)
    verify(name, data, binary, script)
    if name in LAYERS:
        verify_layer_files(name, data, folder, tests)
    if name in JOIN or name in ACTIVE or name in POINTS:
        verify_join_files(name, data, folder, tests)
    return sha256(raw).hexdigest()


def reuse(previous_batch, report, row, tests, verify_case=evidence):
    if not previous_batch:
        return False
    name = row['name']
    try:
        previous_row = previous_batch['rows'].get(name)
        require(previous_row and previous_row.get('passed') is True and
                type(previous_row.get('returncode')) is int and previous_row['returncode'] == 0,
                'no completed case')
        inputs = report['sources']
        require(inputs['scripts'] and all(inputs['helpers'].values()) and
                previous_batch['sources'] == inputs and previous_batch['binary'] == report['binary'],
                'runtime or launcher changed')
        source = Path(previous_row['source'])
        require(source.is_absolute() and source.name == name and source.resolve() == source,
                'invalid case directory')
        command = row['command'].copy()
        command[command.index('--output') + 1] = str(source)
        require(previous_row.get('script') == row['script'] and previous_row.get('command') == command,
                'case or arguments changed')
        checksum = verify_case(name, source, tests, report['binary'], row['script'])
        require(checksum == previous_row.get('receipt'), 'case receipt changed')
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, IndexError, AttributeError) as exc:
        row['rerun_reason'] = str(exc)
        return False
    row.update(source=str(source), receipt=checksum, command=command, reused=True, returncode=0)
    return True


def run(args, *, checks=CHECKS, fixture_cases=LAYERS, identify=sources, verify_case=evidence):
    """Serial launcher shared by the isolation and multi-cut suites."""
    exe = args.blender.resolve(strict=True)
    tests = args.fixtures.resolve(strict=True)
    root = args.output.resolve()
    require(exe.is_file() and exe.suffix.lower() == '.exe', 'expected Windows executable')
    require(not root.is_relative_to(exe.parent), 'output must be outside the program directory')
    baseline = previous(args.reuse, root)
    root.mkdir(parents=True, exist_ok=False)
    binary = digest(exe)
    report = dict(passed=False, blender=str(exe), binary=binary, sources=identify(exe, tests), plan=args.plan, runs=[])

    def checkpoint():
        temp = root / 'pending.json'
        temp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf8')
        temp.replace(root / 'result.json')

    for name in args.plan:
        module, *flags = checks[name]
        path = tests / ('axismeld_' + module + '.py')
        folder = root / name
        command = [sys.executable, '-I', '-B', '-X', 'utf8', str(path),
                   '--blender', str(exe), '--output', str(folder), *flags]
        if name in fixture_cases:
            command.extend(('--fixtures', str(tests)))
        row = dict(name=name, command=command, passed=False, source=str(folder), reused=False)
        report['runs'].append(row)
        checkpoint()
        print(f'[{len(report["runs"])}/{len(args.plan)}] {name}', flush=True)
        try:
            row['script'] = digest(path)
            require(not folder.exists() and not folder.is_symlink(), 'existing case directory')
            if reuse(baseline, report, row, tests, verify_case):
                print('  verified prior result:', row['source'], flush=True)
            else:
                with (root / (name + '.log')).open('xb') as log:
                    child = subprocess.run(command, cwd=tests, stdin=subprocess.DEVNULL, stdout=log,
                                           stderr=subprocess.STDOUT, check=False)
                row['returncode'] = child.returncode
                require(child.returncode == 0, f'launcher exit {child.returncode}')
                row['receipt'] = verify_case(name, folder, tests, binary, row['script'])
            require(digest(exe) == binary, 'executable changed during run')
            require(digest(path) == row['script'] and identify(exe, tests) == report['sources'],
                    'runtime or launcher changed during run')
            row['passed'] = True
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            row['error'] = str(exc)
            print(f'{name}: {exc} ({root})', file=sys.stderr)
            return False
        finally:
            checkpoint()
    report['passed'] = True
    checkpoint()
    reused = sum(row['reused'] for row in report['runs'])
    print(f'PASS {len(args.plan)} ({root}), ran {len(args.plan) - reused}, reused {reused}')
    return True


@contextmanager
def exclusive():
    # A second invocation in the same Windows session must not overlap a live batch.
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    ctypes.set_last_error(0)
    handle = kernel.CreateMutexW(None, False, r'Local\AxisMeldIsolationChecks')
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    try:
        require(error != 183, 'another isolation batch is running')
        yield
    finally:
        kernel.CloseHandle(handle)


def main(argv=None):
    args = parse(argv)
    if args.list:
        for name in args.plan:
            print('*' if name in QUICK else ' ', name, *CHECKS[name])
        return 0
    try:
        require(sys.platform == 'win32', 'Windows required')
        with exclusive():
            return 0 if run(args) else 1
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
