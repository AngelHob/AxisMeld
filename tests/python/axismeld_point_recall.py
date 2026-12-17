# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check identity scan equivalence, hidden point recall and edit-mode undo."""
import argparse
import hashlib
import importlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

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
        for name in ('component_evidence.py', 'component_sets.py'):
            shutil.copyfile(SCRIPT.parents[2] / 'scripts/modules/axismeld' / name, root / 'modules' / name)
    stage = 'checks'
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
    assert not proc.returncode and data.rstrip().endswith(b'Blender quit') and b'POINT_RECALL_DONE' in data
    assert b'Traceback' not in data and b'Not freed memory blocks' not in data


if not __debug__:
    raise SystemExit('Use Python assertions')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import axismeld
import bmesh
import bpy
from axismeld import component_evidence as evidence, component_tracking as tracking

C = bpy.context
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
if sys.argv[-1] == 'workspace':
    base = WORK.parent / 'modules'
    axismeld.__path__.insert(0, str(base))
    for name in ('component_evidence', 'component_sets'):
        module = importlib.reload(importlib.import_module('axismeld.' + name))
        assert Path(module.__file__).resolve() == base / (name + '.py')
from axismeld import component_sets as sets


def identities(n, owner):
    bm = bmesh.new()
    layer = bm.verts.layers.float_vector.new(tracking.layer_names(owner, 'POINT')[0])
    salt = int(owner[:6], 16)
    for i in range(n):
        v = bm.verts.new((i, 0, 0))
        v[layer] = tracking._encode(i ^ salt)
    bm.verts.ensure_lookup_table()
    first, last = bm.verts[0], bm.verts[-1]
    good = tuple(last[layer])

    def scan(original):
        try:
            return evidence._identities(bm, owner, n, original=original)[0]
        except tracking.TrackingError as exc:
            return str(exc)

    def compare(original=False, *, bulk=False):
        with patch.object(evidence, '_bulk_identities', wraps=evidence._bulk_identities) as spy:
            actual = scan(original)
            assert spy.call_count == int(bulk)
            spy.reset_mock()
        with patch.dict(sys.modules, {'numpy': None}):
            reference = scan(original)
        assert actual == reference
        return actual

    if n == 100_000:
        assert evidence._bulk_identities(bm, layer, salt, n) is not None
        with patch.dict(sys.modules, {'numpy': None}):
            assert evidence._bulk_identities(bm, layer, salt, n) is None
    expected = compare(bulk=100_000 <= n <= 1_000_000)
    assert len(expected) == n and all(k == i for i, k in enumerate(expected))
    if n == 100_000:
        midpoint = tuple((a + b) / 2 for a, b in zip(first[layer], good))
        for bad in (tuple(first[layer]), (0, 0, 0), tracking._encode(n ^ salt), (2048, 0, 1),
                    (1.5, 0, 3.25), (0, 0, float('nan')), (float('inf'), 0, 1), (0, 0, -1),
                    (good[0], good[1], good[2] + 1), midpoint):
            last[layer] = bad
            assert compare(bulk=True) == 'IDENTITY', bad
        last[layer] = good
        bm.verts.index_update()
        bm.verts.sort(key=lambda vert: -vert.index)
        assert compare(original=True, bulk=True) == expected[::-1]
        extra = bm.verts.new((0, 1, 0))
        extra[layer] = midpoint
        interpolated = compare()
        assert interpolated[-1] == tracking._LIMIT and interpolated[:-1] == expected[::-1]
        assert compare(original=True) == 'IDENTITY'
        bm.verts.layers.float_vector.remove(layer)
        assert compare() == 'LAYER'
    bm.free()
    print('IDENTITIES_MATCH', n)


def snapshot():
    def state(obj):
        bm = bmesh.from_edit_mesh(obj.data)
        return (obj.name, sorted(bm.select_mode), bm.faces.active.index if bm.faces.active else None,
                tuple(v.index for v in bm.select_history),
                tuple(tuple((v.hide, v.select) for v in seq) for seq in (bm.verts, bm.edges, bm.faces)))
    return tuple(C.tool_settings.mesh_select_mode), sorted(state(obj) for obj in C.objects_in_mode)


def choose(mode, predicate):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(i == mode for i in range(3))
    for obj in C.objects_in_mode:
        bm = bmesh.from_edit_mesh(obj.data)
        for elem in (bm.verts, bm.edges, bm.faces)[mode]:
            if not elem.hide and predicate(obj, elem):
                elem.select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)


def recall():
    assert bpy.ops.mesh.primitive_cube_add(size=2) == {'FINISHED'}
    a = C.active_object
    assert bpy.ops.mesh.primitive_cube_add(size=2, location=(6, 0, 0)) == {'FINISHED'}
    a.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert len(C.objects_in_mode) == 2
    choose(0, lambda obj, elem: elem.co.x == 1)
    both = sets.edit(C, 'CREATE', name='both')
    choose(0, lambda obj, elem: elem.co.x == 1 and obj == a)
    single = sets.edit(C, 'CREATE', name='single')
    current = sets._select

    def reference(obj, bm, domains, members):
        bm.select_mode = {'VERT'}
        for seq in (bm.faces, bm.edges, bm.verts):
            for elem in seq:
                if elem.select:
                    elem.select_set(False)
        current(obj, bm, domains, members)

    for hide in (False, True):
        if hide:
            choose(0, lambda obj, elem: elem.co.z == 1 and elem.co.y == 1)
            assert bpy.ops.mesh.hide(unselected=False) == {'FINISHED'}
        for src in (0, 1, 2):
            for token in (both, single):
                for member in ('', sets.sets.member_key(a, 'POINT')):
                    results = []
                    for fn in (reference, current):
                        choose(src, lambda obj, elem: True)
                        with patch.object(sets, '_select', fn):
                            missed = sets.recall(C, token, member=member)
                        assert missed == (1 + int(token == both and not member)) * hide
                        for obj in C.objects_in_mode:
                            bm = bmesh.from_edit_mesh(obj.data)
                            included = obj == a or (token == both and not member)
                            assert all(v.select == (included and not v.hide and v.co.x == 1) for v in bm.verts)
                        results.append(snapshot())
                    assert results[0] == results[1], (hide, src, token, member)
    print('RECALL_MATCH', 24)
    C.preferences.edit.use_global_undo = True
    choose(2, lambda obj, elem: True)
    before = snapshot()
    assert bpy.ops.ed.undo_push(message='pre') == {'FINISHED'}
    assert sets.recall(C, both) == 2
    after = snapshot()
    assert before != after
    assert bpy.ops.ed.undo_push(message='post') == {'FINISHED'}
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert before == snapshot()
    assert bpy.ops.ed.redo() == {'FINISHED'}
    assert after == snapshot()
    print('UNDO_REDO_OK')


def large_group():
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert bpy.ops.mesh.primitive_grid_add(x_subdivisions=400, y_subdivisions=250) == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert 100_000 <= len(bmesh.from_edit_mesh(C.edit_object.data).verts) <= 1_000_000
    choose(0, lambda obj, elem: elem.index % 7 == 0)
    sets.edit(C, 'CREATE', name='base')
    choose(0, lambda obj, elem: elem.index % 3 == 0)
    token = sets.edit(C, 'CREATE', name='shared')
    choose(0, lambda obj, elem: elem.index % 5 == 0)
    token = sets.edit(C, 'ADD', token=token)
    for fallback in (False, True):
        choose(2, lambda obj, elem: True)
        with patch.dict(sys.modules, {'numpy': None} if fallback else {}):
            with patch.object(evidence, '_bulk_identities', wraps=evidence._bulk_identities) as spy:
                assert sets.recall(C, token) == 0
                assert spy.called
                spy.reset_mock()
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        assert all(v.select == (i % 3 == 0 or i % 5 == 0) for i, v in enumerate(bm.verts))
        assert all(e.select == all(v.select for v in e.verts) for e in bm.edges)
        assert all(f.select == all(v.select for v in f.verts) for f in bm.faces)
    print('LARGE_GROUP_OK', len(bm.verts))


def suite():
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    for module in (evidence, sets):
        print(module.__file__, hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest())
    for n, prefix in ((99_999, '0'), (100_000, 'f'), (200_000, 'a'), (1_000_000, '9'), (1_000_001, '8')):
        identities(n, prefix * 32)
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
        recall()
        large_group()
    print('POINT_RECALL_DONE')


suite()
