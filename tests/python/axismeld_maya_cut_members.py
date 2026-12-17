# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Record Maya 2026.2 polySplit and native quick sets on the two-island Knife fixture."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import sys


API = 20260200
FORMATS = {'ma': 'mayaAscii', 'mb': 'mayaBinary'}
OBJECT = 'TwoPlates'
DOMAINS = ('POINT', 'EDGE', 'FACE')
CODES = dict(zip(('vtx', 'e', 'f'), DOMAINS))
HEIGHTS = (-.47, .38)
BEND = (-1.9, .24, 0)
LEFT = ((-3, -1.25, 0), (-.5, -1.25, 0), (-.5, 1.25, 0), (-3, 1.25, 0))
RIGHT = tuple((x + 3.5, y, z) for x, y, z in LEFT)
GROUPS = {
    'LeftCorners': ('POINT', [(p,) for p in LEFT]),
    'LeftBoundary': ('EDGE', [(LEFT[3], LEFT[0])]),
    'BottomEdge': ('EDGE', [LEFT[:2]]),
    'LeftFace': ('FACE', [LEFT]),
    'RightPoint': ('POINT', [RIGHT[:1]]),
    'RightEdge': ('EDGE', [RIGHT[:2]]),
    'RightFace': ('FACE', [RIGHT]),
}


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2), encoding='utf8')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def canonical(coords):
    """Geometry for comparisons only. Keep the direction of face loops."""
    ring = tuple(tuple(round(v, 5) for v in p) for p in coords)
    return min(ring[i:] + ring[:i] for i in range(len(ring)))


def area(loop):
    return sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(loop, loop[1:] + loop[:1])) / 2


def topology(cmds, om):
    # History can add an intermediate input mesh under this same transform.
    shape, = cmds.listRelatives(OBJECT, shapes=True, noIntermediate=True, fullPath=True, type='mesh')
    selection = om.MSelectionList()
    selection.add(shape)
    path = selection.getDagPath(0)
    fn = om.MFnMesh(path)
    points = [[p.x, p.y, p.z] for p in fn.getPoints(om.MSpace.kWorld)]
    edges = [list(fn.getEdgeVertices(i)) for i in range(fn.numEdges)]
    loops = [list(fn.getPolygonVertices(i)) for i in range(fn.numPolygons)]
    areas = [area([points[v] for v in ring]) for ring in loops]
    return dict(shape=path.fullPathName(), points=points, edges=edges, faces=loops,
                signedAreas=areas, area=sum(areas))


def geometry(mesh):
    points = mesh['points']
    return dict(POINT=[[p] for p in points],
                EDGE=[[points[i] for i in edge] for edge in mesh['edges']],
                FACE=[[points[i] for i in loop] for loop in mesh['faces']])


def create(cmds, om):
    cmds.file(new=True, force=True, executeScriptNodes=False)
    cmds.currentUnit(linear='cm')
    transform = om.MFnTransform()
    parent = transform.create()
    transform.setName(OBJECT)
    fn = om.MFnMesh()
    fn.create([om.MPoint(*p) for p in LEFT + RIGHT], [4, 4], list(range(8)), parent=parent)
    fn.setName(OBJECT + 'Shape')
    fn.updateSurface()
    cmds.sets(OBJECT, edit=True, forceElement='initialShadingGroup')
    actual = geometry(topology(cmds, om))
    for name, (domain, parts) in GROUPS.items():
        code = next(key for key, value in CODES.items() if value == domain)
        lookup = [canonical(coords) for coords in actual[domain]]
        members = [f'{OBJECT}.{code}[{lookup.index(canonical(part))}]' for part in parts]
        assert cmds.sets(members, name=name, text='gCharacterSet') == name
    cmds.select(clear=True)


def targets(mesh, height):
    # Query fresh IDs and actual endpoint order for each cut, including the shortened upper spans.
    result = []
    for x in (-3, -.5):
        hits = []
        for index, (i, j) in enumerate(mesh['edges']):
            a, b = mesh['points'][i], mesh['points'][j]
            if abs(a[0] - x) > 1e-5 or abs(b[0] - x) > 1e-5:
                continue
            if min(a[1], b[1]) < height < max(a[1], b[1]):
                t = (height - a[1]) / (b[1] - a[1])
                hits.append(dict(edge=index, vertices=[i, j], start=a, end=b, fraction=t,
                                 requested=[x, height, 0]))
        assert len(hits) == 1, (height, x, hits)
        result.append(hits[0])
    return result


def capture(cmds, om, profile, step):
    mesh = topology(cmds, om)
    actual = geometry(mesh)
    history = dict.fromkeys(cmds.listHistory(mesh['shape']) or [])
    data = dict(mesh=mesh, objectUUID=cmds.ls(OBJECT, uuid=True),
                history=[[n, cmds.nodeType(n)] for n in history], sets={})
    path = profile / f'step{step}.json'
    write(path, data)
    for name in GROUPS:
        cmds.select(clear=True)
        exists = cmds.objExists(name)
        row = dict(exists=exists, uuid=[], raw=[], selected=[], indices={d: [] for d in DOMAINS},
                   geometry={d: [] for d in DOMAINS}, faceArea=0)
        data['sets'][name] = row
        if exists:
            row.update(uuid=cmds.ls(name, uuid=True), type=cmds.nodeType(name),
                       text=cmds.sets(name, query=True, text=True),
                       raw=sorted(cmds.sets(name, query=True) or []))
            write(path, data)
            cmds.select(name, replace=True)
            row['selected'] = sorted(cmds.ls(selection=True, flatten=True, long=True) or [])
            write(path, data)
            for item in row['selected']:
                owner, component = item.rsplit('.', 1)
                assert owner in ('|' + OBJECT, mesh['shape']), item
                code, number = component.rstrip(']').split('[')
                domain, index = CODES[code], int(number)
                assert 0 <= index < len(actual[domain]), item
                row['indices'][domain].append(index)
                row['geometry'][domain].append(actual[domain][index])
                if domain == 'FACE':
                    row['faceArea'] += mesh['signedAreas'][index]
        write(path, data)
    cmds.select(clear=True)
    return data


def check(data, step, *, bend=False):
    mesh = data['mesh']
    actual = geometry(mesh)
    if bend and step:
        assert step == 1
        start, end = (-3, HEIGHTS[0], 0), (-.5, HEIGHTS[0], 0)
        faces = [RIGHT, (*LEFT[:2], end, BEND, start), (start, BEND, end, *LEFT[2:])]
        # Count incident edges on the actual mesh, not the expected face loops.
        neighbors = [edge[1 - i] for edge in actual['EDGE'] for i in range(2)
                     if canonical([edge[i]]) == (BEND,)]
        assert len(neighbors) == 2 and canonical(neighbors) == canonical([start, end]), neighbors
        expected_area = sorted(map(area, faces))
        assert all(abs(a - b) < 1e-5 for a, b in zip(sorted(mesh['signedAreas']), expected_area))
    else:
        levels = [-1.25, *HEIGHTS[:step], 1.25]
        faces = [RIGHT] + [((-3, a, 0), (-.5, a, 0), (-.5, b, 0), (-3, b, 0))
                           for a, b in zip(levels, levels[1:])]
    edge_use = Counter(canonical([a, b]) for f in faces for a, b in zip(f, f[1:] + f[:1]))
    points = {(p,) for f in faces for p in f}
    for domain, expected in zip(DOMAINS, (points, edge_use.keys(), faces)):
        assert sorted(map(canonical, actual[domain])) == sorted(map(canonical, expected)), (step, domain)
    assert all(a > 0 for a in mesh['signedAreas']) and abs(mesh['area'] - 12.5) < 1e-4
    assert sum(kind == 'polySplit' for _, kind in data['history']) == step, data['history']
    assert len(data['objectUUID']) == 1
    for name, row in data['sets'].items():
        if row['exists']:
            assert row['type'] == 'objectSet' and row['text'] == 'gCharacterSet' and len(row['uuid']) == 1, row
        # Only the initial assignment and untouched island have a prescribed membership.
        if not step or name.startswith('Right'):
            domain, parts = GROUPS[name]
            assert row['exists'] and len(row['selected']) == len(parts)
            assert sorted(map(canonical, row['geometry'][domain])) == sorted(map(canonical, parts)), name


def comparable(data):
    # ASCII and binary may preserve different formatting, range compression and roundoff.
    return dict(objectUUID=data['objectUUID'], sets={
        name: dict(exists=row['exists'], uuid=row['uuid'],
                   geometry={d: sorted(map(canonical, items)) for d, items in row['geometry'].items()},
                   area=round(row['faceArea'], 5))
        for name, row in data['sets'].items()})


def seed(cmds, om, profile, bend):
    create(cmds, om)
    check(capture(cmds, om, profile, 0), 0)
    for step, height in enumerate(HEIGHTS[:1] if bend else HEIGHTS, 1):
        mesh = topology(cmds, om)
        hits = targets(mesh, height)
        invocation = dict(height=height, hits=hits)
        path = profile / f'cut{step}.json'
        pairs = [(hit['edge'], hit['fraction']) for hit in hits]
        if bend:
            # polySplit.insertpoint takes (edge, fraction) or (face, local X, Y, Z).
            # The fixture transform is identity. Resolve the shared face on the uncut mesh.
            face, = [i for i, loop in enumerate(mesh['faces'])
                     if all(set(hit['vertices']).issubset(loop) for hit in hits)]
            assert canonical(geometry(mesh)['FACE'][face]) == canonical(LEFT)
            points = [pairs[0], (face, *BEND), pairs[1]]
            invocation['insertpoint'] = points
            options = dict(insertpoint=points)
        else:
            options = dict(ep=pairs)
        write(path, invocation)
        invocation['returned'] = cmds.polySplit(OBJECT, subdivision=1, constructionHistory=True, **options)
        write(path, invocation)
        data = capture(cmds, om, profile, step)
        check(data, step, bend=bend)
        for ext, kind in FORMATS.items():
            dest = profile.parent / f'step{step}.{ext}'
            assert not dest.exists()
            cmds.file(rename=dest.as_posix())
            cmds.file(save=True, type=kind, force=True)


def probe(stage, bend):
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
        if stage == 'seed':
            seed(cmds, om, profile, bend)
        else:
            for step in ((1,) if bend else (1, 2)):
                path = profile.parent / f'step{step}.{stage}'
                cmds.file(path.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False)
                data = capture(cmds, om, profile, step)
                check(data, step, bend=bend)
                assert comparable(data) == comparable(read(profile.parent / 'seed' / f'step{step}.json')), path
        print('MAYA_CUT_MEMBERS_PASS', stage, flush=True)
    finally:
        maya.standalone.uninitialize()


def launch():
    script = Path(__file__).resolve()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mayapy', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--bend', action='store_true', help='Use one cut with an interior point')
    args = parser.parse_args()
    binary = args.mayapy.resolve(strict=True)
    root = args.output.resolve()
    if sys.platform != 'win32' or binary.name.lower() != 'mayapy.exe' or root.is_relative_to(binary.parent):
        parser.error('Provide mayapy.exe and a new directory outside its installation')
    sys.path.insert(0, str(script.parent))
    from axismeld_monitor_runner import run_private

    root.mkdir(parents=True, exist_ok=False)
    result = dict(passed=False, api=API, script=digest(script), stages={}, files={}, observations={})
    steps = (1,) if args.bend else (1, 2)
    if args.bend:
        result['bend'] = BEND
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
        result_path = root / 'result.json'
        write(result_path, result)
        try:
            command = [str(binary), '-B', str(script), '--probe', stage]
            if args.bend:
                command.append('--bend')
            status = run_private(command, env, log, timeout=150)
        except Exception as exc:
            result['stages'][stage] = dict(error=str(exc))
            write(result_path, result)
            raise
        result['stages'][stage] = status
        write(result_path, result)
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
        assert b'MAYA_CUT_MEMBERS_PASS' in log.read_bytes() and b'Traceback' not in log.read_bytes(), log
        if stage == 'seed':
            result['files'] = {f'step{i}.{ext}': digest(root / f'step{i}.{ext}')
                               for i in steps for ext in FORMATS}
            for i in (0, *steps):
                data = read(profile / f'step{i}.json')
                result['observations'][i] = {
                    name: dict(exists=row['exists'], counts=[len(row['indices'][d]) for d in DOMAINS],
                               area=row['faceArea']) for name, row in data['sets'].items()}
        assert all(digest(root / path) == value for path, value in result['files'].items())
        write(result_path, result)
    result['passed'] = True
    write(result_path, result)
    print('MAYA_CUT_MEMBERS_COMPLETE', API, len(result['files']))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    if sys.argv[1:2] == ['--probe'] and len(sys.argv) >= 3 and sys.argv[3:] in ([], ['--bend']):
        probe(sys.argv[2], bool(sys.argv[3:]))
    else:
        launch()
