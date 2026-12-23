# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test straight or bent Knife strokes with Q, undo and redo, then reopen the saved sets offline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--members', action='store_true', help='Also test the cut island and persist per-set evidence')
    path = parser.add_mutually_exclusive_group()
    path.add_argument('--bend', dest='mode', action='store_const', const='bend', help='One three-click stroke')
    path.add_argument('--parallel-bends', dest='mode', action='store_const', const='parallel-bends',
                      help='Two bent strokes on the same original face')
    path.add_argument('--cross-bend', dest='mode', action='store_const', const='cross-bend',
                      help='One five-click stroke crossing the original seam')
    path.add_argument('--mixed-bends', dest='mode', action='store_const', const='mixed-bends',
                      help='Straight, bent and straight strokes on the same original face')
    path.add_argument('--mixed-seam', dest='mode', action='store_const', const='mixed-seam',
                      help='One four-click stroke with a straight segment beyond the seam')
    path.add_argument('--junction', dest='mode', action='store_const', const='junction',
                      help='Reuse the first interior bend as the end and start of two more strokes')
    parser.add_argument('--reopen-from', type=Path,
                        help='Read a copy of an existing trusted fixture in a fresh process without repeating input')
    args = parser.parse_args()
    args.members = args.members or bool(args.mode)
    if sys.platform != 'win32':
        parser.error('Requires the Windows private desktop runner')
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True)
    flags = ['--offline-mode', '--disable-autoexec', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    if args.members:
        flags.extend(['--', '--' + args.mode if args.mode else '--members'])
    result = dict(passed=False, scriptSha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    if args.mode in {'parallel-bends', 'cross-bend', 'mixed-bends', 'mixed-seam', 'junction'}:
        result['mode'] = args.mode
    if args.reopen_from:
        # Keep the original failed sample and its evidence intact. A read-only
        # verification is never reported as a new GUI run.
        original = args.reopen_from.resolve(strict=True)
        required = ['knife.blend', 'protected.json'] + (['user.json'] if args.members else [])
        if args.mode == 'junction':
            required.append('junction.json')
        prior = {}
        for name in required:
            content = (original / name).read_bytes()
            prior[name] = hashlib.sha256(content).hexdigest()
            (root / name).write_bytes(content)
        result['prior'] = prior
        ready = True
    else:
        cmd = [str(exe), '--enable-event-simulate', '--window-geometry', '80', '80', '1680', '980', *flags]
        log = root / 'events.log'
        result.update(run_private(cmd, isolated_environment(root), log))
        data = log.read_bytes()
        sys.stdout.buffer.write(data)
        marker = b'KNIFE_WINDOW_RECORDED' if args.members else b'KNIFE_WINDOW_OK'
        ready = (result['returncode'] == 0 and not result['foreground'] and b'Traceback' not in data and
                 marker in data and (root / 'knife.blend').is_file())
    with exe.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    if ready:
        check = root / 'reopen'
        check.mkdir()
        env = isolated_environment(check)
        env['AXISMELD_KNIFE_INPUT'] = str(root)
        cmd = [str(exe), '--background', '--factory-startup', *flags]
        with (check / 'events.log').open('xb') as stream:
            proc = subprocess.run(cmd, cwd=check, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=90)
        data = (check / 'events.log').read_bytes()
        sys.stdout.buffer.write(data)
        result['reopenCode'] = proc.returncode
        marker = b'KNIFE_REOPEN_RECORDED' if args.members else b'KNIFE_REOPEN_OK'
        result['passed'] = proc.returncode == 0 and marker in data and b'Traceback' not in data
        if args.members and result['passed']:
            folders = [check] if args.reopen_from else [root, check]
            result['differences'] = [entry for folder in folders
                                     for entry in json.loads((folder / 'differences.json').read_text('utf8'))]
            result['passed'] = not result['differences']
    if args.reopen_from:
        result['unchanged'] = all(hashlib.sha256((folder / name).read_bytes()).hexdigest() == expected
                                  for name, expected in prior.items() for folder in (root, original))
        result['passed'] &= result['unchanged']
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
import bmesh
from axismeld import component_sets, menubar_runtime
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector

MODE = sys.argv[-1][2:] if sys.argv[-2:-1] == ['--'] else ''
CROSS = MODE in {'cross-bend', 'mixed-seam'}
MULTI = CROSS or MODE in {'parallel-bends', 'mixed-bends', 'junction'}
BEND = MULTI or MODE == 'bend'
MEMBERS = BEND or sys.argv[-2:] == ['--', '--members']
C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.edit.use_global_undo = True
MAYA = 'AxisMeld_Maya_2026'
KNIFE = 'MESH_OT_knife_tool'
DOMAINS = ('POINT', 'EDGE', 'FACE')
BEND_PATH = ((-3, -.47, 0), (-1.9, .24, 0), (-.5, -.47, 0))
if MODE == 'junction':
    PATHS = (BEND_PATH, ((-1.9, -1.25, 0), BEND_PATH[1]), (BEND_PATH[1], (-1.9, 1.25, 0)))
elif MODE == 'mixed-bends':
    PATHS = (((-3, -.78, 0), (-.5, -.78, 0)),
             ((-3, -.12, 0), (-1.9, .27, 0), (-.5, -.12, 0)),
             ((-3, .79, 0), (-.5, .79, 0)))
elif MODE == 'mixed-seam':
    PATHS = (((-3, -.47, 0), (-2.43, .19, 0), (-1.75, -.16, 0), (-.5, -.47, 0)),)
elif CROSS:
    PATHS = (((-3, -.47, 0), (-2.43, .19, 0), (-1.75, -.16, 0), (-1.08, .37, 0), (-.5, -.47, 0)),)
elif MULTI:
    PATHS = (BEND_PATH, ((-3, .68, 0), (-1.45, .87, 0), (-.5, .68, 0)))
elif BEND:
    PATHS = (BEND_PATH,)
else:
    PATHS = tuple(((-3, y, 0), (-.5, y, 0)) for y in (-.47, .38))
HEIGHTS = tuple(path[0][1] for path in PATHS)
STROKES = len(PATHS)
SEAM = ((-1.75, -1.25, 0), (-1.75, 1.25, 0))
LEFT = ((-3, -1.25, 0), (-.5, -1.25, 0), (-.5, 1.25, 0), (-3, 1.25, 0))
RIGHT = ((.5, -1.25, 0), (3, -1.25, 0), (3, 1.25, 0), (.5, 1.25, 0))


def mesh():
    assert C.mode == 'EDIT_MESH' and C.edit_object.name == 'TwoPlates'
    return bmesh.from_edit_mesh(C.edit_object.data)


def vertices(e):
    return e.verts if hasattr(e, 'verts') else (e,)


def key(e):
    return tuple(sorted(tuple(round(n, 5) for n in v.co) for v in vertices(e)))


def snapshot():
    bm = mesh()
    return (tuple(C.tool_settings.mesh_select_mode),
            *(sorted((key(e), e.select, e.hide) for e in seq) for seq in (bm.verts, bm.edges, bm.faces)))


def protected():
    bm = mesh()
    fields = []
    for seq, layers, vector in ((bm.verts, bm.verts.layers.float_vector, True),
                                (bm.edges, bm.edges.layers.int, False), (bm.faces, bm.faces.layers.int, False)):
        names = sorted(n for n in layers.keys() if n.startswith('.axm_'))
        assert names
        values = sorted((key(e), [tuple(e[layers[n]]) if vector else e[layers[n]] for n in names])
                        for e in seq if all(v.co.x > 0 for v in vertices(e)))
        fields.append((names, values))
    return json.dumps((getattr(C.edit_object, component_sets.DIRECTORY), fields), separators=(',', ':'))


def act(action, domain):
    params = dict(action=action, source=menubar_runtime.source_token(C))
    name = 'Island ' + domain
    if action == 'CREATE':
        params['name'] = name
    else:
        params['token'], = [t for t, label, d in component_sets.rows(C) if label == name and domain == d]
    status = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', True, **params)
    assert status == {'FINISHED'}, (params, status)


def recall(saved):
    assert len(component_sets.rows(C)) == 3
    for d, domain in enumerate(DOMAINS):
        act('SELECT', domain)
        assert tuple(C.tool_settings.mesh_select_mode) == tuple(i == d for i in range(3))
        bm = mesh()
        wanted = set(RIGHT[:2**d])
        for seq, count in zip((bm.verts, bm.edges, bm.faces), ((1, 0, 0), (2, 1, 0), (4, 4, 1))[d]):
            actual = [key(e) for e in seq if e.select]
            assert len(actual) == count and all(set(k) <= wanted for k in actual), (domain, actual)
        assert protected() == saved
    print('RECALLED', DOMAINS, flush=True)


# This optional oracle describes geometric descendants, not Maya behavior.
# Coordinates identify expected answers in this synthetic asset only.
CUT = {'Left corners': 'POINT', 'Left side': 'EDGE', 'Bottom': 'EDGE', 'Left plate': 'FACE'}
if CROSS:
    CUT.update({'Seam ends': 'POINT', 'Seam': 'EDGE', 'Panel A': 'FACE', 'Panel B': 'FACE'})
SETS = {**{'Island ' + d: d for d in DOMAINS}, **CUT}
ART = ('ArtistPoint', 'ArtistEdge', 'ArtistFace')
MISMATCH = []


def ring(face):
    coords = [key(v)[0] for v in face.verts]
    return min(tuple(coords[i:] + coords[:i]) for i in range(len(coords)))


def faces_and_edges(coords):
    return [tuple(sorted(pair)) for pair in zip(coords, coords[1:] + coords[:1])]


def user_fields():
    bm = mesh()
    data = C.edit_object.data
    fields = {}
    for name, seq in zip(ART, (bm.verts, bm.edges, bm.faces)):
        layer = seq.layers.int[name]
        fields[name] = sorted((key(e), e[layer]) for e in seq)
    fields['active'] = getattr(data.attributes.active, 'name', None)
    return fields


def cursor():
    bm = mesh()
    return dict(object=C.view_layer.objects.active.name, mode=tuple(C.tool_settings.mesh_select_mode),
                history=[key(e) for e in bm.select_history], face=key(bm.faces.active) if bm.faces.active else None,
                selected={d: sorted(key(e) for e in seq if e.select)
                          for d, seq in zip(DOMAINS, (bm.verts, bm.edges, bm.faces))})


def signed_area(loop):
    return .5 * sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(loop, loop[1:] + loop[:1]))


def bend_evidence(bm):
    # Observe all actual system layers, including values on the interior
    # vertex and both face descendants. Never infer membership from these.
    layers = {}
    for seq, fields, vector in ((bm.verts, bm.verts.layers.float_vector, True),
                                (bm.edges, bm.edges.layers.int, False), (bm.faces, bm.faces.layers.int, False)):
        for name in sorted(fields.keys()):
            if name.startswith('.axm_'):
                layer = fields[name]
                layers[name] = sorted((key(e), tuple(e[layer]) if vector else e[layer]) for e in seq)
    interior = [dict(point=key(v)[0], adjacent=sorted(key(e.other_vert(v))[0] for e in v.link_edges),
                     faces=sorted(ring(f) for f in v.link_faces)) for v in bm.verts if not v.is_boundary]
    return dict(interior=interior, layers=layers, signedAreas=sorted((ring(f), signed_area(ring(f))) for f in bm.faces))


def bent_plates(bm):
    inner, = [v for v in bm.verts if not v.is_boundary]
    assert len(inner.link_edges) == len(inner.link_faces) == 2
    assert all(len(e.link_faces) == 2 and e.other_vert(inner).is_boundary for e in inner.link_edges)
    start, end = sorted(key(e.other_vert(inner))[0] for e in inner.link_edges)
    middle = key(inner)[0]
    for actual, target in zip((start, middle, end), BEND_PATH):
        assert (Vector(actual) - Vector(target)).length < .025, (actual, target)
    assert abs(start[0] + 3) < 1e-5 and abs(end[0] + .5) < 1e-5
    assert all(abs(v.co.z) < 1e-5 for v in bm.verts)
    bottom = (LEFT[0], LEFT[1], end, middle, start)
    top = (start, middle, end, LEFT[2], LEFT[3])
    # The lower plate is convex and the upper one has a reflex angle at
    # the bend. Check signed area independently of native triangulation.
    for loop, wanted, reflex in ((bottom, 2.8375, 0), (top, 3.4125, 1)):
        face, = [f for f in bm.faces if ring(f) == loop]
        turns = [signed_area((loop[i-1], loop[i], loop[(i+1) % 5])) for i in range(5)]
        assert sum(t < 0 for t in turns) == reflex and all(abs(t) > 1e-4 for t in turns)
        area = signed_area(loop)
        assert abs(area - wanted) < .09 and abs(face.calc_area() - area) < 1e-4, (area, wanted)
    return [bottom, top]


def stroke_members(bm, count):
    # Match synthetic clicks once, then compare every oriented loop and its boundary.
    # An internal seam point must be shared by both panels, never two coincident points.
    a, b, c, d = LEFT
    originals = LEFT + RIGHT + (SEAM if CROSS else ())
    new = [v for v in bm.verts if key(v)[0] not in originals]
    paths = []
    for path in PATHS[:count]:
        hits = []
        for target in path:
            if MODE == 'junction' and paths and target == BEND_PATH[1]:
                # The first click at I already consumed its unique matching vertex.
                hits.append(paths[0][1])
                continue
            hit, = [v for v in new if (v.co - Vector(target)).length < .025]
            new.remove(hit)
            hits.append(key(hit)[0])
        paths.append(hits)
    assert not new and all(abs(v.co.z) < 1e-5 for v in bm.verts)

    def faces(loops):
        return sorted(tuple(sorted(loop)) for loop in loops)

    def edges(*pairs):
        return sorted(tuple(sorted(pair)) for pair in pairs)

    extra = {}
    bottom = [LEFT[:2]]
    side = [(a, d)]
    if CROSS:
        e, f = SEAM
        bottom = edges((a, e), (e, b))
        panel_a, panel_b = [(a, e, f, d)], [(e, b, c, f)]
        seam = [SEAM]
        if count:
            if MODE == 'mixed-seam':
                (p, i, m, q), = paths
                panel_b = [(e, b, q, m), (m, q, c, f)]
            else:
                (p, i, m, j, q), = paths
                panel_b = [(e, b, q, j, m), (m, j, q, c, f)]
            panel_a = [(a, e, m, i, p), (p, i, m, f, d)]
            seam = edges((e, m), (m, f))
            side = edges((a, p), (p, d))
            middle, = [v for v in bm.verts if key(v)[0] == m]
            assert len(middle.link_edges) == len(middle.link_faces) == 4
        plates = panel_a + panel_b
        extra = {'Seam ends': [(e,), (f,)], 'Seam': seam, 'Panel A': faces(panel_a), 'Panel B': faces(panel_b)}
    elif MODE == 'junction' and count:
        p, i, q = paths[0]
        assert p[0] == a[0] and q[0] == b[0]
        side = edges((a, p), (p, d))
        plates = [(a, b, q, i, p), (p, i, q, c, d)]
        if count >= 2:
            low, _ = paths[1]
            assert low[1] == a[1]
            bottom = edges((a, low), (low, b))
            plates[:1] = [(a, low, i, p), (low, b, q, i)]
        if count == 3:
            _, high = paths[2]
            assert high[1] == c[1]
            plates[2:] = [(p, i, high, d), (i, q, c, high)]
    elif MODE == 'mixed-bends':
        # The first cut still uses the original straight-stroke checks.
        assert count in (2, 3)
        p, q = paths[0]
        r, i, s = paths[1]
        plates = [(a, b, q, p), (p, q, s, i, r), (r, i, s, c, d)]
        side = edges((a, p), (p, r), (r, d))
        if count == 3:
            t, u = paths[2]
            plates[2:] = [(r, i, s, u, t), (t, u, c, d)]
            side = edges((a, p), (p, r), (r, t), (t, d))
    else:
        plates = [LEFT]
        if count:
            p, i, q = paths[0]
            side = edges((a, p), (p, d))
            plates = [(a, b, q, i, p), (p, i, q, c, d)]
        if count == 2:
            r, j, s = paths[1]
            side = edges((a, p), (p, r), (r, d))
            plates[1:] = [(p, i, q, s, j, r), (r, j, s, c, d)]

    loops = [*plates, RIGHT]
    expected = sorted(min(loop[k:] + loop[:k] for k in range(len(loop))) for loop in loops)
    assert sorted(ring(f) for f in bm.faces) == expected
    assert sorted(key(e) for e in bm.edges) == sorted({pair for loop in loops for pair in faces_and_edges(loop)})
    assert sorted(key(v)[0] for v in bm.verts) == sorted({v for loop in loops for v in loop})
    assert all(f.normal.z > .999 and f.calc_area() > 0 and
               abs(f.calc_area() - signed_area(ring(f))) < 1e-4 for f in bm.faces)
    return {
        'Island POINT': [(RIGHT[0],)], 'Island EDGE': [RIGHT[:2]], 'Island FACE': faces([RIGHT]),
        'Left corners': sorted((v,) for v in LEFT), 'Left side': side, 'Bottom': bottom,
        'Left plate': faces(plates), **extra,
    }


def multi_stage(count):
    return MULTI and (MODE != 'mixed-bends' or count >= 2)


def oracle(count):
    bm = mesh()
    if multi_stage(count):
        return stroke_members(bm, count)
    spans = sorted((key(e) for e in bm.edges if len(e.link_faces) == 2), key=lambda pair: pair[0][1])
    if MODE == 'bend' and count:
        assert len(spans) == 2
        plates = bent_plates(bm)
    else:
        assert len(spans) == count
        levels = [LEFT[:2], *spans, (LEFT[3], LEFT[2])]
        plates = [(a, b, d, c) for (a, b), (c, d) in zip(levels, levels[1:])]
    loops = [*plates, RIGHT]
    assert sorted(ring(f) for f in bm.faces) == sorted(loops)
    assert sorted(key(e) for e in bm.edges) == sorted({pair for loop in loops for pair in faces_and_edges(loop)})
    assert sorted(key(v)[0] for v in bm.verts) == sorted({v for loop in loops for v in loop})
    assert all(f.normal.z > .999 and f.calc_area() > 0 for f in bm.faces)
    return {
        'Island POINT': [(RIGHT[0],)], 'Island EDGE': [RIGHT[:2]], 'Island FACE': [tuple(sorted(RIGHT))],
        'Left corners': sorted((v,) for v in LEFT),
        'Left side': sorted((loop[0], loop[-1]) for loop in plates),
        'Bottom': [LEFT[:2]], 'Left plate': sorted(tuple(sorted(loop)) for loop in plates),
    }


def closure(domain, expected):
    # Blender flushes edges between selected points, and fully bounded faces.
    bm = mesh()
    points = {(v,) for item in expected for v in item}
    edges = set(expected) if domain == 'EDGE' else set()
    if domain == 'POINT':
        edges = {key(e) for e in bm.edges if all(key(v) in points for v in e.verts)}
    if domain == 'FACE':
        edges = {key(e) for f in bm.faces if key(f) in expected for e in f.edges}
    faces = {key(f) for f in bm.faces if all(key(e) in edges for e in f.edges)}
    return dict(POINT=sorted(points), EDGE=sorted(edges), FACE=sorted(faces))


def record(stage, entry):
    if MULTI:
        entry = dict(mode=MODE, **entry)
    with (ROOT / 'members.jsonl').open('a', encoding='utf8') as log:
        log.write(json.dumps(dict(stage=stage, **entry), ensure_ascii=False) + '\n')


def audit(stage, count, saved, *, invoke=False):
    bm = mesh()
    fields = user_fields()
    before = cursor()
    state = snapshot()
    record(stage, dict(count=count, user=fields, selection=before, geometry=state,
                       faces=sorted((ring(f), f.calc_area()) for f in bm.faces),
                       cuts=sorted(key(e) for e in bm.edges if len(e.link_faces) == 2)))
    if BEND:
        record(stage, bend_evidence(bm))
    expected = oracle(count)
    rows = component_sets.rows(C)
    assert len(rows) == len(SETS) and {n: d for _, n, d in rows} == SETS, rows
    assert fields['active'] == ART[0] and before['object'] == 'TwoPlates'
    assert protected() == saved
    for token, name, domain in rows:
        wanted = expected[name]
        item = dict(token=token, name=name, domain=domain, expected=wanted)
        if MULTI:
            item['expectedClosure'] = closure(domain, wanted)
        try:
            parts = component_sets.members(C, token)
            actual = {}
            for d, indices in parts[C.edit_object].items():
                seq = (bm.verts, bm.edges, bm.faces)[DOMAINS.index(d)]
                seq.ensure_lookup_table()
                actual[d] = sorted(key(seq[i]) for i in indices)
            item['resolved'] = actual
            correct = len(parts) == 1 and actual == {domain: wanted}
        except ValueError as exc:
            item['rejected'] = str(exc)
            correct = False
        except (KeyError, IndexError, RuntimeError) as exc:
            if not MULTI:
                raise
            item['error'] = repr(exc)
            correct = False
        assert cursor() == before and snapshot() == state and user_fields() == fields and protected() == saved
        if BEND:
            item['outcome'] = 'exact' if correct else ('rejected' if 'rejected' in item else 'wrong-members')
        if MULTI:
            if 'error' in item:
                item['outcome'] = 'resolve-error'
            elif 'rejected' in item:
                item['outcome'] = 'safe-rejection'
        record(stage, dict(**item, correct=correct))
        if not correct:
            MISMATCH.append((stage, name, item.get('outcome', 'resolve')))
    if not invoke:
        return
    for token, name, domain in rows:
        previous = cursor()
        error = None
        try:
            status = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', True, action='SELECT', token=token,
                                                    source=menubar_runtime.source_token(C))
        except RuntimeError as exc:
            if not MULTI:
                raise
            error = str(exc)
            status = {'ERROR'}
        after = cursor()
        wanted = closure(domain, expected[name])
        correct = (status == {'FINISHED'} and after['selected'] == wanted and
                   after['mode'] == tuple(d == domain for d in DOMAINS) and
                   after['history'] and after['history'][-1] in expected[name] and
                   after['face'] == (after['history'][-1] if domain == 'FACE' else None))
        report = dict(name=name, status=sorted(status), selection=after, expectedClosure=wanted,
                      correct=bool(correct))
        if BEND:
            if error is not None:
                report['error'] = error
                outcome = 'operator-error' if previous == after else 'operator-error-changed-selection'
            elif status == {'CANCELLED'}:
                outcome = 'safe-rejection' if previous == after else 'rejection-changed-selection'
            elif after['selected'] != wanted:
                outcome = 'wrong-selection'
            else:
                outcome = 'exact' if correct else 'wrong-mode-or-active'
            report.update(outcome=outcome, before=previous)
        record(stage, report)
        if not BEND and status == {'CANCELLED'}:
            assert after == previous, (stage, name, 'rejection changed selection')
        assert protected() == saved and user_fields() == fields
        if not correct:
            MISMATCH.append((stage, name, report.get('outcome', 'select')))


def create_cut_sets():
    for name, domain in CUT.items():
        C.tool_settings.mesh_select_mode = tuple(d == domain for d in DOMAINS)
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = mesh()
        seq = (bm.verts, bm.edges, bm.faces)[DOMAINS.index(domain)]
        wanted = oracle(0)[name]
        for elem in seq:
            if key(elem) in wanted:
                elem.select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(C.edit_object.data, destructive=False)
        assert cursor()['selected'][domain] == wanted
        assert bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', True, action='CREATE', name=name,
                                              source=menubar_runtime.source_token(C)) == {'FINISHED'}


def compare_fields(current, baseline):
    for name in ART:
        source = dict(baseline[name])
        retained = {k: v for k, v in current[name] if k in source}
        assert retained and all(source[k] == v for k, v in retained.items()), name
        if name == ART[0]:
            assert retained == source
        assert all(k in retained for k in source if all(p[0] > 0 for p in k))


def outcome():
    (ROOT / 'differences.json').write_text(json.dumps(MISMATCH, indent=2), encoding='utf8')
    print('MEMBER_DIFFERENCES', MISMATCH, flush=True)


def prepare():
    obj = C.object
    assert obj.type == 'MESH' and C.mode == 'OBJECT'
    obj.name = 'TwoPlates'
    obj.data.clear_geometry()
    if CROSS:
        obj.data.from_pydata(LEFT + RIGHT + SEAM, [], [(0, 8, 9, 3), (8, 1, 2, 9), (4, 5, 6, 7)])
    else:
        obj.data.from_pydata(LEFT + RIGHT, [], [(0, 1, 2, 3), (4, 5, 6, 7)])
    obj.data.update()
    if MEMBERS:
        for offset, (domain, name) in enumerate(zip(DOMAINS, ART), 1):
            layer = obj.data.attributes.new(name, 'INT', domain)
            for index, item in enumerate(layer.data):
                item.value = 100 * offset + index
        obj.data.attributes.active = obj.data.attributes[ART[0]]
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    if MEMBERS:
        original = user_fields()
    for d, domain in enumerate(DOMAINS):
        C.tool_settings.mesh_select_mode = tuple(i == d for i in range(3))
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = mesh()
        target, = [e for e in (bm.verts, bm.edges, bm.faces)[d] if key(e) == tuple(sorted(RIGHT[:2**d]))]
        target.select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(obj.data, destructive=False)
        act('CREATE', domain)
    if MEMBERS:
        create_cut_sets()
        assert user_fields() == original
    saved = protected()
    if MEMBERS:
        audit('before', 0, saved, invoke=True)
        C.tool_settings.mesh_select_mode = (False, False, True)
    else:
        recall(saved)
    bpy.ops.mesh.select_all(action='SELECT')
    return saved


def junction_point(bm, count):
    # Retain only the exact float coordinates across edit operations and undo.
    # A second nearby vertex or two disconnected cuts cannot satisfy the fan.
    center, = [v for v in bm.verts if not v.is_boundary]
    assert (center.co - Vector(BEND_PATH[1])).length < .025
    assert len(center.link_edges) == len(center.link_faces) == count + 1
    assert all(e.is_manifold and e.is_contiguous and e.other_vert(center).is_boundary
               for e in center.link_edges)
    point = tuple(center.co)
    path = (ROOT.parent if bpy.app.background else ROOT) / 'junction.json'
    if not bpy.app.background and count == 1 and not path.exists():
        path.write_text(json.dumps(point), encoding='utf8')
    assert point == tuple(json.loads(path.read_text('utf8'))), ('Moved junction', point)
    return point


def check(count, saved):
    bm = mesh()
    size = (len(bm.verts), len(bm.edges), len(bm.faces))
    print('GEOMETRY', count, size, [key(e) for e in bm.edges if len(e.link_faces) == 2], flush=True)
    if MULTI:
        record('geometry', dict(size=size, count=count, paths=PATHS[:count], **bend_evidence(bm)))
    if multi_stage(count):
        sizes = {
            'junction': ((8, 8, 2), (11, 12, 3), (12, 14, 4), (13, 16, 5)),
            'parallel-bends': ((8, 8, 2), (11, 12, 3), (14, 16, 4)),
            'cross-bend': ((10, 11, 3), (15, 18, 5)),
            'mixed-bends': ((8, 8, 2), (10, 11, 3), (13, 15, 4), (15, 18, 5)),
            'mixed-seam': ((10, 11, 3), (14, 17, 5)),
        }[MODE]
        assert size == sizes[count], (size, sizes[count])
        if MODE == 'junction' and count:
            junction_point(bm, count)
        assert abs(sum(f.calc_area() for f in bm.faces) - 12.5) < 1e-4
        assert protected() == saved
        return
    if MODE == 'bend' and count:
        record('geometry', dict(size=size, **bend_evidence(bm)))
        assert count == 1 and size == (11, 12, 3)
        assert sorted(len(f.verts) for f in bm.faces) == [4, 5, 5]
        assert abs(sum(f.calc_area() for f in bm.faces) - 12.5) < 1e-4
        assert protected() == saved
        return
    assert size == (8 + 2*count, 8 + 3*count, 2 + count)
    assert all(len(f.verts) == 4 for f in bm.faces)
    assert abs(sum(f.calc_area() for f in bm.faces) - 12.5) < 1e-4
    spans = sorted((key(e) for e in bm.edges if len(e.link_faces) == 2), key=lambda pair: pair[0][1])
    assert len(spans) == count
    for y, endpoints in zip(HEIGHTS, spans):
        assert all((Vector(point) - Vector((x, y, 0))).length < .025
                   for point, x in zip(endpoints, (-3, -.5))), endpoints
    assert protected() == saved


def reopen():
    root = Path(os.environ['AXISMELD_KNIFE_INPUT']).resolve()
    assert ROOT.parent == root
    saved = (root / 'protected.json').read_text('utf8')
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(MAYA, 'keyconfig'))
    assert bpy.ops.wm.open_mainfile(filepath=str(root / 'knife.blend'), load_ui=False) == {'FINISHED'}
    win = C.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(window=win, area=area, region=region):
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        check(STROKES, saved)
        if MEMBERS:
            audit('reopen', STROKES, saved, invoke=True)
            fields = json.loads((root / 'user.json').read_text('utf8'))
            assert json.loads(json.dumps(user_fields())) == fields
            outcome()
        else:
            recall(saved)
    print('KNIFE_REOPEN_RECORDED' if MEMBERS else 'KNIFE_REOPEN_OK', flush=True)


def settle(count=6):
    for _ in range(count):
        yield


def suite():
    assert os.environ.get("AXISMELD_TEST_DESKTOP")
    win = bpy.context.window
    wm = bpy.context.window_manager
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    pointer = [region.x + region.width // 2, region.y + region.height // 2]

    def preset(name):
        path = next(Path(p) / (name + '.py') for p in bpy.utils.preset_paths('keyconfig')
                    if (Path(p) / (name + '.py')).exists())
        assert bpy.utils.keyconfig_set(str(path))
        yield from settle(12)
        assert wm.keyconfigs.active.name == name

    def override():
        return bpy.context.temp_override(window=win, area=area, region=region)

    def event(key, value='PRESS', **mods):
        win.event_simulate(type=key, value=value, x=pointer[0], y=pointer[1], **mods)

    def tap(key, *, ctrl=False, shift=False):
        # Queue press + release together: a switch may not depend on a later frame.
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        if len(key) == 1 and not ctrl:
            event(key, shift=shift, unicode=key if shift else key.lower())
        else:
            event(key, ctrl=ctrl, shift=shift)
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from settle()

    def move(x, y):
        pixel = location_3d_to_region_2d(region, region.data, Vector((x, y, 0)))
        assert pixel is not None and 0 < pixel.x < region.width and 0 < pixel.y < region.height
        pointer[:] = region.x + round(pixel.x), region.y + round(pixel.y)
        event('MOUSEMOVE', 'NOTHING')
        yield from settle(3)

    def expect(tool, modal=False):
        current = win.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname
        owners = [op.bl_idname for op in win.modal_operators]
        print('TOOL', current, owners, pointer, flush=True)
        assert current == 'builtin.' + tool and owners == ([KNIFE] if modal else []), (current, owners)

    yield from preset(MAYA)
    with override():
        C.workspace['axismeld_maya_layout'] = 1
        saved = prepare()
        (ROOT / 'protected.json').write_text(saved, encoding='utf8')
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
        area.spaces.active.show_gizmo = False
        region.data.view_rotation = Quaternion((1, 0, 0, 0))
        region.data.view_location = Vector((0, 0, 0))
        region.data.view_distance = 10
        region.data.view_perspective = 'ORTHO'
    yield from settle(10)
    expect('select_box')
    check(0, saved)
    states = [snapshot()]
    if MEMBERS:
        fields = [user_fields()]
        with override():
            audit('ready', 0, saved)
    with override():
        assert bpy.ops.ed.undo_push(message='Before Knife strokes') == {'FINISHED'}
    for index, y in enumerate(HEIGHTS, start=1):
        print('STROKE', index, y, flush=True)
        yield from move(-1.75, y)
        yield from tap('X', ctrl=True, shift=True)
        expect('knife')
        points = PATHS[index-1]
        if MODE == 'junction' and index > 1:
            # Project the actual previous hit, not the idealized first cursor target.
            center = junction_point(mesh(), index - 1)
            points = tuple(center if point == BEND_PATH[1] else point for point in points)
            print('JUNCTION_SNAP', index, center, flush=True)
        for x, height, _ in points:
            yield from move(x, height)
            event('LEFTMOUSE')
            yield from settle(2)
            event('LEFTMOUSE', 'RELEASE')
            yield from settle(3)
            expect('knife', True)
        yield from move(-1.75, y+.3)
        assert snapshot() == states[-1], 'Preview changed geometry'
        if MEMBERS:
            assert user_fields() == fields[-1] and protected() == saved
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / f'preview-{index}.png')) == {'FINISHED'}
        yield from tap('Q')
        expect('select_box')
        check(index, saved)
        states.append(snapshot())
        if MEMBERS:
            with override():
                audit(f'cut-{index}', index, saved)
            fields.append(user_fields())
            compare_fields(fields[-1], fields[0])
    for index in reversed(range(STROKES)):
        yield from tap('Z', ctrl=True)
        assert not win.modal_operators
        check(index, saved)
        assert snapshot() == states[index], ('Undo', index)
        if MEMBERS:
            with override():
                audit(f'undo-{index}', index, saved)
            assert user_fields() == fields[index]
    for index in range(1, STROKES + 1):
        with override():
            assert bpy.ops.ed.redo() == {'FINISHED'}
        yield from settle()
        check(index, saved)
        assert snapshot() == states[index], ('Redo', index)
        if MEMBERS:
            with override():
                audit(f'redo-{index}', index, saved, invoke=index == STROKES)
            assert user_fields() == fields[index]
    with override():
        if MEMBERS:
            (ROOT / 'user.json').write_text(json.dumps(user_fields()), encoding='utf8')
            outcome()
        else:
            recall(saved)
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        assert bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'knife.blend')) == {'FINISHED'}
    print('KNIFE_WINDOW_RECORDED' if MEMBERS else 'KNIFE_WINDOW_OK', flush=True)


def run():
    steps = suite()

    def tick():
        try:
            next(steps)
            return .03
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except BaseException:
            traceback.print_exc()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)
        return None

    bpy.app.timers.register(tick, first_interval=1)


if bpy.app.background:
    reopen()
else:
    run()
