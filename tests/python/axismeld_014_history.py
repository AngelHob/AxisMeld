# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Factory/offline tests. AXISMELD_TEST_ARTIFACTS must point at an isolated directory."""

from base64 import b64encode
import os
from pathlib import Path
from unittest.mock import patch
import zlib

import bmesh
import bpy
from mathutils import Matrix

from axismeld import construction_history_data as data, construction_history_mesh as history


C = bpy.context
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert data.clear_cache in bpy.app.handlers.load_post and data.clear_cache not in bpy.app.handlers.load_pre
C.preferences.use_preferences_save = False


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def cube():
    if C.edit_object:
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add()
    obj = C.object
    for label in ('Body', 'Top'):
        obj.data.materials.append(bpy.data.materials.new(label))
    obj.data.uv_layers.new(name='第二套')
    obj.data.uv_layers.active_index = 1
    obj.data.uv_layers[1].active_render = True
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = mesh()
    top = next(f for f in bm.faces if f.normal.z > .9)
    top.material_index = 1
    top.select_set(True)
    bm.faces.active = top
    for i, layer in enumerate(bm.loops.layers.uv.values()):
        for f in bm.faces:
            for l in f.loops:
                l[layer].uv.x += i * 2
                l[layer].pin_uv = f.normal.z < -.9
    bmesh.update_edit_mesh(obj.data)
    return obj


def recipe():
    return data.load(C.edit_object.data, mesh(), data.header(mesh()))


def call(action, **kwargs):
    op = getattr(bpy.ops.mesh, 'axismeld_history_' + action)
    assert op(**kwargs) == {'FINISHED'}, (action, kwargs)


def state():
    bm = mesh()
    return (data.digest(history.snapshot(bm)), data.header(bm), tuple(v.select for v in bm.verts),
            tuple(e.select for e in bm.edges), tuple(f.select for f in bm.faces),
            sorted(C.object.data.attributes.keys()), len(bpy.data.meshes), len(bpy.data.objects))


def reject(action, **kwargs):
    before = state()
    op = getattr(bpy.ops.mesh, 'axismeld_history_' + action)
    assert op(**kwargs) == {'CANCELLED'}, (action, kwargs)
    assert before == state(), ('unsafe change', action, kwargs)


def chain():
    obj = cube()
    before = state()
    call('extrude', height=.375)
    assert state() != before and len(mesh().verts) == 12
    assert all(not k.startswith(data.PREFIX) for k in mesh().verts.layers.string.keys())
    cap = mesh().faces.active
    edge = cap.edges[0]
    coords = sorted(v.co.xy[:] for v in edge.verts)
    bpy.ops.mesh.select_mode(type='EDGE')
    bpy.ops.mesh.select_all(action='DESELECT')
    edge.select_set(True)
    call('bevel', width=.02, segments=2)
    initial = recipe()
    assert len(initial['bevel'][0]) == 1
    assert all(abs(sum(w for _, w in items) - 1) < 1e-4 for _, items in initial['sources'])
    assert any(generated and len(items) > 1 for generated, items in initial['sources'])
    assert not mesh().verts.layers.deform
    count = len(mesh().verts)
    call('edit', height=.75, segments=5)
    edited = recipe()
    assert len(mesh().verts) > count and edited['bevel'][:2] == initial['bevel'][:2]
    assert abs(max(v.co.z for v in mesh().verts) - 1.75) < 1e-6
    assert all(min((abs(v.co.x - x) + abs(v.co.y - y)) for x, y in coords) < .05
               for f in mesh().faces if f.select for v in f.verts)
    assert any(f.select for f in mesh().faces)
    assert any(f.material_index == 1 for f in mesh().faces)
    assert obj.data.uv_layers.active_index == 1 and obj.data.uv_layers[1].active_render
    for i, layer in enumerate(mesh().loops.layers.uv.values()):
        assert all(l[layer].pin_uv and l[layer].uv.x >= i * 2
                   for f in mesh().faces if f.normal.z < -.9 for l in f.loops)
    reject('edit', height=.001)
    reject('edit', segments=99)
    reject('bevel')
    before = state()
    with patch.object(data, 'publish', side_effect=RuntimeError('injected commit failure')):
        reject('edit', width=.03)
    assert state() == before
    print('history_chain_reference_rollback_pass', flush=True)


def save(name):
    path = ART / ('history014-' + name + '.blend')
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=False) == {'FINISHED'}
    return path


def files():
    baseline = save('session')
    call('store', save_in_file=True)
    expected = recipe()
    path = save('persistent')
    print('history_file_bytes', baseline.stat().st_size, path.stat().st_size,
          'delta', path.stat().st_size - baseline.stat().st_size, flush=True)
    assert bpy.ops.wm.open_mainfile(filepath=str(path)) == {'FINISHED'}
    assert not data._cache and recipe() == expected
    call('edit', height=1.25)
    saved = C.object
    bpy.ops.object.mode_set(mode='OBJECT')
    original = saved.data
    assert bpy.ops.object.duplicate(linked=False) == {'FINISHED'}
    assert C.object.data != original
    bpy.ops.object.mode_set(mode='EDIT')
    call('edit', height=.5)
    assert max(v.co.z for v in original.vertices) == 2.25
    assert max(v.co.z for v in mesh().verts) == 1.5
    call('store', save_in_file=False)
    assert not mesh().verts.layers.string
    output = history.snapshot(mesh())
    call('clear')
    assert output == history.snapshot(mesh()) and not data.header(mesh())
    assert not any(k.startswith(data.PREFIX) for k in C.object.data.attributes.keys())
    assert bpy.ops.wm.open_mainfile(filepath=str(baseline)) == {'FINISHED'}
    reject('edit', height=.6)
    call('clear')
    print('history_file_copy_session_clear_pass', flush=True)


def corruption():
    cube()
    call('enable')
    call('extrude', height=.5)
    bm = mesh()
    marker = bm.verts.layers.float_vector[data.header(bm)]
    a, b = list(bm.verts)[:2]
    keep = a[marker].copy()
    a[marker] = b[marker]
    reject('edit', height=.75)
    a[marker] = keep
    uv = next(iter(bm.faces)).loops[0][bm.loops.layers.uv[0]]
    old = uv.uv.copy()
    uv.uv.x += 1e-5
    reject('edit', height=.75)
    uv.uv = old
    call('bevel', width=.04, segments=3)
    broken = recipe()
    broken['bevel'][0][0] = [-928, -911]
    data.strip(bm, data.header(bm))
    data.publish(data.attach(C.object.data, bm, broken, False))
    reject('edit', height=.8)
    call('clear')
    cube()
    call('extrude', height=.65)
    call('store', save_in_file=True)
    bm = mesh()
    layer = bm.verts.layers.string[0]
    next(iter(bm.verts))[layer] = b'invalid'
    reject('edit', height=.9)
    call('clear')
    for blob in (data._encode(dict(version=2)), data._encode(dict(script='invalid')),
                 b64encode(zlib.compress(b'A' * (data._LIMIT + 1)))):
        try:
            data._decode(blob)
        except ValueError:
            continue
        raise AssertionError('unexpected payload decoded')
    print('history_identity_limits_corruption_pass', flush=True)


def protected():
    obj = cube()
    shared = obj.copy()
    C.scene.collection.objects.link(shared)
    reject('enable')
    bpy.data.objects.remove(shared, do_unlink=True)
    obj.vertex_groups.new(name='Locked').lock_weight = True
    reject('extrude')
    obj.vertex_groups.clear()
    bm = mesh()
    bm.faces.layers.int.new('component_set')
    reject('enable')
    obj = cube()
    bpy.ops.object.mode_set(mode='OBJECT')
    obj.shape_key_add(name='Basis')
    bpy.ops.object.mode_set(mode='EDIT')
    reject('enable')
    obj = cube()
    bpy.ops.object.mode_set(mode='OBJECT')
    obj.data.vertices[0].keyframe_insert('co', frame=1)
    action = obj.data.animation_data.action
    bpy.ops.object.mode_set(mode='EDIT')
    reject('enable')
    assert obj.data.animation_data.action == action
    cube()
    bm = mesh()
    bmesh.ops.create_cube(bm, size=2)
    bm.normal_update()
    reject('enable')
    cube()
    bm = mesh()
    bmesh.ops.create_cube(bm, size=2, matrix=Matrix.Translation((2.0001, 0, 0)))
    bm.normal_update()
    call('enable')
    call('clear')
    print('history_static_protection_pass', flush=True)


def menu_and_seams():
    from axismeld import construction_history as ui

    def check(*expected):
        actions = ('enable', 'extrude', 'bevel', 'edit', 'store', 'session', 'clear')
        actual = tuple(k for k in actions if ui.action_state(C, k))
        assert actual == expected, (actual, expected)

    cube()
    check('enable', 'extrude')
    bm = mesh()
    bm.faces.active.edges[0].seam = True
    call('enable')
    check('extrude', 'store', 'clear')
    reject('store', save_in_file=True)
    call('extrude', height=.28)
    check('bevel', 'edit', 'store', 'clear')
    assert any(e.seam for e in mesh().edges)
    reject('store', save_in_file=True)
    for edge in mesh().edges:
        edge.seam = False
    reject('edit', height=.35)
    call('clear')
    check('enable', 'extrude')
    call('enable')
    call('store', save_in_file=True)
    check('extrude', 'session', 'clear')
    call('clear')
    print('history_menu_seam_pass', flush=True)


def multiple_faces():
    cube()
    bm = mesh()
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=1, use_grid_fill=True)
    bm.normal_update()
    bpy.ops.mesh.select_all(action='DESELECT')
    for f in bm.faces:
        if f.normal.z > .99:
            f.select_set(True)
    bmesh.update_edit_mesh(C.object.data)
    call('extrude', height=.4)
    call('bevel', width=.03, segments=2)
    assert len(recipe()['bevel'][0]) == 8
    call('edit', height=.55, width=.06)
    assert len(recipe()['bevel'][0]) == 8
    print('history_region_pass', flush=True)


def clear_rollback():
    obj = cube()
    call('extrude', height=.34)
    call('store', save_in_file=True)
    initial = recipe()
    bm = mesh()
    bm.faces.layers.int.new('created_after_history')
    update = bmesh.update_edit_mesh
    calls = []

    def fail_once(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError('injected clear failure')
        return update(*args, **kwargs)

    with patch.object(bmesh, 'update_edit_mesh', fail_once):
        reject('clear')
    assert len(calls) == 2 and initial == recipe()
    before = history.snapshot(mesh())
    call('clear')
    assert before == history.snapshot(mesh()) and 'created_after_history' in obj.data.attributes.keys()
    assert not data.header(mesh()) and not mesh().verts.layers.string
    cube()
    bm = mesh()
    weights = bm.verts.layers.deform.verify()
    next(iter(bm.verts))[weights][0] = .8
    reject('enable')
    assert abs(next(iter(bm.verts))[weights][0] - .8) < 1e-6
    print('history_clear_rollback_orphan_weight_pass', flush=True)


def reordered_and_copied():
    obj = cube()
    call('extrude', height=.55)
    bm = mesh()
    original = state()
    bm.verts.index_update()
    bm.verts.sort(key=lambda v: -v.index)
    bm.verts.index_update()
    bmesh.update_edit_mesh(obj.data)
    assert state()[0] != original[0] and len(bm.verts) == 12
    reject('edit', height=.8)
    call('clear')
    cube()
    call('extrude', height=.26)
    source = C.object
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.duplicate(linked=False)
    bpy.ops.object.mode_set(mode='EDIT')
    reject('edit', height=.81)
    call('clear')
    assert any(a.name.startswith(data.PREFIX) for a in source.data.attributes)
    assert not data.header(mesh())
    print('history_reorder_and_session_copy_pass', flush=True)


reordered_and_copied()
clear_rollback()
menu_and_seams()
multiple_faces()
chain()
files()
corruption()
protected()
print('AXISMELD_014_HISTORY_PASS', flush=True)
