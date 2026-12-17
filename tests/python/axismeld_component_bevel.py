# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check a flat interior bevel and persisted component sets in isolated background sessions."""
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


def launch():
    sys.path.insert(0, str(SCRIPT.parent))
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--workspace', action='store_true', help='Load private copies of the two changed modules')
    args = parser.parse_args()
    root = args.output.resolve()
    binary = args.blender.resolve(strict=True)
    assert not root.is_relative_to(binary.parent) and not args.output.is_symlink()
    root.mkdir(parents=True)
    if args.workspace:
        (root / 'modules').mkdir()
        for name in ('component_bevel.py', 'component_sets.py'):
            shutil.copyfile(SCRIPT.parents[2] / 'scripts/modules/axismeld' / name, root / 'modules' / name)
    for stage in ('edit', 'reopen'):
        work = root / stage
        work.mkdir()
        cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
        if args.workspace:
            cmd.append('workspace')
        log = work / 'events.log'
        with log.open('xb') as stream:
            proc = subprocess.run(cmd, cwd=work, env=isolated_environment(work), stdout=stream,
                                  stderr=subprocess.STDOUT, timeout=120)
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2400:])
        assert not proc.returncode and data.rstrip().endswith(b'Blender quit') and b'BEVEL_DONE' in data
        assert b'Traceback' not in data and b'Not freed memory blocks' not in data
    assert (root / 'edit/positions.json').read_bytes() == (root / 'reopen/positions.json').read_bytes()


if not __debug__:
    raise SystemExit('Use Python assertions')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import axismeld
import bmesh
import bpy
from axismeld import component_evidence as evidence, component_tracking as tracking
from axismeld.set_management import SetError

C = bpy.context
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
FILE = WORK.parent / 'bevel.blend'
if sys.argv[-1] == 'workspace':
    base = WORK.parent / 'modules'
    axismeld.__path__.insert(0, str(base))
    for name in ('component_bevel', 'component_sets'):
        module = importlib.reload(importlib.import_module('axismeld.' + name))
        assert Path(module.__file__).resolve() == base / (name + '.py')
from axismeld import component_bevel as bevel, component_sets as sets


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def elements(domain):
    return mesh().edges if domain == 'EDGE' else mesh().faces


def positions(item):
    return sorted(tuple(v.co) for v in item.verts)


def targets():
    for x in (-1, 0, 1):
        yield f'edge{x}', 'EDGE', [(x, 0, 4), (x + 1, 0, 4)]
        for y in (-1, 0):
            yield f'face{x}_{y}', 'FACE', [(a, b, 4) for a in (x, x + 1) for b in (y, y + 1)]


def pick(domain, points):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (False, domain == 'EDGE', domain == 'FACE')
    element, = [e for e in elements(domain) if positions(e) == points]
    element.select_set(True)
    mesh().select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def build(width=.125, segments=2):
    if C.mode != 'OBJECT':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert bpy.ops.mesh.primitive_cube_add(size=8) == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.mesh.subdivide(number_cuts=7) == {'FINISHED'}
    for label, domain, corners in targets():
        pick(domain, corners)
        sets.edit(C, 'CREATE', name=label)
    pick('EDGE', [(0, 0, 4), (1, 0, 4)])
    assert bpy.ops.mesh.bevel(offset=width, segments=segments, affect='EDGES') == {'FINISHED'}


def check():
    bm = mesh()
    rows = {label: (token, record) for token, label, _, _, record in sets._read(C.edit_object)}
    result = {}
    for label, domain, corners in targets():
        token, record = rows[label]
        try:
            evidence.resolve(bm, token, record)
        except tracking.TrackingError as exc:
            assert str(exc) == 'BOUNDARY', (label, exc)
        else:
            raise AssertionError('Fixture no longer needs bevel recovery: ' + label)
        lo, hi = corners[0], corners[-1]
        expected = [item for item in elements(domain)
                    if all(z == 4 and lo[0] <= x <= hi[0] and lo[1] <= y <= hi[1] for x, y, z in positions(item))]
        measure = sum(item.calc_area() if domain == 'FACE' else item.calc_length() for item in expected)
        assert abs(measure - 1) < 1e-5 and len(expected) == (1 if label == 'edge0' else 2)
        reference = sorted(positions(item) for item in expected)
        assert not sets.recall(C, token)
        actual = sorted(positions(item) for item in elements(domain) if item.select)
        assert actual == reference, (label, actual)
        result[label] = actual
    print('EXACT', len(result), flush=True)
    return result


def state():
    bm = mesh()
    return (tuple(C.tool_settings.mesh_select_mode), tuple(bm.select_history), bm.faces.active,
            *(tuple(e.select for e in seq) for seq in (bm.verts, bm.edges, bm.faces)))


def negative(case):
    build(segments=int(case) if case.isdigit() else 2)
    bm = mesh()
    records = sets._read(C.edit_object)
    owner = records[0][0]
    points = bm.verts.layers.float_vector[tracking.layer_names(owner, 'POINT')[0]]
    marker = bm.faces.layers.int['.axm_' + owner + '_w']
    new = {v for v in bm.verts if tracking._decode(v[points]) is None}
    if not case.isdigit():
        assert len(new) == 6
        v = next(iter(new))
        if case == 'point':
            v[points].z += 1000
        elif case == 'origin':
            a, b = [f for f in bm.faces if all(p.co.z == -4 for p in f.verts)][:2]
            a[marker], b[marker] = b[marker], a[marker]
        elif case == 'offset':
            v.co.z += .125
        elif case == 'flip':
            bmesh.ops.reverse_faces(bm, faces=[next(iter(v.link_faces))])
        elif case == 'zero':
            v.co = next(e.other_vert(v).co for e in v.link_edges if e.other_vert(v) not in new)
        elif case == 'missing':
            bm.faces.layers.int.remove(marker)
        elif case == 'wire':
            bm.edges.new([p for p in bm.verts if tuple(p.co) in ((0, 0, 4), (1, 1, 4))])
        elif case == 'parents':
            for token, _, _, _, record in records:
                domain = record['domain']
                seq, store = tracking._store(bm, domain)
                layer = store[tracking.layer_names(token, domain)[1]]
                for e in seq:
                    e[layer] = 0
        else:
            raise AssertionError(case)
        bm.normal_update()
        bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False)
    before = state()
    for token, label, _, _, record in records:
        try:
            bevel.resolve(bm, token, record)
        except tracking.TrackingError:
            pass
        else:
            raise AssertionError((case, label))
        try:
            sets.recall(C, token)
        except SetError as exc:
            assert str(exc) == 'TOPOLOGY' and state() == before
        else:
            raise AssertionError((case, label))
    print('REJECT', case, len(records), flush=True)


def suite():
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    for module in (bevel, sets):
        path = Path(module.__file__).resolve()
        if sys.argv[-1] != 'workspace':
            assert path.is_relative_to(Path(bpy.app.binary_path).resolve().parent)
        print('MODULE', path, hashlib.sha256(path.read_bytes()).hexdigest())
    if WORK.name == 'reopen':
        assert bpy.ops.wm.open_mainfile(filepath=str(FILE), load_ui=False, use_scripts=False) == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        result = check()
    else:
        area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
        with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
            for case in ('point', 'origin', 'offset', 'flip', 'zero', 'missing', 'wire', 'parents', '1', '3', '4', '6'):
                negative(case)
            for width in (.01, .0625, .171, .25, .37):
                build(width)
                check()
            bm = mesh()
            for seq in (bm.verts, bm.edges, bm.faces):
                seq.index_update()
                seq.sort(key=lambda item: -item.index)
            bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
            next(v for v in bm.verts if tuple(v.co) == (-4, -4, -4)).co.z += .125
            bm.normal_update()
            bmesh.update_edit_mesh(C.edit_object.data)
            result = check()
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            assert bpy.ops.wm.save_as_mainfile(filepath=str(FILE)) == {'FINISHED'}
    (WORK / 'positions.json').write_text(json.dumps(result, sort_keys=True, indent=2), encoding='utf8')
    print('BEVEL_DONE', WORK.name)


suite()
