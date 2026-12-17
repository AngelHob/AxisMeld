# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure Maya native component sets after a two-vertex merge on synthetic four-hole plates."""
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys


CASES = ('near', 'triangle', 'far')
FORMATS = {'ma': 'mayaAscii', 'mb': 'mayaBinary'}
DOMAINS = ('vtx', 'e', 'f')
API = 20260200


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2), encoding='utf8')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def shell(split):
    # Reproduce the production plate before the optional rim bevel.
    holes = ((6, 3), (6, 9), (20, 3), (20, 9))
    indices, points, faces, boundary = {}, [], [], set()

    def index(x, y, z):
        key = (x, y, z)
        if key not in indices:
            indices[key] = len(points)
            for cx, cy in holes:
                if max(abs(x - cx), abs(y - cy)) == 1:
                    radius = 1 / math.hypot(x - cx, y - cy)
                    x, y = cx + radius * (x - cx), cy + radius * (y - cy)
                    break
            points.append((x, y, z))
        return indices[key]

    for x in range(1, 25):
        for y in range(12):
            if any(cx - 1 <= x < cx + 1 and cy - 1 <= y < cy + 1 for cx, cy in holes):
                continue
            ring = ((x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1))
            top = [index(*p, 1) for p in ring]
            if split and (x, y) == (12, 5):
                a, b, c, d = top
                faces.extend(([a, b, d], [b, c, d]))
            else:
                faces.append(top)
            faces.append([index(*p, 0) for p in reversed(ring)])
            for a, b in zip(ring, ring[1:] + ring[:1]):
                if (b, a) in boundary:
                    boundary.remove((b, a))
                else:
                    boundary.add((a, b))
    for a, b in sorted(boundary):
        faces.append([index(*a, 1), index(*a, 0), index(*b, 0), index(*b, 1)])
    return points, faces


def point(x, y=5):
    return (x, y, 1)


def quad(x, y):
    return point(x, y), point(x + 1, y), point(x + 1, y + 1), point(x, y + 1)


def endpoints(case):
    x = 16 if case == 'far' else 12
    return point(x), point(x + 1)


def targets(case):
    result = {}
    for x in range(10, 14):
        for y in range(4, 7):
            ring = quad(x, y)
            for domain, size in zip(('POINT', 'EDGE', 'FACE'), (1, 2, 4)):
                parts = [ring[:size]]
                if case == 'triangle' and (x, y, size) == (12, 5, 4):
                    a, b, c, d = ring
                    parts = [(a, b, d), (b, c, d)]
                result[f'{domain}_{x}_{y}'] = parts
    a, b = endpoints(case)
    x = a[0]
    c, d = point(x + 1, 6), point(x, 6)
    result.update(EndA=[(a,)], EndB=[(b,)], BothPoints=[(a,), (b,)], LostEdge=[(a, b)],
                  LeftEdge=[(point(x - 1), a)], RightEdge=[(b, point(x + 2))],
                  BelowFace=[quad(x, 4)], LeftFace=[quad(x - 1, 5)], RightFace=[quad(x + 1, 5)],
                  Remote=[(point(9),), (point(9), point(10)), quad(9, 5)],
                  Mixed=[(a,), (a, b), quad(x, 4), quad(9, 5)])
    if case == 'triangle':
        result.update(LostFace=[(a, b, d)], Vanished=[(a, b), (a, b, d)],
                      SideAD=[(a, d)], SideBD=[(b, d)], Coalescing=[(a, d), (b, d)],
                      AdjacentTriangle=[(b, c, d)])
    else:
        result['AboveFace'] = [quad(x, 5)]
    return result


def key(points):
    return tuple(sorted(tuple(p) for p in points))


def geometry(mesh):
    points = mesh['vtx']
    return {domain: [(tuple(p),) for p in points] if domain == 'vtx' else
            [key(points[i] for i in ring) for ring in mesh[domain]] for domain in DOMAINS}


def catalog(mesh):
    result = {}
    for domain, parts in geometry(mesh).items():
        for i, coords in enumerate(parts):
            assert coords not in result, (domain, i, coords)
            result[coords] = f'Plate.{domain}[{i}]'
    return result


def projection(case, mesh):
    a, b = endpoints(case)
    mid = ((a[0] + b[0]) / 2, 5, 1)
    elements = catalog(mesh)
    assert (a,) not in elements and (b,) not in elements and (mid,) in elements
    groups = {}
    for name, members in targets(case).items():
        wanted = set()
        for part in members:
            mapped = key(set(mid if p in (a, b) else p for p in part))
            if len(mapped) < min(len(part), 3):
                continue
            assert mapped in elements, (name, mapped)
            wanted.add(mapped)
        groups[name] = sorted(wanted)
    return groups


def compare(case, capture):
    expected = projection(case, capture['mesh'])
    report = {}
    for name, wanted in expected.items():
        row = capture['sets'][name]
        actual = sorted(key(coords) for coords in row['geometry'])
        report[name] = dict(expected=wanted, actual=actual, exists=row['exists'],
                            empty=row['exists'] and not actual, exact=actual == wanted,
                            missing=sorted(set(wanted) - set(actual)), extra=sorted(set(actual) - set(wanted)))
    return report


def topology(om):
    selected = om.MSelectionList()
    selected.add('Plate')
    path = selected.getDagPath(0)
    path.extendToShape()
    fn = om.MFnMesh(path)
    return dict(vtx=[[round(v, 5) for v in (p.x, p.y, p.z)] for p in fn.getPoints(om.MSpace.kWorld)],
                e=[list(fn.getEdgeVertices(i)) for i in range(fn.numEdges)],
                f=[list(fn.getPolygonVertices(i)) for i in range(fn.numPolygons)])


def capture(cmds, om, case):
    mesh = topology(om)
    lookup = geometry(mesh)
    sets = {}
    for name in targets(case):
        exists = cmds.objExists(name)
        raw = sorted(cmds.sets(name, query=True) or []) if exists else []
        cmds.select(clear=True)
        if exists:
            cmds.select(name, replace=True)
        selected = sorted(cmds.ls(selection=True, flatten=True, long=True) or [])
        groups = {d: [] for d in DOMAINS}
        coords = []
        for item in selected:
            owner, component = item.rsplit('.', 1)
            assert owner in ('|Plate', '|Plate|PlateShape'), item
            domain, number = component.rstrip(']').split('[')
            index = int(number)
            groups[domain].append(index)
            coords.append(lookup[domain][index])
        sets[name] = dict(exists=exists, raw=raw, selection=selected, indices=groups, geometry=coords)
    cmds.select(clear=True)
    return dict(mesh=mesh, sets=sets)


def seed(cmds, om, case, root, profile):
    cmds.file(new=True, force=True)
    points, faces = shell(case == 'triangle')
    transform = om.MFnTransform()
    parent = transform.create()
    transform.setName('Plate')
    mesh = om.MFnMesh()
    mesh.create([om.MPoint(*p) for p in points], [len(f) for f in faces],
                [v for f in faces for v in f], parent=parent)
    mesh.setName('PlateShape')
    mesh.updateSurface()
    cmds.sets('Plate', edit=True, forceElement='initialShadingGroup')
    original = catalog(topology(om))
    for name, parts in targets(case).items():
        members = [original[key(part)] for part in parts]
        assert cmds.sets(members, name=name, text='gCharacterSet') == name
    before = capture(cmds, om, case)
    write(profile / (case + '-before.json'), before)
    for name, parts in targets(case).items():
        assert sorted(before['sets'][name]['geometry']) == sorted(map(key, parts)), name
    inputs = [original[(point,)] for point in endpoints(case)]
    cmds.polyMergeVertex(inputs, distance=1.01, constructionHistory=True)
    after = capture(cmds, om, case)
    write(profile / (case + '.json'), after)
    for ext, file_type in FORMATS.items():
        path = root / f'{case}.{ext}'
        assert not path.exists()
        cmds.file(rename=path.as_posix())
        cmds.file(save=True, type=file_type, force=True)
    return after


def probe(stage):
    profile = Path(os.environ['MAYA_APP_DIR']).resolve(strict=True).parent
    assert stage in ('seed', *FORMATS) and stage == profile.name
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    os.chdir(profile)
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        from maya import cmds
        import maya.api.OpenMaya as om
        assert cmds.about(batch=True) and cmds.about(apiVersion=True) == API
        assert Path(cmds.internalVar(userAppDir=True)).resolve() == profile / 'MAYA_APP_DIR'
        plugins = {p: cmds.pluginInfo(p, query=True, autoload=True)
                   for p in cmds.pluginInfo(query=True, listPlugins=True) or []}
        write(profile / 'environment.json', dict(api=API, plugins=plugins))
        assert not any(plugins.values()), plugins
        root = profile.parent
        for case in CASES:
            if stage == 'seed':
                data = seed(cmds, om, case, root, profile)
            else:
                path = root / f'{case}.{stage}'
                cmds.file(path.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False)
                data = capture(cmds, om, case)
                write(profile / (case + '.json'), data)
            report = compare(case, data)
            write(profile / (case + '-projection.json'), report)
            assert report['Remote']['exact']
            assert not report['LostEdge']['expected']
            if case == 'far':
                assert all(row['exact'] for name, row in report.items()
                           if name.startswith(('POINT_', 'EDGE_', 'FACE_')))
            if case == 'triangle':
                assert not report['Vanished']['expected'] and len(report['Coalescing']['expected']) == 1
            print('MAYA_MERGE_CASE', case, [len(data['mesh'][d]) for d in DOMAINS], flush=True)
        print('MAYA_MERGE_PASS', stage, flush=True)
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
        parser.error('Provide mayapy.exe and a new directory outside its installation')
    root.mkdir(parents=True, exist_ok=False)
    script = Path(__file__).resolve()
    result = dict(passed=False, api=API, script=digest(script), stages={}, files={}, cases={})
    for stage in ('seed', *FORMATS):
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
        status = run_private([str(binary), '-B', str(script), '--probe', stage], env, log, timeout=150)
        result['stages'][stage] = status
        write(root / 'result.json', result)
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
        assert b'MAYA_MERGE_PASS' in log.read_bytes() and b'Traceback' not in log.read_bytes(), log
        if stage == 'seed':
            result['files'] = {f'{case}.{ext}': digest(root / f'{case}.{ext}')
                               for case in CASES for ext in FORMATS}
        assert all(digest(root / path) == value for path, value in result['files'].items())
        for case in CASES:
            data = read(profile / (case + '.json'))
            if stage == 'seed':
                report = read(profile / (case + '-projection.json'))
                result['cases'][case] = {name: dict(expected=len(row['expected']), actual=len(row['actual']),
                                                    exact=row['exact'], exists=row['exists'])
                                         for name, row in report.items()}
            else:
                assert data == read(root / 'seed' / (case + '.json')), (case, stage)
        write(root / 'result.json', result)
    result['passed'] = True
    write(root / 'result.json', result)
    print('MAYA_MERGE_REFERENCE_PASS', API, len(result['files']))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    if len(sys.argv) == 3 and sys.argv[1] == '--probe':
        probe(sys.argv[2])
    else:
        launch()
