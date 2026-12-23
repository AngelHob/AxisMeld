# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the actual startup path, a user startup override, and both generations of groups."""

import os
from pathlib import Path

import bpy


def check_empty():
    scene = bpy.context.scene
    assert not bpy.data.objects and not scene.objects and not scene.collection.children
    assert scene.world and not scene.camera and not bpy.context.active_object
    assert bpy.context.view_layer.active_layer_collection.collection == scene.collection


def select_only(ob):
    for item in bpy.context.selected_objects:
        item.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob


def equal(a, b):
    assert max(abs(x - y) for r, s in zip(a, b) for x, y in zip(r, s)) < 1e-5, (a, b)


def exercise_groups():
    ops, ctx = bpy.ops, bpy.context
    assert ops.object.axismeld_m3_create(kind='LOCATOR') == {'FINISHED'}
    locator = ctx.active_object
    assert locator.type == 'EMPTY' and locator.empty_display_type == 'PLAIN_AXES'
    assert ops.object.axismeld_m3_create(kind='EMPTY_GROUP') == {'FINISHED'}
    empty = ctx.active_object
    assert empty.type == 'EMPTY' and empty.empty_display_type == 'GROUP' and not empty.children
    empty.name = 'Still a group'
    empty.empty_display_size = 2.5
    for shape in ('PLAIN_AXES', 'CIRCLE', 'GROUP'):
        empty.empty_display_type = shape
        assert empty.empty_display_type == shape and empty.empty_display_size == 2.5

    assert ops.mesh.primitive_cube_add(location=(2, 1, 3)) == {'FINISHED'}
    mesh = ctx.active_object
    mesh.rotation_euler = (0.16, -0.2, 0.7)
    mesh.scale = (2, 1, 0.5)
    locator.select_set(True)
    ctx.view_layer.update()
    for previous in (False, True):
        objects = [locator, mesh]
        before = [o.matrix_world.copy() for o in objects]
        assert ops.object.axismeld_m3_group() == {'FINISHED'}
        group = ctx.active_object
        ctx.view_layer.update()
        assert group.type == 'EMPTY' and group.empty_display_type == 'GROUP'
        for obj, matrix in zip(objects, before):
            assert obj.parent == group
            equal(obj.matrix_world, matrix)
        if previous:
            group.empty_display_type = 'PLAIN_AXES'
        group.location.x += 1
        group.rotation_euler.z += 0.25
        group.scale *= 1.25
        ctx.view_layer.update()
        transformed = [o.matrix_world.copy() for o in objects]
        assert all(u != v for u, v in zip(before, transformed))
        select_only(group)
        assert ops.object.axismeld_m3_ungroup() == {'FINISHED'}
        ctx.view_layer.update()
        assert set(ctx.selected_objects) == set(objects)
        for obj, matrix in zip(objects, transformed):
            assert obj.parent is None
            equal(obj.matrix_world, matrix)


def main():
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    config = Path(bpy.utils.user_resource('CONFIG')).resolve(strict=True)
    assert config.is_relative_to(root) and not (config / 'startup.blend').exists()
    assert not bpy.data.filepath and not bpy.context.preferences.view.use_axismeld_blender_ui
    check_empty()
    ops = bpy.ops
    assert ops.mesh.primitive_cube_add() == {'FINISHED'}
    assert ops.wm.read_homefile() == {'FINISHED'}
    check_empty()
    exercise_groups()
    child = bpy.data.collections.new('Collection')
    bpy.context.scene.collection.children.link(child)
    expected = set(bpy.data.objects.keys())
    path = root / 'manual.blend'
    assert not path.exists()
    assert ops.wm.save_as_mainfile(filepath=str(path), copy=True) == {'FINISHED'}
    assert ops.wm.read_factory_settings(use_empty=False) == {'FINISHED'}
    check_empty()
    assert ops.wm.open_mainfile(filepath=str(path), load_ui=False) == {'FINISHED'}
    assert set(bpy.data.objects.keys()) == expected and len(bpy.context.scene.collection.children) == 1
    assert bpy.data.objects['Still a group'].empty_display_type == 'GROUP'
    assert ops.wm.save_homefile() == {'FINISHED'}
    assert (config / 'startup.blend').is_file()
    assert ops.wm.read_factory_settings(use_empty=False) == {'FINISHED'}
    check_empty()
    assert ops.wm.read_homefile() == {'FINISHED'}
    assert set(bpy.data.objects.keys()) == expected and len(bpy.context.scene.collection.children) == 1
    assert bpy.data.objects['Still a group'].empty_display_type == 'GROUP'
    print('AXISMELD_FACTORY_GROUPS_PASS')


if __name__ == '__main__':
    main()
