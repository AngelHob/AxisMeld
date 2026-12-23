# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Window-driver cases for the three R3 Deform option dialogs."""

import bmesh
import bpy


def _mesh(name, z=0):
    assert bpy.context.mode == 'OBJECT', name
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(0, 0, z), (1, 0, z), (0, 1, z)], [], [(0, 1, 2)])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.update()
    return obj


def _select(active, *others):
    for obj in tuple(bpy.context.selected_objects):
        obj.select_set(False)
    for obj in (active, *others):
        obj.select_set(True)
    bpy.context.view_layer.objects.active = active
    bpy.context.view_layer.update()


def _confirm(api, name, invoke, untouched, change):
    # First make the captured input stale, then confirm a fresh dialog.
    for stale in (True, False):
        with api['view']():
            result = invoke()
            assert result == {'RUNNING_MODAL'}, (name, 'invoke', result)
        yield from api['wait'](6)
        with api['view']():
            assert untouched(), (name, 'wrote before confirmation')
            if stale:
                change()
        yield from api['tap']('RET', count=6)
        if stale:
            with api['view']():
                assert untouched(), (name, 'accepted obsolete input')


def _shape(api):
    with api['view']():
        base = _mesh('R3Base')
        target = _mesh('R3Smile')
        target.location.x = 4
        _select(base, target)

    def change():
        target.data.vertices[1].co.z = 2
        target.data.update()

    yield from _confirm(api, 'shape', lambda: bpy.ops.object.axismeld_shape_target_options(
        'INVOKE_DEFAULT', space='LOCAL', value=0.375),
        lambda: not base.data.shape_keys and not target.data.shape_keys, change)
    with api['view']():
        keys = base.data.shape_keys
        assert keys and len(keys.key_blocks) == 2 and base.active_shape_key_index == 1, 'shape creation'
        key = keys.key_blocks[1]
        assert key.name == target.name and key.value == 0.375, 'shape initial influence'
        assert tuple(key.points[1].co) == (1, 0, 2), 'shape used world instead of local'
        assert not target.data.shape_keys and base.data.vertices[1].co.z == 0, 'shape source changed'


def _point(obj, index):
    bm = bmesh.from_edit_mesh(obj.data)
    for v in bm.verts:
        v.select_set(v.index == index)
    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)


def _hook(api):
    with api['view']():
        obj = _mesh('R3Hook')
        _select(obj)
        count = len(bpy.data.objects)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='VERT')
        bpy.ops.mesh.select_all(action='DESELECT')
        _point(obj, 0)
    try:
        yield from _confirm(api, 'hook', lambda: bpy.ops.object.axismeld_hook_weight_options(
            'INVOKE_DEFAULT', command='deform.hook_selected.options', offset=0.625),
            lambda: not obj.modifiers and len(bpy.data.objects) == count, lambda: _point(obj, 2))
    finally:
        with api['view']():
            if bpy.context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
    with api['view']():
        assert len(obj.modifiers) == 1 and len(bpy.data.objects) == count + 1, 'hook pair'
        hook = obj.modifiers[0]
        assert hook.type == 'HOOK' and tuple(hook.vertex_indices) == (2,), 'hook membership'
        assert hook.object.type == 'EMPTY' and hook.object.location.z == 0.625, 'hook offset'
        evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        assert tuple(v.co.z for v in evaluated.data.vertices) == (0, 0, 0.625), 'hook evaluated points'


def _shrink(api):
    with api['view']():
        obj = _mesh('R3Wrapped')
        old = _mesh('R3OldTarget', 1)
        target = _mesh('R3NewTarget', 2)
        _select(obj, old)
    yield from _confirm(api, 'shrink', lambda: bpy.ops.object.axismeld_m3_deform(
        'INVOKE_DEFAULT', kind='SHRINKWRAP', show_options=True, nearest_vertex=True, offset=0.125),
        lambda: not any(o.modifiers for o in (obj, old, target)), lambda: _select(obj, target))
    with api['view']():
        assert len(obj.modifiers) == 1 and not old.modifiers and not target.modifiers, 'shrink owner'
        mod = obj.modifiers[0]
        assert mod.type == 'SHRINKWRAP' and mod.target == target, 'shrink target'
        assert mod.wrap_method == 'NEAREST_VERTEX' and mod.offset == 0.125, 'shrink parameters'


def cases():
    return [('shape', _shape), ('hook', _hook), ('shrink', _shrink)]
