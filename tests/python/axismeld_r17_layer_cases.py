# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Keep focused Display rows independent of Blender's destination for new objects."""

import bpy
from bl_ui import space_axismeld_layer_bar as bar


def _current(api):
    ctx, win = bpy.context, api['win']
    wait = api['wait']
    view_layer, scene = win.view_layer, win.scene
    root = view_layer.layer_collection
    original = view_layer.active_layer_collection
    selected = tuple(o for o in view_layer.objects if o.select_get(view_layer=view_layer))
    active = view_layer.objects.active
    created = []
    obj = None

    def activate(target, source=''):
        return bpy.ops.outliner.axismeld_layer_row(action='CURRENT', token=bar._identity(target),
                                          source=source or bar._current_source(ctx, target))

    def make(name):
        before = set(scene.collection.children)
        with api['view']():
            assert bpy.ops.outliner.axismeld_layer_create('INVOKE_DEFAULT', True) == {'RUNNING_MODAL'}
        yield from wait(5)
        api['grab']('current-' + name)
        yield from api['tap']('RET', count=8)
        new, = set(scene.collection.children) - before
        created.append(new)
        return next(child for child in root.children if child.collection == new)

    with api['view']():
        state = bar._display(ctx, write=True)
        assert not state.make_current
        focused = state.row
        token = repr(bar._source(ctx))
        row = bpy.ops.outliner.axismeld_layer_row
    try:
        first = yield from make('unchanged')
        with api['view']():
            assert original == view_layer.active_layer_collection
            assert row(action='FOCUS', token=bar._identity(first), source=token) == {'FINISHED'}
            assert view_layer.active_layer_collection == original
            first.collection.hide_select = True
            assert activate(first) == {'CANCELLED'}
            first.collection.hide_select = False
            ctx.space_data.use_local_collections = True
            assert activate(first) == {'CANCELLED'}
            ctx.space_data.use_local_collections = False
            old = bar._current_source(ctx, root)
            assert activate(first) == {'FINISHED'}
            assert view_layer.active_layer_collection == first
            assert activate(root, old) == {'CANCELLED'}
            assert activate(root) == {'FINISHED'} and view_layer.active_layer_collection == root
            assert set(ctx.selected_objects) == set(selected) and ctx.active_object == active
            assert row(action='NEW_CURRENT', source=token) == {'FINISHED'} and state.make_current
        second = yield from make('enabled')
        with api['view']():
            assert view_layer.active_layer_collection == second and state.row == bar._identity(first)
            assert bpy.ops.object.empty_add() == {'FINISHED'}
            obj = ctx.active_object
            assert tuple(obj.users_collection) == (second.collection,)
        yield from wait(6)
        api['grab']('current-destination')
        api['log']('R17_CURRENT_LAYER', first.name, second.name, obj.name)
    finally:
        with api['view']():
            state.row, state.make_current = focused, False
            view_layer.active_layer_collection = original
            if obj:
                bpy.data.objects.remove(obj, do_unlink=True)
            for collection in reversed(created):
                bpy.data.collections.remove(collection, do_unlink=True)
            for item in selected:
                item.select_set(True)
            view_layer.objects.active = active
    yield from wait(5)


def cases():
    return [('layer_current', _current)]
