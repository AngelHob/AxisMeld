# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Quick-set name collisions only. Plain Python by default, optional isolated mayapy checks."""

import argparse
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).resolve()
LABELS = ('Cube', 'CubeShape', 'persp', 'time1', 'initialShadingGroup', 'AxisObject',
          'defaultLightSet', '零件 选择', 'ns:Parts', 'Original')


def new_group(name, uid):
    return dict(id='', name=name, members=[dict(id=uid, domain='OBJECT', items=[])])


def collision(fn):
    try:
        fn()
    except quick.Unsupported as exc:
        assert str(exc) == 'NAME_CONFLICT', exc
    else:
        raise AssertionError('Expected a protected name conflict')


def plain():
    # Stub native commands and membership only. Run real catalog, write plan,
    # alias decoding, source checks and verification against the node table.
    occupied = set(LABELS[:7]) | {quick._native('零件 选择')}
    nodes = {'User': 'ordinary', 'defaultLightSet': 'builtin', 'ns:Old': 'existing'}
    attrs = {}
    log = []
    c = Mock()

    def ls(*args, **kwargs):
        if kwargs.get('uuid'):
            return [nodes[args[0]]]
        if kwargs.get('defaultNodes'):
            return ['defaultLightSet']
        assert kwargs['exactType'] == 'objectSet'
        return list(nodes)

    def sets(*args, **kwargs):
        if kwargs.get('query'):
            return 'gObjectSet' if args[0] == 'User' else 'gCharacterSet'
        log.append((args, kwargs))
        if 'addElement' in kwargs:
            assert kwargs['addElement'] != 'User' and args[0] == ['|Cube']
        else:
            name = kwargs['name']
            assert name not in nodes and name not in occupied
            nodes[name] = 'id-' + name
            return name

    def rename(node, dest):
        assert node != 'User' and dest not in nodes and dest not in occupied
        nodes[dest] = nodes.pop(node)
        return dest

    c.ls.side_effect = ls
    c.sets.side_effect = sets
    c.rename.side_effect = rename
    c.objExists.side_effect = lambda name: name in nodes or name in occupied
    c.attributeQuery.side_effect = lambda attr, node, exists: node + '.' + attr in attrs
    def get_attr(plug, **flags):
        if flags.get('type'):
            return 'string'
        if flags.get('lock'):
            return False
        return attrs[plug]

    c.getAttr.side_effect = get_attr
    c.setAttr.side_effect = lambda plug, text, **kw: attrs.__setitem__(plug, text)
    c.deleteAttr.side_effect = attrs.pop
    c.referenceQuery.return_value = False
    c.lockNode.return_value = [False]
    c.listConnections.return_value = []
    scene = SimpleNamespace(c=c, om=None, warnings=set(), _editable=Mock())
    mapping = {'source': ('|Cube', 'MESH', '|Cube|CubeShape')}
    members = new_group('', 'source')['members']

    def read():
        payload = {}
        quick.read(scene, {}, payload)
        assert not payload['quickSetWarnings']
        return {g['name']: g for g in payload['quickSets']}

    def apply(groups, *, rename_to=None, create=False):
        changes = [] if not rename_to else [dict(name=rename_to, changes=['name'])]
        data = dict(quickSetsVersion=1, quickSets=groups, nodes=changes)
        return quick.write(scene, mapping, data, patch=not create)

    with patch.object(quick._Graph, 'members', return_value=members), \
            patch.object(quick._Graph, 'resolve', return_value=['|Cube']), \
            patch.object(quick._Graph, 'snapshot', side_effect=lambda name, rows: (name, rows)):
        apply([new_group(name, 'source') for name in LABELS], create=True)
        groups = read()
        assert set(groups) == set(LABELS) | {'ns:Old'}
        assert quick._native('零件 选择') not in nodes
        assert all(name not in nodes for name in LABELS if name not in ('Original', 'defaultLightSet'))
        initial = groups['Original']
        occupied.add('ExistingMesh')
        apply([dict(initial, name='ExistingMesh')])
        assert read()['ExistingMesh']['id'] == initial['id']
        apply([dict(read()['ExistingMesh'], name='Future')], rename_to='Future')
        assert 'Future' not in nodes and read()['Future']['id'] == initial['id']
        apply([dict(read()['Future'], name='Free')])
        assert nodes['Free'] == initial['id']
        before = nodes.copy(), attrs.copy(), len(log)
        for data in (dict(read()['Free'], name='User'), new_group('User', 'source'),
                     new_group('Cube', 'source'), dict(read()['ns:Old'], name='Elsewhere')):
            collision(lambda: apply([new_group('First', 'source'), data]))
        assert (nodes, attrs, len(log)) == before
        assert nodes['User'] == 'ordinary'
        alias = next(name for name in nodes if nodes[name] == groups['Cube']['id'])
        attrs[alias + '.' + quick._ATTR] = json.dumps('Foreign')
        collision(lambda: quick._display(c, alias))
        occupied.update(quick._aliases('time1'))
        collision(lambda: quick._destination(c, 'time1', set(), set(), set()))
    print('QUICK_NAMES_PLAIN_OK')


def native(c, om, folder, ext):
    import maya_direct as direct
    import maya_worker as worker

    c.file(new=True, force=True, executeScriptNodes=False)
    identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    mesh = dict(vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0]], faces=[[0, 1, 2]])
    items = [dict(id='obj', name='Cube', type='MESH', parent=None, mesh=mesh, matrix=identity),
             dict(id='other', name='ns:Cube', type='EMPTY', parent=None, matrix=identity)]
    groups = [new_group(name, 'obj') for name in LABELS]
    groups[1]['members'] = [dict(id='obj', domain=d, items=v) for d, v in
                            [('EDGE', [[0, 1]]), ('FACE', [0]), ('POINT', [2])]]
    scene = direct._Scene(c, om, folder)
    scene.create(dict(fps=24, start=1, end=2, nodes=items, quickSetsVersion=1, quickSets=groups))
    # A legacy transform alias can be consumed by an artist's node. Preserve
    # the original plug verbatim, even after two consecutive object renames.
    alias_attr = '.axismeldOriginalName'
    legacy_uid, = c.ls('|AxisObject', uuid=True)
    sink = c.createNode('network', name='NameSink')
    c.addAttr(sink, longName='assetName', dataType='string')
    c.connectAttr('|AxisObject' + alias_attr, sink + '.assetName')
    c.setAttr('|AxisObject' + alias_attr, lock=True)
    user = c.sets(empty=True, name='User', text='gObjectSet')
    c.sets('|Cube.vtx[0]', addElement=user)

    def snapshot():
        return c.ls('User', uuid=True), c.sets('User', query=True, text=True), c.sets('User', query=True)

    def save_read(name):
        path = folder / (name + '.' + ext)
        assert not path.exists()
        worker._write(c, None, path)
        worker._read(c, None, path)
        paths, nodes = scene._objects()
        scene.verify_renames()
        alias_path, = c.ls(legacy_uid, long=True)
        assert c.getAttr(alias_path + alias_attr, lock=True)
        assert c.getAttr(sink + '.assetName') == c.getAttr(alias_path + alias_attr) == 'ns:Cube'
        assert c.isConnected(alias_path + alias_attr, sink + '.assetName')
        expected = {'created': 'ns:Cube', 'patched': 'Future', 'renamed': 'BodyFinal'}[name]
        assert direct._name(c, alias_path) == expected
        quick.verify(scene, nodes, scene.quick_checks)
        payload = {}
        quick.read(scene, nodes, payload)
        (folder / (name + '.json')).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding='utf8')
        assert not payload['quickSetWarnings']
        return paths, {g['name']: g for g in payload['quickSets']}

    original_user = snapshot()
    paths, by_name = save_read('created')
    assert set(by_name) == set(LABELS) and '|Cube' in paths and '|AxisObject' in paths
    assert {r['domain'] for r in by_name['CubeShape']['members']} == {'POINT', 'EDGE', 'FACE'}
    assert snapshot() == original_user
    original = by_name['Original']
    for group in (dict(original, name='User'), new_group('User', paths['|Cube']), dict(original, name='Cube')):
        collision(lambda: scene.patch(dict(nodes=[], quickSetsVersion=1, quickSets=[group])))
        assert snapshot() == original_user

    # Future is still free at the point where Maya groups are created.
    scene.patch(dict(nodes=[dict(id=paths['|AxisObject'], type='EMPTY', changes=['name'], name='Future')],
                     quickSetsVersion=1, quickSets=[dict(original, name='Future')]))
    paths, changed = save_read('patched')
    assert '|Future' in paths and changed['Future']['id'] == original['id']
    assert set(changed) == (set(LABELS) - {'Original'}) | {'Future'}
    assert all(changed[n] == group for n, group in by_name.items() if n != 'Original')
    assert snapshot() == original_user
    scene.patch(dict(nodes=[dict(id=paths['|Future'], type='EMPTY', changes=['name'], name='BodyFinal')],
                     quickSetsVersion=1, quickSets=[dict(changed['Future'], name='Free')]))
    _, final = save_read('renamed')
    assert final['Free']['id'] == original['id'] and c.objExists('Free')
    assert snapshot() == original_user


def probe(stage):
    profile = Path(os.environ['MAYA_APP_DIR']).resolve(strict=True).parent
    assert stage in ('ma', 'mb') and stage == profile.name
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    os.chdir(profile)
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as c
        import maya.api.OpenMaya as om
        assert c.about(batch=True) and c.about(apiVersion=True) == 20260200
        assert Path(c.internalVar(userAppDir=True)).resolve() == profile / 'MAYA_APP_DIR'
        assert not any(c.pluginInfo(p, query=True, autoload=True)
                       for p in c.pluginInfo(query=True, listPlugins=True) or [])
        native(c, om, profile, stage)
        print('QUICK_NAMES_NATIVE_OK', stage, flush=True)
    finally:
        maya.standalone.uninitialize()


def launch(args):
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    binary = args.mayapy.resolve(strict=True)
    root = args.output.resolve()
    assert sys.platform == 'win32' and binary.name.lower() == 'mayapy.exe'
    assert not root.is_relative_to(binary.parent) and not args.output.is_symlink()
    root.mkdir(parents=True, exist_ok=False)
    result = dict(passed=False, module=quick.__file__, stages={})
    for stage in ('ma', 'mb'):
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
        cmd = [str(binary), '-B', str(SCRIPT), '--probe', stage, '--exchange', str(args.exchange.resolve())]
        status = run_private(cmd, env, log, timeout=150)
        result['stages'][stage] = status
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
        assert b'QUICK_NAMES_NATIVE_OK' in log.read_bytes() and b'Traceback' not in log.read_bytes(), log
    result['passed'] = True
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exchange', type=Path, default=SCRIPT.parents[2] / 'scripts/modules/axismeld/exchange')
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--mayapy', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--probe', choices=('ma', 'mb'), help=argparse.SUPPRESS)
    args = parser.parse_args()
    sys.path.insert(0, str(args.exchange.resolve(strict=True)))
    import maya_quick_sets as quick
    if args.probe:
        probe(args.probe)
    elif args.mayapy and args.output:
        launch(args)
    elif args.mayapy or args.output:
        parser.error('Native verification requires --mayapy and --output')
    else:
        plain()
