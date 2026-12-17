# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Save the visible face mask with unrelated selection in a private background process."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment

    root = args.output.resolve()
    root.mkdir(parents=True)
    cmd = [str(args.blender.resolve(strict=True)), '--background', '--factory-startup', '--offline-mode',
           '--disable-autoexec', '--threads', '1', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    with log.open('xb') as stream:
        proc = subprocess.run(cmd, env=isolated_environment(root), cwd=root, stdout=stream,
                              stderr=subprocess.STDOUT, timeout=120)
    text = log.read_bytes()
    sys.stdout.buffer.write(text[-3200:])
    if proc.returncode or b'FACE_BOOKMARK_VISIBLE_OK' not in text or b'Traceback' in text:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
import bmesh
from axismeld import face_bookmarks as fb, set_management as sets


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
C = bpy.context
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert fb.available()


def bm():
    value = bmesh.from_edit_mesh(C.active_object.data)
    for elements in (value.verts, value.edges, value.faces):
        elements.ensure_lookup_table()
        elements.index_update()
    return value


def state():
    value = bm()
    return (C.mode, C.active_object.session_uid, tuple(C.tool_settings.mesh_select_mode),
            tuple(sorted(value.select_mode)), value.faces.active.index,
            tuple((type(e).__name__, e.index) for e in value.select_history),
            tuple(tuple((e.select, e.hide) for e in domain) for domain in (value.verts, value.edges, value.faces)))


def directory():
    value = bm()
    return (C.active_object.axismeld_face_bookmarks, C.active_object.axismeld_component_sets,
            tuple(tuple(domain.layers.int.keys()) for domain in (value.verts, value.edges, value.faces)))


def prepare(mode):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(mode == domain for domain in ('VERT', 'EDGE', 'FACE'))
    value = bm()
    value.faces[3].hide_set(True)
    value.select_history.clear()
    value.faces.active = value.faces[2]
    if mode != 'VERT':
        item = value.faces[2] if mode == 'FACE' else value.faces[2].edges[0]
        item.select_set(True)
        value.select_history.add(item)
    bmesh.update_edit_mesh(C.active_object.data, loop_triangles=False, destructive=False)


def check(token, expected):
    assert fb.members(C, token) == {C.active_object: {'FACE': expected}}
    assert not C.active_object.axismeld_component_sets


def rejected(token):
    original = sets._write
    writes = []

    def fail_after(owner, key, value):
        original(owner, key, value)
        if key == fb.DIRECTORY:
            writes.append(value)
            if len(writes) == 1:
                raise RuntimeError('injected')

    before = state(), directory()
    with patch.object(sets, '_write', fail_after):
        try:
            fb.edit(C, 'UPDATE', token=token, visible_faces=(1,))
        except RuntimeError as error:
            assert str(error) == 'injected'
        else:
            raise AssertionError('write should have failed')
    assert len(writes) == 2 and (state(), directory()) == before
    try:
        fb.edit(C, 'UPDATE', token=token, visible_faces=(0, 3))
    except sets.SetError as error:
        assert str(error) == 'UNAVAILABLE'
    else:
        raise AssertionError('hidden face accepted')
    assert (state(), directory()) == before


assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
C.preferences.use_preferences_save = False
mesh = bpy.data.meshes.new('Panels')
mesh.from_pydata([(3 * i + x, y, 0) for i in range(4) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))],
                 [], [tuple(range(i, i + 4)) for i in range(0, 16, 4)])
obj = bpy.data.objects.new('Panels', mesh)
C.scene.collection.objects.link(obj)
C.view_layer.objects.active = obj
obj.select_set(True)
assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
key = ''
for mode, indices in (('VERT', (1, 0)), ('EDGE', (0,)), ('FACE', (1, 0))):
    prepare(mode)
    before = state()
    assert before[2] == tuple(mode == domain for domain in ('VERT', 'EDGE', 'FACE'))
    assert before[4] == 2 and before[-1][2][3][1]
    if mode != 'VERT':
        assert before[5] and any(selected for domain in before[-1] for selected, _ in domain)
    if key:
        new = fb.edit(C, 'UPDATE', token=key, visible_faces=indices)
    else:
        assert not any(flag for domain in before[-1] for flag, hidden in domain)
        new = fb.edit(C, 'CREATE', name='Mask', visible_faces=indices)
    assert new and key != new and state() == before
    key = new
    check(key, tuple(sorted(indices)))
    print('MASK', mode, indices, flush=True)

rejected(key)
check(key, (0, 1))
assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
path = ROOT / 'mask.blend'
assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
assert bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False, load_ui=False) == {'FINISHED'}
assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
check(key, (0, 1))
(ROOT / 'result.json').write_text(json.dumps(dict(passed=True, faces=[0, 1], modes=3, reopened=True)), encoding='utf-8')
print('FACE_BOOKMARK_VISIBLE_OK', flush=True)
