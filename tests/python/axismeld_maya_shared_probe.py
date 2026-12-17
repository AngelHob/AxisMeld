# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Probe Maya instance safety with generated scenes, the real exchange launcher and an independent reopen.

Expect precisely the linked pair by default. --legacy-expanded checks the old warning instead.
Use --warning-only BASELINE or --patch-only BASELINE to reuse its verified inputs.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import importlib
import json
import os
from pathlib import Path
import shutil
import sys


SCRIPT = Path(__file__).resolve()
FORMATS = {'ma': 'mayaAscii', 'mb': 'mayaBinary'}
LEFT, RIGHT, COPY = '|Left|Part', '|Right|Part', '|Copy|Part'
RENAMED = '|Right|Reviewed'
API = 20260200
FIXTURE = 'shared-shape-1'


def digest(path):
    assert path.is_file() and not path.is_symlink(), path
    return sha256(path.read_bytes()).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2), encoding='utf8')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def build(c):
    c.file(new=True, force=True, executeScriptNodes=False)
    c.currentUnit(linear='cm')
    c.upAxis(axis='y')
    c.playbackOptions(minTime=1, maxTime=1)
    c.polyCube(name='Body', width=4, height=2, depth=6, constructionHistory=False)
    c.duplicate('|Body', name='Independent')
    c.instance('|Body', name='Linked')
    for i, (parent, child) in enumerate((('Left', 'Body'), ('Right', 'Linked'), ('Copy', 'Independent'))):
        c.createNode('transform', name=parent)
        c.parent('|' + child, '|' + parent, relative=True)
        c.rename('|' + parent + '|' + child, 'Part', ignoreShape=True)
        c.setAttr('|' + parent + '.translateX', 10 * i)
    c.select(clear=True)


def snapshot(c, om):
    """Read DAG paths and UUIDs directly. The same shape must appear under two distinct transforms."""
    paths = set(c.ls(dag=True, type='transform', long=True, allPaths=True))
    for camera in c.ls(type='camera', long=True) or []:
        assert c.camera(camera, query=True, startupCamera=True)
        paths.difference_update(c.listRelatives(camera, parent=True, fullPath=True))
    result = {}
    for path in sorted(paths):
        dag = om.MSelectionList().add(path).getDagPath(0)
        assert dag.fullPathName() == path and not dag.isInstanced()
        fn = om.MFnDagNode(dag)
        row = result[path] = dict(uuid=fn.uuid().asString(), parent=path.rpartition('|')[0],
                                  matrix=[round(v, 6) for v in dag.inclusiveMatrix()])
        if not row['parent']:
            continue
        assert fn.childCount() == 1
        child = path + '|' + om.MFnDagNode(fn.child(0)).name()
        dag = om.MSelectionList().add(child).getDagPath(0)
        mesh = om.MFnMesh(dag)
        counts, indices = mesh.getVertices()
        row.update(shape=mesh.uuid().asString(), shapePath=dag.fullPathName(), shared=dag.isInstanced(),
                   vertices=[[round(x, 5) for x in (v.x, v.y, v.z)] for v in mesh.getPoints(om.MSpace.kObject)],
                   counts=list(counts), indices=list(indices))
    return result


def check_seed(data):
    assert set(data) == {'|Left', '|Right', '|Copy', LEFT, RIGHT, COPY}
    assert len({r['uuid'] for r in data.values()}) == len(data)
    a, b, d = (data[path] for path in (LEFT, RIGHT, COPY))
    assert a['shared'] and b['shared'] and not d['shared']
    assert a['shape'] == b['shape'] != d['shape'] and a['shapePath'] != b['shapePath']
    assert len(a['vertices']) == 8 and a['vertices'] == b['vertices'] == d['vertices']
    assert len({tuple(r['matrix']) for r in (a, b, d)}) == 3


def native(root, stage, mode):
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        from maya import cmds as c
        import maya.api.OpenMaya as om
        assert c.about(batch=True) and c.about(apiVersion=True) == API
        assert Path(c.internalVar(userAppDir=True)).resolve() == root / stage / 'MAYA_APP_DIR'
        plugins = {p: c.pluginInfo(p, query=True, autoload=True) for p in c.pluginInfo(query=True, listPlugins=True) or []}
        dump(root / stage / 'environment.json', dict(api=API, plugins=plugins))
        assert not any(plugins.values())
        if stage == 'seed':
            build(c)
            before = snapshot(c, om)
            check_seed(before)
            dump(root / 'original.json', before)
            for ext, kind in FORMATS.items():
                source = root / ('seed.' + ext)
                assert not source.exists()
                c.file(rename=source.as_posix())
                c.file(save=True, type=kind, force=True)
            return

        before = read(root / 'original.json')
        check_seed(before)
        for ext, kind in FORMATS.items():
            cases = ('rename',) if mode == 'patch' else ('seed', 'copy', 'rename')
            for case in cases:
                path = root / (case + '.' + ext)
                c.file(path.as_posix(), open=True, type=kind, force=True, prompt=False,
                       executeScriptNodes=False, loadReferenceDepth='none')
                actual = snapshot(c, om)
                dump(root / stage / (path.name + '.json'), actual)
                expected = deepcopy(before)
                if case == 'rename':
                    row = expected[RENAMED] = expected.pop(RIGHT)
                    row['shapePath'] = RENAMED + '|' + row['shapePath'].rsplit('|', 1)[-1]
                elif case == 'copy':
                    expected[COPY]['vertices'][0][0] += .25
                assert actual == expected, path
    finally:
        maya.standalone.uninitialize()


def transferred(data, before):
    ids = {path: row['uuid'] + ':' + path for path, row in before.items()}
    nodes = {row['id']: row for row in data['nodes']}
    assert len(nodes) == len(data['nodes']) == len(ids) and set(nodes) == set(ids.values())
    result = {}
    for path, uid in ids.items():
        row = result[path] = nodes[uid]
        assert row['parent'] == ids.get(before[path]['parent']) and row['name'] == path.rsplit('|', 1)[1]
        if 'shape' in before[path]:
            assert row['type'] == 'MESH'
            points = [[round(x * 100, 5), round(z * 100, 5), round(-y * 100, 5)]
                      for x, y, z in row['mesh']['vertices']]
            assert points == before[path]['vertices']
        else:
            assert row['type'] == 'EMPTY'
    return result


def exchange(root, folder, mode):
    sys.path.insert(0, str(folder.parent))
    direct = importlib.import_module(folder.name + '.direct')
    assert Path(direct.__file__).resolve() == folder / 'direct.py'
    before = read(root / 'original.json')
    check_seed(before)
    reports = {}
    for ext in FORMATS:
        source = root / ('seed.' + ext)
        checksum = digest(source)
        report = reports[ext] = dict(source=checksum)
        cache = root / ('read-' + ext + '.json')
        legacy = read(root / 'result.json')['legacyExpanded']
        if mode == 'patch':
            data = read(cache)
        else:
            path, measured, data = direct.read(source)
            assert path == source and measured == checksum
            dump(root / ('fresh-' + ext + '.json') if mode == 'warning' else cache, data)
            warnings = data.get('warnings', [])
            english = any('Instances expanded' in w for w in warnings)
            chinese = any('实例已展开' in w for w in warnings)
            report.update(warnings=warnings, expanded=english and chinese,
                          warningOK=(english and chinese) if legacy else not (english or chinese))
            dump(root / 'exchange/results.json', reports)
            if mode == 'warning':
                previous = read(cache)
                assert dict(previous, warnings=[], meshInstances=[]) == dict(data, warnings=[], meshInstances=[])
                retained = {w for w in previous.get('warnings', ()) if
                            'Instances expanded' not in w and '实例已展开' not in w}
                assert retained <= set(warnings)
        rows = transferred(data, before)
        if mode != 'patch':
            wanted = sorted([rows[LEFT]['id'], rows[RIGHT]['id']])
            groups = data.get('meshInstances', [])
            linked = len(groups) == 1 and sorted(groups[0]) == wanted and rows[LEFT]['mesh'] == rows[RIGHT]['mesh']
            report.update(meshInstances=groups, linked=linked,
                          partitionOK='meshInstances' not in data if legacy else linked)
            dump(root / 'exchange/results.json', reports)
        cases = {'full': ('shared', 'copy', 'rename'), 'patch': ('rename',), 'warning': ()}
        for case in cases[mode]:
            node = deepcopy(rows[COPY if case == 'copy' else RIGHT])
            if case == 'rename':
                node.update(changes=['name'], name='Reviewed')
            else:
                node['changes'] = ['vertices']
                node['mesh']['vertices'][0][0] += .0025
            payload = {k: data[k] for k in ('version', 'start', 'end', 'fps', 'materials')}
            payload['nodes'] = [node]
            dest = root / (case + '.' + ext)
            assert not os.path.lexists(dest)
            dump(root / 'exchange' / (dest.name + '.request.json'), payload)
            try:
                info = direct.write(dest, payload, source=source, sha=checksum)
            except RuntimeError as exc:
                report[case] = dict(error=str(exc))
                dump(root / 'exchange/results.json', reports)
                assert case == 'shared' and ('Instanced' in str(exc) or '实例' in str(exc)), str(exc)
                assert not os.path.lexists(dest)
            else:
                report[case] = dict(report=info, sha=digest(dest))
                dump(root / 'exchange/results.json', reports)
                assert case != 'shared' and not info.get('copied') and digest(dest) != checksum, dest
            finally:
                assert digest(source) == checksum
    dump(root / 'exchange/results.json', reports)


def launch(args):
    sys.path.insert(0, str(SCRIPT.parent))
    from axismeld_exchange_roundtrip import environment
    from axismeld_monitor_runner import run_private

    binary, folder = args.mayapy.resolve(strict=True), args.exchange.resolve(strict=True)
    assert sys.platform == 'win32' and binary.name.lower() == 'mayapy.exe'
    assert folder.name == 'exchange' and folder.is_dir()
    mode = 'warning' if args.warning_only else 'patch' if args.patch_only else 'full'
    baseline = args.warning_only or args.patch_only
    root = args.output.resolve()
    assert not args.output.is_symlink() and not any(root.is_relative_to(p) for p in (binary.parent, folder, SCRIPT.parent))
    files = ('__init__.py', 'direct.py', 'direct_worker.py', 'mesh_patches.py', 'native_references.py',
             'maya_direct.py', 'maya_worker.py', 'maya_quick_sets.py')
    result = dict(fixture=FIXTURE, api=API, mode=mode, passed=False, existingPassed=None, warningPassed=None,
                  script=digest(SCRIPT), mayapy=digest(binary), modules={k: digest(folder / k) for k in files},
                  stages={}, hashes={})
    result.update(legacyExpanded=args.legacy_expanded, partitionPassed=None)
    inputs = ['original.json', 'seed.ma', 'seed.mb']
    caches = ['read-ma.json', 'read-mb.json']
    hashes = result['hashes']
    if baseline:
        baseline = baseline.resolve(strict=True)
        assert not root.is_relative_to(baseline)
        old = read(baseline / 'result.json')
        assert old['fixture'] == FIXTURE and old['mode'] == 'full' and old['api'] == API
        assert old['existingPassed'] is True and old['mayapy'] == result['mayapy']
        result['baseline'] = digest(baseline / 'result.json')
        for name in inputs + caches:
            assert digest(baseline / name) == old['hashes'][name]
    root.mkdir(parents=True)
    report = root / 'result.json'
    dump(report, result)
    if baseline:
        for name in inputs + caches:
            shutil.copyfile(baseline / name, root / name)
            hashes[name] = digest(root / name)
            assert hashes[name] == old['hashes'][name]
    stages = dict(full=('seed', 'exchange', 'audit'), warning=('exchange',), patch=('exchange', 'audit'))
    try:
        for stage in stages[mode]:
            work = root / stage
            work.mkdir()
            log = work / 'events.log'
            host = stage != 'exchange'
            env = environment(work, binary, host)
            command = [str(binary) if host else sys.executable, '-B', str(SCRIPT),
                       '--probe', stage, mode, str(folder)]
            print(mode, stage, log, flush=True)
            status = result['stages'][stage] = run_private(command, env, log, timeout=180 if host else 1560)
            dump(report, result)
            assert status['foreground'] == status['returncode'] == 0 and status['samples'] > 0, log
            text = log.read_bytes()
            assert b'MAYA_SHARED_STAGE_OK' in text and b'Traceback' not in text, log
            assert all(digest(root / name) == value for name, value in hashes.items())
            if stage == 'seed':
                hashes.update({name: digest(root / name) for name in inputs})
            if stage == 'exchange':
                result['cases'] = cases = read(work / 'results.json')
                assert set(cases) == set(FORMATS)
                if mode == 'full':
                    hashes.update({name: digest(root / name) for name in caches})
                if mode != 'patch':
                    result['warningPassed'] = all(row['warningOK'] for row in cases.values())
                    result['partitionPassed'] = all(row['partitionOK'] for row in cases.values())
                for ext, row in cases.items():
                    assert row['source'] == hashes['seed.' + ext]
                    for key in ('copy', 'rename'):
                        if key in row:
                            name = key + '.' + ext
                            hashes[name] = digest(root / name)
                            assert hashes[name] == row[key]['sha']
            dump(report, result)
        if mode == 'full':
            result['existingPassed'] = True
        if mode == 'patch':
            result['renamePassed'] = True
        result['passed'] = result['warningPassed'] is not False and result['partitionPassed'] is not False
    except Exception as exc:
        result.update(failedStage=stage, error=repr(exc))
        raise
    finally:
        result['changed'] = [name for name, value in hashes.items() if not (root / name).is_file()
                             or (root / name).is_symlink() or digest(root / name) != value]
        if baseline:
            assert all(digest(baseline / name) == old['hashes'][name] for name in inputs + caches)
        result['passed'] &= not result['changed']
        dump(report, result)
    print('MAYA_SHARED_COMPLETE', mode, result['passed'], report, flush=True)
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Requires assertions')
    if sys.argv[1:2] == ['--probe']:
        stage, mode, folder = sys.argv[2:]
        work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
        assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
        assert work.name == stage and stage in ('seed', 'audit', 'exchange')
        assert read(work.parent / 'result.json')['mode'] == mode
        os.chdir(work)
        if stage == 'exchange':
            exchange(work.parent, Path(folder), mode)
        else:
            native(work.parent, stage, mode)
        print('MAYA_SHARED_STAGE_OK', stage, flush=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        for arg in ('output', 'mayapy', 'exchange'):
            parser.add_argument('--' + arg, type=Path, required=True)
        parser.add_argument('--legacy-expanded', action='store_true', help='Require the legacy expansion warning')
        extra = parser.add_mutually_exclusive_group()
        extra.add_argument('--warning-only', type=Path, metavar='BASELINE', help='Read only, compare with cached transfer')
        extra.add_argument('--patch-only', type=Path, metavar='BASELINE', help='Only rename, save and reopen')
        launch(parser.parse_args())
