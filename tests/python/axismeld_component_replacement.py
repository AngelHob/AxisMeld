# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check reconnected copies and legal edits against independent member positions."""
import argparse
import hashlib
import json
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
    parser.add_argument('--baseline', action='store_true', help='Measure existing mis-selections')
    args = parser.parse_args()
    root = args.output.resolve()
    binary = args.blender.resolve(strict=True)
    assert not root.is_relative_to(binary.parent) and not args.output.is_symlink()
    root.mkdir(parents=True)
    cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
           '--threads', '4', '--python-exit-code', '1', '--python', str(script)]
    if args.baseline:
        cmd.extend(['--', 'baseline'])
    log = root / 'events.log'
    with log.open('xb') as stream:
        rc = subprocess.run(cmd, cwd=root, env=isolated_environment(root), stdout=stream,
                            stderr=subprocess.STDOUT, timeout=120)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    assert not rc.returncode and data.rstrip().endswith(b'Blender quit') and b'REPLACEMENT_DONE' in data
    assert b'Traceback' not in data and b'Not freed memory blocks' not in data


if not __debug__:
    raise SystemExit('Use Python assertions')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_component_adversarial import C, ROOT, CASES, TOP, build, mesh, coords, inspect, pick, sets


def large():
    if C.mode != 'OBJECT':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert bpy.ops.mesh.primitive_cube_add(size=2) == {'FINISHED'}
    C.active_object.data.vertices.add(65529)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert len(mesh().verts) == 65537
    for name, (domain, expected) in CASES.items():
        pick(domain, lambda e: coords(e) == expected)
        sets.edit(C, 'CREATE', name=name)


def subdivide():
    pick(2, lambda f: True)
    assert bpy.ops.mesh.subdivide(number_cuts=1) == {'FINISHED'}


def replace(case):
    pick(2, lambda face: coords(face) == TOP)
    assert bpy.ops.mesh.duplicate() == {'FINISHED'}
    assert bpy.ops.transform.translate(value=(3, 0, 0)) == {'FINISHED'}
    pick(0, lambda v: tuple(v.co) in TOP)
    assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
    if case in ('detached', 'large-detached'):
        return
    if case in ('bridge', 'large-bridge', 'delete-bridge'):
        pick(1, lambda edge: True)
        assert bpy.ops.mesh.bridge_edge_loops(twist_offset=1) == {'FINISHED'}
        assert len(mesh().edges) == 12 and len(mesh().faces) == 6
        assert any(len({v.co.z for v in e.verts}) == 2 and len({v.co.y for v in e.verts}) == 2
                   for e in mesh().edges)
        if case == 'delete-bridge':
            pick(0, lambda v: tuple(v.co) == (-1, 1, -1))
            assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
        return
    pick(0, lambda v: tuple(v.co) in ((1, -1, -1), (2, -1, 1)))
    assert bpy.ops.mesh.edge_face_add() == {'FINISHED'}
    if case == 'delete':
        pick(0, lambda v: tuple(v.co) == (-1, 1, -1))
        assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
    elif case == 'cut':
        pick(1, lambda e: all(v.co.z == -1 for v in e.verts))
        assert bpy.ops.mesh.subdivide(number_cuts=1) == {'FINISHED'}
    elif case in ('fill', 'large-fill'):
        subdivide()


def legal(case):
    if case == 'move':
        pick(2, lambda face: coords(face) == TOP)
        assert bpy.ops.transform.translate(value=(3, 0, 0)) == {'FINISHED'}
    elif case == 'wire':
        pick(0, lambda v: tuple(v.co) in ((1, 1, 1), (-1, -1, -1)))
        assert bpy.ops.mesh.edge_face_add() == {'FINISHED'}
    elif case == 'connect':
        pick(0, lambda v: v.co.z == -1 and v.co.x == v.co.y)
        assert bpy.ops.mesh.vert_connect() == {'FINISHED'}
    elif case in ('reorder', 'large-reorder'):
        bm = mesh()
        for seq in (bm.verts, bm.edges, bm.faces):
            seq.index_update()
            seq.sort(key=lambda e: -e.index)
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
        bm.normal_update()
        bmesh.update_edit_mesh(C.edit_object.data)
    elif case == 'split':
        bm = mesh()
        edge = next(e for e in bm.edges if coords(e) == CASES['rim'][1])
        bmesh.utils.edge_split(edge, min(edge.verts, key=lambda v: v.co.x), .25)
        bmesh.update_edit_mesh(C.edit_object.data)
    elif case == 'subdivide':
        subdivide()
    elif case == 'dissolve':
        pick(1, lambda e: all(v.co.y == 1 and v.co.z == -1 for v in e.verts))
        assert bpy.ops.mesh.dissolve_edges(use_verts=False) == {'FINISHED'}
    elif case == 'victim-edge':
        pick(1, lambda e: coords(e) == CASES['rim'][1])
        assert bpy.ops.mesh.dissolve_edges(use_verts=False) == {'FINISHED'}
    elif case == 'victim-face':
        pick(2, lambda f: coords(f) == TOP)
        assert bpy.ops.mesh.delete(type='ONLY_FACE') == {'FINISHED'}
    elif case == 'lost-origin':
        bm = mesh()
        marker, = [m for m in bm.faces.layers.int.values() if m.name.endswith('_w')]
        bm.faces.layers.int.remove(marker)
        bmesh.update_edit_mesh(C.edit_object.data)
        pick(2, lambda f: coords(f) == TOP)
        sets.edit(C, 'CREATE', name='new')
    elif case in ('remove-face', 'bad-rank'):
        pick(2, lambda f: all(v.co.z == -1 for v in f.verts))
        assert bpy.ops.mesh.delete(type='ONLY_FACE') == {'FINISHED'}
        if case == 'bad-rank':
            bm = mesh()
            marker, = [m for m in bm.faces.layers.int.values() if m.name.endswith('_w')]
            a, b = list(bm.faces)[:2]
            a[marker], b[marker] = b[marker], a[marker]
            bmesh.update_edit_mesh(C.edit_object.data)
    else:
        raise AssertionError(case)


def expected(case):
    answer = {name: [points] for name, (_, points) in CASES.items()}
    if case == 'victim-face':
        answer['cap'] = 'REJECT'
    elif case == 'victim-edge':
        answer.update(dict.fromkeys(('rim', 'cap', 'front'), 'REJECT'))
    elif case == 'bad-rank':
        answer = dict.fromkeys(CASES, 'REJECT')
    elif case == 'lost-origin':
        answer = dict.fromkeys(CASES, 'REJECT')
        answer['new'] = [TOP]
    elif case == 'move':
        answer = {name: [[(x + 3 if z == 1 else x, y, z) for x, y, z in points]]
                  for name, (_, points) in CASES.items()}
        answer = {name: [sorted(items[0])] for name, items in answer.items()}
    elif case in ('split', 'subdivide'):
        bm = mesh()
        answer['rim'] = sorted(coords(e) for e in bm.edges if all(v.co.y == -1 and v.co.z == 1 for v in e.verts))
        answer['cap'] = sorted(coords(f) for f in bm.faces if all(v.co.z == 1 for v in f.verts))
        answer['front'] = sorted(coords(f) for f in bm.faces if all(v.co.y == -1 for v in f.verts))
        count = 1 if case == 'split' else 4
        assert list(map(len, answer.values())) == [1, 2, count, count]
    return answer


def suite():
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    paths = {n: Path(m.__file__).resolve() for n, m in sys.modules.items() if n.startswith('axismeld.component_')}
    assert paths and all(p.is_relative_to(Path(bpy.app.binary_path).resolve().parent) for p in paths.values())
    result = dict(modules={name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in paths.items()})
    baseline = sys.argv[-1] == 'baseline'
    negatives = ('detached', 'reconnect', 'delete', 'cut', 'fill', 'bridge', 'delete-bridge',
                 'large-detached', 'large-reconnect', 'large-fill', 'large-bridge')
    positives = ('move', 'wire', 'connect', 'split', 'subdivide', 'reorder', 'large-reorder')
    recovery = ('dissolve', 'remove-face', 'victim-edge', 'victim-face', 'bad-rank', 'lost-origin')
    issues = []
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
        for case in negatives + positives + recovery:
            if case.startswith('large-'):
                large()
            else:
                build()
            if case in negatives:
                replace(case)
            else:
                legal(case)
            bm = mesh()
            layer = next((m for m in bm.faces.layers.int.values() if m.name.endswith('_w')), None)
            size = [len(bm.verts), len(bm.edges), len(bm.faces)]
            origins = sorted({f[layer] for f in bm.faces}) if layer else []
            actual = inspect()
            result[case] = dict(size=size, origins=origins, selection=actual)
            print(case, size, origins, {k: 'REJECT' if v == 'REJECT' else len(v) for k, v in actual.items()}, flush=True)
            if case in negatives:
                if actual != dict.fromkeys(CASES, 'REJECT'):
                    issues.append(case)
            elif case in positives or not baseline:
                assert actual == expected(case), (case, actual)

    result['acceptedReplacement'] = issues
    (ROOT / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print('ACCEPTED_REPLACEMENT', issues)
    if baseline:
        assert issues, issues
    else:
        assert not issues, issues
    print('REPLACEMENT_DONE')


suite()
