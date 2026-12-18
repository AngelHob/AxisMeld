# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Serial Windows multi-cut, duplicate, isolation and workspace checks."""
from hashlib import sha256
import json
from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_isolation as serial
from check_isolation import digest, require

sys.path.insert(0, str(serial.TESTS))
import axismeld_knife_evidence as proof
import axismeld_knife_workspace_audit as workspace
import axismeld_knife_window_audit as windows
import axismeld_masked_pick as pick


QUICK = ('stroke', 'escape', 'preset-click', 'close')
CHECKS = {
    'sibling': ('knife_duplicate_sibling', '--case', 'both', '--clear-after'),
    'transition': ('knife_duplicate_transition',),
    'close': ('knife_duplicate_close',),
    'occupied': ('knife_duplicate_conflict', '--case', 'occupied'),
    'free': ('knife_duplicate_conflict', '--case', 'free'),
    'scope-control': ('knife_duplicate_conflict', '--case', 'scope-control'),
    'scope-escape': ('knife_duplicate_conflict', '--case', 'scope-escape'),
    'segment': ('knife_segment_undo',),
    'stroke': ('knife_duplicate_handoff', '--cut-face'),
    'escape': ('knife_duplicate_handoff', '--cut-face', '--escape'),
    'again': ('knife_duplicate_handoff', '--cut-face', '--repeat'),
    'longer': ('knife_duplicate_handoff', '--continue-cut'),
    'control': ('knife_duplicate_handoff', '--control', '--cut-face'),
    'remap': ('duplicate_guards', '--case', 'remap'),
    'modal': ('duplicate_guards', '--case', 'modal'),
    'empty': ('duplicate_guards', '--case', 'empty'),
    'move': ('duplicate_guards', '--case', 'move'),
    'override': ('duplicate_guards', '--case', 'override'),
    'membership': ('knife_duplicate_membership',),
    'pick-material': ('masked_pick', '--case', 'material'),
    'pick-object': ('masked_pick', '--case', 'object'),
    'pair': ('duplicate_scope', '--case', 'pair'),
    'windows': ('duplicate_scope_extra', '--case', 'windows'),
    'xray': ('duplicate_scope_extra', '--case', 'xray'),
    'scope-exit': ('duplicate_scope_exit', '--case', 'exit'),
    'scope-remove': ('duplicate_scope_exit', '--case', 'remove'),
    'replay': ('knife_duplicate_replay',),
    'workspace-preview': ('knife_workspace', '--case', 'preview'),
    'workspace-duplicate': ('knife_workspace', '--case', 'duplicate'),
    'destination': ('knife_destination',),
    'ambiguous': ('knife_workspace_ambiguous',),
    'preset-fresh': ('knife_preset', '--case', 'fresh'),
    'preset-cached': ('knife_preset', '--case', 'cached'),
    'pin': ('knife_workspace_pin',),
    'preset-click': ('knife_preset_click', '--case', 'fresh'),
    'pin-family': ('knife_pin_family',),
    'same-family': ('knife_pin_family', '--same-scene'),
    'project-click': ('knife_project_click', '--case', 'duplicate'),
    'occupied-layout': ('knife_occupied_layout',),
    'repeat-guard': ('knife_repeat_guard',),
    'rejected-fresh': ('knife_new_preset', '--case', 'fresh'),
    'rejected-cached': ('knife_new_preset', '--case', 'cached'),
}
GROUPS = {
    'handoff': tuple(proof.PLANS),
    'workspace': (*workspace.CASES, 'preset-click', 'project-click', 'pin-family', 'same-family'),
    'isolation': ('pick-material', 'pick-object', 'pair', 'windows', 'xray', 'scope-exit', 'scope-remove'),
    'window-safety': tuple(windows.CASES),
    'membership': ('membership', 'replay'),
}
GRID = 'axismeld_isolate_loop_events.py'


def parse(argv):
    return serial.parse(argv, checks=CHECKS, groups=GROUPS, quick=QUICK, description=__doc__)


def identify(exe, tests):
    result = serial.sources(exe, tests)
    result['helpers'].update({p.name: digest(p) for p in
                              map(Path, (__file__, proof.__file__, workspace.__file__, windows.__file__))})
    return result


def check_process(folder, row):
    require(all(type(row[k]) is int for k in ('foreground', 'returncode', 'samples')) and
            row['returncode'] == row['foreground'] == 0 and row['samples'] > 0, 'host failed')
    log = folder / 'events.log'
    require(log.resolve(strict=True) == log, 'redirected log')
    text = log.read_text('utf8')
    require(text.rstrip().endswith('Blender quit') and not any(marker in text for marker in
            ('Traceback', 'Not freed memory blocks', 'Assertion failed')), 'unclean log')


def rows(folder, name):
    path = folder / (name + '.jsonl')
    require(path.resolve(strict=True) == path, 'redirected trace')
    return [proof.read_json(line) for line in path.read_text('utf8').splitlines()]


def check_switch(key, folder, data):
    states = rows(folder, 'states')
    history = rows(folder, 'history')
    labels = data['stages']
    require([s['stage'] for s in states] == labels == [h['stage'] for h in history] and
            data['visible'] == {h['stage']: h['visible'] for h in history}, 'switch trace')
    require(len(set(labels)) == len(labels), 'duplicate switch labels')
    anchor = history[labels.index('anchor')]['visible']
    for state, step in zip(states, history, strict=True):
        stage = state['stage']
        if labels.index(stage) < labels.index('anchor'):
            continue
        copy = stage not in ('anchor', 'preview', 'undo')
        cut = stage in ('finish-Q', 'after-Q-return')
        pending = stage == 'preview' or (copy and not cut)
        require(step['visible'] == (anchor + ['Knife Topology Tool'] if cut else anchor), 'undo depth')
        require(state['tool'] == ('builtin.knife' if pending else 'builtin.select_box') and
                state['modal'] == ([proof.KNIFE] if pending and stage != 'parent-request' else []),
                'wrong tool or active window')
        require(set(state['meshes']) == ({'Cube', 'Cube.001'} if copy else {'Cube'}), 'duplicate count')
        proof.mesh_proof(state['meshes']['Cube'], cut, False, False, 'empty' if cut else 'quad')
        if copy:
            proof.mesh_proof(state['meshes']['Cube.001'], False, False, False, None)
    for name in ('duplicate.png', 'finish-Q.png', 'undo.png' if key.endswith('-click') else 'blocked.png'):
        workspace.check_png((folder / name).read_bytes())


def check_extra(key, folder, data, hashes, exe, script):
    require(data['passed'] is True and not data.get('launchError'), 'failed or incomplete')
    if key in ('windows', 'xray'):
        modes = ['windows'] if key == 'windows' else ['now', 'redraw']
        require(data['case'] == key and data['candidate_passed'] is True and data['baseline'] is False and
                [r['mode'] for r in data['runs']] == modes, 'wrong viewport case')
        require(data['fixtures'] == {k: hashes['axismeld_' + k + '.py'] for k in
                ('panel_isolate_window', 'isolate_loop_events', 'duplicate_scope')}, 'viewport helpers')
        for row in data['runs']:
            check_process(folder / row['mode'], row)
            summary = row['summary']
            require(row['completed'] is True and summary['mode'] == row['mode'] and
                    summary['failures'] == summary['lost'] == [] and summary['pixels'], 'viewport failure')
            if key == 'xray':
                require(summary['included'] is False and set(summary['pixels']) == {'before-A', 'after-A'},
                        'X-Ray lost the face mask or included an entire duplicate')
    else:
        check_process(folder, data)

    if key in ('membership', 'replay', 'pin-family', 'same-family', 'preset-click', 'project-click'):
        names = {exe, script, proof.HELPER, proof.DRIVER}
        if key in ('pin-family', 'same-family'):
            names.update(('axismeld_knife_workspace_pin.py', 'axismeld_knife_workspace.py',
                          'axismeld_knife_duplicate_sibling.py'))
        if key in ('preset-click', 'project-click'):
            names.update(('axismeld_knife_preset_click.py', 'axismeld_knife_preset.py',
                          'axismeld_hotbox_image_fixture.py'))
        require(data['hashes'] == {n: hashes[n] for n in names}, 'wrong host or helper')
    else:
        require(data['binary'] == hashes[exe] and data['script'] == hashes[script], 'host or script')
        if key not in ('windows', 'xray'):
            require(data['helper'] == hashes[proof.HELPER], 'wrong fixture')

    if key in ('pin-family', 'same-family', 'preset-click', 'project-click'):
        check_switch(key, folder, data)

    if key.startswith('pick-'):
        samples = [r for r in rows(folder, 'diagnostics') if r['stage'] == 'sample']
        require([(r['side'], r['site']) for r in samples] == list(pick.SAMPLES) and
                all(r['actual'] == r['expected'] == pick.wanted(key[5:], r['side'], r['site'], False)
                    for r in samples), 'pick evidence')
        for name in ('isolated.png', 'restored.png'):
            workspace.check_png((folder / name).read_bytes())
        require(data['case'] == key[5:] and data['baseline'] is data['reproduced'] is False and
                data['samplesChecked'] == 11 and data['mismatches'] == [], 'pick samples')
    elif key == 'pair':
        summary = data['summary']
        require(data['mode'] == summary['mode'] == 'pair' and data['grid'] == hashes[GRID] and
                summary['source_unchanged'] is True and summary['failures'] == [] and
                summary['created'] == 1 and summary['pixels'], 'paired view')
    elif key in ('scope-exit', 'scope-remove'):
        require(data['case'] == key[6:] and not data['issues'] and data['stages'] ==
                'anchor isolated copy changed undo redo'.split(), 'scope restored unexpectedly')
    elif key == 'membership':
        require(data['recalled'] == ['POINT', 'EDGE', 'FACE'] and data['stages'] ==
                ['panel-' + k for k in 'anchor preview copy commit undo redo rewind'.split()] +
                ['triangle-' + k for k in 'anchor preview copy commit undo redo'.split()], 'set recall')
    elif key == 'replay':
        require(data['ordered'] is data['warning'] is True and data['outcome'] == 'observed' and
                data['stages'] == ['initial', 'preview', 'duplicate', 'after-key'], 'replayed input')
    elif key in ('pin-family', 'same-family'):
        require(data['sameScene'] is (key == 'same-family') and data['preflight'] is True and
                data['stages'] == ('ready preflight-return anchor preview duplicate parent-request '
                                   'blocked finish-Q after-Q-return').split(), 'window group')
        for file in ('duplicate.png', 'blocked.png', 'finish-Q.png', 'destination.png'):
            require(data['images'][file] == digest(folder / file), 'window evidence')
    elif key == 'preset-click':
        targets = ('MODELING', 'GENERAL')
        require(data['stages'] == workspace.plan('preset-fresh') and data['case'] == 'fresh' and
                data['actions'] == [['PRESET', k] for k in targets] and
                data['clicks'] == [k + s for k in targets for s in ('-button', '-item')], 'preset action')
        events = rows(folder, 'progress')
        require([(v['target'], v['tool']) for v in events if v['kind'] == 'TOOL'] ==
                [(target, 'builtin.knife') for target in targets], 'wrong workspace tool')
    elif key == 'project-click':
        action, = data['actions']
        require(data['case'] == 'duplicate' and action['kind'] == 'CHOOSE' and
                action['source'] != action['target'] and data['clicks'] == ['button', 'item'] and
                data['stages'] == 'ready anchor preview duplicate project focused finish-Q undo'.split(),
                'project action')


def evidence(key, folder, tests, binary, script, *, exe):
    checks = {'axismeld_' + v[0] + '.py' for v in CHECKS.values()}
    checks.update((GRID, proof.HELPER, 'axismeld_hotbox_image_fixture.py'))
    hashes = {file: digest(tests / file) for file in checks}
    hashes[exe] = binary
    name = 'axismeld_' + CHECKS[key][0] + '.py'
    require(hashes[name] == script and folder.resolve(strict=True) == folder, 'unexpected input')
    files = {}
    try:
        if key in proof.PLANS:
            proof.audit(folder, key, hashes, exe, files)
        elif key in workspace.CASES:
            workspace.audit(folder, key, hashes, exe, proof, files)
        elif key in windows.CASES:
            windows.audit(folder, key, hashes, exe, files)
        else:
            result = folder / 'result.json'
            require(result.resolve(strict=True) == result, 'redirected result')
            check_extra(key, folder, proof.read_json(result.read_text('utf8')), hashes, exe, name)
        # Reuse also requires unchanged logs, screenshots and case-specific JSON traces.
        for path in sorted(folder.rglob('*')):
            if path.suffix.lower() not in {'.json', '.jsonl', '.png', '.log'}:
                continue
            require(path.resolve(strict=True) == path and path.is_file(), 'redirected case evidence')
            files[path.relative_to(folder).as_posix()] = digest(path)
        require('result.json' in files, 'missing result')
        return sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    except (KeyError, TypeError, IndexError, AttributeError, OverflowError, RuntimeError, AssertionError) as error:
        raise ValueError(f'invalid {key} evidence: {error}') from error


def run(args):
    def verify(*params):
        return evidence(*params, exe=args.blender.resolve().name)

    return serial.run(args, checks=CHECKS, fixture_cases=CHECKS, identify=identify, verify_case=verify)


def main(argv=None):
    args = parse(argv)
    if args.list:
        for key in args.plan:
            print('*' if key in QUICK else ' ', key, *CHECKS[key])
        return 0
    try:
        require(sys.platform == 'win32', 'Windows required')
        with serial.exclusive():
            return 0 if run(args) else 1
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
