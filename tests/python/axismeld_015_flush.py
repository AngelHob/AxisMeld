# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One private desktop run of the large edit-mesh flush and object index remap."""

import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

import bmesh
import bpy
from mathutils import Vector


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert ART.is_relative_to(ROOT)
ART.mkdir(parents=True, exist_ok=True)
OUT = Path(tempfile.mkdtemp(prefix='flush015-', dir=ART))
C.preferences.use_preferences_save = C.preferences.view.show_splash = False

CUBES = 60
OLD = CUBES * 8
TOTAL = OLD + 8
TRACK = (0, 4, 5, 6, 7, OLD // 2, OLD - 1)
KEYS = ('Basis', 'Parent', 'Child')
FACES = ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5),
         (2, 3, 7, 6), (3, 0, 4, 7))
CORNERS = [(x, y, z) for z in (-1, 1) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def row(i, dz=0.):
    shell, corner = divmod(i, 8)
    x, y, z = CORNERS[corner]
    parent = Vector((4 * (shell % 10) + x, 4 * (shell // 10) + y, z + dz))
    basis = parent - Vector(((i + 1) / 2048, (i % 13) / 256, .0625))
    child = parent + Vector((.03125, (i + 1) / 4096, -(i % 7) / 128))
    return tuple(basis), tuple(parent), tuple(child)


ORIGINAL = [row(i) for i in range(OLD)]
NEW = [row(i, z) for z in (.125, .25) for i in range(4, 8)]
FINAL = NEW + ORIGINAL[::-1]
RANK = {r[1]: i for i, r in enumerate(FINAL)}
assert len(RANK) == TOTAL


def record(phase, **fields):
    line = json.dumps(dict(phase=phase, **fields))
    with (OUT / 'events.jsonl').open('a', encoding='utf8') as stream:
        print(line, file=stream)
    print('FLUSH015', line, flush=True)


def link(name, data=None):
    obj = bpy.data.objects.new(name, data)
    C.scene.collection.objects.link(obj)
    return obj


def fixture():
    bpy.ops.object.select_all(action='DESELECT')
    me = bpy.data.meshes.new('FlushMesh')
    faces = [tuple(8 * j + v for v in f) for j in range(CUBES) for f in FACES]
    me.from_pydata([r[0] for r in ORIGINAL], [], faces)
    me.update()
    assert (len(me.vertices), len(me.edges), len(me.polygons)) == (OLD, 720, 360)
    ob = link('FlushOwner', me)
    ob.select_set(True)
    C.view_layer.objects.active = ob
    _, parent, child = [ob.shape_key_add(name=name, from_mix=False) for name in KEYS]
    child.relative_key = parent
    for i, (_, q, r) in enumerate(ORIGINAL):
        parent.data[i].co = q
        child.data[i].co = r
    parent.value, child.value = .5, .25
    ob.active_shape_key_index = 1
    target = link('FlushHookTarget')
    hook = ob.modifiers.new('ExistingPoints', 'HOOK')
    hook.object = target
    hook.vertex_indices_set(tuple(range(OLD)))
    children = {}
    for i in TRACK:
        child_ob = link('FollowOldPoint_%03d' % i)
        child_ob.parent = ob
        child_ob.parent_type = 'VERTEX'
        child_ob.parent_vertices = (i, 0, 0)
        children[i] = child_ob
    C.view_layer.update()
    return ob, target, children


def bindings(ob, target, children, mapped):
    hook = ob.modifiers['ExistingPoints']
    assert hook.type == 'HOOK' and hook.object == target
    indices = tuple(hook.vertex_indices)
    expected = set(range(8, TOTAL)) if mapped else set(range(OLD))
    assert len(indices) == OLD and set(indices) == expected, (
        'hook', len(indices), sorted(set(indices) - expected)[:12], sorted(expected - set(indices))[:12])
    actual = {}
    for old, child in children.items():
        assert child.parent == ob and child.parent_type == 'VERTEX'
        actual[old] = child.parent_vertices[0]
        wanted = TOTAL - 1 - old if mapped else old
        assert actual[old] == wanted, ('parent', old, actual[old], wanted)
        if mapped:
            assert wanted >= 8 and FINAL[wanted] == ORIGINAL[old]
    return actual


def check_mesh(ob, rows):
    me = ob.data
    assert ob.active_shape_key_index == 1 and me.shape_keys.use_relative
    blocks = me.shape_keys.key_blocks
    assert tuple(blocks.keys()) == KEYS
    assert tuple(k.relative_key.name for k in blocks) == ('Basis', 'Basis', 'Parent')
    assert len(me.vertices) == len(rows) and all(len(k.data) == len(rows) for k in blocks)
    for i, expected in enumerate(rows):
        co = tuple(me.vertices[i].co)
        assert co == expected[0], ('mesh Basis', i, co, expected[0])
        actual = tuple(tuple(block.data[i].co) for block in blocks)
        assert actual == expected, ('key data', i, actual, expected)


def check_edit(me):
    bm = bmesh.from_edit_mesh(me)
    assert (len(bm.verts), len(bm.edges), len(bm.faces)) == (TOTAL, 736, 368)
    assert len(bm.edges) + len(bm.faces) > 1024
    layers = [bm.verts.layers.shape[name] for name in KEYS]
    for i, v in enumerate(bm.verts):
        assert tuple(v.co) == FINAL[i][1], ('edit order', i, v.co)
        actual = tuple(tuple(v[layer]) for layer in layers)
        assert actual == FINAL[i], ('edit keys', i, actual, FINAL[i])


def select_top(me):
    bm = bmesh.from_edit_mesh(me)
    bm.verts.index_update()
    assert len(bm.edges) + len(bm.faces) > 1024
    top, = [f for f in bm.faces if {v.index for v in f.verts} == {4, 5, 6, 7}]
    top.select_set(True)
    bm.faces.active = top
    bm.normal_update()
    bmesh.update_edit_mesh(me)


def reorder(me):
    bm = bmesh.from_edit_mesh(me)
    assert len(bm.verts) == TOTAL
    # All positions are distinct dyadic coordinates, so this order is independent of allocation.
    assert {tuple(v.co) for v in bm.verts} == set(RANK)
    bm.verts.sort(key=lambda v: RANK[tuple(v.co)])
    bm.verts.index_update()
    bmesh.update_edit_mesh(me)


def run():
    ob, target, children = fixture()
    check_mesh(ob, ORIGINAL)
    before = bindings(ob, target, children, False)
    record('before', parents=before, old=OLD, edges_plus_faces=1080)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    select_top(ob.data)
    assert bpy.ops.mesh.axismeld_extrude_faces(
        'EXEC_DEFAULT', False, thickness=.25, offset=0., divisions=2,
        keep_faces_together=False) == {'FINISHED'}
    reorder(ob.data)
    check_edit(ob.data)
    assert bindings(ob, target, children, False) == before
    assert len(ob.data.vertices) == OLD
    record('reordered', new_indices=list(range(8)), edges_plus_faces=1104)
    assert ob.update_from_editmode()
    assert C.edit_object == ob and C.mode == 'EDIT_MESH'
    remapped = bindings(ob, target, children, True)
    check_mesh(ob, FINAL)
    check_edit(ob.data)
    record('flushed', parents=remapped, hook_old=OLD, hook_new=0)
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert bindings(ob, target, children, True) == remapped
    check_mesh(ob, FINAL)
    result = dict(old=OLD, new=8, hook_members=OLD, before=before, after=remapped,
                  edges_plus_faces=len(ob.data.edges) + len(ob.data.polygons),
                  shape_layers=KEYS, in_edit_flush=True, exit_checked=True)
    (OUT / 'result.json').write_text(json.dumps(result, indent=2), 'utf8')
    print('AXISMELD_015_FLUSH_PASS', OUT, flush=True)


def tick():
    try:
        print('FLUSH015_OUTPUT', OUT, flush=True)
        win, = C.window_manager.windows
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            run()
    except Exception:
        record('fail', traceback=traceback.format_exc())
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    bpy.ops.wm.quit_blender()
    return None


if __name__ == '__main__':
    bpy.app.timers.register(tick, first_interval=1.)
