# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Separate input order, element numbering and target position in native Maya set remapping."""
import argparse
from collections import Counter
import os
from pathlib import Path
import sys

import axismeld_maya_merge as ref


def trials():
    for case in ('near', 'triangle'):
        for swapped in (False, True):
            for reverse in ((False, True) if case == 'triangle' else (False,)):
                for method in ('direct', 'clicks', 'box', 'center', 'targetA', 'targetB'):
                    for order in ('AB', 'BA'):
                        suffix = ('swap' if swapped else 'base') + ('-reverseFaces' if reverse else '')
                        yield dict(id=f'{case}-{suffix}-{method}-{order}', case=case, swapped=swapped,
                                   reverseFaces=reverse, method=method, request=order)


def shell(trial):
    pts, faces = ref.shell(trial['case'] == 'triangle')
    if trial['swapped']:
        a, b = [pts.index(p) for p in ref.endpoints(trial['case'])]
        pts[a], pts[b] = pts[b], pts[a]
        permute = {a: b, b: a}
        faces = [[permute.get(i, i) for i in face] for face in faces]
    if trial['reverseFaces']:
        faces.reverse()
    return pts, faces


def fixture(cmds, om, trial):
    cmds.file(new=True, force=True)
    cmds.selectPref(trackSelectionOrder=True)
    pts, faces = shell(trial)
    transform = om.MFnTransform()
    parent = transform.create()
    transform.setName('Plate')
    mesh = om.MFnMesh()
    mesh.create([om.MPoint(*p) for p in pts], [len(f) for f in faces],
                [v for f in faces for v in f], parent=parent)
    mesh.setName('PlateShape')
    mesh.updateSurface()
    cmds.sets('Plate', edit=True, forceElement='initialShadingGroup')
    lookup = ref.catalog(ref.topology(om))
    case = trial['case']
    for name, parts in ref.targets(case).items():
        components = [lookup[ref.key(part)] for part in parts]
        assert cmds.sets(components, name=name, text='gCharacterSet') == name
    before = ref.capture(cmds, om, case)
    for name, parts in ref.targets(case).items():
        assert sorted(before['sets'][name]['geometry']) == sorted(map(ref.key, parts)), name
    return before


def box(points, order):
    corners = {'A': (11.9, 4.9), 'B': (13.1, 5.1)}
    start, end = (corners[i] for i in order)
    bounds = [sorted(p) for p in zip(start, end)]
    return [i for i, p in enumerate(points) if p[2] == 1 and
            all(lo <= p[axis] <= hi for axis, (lo, hi) in enumerate(bounds))]


def one(capture, name, domain):
    index, = capture['sets'][name]['indices'][domain]
    return index


def merge(cmds, trial, before, row):
    order, method = trial['request'], trial['method']
    ids = row['pointIds']
    args = {side: f'Plate.vtx[{i}]' for side, i in ids.items()}
    coords = dict(zip('AB', ref.endpoints(trial['case'])))
    goal = row['goal']
    cmds.select(clear=True)
    if method == 'clicks':
        cmds.select(args[order[0]], replace=True)
        cmds.select(args[order[1]], add=True)
    elif method == 'box':
        hits = box(before['mesh']['vtx'], order)
        assert sorted(ids.values()) == hits
        cmds.select([f'Plate.vtx[{i}]' for i in hits], replace=True)
    else:
        row['explicit'] = order
    if method in {'clicks', 'box'}:
        items = cmds.ls(orderedSelection=True, flatten=True) or []
        row['orderedSelection'] = ''.join(next(k for k, value in args.items() if value == item) for item in items)
        assert sorted(row['orderedSelection']) == ['A', 'B']
        row['boxHits'] = hits if method == 'box' else None
        cmds.polyMergeVertex(distance=1.01, constructionHistory=True)
        return
    inputs = [args[s] for s in order]
    distance = 1.01
    if method == 'center' or method.startswith('target'):
        # Match the geometric operation used by Maya's non-symmetric polyMergeToCenter path.
        moved = [args[s] for s in order if coords[s] != goal]
        cmds.move(*goal, moved, absolute=True, worldSpace=True)
        for member in inputs:
            assert tuple(cmds.pointPosition(member, world=True)) == goal
        distance = .000001
    cmds.polyMergeVertex(inputs, distance=distance, constructionHistory=True)


def winner(after, labels, expected):
    keep = []
    for side, label in zip('AB', labels):
        row = after['sets'][label]
        if row['geometry']:
            assert row['geometry'] == [expected], (label, expected, row)
            keep.append(side)
    return {0: 'none', 2: 'both'}.get(len(keep), ''.join(keep))


def run_one(cmds, om, trial, out):
    case = trial['case']
    row = dict(trial, explicit=None, orderedSelection=None, target=None, edgeIds=None, edgeWinner=None)
    before = fixture(cmds, om, trial)
    ref.write(out / (trial['id'] + '-before.json'), before)
    row['pointIds'] = {s: one(before, 'End' + s, 'vtx') for s in 'AB'}
    assert (row['pointIds']['A'] > row['pointIds']['B']) == trial['swapped']
    if case == 'triangle':
        row['edgeIds'] = {s: one(before, 'Side' + s + 'D', 'e') for s in 'AB'}
    a, b = ref.endpoints(case)
    if row['method'].startswith('target'):
        row['target'] = row['method'][-1]
    goal = row['goal'] = {'A': a, 'B': b, None: (12.5, 5, 1)}[row['target']]
    merge(cmds, trial, before, row)
    after = ref.capture(cmds, om, case)
    ref.write(out / (trial['id'] + '-after.json'), after)
    groups = after['sets']
    old = Counter(map(tuple, before['mesh']['vtx']))
    old.subtract((a, b))
    old.update([goal])
    assert +old == Counter(map(tuple, after['mesh']['vtx']))
    assert groups['Remote']['geometry'] == before['sets']['Remote']['geometry']
    assert not groups['LostEdge']['selection']
    assert groups['BothPoints']['geometry'] == [(goal,)]
    row['mergedId'] = one(after, 'BothPoints', 'vtx')
    row['pointWinner'] = winner(after, ('EndA', 'EndB'), (goal,))
    if case == 'triangle':
        assert not groups['LostFace']['selection'] and not groups['Vanished']['selection']
        edge = ref.key([goal, (12, 6, 1)])
        assert groups['Coalescing']['geometry'] == [edge]
        row['mergedEdgeId'] = one(after, 'Coalescing', 'e')
        row['edgeWinner'] = winner(after, ('SideAD', 'SideBD'), edge)
    for side, name, other in [('A', 'LeftEdge', (11, 5, 1)), ('B', 'RightEdge', (14, 5, 1))]:
        assert groups[name]['geometry'] == [ref.key([goal, other])], (side, groups[name])
    assert groups['BelowFace']['geometry'] == [ref.key([goal, (12, 4, 1), (13, 4, 1)])]
    return row


def rules(rows):
    result = {}

    def evaluate(rule, field, predictor):
        values = [(r['id'], r[field], predictor(r)) for r in rows if r[field] is not None]
        values = [(name, actual, predicted) for name, actual, predicted in values if predicted in ('A', 'B')]
        failures = [name for name, actual, predicted in values if actual != predicted]
        result[rule] = dict(count=len(values), matches=len(values) - len(failures), counterexamples=failures)

    def lower(ids):
        return min(ids, key=ids.get)

    evaluate('pointLowerId', 'pointWinner', lambda r: lower(r['pointIds']))
    evaluate('pointFirstArgument', 'pointWinner', lambda r: (r['explicit'] or '-')[0])
    evaluate('pointLastArgument', 'pointWinner', lambda r: (r['explicit'] or '-')[-1])
    evaluate('pointFirstSelection', 'pointWinner', lambda r: (r['orderedSelection'] or '-')[0])
    evaluate('pointLastSelection', 'pointWinner', lambda r: (r['orderedSelection'] or '-')[-1])
    evaluate('pointAtTarget', 'pointWinner', lambda r: r['target'])
    evaluate('edgeLowerId', 'edgeWinner', lambda r: lower(r['edgeIds']))
    evaluate('edgeAtRetainedPoint', 'edgeWinner', lambda r: r['pointWinner'])
    evaluate('edgeAtTarget', 'edgeWinner', lambda r: r['target'])
    return result


def probe():
    profile = Path(os.environ['MAYA_APP_DIR']).resolve(strict=True).parent
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    os.chdir(profile)
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        from maya import cmds
        import maya.api.OpenMaya as om
        assert cmds.about(batch=True) and cmds.about(apiVersion=True) == ref.API
        assert Path(cmds.internalVar(userAppDir=True)).resolve() == profile / 'MAYA_APP_DIR'
        plugins = {p: cmds.pluginInfo(p, query=True, autoload=True)
                   for p in cmds.pluginInfo(query=True, listPlugins=True) or []}
        assert not any(plugins.values()), plugins
        cases = profile / 'cases'
        cases.mkdir()
        rows = []
        for trial in trials():
            print('BEGIN', trial['id'], flush=True)
            row = run_one(cmds, om, trial, cases)
            rows.append(row)
            ref.write(profile / 'observations.json', dict(plugins=plugins, rows=rows, rules=rules(rows)))
            print('OBSERVED', trial['id'], row['pointWinner'], row['edgeWinner'], flush=True)
        assert len(rows) == 72
        print('MAYA_WINNER_PASS', flush=True)
    finally:
        maya.standalone.uninitialize()


def launch():
    from axismeld_monitor_runner import run_private

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mayapy', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    binary = args.mayapy.resolve(strict=True)
    root = args.output.resolve()
    if sys.platform != 'win32' or binary.name.lower() != 'mayapy.exe' or root.is_relative_to(binary.parent):
        parser.error('Provide mayapy.exe and an unused directory outside its installation')
    root.mkdir(parents=True, exist_ok=False)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('MAYA_', 'PYTHON', 'AXISMELD_'))}
    for name in ('MAYA_APP_DIR', 'MAYA_PROJECT', 'MAYA_SCRIPT_PATH', 'MAYA_MODULE_PATH',
                 'MAYA_PLUG_IN_PATH', 'TEMP'):
        path = root / name
        path.mkdir()
        env[name] = str(path)
    prefs = root / 'MAYA_APP_DIR/2026/prefs'
    prefs.mkdir(parents=True)
    (prefs / 'pluginPrefs.mel').write_text('// no plug-ins\n', encoding='ascii')
    (root / 'MAYA_SCRIPT_PATH/userSetup.mel').write_text('// no startup commands\n', encoding='ascii')
    env.update(TMP=env['TEMP'], TMPDIR=env['TEMP'], MAYA_SKIP_USERSETUP_PY='1',
               MAYA_NO_INITIAL_AUTOLOAD_MT='1', MAYA_DISABLE_CIP='1', MAYA_DISABLE_ADP='1',
               MAYA_NO_HOME='1', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
               PYTHONUTF8='1', PYTHONIOENCODING='utf-8', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
    script = Path(__file__).resolve()
    result = dict(passed=False, api=ref.API, script=ref.digest(script), fixture=ref.digest(Path(ref.__file__)))
    log = root / 'events.log'
    result['process'] = status = run_private([str(binary), '-B', str(script), '--probe'], env, log, timeout=240)
    if (root / 'observations.json').exists():
        result.update(ref.read(root / 'observations.json'))
    ref.write(root / 'result.json', result)
    assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
    assert b'MAYA_WINNER_PASS' in log.read_bytes() and b'Traceback' not in log.read_bytes(), log
    assert len(result['rows']) == len(list(trials())) and result['rules'] == rules(result['rows'])
    result['passed'] = True
    ref.write(root / 'result.json', result)
    print('MAYA_WINNER_REFERENCE_PASS', len(result['rows']))
    for label, value in result['rules'].items():
        print(label, value['matches'], '/', value['count'])


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    if sys.argv[1:] == ['--probe']:
        probe()
    else:
        launch()
