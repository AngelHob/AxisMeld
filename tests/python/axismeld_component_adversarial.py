# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Adversarial component edits on temporary data in an isolated installation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def launch():
    script = Path(__file__).resolve()
    sys.path.insert(0, str(script.parent))
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    binary = args.blender.resolve(strict=True)
    assert not root.is_relative_to(binary.parent) and not args.output.is_symlink()
    root.mkdir(parents=True)
    cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
           '--threads', '4', '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    with log.open('xb') as stream:
        rc = subprocess.run(cmd, cwd=root, env=isolated_environment(root), stdout=stream,
                            stderr=subprocess.STDOUT, timeout=120)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    assert not rc.returncode and data.rstrip().endswith(b'Blender quit') and b'ADVERSARIAL_DONE' in data
    assert b'Traceback' not in data and b'Not freed memory blocks' not in data


if not __debug__:
    raise SystemExit('Use Python assertions')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_sets as sets, component_evidence as evidence, component_tracking as tracking
from axismeld.set_management import SetError


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
KINDS = ('POINT', 'EDGE', 'FACE')
TOP = [(-1, -1, 1), (-1, 1, 1), (1, -1, 1), (1, 1, 1)]
CASES = {'corner': (0, [TOP[0]]), 'rim': (1, [TOP[0], TOP[2]]), 'cap': (2, TOP),
         'front': (2, [(x, -1, z) for x in (-1, 1) for z in (-1, 1)])}


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def coords(item):
    verts = [item] if isinstance(item, bmesh.types.BMVert) else item.verts
    return sorted(tuple(round(x, 5) for x in v.co) for v in verts)


def pick(kind, predicate):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(i == kind for i in range(3))
    bm = mesh()
    for element in (bm.verts, bm.edges, bm.faces)[kind]:
        if predicate(element):
            element.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def build(shape=None):
    if C.mode != 'OBJECT':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert bpy.ops.mesh.primitive_cube_add(size=2) == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    if shape == 'open':
        pick(2, lambda f: all(v.co.z == -1 for v in f.verts))
        assert bpy.ops.mesh.delete(type='ONLY_FACE') == {'FINISHED'}
    elif shape == 'nonmanifold':
        bm = mesh()
        edge = next(e for e in bm.edges if coords(e) == CASES['rim'][1])
        bm.faces.new((*edge.verts, bm.verts.new((0, -2, 0))))
        bm.normal_update()
        bmesh.update_edit_mesh(C.edit_object.data)
    for name, (kind, target) in CASES.items():
        pick(kind, lambda item: coords(item) == target)
        sets.edit(C, 'CREATE', name=name)


def state():
    bm = mesh()
    return (tuple(C.tool_settings.mesh_select_mode),
            tuple(tuple(i for i, item in enumerate(seq) if item.select) for seq in (bm.verts, bm.edges, bm.faces)))


def inspect():
    result = {}
    for token, name, domain in sets.rows(C):
        pick(2, lambda face: True)
        before = state()
        try:
            assert not sets.recall(C, token)
        except SetError as error:
            assert state() == before and str(error) == 'TOPOLOGY'
            result[name] = 'REJECT'
        else:
            bm = mesh()
            seq = (bm.verts, bm.edges, bm.faces)[KINDS.index(domain)]
            result[name] = sorted(coords(e) for e in seq if e.select)
    return result


def extrude(distance):
    assert bpy.ops.mesh.extrude_region() == {'FINISHED'}
    assert bpy.ops.transform.translate(value=(0, 0, distance)) == {'FINISHED'}


def raw():
    bm = mesh()
    tags = {n: bm.faces.layers.int[tracking.layer_names(k, domain)[1]]
            for k, n, domain in sets.rows(C) if domain == 'FACE'}
    return [[i, coords(f), f.select, *(f[t] for t in tags.values())] for i, f in enumerate(bm.faces)]


def add_proof():
    bm = mesh()
    proof = bm.faces.layers.bool.new('check_origin')
    for face in bm.faces:
        face[proof] = coords(face) == TOP
    bmesh.update_edit_mesh(C.edit_object.data)


def probe(case):
    build(case)
    if case == 'reorder':
        bm = mesh()
        for seq in (bm.verts, bm.edges, bm.faces):
            seq.index_update()
            seq.sort(key=lambda e: -e.index)
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
        bmesh.update_edit_mesh(C.edit_object.data)
    elif case == 'mirror':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        mod = C.active_object.modifiers.new('Mirror', 'MIRROR')
        mod.use_mirror_merge = False
        assert bpy.ops.object.modifier_apply(modifier=mod.name) == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    elif case in ('duplicate', 'replace', 'replace-cut', 'replace-delete', 'replace-merge', 'replace-extrude'):
        pick(2, lambda f: coords(f) == TOP)
        assert bpy.ops.mesh.duplicate() == {'FINISHED'}
        assert bpy.ops.transform.translate(value=(3, 0, 0)) == {'FINISHED'}
        if case.startswith('replace'):
            pick(0, lambda v: coords(v)[0] in TOP)
            assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
            if case == 'replace-cut':
                pick(1, lambda edge: all(v.co.z == -1 and v.co.y == -1 for v in edge.verts))
                assert bpy.ops.mesh.subdivide(number_cuts=1) == {'FINISHED'}
                assert len(mesh().verts) == 9
            elif case == 'replace-merge':
                pick(0, lambda v: v.co.z == -1 and v.co.y == -1)
                assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
                assert len(mesh().verts) == 7
            elif case == 'replace-extrude':
                pick(2, lambda f: all(v.co.z == -1 for v in f.verts))
                extrude(-.5)
                assert len(mesh().verts) == 12
            elif case == 'replace-delete':
                pick(0, lambda v: tuple(v.co) == (-1, -1, -1))
                assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
                assert len(mesh().verts) == 7
    elif case in ('delete-cap', 'rebuild-cap'):
        pick(2, lambda f: coords(f) == TOP)
        extrude(.5)
        assert bpy.ops.mesh.delete(type='ONLY_FACE') == {'FINISHED'}
        if case == 'rebuild-cap':
            pick(1, lambda e: all(v.co.z == 1.5 for v in e.verts))
            assert bpy.ops.mesh.edge_face_add() == {'FINISHED'}
            assert len(mesh().faces) == 10
    else:
        add_proof()
        reverse = case in ('inverse', 'inverse-move')
        if case == 'prior-move':
            pick(2, lambda f: True)
            assert bpy.ops.transform.translate(value=(0, 0, 1)) == {'FINISHED'}
        pick(2, lambda f: (coords(f) != TOP) if reverse else all(v.co.z == (2 if case == 'prior-move' else 1)
                                                                for v in f.verts))
        extrude(-.5 if reverse else .5)
        if case == 'inverse-move':
            pick(2, lambda f: True)
            assert bpy.ops.transform.translate(value=(0, 0, .5)) == {'FINISHED'}
        elif case in ('stack', 'stack-dissolve'):
            extrude(.5)
            if case == 'stack-dissolve':
                pick(1, lambda e: all(v.co.z == 1.5 for v in e.verts))
                assert bpy.ops.mesh.dissolve_edges(use_verts=True) == {'FINISHED'}
    bm = mesh()
    layer = bm.faces.layers.bool.get('check_origin')
    result = {'size': [len(bm.verts), len(bm.edges), len(bm.faces)]}
    if layer is not None:
        result['originFaces'] = [coords(f) for f in bm.faces if f[layer]]
        result['raw'] = raw()
    result['selection'] = inspect()
    result['residual'] = purge_sets()
    return result


def purge_sets():
    for token, _, _ in sets.rows(C):
        sets.edit(C, 'DELETE', token=token)
    assert not sets.rows(C)
    bm = mesh()
    return sorted(name for layers in (bm.verts.layers.float_vector, bm.faces.layers.int,
                                       bm.edges.layers.int, bm.faces.layers.float)
                  for name in layers.keys() if name.startswith('.axm_'))


def reuse_name(case):
    build()
    bm = mesh()
    suffix = case[0]
    seq = {'p': bm.verts, 'e': bm.edges, 'f': bm.faces, 'w': bm.faces}[suffix]
    store = seq.layers.float_vector if suffix == 'p' else seq.layers.int
    names = [n for n in store.keys() if n.startswith('.axm_') and n.endswith('_' + suffix)]
    if not names:
        assert suffix == 'w'
        return 'ABSENT'
    name = names[0]
    store.remove(store[name])
    if case == 'p-other':
        seq, store = bm.faces, bm.faces.layers.float
    replacement = store.new(name)
    value = {'p': (7, 6, 5), 'e': -7, 'f': 23, 'w': 72, 'p-other': 4.25, 'f-one': 1}[case]
    for elem in seq:
        elem[replacement] = value
    bmesh.update_edit_mesh(C.edit_object.data)
    before = inspect()
    if suffix == 'p':
        assert all(s == 'REJECT' for s in before.values())
    names = purge_sets()
    if name not in names:
        return 'REMOVED'
    assert names == [name], names
    assert all((tuple(e[store[name]]) if case == 'p' else e[store[name]]) == value for e in seq)
    return 'PRESERVED'


def ordinary_cleanup(case):
    build()
    pick(2, lambda f: True)
    if case == 'cut':
        assert bpy.ops.mesh.subdivide(number_cuts=1) == {'FINISHED'}
    elif case == 'bevel':
        assert bpy.ops.mesh.bevel(offset=.125, segments=2) == {'FINISHED'}
    elif case == 'remesh':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        mod = C.active_object.modifiers.new('Remesh', 'REMESH')
        mod.mode, mod.voxel_size = 'VOXEL', .25
        assert bpy.ops.object.modifier_apply(modifier=mod.name) == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    elif case == 'damage':
        bm = mesh()
        layer, = bm.verts.layers.float_vector.values()
        next(iter(bm.verts))[layer] = (7, 6, 5)
        bmesh.update_edit_mesh(C.edit_object.data)
    return purge_sets()


def token_cases():
    # Deterministically inject a reused full UUID in the low-level API.
    build()
    bm = mesh()
    first = '001122' + '1' * 26
    second = '001122' + '2' * 26
    base = evidence.capture(bm, first, {'POINT': [0]})

    def conflict(token, candidates):
        try:
            evidence.capture(bm, token, {'POINT': [1]}, candidates)
        except tracking.TrackingError:
            return 'REJECT'
        return 'ACCEPT'
    collision = conflict(first, [(first, base)])
    existing = evidence.capture(bm, second, {'POINT': [2]}, [(first, base)])
    assert evidence.resolve(bm, second, existing) == {'POINT': (2,)}
    reused = conflict(second, [(first, base), (second, existing)])
    return {'occupiedLayer': collision, 'borrowerToken': reused}


def legacy():
    # Use only the v1 writer and the original directory structure. Reopen the
    # fixture without ever creating a local/islands/witness proof for it.
    path = ROOT / 'v1.blend'
    cases = ('delete-far', 'delete-island', 'merge-island', 'extrude-island', 'subdivide')
    for case in cases:
        assert bpy.ops.mesh.primitive_cube_add(size=2) == {'FINISHED'}
        obj = C.active_object
        obj.name = case
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        if case.endswith('island'):
            assert bpy.ops.mesh.primitive_cube_add(size=2, location=(6, 0, 0)) == {'FINISHED'}
        bm = mesh()
        rows = []
        for i, (label, (kind, target)) in enumerate(CASES.items(), 1):
            seq = (bm.verts, bm.edges, bm.faces)[kind]
            index, = [i for i, item in enumerate(seq) if coords(item) == target]
            key = f'{cases.index(case) + 1:02x}{i:030x}'
            record = tracking.capture(bm, key, KINDS[kind], [index])
            assert set(record) == {'domain', 'version', 'total', 'count', 'digest'}
            rows.append([key, label, 0, 1, record])
        setattr(obj, sets.DIRECTORY, 'AMCS1:' + json.dumps(rows))
        bmesh.update_edit_mesh(obj.data)
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    result = {}
    for case in cases:
        for selected in C.selected_objects:
            selected.select_set(False)
        obj = bpy.data.objects[case]
        obj.select_set(True)
        C.view_layer.objects.active = obj
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert inspect() == {k: [v] for k, (_, v) in CASES.items()}
        if case == 'delete-far':
            pick(0, lambda v: tuple(v.co) == (1, 1, -1))
            assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
        elif case == 'delete-island':
            pick(0, lambda v: v.co.x > 3)
            assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
        elif case == 'merge-island':
            pick(0, lambda v: v.co.x > 3 and v.co.y == v.co.z == -1)
            assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
        elif case == 'extrude-island':
            pick(2, lambda f: all(v.co.x > 3 and v.co.z == 1 for v in f.verts))
            extrude(.5)
        else:
            pick(2, lambda f: True)
            assert bpy.ops.mesh.subdivide(number_cuts=1) == {'FINISHED'}
        selection = inspect()
        if case.endswith('island'):
            assert set(selection.values()) == {'REJECT'}
        elif case == 'delete-far':
            assert selection == {k: [v] for k, (_, v) in CASES.items()}
        else:
            assert [len(selection[key]) for key in CASES] == [1, 2, 4, 4]
        result[case] = selection
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    print('LEGACY_REOPEN', cases)
    return result


def suite():
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    paths = {n: Path(m.__file__).resolve() for n, m in sys.modules.items() if n.startswith('axismeld.component_')}
    assert paths and all(p.is_relative_to(Path(bpy.app.binary_path).resolve().parent) for p in paths.values())
    result = dict(modules={name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in paths.items()})
    result['legacy'] = legacy()
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
        for case in ('single', 'inverse', 'inverse-move', 'reorder', 'mirror', 'duplicate', 'replace',
                     'replace-cut', 'replace-delete', 'replace-merge', 'replace-extrude',
                     'delete-cap', 'rebuild-cap', 'stack', 'stack-dissolve', 'open', 'nonmanifold', 'prior-move'):
            result[case] = trial = probe(case)
            print(case, trial['size'], len(trial.get('originFaces', ())),
                  {k: v if k == 'corner' or v == 'REJECT' else len(v) for k, v in trial['selection'].items()},
                  flush=True)
        result['replacement'] = {case: reuse_name(case) for case in ('p', 'p-other', 'e', 'f', 'f-one', 'w')}
        result['cleanup'] = {case: ordinary_cleanup(case) for case in ('cut', 'bevel', 'remesh', 'damage')}
        result['tokens'] = token_cases()
        print('REPLACEMENTS', result['replacement'])
        print('CLEANUP', result['cleanup'])
        print('TOKENS', result['tokens'])
    assert result['reorder']['selection'] == {k: [v] for k, (_, v) in CASES.items()}
    assert len(result['single']['selection']['cap']) == 5
    stack = result['stack']['selection']
    assert all(stack[name] == [CASES[name][1]] for name in ('corner', 'rim', 'front'))
    assert len(stack['cap']) == 9
    assert len(result['single']['originFaces']) == 1
    assert all(len(result[k]['originFaces']) == 5 for k in ('inverse', 'inverse-move'))
    issues = []
    for k in ('inverse', 'inverse-move', 'replace', 'replace-cut', 'replace-delete', 'replace-merge', 'replace-extrude'):
        if any(result[k]['selection'][n] != 'REJECT' for n in ('corner', 'rim', 'cap')):
            issues.append(k)
    issues.extend('user-layer-' + k for k, v in result['replacement'].items() if v == 'REMOVED')
    issues.extend('residue-' + k for k, v in result['cleanup'].items() if v)
    issues.extend('residue-' + k for k, v in result.items() if isinstance(v, dict) and v.get('residual'))
    issues.extend('token-' + k for k, v in result['tokens'].items() if v != 'REJECT')
    result['review'] = issues
    print('REVIEW', issues)
    (ROOT / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    assert not issues, issues
    print('ADVERSARIAL_DONE')


if __name__ == "__main__":
    suite()
