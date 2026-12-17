# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise repeated cap extrusion and reopen the result in a fresh background process."""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

SCRIPT = Path(__file__).resolve()
sys.path.insert(0, str(SCRIPT.parent))


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--maya', type=Path, help='Optional Maya reopen positions.json')
    parser.add_argument('--workspace', action='store_true', help='Load a private copy of the extrusion module')
    args = parser.parse_args()
    root = args.output.resolve()
    binary = args.blender.resolve(strict=True)
    assert not root.is_relative_to(binary.parent) and not args.output.is_symlink()
    root.mkdir(parents=True)
    if args.workspace:
        source = SCRIPT.parents[2] / 'scripts/modules/axismeld/component_extrusion.py'
        (root / 'modules').mkdir()
        shutil.copyfile(source, root / 'modules' / source.name)
    for stage in ('edit', 'reopen'):
        work = root / stage
        work.mkdir()
        cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '4', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
        if args.workspace:
            cmd.append('workspace')
        log = work / 'events.log'
        with log.open('xb') as stream:
            rc = subprocess.run(cmd, cwd=work, env=isolated_environment(work), stdout=stream,
                                stderr=subprocess.STDOUT, timeout=120)
        data = log.read_bytes()
        sys.stdout.buffer.write(data)
        assert not rc.returncode and data.rstrip().endswith(b'Blender quit') and b'REPEAT_DONE' in data
        assert b'Traceback' not in data and b'Not freed memory blocks' not in data
    positions = (root / 'reopen/positions.json').read_bytes()
    assert (root / 'edit/positions.json').read_bytes() == positions
    if args.maya:
        reference = json.loads(args.maya.read_bytes())
        fields = {'mixed': 'Boundary', 'corner': 'Anchor', 'rim': 'Rim', 'cap': 'Roof'}
        for case, data in json.loads(positions).items():
            for label, source in fields.items():
                assert normalized(data[label]) == normalized(reference[case][source]), (case, label)
            print('MAYA_MATCH', case)


def normalized(domains):
    return [sorted(sorted(tuple(round(x, 5) for x in v) for v in item) for item in part) for part in domains]


if not __debug__:
    raise SystemExit('Use Python assertions')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import axismeld
import bmesh
import bpy
from axismeld import component_extrusion
import axismeld_component_adversarial as fixture
from axismeld_component_adversarial import C, ROOT, KINDS, TOP, CASES, SetError, sets, build, mesh, coords, pick, extrude

FILE = ROOT.parent / 'repeat.blend'
STEPS = (2, 3, 8)


def setup():
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    if sys.argv[-1] == 'workspace':
        private = ROOT.parent / 'modules'
        axismeld.__path__.insert(0, str(private))
        importlib.reload(component_extrusion)
        assert Path(component_extrusion.__file__).resolve() == private / 'component_extrusion.py'
    else:
        assert Path(component_extrusion.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent)
    assert sets.component_extrusion is component_extrusion
    module = Path(component_extrusion.__file__)
    print('EXTRUSION', module, hashlib.sha256(module.read_bytes()).hexdigest())


def create(n):
    build()
    C.edit_object.name = f'repeated{n}'
    token = ''
    for label in ('corner', 'rim', 'cap'):
        kind, target = CASES[label]
        pick(kind, lambda item: coords(item) == target)
        token = sets.edit(C, 'ADD' if token else 'CREATE', token=token, name='mixed')
    pick(2, lambda face: True)
    sets.edit(C, 'CREATE', name='all')
    pick(2, lambda face: coords(face) == TOP)
    for _ in range(n):
        if n == 2:
            assert bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={'value': (0, 0, .6)}) == {'FINISHED'}
        elif n == 3:
            bm = mesh()
            face, = [f for f in bm.faces if f.select]
            result = bmesh.ops.extrude_face_region(bm, geom=[face, *face.edges, *face.verts])
            new = [v for v in result['geom'] if isinstance(v, bmesh.types.BMVert)]
            bmesh.ops.translate(bm, verts=new, vec=(0, 0, .6))
            bm.normal_update()
            bmesh.update_edit_mesh(C.edit_object.data)
            pick(2, lambda f: all(v in new for v in f.verts))
        else:
            extrude(.6)
    if n == 3:
        bm = mesh()
        for seq in (bm.verts, bm.edges, bm.faces):
            seq.index_update()
            seq.sort(key=lambda e: -e.index)
        bmesh.update_edit_mesh(C.edit_object.data)


def verify(n):
    # The adversarial cube is twice Maya's size. Use Maya units for the exported positions.
    bm = mesh()
    assert (len(bm.verts), len(bm.edges), len(bm.faces)) == (8 + 4 * n, 12 + 8 * n, 6 + 4 * n)
    shapes = sorted(coords(f) for f in bm.faces if all(v.co.z >= 1 for v in f.verts))
    assert len(shapes) == 1 + 4 * n
    assert sorted(set(round(v.co.z, 5) for v in bm.verts)) == [-1] + [round(1 + .6 * i, 5) for i in range(n + 1)]
    expected = {'corner': [[CASES['corner'][1]], [], []], 'rim': [[], [CASES['rim'][1]], []],
                'cap': [[], [], shapes], 'front': [[], [], [CASES['front'][1]]],
                'all': [[], [], sorted(coords(f) for f in bm.faces)],
                'mixed': [[CASES['corner'][1]], [CASES['rim'][1]], shapes]}
    output = {}
    for token, label, domain in sets.rows(C):
        members = sets.members(C, token)[C.edit_object]
        actual = []
        for kind, seq in zip(KINDS, (bm.verts, bm.edges, bm.faces)):
            seq.ensure_lookup_table()
            actual.append(sorted(coords(seq[i]) for i in members.get(kind, ())))
        assert actual == expected[label], (n, label, actual)
        assert not sets.recall(C, token)
        highest = 2 if domain == 'MIXED' else KINDS.index(domain)
        assert sorted(coords(e) for e in (bm.verts, bm.edges, bm.faces)[highest] if e.select) == actual[highest]
        output[label] = [[[[round(x / 2, 5) for x in point] for point in item] for item in part] for part in actual]
    assert output.keys() == expected.keys()
    print('MEMBERS', n, list(map(len, output['mixed'])), flush=True)
    return output


def hidden():
    token = next(k for k, name, _ in sets.rows(C) if name == 'cap')
    pick(2, lambda f: min(v.co.z for v in f.verts) == 1 and all(v.co.x == 1 for v in f.verts))
    assert bpy.ops.mesh.hide(unselected=False) == {'FINISHED'}
    assert sets.recall(C, token) == 1
    assert sum(f.select for f in mesh().faces) == 32 and sum(f.hide for f in mesh().faces) == 1
    assert bpy.ops.mesh.hide(unselected=False) == {'FINISHED'}
    before = fixture.state()
    try:
        sets.recall(C, token)
    except SetError as exc:
        assert str(exc) == 'UNAVAILABLE' and before == fixture.state()
    else:
        raise AssertionError('hidden cap recalled')


def negative(case):
    build()
    pick(2, lambda f: (coords(f) != TOP) if case == 'inverse' else coords(f) == TOP)
    extrude(-.5 if case == 'inverse' else .5)
    if case in ('inverse', 'inverse-last'):
        assert bpy.ops.mesh.select_all(action='INVERT') == {'FINISHED'}
    if case == 'base':
        pick(2, lambda f: any(v.co.z == -1 for v in f.verts))
    extrude({'base': -.5, 'reverse': -.25, 'zero': 0, 'inverse-last': -.5}.get(case, .5))
    if case == 'limit':
        for _ in range(7):
            extrude(.5)
    bm = mesh()
    if case in ('wall', 'cap', 'missing'):
        marker, = [m for m in bm.faces.layers.int.values() if m.name.endswith('_w')]
        if case == 'missing':
            bm.faces.layers.int.remove(marker)
        else:
            next(f for f in bm.faces if min(v.co.z for v in f.verts) == (2 if case == 'cap' else 1))[marker] = 0
    elif case == 'bridge':
        bm.edges.remove(next(e for e in bm.edges if sorted(v.co.z for v in e.verts) == [1, 1.5]))
    elif case == 'point':
        layer, = bm.verts.layers.float_vector.values()
        next(v for v in bm.verts if v.co.z == 1.5)[layer] = (7, 6, 5)
    elif case == 'flat':
        for v in bm.verts:
            if v.co.z == 1.5:
                v.co.z = 1
    elif case == 'flip':
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    elif case == 'collapsed':
        points = [v for v in bm.verts if v.co.z == 1.5 and v.co.x == 1]
        points[0].co = points[1].co
    elif case == 'winding':
        bmesh.ops.reverse_faces(bm, faces=[next(f for f in bm.faces if min(v.co.z for v in f.verts) == 1)])
    bm.normal_update()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False)
    result = fixture.inspect()
    print('NEGATIVE', case, result, flush=True)
    assert result == dict.fromkeys(CASES, 'REJECT'), case


def suite():
    setup()
    reopen = ROOT.name == 'reopen'
    if reopen:
        assert bpy.ops.wm.open_mainfile(filepath=str(FILE), load_ui=False, use_scripts=False) == {'FINISHED'}
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    out = {}
    with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
        for n in STEPS:
            name = f'repeated{n}'
            if reopen:
                for obj in C.selected_objects:
                    obj.select_set(False)
                obj = bpy.data.objects[name]
                obj.select_set(True)
                C.view_layer.objects.active = obj
                assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            else:
                create(n)
            out[name] = verify(n)
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        (ROOT / 'positions.json').write_text(json.dumps(out, sort_keys=True, indent=2), encoding='utf8')
        if not reopen:
            assert bpy.ops.wm.save_as_mainfile(filepath=str(FILE)) == {'FINISHED'}
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            hidden()
            for case in ('base', 'inverse', 'inverse-last', 'reverse', 'zero', 'limit', 'wall', 'cap', 'missing',
                         'bridge', 'point', 'flat', 'winding', 'flip', 'collapsed'):
                negative(case)
    print('REPEAT_DONE', ROOT.name)


suite()
