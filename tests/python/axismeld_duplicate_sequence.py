# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Mixed duplicate chains without an exchange tag. Run in a fresh isolated background process."""

import json
import os
from pathlib import Path
import sys

import bmesh
import bpy
from axismeld import component_sets as components, quick_sets as quick, view_isolation as isolation
from bl_ui import space_axismeld_layout as layout


ctx = bpy.context
out = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(out)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(out)
ctx.preferences.use_preferences_save = False
assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
ctx.workspace['axismeld_maya_layout'] = 1
assert layout.is_maya_panel(ctx)
observing = '--observe' in sys.argv
cases = []


def select(*objects):
    ctx.view_layer.update()
    for obj in ctx.view_layer.objects:
        obj.select_set(obj in objects)
    ctx.view_layer.objects.active = objects[0]
    ctx.view_layer.update()
    assert set(ctx.selected_objects) == set(objects)


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}


def duplicate(source, linked, name):
    select(source)
    users = source.data.users
    assert bpy.ops.object.duplicate('EXEC_DEFAULT', True, linked=linked) == {'FINISHED'}
    new, = ctx.selected_objects
    assert new != source and new.users == source.users == 1
    assert source.data.users == users + int(linked)
    assert (source.data == new.data) == linked
    new.name = name
    return new


def check(name, owners, *, expected=''):
    select(*owners)
    mode('EDIT')
    actual = sorted(o.name for o in ctx.objects_in_mode)
    reason = ''
    try:
        try:
            resolved = components.members(ctx, token)
            assert all(list(domains['POINT']) == [2, 5] for domains in resolved.values())
            assert {mesh_owner.data for mesh_owner in resolved} == {o.data for o in owners}
            assert components.recall(ctx, token) == 0
            for mesh in {o.data for o in owners}:
                bm = bmesh.from_edit_mesh(mesh)
                assert [i for i, v in enumerate(bm.verts) if v.select] == [2, 5]
        except ValueError as exc:
            reason = str(exc)
        row = dict(name=name, selected=[o.name for o in owners], edit=actual, reason=reason)
        cases.append(row)
        print('COPY_SCOPE', row, flush=True)
        if not observing:
            assert reason == expected, row
    finally:
        mode('OBJECT')


assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
a = ctx.active_object
a.name = 'Original'
mode('EDIT')
ctx.tool_settings.mesh_select_mode = (True, False, False)
bm = bmesh.from_edit_mesh(a.data)
for i, vertex in enumerate(bm.verts):
    vertex.select_set(i in (2, 5))
bm.select_flush_mode()
bmesh.update_edit_mesh(a.data, loop_triangles=False, destructive=False)
token = components.edit(ctx, 'CREATE', name='Corners')
mode('OBJECT')
baseline = getattr(a, components.DIRECTORY)
group = quick.edit(bpy.data, ctx.scene, 'CREATE', name='Panels', members=[a])
isolation.edit(bpy.data, ctx.scene, 'CREATE', name='IsolatePanels', members=[a])
bookmark, = isolation.bookmarks(ctx.scene)
b = duplicate(a, False, 'Independent')
c = duplicate(b, True, 'Linked')
d = duplicate(c, False, 'CopiedAgain')
assert getattr(a, components.DIRECTORY) == baseline
assert list(quick.members(ctx.scene, group)) == [a, b]
assert {o for o in ctx.scene.objects if bookmark[0] in getattr(o, isolation.TAGS)} == {a, b}
keys = [components._read(o)[0][4].get('copy') for o in (a, b, c, d)]
assert keys[0] is None and all(keys[1:]) and len(set(keys)) == 4
check('all independent', [a, b, d])
check('shared in edit', [b, c])
check('all objects', [a, b, c, d])
check('shared active reversed', [c, b, d])
select(a)
mode('EDIT')
try:
    components.edit(ctx, 'RENAME', token=token, name='WrongName')
except ValueError as exc:
    assert str(exc) == 'PARTIAL'
else:
    raise AssertionError('A partial edit renamed absent members')
mode('OBJECT')
assert getattr(a, components.DIRECTORY) == baseline
# Simulate an external tool cloning the same directory without an editor receipt.
extra = d.copy()
ctx.scene.collection.objects.link(extra)
check('unregistered copy', [a, d], expected='BROKEN')
bpy.data.objects.remove(extra, do_unlink=True)
check('conflict removed', [a, d])
path = out / 'sequence.blend'
assert not path.exists() and bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
a, b, c, d = [ctx.scene.objects[s] for s in ('Original', 'Independent', 'Linked', 'CopiedAgain')]
assert [components._read(o)[0][4].get('copy') for o in (a, b, c, d)] == keys
assert getattr(a, components.DIRECTORY) == baseline
check('reopened', [a, b, c, d])
# Two complete operations across four objects and three actual meshes.
# Switch the editing representative of the shared pair between operations.
for action, leader, wanted in (('ADD', b, [0, 2, 5]), ('REMOVE', c, [2, 5])):
    select(leader, a, c if leader == b else b, d)
    mode('EDIT')
    assert ctx.active_object == leader and len(ctx.objects_in_mode) == 3
    for owner in ctx.objects_in_mode:
        bm = bmesh.from_edit_mesh(owner.data)
        bm.select_history.clear()
        for i, vertex in enumerate(bm.verts):
            vertex.select_set(i == 0)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(owner.data, loop_triangles=False, destructive=False)
    previous = token
    token = components.edit(ctx, action, token=token)
    assert token != previous and components.rows(ctx)[0][0] == token
    contents = components.members(ctx, token)
    assert len(contents) == 3 and all(list(result['POINT']) == wanted for result in contents.values())
    assert [components._read(o)[0][4].get('copy') for o in (a, b, c, d)] == keys
    for owner in (a, b, c, d):
        record, = components._read(owner)
        assert record[:4] == [token, 'Corners', 0, 1]
    mode('OBJECT')
    # Every temporary generation should have released its unused mesh layers.
    for mesh in {o.data for o in (a, b, c, d)}:
        assert {attr.name for attr in mesh.attributes if attr.name.startswith('.axm_')} == (
            components._references(components._read(next(o for o in (a, b, c, d) if o.data == mesh))))
    cases.append(dict(name=action, leader=leader.name, wanted=wanted))
baseline = getattr(a, components.DIRECTORY)
bpy.data.objects.remove(b, do_unlink=True)
check('surviving occurrence', [a, c, d])
bpy.data.objects.remove(c, do_unlink=True)
bpy.data.objects.remove(d, do_unlink=True)
check('all copies removed', [a])
assert getattr(a, components.DIRECTORY) == baseline
(out / 'sequence.json').write_text(json.dumps(dict(passed=not observing, cases=cases), indent=2), encoding='utf8')
print('DUPLICATE_SCOPE_OBSERVED' if observing else 'DUPLICATE_SCOPE_OK')
