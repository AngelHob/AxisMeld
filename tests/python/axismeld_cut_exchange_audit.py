# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent mayapy inspection of synthetic Knife exports and polySplit rename-only copies.

The exchange driver supplies a private desktop, Maya directories and --manifest.
No scene is saved here. The reference for CREATE is the reopened window log.
The reference for PATCH is the corresponding native Maya evidence and source.
"""
import argparse
from hashlib import sha256
import json
from math import dist
import os
from pathlib import Path
import re
import sys
import traceback


API = 20260200
OBJECT = '|TwoPlates'
ATTR = 'axismeldQuickSetName'
DOMAINS = {'vtx': 'POINT', 'e': 'EDGE', 'f': 'FACE'}
LABELS = {
    'Left corners': 'LeftCorners', 'Left side': 'LeftBoundary', 'Bottom': 'BottomEdge',
    'Left plate': 'LeftFace', 'Island POINT': 'RightPoint', 'Island EDGE': 'RightEdge',
    'Island FACE': 'RightFace',
}
EXTRA = {'Seam ends': 'SeamEnds', 'Seam': 'Seam', 'Panel A': 'PanelA', 'Panel B': 'PanelB'}


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def write(path, data):
    with path.open('x', encoding='utf8') as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def uuid(c, node):
    value, = c.ls(node, uuid=True)
    assert value
    return value


def members(entries, shape, elements):
    indices = {domain: [] for domain in DOMAINS.values()}
    for item in entries:
        owner, suffix = item.rsplit('.', 1)
        assert owner in (OBJECT, shape), item
        code, idx = re.fullmatch(r'(vtx|e|f)\[(\d+)\]', suffix).groups()
        domain, i = DOMAINS[code], int(idx)
        assert i < len(elements[domain]) and i not in indices[domain], item
        indices[domain].append(i)
    for ids in indices.values():
        ids.sort()
    assert sum(bool(ids) for ids in indices.values()) == 1
    return indices


def capture(c, om, path):
    c.file(new=True, force=True, executeScriptNodes=False)
    c.file(path.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False,
           loadReferenceDepth='none')
    assert not c.file(query=True, reference=True)
    assert Path(c.file(query=True, sceneName=True)).resolve() == path
    shape, = c.listRelatives(OBJECT, shapes=True, noIntermediate=True, fullPath=True, type='mesh')
    assert (c.ls(type='mesh', noIntermediate=True, long=True) or []) == [shape]
    sel = om.MSelectionList()
    sel.add(shape)
    fn = om.MFnMesh(sel.getDagPath(0))
    points = [[p.x, p.y, p.z] for p in fn.getPoints(om.MSpace.kWorld)]
    edges = [list(fn.getEdgeVertices(i)) for i in range(fn.numEdges)]
    faces = [list(fn.getPolygonVertices(i)) for i in range(fn.numPolygons)]
    mesh = dict(shape=shape, points=points, edges=edges, faces=faces)
    elements = dict(POINT=[[i] for i in range(len(points))], EDGE=edges, FACE=faces)
    nodes = sorted(set(c.listHistory(shape) or []))
    history = [[n, c.nodeType(n), uuid(c, n)] for n in nodes]
    # Keep connections between construction nodes, independent of the set name and DG order.
    links = []
    for n in nodes:
        plugs = c.listConnections(n, source=True, destination=False, connections=True, plugs=True) or []
        assert len(plugs) % 2 == 0
        links.extend([a, b] for a, b in zip(plugs[::2], plugs[1::2]) if b.partition('.')[0] in nodes)
    data = dict(mesh=mesh, history=history, links=sorted(links), objectUUID=uuid(c, OBJECT),
                shapeUUID=uuid(c, shape), unit=c.currentUnit(query=True, linear=True),
                up=c.upAxis(query=True, axis=True), sets={})
    defaults = set(c.ls(defaultNodes=True, long=True) or [])
    for node in sorted(c.ls(exactType='objectSet', long=True) or []):
        if node in defaults:
            continue
        marker = c.sets(node, query=True, text=True)
        if marker != 'gCharacterSet':
            continue
        alias = c.attributeQuery(ATTR, node=node, exists=True)
        raw_alias = c.getAttr(node + '.' + ATTR) if alias else None
        name = json.loads(raw_alias) if alias else node
        assert name not in data['sets'] and not c.attributeQuery('axismeldIsolateSetName', node=node, exists=True)
        raw = sorted(c.sets(node, query=True) or [])
        assert raw, node
        expanded = sorted(c.ls(raw, flatten=True, long=True) or [])
        c.select(node, replace=True)
        selected = sorted(c.ls(selection=True, flatten=True, long=True) or [])
        indices = members(selected, shape, elements)
        assert indices == members(expanded, shape, elements), node
        geometry = {d: [[points[i] for i in elements[d][j]] for j in ids] for d, ids in indices.items()}
        data['sets'][name] = dict(node=node, alias=raw_alias, uuid=uuid(c, node), marker=marker,
                                  raw=raw, selected=selected, indices=indices, geometry=geometry)
    c.select(clear=True)
    return data


def ring(seq):
    loop = tuple(seq)
    assert loop and len(loop) == len(set(loop))
    return min(loop[i:] + loop[:i] for i in range(len(loop)))


def match(actual, expected, limit):
    # A bijection to the independent fixture, never nearest-neighbor guessing.
    assert len(actual) == len(expected)
    mapping, errors = [], []
    for p in actual:
        i, = [i for i, q in enumerate(expected) if dist(p, q) < limit]
        mapping.append(i)
        errors.append(dist(p, expected[i]))
    assert sorted(mapping) == list(range(len(expected)))
    return mapping, max(errors)


def audit_new(data, frame, groups, labels):
    assert set(data['sets']) == set(groups) == set(labels)
    assert not any(kind == 'polySplit' for _, kind, _ in data['history'])
    assert data['unit'] == 'cm' and data['up'] in ('y', 'z')
    mesh = data['mesh']
    normalized = [[x / 100, -z / 100, y / 100] if data['up'] == 'y' else [x / 100, y / 100, z / 100]
                  for x, y, z in mesh['points']]
    _, vertices, edges, _ = frame['geometry']
    reference = [v[0][0] for v in vertices]
    # Knife's JSON is rounded to 5 decimal places. This is a format tolerance,
    # not the pixel tolerance used to compare two independently executed cuts.
    mapping, error = match(normalized, reference, 2e-5)
    expected = lambda coords: ring(reference.index(p) for p in coords)
    actual = lambda ids: ring(mapping[i] for i in ids)
    loops = [expected(f) for f, _ in frame['faces']]
    assert sorted(actual(e) for e in mesh['edges']) == sorted(expected(e[0]) for e in edges)
    assert sorted(actual(f) for f in mesh['faces']) == sorted(loops)
    table = dict(POINT=[[i] for i in range(len(mapping))], EDGE=mesh['edges'], FACE=mesh['faces'])
    for label, saved in groups.items():
        row = data['sets'][label]
        if re.fullmatch('[A-Za-z_][A-Za-z_0-9]*', label):
            assert row['node'] == label and row['alias'] is None, label
        else:
            value = json.dumps(label, ensure_ascii=True)
            assert row['alias'] == value and row['node'] == 'AxisQuick_' + sha256(value.encode()).hexdigest()[:32]
        domain = saved['domain']
        assert saved['correct'] and saved['outcome'] == 'exact' and set(saved['resolved']) == {domain}
        wanted = []
        for coords in saved['resolved'][domain]:
            part = expected(coords)
            if domain == 'FACE':
                part, = [loop for loop in loops if set(loop) == set(part)]
            wanted.append(part)
        assert wanted and sorted(actual(table[domain][i]) for i in row['indices'][domain]) == sorted(wanted), label
    return dict(maxPositionError=error, normalized=normalized, groups=len(groups))


def audit_patch(source, changed, ref, spec, labels):
    before, after = source['sets'], changed['sets']
    old, new = spec['rename'], spec['target']
    assert set(before) == set(ref['sets']) == set(labels.values())
    assert set(after) == (set(before) - {old}) | {new}
    assert source['objectUUID'] == ref['objectUUID'][0]
    assert sorted(row[:2] for row in source['history']) == sorted(ref['history'])
    assert sum(kind == 'polySplit' for _, kind, _ in source['history']) == spec['step']
    for key in ('history', 'links', 'objectUUID', 'shapeUUID', 'unit', 'up'):
        assert source[key] == changed[key], key
    mesh = source['mesh']
    errors = []
    for other in (ref['mesh'], changed['mesh']):
        for key in ('shape', 'edges', 'faces'):
            assert mesh[key] == other[key], key
        mapping, error = match(other['points'], mesh['points'], 1e-5)
        assert mapping == list(range(len(mapping)))
        errors.append(error)
    for name, initial in before.items():
        target = new if name == old else name
        actual, saved = after[target], ref['sets'][name]
        assert initial['node'] == name and actual['node'] == target, name
        assert initial['alias'] is actual['alias'] is None
        assert initial['uuid'] == actual['uuid'] == saved['uuid'][0], name
        assert initial['indices'] == actual['indices'] == {d: sorted(ids) for d, ids in saved['indices'].items()}, name
        assert initial['selected'] == actual['selected'] == saved['selected'], name
        assert initial['raw'] == actual['raw'] == saved['raw'], name
    return dict(groups=len(before), sourceError=errors[0], patchError=errors[1],
                history=len(source['history']), renamedUUID=after[new]['uuid'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    manifest = parser.parse_args().manifest.resolve(strict=True)
    spec = read(manifest)
    root = manifest.parent / 'audit'
    assert Path(os.environ['MAYA_APP_DIR']).resolve(strict=True) == root / 'MAYA_APP_DIR'
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert sys.executable.lower().endswith('mayapy.exe') and not (root / 'result.json').exists()
    os.chdir(root)
    report = dict(passed=False, script=digest(Path(__file__)), manifest=digest(manifest))
    try:
        mode = spec['mode']
        step, ext, rename = {'parallel-bends': (2, 'mb', 'LeftFace'), 'cross-bend': (1, 'ma', 'PanelA')}[mode]
        assert (spec['step'], spec['rename'], spec['target']) == (step, rename, 'FaceReview')
        labels = LABELS | EXTRA if mode == 'cross-bend' else LABELS
        maya, knife = (Path(spec[key]).resolve(strict=True) for key in ('maya', 'knife'))
        source = f'step{step}.{ext}'
        paths = {k: Path(spec[k]).resolve(strict=True) for k in ('source', 'changed', 'new')}
        assert paths['source'] == maya / source
        assert paths['new'].name == ('new.ma' if ext == 'mb' else 'new.mb')
        assert paths['changed'].name == 'changed.' + ext
        assert all(paths[k].is_relative_to(manifest.parent) for k in ('new', 'changed'))
        reference = maya / ext / f'step{step}.json'
        log = knife / 'reopen/members.jsonl'
        files = dict(paths, reference=reference, knifeLog=log, blend=knife / 'knife.blend')
        report['sha256'] = {k: digest(v) for k, v in files.items()}
        assert report['sha256']['source'] == read(maya / 'result.json')['files'][source]
        ref = read(reference)
        frames = list(map(json.loads, log.read_text(encoding='utf8').splitlines()))
        frame, = [f for f in frames if 'geometry' in f]
        assert ref['mode'] == frame['mode'] == mode and frame['stage'] == 'reopen' and frame['count'] == step
        rows = [f for f in frames if 'token' in f]
        groups = {f['name']: f for f in rows}
        assert len(groups) == len(rows) == len(labels)
        import maya.standalone as standalone
        standalone.initialize(name='python')
        try:
            from maya import cmds
            import maya.api.OpenMaya as om
            assert cmds.about(batch=True) and cmds.about(apiVersion=True) == API
            assert Path(cmds.internalVar(userAppDir=True)).resolve() == root / 'MAYA_APP_DIR'
            plugins = {n: cmds.pluginInfo(n, query=True, autoload=True)
                       for n in cmds.pluginInfo(query=True, listPlugins=True) or []}
            report.update(api=API, plugins=plugins)
            assert not any(plugins.values()), plugins
            observed = {}
            for key, path in paths.items():
                print('Inspecting', key, flush=True)
                observed[key] = capture(cmds, om, path)
                write(root / (key + '.json'), observed[key])
        finally:
            standalone.uninitialize()
        report['new'] = audit_new(observed['new'], frame, groups, labels)
        report['patch'] = audit_patch(observed['source'], observed['changed'], ref, spec, labels)
        report['passed'] = True
    except Exception:
        report['error'] = traceback.format_exc()
        raise
    finally:
        report['after'] = {k: digest(v) for k, v in files.items()} if 'sha256' in report else {}
        if report['after'] != report.get('sha256'):
            report['passed'] = False
        write(root / 'result.json', report)
    assert report['passed'], 'Input changed during inspection'
    print('CUT_EXCHANGE_AUDIT_OK', mode, flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Requires enabled assertions')
    main()
