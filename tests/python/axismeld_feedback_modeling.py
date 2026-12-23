# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with -b --factory-startup --python-exit-code 1 --python this_file."""
from pathlib import Path
from unittest import TestCase
from types import SimpleNamespace

import bmesh
import bpy
from mathutils import Vector

from axismeld import smooth_display as preview, transform_components as components

ctx = bpy.context
assert bpy.app.background and not bpy.data.filepath
area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')
OK = {'FINISHED'}
NO = {'CANCELLED'}


def smooth():
    display = bpy.ops.view3d.axismeld_smooth_display
    bpy.ops.mesh.primitive_cube_add()
    obj = ctx.object
    user = obj.modifiers.new('AxisMeld Preview User', 'SUBSURF')
    user.levels = 3
    assert not getattr(user, 'axismeld_preview', False)
    assert display(mode='BASE') == NO and user.show_viewport
    obj.modifiers.remove(user)
    assert display(mode='SMOOTH') == OK
    mod, = obj.modifiers
    assert getattr(mod, 'axismeld_preview', True)
    for edit in (False, True):
        if edit:
            bpy.ops.object.mode_set(mode='EDIT')
        for level in (3, 1, 4, 2):
            mod.levels = level
            assert display(mode='BASE') == OK and not mod.show_viewport
            if edit:
                assert display(mode='BOTH') == OK and mod.show_viewport and not mod.show_on_cage
            assert display(mode='SMOOTH') == OK and mod.show_viewport and mod.show_on_cage
            assert mod.levels == level and not mod.show_render
        if edit:
            bpy.ops.object.mode_set(mode='OBJECT')
    assert bpy.ops.mesh.axismeld_subdiv_smoothness(level=3) == OK
    assert display(mode='BASE') == OK
    mod.levels = 0
    assert display(mode='SMOOTH') == NO and not mod.show_viewport
    mod.levels = 3
    assert display(mode='SMOOTH') == OK
    mod.render_levels += 1
    assert display(mode='BASE') == NO and mod.show_viewport
    mod.render_levels -= 1
    mod.name += ' artist'
    assert display(mode='BASE') == NO and mod.show_viewport
    mod.name = mod.name.removesuffix(' artist')
    assert display(mode='BASE') == OK
    assert preview._limit(4) == 15625
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=70, y_subdivisions=70)
    other = ctx.object
    obj.select_set(True)
    assert display(mode='SMOOTH') == OK
    assert display(mode='BASE') == OK
    other.modifiers[0].levels = 4
    assert display(mode='SMOOTH') == NO and not mod.show_viewport
    assert not other.modifiers[0].show_viewport
    other.modifiers[0].levels = 1
    assert display(mode='SMOOTH') == OK
    assert other.modifiers[0].levels == 1 and mod.levels == 3
    preview._clear(None)
    assert display(mode='BASE') == NO and mod.show_viewport
    bpy.ops.object.select_all(action='DESELECT')
    bpy.ops.mesh.primitive_cube_add()
    obj = ctx.object
    assert display(mode='SMOOTH') == OK
    original = obj.modifiers[0]
    name = original.name
    obj.modifiers.remove(original)
    replacement = obj.modifiers.new(name, 'SUBSURF')
    replacement.show_render = False
    replacement.levels = 3
    replacement.show_in_editmode = True
    replacement.show_on_cage = True
    if hasattr(replacement, 'axismeld_preview'):
        # Even an identical name and recycled persistent UID must not adopt a new user modifier.
        assert display(mode='BASE') == NO and replacement.show_viewport


def cylinder(indices, scale):
    bpy.ops.mesh.primitive_cylinder_add(vertices=12)
    obj = ctx.object
    obj.scale = scale
    obj.rotation_euler.z = .31
    ctx.view_layer.update()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(obj.data)
    sides = [face for face in bm.faces if len(face.verts) == 4]
    faces = [sides[index] for index in indices]
    for face in faces:
        face.select_set(True)
    bm.faces.active = faces[0]
    bmesh.update_edit_mesh(obj.data, destructive=False)
    world = obj.matrix_world.copy()
    normal = world.to_3x3().inverted().transposed()
    before = {v: world @ v.co for v in bm.verts}
    topology = [tuple(f.verts) for f in bm.faces]
    expected = {}
    for face in faces:
        direction = (normal @ face.normal).normalized()
        for v in face.verts:
            expected.setdefault(v, []).append(direction * .25)
    if indices == (0, 6):
        assert (faces[0].normal + faces[1].normal).length < 1e-5
    slots = ctx.scene.transform_orientation_slots
    slots[0].type = 'LOCAL'
    slots[1].type = 'VIEW'
    view = ctx.space_data

    def state():
        return (tuple((slot.type, slot.use) for slot in slots), view.show_gizmo,
                view.show_gizmo_tool, view.show_gizmo_context, view.show_gizmo_object_translate,
                view.overlay.show_face_normals, view.overlay.use_normals_constant_screen_size,
                view.overlay.normals_constant_screen_size)

    initial = state()
    source = components._capture(ctx)
    components._face_gizmo(ctx, len(faces))
    if len(faces) == 1:
        assert slots[1].type == 'NORMAL'
        assert (Vector(source[2][0][4][2]) - direction).length < 1e-5
    else:
        assert not view.show_gizmo_tool and view.overlay.show_face_normals
    components._restore()
    assert initial == state()
    op = SimpleNamespace(_source=source, **components._DEFAULTS)
    op.z = .25
    components._face_gizmo(ctx, len(faces))
    assert components.TRANSFORM_OT_axismeld_transform_components.execute(op, ctx) == OK
    assert initial == state()
    assert topology == [tuple(f.verts) for f in bm.faces]
    for v, pos in before.items():
        offsets = expected.get(v, [Vector()])
        delta = sum(offsets, Vector()) / len(offsets)
        assert (world @ v.co - pos - delta).length < 2e-6
    print('component', indices, tuple(scale), 'verified', len(expected))
    bpy.ops.object.mode_set(mode='OBJECT')


def restore_after_expired_target():
    class ExpiredView:
        @property
        def show_gizmo(self):
            raise ReferenceError('test window closed')

    view = SimpleNamespace(show_gizmo=False, mode='LOCAL')
    components._temporary(view, 'show_gizmo', True)
    components._temporary(view, 'mode', 'NORMAL')
    view.mode = 'VIEW'
    components._overrides.append((ExpiredView(), 'show_gizmo', False, True))
    with TestCase().assertLogs(components.__name__, level='WARNING') as logs:
        components._restore()
    assert len(logs.output) == 1 and 'show_gizmo' in logs.output[0] and 'test window closed' in logs.output[0]
    assert not components._overrides and not view.show_gizmo and view.mode == 'VIEW'


restore_after_expired_target()
with ctx.temp_override(area=area, region=region):
    smooth()
    for scaling in ((1, 1, 1), (2, .5, 1.5)):
        for selection in ((0,), (3,), (0, 6), (0, 1)):
            cylinder(selection, scaling)
    bpy.ops.mesh.primitive_cube_add()
    assert bpy.ops.view3d.axismeld_smooth_display(mode='SMOOTH') == OK
    obj = ctx.object
    obj.modifiers[0].levels = 3
    assert preview._owns(obj, obj.modifiers[0])
    name = obj.name
    saved = str(Path(bpy.app.tempdir) / 'preview-reload.blend')
    assert bpy.ops.wm.save_as_mainfile(filepath=saved, check_existing=True) == OK

assert bpy.ops.wm.open_mainfile(filepath=saved) == OK
obj = bpy.data.objects[name]
assert obj.modifiers[0].levels == 3 and obj.modifiers[0].show_viewport
assert not preview._owned and not preview._owns(obj, obj.modifiers[0])
print('AXISMELD_FEEDBACK_MODELING_PASS')
