# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two private Max 2026 processes. Only the synthetic file made by this run may be opened."""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import traceback


FLAG = 'AXISMELD_MAX_SUBOBJECT_PROBE'
LABEL = 'ProbeSet'
POINTS = [[0, 0, 0], [3, 0, 0], [7, 0, 0], [0, 2, 0], [3, 2, 0], [7, 3, 0], [9, 1, 0]]
RINGS = [[1, 2, 5, 4], [2, 3, 6, 5], [3, 7, 6]]
# Level, polyOp selection stem, expected membership per object and disjoint decoy.
CASES = ((1, 'Vert', ([1, 5], [2, 7]), [4]),
         (2, 'Edge', ([1, 4], [2, 5]), [3]),
         (4, 'Face', ([1, 3], [2]), None))


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def write(path, data):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def event(folder, stage, **fields):
    with (folder / 'events.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(dict(stage=stage, **fields), ensure_ascii=False) + '\n')


def empty(rt):
    require(not rt.maxFileName and not rt.maxFilePath and not len(rt.objects)
            and not len(rt.rootNode.children) and not rt.getNumNamedSelSets(),
            'Refusing nonempty startup scene')


def geometry(rt, node):
    base = node.baseObject
    require(str(rt.classOf(base)).lower() == 'editable_poly' and not len(node.modifiers),
            'Expected unmodified Editable Poly')
    op = rt.polyOp
    points = []
    for i in range(1, op.getNumVerts(base) + 1):
        p = op.getVert(base, i)
        points.append([p.x, p.y, p.z])
    edges = [sorted(int(v) for v in op.getEdgeVerts(base, i)) for i in range(1, op.getNumEdges(base) + 1)]
    faces = [list(map(int, op.getFaceVerts(base, i))) for i in range(1, op.getNumFaces(base) + 1)]
    expected = {tuple(sorted((a, b))) for ring in RINGS for a, b in zip(ring, ring[1:] + ring[:1])}
    require(points == POINTS and len(expected) == len(edges) and set(map(tuple, edges)) == expected,
            'Vertices or polygon edges changed')
    require(len(faces) == len(RINGS) and all(any(face == ring[j:] + ring[:j] for j in range(len(ring)))
                                             for face, ring in zip(faces, RINGS)), 'Polygon winding changed')
    return dict(Vert=points, Edge=edges, Face=faces)


def make(rt):
    nodes = []
    for offset in (0, 20):
        node = rt.mesh(vertices=[rt.point3(*v) for v in POINTS], faces=[])
        rt.update(node)
        rt.convertToPoly(node)
        for i, face in enumerate(RINGS, 1):
            require(rt.polyOp.createPolygon(node.baseObject, face) == i, 'Could not make polygon')
        rt.update(node)
        node.name = 'Twin'
        node.pos = rt.point3(offset, 0, 0)
        nodes.append(node)
    rt.execute('(fn amRawObjects label nodes = (selectionSets[label] = nodes; true))')(
        LABEL, rt.Array(nodes[1]))
    return [int(n.handle) for n in nodes]


def objects(rt, handles):
    require(len(handles) == len(set(handles)) == len(rt.objects) == 2, 'Unexpected node inventory')
    require(rt.getNumNamedSelSets() == 1 and str(rt.getNamedSelSetName(1)) == LABEL
            and rt.getNamedSelSetItemCount(1) == 1, 'Scene named selection changed')
    item = rt.getNamedSelSetItem(1, 1)
    require(int(item.handle) == handles[1] and item == rt.maxOps.getNodeByHandle(handles[1]),
            'Object set member changed')
    return [LABEL, [int(item.handle)]]


# Use the local managed SDK. The two setters take ref string. Invoke via the
# interface with a one-element argument array, never interpolating a label.
MANAGED = """(fn amRawCall h op label = (
    local gi = dotNetClass "Autodesk.Max.GlobalInterface"
    if gi == undefined do throw "Autodesk.Max.GlobalInterface unavailable"
    local globalApi = gi.Instance
    local inode = globalApi.COREInterface.GetINodeByHandle h
    if inode == undefined or inode.Handle != h do throw "Unresolved node handle"
    local obj = inode.ObjectRef
    if obj == undefined do throw "No native object reference"
    if op == 0 then (
        local n = obj.NumNamedSelSets
        if n < 0 or n > 16 do throw "Unexpected named set count"
        for i = 0 to (n - 1) collect (obj.GetNamedSelSetName i)
    ) else (
        local iface = (obj.GetType()).GetInterface "Autodesk.Max.IBaseObject"
        if iface == undefined do throw "IBaseObject unavailable"
        local methodName = if op == 1 then "NewSetFromCurSel" else "ActivateSubSelSet"
        local methodInfo = iface.GetMethod methodName
        if methodInfo == undefined do throw "Named set method unavailable"
        local args = dotNetObject "System.Object[]" 1
        args.SetValue label 0
        methodInfo.Invoke obj args
        true
    )
))"""


def measure(rt, folder, handles, create):
    inventory = objects(rt, handles)
    call = rt.execute(MANAGED)
    level = rt.execute('(fn amRawLevel n = (subObjectLevel = n; subObjectLevel))')
    ids = rt.execute('(fn amRawIDs bits = (bits as array))')
    bits = rt.execute('(fn amRawBits values = (values as bitarray))')
    results = []
    for index, handle in enumerate(handles):
        node = rt.maxOps.getNodeByHandle(handle)
        require(rt.isValidNode(node) and int(node.handle) == handle and str(node.name) == 'Twin'
                and node.pos.x == index * 20, 'Wrong owner')
        mesh = geometry(rt, node)
        event(folder, 'node', handle=handle, mesh=mesh)
        rt.select(node)
        rt.execute('max modify mode')
        rt.modPanel.setCurrentObject(node.baseObject)
        require(rt.modPanel.getCurrentObject() == node.baseObject, 'Wrong edit target')
        sets = {}
        for sublevel, domain, members, decoy in CASES:
            expected = members[index]
            other = decoy or ([2] if index == 0 else [1])
            event(folder, 'enter', handle=handle, domain=domain)
            require(level(sublevel) == sublevel, 'Sub-object level unavailable')
            get = getattr(rt.polyOp, 'get' + domain + 'Selection')
            put = getattr(rt.polyOp, 'set' + domain + 'Selection')

            def selected():
                return list(map(int, ids(get(node.baseObject))))

            def choose(values):
                put(node.baseObject, bits(rt.Array(*values)))
                require(selected() == values, 'Selection did not take effect')

            event(folder, 'current', selected=selected())
            names = list(map(str, call(handle, 0, LABEL)))
            event(folder, 'listed', names=names)
            if create:
                require(not names, 'Unexpected pre-existing sub-object set')
                choose(expected)
                event(folder, 'create', selected=selected())
                call(handle, 1, LABEL)
                names = list(map(str, call(handle, 0, LABEL)))
                event(folder, 'created', names=names)
            require(names == [LABEL], 'Missing or ambiguous sub-object set')
            choose(other)
            event(folder, 'decoy', selected=selected())
            call(handle, 2, LABEL)
            actual = selected()
            event(folder, 'recalled', selected=actual)
            require(actual == expected, 'Wrong members recalled')
            sets[domain] = dict(name=LABEL, ids=actual, geometry=[mesh[domain][k - 1] for k in actual])
            choose(other)
        level(0)
        require(geometry(rt, node) == mesh, 'Geometry changed during selection')
        results.append(dict(handle=handle, mesh=mesh, sets=sets))
    require(objects(rt, handles) == inventory, 'Object set changed')
    return dict(objects=inventory, owners=results)


def worker():
    from pymxs import runtime as rt

    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    folder, spec = job.parent, read(job)
    require(Path(__file__).resolve() == folder / 'probe.py' and job.name == 'job.json'
            and Path(rt.getMAXIniFile()).resolve() == folder / '3dsmax.ini'
            and spec['nonce'] == os.environ[FLAG] and folder.name in ('seed', 'reopen'),
            'Requires a dedicated probe process')
    try:
        version = list(rt.maxVersion())
        event(folder, 'start', version=version)
        require(version[0] == 28000, 'Requires 3ds Max 2026')
        empty(rt)
        scene = folder.parent / 'seed/probe.max'
        create = folder.name == 'seed'
        if create:
            require(not os.path.lexists(scene), 'Output exists')
            handles = make(rt)
        else:
            require(scene.resolve(strict=True) == scene and sha(scene) == spec['sha256'], 'Wrong source')
            event(folder, 'opening', sha256=spec['sha256'])
            require(rt.loadMaxFile(str(scene), useFileUnits=True, quiet=True, allowPrompts=False), 'Load failed')
            handles = spec['handles']
        event(folder, 'ready', handles=handles)
        observed = measure(rt, folder, handles, create)
        if create:
            require(not os.path.lexists(scene) and rt.saveMaxFile(str(scene), useNewFile=False, quiet=True),
                    'Cannot save new scene')
        else:
            require(sha(scene) == spec['sha256'], 'Reopen modified input')
        write(folder / 'result.json', dict(version=version, sha256=sha(scene), handles=handles, observed=observed))
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf-8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def launch():
    script = Path(__file__).resolve()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--exchange', type=Path, default=script.parents[2] / 'scripts/modules/axismeld/exchange')
    args = parser.parse_args()
    source = args.exchange.resolve(strict=True)
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('_probe_exchange', source / '__init__.py',
                                                  submodule_search_locations=[str(source)])
    exchange = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = exchange
    spec.loader.exec_module(exchange)
    from _probe_exchange.max_process import run_private

    exe = exchange.find_program('.max')
    require(exe and exe.name.lower() == '3dsmax.exe', 'Requires standalone 3dsmax.exe')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)

    def run(name, **fields):
        folder = root / name
        folder.mkdir()
        entry, job = folder / 'probe.py', folder / 'job.json'
        shutil.copyfile(script, entry)
        nonce = secrets.token_hex(24)
        write(job, dict(nonce=nonce, **fields))
        env = exchange._environment(folder, job, max_scene=True)
        env[FLAG] = nonce
        code = run_private(exchange._max_command(exe, entry, standalone=True), folder, env, 180)
        if (folder / 'error.txt').exists():
            raise RuntimeError((folder / 'error.txt').read_text(encoding='utf-8'))
        require(code == 0 and (folder / 'result.json').is_file(), f'{name} failed ({code}), see {folder}')
        return read(folder / 'result.json')

    seed = run('seed')
    scene = root / 'seed/probe.max'
    require(scene.stat().st_size and sha(scene) == seed['sha256'], 'Seed changed on exit')
    reopened = run('reopen', handles=seed['handles'], sha256=seed['sha256'])
    require(seed == reopened and sha(scene) == seed['sha256'], 'Reopen mismatch or input changed')
    write(root / 'result.json', dict(passed=True, seed=seed, reopen=reopened))
    print('MAX_SUBOBJECT_OK', root / 'result.json')


if os.environ.get(FLAG):
    worker()
elif __name__ == '__main__':
    launch()
