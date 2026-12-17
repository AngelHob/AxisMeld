# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya 2026.2 data commands for component duplication. No UI, keyboard or custom options.

Capture MFnSet paths and geometry after chip-off, after separation and after file reload.
A duplicate -rr rejection is an observation only when it leaves membership and geometry intact."""

import argparse
import os
from pathlib import Path
import sys


CASES = ('point', 'edge', 'face', 'duplicate', 'extract')
NAMES = ('Vertices', 'Edges', 'Faces', 'Combined', 'Remote', 'Border')


def geometry(cmds, om):
    meshes = {}
    for path in sorted(cmds.ls(dag=True, type='mesh', long=True, allPaths=True) or []):
        dag = om.MSelectionList().add(path).getDagPath(0)
        fn = om.MFnMesh(dag)
        meshes[path] = dict(uuid=iso.uuid(cmds, path), owner=iso.uuid(cmds, path.rpartition('|')[0]),
                            intermediate=bool(cmds.getAttr(path + '.intermediateObject')),
                            vtx=[[round(p.x, 6), round(p.y, 6), round(p.z, 6)]
                                 for p in fn.getPoints(om.MSpace.kWorld)],
                            e=[list(fn.getEdgeVertices(i)) for i in range(fn.numEdges)],
                            f=[list(fn.getPolygonVertices(i)) for i in range(fn.numPolygons)])
    return meshes


def members(cmds, om, name, meshes):
    if not cmds.objExists(name):
        return dict(uuid=None, native=[], expanded=[], raw=[])
    assert cmds.nodeType(name) == 'objectSet' and cmds.sets(name, query=True, text=True) == iso.QUICK
    domains = {om.MFn.kMeshVertComponent: 'vtx', om.MFn.kMeshEdgeComponent: 'e',
               om.MFn.kMeshPolygonComponent: 'f'}
    native = om.MFnSet(om.MSelectionList().add(name).getDependNode(0)).getMembers(False)
    iterator = om.MItSelectionList(native)
    items = []
    while not iterator.isDone():
        assert iterator.itemType() == om.MItSelectionList.kDagSelectionItem
        dag, component = iterator.getComponent()
        path = dag.fullPathName()
        if component.isNull():
            items.append(path)
        else:
            kind = domains[component.apiType()]
            part = om.MFnSingleIndexedComponent(component)
            indices = range(len(meshes[path][kind])) if part.isComplete else part.getElements()
            for index in indices:
                items.append(f'{path}.{kind}[{index}]')
        iterator.next()
    cmds.select(clear=True)
    cmds.select(name, replace=True)
    expanded = sorted(cmds.ls(selection=True, flatten=True, long=True) or [])
    cmds.select(clear=True)
    return dict(uuid=iso.uuid(cmds, name), native=sorted(items), expanded=expanded,
                raw=sorted(cmds.sets(name, query=True) or []))


def capture(cmds, om, profile, tag):
    selected = sorted(cmds.ls(selection=True, flatten=True, long=True) or [])
    meshes = geometry(cmds, om)
    sets = {name: members(cmds, om, name, meshes) for name in NAMES}
    data = dict(meshes=meshes, sets=sets)
    ref.write(profile / f'{tag}.json', dict(data, selectedBeforeQuery=selected))
    return data


def build(cmds, om):
    cmds.file(new=True, force=True, executeScriptNodes=False)
    cmds.polyPlane(name='Panel', width=4, height=2, subdivisionsX=4, subdivisionsY=1,
                   axis=(0, 1, 0), constructionHistory=False)
    mesh, = geometry(cmds, om).values()

    def items(kind, x):
        result = []
        for i, element in enumerate(mesh[kind]):
            if kind == 'vtx':
                match = element[0] == x
            else:
                xs = [mesh['vtx'][j][0] for j in element]
                match = min(xs) == max(xs) == x if kind == 'e' else sum(xs) / len(xs) == x
            if match:
                result.append(f'|Panel.{kind}[{i}]')
        return result

    point = items('vtx', -1)[0]
    edge, = items('e', -1)
    left, = items('f', -1.5)
    adjacent, = items('f', -.5)
    border, = items('e', 0)
    remote, = items('f', 1.5)
    groups = ([point], [edge], [left], [point, edge, left], [remote], [items('vtx', 0)[0], border])
    for name, targets in zip(NAMES, groups):
        assert cmds.sets(targets, name=name, text=iso.QUICK) == name
    cmds.select(clear=True)
    return dict(point=[point], edge=[edge], face=[left], duplicate=[left, adjacent], extract=[left, adjacent])


def summary(data):
    return dict(faces={key: len(v['f']) for key, v in data['meshes'].items() if not v['intermediate']},
                members={key: v['native'] for key, v in data['sets'].items()})


def measure(cmds, om, root, profile, case):
    targets = build(cmds, om)[case]
    before = capture(cmds, om, profile, case + '-before')
    assert [len(row['native']) for row in before['sets'].values()] == [1, 1, 1, 3, 1, 2]
    cmds.select(targets, replace=True)
    report = dict(targets=targets, before=summary(before))
    if case in ('point', 'edge', 'face'):
        # performDuplicate false -> duplicatePreset -> duplicate -rr on the active selection.
        # Keep rejection evidence separate from successful no-ops and geometry changes.
        report['command'] = 'duplicate -rr'
        try:
            report['returned'] = cmds.duplicate(returnRootsOnly=True)
        except RuntimeError as error:
            report['rejected'] = str(error)
    else:
        duplicate = case == 'duplicate'
        report['command'] = 'polyChipOff then polySeparate -rs 1'
        report['chipNodes'] = cmds.polyChipOff(targets, ch=True, kft=True, dup=duplicate, off=0.0)
        data = capture(cmds, om, profile, case + '-chip')
        report['chip'] = summary(data)
        assert list(report['chip']['faces'].values()) == [6 if duplicate else 4], report
        # Capture resets selection. Address the known transform directly for the second step.
        report['returned'] = cmds.polySeparate('|Panel', rs=True, ch=True)
    after = capture(cmds, om, profile, case + '-after')
    report['after'] = summary(after)
    ref.write(profile / f'{case}-commands.json', report)
    if case in ('duplicate', 'extract'):
        # Record the actual output independently from the shape expected by the UI.
        # With -rs 1 and coincident shells, history can keep extra intermediate meshes.
        report['visibleFaces'] = sorted(report['after']['faces'].values())
        report['intermediateFaces'] = sorted(len(v['f']) for v in after['meshes'].values()
                                             if v['intermediate'])
        assert report['visibleFaces'] and all(n > 0 for n in report['visibleFaces']), report
    if 'rejected' in report:
        assert after == before, report
    path = root / f'{case}.ma'
    assert not path.exists()
    cmds.file(rename=path.as_posix())
    cmds.file(save=True, type='mayaAscii', prompt=False)
    digest = ref.digest(path)
    cmds.file(new=True, force=True, executeScriptNodes=False)
    cmds.file(path.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False,
              loadReferenceDepth='none')
    reopened = capture(cmds, om, profile, case + '-reopen')
    assert digest == ref.digest(path)
    report['stable'] = reopened == after
    ref.write(profile / f'{case}-commands.json', report)
    return report


def probe(cases):
    profile = Path(os.environ['MAYA_APP_DIR']).resolve(strict=True).parent
    assert profile.name == 'probe' and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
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
        ref.write(profile / 'environment.json', dict(api=ref.API, plugins=plugins))
        assert not any(plugins.values()), plugins
        observations = {}
        for case in cases:
            print('BEGIN', case, flush=True)
            observations[case] = measure(cmds, om, profile.parent, profile, case)
            ref.write(profile / 'observations.json', observations)
        print('MAYA_FACE_DUPLICATE_PASS', flush=True)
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
    profile = root / 'probe'
    result = dict(passed=False, api=ref.API, script=ref.digest(script),
                  fixtures={m.__name__: ref.digest(Path(m.__file__)) for m in (ref, iso)})
    ref.write(root / 'result.json', result)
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
    cmd = [str(binary), '-B', str(script), '--probe', '--fixtures', str(args.fixtures.resolve())]
    cases = args.only or CASES
    cmd.extend(['--only', *cases])
    status = result['stage'] = run_private(cmd, env, log, timeout=150)
    ref.write(root / 'result.json', result)
    assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
    assert b'MAYA_FACE_DUPLICATE_PASS' in log.read_bytes() and b'Traceback' not in log.read_bytes(), log
    result['observations'] = ref.read(profile / 'observations.json')
    assert set(result['observations']) == set(cases)
    result['files'] = {f'{case}.ma': ref.digest(root / f'{case}.ma') for case in cases}
    ref.write(root / 'result.json', result)
    assert all(row['stable'] for row in result['observations'].values()), 'Check native reload differences'
    result['passed'] = True
    ref.write(root / 'result.json', result)
    print('MAYA_FACE_DUPLICATE_COMPLETE', len(result['files']))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mayapy', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--only', nargs='+', choices=CASES)
    parser.add_argument('--probe', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    import axismeld_maya_merge as ref
    import axismeld_maya_isolate_members as iso
    if args.probe:
        probe(args.only or CASES)
    elif args.mayapy and args.output:
        launch(args)
    else:
        parser.error('Provide --mayapy and --output')
