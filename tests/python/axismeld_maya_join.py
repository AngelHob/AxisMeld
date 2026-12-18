# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe Maya polyUnite and persisted set membership. Does not invoke the UI Combine wrapper."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys

SCRIPT = Path(__file__).resolve()
CASES = {'direct': False, 'history': True}
ROLES = {'Quick': 'gCharacterSet', 'View': 'bookmarkModelView'}


def groups():
    for prefix, role in ROLES.items():
        for owners in ('A', 'B', 'AB', 'BC', 'ABC'):
            yield prefix + 'Whole' + owners, role, ['|' + x for x in owners]
        domains = ('f', 'e', 'vtx') if prefix == 'Quick' else ('f',)
        for domain in domains:
            for owners in ('B', 'AB', 'BC'):
                yield prefix + domain + owners, role, [
                    f'|{x}.{domain}[{"ABC".index(x)}]' for x in owners]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8')


def read(path):
    return json.loads(path.read_text('utf8'))


def snapshot(c, originals):
    assert not c.file(query=True, reference=True)

    def uid(node):
        value, = c.ls(node, uuid=True)
        return value

    def points(items):
        return sorted([list(c.pointPosition(v, world=True)) for v in items])

    def describe(item):
        path, _, domain = item.partition('.')
        result = dict(path=item, uuid=uid(path))
        try:
            if domain:
                verts = c.polyListComponentConversion(item, toVertex=True) or []
                vertices = c.ls(verts, flatten=True, long=True) if verts else []
            else:
                vertices = c.ls(path + '.vtx[*]', flatten=True, long=True)
            result['points'] = points(vertices or [])
        except (RuntimeError, ValueError) as exc:
            result['unresolved'] = str(exc)
        return result

    # With history, polyUnite may move an input to an intermediate shape.
    # The command-layer vertex expansion can reduce it to a transform name
    # that pointPosition cannot resolve. Read this exact shape's DAG path.
    import maya.api.OpenMaya as om
    meshes = {}
    for shape in c.ls(type='mesh', dag=True, allPaths=True, long=True) or []:
        owner = shape.rsplit('|', 1)[0]
        nodes = om.MSelectionList()
        nodes.add(shape)
        mesh = om.MFnMesh(nodes.getDagPath(0))
        meshes[shape] = dict(uuid=uid(shape), parent=owner, owner=uid(owner),
                             intermediate=c.getAttr(shape + '.intermediateObject'),
                             visible=c.getAttr(shape + '.visibility'),
                             parent_visible=c.getAttr(owner + '.visibility'),
                             faces=mesh.numPolygons,
                             points=sorted([p.x, p.y, p.z] for p in mesh.getPoints(om.MSpace.kWorld)),
                             history=c.listHistory(shape, pruneDagObjects=True) or [])
    catalogs = {}
    for node in c.ls(exactType='objectSet', long=True) or []:
        role = c.sets(node, query=True, text=True)
        token = uid(node)
        if role not in ROLES.values() and token not in originals.values():
            continue
        raw = c.sets(node, query=True) or []
        flat = sorted(c.ls(raw, flatten=True, long=True) or []) if raw else []
        assert token not in catalogs
        catalogs[token] = dict(node=node, role=role, raw=sorted(raw), members=flat,
                               details=[describe(v) for v in flat])
    unites = {}
    for node in c.ls(type='polyUnite') or []:
        plugs = c.listConnections(node, source=True, destination=False, plugs=True, connections=True) or []
        assert len(plugs) % 2 == 0
        unites[node] = dict(uuid=uid(node), inputs=sorted(zip(plugs[::2], plugs[1::2])))
    return dict(meshes=meshes, catalogs=catalogs, unites=unites)


def create(c):
    c.file(new=True, force=True, executeScriptNodes=False)
    c.currentUnit(linear='cm')
    for name, offset in zip('ABC', (-6, 6, 18)):
        c.polyCube(name=name, width=2, height=2, depth=2, constructionHistory=False)
        c.setAttr('|' + name + '.translateX', offset)
    originals = {}
    for name, role, members in groups():
        assert c.sets(name=name, empty=True, text=role) == name
        c.sets(members, addElement=name)
        originals[name], = c.ls(name, uuid=True)
    c.select(clear=True)
    return originals


def validate_seed(state, originals):
    assert len(state['meshes']) == 3 and not state['unites']
    assert len(originals) == len(set(originals.values())) == len(list(groups()))
    for name, role, expected in groups():
        row = state['catalogs'][originals[name]]
        assert row['node'] == name and row['role'] == role and row['members'] == sorted(expected), row
        assert all(item.get('points') for item in row['details']), row


def save(c, path):
    assert not os.path.lexists(path) and not c.file(query=True, reference=True)
    c.file(rename=path.as_posix())
    c.file(save=True, type='mayaAscii')
    return digest(path)


def load(c, path, checksum):
    assert path.is_file() and not path.is_symlink() and digest(path) == checksum
    c.file(new=True, force=True, executeScriptNodes=False)
    c.file(path.as_posix(), open=True, force=True, type='mayaAscii', prompt=False,
           executeScriptNodes=False, loadReferenceDepth='none')
    assert not c.file(query=True, reference=True)


def probe(stage):
    work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert work.name == stage and SCRIPT.parent == work and stage in ('seed', 'reopen')
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_') and __debug__
    os.chdir(work)
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as c
        assert c.about(batch=True) and c.about(apiVersion=True) == 20260200
        assert Path(c.internalVar(userAppDir=True)).resolve() == work / 'MAYA_APP_DIR'
        assert not any(c.pluginInfo(p, query=True, autoload=True)
                       for p in c.pluginInfo(query=True, listPlugins=True) or [])
        root = work.parent
        path = work / 'observations.json'
        result = dict(api=c.about(apiVersion=True), cases={})
        if stage == 'seed':
            originals = result['originals'] = create(c)
            result['initial'] = snapshot(c, originals)
            validate_seed(result['initial'], originals)
            hashes = result['files'] = {'source': save(c, root / 'source.ma')}
        else:
            prior = read(root / 'seed/observations.json')
            originals, hashes = prior['originals'], prior['files']
        write(path, result)
        for key, history in CASES.items():
            target = root / (key + '.ma')
            row = result['cases'][key] = {}
            if stage == 'seed':
                load(c, root / 'source.ma', hashes['source'])
                row['before'] = snapshot(c, originals)
                validate_seed(row['before'], originals)
                write(path, result)
                c.select(['|A', '|B'], replace=True)
                row['command'] = c.polyUnite('|A', '|B', name='Joined', constructionHistory=history)
                row['output'], = c.ls(row['command'][0], uuid=True)
                row['after'] = snapshot(c, originals)
                write(path, result)
                hashes[key] = save(c, target)
            else:
                load(c, target, hashes[key])
                row['after'] = snapshot(c, originals)
            write(path, result)
            output = row['output'] if stage == 'seed' else prior['cases'][key]['output']
            assert any(m['owner'] == output and m['faces'] == 12 for m in row['after']['meshes'].values())
            assert digest(target) == hashes[key]
    finally:
        maya.standalone.uninitialize()
    print('MAYA_JOIN_OBSERVED', stage, flush=True)


def summarize(originals, state):
    names = {token: name for name, token in originals.items()}
    rows = {name: None for name in originals}
    for token, group in state['catalogs'].items():
        rows[names.get(token, 'new:' + token)] = {k: group[k] for k in ('node', 'role', 'members')}
    return rows


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mayapy', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_exchange_roundtrip import environment
    from axismeld_monitor_runner import run_private

    exe, root = args.mayapy.resolve(strict=True), args.output.resolve()
    assert sys.platform == 'win32' and __debug__ and exe.name.lower() == 'mayapy.exe'
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    result = dict(observed=False, command='cmds.polyUnite', interactive=False, stages={},
                  script=digest(SCRIPT), mayapy=digest(exe))
    try:
        for stage in ('seed', 'reopen'):
            work = root / stage
            work.mkdir()
            local = work / SCRIPT.name
            shutil.copyfile(SCRIPT, local)
            log = work / 'events.log'
            status = result['stages'][stage] = run_private(
                [str(exe), '-B', str(local), '--probe', stage], environment(work, exe, True), log, timeout=180)
            data = log.read_bytes()
            assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, status
            assert b'Traceback' not in data and f'MAYA_JOIN_OBSERVED {stage}'.encode() in data
            state = read(work / 'observations.json')
            if stage == 'seed':
                seed = state
                result.update(api=seed['api'], files=seed['files'], originals=seed['originals'])
            assert state['api'] == result['api'] and result['files'].keys() == {'source', *CASES}
            for key, checksum in result['files'].items():
                assert digest(root / (key + '.ma')) == checksum
        result['cases'] = {}
        for key in CASES:
            old = seed['cases'][key]['after']
            new = state['cases'][key]['after']
            before = summarize(seed['originals'], old)
            after = summarize(seed['originals'], new)
            delta = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
            result['cases'][key] = dict(command=seed['cases'][key]['command'], after=before, reopened=after,
                                        changed_on_reopen=delta, same_snapshot=old == new)
            print(key, 'changed on reopen', delta)
            for name, row in after.items():
                print(name, row['members'] if row else '<absent>')
        result['observed'] = True
    finally:
        write(root / 'result.json', result)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--probe']:
        probe(sys.argv[2])
    else:
        launch()
