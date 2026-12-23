# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Benchmark shared component evidence and compare native cuts on a synthetic hard-surface asset."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, binary=digest(binary), script=digest(Path(__file__)), files={}, stages={})
    for stage in ('create', 'edit', 'verify', 'cuts'):
        work = root / stage
        work.mkdir()
        cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '1', '--python-exit-code', '1', '--python', str(Path(__file__).resolve()), '--', stage]
        log = work / 'events.log'
        with log.open('xb') as stream:
            process = subprocess.run(cmd, env=isolated_environment(work), cwd=work, stdout=stream,
                                     stderr=subprocess.STDOUT, timeout=240)
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2400:])
        for path in root.glob('*.blend'):
            value = digest(path)
            assert report['files'].setdefault(path.name, value) == value, path
        if (process.returncode or b'PRODUCTION_PASS' not in data or b'Traceback' in data or
                b'Not freed memory blocks' in data):
            write(root / 'result.json', report)
            raise SystemExit(1)
        info = read(work / 'checks.json')
        modules = info.pop('modules')
        assert report.setdefault('modules', modules) == modules
        report['stages'][stage] = info
        write(root / 'result.json', report)
    report['passed'] = True
    write(root / 'result.json', report)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import (component_cleanup, component_collapse, component_evidence, component_extrusion,
                      component_local, component_merge, component_sets, component_tracking, menubar_runtime,
                      set_management)
from bl_ui import space_axismeld_menubar

C = bpy.context
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
ROOT = WORK.parent
STAGE = sys.argv[-1]
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
C.preferences.use_preferences_save = False
MODULES = (component_cleanup, component_collapse, component_evidence, component_extrusion, component_local,
           component_merge, component_sets, component_tracking, menubar_runtime, set_management,
           space_axismeld_menubar)
INFO = dict(modules={m.__name__: digest(Path(m.__file__)) for m in MODULES})
DOMAINS = ('POINT', 'EDGE', 'FACE')
START = time.perf_counter()
CONTROL = 'control.blend'
MARKED = 'sets.blend'
CLEAN = 'clean.blend'


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}


def save(name):
    path = ROOT / name
    assert not path.exists() and C.mode == 'OBJECT'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=False) == {'FINISHED'}


def load(name):
    assert bpy.ops.wm.open_mainfile(filepath=str(ROOT / name), load_ui=False) == {'FINISHED'}
    assert C.active_object.name == 'Plate' and C.mode == 'OBJECT'


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def asset():
    obj = C.active_object
    data = obj.data
    return dict(size=[len(data.vertices), len(data.edges), len(data.polygons), len(data.loops)],
                vertices=fingerprint([tuple(v.co) for v in data.vertices]),
                edges=fingerprint([tuple(e.vertices) for e in data.edges]),
                faces=fingerprint([tuple(f.vertices) for f in data.polygons]),
                sharp=fingerprint([e.use_edge_sharp for e in data.edges]),
                seams=fingerprint([e.use_seam for e in data.edges]),
                smooth=fingerprint([f.use_smooth for f in data.polygons]),
                uv={uv.name: [uv.active_render, fingerprint([tuple(v.vector) for v in uv.uv])]
                    for uv in data.uv_layers}, activeUV=data.uv_layers.active.name,
                slots=[[m.name, list(m.diffuse_color)] for m in data.materials],
                materials=fingerprint([f.material_index for f in data.polygons]),
                groups=[g.name for g in obj.vertex_groups],
                weights=fingerprint([[(g.group, g.weight) for g in v.groups] for v in data.vertices]),
                keys={k.name: [k.value, k.relative_key.name, fingerprint([tuple(p.co) for p in k.data])]
                      for k in data.shape_keys.key_blocks},
                modifiers=[[m.name, m.type, m.show_viewport, m.show_render, getattr(m, 'levels', None),
                            list(m.use_axis) if m.type == 'MIRROR' else None] for m in obj.modifiers],
                user=[obj['axismeld_component_sets'], data['plate_code']],
                paint=fingerprint([i.value for i in data.attributes['finish_id'].data]))


def tracking():
    rows = {}
    for a in C.active_object.data.attributes:
        if a.name.startswith('.axm_'):
            vector = a.data_type == 'FLOAT_VECTOR'
            assert vector or a.data_type == 'INT'
            rows[a.name] = [a.domain, a.data_type, len(a.data) * (12 if vector else 4),
                            fingerprint([tuple(v.vector) if vector else v.value for v in a.data])]
    return rows


def plate():
    # Form a closed shell by bridging the top grid's unpaired directed edges to the underside.
    holes = [(6, 3), (6, 9), (20, 3), (20, 9)]
    points, faces, indices, boundary = [], [], {}, set()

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
            faces.append([index(*xy, 1) for xy in ring])
            faces.append([index(*xy, 0) for xy in reversed(ring)])
            for a, b in zip(ring, ring[1:] + ring[:1]):
                if (b, a) in boundary:
                    boundary.remove((b, a))
                else:
                    boundary.add((a, b))
    for a, b in sorted(boundary):
        faces.append([index(*a, 1), index(*a, 0), index(*b, 0), index(*b, 1)])
    data = bpy.data.meshes.new('Perforated')
    data.from_pydata(points, [], faces)
    bm = bmesh.new()
    bm.from_mesh(data)
    bm.normal_update()
    rims = [e for e in bm.edges if e.verts[0].co.z == e.verts[1].co.z and
            any(abs(f.normal.z) < .01 for f in e.link_faces)]
    assert len(rims) == 2 * len(boundary)
    bmesh.ops.bevel(bm, geom=rims, offset=.09, segments=2, affect='EDGES')
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert len(bm.verts) - len(bm.edges) + len(bm.faces) == -6
    bm.to_mesh(data)
    bm.free()
    obj = bpy.data.objects.new('Plate', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    C.view_layer.objects.active = obj
    obj.select_set(True)
    obj['axismeld_component_sets'] = 'User-owned metadata'
    data['plate_code'] = 'P04'
    for i, label in enumerate(('Alloy', 'Rim', 'Coating')):
        mat = bpy.data.materials.new(label)
        mat.diffuse_color = (.2 + .25 * i, .4, .6, 1)
        data.materials.append(mat)
    finish = data.attributes.new('finish_id', 'INT', 'FACE')
    for f in data.polygons:
        f.material_index = 2 if f.normal.z > .99 else int(abs(f.normal.z) > .01)
        f.use_smooth = f.material_index == 1
        finish.data[f.index].value = 12 + f.material_index
    for e in data.edges:
        e.use_seam = e.index % 13 == 0
        e.use_edge_sharp = e.index % 5 == 0
    for name, offset in (('Surface', 0), ('Bake', .125)):
        uv = data.uv_layers.new(name=name)
        for loop in data.loops:
            x, y, z = data.vertices[loop.vertex_index].co
            uv.uv[loop.index].vector = (x / 32 + offset, (y + z) / 16)
    for name, side in (('Mount', True), ('Flex', False)):
        group = obj.vertex_groups.new(name=name)
        group.add([v.index for v in data.vertices if (v.co.x < 13) == side], .75, 'REPLACE')
    obj.shape_key_add(name='Basis')
    flex = obj.shape_key_add(name='Flex')
    for v in flex.data:
        v.co.z += .08 * math.sin(v.co.y / 4)
    flex.value = .35
    obj.active_shape_key_index = 0
    obj.modifiers.new('Symmetry', 'MIRROR')
    obj.modifiers.new('Finish', 'SUBSURF').levels = 1
    mode('EDIT')
    mode('OBJECT')
    assert data.uv_layers.active and len(data.uv_layers) == 2 and len(data.materials) == 3
    assert any(e.use_edge_sharp for e in data.edges) and any(e.use_seam for e in data.edges)
    assert not tracking()



def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def elements(domain):
    bm = mesh()
    return (bm.verts, bm.edges, bm.faces)[DOMAINS.index(domain)]


def key(item):
    verts = (item,) if isinstance(item, bmesh.types.BMVert) else item.verts
    return tuple(sorted(tuple(v.co) for v in verts))


def target(domain, x=12, y=5):
    return tuple(sorted(((x, y, 1), (x + 1, y, 1), (x, y + 1, 1),
                         (x + 1, y + 1, 1))[:1 << DOMAINS.index(domain)]))


def groups():
    for x in range(10, 14):
        for y in range(4, 7):
            for domain in DOMAINS:
                yield f'{domain}-{x}-{y}', domain, target(domain, x, y)


def selected(domain):
    return sorted(key(e) for e in elements(domain) if e.select)


def pick(domain, *items):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(d == domain for d in DOMAINS)
    chosen = [e for e in elements(domain) if key(e) in items]
    assert len(chosen) == len(items), (domain, items, len(chosen))
    for item in chosen:
        item.select_set(True)
    mesh().select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False, loop_triangles=False)


def act(verb, token='', name=''):
    return bpy.ops.mesh.axismeld_component_set(action=verb, name=name, token=token, source=menubar_runtime.source_token(C))


def tokens():
    return {name: token for token, name, domain in component_sets.rows(C)}


def assert_selection(domain, expected):
    assert tuple(C.tool_settings.mesh_select_mode) == tuple(d == domain for d in DOMAINS)
    assert selected(domain) == sorted(expected), (domain, selected(domain)[:3], expected)


def recall_all(lookup):
    for name, domain, expected in groups():
        if name in lookup:
            assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
            assert act('SELECT', lookup[name]) == {'FINISHED'}, name
            assert_selection(domain, [expected])


def diff(a, b):
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def compare(expected):
    current = asset()
    assert current == expected, diff(current, expected)


def memory(layers, count):
    base = [v[2] for k, v in layers.items() if k.endswith('_p') or k.endswith('_w')]
    assert len(base) == 2 and len(layers) == 2 + count * 2 // 3
    raw = sum(v[2] for v in layers.values())
    saved = sum(base) * (count - 1)
    return dict(sets=count, layers=len(layers), rawBytes=raw, savedBytes=saved, independentBytes=raw + saved,
                directoryBytes=len(C.active_object.axismeld_component_sets.encode('utf8')))


def create():
    plate()
    control = asset()
    write(ROOT / 'asset.json', control)
    save(CONTROL)
    mode('EDIT')
    for name, domain, expected in groups():
        pick(domain, expected)
        assert act('CREATE', name=name) == {'FINISHED'}, name
    lookup = tokens()
    assert len(lookup) == 36
    recall_all(lookup)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    mode('OBJECT')
    compare(control)
    layers = tracking()
    stats = memory(layers, len(lookup))
    print('SHARING', stats, flush=True)
    INFO.update(stats)
    write(ROOT / 'original.json', dict(layers=layers, tokens=lookup, directory=C.active_object.axismeld_component_sets))
    save(MARKED)


def edit():
    load(MARKED)
    control = read(ROOT / 'asset.json')
    compare(control)
    original = read(ROOT / 'original.json')
    assert tracking() == original['layers'] and C.active_object.axismeld_component_sets == original['directory']
    mode('EDIT')
    lookup = tokens()
    assert lookup == original['tokens']
    recall_all(lookup)
    # Change every group twice. The original source layer is still shared after its owner is replaced.
    for name, domain, expected in groups():
        other = target(domain, 15, 7)
        for verb, items in (('ADD', [expected, other]), ('REMOVE', [expected])):
            pick(domain, other)
            old = lookup[name]
            assert act(verb, old) == {'FINISHED'}
            lookup = tokens()
            assert lookup[name] != old
            assert act('SELECT', lookup[name]) == {'FINISHED'}
            assert_selection(domain, items)
    recall_all(lookup)
    mode('OBJECT')
    compare(control)
    layers = tracking()
    INFO.update(memory(layers, len(lookup)))
    INFO['mutations'] = len(lookup) * 2
    for key_, values in original['layers'].items():
        if key_.endswith(('_p', '_w')):
            assert layers[key_] == values
    mode('EDIT')
    for i, name in enumerate(sorted(lookup)):
        assert act('DELETE', lookup.pop(name)) == {'FINISHED'}
        if i in (0, 17, 34):
            recall_all(lookup)
    assert not tokens()
    mode('OBJECT')
    compare(control)
    assert not tracking() and not C.active_object.axismeld_component_sets
    save(CLEAN)


def verify():
    load(CLEAN)
    compare(read(ROOT / 'asset.json'))
    assert not tracking() and not C.active_object.axismeld_component_sets
    mode('EDIT')
    assert not tokens()
    mode('OBJECT')


def run():
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))
    {'create': create, 'edit': edit, 'verify': verify, 'cuts': cuts}[STAGE]()
    INFO['elapsedSeconds'] = round(time.perf_counter() - START, 3)
    write(WORK / 'checks.json', INFO)
    print('PRODUCTION_PASS', STAGE, INFO['elapsedSeconds'], flush=True)


def split_three():
    # The split points are deliberately off-center. Avoid screen-space knife input in background mode.
    bm = mesh()
    source = next(f for f in bm.faces if key(f) == target('FACE'))
    splits = []
    for y, factor in ((5, .25), (6, .625)):
        edge = next(e for e in source.edges if key(e) == target('EDGE', 12, y))
        start = min(edge.verts, key=lambda v: v.co.x)
        splits.append(bmesh.utils.edge_split(edge, start, factor)[1])
    other, _ = bmesh.utils.face_split(source, *splits)
    assert other
    face = next(f for f in (source, other) if any(v.co.x == 13 for v in f.verts))
    edge = next(e for e in face.edges if all(v.co.x == 13 for v in e.verts))
    start = min(edge.verts, key=lambda v: v.co.y)
    mid = bmesh.utils.edge_split(edge, start, .375)[1]
    assert bmesh.utils.face_split(face, splits[0], mid)[0]
    bmesh.update_edit_mesh(C.edit_object.data, destructive=True)


def apply(case):
    if case.startswith('loop'):
        pick('EDGE', target('EDGE'))
        bm = mesh()
        bm.edges.index_update()
        edge, = [e.index for e in bm.edges if e.select]
        assert bpy.ops.mesh.loopcut('EXEC_DEFAULT', edge_index=edge, object_index=0,
                                    number_cuts=int(case[-1])) == {'FINISHED'}
    elif case == 'connect':
        pick('POINT', target('POINT'), target('POINT', 13, 6))
        assert bpy.ops.mesh.vert_connect() == {'FINISHED'}
    elif case == 'multi':
        split_three()
    elif case == 'bisect':
        assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
        assert bpy.ops.mesh.bisect(plane_co=(12.375, 5, 1), plane_no=(1, -.25, 0), threshold=.00001,
                                   use_fill=False, clear_inner=False, clear_outer=False) == {'FINISHED'}
    elif case.startswith('bevel'):
        pick('EDGE', target('EDGE', 16 if 'far' in case else 12, 5))
        assert bpy.ops.mesh.bevel(offset=.125, segments=2, affect='EDGES') == {'FINISHED'}
    elif case.startswith('merge'):
        x = 16 if 'far' in case else 12
        pick('POINT', target('POINT', x), target('POINT', x + 1))
        assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    else:
        raise AssertionError(case)


def reference():
    # The unmarked asset supplies the independent answer. The tracked patch is flat at z = 1.
    by_domain = {d: [key(e) for e in elements(d) if all(v[2] == 1 for v in key(e))] for d in DOMAINS}
    results = {}
    for name, domain, corners in groups():
        low, high = corners[0], corners[-1]
        inside = [part for part in by_domain[domain]
                  if all(low[0] <= x <= high[0] and low[1] <= y <= high[1] for x, y, z in part)]
        if domain == 'EDGE':
            length = sum(b[0] - a[0] for a, b in inside)
            if abs(length - 1) > .00001:
                inside = []
        if domain == 'FACE':
            bm = mesh()
            area = sum(face.calc_area() for face in bm.faces if key(face) in inside)
            if abs(area - 1) > .00001:
                inside = []
        results[name] = sorted(inside)
    return results


def flags():
    bm = mesh()
    return (tuple(C.tool_settings.mesh_select_mode), [(type(e).__name__, e.index) for e in bm.select_history],
            bm.faces.active.index if bm.faces.active else None,
            *(tuple((e.select, e.hide) for e in seq) for seq in (bm.verts, bm.edges, bm.faces)))


def cut_trial(case):
    outcomes = {}
    for path in (CONTROL, MARKED):
        load(path)
        mode('EDIT')
        old_size = len(mesh().verts), len(mesh().edges), len(mesh().faces)
        # Non-modal loopcut still dereferences the region in ringsel_init.
        area = next(a for a in C.window.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        print('START', case, path, flush=True)
        with C.temp_override(window=C.window, area=area, region=region):
            assert C.region and C.region.type == 'WINDOW'
            apply(case)
        size = len(mesh().verts), len(mesh().edges), len(mesh().faces)
        assert size != old_size, (case, size)
        if path == CONTROL:
            expected = reference()
            if case in ('loop1', 'loop3', 'connect', 'multi', 'bisect'):
                assert len(expected['FACE-12-5']) >= 2, case
        else:
            lookup = tokens()
            assert len(lookup) == 36
            for name, domain, _ in groups():
                pick('POINT', target('POINT', 18, 6))
                before = flags()
                status = act('SELECT', lookup[name])
                if status == {'CANCELLED'}:
                    outcomes[name] = 'rejected' if before == flags() else 'selection changed'
                else:
                    assert status == {'FINISHED'}
                    actual = selected(domain)
                    if not actual or actual != expected[name]:
                        outcomes[name] = dict(expected=expected[name], actual=actual)
                    else:
                        assert_selection(domain, expected[name])
                        outcomes[name] = 'exact'
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        mode('OBJECT')
        if path == CONTROL:
            baseline = asset()
        else:
            current = asset()
    problems = {key: value for key, value in outcomes.items() if value not in ('exact', 'rejected')}
    changed = diff(baseline, current)
    report = dict(size=size, exact=list(outcomes.values()).count('exact'),
                  rejected=list(outcomes.values()).count('rejected'), problems=problems, changes=changed,
                  results=outcomes, control=baseline, marked=current)
    write(WORK / (case + '.json'), report)
    summary = {key: report[key] for key in ('size', 'exact', 'rejected', 'changes')}
    summary['incorrect'] = list(problems)
    print('CUT', case, summary, flush=True)
    return summary


def _ordered(domain, coordinates):
    # Keep face winding. A different starting loop is harmless.
    points = tuple(coordinates)
    if domain != 'FACE':
        return tuple(sorted(points))
    start = points.index(min(points))
    return points[start:] + points[:start]


def _boundary(domain, item):
    verts = (item,) if domain == 'POINT' else item.verts
    return _ordered(domain, (tuple(v.co) for v in verts))


def _project_merge(ordered):
    # Only the unmarked mesh is open. The asset has exact integer coordinates in this patch.
    endpoints = {(12, 5, 1), (13, 5, 1)}
    sequence = [tuple(v.co) for v in mesh().verts if tuple(v.co) in endpoints]
    assert sequence == [(12, 5, 1), (13, 5, 1)]
    answers = {}
    for name, domain, corners in groups():
        item, = [e for e in elements(domain) if key(e) == corners]
        original = _boundary(domain, item)
        projected = []
        for point in original:
            current = (12.5, 5, 1) if point in endpoints else point
            if not projected or projected[-1] != current:
                projected.append(current)
        if len(projected) > 1 and projected[0] == projected[-1]:
            projected.pop()
        lost_point = domain == 'POINT' and original[0] in endpoints and not (ordered and original[0] == sequence[0])
        if lost_point or (domain == 'EDGE' and len(projected) == 1):
            projected = []
        assert domain != 'FACE' or len(projected) in (3, 4)
        assert len(projected) == len(set(projected))
        answers[name] = (original, _ordered(domain, projected))
    return answers


def _check_unmarked(answers):
    for domain in DOMAINS:
        boundaries = [_boundary(domain, elem) for elem in elements(domain)]
        for name, kind, _ in groups():
            if kind == domain:
                original, projected = answers[name]
                if original != projected:
                    assert original not in boundaries, name
                if projected:
                    assert boundaries.count(projected) == 1, name


def center_evidence():
    """Compute the independent ordered check before MESH_OT_merge mutates the edit mesh."""
    obj = C.edit_object
    before = obj.axismeld_component_sets
    assert before.startswith('AMCS1:')
    bm = mesh()
    ends = [v for v in bm.verts if tuple(v.co) in ((12, 5, 1), (13, 5, 1))]
    assert [tuple(v.co) for v in ends] == [(12, 5, 1), (13, 5, 1)]
    expected = {}
    for token, label, _, _, record in json.loads(before[6:]):
        assert 'mergeCenter' not in record
        if label not in {'POINT-12-5', 'POINT-13-5'}:
            continue
        assert record['shape'][:2] == [len(bm.edges), len(bm.faces)]
        owner = record.get('owner', token)
        layer = bm.verts.layers.float_vector['.axm_' + owner + '_p']
        codes = []
        for v in ends:
            x, y, z = v[layer]
            assert x.is_integer() and y.is_integer() and z == x * x + y * y + 1
            codes.append((int(x) + 2048) | ((int(y) + 2048) << 12))
        assert codes[0] != codes[1]
        fields = ('AMMC1', token, owner, record['total'], record['topology'], record['digest'], *codes)
        checksum = hashlib.md5('/'.join(map(str, fields)).encode('ascii'), usedforsecurity=False).hexdigest()
        expected[label] = ['AMMC1', *codes, checksum]
    assert len(expected) == 2
    return before, expected


def check_directory(before, expected, *, ordered):
    """Only the legacy replay restores the original, directionless directory."""
    obj = C.edit_object
    raw = obj.axismeld_component_sets
    assert raw.startswith('AMCS1:')
    data = json.loads(raw[6:])
    additions = {}
    for _, label, _, _, record in data:
        if 'mergeCenter' in record:
            additions[label] = record.pop('mergeCenter')
    assert data == json.loads(before[6:])
    if ordered:
        for label, value in expected.items():
            assert additions.get(label) == value, (label, additions.get(label), value)
    else:
        obj.axismeld_component_sets = before
        assert obj.axismeld_component_sets == before
    return additions


def product_merge(*, ordered):
    # Fresh files, no resolver patch. This is separate from the legacy geometric oracle.
    load(CONTROL)
    mode('EDIT')
    answers = _project_merge(ordered)
    apply('merge')
    _check_unmarked(answers)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    mode('OBJECT')
    control = asset()
    load(MARKED)
    mode('EDIT')
    directory, proof = center_evidence()
    apply('merge')
    additions = check_directory(directory, proof, ordered=ordered)
    current_directory = C.edit_object.axismeld_component_sets
    lookup = tokens()
    assert set(lookup) == set(answers)
    rows = {}
    for name, domain, _ in groups():
        original, projected = answers[name]
        pick('POINT', target('POINT', 18, 6))
        before = flags()
        status = act('SELECT', lookup[name])
        if projected:
            assert status == {'FINISHED'}, name
            assert_selection(domain, [tuple(sorted(projected))])
            actual = [_boundary(domain, elem) for elem in elements(domain) if elem.select]
            assert actual == [projected], (name, actual, projected)
            result = 'unchanged' if original == projected else 'inherited'
        else:
            assert status == {'CANCELLED'} and flags() == before, name
            actual = None
            result = 'rejected'
        rows[name] = dict(original=original, projected=projected, actual=actual, result=result)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    mode('OBJECT')
    marked = asset()
    assert C.active_object.axismeld_component_sets == current_directory
    changes = diff(control, marked)
    inherited = {k for k, row in rows.items() if row['result'] == 'inherited'}
    rejected = {k for k, row in rows.items() if row['result'] == 'rejected'}
    unchanged = sum(row['result'] == 'unchanged' for row in rows.values())
    summary = dict(unchanged=unchanged, inherited=len(inherited), rejected=len(rejected), changes=changes)
    file = 'merge-product.json' if ordered else 'merge-legacy.json'
    write(WORK / file, dict(**summary, results=rows, control=control, marked=marked,
                            ordered=ordered, observedBeforeReplay=additions))
    assert not changes and unchanged == 25, summary
    edge_faces = {'EDGE-11-5', 'EDGE-13-5'} | {f'FACE-{x}-{y}' for x in (11, 12, 13) for y in (4, 5)}
    if ordered:
        assert rejected == {'POINT-13-5', 'EDGE-12-5'}
        assert inherited == edge_faces | {'POINT-12-5'}
        assert rows['POINT-12-5']['actual'] == [((12.5, 5, 1),)]
    else:
        assert rejected == {'POINT-12-5', 'POINT-13-5', 'EDGE-12-5'}
        assert inherited == edge_faces
    assert {k for k in inherited if len(rows[k]['projected']) == 3} == {'FACE-12-4', 'FACE-12-5'}
    strict = read(WORK / 'merge.json')
    assert strict['control'] == control and strict['marked'] == marked
    assert strict['results'] == {name: ('rejected' if name in inherited | rejected else 'exact') for name in rows}
    print('PRODUCT_MERGE' if ordered else 'LEGACY_MERGE', summary, flush=True)
    return summary


def cuts():
    results = {}
    resolve = component_merge.resolve
    strict_tokens = set()

    def strict(bm, token, record, *, inherit=False):
        strict_tokens.add(token)
        return resolve(bm, token, record, inherit=False)

    for case in ('loop1', 'loop3', 'connect', 'multi', 'bisect', 'bevel', 'bevel_far', 'merge', 'merge_far'):
        if case == 'merge':
            # Preserve the historical geometry-only baseline in this replay alone.
            with patch.object(component_merge, 'resolve', strict):
                results[case] = cut_trial(case)
            assert len(strict_tokens) == 36 and component_merge.resolve is resolve
        else:
            results[case] = cut_trial(case)
        write(WORK / 'cuts.json', results)
    INFO['cuts'] = results
    assert all(not r['incorrect'] and not r['changes'] for r in results.values()), results
    # Eleven originals no longer have their original extent or area.
    for case, result in results.items():
        assert result['exact'] == (25 if case == 'merge' else 36), (case, result)
        assert result['rejected'] == (11 if case == 'merge' else 0), (case, result)

    INFO['geometryBaseline'] = dict(exact=sum(r['exact'] for r in results.values()),
                                    rejected=sum(r['rejected'] for r in results.values()))
    assert INFO['geometryBaseline'] == dict(exact=313, rejected=11)
    assert component_merge.resolve is resolve
    INFO['legacyMerge'] = product_merge(ordered=False)
    INFO['productMerge'] = product_merge(ordered=True)


if __name__ == '__main__':
    run()
