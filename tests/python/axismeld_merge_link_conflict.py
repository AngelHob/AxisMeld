# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Link two independently collapsed cubes with opposite native order notes."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def launch():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    command = [str(args.blender.resolve(strict=True)), '--background', '--factory-startup',
               '--offline-mode', '--disable-autoexec', '--threads', '1', '--python-exit-code', '1',
               '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    with log.open('xb') as stream:
        proc = subprocess.run(command, cwd=root, env=isolated_environment(root), timeout=90,
                              stdout=stream, stderr=subprocess.STDOUT)
    output = log.read_bytes()
    if proc.returncode or b'MERGE_LINK_OK' not in output or b'Traceback' in output:
        sys.stdout.buffer.write(output[-2500:])
        raise SystemExit(1)
    print((root / 'result.json').read_text('utf8'))


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
import bmesh
from axismeld import component_sets, menubar_runtime

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
A, B, FAR = (-1, -1, -1), (1, -1, -1), (-1, 1, 1)
CENTER, SENTINEL = (0, -1, -1), (1, -1, 1)
checks = []


def action(verb, name):
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(area=area, region=region):
        token = ''
        if verb == 'SELECT':
            token, = [t for t, label, domain in component_sets.rows(C) if label == name and domain == 'POINT']
        return bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', False, action=verb, token=token,
                                              name=name, source=menubar_runtime.source_token(C))


def mesh():
    return bmesh.from_edit_mesh(C.object.data)


def pick(*coords):
    C.tool_settings.mesh_select_mode = (True, False, False)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = mesh()
    bm.select_history.clear()
    for co in coords:
        v, = [v for v in bm.verts if tuple(v.co) == co]
        v.select_set(True)
        bm.select_history.add(v)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.object.data, destructive=False, loop_triangles=False)


def begin(obj):
    if C.selected_objects:
        assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
    assert not C.selected_objects
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}


def finish():
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def state():
    bm = mesh()
    return (tuple(C.tool_settings.mesh_select_mode), [tuple(v.co) for v in bm.verts if v.select],
            [tuple(v.co) for v in bm.select_history], [e.select for e in bm.edges], [f.select for f in bm.faces])


def verify(stage, winner=None):
    before = getattr(C.object, component_sets.DIRECTORY)
    for label in ('A', 'B', 'Far'):
        pick(SENTINEL)
        initial = state()
        status = action('SELECT', label)
        result = state()
        print(stage, C.object.name, label, status, result[1], flush=True)
        if label == 'Far' or label == winner:
            assert status == {'FINISHED'} and result[1] == [FAR if label == 'Far' else CENTER]
        else:
            assert status == {'CANCELLED'} and result == initial
        assert getattr(C.object, component_sets.DIRECTORY) == before
        checks.append([stage, C.object.name, label, next(iter(status))])


def collapse(obj, first, last):
    begin(obj)
    bm = mesh()
    bm.verts.index_update()
    bm.verts.sort(key=lambda v: {first: -2, last: -1}.get(tuple(v.co), v.index))
    bm.verts.index_update()
    bmesh.update_edit_mesh(obj.data)
    pick(last, first)
    assert [tuple(v.co) for v in bm.verts if v.select] == [first, last]
    assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    notes = {}
    for token, label, _, _, record in component_sets._read(obj):
        if label == 'Far':
            continue
        tag, start, end, _ = record['mergeCenter']
        assert tag == 'AMMC1' and start != end
        notes[label] = (token, record.get('owner', token), start, end)
    verify('separate', 'A' if first == A else 'B')
    finish()
    return notes


def linked(stage):
    a, b = bpy.data.objects['Original'], bpy.data.objects['Copy']
    assert a.data == b.data and a.data.users == 2
    for obj in (a, b):
        begin(obj)
        verify(stage, 'B' if obj == b else None)
        finish()


original = C.object
original.name = 'Original'
begin(original)
for label, coord in (('A', A), ('B', B), ('Far', FAR)):
    pick(coord)
    assert action('CREATE', label) == {'FINISHED'}
finish()
assert bpy.ops.object.duplicate(linked=False) == {'FINISHED'}
copy = C.object
copy.name = 'Copy'
assert original.data != copy.data
left = collapse(original, A, B)
right = collapse(copy, B, A)
for label in ('A', 'B'):
    token, owner, start, end = left[label]
    assert right[label] == (token, owner, end, start)
original.select_set(True)
copy.select_set(True)
C.view_layer.objects.active = copy
assert bpy.ops.object.make_links_data(type='OBDATA') == {'FINISHED'}
linked('linked')
path = ROOT / 'linked.blend'
assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
linked('reopened')
original, copy = bpy.data.objects['Original'], bpy.data.objects['Copy']
shared = copy.data
assert original.data == shared
bpy.data.objects.remove(copy, do_unlink=True)
C.view_layer.update()
assert original.data == shared and shared.users == 1
begin(original)
verify('single-after-unlink')
finish()
assert len(checks) == 21
(ROOT / 'result.json').write_text(json.dumps(checks, indent=2), 'utf8')
print('MERGE_LINK_OK', flush=True)
