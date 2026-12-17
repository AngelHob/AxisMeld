# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe native Maya set membership when two adjacent triangles disappear together."""

import argparse
from collections import Counter
import os
from pathlib import Path
import sys


A, B = (-1, -1, -1), (-1, -1, 1)
D, G, H, E, I, J = (-1, 1, -1), (-1, 1, 1), (1, -1, -1), (1, -1, 1), (1, 1, -1), (1, 1, 1)
MID = (-1, -1, 0)
FACES = ((A, B, D), (B, G, D), (A, H, E), (A, E, B), (H, I, J, E),
         (D, G, J, I), (A, D, I, H), (B, E, J, G))
TARGETS = {
    'EndA': [(A,)], 'EndB': [(B,)], 'BothPoints': [(A,), (B,)],
    'LostEdge': [(A, B)], 'DeadD': [FACES[0]], 'DeadE': [FACES[3]], 'DeadBoth': [FACES[0], FACES[3]],
    'SideAD': [(A, D)], 'SideBD': [(B, D)], 'SideAE': [(A, E)], 'SideBE': [(B, E)],
    'BothD': [(A, D), (B, D)], 'BothE': [(A, E), (B, E)],
    'AllFour': [(A, D), (B, D), (A, E), (B, E)], 'Remote': [FACES[4]], 'Adjacent': [FACES[1]],
}


def cases():
    for swap in (False, True):
        for reverse in (False, True):
            for order in ('AB', 'BA'):
                name = ('swap' if swap else 'base') + ('-reverse-' if reverse else '-forward-') + order
                yield dict(id=name, swapped=swap, reverseFaces=reverse, request=order)


def shell(trial):
    points = ([B, A] if trial['swapped'] else [A, B]) + sorted((D, G, H, E, I, J))
    rings = [[points.index(p) for p in face] for face in FACES]
    if trial['reverseFaces']:
        rings.reverse()
    return points, rings


def capture(cmds, om):
    mesh = ref.topology(om)
    lookup = ref.geometry(mesh)
    result = {}
    for name in TARGETS:
        exists = cmds.objExists(name)
        raw = sorted(cmds.sets(name, query=True) or []) if exists else []
        cmds.select(clear=True)
        if exists:
            assert cmds.sets(name, query=True, text=True) == 'gCharacterSet'
            cmds.select(name, replace=True)
        selection = sorted(cmds.ls(selection=True, flatten=True, long=True) or [])
        indices = {d: [] for d in ref.DOMAINS}
        geometry = []
        for item in selection:
            owner, component = item.rsplit('.', 1)
            assert owner in ('|Plate', '|Plate|PlateShape'), item
            domain, index = component.rstrip(']').split('[')
            indices[domain].append(int(index))
            geometry.append(lookup[domain][int(index)])
        result[name] = dict(exists=exists, raw=raw, selection=selection, indices=indices, geometry=geometry)
    cmds.select(clear=True)
    return dict(mesh=mesh, sets=result)


def seed(cmds, om, trial, profile):
    cmds.file(new=True, force=True, executeScriptNodes=False)
    points, faces = shell(trial)
    transform = om.MFnTransform()
    parent = transform.create()
    transform.setName('Plate')
    mesh = om.MFnMesh()
    mesh.create([om.MPoint(*point) for point in points], [len(f) for f in faces],
                [v for f in faces for v in f], parent=parent)
    mesh.setName('PlateShape')
    mesh.updateSurface()
    cmds.sets('Plate', edit=True, forceElement='initialShadingGroup')
    lookup = ref.catalog(ref.topology(om))
    for name, items in TARGETS.items():
        members = [lookup[ref.key(item)] for item in items]
        assert cmds.sets(members, name=name, text='gCharacterSet') == name
    before = capture(cmds, om)
    ref.write(profile / (trial['id'] + '-before.json'), before)
    for name, parts in TARGETS.items():
        assert sorted(before['sets'][name]['geometry']) == sorted(map(ref.key, parts)), name
    inputs = [lookup[({'A': A, 'B': B}[side],)] for side in trial['request']]
    cmds.select(clear=True)
    cmds.move(*MID, inputs, absolute=True, worldSpace=True)
    assert all(tuple(cmds.pointPosition(item, world=True)) == MID for item in inputs)
    cmds.polyMergeVertex(inputs, distance=.000001, constructionHistory=True)
    return before


def observe(trial, before, after):
    groups = after['sets']
    dims = lambda data: [len(data['mesh'][d]) for d in ref.DOMAINS]
    assert dims(before) == [8, 14, 8] and dims(after) == [7, 11, 6]
    assert Counter(map(tuple, after['mesh']['vtx'])) == Counter((MID, D, E, G, H, I, J))
    # Compare every surviving boundary by coordinates, not by the array index after a merge.
    def mapped(item):
        return ref.key({MID if tuple(p) in (A, B) else tuple(p) for p in item})

    for domain, minimum in (('e', 2), ('f', 3)):
        expected = {mapped(item) for item in ref.geometry(before['mesh'])[domain]}
        actual = ref.geometry(after['mesh'])[domain]
        assert len(actual) == len(set(actual))
        assert {ring for ring in expected if len(ring) >= minimum} == set(actual)
    point_ids = {s: winner.one(before, 'End' + s, 'vtx') for s in 'AB'}
    assert (point_ids['A'] > point_ids['B']) == trial['swapped']
    row = dict(trial, pointIds=point_ids, pointWinner=winner.winner(after, ('EndA', 'EndB'), (MID,)),
               edgeIds={}, edgeWinners={}, unions={}, vanished={})
    row['unions']['BothPoints'] = groups['BothPoints']['geometry'] == [(MID,)]
    edges = []
    for side, point in (('D', D), ('E', E)):
        edge = ref.key([MID, point])
        edges.append(edge)
        labels = ['Side' + s + side for s in 'AB']
        row['edgeIds'][side] = {s: winner.one(before, name, 'e') for s, name in zip('AB', labels)}
        row['edgeWinners'][side] = winner.winner(after, labels, edge)
        row['unions']['Both' + side] = groups['Both' + side]['geometry'] == [edge]
    row['unions']['AllFour'] = sorted(groups['AllFour']['geometry']) == sorted(edges)
    for name in ('LostEdge', 'DeadD', 'DeadE', 'DeadBoth'):
        row['vanished'][name] = not groups[name]['selection']
    row['remote'] = groups['Remote']['geometry'] == [ref.key(FACES[4])]
    row['adjacent'] = groups['Adjacent']['geometry'] == [ref.key([MID, G, D])]
    prediction = min(point_ids, key=point_ids.get)
    row['aligned'] = (row['pointWinner'] == prediction and set(row['edgeWinners'].values()) == {prediction}
                      and all(row['unions'].values()) and all(row['vanished'].values())
                      and row['remote'] and row['adjacent'])
    return row


def probe(stage):
    profile = Path(os.environ['MAYA_APP_DIR']).resolve(strict=True).parent
    assert stage == profile.name and stage in ('seed', *ref.FORMATS)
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
        ref.write(profile / 'environment.json', dict(api=ref.API, plugins=plugins))
        root = profile.parent
        rows = []
        for trial in cases():
            name = trial['id']
            print('BEGIN', stage, name, flush=True)
            if stage == 'seed':
                before = seed(cmds, om, trial, profile)
            else:
                before = ref.read(root / 'seed' / (name + '-before.json'))
                path = root / (name + '.' + stage)
                cmds.file(path.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False)
            after = capture(cmds, om)
            ref.write(profile / (name + '-after.json'), after)
            row = observe(trial, before, after)
            rows.append(row)
            ref.write(profile / 'observations.json', rows)
            if stage == 'seed':
                for ext, kind in ref.FORMATS.items():
                    path = root / (name + '.' + ext)
                    assert not path.exists()
                    cmds.file(rename=path.as_posix())
                    cmds.file(save=True, type=kind, prompt=False)
            print('OBSERVED', stage, name, row['pointWinner'], row['edgeWinners'], row['aligned'], flush=True)
        assert len(rows) == 8
        print('MAYA_TRIANGLE_PASS', stage, flush=True)
    finally:
        maya.standalone.uninitialize()


def launch(args):
    from axismeld_monitor_runner import run_private
    binary = args.mayapy.resolve(strict=True)
    root = args.output.resolve()
    assert sys.platform == 'win32' and binary.name.lower() == 'mayapy.exe'
    assert not root.is_relative_to(binary.parent) and not args.output.is_symlink()
    root.mkdir(parents=True, exist_ok=False)
    script = Path(__file__).resolve()
    names = [trial['id'] for trial in cases()]
    result = dict(passed=False, api=ref.API, script=ref.digest(script), stages={}, files={},
                  fixtures={mod.__name__: ref.digest(Path(mod.__file__)) for mod in (winner, ref)})
    for stage in ('seed', *ref.FORMATS):
        profile = root / stage
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('MAYA_', 'PYTHON', 'AXISMELD_'))}
        for name in ('MAYA_APP_DIR', 'MAYA_PROJECT', 'MAYA_SCRIPT_PATH', 'MAYA_MODULE_PATH',
                     'MAYA_PLUG_IN_PATH', 'TEMP'):
            folder = profile / name
            folder.mkdir(parents=True)
            env[name] = str(folder)
        prefs = profile / 'MAYA_APP_DIR/2026/prefs'
        prefs.mkdir(parents=True)
        (prefs / 'pluginPrefs.mel').write_text('// no plug-ins\n', encoding='ascii')
        (profile / 'MAYA_SCRIPT_PATH/userSetup.mel').write_text('// no startup commands\n', encoding='ascii')
        env.update(TMP=env['TEMP'], TMPDIR=env['TEMP'], MAYA_SKIP_USERSETUP_PY='1',
                   MAYA_NO_INITIAL_AUTOLOAD_MT='1', MAYA_DISABLE_CIP='1', MAYA_DISABLE_ADP='1',
                   MAYA_NO_HOME='1', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                   PYTHONUTF8='1', PYTHONIOENCODING='utf-8', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
        log = profile / 'events.log'
        cmd = [str(binary), '-B', str(script), '--probe', stage, '--fixtures', str(args.fixtures.resolve())]
        status = run_private(cmd, env, log, timeout=150)
        result['stages'][stage] = status
        ref.write(root / 'result.json', result)
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
        assert b'MAYA_TRIANGLE_PASS' in log.read_bytes() and b'Traceback' not in log.read_bytes(), log
        rows = ref.read(profile / 'observations.json')
        assert [r['id'] for r in rows] == names
        if stage == 'seed':
            result['rows'] = rows
            result['files'] = {f'{n}.{ext}': ref.digest(root / f'{n}.{ext}')
                               for n in names for ext in ref.FORMATS}
        else:
            assert result['rows'] == rows
            for name in names:
                file = name + '-after.json'
                assert ref.read(profile / file) == ref.read(root / 'seed' / file), (stage, name)
        assert all(ref.digest(root / path) == value for path, value in result['files'].items())
        ref.write(root / 'result.json', result)
    result['passed'] = True
    result['counterexamples'] = [r['id'] for r in result['rows'] if not r['aligned']]
    result['aligned'] = not result['counterexamples']
    ref.write(root / 'result.json', result)
    print('MAYA_TRIANGLE_COMPLETE', len(result['files']), 'aligned', result['aligned'])


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mayapy', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--probe', choices=('seed', 'ma', 'mb'), help=argparse.SUPPRESS)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    import axismeld_maya_merge as ref
    import axismeld_maya_winner as winner
    if args.probe:
        probe(args.probe)
    elif args.mayapy and args.output:
        launch(args)
    else:
        parser.error('Provide --mayapy and --output')
