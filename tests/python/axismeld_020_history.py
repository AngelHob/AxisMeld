# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline background. Exercise only the new preview and dialog bindings."""

import os
from pathlib import Path
from types import SimpleNamespace

import bmesh
import bpy

from axismeld import construction_history as ui, construction_history_data as data, construction_history_mesh as mesh


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False


def live():
    return bmesh.from_edit_mesh(C.edit_object.data)


def component_value():
    bm = live()
    return next(iter(bm.faces))[bm.faces.layers.int['component_set']]


def cube():
    if C.edit_object:
        bpy.ops.object.mode_set(mode='OBJECT')
    assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
    obj = C.object
    obj.data.uv_layers.new(name='Lightmap')
    assert len(obj.data.uv_layers) == 2
    obj.data.materials.append(bpy.data.materials.new('Original'))
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = live()
    bm.faces.active = next(f for f in bm.faces if f.normal.z > .99)
    bm.faces.active.select_set(True)
    for loop in bm.faces.active.loops:
        loop[bm.loops.layers.uv[1]].uv.x += 3
        loop[bm.loops.layers.uv[1]].pin_uv = True
    bmesh.update_edit_mesh(obj.data)
    return obj


def state():
    return mesh.origin(C), data._cache.copy(), len(bpy.data.meshes), len(bpy.data.objects)


def dialog(action='extrude'):
    op = ui._Adjust()
    op.action, op.height, op.width, op.segments = action, .5, .03, 2
    op.properties = SimpleNamespace(is_property_set=lambda name: True)
    op.report = lambda level, message: setattr(op, 'warning', message)
    op._origin = mesh.origin(C)
    before = state()
    assert op.check(C) and before == state()
    return op


def reject(op):
    before = state()
    op.height += .125
    assert op.check(C) and op._error and not (op._lines or op._changed or op._summary)
    assert op.execute(C) == {'CANCELLED'} and op.warning
    assert state() == before


def reject_clear(owner):
    before = state()
    try:
        mesh.clear(C, owner)
    except ValueError:
        assert state() == before
        return
    raise AssertionError('Cleared a different generation or mesh')


obj = cube()
op = dialog()
assert not op._error and len(op._lines) == len(op._changed) == 8, op._error
assert len(op._summary) == 3 and '8 → 12' in op._summary[1] and '6 → 10' in op._summary[1]
assert '2' in op._summary[2]
assert all({round(a.z, 4), round(b.z, 4)} == {1., 1.5} for a, b in zip(op._changed[::2], op._changed[1::2]))
obj.location.x += 2
C.view_layer.update()
reject(op)
op = dialog()
obj.data.materials[0] = bpy.data.materials.new('Replacement')
reject(op)
op = dialog()
uv = obj.data.uv_layers
uv.active_index = 1 - uv.active_index
reject(op)
op = dialog()
bm = live()
loop = bm.faces.active.loops[0]
loop.uv_select_vert = not loop.uv_select_vert
reject(op)
op = dialog()
# Keep only the ordinal across rejection, which asserts identical ordered geometry.
bm = live()
index = next(i for i, v in enumerate(bm.verts) if not v.select)
bm.verts.ensure_lookup_table()
bm.verts[index].select = True
reject(op)
bm = live()
bm.verts.ensure_lookup_table()
assert bm.verts[index].select
bm.verts[index].select = False
op = dialog()
bm = live()
bm.faces.active.loops[0][bm.loops.layers.uv[1]].uv.y += .001
reject(op)
print('HISTORY_020_INPUT_GUARDS_PASS', flush=True)

op = dialog()
assert op.execute(C) == {'FINISHED'}
assert len(live().verts) == 12 and len(live().faces) == 10
first = mesh.owner(obj, live())
op = dialog('bevel')
assert not op._error and '4' in op._summary[0] and op._lines, op._error
assert op.execute(C) == {'FINISHED'}
reject_clear(first)
assert bpy.ops.mesh.axismeld_history_store(save_in_file=True) == {'FINISHED'}
bpy.ops.mesh.select_all(action='DESELECT')
op = dialog('edit')
op.height, op.segments = .75, 4
assert op.check(C) and not op._error and op._lines and op._changed, op._error
assert '1' in op._summary[0] and '4' in op._summary[0]
assert 'In file' in op._summary[2] or '随工程保存' in op._summary[2]
stats = op._summary[1]
assert op.execute(C) == {'FINISHED'}
assert f'→ {len(live().verts)}' in stats and f'→ {len(live().faces)}' in stats
assert data.load(obj.data, live(), data.header(live()))['version'] == 1
op = dialog('edit')
bm = live()
bm.faces.layers.int.new('component_set')
next(iter(bm.faces))[bm.faces.layers.int['component_set']] = 37
reject(op)
assert component_value() == 37
before = mesh.snapshot(live())
mesh.clear(C, mesh.owner(obj, live()))
assert before == mesh.snapshot(live()) and component_value() == 37
print('HISTORY_020_SCOPE_PASS', flush=True)

original = cube()
assert bpy.ops.mesh.axismeld_history_extrude(height=.375) == {'FINISHED'}
stale = mesh.owner(original, live())
op = dialog('edit')
other = cube()
assert bpy.ops.mesh.axismeld_history_extrude(height=.375) == {'FINISHED'}
assert data.header(live()) == stale[2] and mesh.owner(other, live()) != stale
reject(op)
reject_clear(stale)
assert stale[2] in original.data.attributes

obj = cube()
bpy.ops.object.mode_set(mode='OBJECT')
obj.shape_key_add(name='Basis')
key = obj.shape_key_add(name='Pose')
key.data[0].co.z += .5
coords = [tuple(v.co) for v in key.data]
bpy.ops.object.mode_set(mode='EDIT')
op = dialog()
assert op._error
reject(op)
bpy.ops.object.mode_set(mode='OBJECT')
key = C.object.data.shape_keys.key_blocks['Pose']
assert [tuple(v.co) for v in key.data] == coords
print('AXISMELD_020_HISTORY_PASS', flush=True)
