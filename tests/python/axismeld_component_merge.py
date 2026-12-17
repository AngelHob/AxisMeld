# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify an unrelated two-point center merge against original mesh evidence."""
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
    parser.add_argument('--production', type=Path, help='Optional production sets.blend fixture')
    parser.add_argument('--workspace', action='store_true', help='Load a private copy of the merge module')
    args = parser.parse_args()
    root = args.output.resolve()
    binary = args.blender.resolve(strict=True)
    assert not root.is_relative_to(binary.parent) and not args.output.is_symlink()
    root.mkdir(parents=True)
    if args.workspace:
        source = SCRIPT.parents[2] / 'scripts/modules/axismeld/component_merge.py'
        (root / 'modules').mkdir()
        shutil.copyfile(source, root / 'modules' / source.name)
    if args.production:
        shutil.copyfile(args.production.resolve(strict=True), root / 'sets.blend')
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
        assert not rc.returncode and data.rstrip().endswith(b'Blender quit') and b'MERGE_DONE' in data
        assert b'Traceback' not in data and b'Not freed memory blocks' not in data


if not __debug__:
    raise SystemExit('Use Python assertions')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import axismeld
import bmesh
import bpy
if sys.argv[-1] == 'workspace':
    axismeld.__path__.insert(0, str(Path(os.environ['AXISMELD_TEST_ROOT']).parent / 'modules'))
from axismeld import component_merge
import axismeld_component_adversarial as fixture
from axismeld_component_adversarial import C, ROOT, KINDS, TOP, CASES, sets, build, mesh, coords, pick

FILE = ROOT.parent / 'merge.blend'


def setup():
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    if sys.argv[-1] == 'workspace':
        private = ROOT.parent / 'modules'
        importlib.reload(component_merge)
        assert Path(component_merge.__file__).resolve() == private / 'component_merge.py'
    else:
        assert Path(component_merge.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent)
    module = Path(component_merge.__file__)
    print('MERGE', module, hashlib.sha256(module.read_bytes()).hexdigest())


def center(x, y, z):
    pick(0, lambda v: v.co.y == y and v.co.z == z and v.co.x in x)
    assert sum(v.select for v in mesh().verts) == 2
    assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}


def records():
    directory = getattr(C.edit_object, sets.DIRECTORY)
    assert directory.startswith('AMCS1:')
    return json.loads(directory[6:])


def verify(expected):
    before = fixture.state()
    bm = mesh()
    accepted = {}
    for token, label, _, _, record in records():
        try:
            members = component_merge.resolve(bm, token, record)
        except fixture.tracking.TrackingError as exc:
            assert label not in expected, (label, str(exc))
        else:
            assert label in expected, label
            actual = {}
            for domain, indices in members.items():
                seq = (bm.verts, bm.edges, bm.faces)[KINDS.index(domain)]
                seq.ensure_lookup_table()
                actual[domain] = sorted(coords(seq[i]) for i in indices)
            assert actual == expected[label], (label, actual)
            accepted[label] = actual
        assert fixture.state() == before
    assert accepted == expected
    return accepted


def base():
    return {label: {KINDS[domain]: [points]} for label, (domain, points) in CASES.items()}


def mixed():
    result = base()
    result['mixed'] = {k: v for name in ('corner', 'rim', 'cap') for k, v in result[name].items()}
    return result


def add_mixed():
    token = ''
    for name in ('corner', 'rim', 'cap'):
        domain, target = CASES[name]
        pick(domain, lambda item: coords(item) == target)
        token = sets.edit(C, 'ADD' if token else 'CREATE', token=token, name='mixed')


def create():
    build()
    add_mixed()
    center((-1, 1), 1, -1)
    bm = mesh()
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.index_update()
        seq.sort(key=lambda e: -e.index)
    bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    bm.normal_update()
    bmesh.update_edit_mesh(C.edit_object.data)
    verify(mixed())
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert bpy.ops.wm.save_as_mainfile(filepath=str(FILE)) == {'FINISHED'}


def probe(case):
    build()
    if case == 'affected':
        add_mixed()
        center((-1, 1), -1, 1)
    elif case == 'partial':
        center((-1, 1), -1, -1)
    elif case == 'nonadjacent':
        pick(0, lambda v: v.co.x == v.co.y and v.co.z == -1)
        assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    elif case == 'replacement':
        pick(2, lambda face: coords(face) == TOP)
        assert bpy.ops.mesh.duplicate() == {'FINISHED'}
        assert bpy.ops.transform.translate(value=(3, 0, 0)) == {'FINISHED'}
        pick(0, lambda v: coords(v)[0] in TOP)
        assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
        center((-1, 1), 1, -1)
    else:
        center((-1, 1), 1, -1)
        bm = mesh()
        derived, = [v for v in bm.verts if v.co.x == 0]
        if case in ('missing', 'swapped'):
            marker, = [m for m in bm.faces.layers.int.values() if m.name.endswith('_w')]
            if case == 'missing':
                bm.faces.layers.int.remove(marker)
            else:
                a, b = list(derived.link_faces)[:2]
                a[marker], b[marker] = b[marker], a[marker]
        elif case in ('midpoint', 'duplicate'):
            layer, = bm.verts.layers.float_vector.values()
            if case == 'midpoint':
                derived[layer].z += 1
            else:
                a, b = [v for v in bm.verts if v.co.z == 1][:2]
                a[layer] = b[layer]
        elif case == 'parent':
            marker, = [m for m in bm.edges.layers.int.values() if m.name.endswith('_e')]
            next(e for e in bm.edges if e[marker])[marker] = 0
        elif case == 'rewire':
            bm.edges.new([v for v in bm.verts if v.co.z == 1 and v.co.x == v.co.y])
        elif case == 'open':
            bm.faces.remove(next(iter(derived.link_faces)))
        elif case == 'twice':
            center((-1, 1), -1, -1)
        else:
            raise AssertionError(case)
        bm.normal_update()
        bmesh.update_edit_mesh(C.edit_object.data)
    expected = base() if case in ('partial', 'parent') else {}
    if case == 'partial':
        del expected['front']
    elif case == 'parent':
        del expected['rim']
    verify(expected)
    print('PROBE', case, 'accepted', sorted(expected), flush=True)


def production(path):
    for x in (16, 12):
        assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        center((x, x + 1), 5, 1)
        expected = {}
        assert len(records()) == 36
        for _, label, _, _, _ in records():
            domain, a, b = label.split('-')
            a, b = int(a), int(b)
            corners = sorted([(a, b, 1), (a + 1, b, 1), (a, b + 1, 1), (a + 1, b + 1, 1)][:1 << KINDS.index(domain)])
            if not set(corners).intersection(((x, 5, 1), (x + 1, 5, 1))):
                expected[label] = {domain: [corners]}
        assert len(expected) == (36 if x == 16 else 25)
        accepted = verify(expected)
        print('PRODUCTION', x, len(accepted), flush=True)
        (ROOT / f'plate-{x}.json').write_text(json.dumps(accepted, indent=2), encoding='utf8')


def suite():
    setup()
    if ROOT.name == 'reopen':
        assert bpy.ops.wm.open_mainfile(filepath=str(FILE), load_ui=False, use_scripts=False) == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        verify(mixed())
        if (ROOT.parent / 'sets.blend').exists():
            production(ROOT.parent / 'sets.blend')
    else:
        area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
        with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
            create()
            for case in ('affected', 'partial', 'nonadjacent', 'replacement', 'missing', 'swapped',
                         'midpoint', 'duplicate', 'parent', 'rewire', 'open', 'twice'):
                probe(case)
    print('MERGE_DONE', ROOT.name)


suite()
