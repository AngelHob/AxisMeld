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
A, B, C, D = LEFT
E, F = (-1.75, -1.25, 0), (-1.75, 1.25, 0)
P, Q = (-3, HEIGHTS[0], 0), (-.5, HEIGHTS[0], 0)
R, J, S = (-3, .68, 0), (-1.45, .87, 0), (-.5, .68, 0)
CROSS_I, M, CROSS_J = (-2.43, .19, 0), (-1.75, -.16, 0), (-1.08, .37, 0)
LOWER, UPPER = (BEND[0], -1.25, 0), (BEND[0], 1.25, 0)
PANEL_A, PANEL_B = (A, E, F, D), (E, B, C, F)
STROKES = {
    'straight': tuple(((-3, h, 0), (-.5, h, 0)) for h in HEIGHTS),
    'bend': ((P, BEND, Q),),
    'parallel-bends': ((P, BEND, Q), (R, J, S)),
    'cross-bend': ((P, CROSS_I, M, CROSS_J, Q),),
    'mixed-bends': (((-3, -.78, 0), (-.5, -.78, 0)),
                    ((-3, -.12, 0), (-1.9, .27, 0), (-.5, -.12, 0)),
                    ((-3, .79, 0), (-.5, .79, 0))),
    'mixed-seam': ((P, CROSS_I, M, Q),),
    'junction': ((P, BEND, Q), (LOWER, BEND), (BEND, UPPER)),
}
SEAM_MODES = ('cross-bend', 'mixed-seam')
RECORDED_MODES = ('parallel-bends', 'mixed-bends', 'junction', *SEAM_MODES)
# Indices of edge hits, with zero or one interior point between each pair.
EDGE_SLOTS = {2: (0, 1), 3: (0, 2), 4: (0, 2, 3), 5: (0, 2, 4)}
GROUPS = {
    'LeftCorners': ('POINT', [(p,) for p in LEFT]),
    'LeftBoundary': ('EDGE', [(LEFT[3], LEFT[0])]),
    'BottomEdge': ('EDGE', [LEFT[:2]]),
    'LeftFace': ('FACE', [LEFT]),
    'RightPoint': ('POINT', [RIGHT[:1]]),
    'RightEdge': ('EDGE', [RIGHT[:2]]),
    'RightFace': ('FACE', [RIGHT]),
}


CROSS_GROUPS = {
    **GROUPS,
    'BottomEdge': ('EDGE', [(A, E), (E, B)]),
    'LeftFace': ('FACE', [PANEL_A, PANEL_B]),
    'SeamEnds': ('POINT', [(E,), (F,)]),
    'Seam': ('EDGE', [(E, F)]),
    'PanelA': ('FACE', [PANEL_A]),
    'PanelB': ('FACE', [PANEL_B]),
}


def groups(mode):
    return CROSS_GROUPS if mode in SEAM_MODES else GROUPS


def expected_faces(mode, step):
    if mode in SEAM_MODES:
        if not step:
            return [PANEL_A, PANEL_B, RIGHT]
        right = STROKES[mode][0][2:]  # M to Q, with or without an interior bend.
        return [(A, E, M, CROSS_I, P), (P, CROSS_I, M, F, D),
                (E, B, *reversed(right)), (*right, C, F), RIGHT]
    if mode == 'junction' and step >= 2:
        bottom = [(A, LOWER, BEND, P), (LOWER, B, Q, BEND)]
        top = [(P, BEND, Q, C, D)] if step == 2 else [(P, BEND, UPPER, D), (BEND, Q, C, UPPER)]
        return bottom + top + [RIGHT]
    # Each left-to-right path closes the preceding strip in reverse order.
    paths = [(A, B), *STROKES[mode][:step], (D, C)]
    return [(*lower, *reversed(upper)) for lower, upper in zip(paths, paths[1:])] + [RIGHT]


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


def create(cmds, om, mode):
    cmds.file(new=True, force=True, executeScriptNodes=False)
    cmds.currentUnit(linear='cm')
    transform = om.MFnTransform()
    parent = transform.create()
    transform.setName(OBJECT)
    fn = om.MFnMesh()
    points = LEFT + ((E, F) if mode in SEAM_MODES else ()) + RIGHT
    faces = expected_faces(mode, 0)
    fn.create([om.MPoint(*p) for p in points], list(map(len, faces)),
              [points.index(p) for loop in faces for p in loop], parent=parent)
    fn.setName(OBJECT + 'Shape')
    fn.updateSurface()
    cmds.sets(OBJECT, edit=True, forceElement='initialShadingGroup')
    actual = geometry(topology(cmds, om))
    for name, (domain, parts) in groups(mode).items():
        code = next(key for key, value in CODES.items() if value == domain)
        lookup = [canonical(coords) for coords in actual[domain]]
        members = [f'{OBJECT}.{code}[{lookup.index(canonical(part))}]' for part in parts]
        assert cmds.sets(members, name=name, text='gCharacterSet') == name
    cmds.select(clear=True)


def targets(mesh, stroke):
    # Query fresh IDs and actual endpoint order for each cut, including the shortened upper spans.
    result = []
    edge_points = [stroke[i] for i in EDGE_SLOTS[len(stroke)]]
    for x, height, _ in edge_points:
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


def junction_targets(mesh, step):
    # Choose an original spoke of the face being split, not the newly added L-I edge.
    # The edge ID and its direction may change after every polySplit.
    assert step in (2, 3)
    stroke = STROKES['junction'][step - 1]
    edges = ((A, B), (Q, BEND)) if step == 2 else ((P, BEND), (C, D))
    points = mesh['points']
    center, = [i for i, p in enumerate(points) if canonical([p]) == (BEND,)]
    hits = []
    for requested, endpoints in zip(stroke, edges):
        index, = [k for k, (i, j) in enumerate(mesh['edges'])
                  if canonical([points[i], points[j]]) == canonical(endpoints)]
        i, j = mesh['edges'][index]
        a, b = points[i], points[j]
        hit = dict(edge=index, vertices=[i, j], start=a, end=b, requested=requested)
        if requested == BEND:
            assert center in (i, j)
            hit.update(reuseVertex=center, fraction=0.0 if i == center else 1.0)
        else:
            fraction = (requested[0] - a[0]) / (b[0] - a[0])
            assert 0 < fraction < 1
            hit['fraction'] = fraction
        actual = [x + hit['fraction'] * (y - x) for x, y in zip(a, b)]
        assert canonical([actual]) == (requested,), (step, hit)
        hits.append(hit)
    return hits


def capture(cmds, om, profile, step, mode):
    mesh = topology(cmds, om)
    actual = geometry(mesh)
    history = dict.fromkeys(cmds.listHistory(mesh['shape']) or [])
    data = dict(mesh=mesh, objectUUID=cmds.ls(OBJECT, uuid=True),
                history=[[n, cmds.nodeType(n)] for n in history], sets={})
    if mode in RECORDED_MODES:
        data['mode'] = mode
    path = profile / f'step{step}.json'
    write(path, data)
    for name in groups(mode):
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


def check(data, step, mode):
    mesh = data['mesh']
    actual = geometry(mesh)
    faces = expected_faces(mode, step)
    expected_area = sorted(map(area, faces))
    assert all(abs(a - b) < 1e-5 for a, b in zip(sorted(mesh['signedAreas']), expected_area))
    # Audit all points inside a stroke, including the four-valent seam junction.
    for stroke in STROKES[mode][:step]:
        for i in range(1, len(stroke) - 1):
            wanted = [stroke[i - 1], stroke[i + 1]]
            if stroke[i] == M:
                wanted.extend((E, F))
            if mode == 'junction':
                wanted.extend((LOWER, UPPER)[:step - 1])
            neighbors = [canonical([edge[1 - j]]) for edge in actual['EDGE'] for j in range(2)
                         if canonical([edge[j]]) == (stroke[i],)]
            assert sorted(neighbors) == sorted((p,) for p in wanted), (step, stroke[i], neighbors)
    edge_use = Counter(canonical([a, b]) for f in faces for a, b in zip(f, f[1:] + f[:1]))
    points = {(p,) for f in faces for p in f}
    for domain, expected in zip(DOMAINS, (points, edge_use.keys(), faces)):
        assert sorted(map(canonical, actual[domain])) == sorted(map(canonical, expected)), (step, domain)
    assert all(a > 0 for a in mesh['signedAreas']) and abs(mesh['area'] - 12.5) < 1e-4
    assert sum(kind == 'polySplit' for _, kind in data['history']) == step, data['history']
    assert len(data['objectUUID']) == 1
    assert data['sets'].keys() == groups(mode).keys()
    for name, row in data['sets'].items():
        if row['exists']:
            assert row['type'] == 'objectSet' and row['text'] == 'gCharacterSet' and len(row['uuid']) == 1, row
        # Only the initial assignment and untouched island have a prescribed membership.
        if not step or name.startswith('Right'):
            domain, parts = groups(mode)[name]
            assert row['exists'] and len(row['selected']) == len(parts)
            assert sorted(map(canonical, row['geometry'][domain])) == sorted(map(canonical, parts)), name


def comparable(data):
    # ASCII and binary may preserve different formatting, range compression and roundoff.
    return dict(objectUUID=data['objectUUID'], sets={
        name: dict(exists=row['exists'], uuid=row['uuid'],
                   geometry={d: sorted(map(canonical, items)) for d, items in row['geometry'].items()},
                   area=round(row['faceArea'], 5))
        for name, row in data['sets'].items()})


def seed(cmds, om, profile, mode):
    create(cmds, om, mode)
    check(capture(cmds, om, profile, 0, mode), 0, mode)
    for step, stroke in enumerate(STROKES[mode], 1):
        mesh = topology(cmds, om)
        path = profile / f'cut{step}.json'
        invocation = dict(height=stroke[0][1])
        if mode in RECORDED_MODES:
            invocation.update(mode=mode, stroke=stroke)
        write(path, invocation)
        hits = junction_targets(mesh, step) if mode == 'junction' and step > 1 else targets(mesh, stroke)
        invocation['hits'] = hits
        write(path, invocation)
        pairs = [(hit['edge'], hit['fraction']) for hit in hits]
        # Resolve every span on the live mesh, including the straight half after M.
        # A seam hit is inserted once even when it belongs to both panels.
        slots = EDGE_SLOTS[len(stroke)]
        points = [pairs[0]]
        before = expected_faces(mode, step - 1)
        if mode == 'junction':
            invocation['faces'] = []
        for i, (left, right) in enumerate(zip(slots, slots[1:])):
            face, = [j for j, loop in enumerate(mesh['faces'])
                     if all(set(hit['vertices']).issubset(loop) for hit in hits[i:i+2])]
            if mode == 'junction':
                invocation['faces'].append(face)
                write(path, invocation)
                # Before the second cut the lower face is first. Before the third
                # cut it has two children, followed by the still-intact upper face.
                expected = before[2 if step == 3 else 0]
            else:
                expected = before[i if mode in SEAM_MODES else step - 1]
            assert canonical(geometry(mesh)['FACE'][face]) == canonical(expected)
            if right - left == 2:
                points.append((face, *stroke[left + 1]))
            points.append(pairs[i + 1])
        options = dict(ep=points) if len(points) == 2 else dict(insertpoint=points)
        if mode != 'straight':
            invocation.update(options)
        write(path, invocation)
        try:
            invocation['returned'] = cmds.polySplit(OBJECT, subdivision=1, constructionHistory=True, **options)
        except RuntimeError as exc:
            invocation['error'] = str(exc)
            write(path, invocation)
            raise
        write(path, invocation)
        data = capture(cmds, om, profile, step, mode)
        check(data, step, mode)
        for ext, kind in FORMATS.items():
            dest = profile.parent / f'step{step}.{ext}'
            assert not dest.exists()
            cmds.file(rename=dest.as_posix())
            cmds.file(save=True, type=kind, force=True)


def probe(stage, mode):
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
            seed(cmds, om, profile, mode)
        else:
            for step in range(1, len(STROKES[mode]) + 1):
                path = profile.parent / f'step{step}.{stage}'
                cmds.file(path.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False)
                data = capture(cmds, om, profile, step, mode)
                check(data, step, mode)
                assert comparable(data) == comparable(read(profile.parent / 'seed' / f'step{step}.json')), path
        print('MAYA_CUT_MEMBERS_PASS', stage, flush=True)
    finally:
        maya.standalone.uninitialize()


def launch():
    script = Path(__file__).resolve()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mayapy', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    modes = parser.add_mutually_exclusive_group()
    parser.set_defaults(mode='straight')
    for mode in ('bend', *RECORDED_MODES):
        modes.add_argument('--' + mode, dest='mode', action='store_const', const=mode)
    args = parser.parse_args()
    binary = args.mayapy.resolve(strict=True)
    root = args.output.resolve()
    if sys.platform != 'win32' or binary.name.lower() != 'mayapy.exe' or root.is_relative_to(binary.parent):
        parser.error('Provide mayapy.exe and a new directory outside its installation')
    sys.path.insert(0, str(script.parent))
    from axismeld_monitor_runner import run_private

    root.mkdir(parents=True, exist_ok=False)
    result = dict(passed=False, api=API, script=digest(script), stages={}, files={}, observations={})
    steps = range(1, len(STROKES[args.mode]) + 1)
    if args.mode in RECORDED_MODES:
        result.update(mode=args.mode, strokes=STROKES[args.mode])
    if args.mode == 'bend':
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
            if args.mode != 'straight':
                command.append('--' + args.mode)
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
    if sys.argv[1:2] == ['--probe'] and len(sys.argv) >= 3:
        flags = {'--' + mode: mode for mode in STROKES}
        assert not sys.argv[3:] or (len(sys.argv) == 4 and sys.argv[3] in flags)
        probe(sys.argv[2], flags[sys.argv[3]] if sys.argv[3:] else 'straight')
    else:
        launch()
