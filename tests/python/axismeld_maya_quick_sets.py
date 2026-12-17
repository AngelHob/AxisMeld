# SPDX-License-Identifier: GPL-2.0-or-later
"""Private mayapy probe for native quick sets. Never opens an existing project."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf8')


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def probe(stage, exchange):
    profile = Path(os.environ['MAYA_APP_DIR']).resolve(strict=True).parent
    assert stage in ('seed', 'ma', 'mb') and stage == profile.name
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    os.chdir(profile)
    root = profile.parent
    sys.path.insert(0, str(exchange))
    import maya_direct as direct
    import maya_worker as worker
    import maya_quick_sets as quick
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as c
        import maya.api.OpenMaya as om
        assert c.about(batch=True) and c.about(apiVersion=True) == 20260200
        assert Path(c.internalVar(userAppDir=True)).resolve() == profile / 'MAYA_APP_DIR'
        plugins = {p: c.pluginInfo(p, query=True, autoload=True)
                   for p in c.pluginInfo(query=True, listPlugins=True) or []}
        dump(profile / 'environment.json', dict(plugins=plugins, module=quick.__file__))
        assert not any(plugins.values())
        if stage == 'seed':
            c.file(new=True, force=True, executeScriptNodes=False)
            for box in ('BoxA', 'BoxB'):
                c.polyCube(name=box, constructionHistory=False)
            for name, members, marker in (
                ('Parts', ['BoxA.vtx[3]', 'BoxA.e[2]', 'BoxB.f[1]'], 'gCharacterSet'),
                ('Whole', ['BoxA', 'BoxB'], 'gCharacterSet'),
                ('User', ['BoxA.vtx[1]'], 'gObjectSet'),
                ('Plain', ['BoxB'], ''),
                ('Unsupported', ['BoxA.vtx[2]', 'BoxB.map[0]'], 'gCharacterSet'),
                ('Mixed', ['BoxA', 'BoxB.f[1]'], 'gCharacterSet'),
            ):
                node = c.sets(name=name, empty=True, text=marker)
                c.sets(members, addElement=node)
            c.sets(name='Special', empty=True, renderable=True, noSurfaceShader=True, text='gCharacterSet')
            dump(profile / 'catalog.json', {n: dict(type=c.nodeType(n), text=c.sets(n, query=True, text=True),
                                                    items=c.sets(n, query=True))
                                             for n in ('Parts', 'Whole', 'User', 'Plain', 'Unsupported',
                                                       'Mixed', 'Special')})
            for ext in ('ma', 'mb'):
                worker._write(c, None, root / ('seed.' + ext))
        else:
            worker._read(c, None, root / ('seed.' + stage))
            scene = direct._Scene(c, om, profile)
            paths, nodes = scene._objects()
            payload = {}
            quick.read(scene, nodes, payload)
            dump(profile / 'read.json', payload)
            groups = {g['name']: g for g in payload['quickSets']}
            assert set(groups) == {'Parts', 'Whole'}, groups
            assert {w['name'] for w in payload['quickSetWarnings']} == {'Mixed', 'Unsupported'}
            a, b = paths['|BoxA'], paths['|BoxB']
            assert {r['id'] for r in groups['Whole']['members']} == {a, b}
            rows = {(r['id'], r['domain']): r['items'] for r in groups['Parts']['members']}
            assert set(rows) == {(a, 'POINT'), (a, 'EDGE'), (b, 'FACE')}
            assert rows[a, 'POINT'] == [3] and rows[b, 'FACE'] == [1]
            proofs = {}
            for uid in (a, b):
                fn = om.MFnMesh(scene._dag(nodes[uid][2]))
                proofs[uid] = dict(total=fn.numVertices,
                                   faces=[list(fn.getPolygonVertices(i)) for i in range(fn.numPolygons)])
                if uid == a:
                    assert rows[a, 'EDGE'] == [sorted(fn.getEdgeVertices(2))]

            def untouched():
                return {name: [c.nodeType(name), c.ls(name, uuid=True), c.sets(name, query=True, text=True),
                               sorted(c.sets(name, query=True) or ())]
                        for name in ('Whole', 'User', 'Plain', 'Unsupported', 'Mixed', 'Special',
                                     'initialShadingGroup')}

            before = untouched()
            edited = dict(groups['Parts'], name='零件 测试', members=[
                dict(id=a, domain='POINT', items=[0, 2]), dict(id=b, domain='FACE', items=[0, 4]),
                dict(id=a, domain='EDGE', items=rows[a, 'EDGE'])])
            extra = dict(id='', name='PickOne', members=[dict(id=b, domain='OBJECT', items=[])])
            patch = dict(quickSetsVersion=1, quickSets=[edited, extra], quickSetMeshes=proofs)
            for invalid in (dict(edited, sourceHash='stale'), dict(edited, sourceName='Whole'),
                            dict(edited, name='User'), dict(edited, id=groups['Whole']['id'])):
                try:
                    quick.write(scene, nodes, dict(patch, quickSets=[extra, invalid]), patch=True)
                except quick.Unsupported:
                    assert not c.objExists('PickOne') and untouched() == before
                else:
                    raise AssertionError(invalid)
            checks = quick.write(scene, nodes, patch, patch=True)
            assert untouched() == before
            c.rename('|BoxB', 'Moved')
            result = profile / ('candidate.' + stage)
            worker._write(c, None, result)
            worker._read(c, None, result)
            _, nodes = scene._objects()
            quick.verify(scene, nodes, checks)
            again = {}
            quick.read(scene, nodes, again)
            dump(profile / 'verified.json', again)
            assert {g['name'] for g in again['quickSets']} == {'Whole', '零件 测试', 'PickOne'}
            c.rename('|Moved', 'BoxB')
            assert untouched() == before, (untouched(), before)
            # CREATE on an independent new mesh, with a synthetic transfer id.
            c.file(new=True, force=True, executeScriptNodes=False)
            c.polyCube(name='Fresh', constructionHistory=False)
            _, fresh = scene._objects()
            create = dict(quickSetsVersion=1, quickSets=[dict(id='', name='FreshSet', members=[
                dict(id='external', domain='FACE', items=[0])])],
                nodes=[dict(id='external', type='MESH', mesh=dict(vertices=[None]*8, faces=proofs[a]['faces']))])
            checks = quick.write(scene, {'external': next(iter(fresh.values()))}, create, patch=False)
            path = profile / ('create.' + stage)
            worker._write(c, None, path)
            worker._read(c, None, path)
            quick.verify(scene, scene._objects()[1], checks)
        print('MAYA_QUICK_PASS', stage, flush=True)
    finally:
        maya.standalone.uninitialize()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('mayapy', 'exchange', 'tests', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    binary = args.mayapy.resolve(strict=True)
    exchange = args.exchange.resolve(strict=True)
    sys.path.insert(0, str(args.tests.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    root = args.output.resolve()
    assert sys.platform == 'win32' and binary.name.lower() == 'mayapy.exe'
    assert not root.is_relative_to(binary.parent)
    root.mkdir(parents=True, exist_ok=False)
    script = Path(__file__).resolve()
    result = dict(passed=False, script=digest(script), stages={}, files={})
    for stage in ('seed', 'ma', 'mb'):
        profile = root / stage
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('MAYA_', 'PYTHON', 'AXISMELD_'))}
        for name in ('MAYA_APP_DIR', 'MAYA_PROJECT', 'MAYA_SCRIPT_PATH', 'MAYA_MODULE_PATH',
                     'MAYA_PLUG_IN_PATH', 'TEMP'):
            folder = profile / name
            folder.mkdir(parents=True)
            env[name] = str(folder)
        prefs = profile / 'MAYA_APP_DIR/2026/prefs'
        prefs.mkdir(parents=True)
        (prefs / 'pluginPrefs.mel').write_text('// no plug-ins', encoding='ascii')
        (profile / 'MAYA_SCRIPT_PATH/userSetup.mel').write_text('// empty startup', encoding='ascii')
        env.update(TMP=env['TEMP'], TMPDIR=env['TEMP'], MAYA_SKIP_USERSETUP_PY='1',
                   MAYA_NO_INITIAL_AUTOLOAD_MT='1', MAYA_DISABLE_CIP='1', MAYA_DISABLE_ADP='1',
                   MAYA_NO_HOME='1', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                   PYTHONUTF8='1', PYTHONIOENCODING='utf-8', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
        log = profile / 'events.log'
        status = run_private([str(binary), '-B', str(script), '--probe', stage, str(exchange)], env, log, timeout=150)
        result['stages'][stage] = status
        dump(root / 'result.json', result)
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
        assert b'MAYA_QUICK_PASS' in log.read_bytes() and b'Traceback' not in log.read_bytes(), log
        if stage == 'seed':
            result['files'] = {f'seed.{ext}': digest(root / f'seed.{ext}') for ext in ('ma', 'mb')}
        assert all(digest(root / path) == value for path, value in result['files'].items())
    result['passed'] = True
    dump(root / 'result.json', result)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--probe']:
        probe(sys.argv[2], Path(sys.argv[3]))
    else:
        launch()
