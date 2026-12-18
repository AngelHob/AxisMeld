# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Separate and rejoin a tagged asset duplicate in an isolated full Tide07 project."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import math
import sys


FILES = ('assets/Tide07.blend', 'assets/JoinedReview.blend')
STAGES = ('create', 'reopen')
TARGETS = {'hose': 'Flexible hose', 'hull': 'Hull_Pressure'}
REVIEW = 'Tide Join Review'
DOMAINS = ('POINT', 'EDGE', 'FACE')


def digest(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def inventory(root):
    files = {}
    for path in sorted(root.rglob('*')):
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f'Unexpected link: {path}')
        if stat.S_ISREG(info.st_mode):
            files[path.relative_to(root).as_posix()] = digest(path)
        elif not stat.S_ISDIR(info.st_mode):
            raise ValueError(f'Unexpected entry: {path}')
    return files


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False), encoding='utf8')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('blender', 'project', 'output'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--asset', choices=TARGETS, default='hose')
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))  # Launcher only.
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    script = Path(__file__).resolve()
    binary = args.blender.resolve(strict=True)
    source = args.project.resolve(strict=True)
    root = args.output.resolve()
    if (not __debug__ or sys.platform != 'win32' or os.path.lexists(args.output)
            or root.is_relative_to(source) or root.is_relative_to(binary.parent)
            or args.project.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        parser.error('Use Windows, assertions, an original project and an unused external output directory')
    before = inventory(source)
    if not {FILES[0], 'textures/HullMark.png', 'shots/Tide07.blend'} <= before.keys() or FILES[1] in before:
        parser.error('Expected original Tide07 project')
    root.mkdir(parents=True)
    write(root / 'source-before.json', before)
    project = root / 'project'
    result = dict(binary=digest(binary), script=digest(script), asset=args.asset, stages={}, passed=False)
    try:
        shutil.copytree(source, project, symlinks=True)
        assert inventory(project) == before
        for stage in STAGES:
            work = root / stage
            work.mkdir()
            log = work / 'events.log'
            cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--threads', '1', '--python-exit-code', '1', '--python', str(script), '--', stage, args.asset]
            status = result['stages'][stage] = run_private(cmd, isolated_environment(work), log, timeout=240)
            data = log.read_bytes()
            sys.stdout.buffer.write(data[-2200:])
            assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
            assert b'TIDE_JOIN_OK' in data and data.rstrip().endswith(b'Blender quit')
            assert not any(s in data for s in (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed'))
            status.update(read(work / 'checks.json'))
        first, second = result['stages'].values()
        assert first['modules'] == second['modules'] and first['review'] == second['review']
        assert first['input'] == before[FILES[0]] and first['output'] == second['input'] == digest(project / FILES[1])
        result['roundtrip'] = True
    finally:
        after = inventory(source)
        write(root / 'source-after.json', after)
        copied = inventory(project)
        result['sourceUnchanged'] = before == after
        result['copyUnchanged'] = all(copied.get(k) == v for k, v in before.items())
        result['newFiles'] = sorted(copied.keys() - before.keys())
        result['passed'] = bool(result.get('roundtrip') and result['sourceUnchanged'] and result['copyUnchanged']
                                and result['newFiles'] == [FILES[1]] and result['binary'] == digest(binary)
                                and result['script'] == digest(script))
        write(root / 'result.json', result)
    assert result['passed']


def value(item):
    for field in ('value', 'vector', 'color_srgb', 'color'):
        if hasattr(item, field):
            v = getattr(item, field)
            if isinstance(v, (float, int, str)):
                return v
            return list(v)
    raise ValueError('Unsupported attribute ' + item.bl_rna.identifier)


def named(mesh):
    # Material, UV, face smoothing, seam and sharpness have explicit comparisons.
    special = {'position', 'material_index', 'sharp_face', 'sharp_edge', 'uv_seam', *mesh.uv_layers.keys()}
    return {a.name: [a.domain, a.data_type, [value(v) for v in a.data]] for a in mesh.attributes
            if a.name not in special and not a.name.startswith('.')}


def fingerprint(values):
    return hashlib.sha256(json.dumps(values, allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def snapshot():
    rows = {}
    for obj in D.objects:
        if obj.type != 'MESH' or obj.name == REVIEW:
            continue
        mesh = obj.data
        assert not obj.library and not mesh.library and mesh.uv_layers.active and mesh.materials
        rows[obj.name] = {
            'mesh': mesh.name, 'size': [len(mesh.vertices), len(mesh.edges), len(mesh.polygons), len(mesh.loops)],
            'named': fingerprint(sorted(named(mesh).items())),
            'coordinates': fingerprint([tuple(v.co) for v in mesh.vertices]),
            'edges': fingerprint([tuple(e.vertices) for e in mesh.edges]),
            'polygons': fingerprint([tuple(p.vertices) for p in mesh.polygons]),
            'uv': [[layer.name, layer.active_render, fingerprint([tuple(v.vector) for v in layer.uv])]
                   for layer in mesh.uv_layers],
            'activeUV': mesh.uv_layers.active.name,
            'groups': [g.name for g in obj.vertex_groups],
            'weights': fingerprint([[(g.group, g.weight) for g in v.groups] for v in mesh.vertices]),
            'slots': [[s.link, s.material.name] for s in obj.material_slots],
            'materialIndices': fingerprint([p.material_index for p in mesh.polygons]),
        }
    assert len(rows) == 170 and len(D.materials) == 12 and rows[TARGETS['hose']]['groups']
    return rows


def marker(domain):
    return 'ReviewId' + domain


def duplicate():
    src = D.objects[TARGETS[ASSET]]
    assert src.type == 'MESH' and not src.library and not src.data.library and REVIEW not in D.objects
    assert not src.data.shape_keys and not any(getattr(src, m.DIRECTORY) for m in ROLES.values())
    obj = src.copy()
    obj.data = src.data.copy()
    obj.name = REVIEW
    C.scene.collection.objects.link(obj)
    obj.hide_viewport = obj.hide_select = False
    C.view_layer.update()
    obj.hide_set(False)
    mesh = obj.data
    assert obj.name == REVIEW and mesh.users == 1 and mesh != src.data
    assert not any(a.name.startswith('.axm_') for a in mesh.attributes)
    for domain in (*DOMAINS, 'CORNER'):
        layer = mesh.attributes.new(marker(domain), 'INT', domain)
        assert layer.name == marker(domain)
        for i, entry in enumerate(layer.data):
            entry.value = i
    mesh.attributes.active = mesh.attributes[marker('FACE')]
    return obj


def surface(objects):
    meta, faces, coords = None, {}, {}
    counts = [0, 0, 0, 0]
    for obj in objects:
        mesh = obj.data
        sizes = [len(a) for a in (mesh.vertices, mesh.edges, mesh.polygons, mesh.loops)]
        counts = [a+b for a, b in zip(counts, sizes)]
        custom = named(mesh)
        groups = [g.name for g in obj.vertex_groups]
        slots = [[s.link, s.material.name] for s in obj.material_slots]
        current = dict(groups=groups, slots=slots, uv=[[u.name, u.active_render] for u in mesh.uv_layers],
                       activeUV=mesh.uv_layers.active.name, attrs={k: v[:2] for k, v in custom.items()})
        if meta is None:
            meta = current
        assert current == meta
        used_v, used_e = set(), set()
        for poly in mesh.polygons:
            fid = str(custom[marker('FACE')][2][poly.index])
            assert fid not in faces
            ring = []
            for i in poly.loop_indices:
                loop = mesh.loops[i]
                vert, edge = mesh.vertices[loop.vertex_index], mesh.edges[loop.edge_index]
                used_v.add(vert.index)
                used_e.add(edge.index)
                idx = dict(POINT=vert.index, EDGE=edge.index, FACE=poly.index, CORNER=i)
                user = {k: data[idx[domain]] for k, (domain, kind, data) in custom.items()}
                corner = user[marker('CORNER')]
                assert str(corner) not in coords
                coords[str(corner)] = list(vert.co)
                weights = sorted([groups[g.group], g.weight] for g in vert.groups)
                uvs = [list(uv.uv[i].vector) for uv in mesh.uv_layers]
                ring.append([corner, user[marker('POINT')], user[marker('EDGE')], uvs, weights,
                             edge.use_seam, edge.use_edge_sharp, user])
            start = min(range(len(ring)), key=lambda j: ring[j][0])
            faces[fid] = [poly.material_index, poly.use_smooth, ring[start:] + ring[:start]]
        assert [len(used_v), len(used_e)] == sizes[:2], 'Loose geometry outside the face-ring fixture'
    return dict(meta=meta, counts=counts, faces=faces, coords=coords)


def match(stage, actual, reference):
    write(WORK / (stage + '.json'), actual)
    assert actual['meta'] == reference['meta'], (actual['meta'], reference['meta'])
    assert actual['faces'].keys() == reference['faces'].keys()
    for fid, row in reference['faces'].items():
        assert actual['faces'][fid] == row, (stage, 'corner or material change', fid)
    assert actual['coords'].keys() == reference['coords'].keys()
    for key, xyz in actual['coords'].items():
        assert all(math.isclose(x, y, rel_tol=2e-6, abs_tol=2e-6)
                   for x, y in zip(xyz, reference['coords'][key])), (stage, 'position', key)


def incidence(faces, domain):
    result = {}
    for key, (_, _, ring) in faces.items():
        fid = int(key)
        ids = [fid] if domain == 'FACE' else [p[1 if domain == 'POINT' else 2] for p in ring]
        for index in ids:
            result.setdefault(index, set()).add(fid)
    return result


def plan(base):
    faces = base['faces']
    if ASSET == 'hose':
        assert base['meta']['groups'] and any(w[1] > 0 for row in faces.values() for p in row[2] for w in p[4])
    edges = incidence(faces, 'EDGE')
    for pair in edges.values():
        if len(pair) != 2 or not all(len(faces[str(i)][2]) == 4 for i in pair):
            continue
        for edge, adjacent in edges.items():
            if len(adjacent) == 2 and len(pair & adjacent) == 1:
                a, b = sorted(pair)
                outside, = adjacent - pair
                inside, = adjacent & pair
                point, = [p[1] for p in faces[str(inside)][2] if p[2] == edge]
                return dict(cut=[a, b], sets=[
                    ['quick', 'Boundary point', 'POINT', [point]],
                    ['quick', 'Boundary edge', 'EDGE', [edge]],
                    ['quick', 'Patch', 'FACE', [a, outside]],
                    ['bookmark', 'Patch', 'FACE', [b]],
                    ['bookmark', 'Across', 'FACE', [b, outside]]])
    raise AssertionError('No adjacent quads with an outer shared edge')


def edit(objects):
    for obj in C.view_layer.objects:
        if obj.select_get():
            obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    C.view_layer.objects.active = objects[0]
    assert set(C.selected_objects) == set(objects)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert set(C.objects_in_mode) == set(objects)


def leave():
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    C.view_layer.update()


def seq(bm, domain):
    return (bm.verts, bm.edges, bm.faces)[DOMAINS.index(domain)]


def choose(domain, ids):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(d == domain for d in DOMAINS)
    mesh = C.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    bm.select_mode = {'VERT' if domain == 'POINT' else domain}
    elements = seq(bm, domain)
    tag = elements.layers.int[marker(domain)]
    for item in elements:
        if item[tag] in ids:
            item.select_set(True)
    bm.select_flush_mode()
    assert sorted(v[tag] for v in elements if v.select) == sorted(ids)
    bmesh.update_edit_mesh(mesh, destructive=False, loop_triangles=False)


def witness(bm, domain, indices):
    items = seq(bm, domain)
    tag = items.layers.int[marker(domain)]
    faces = bm.faces.layers.int[marker('FACE')]
    items.ensure_lookup_table()
    result = []
    for i in indices:
        assert 0 <= i < len(items)
        elem = items[i]
        result.append([elem[tag], sorted(f[faces] for f in ([elem] if domain == 'FACE' else elem.link_faces))])
    return result


def membership(stage, objects, ref, spec):
    cut = set(spec['cut'])
    rows = {}
    for role, name, domain, ids, token in spec['sets']:
        source = incidence(ref['faces'], domain)
        wanted = sorted([i, sorted(part)] for i in ids for part in (source[i] & cut, source[i] - cut) if part)
        parts = ROLES[role].members(C, token)
        actual = []
        for obj, domains in parts.items():
            assert obj in objects and domains.keys() == {domain}
            actual.extend(witness(bmesh.from_edit_mesh(obj.data), domain, domains[domain]))
        rows[name + '/' + role] = sorted(actual)
        assert sorted(actual) == wanted, (stage, role, name, actual, wanted)
        if role == 'quick' and len(objects) == 1:
            assert quick.recall(C, token) == 0
            bm = bmesh.from_edit_mesh(objects[0].data)
            indices = [i for i, e in enumerate(seq(bm, domain)) if e.select]
            assert sorted(witness(bm, domain, indices)) == wanted
    write(WORK / (stage + '-members.json'), rows)
    return rows


def exercise(obj, reference, spec):
    edit([obj])
    for row in spec['sets']:
        role, name, domain, ids = row
        choose(domain, ids)
        row.append(ROLES[role].edit(C, 'CREATE', name=name))
    assert len({r[-1] for r in spec['sets']}) == len(spec['sets'])
    write(WORK / 'plan.json', spec)
    choose('FACE', spec['cut'])
    previous = set(D.objects)
    assert bpy.ops.mesh.separate(type='SELECTED') == {'FINISHED'}
    leave()
    part, = set(D.objects) - previous
    del previous
    assert part.data != obj.data
    assert sorted(a.value for a in part.data.attributes[marker('FACE')].data) == spec['cut']
    split = surface([obj, part])
    match('split', split, reference)
    cut = set(spec['cut'])
    sizes = list(reference['counts'])
    for index, domain in enumerate(('POINT', 'EDGE')):
        duplicated = sum(bool(fs & cut and fs - cut) for fs in incidence(reference['faces'], domain).values())
        assert duplicated > 0
        sizes[index] += duplicated
    assert split['counts'] == sizes, (split['counts'], sizes)
    spec['counts'] = sizes
    write(WORK / 'plan.json', spec)
    edit([obj, part])
    membership('split', [obj, part], reference, spec)
    leave()
    obj.select_set(True)
    part.select_set(True)
    C.view_layer.objects.active = obj
    assert set(C.selected_objects) == {obj, part}
    assert bpy.ops.object.join('EXEC_DEFAULT') == {'FINISHED'}
    C.view_layer.update()
    assert C.active_object == obj


def review(stage, obj, reference, spec):
    assert obj.data.users == 1 and obj.data != D.objects[TARGETS[ASSET]].data
    actual = surface([obj])
    match(stage, actual, reference)
    assert actual['counts'] == spec['counts']
    catalogs = {}
    for role, module in ROLES.items():
        raw = getattr(obj, module.DIRECTORY)
        records = quick._decode(raw, directory=module.DIRECTORY)
        assert sorted((t, n, r['domain']) for t, n, _, _, r in records) == sorted(
            (token, name, domain) for key, name, domain, ids, token in spec['sets'] if key == role)
        assert all((slot, size) == (0, 1) and 'copy' not in rec for _, _, slot, size, rec in records)
        catalogs[role] = fingerprint(raw)
    edit([obj])
    targets = membership(stage, [obj], reference, spec)
    leave()
    return dict(counts=actual['counts'], groups=actual['meta']['groups'], uv=actual['meta']['uv'],
                catalogs=catalogs, members=targets)


def run():
    assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
    assert not C.preferences.filepaths.use_scripts_auto_execute and not D.filepath and bookmarks.available()
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_') and WORK.name == STAGE
    assert WORK == Path(os.environ['AXISMELD_TEST_ROOT']).absolute()
    for folder in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(folder).resolve().is_relative_to(WORK)
    C.preferences.use_preferences_save = C.preferences.edit.use_global_undo = False
    runtime = Path(bpy.app.binary_path).resolve().parent
    paths = {m.__name__: Path(m.__file__).resolve(strict=True)
             for m in (quick, bookmarks, component_partition, component_join, quick.evidence)}
    assert all(path.is_relative_to(runtime) for path in paths.values())
    source = PROJECT / FILES[STAGES.index(STAGE)]
    assert source.resolve(strict=True) == source
    report = dict(input=digest(source), modules={k: digest(v) for k, v in paths.items()})
    assert bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert Path(D.filepath).resolve() == source and not D.libraries and C.mode == 'OBJECT'
    assert Path(bpy.path.abspath(D.images['HullMark.png'].filepath)).resolve(strict=True) == PROJECT / 'textures/HullMark.png'
    first = WORK.parent / 'create'
    if STAGE == 'create':
        assert REVIEW not in D.objects
        write(WORK / 'originals.json', snapshot())
        obj = duplicate()
        reference = surface([obj])
        write(WORK / 'reference.json', reference)
        spec = plan(reference)
        exercise(obj, reference, spec)
    else:
        obj = D.objects[REVIEW]
        spec, reference = read(first / 'plan.json'), read(first / 'reference.json')
    report['review'] = review(STAGE, obj, reference, spec)
    originals = snapshot()
    assert originals == read(first / 'originals.json'), 'Original asset mesh changed'
    report['originals'] = len(originals)
    if STAGE == 'create':
        output = PROJECT / FILES[1]
        assert not os.path.lexists(output) and output.resolve() == output
        assert bpy.ops.wm.save_as_mainfile(filepath=str(output), relative_remap=True) == {'FINISHED'}
        report['output'] = digest(output)
    write(WORK / 'checks.json', report)
    print('TIDE_JOIN_OK', STAGE, report['review']['counts'], flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_sets as quick, face_bookmarks as bookmarks, component_partition, component_join

    C, D = bpy.context, bpy.data
    STAGE, ASSET = sys.argv[-2:]
    WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    PROJECT = WORK.parent / 'project'
    ROLES = dict(quick=quick, bookmark=bookmarks)
    run()
