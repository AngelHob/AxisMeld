# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Factory-window cases for the R3 runner. No playback or file access."""

import bpy

from axismeld import menubar_actions, object_partitions, quick_sets, selection_relationships as rel


def _choose(*objects):
    ctx = bpy.context
    for obj in ctx.selected_objects:
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    ctx.view_layer.objects.active = objects[0]


def _invoke(api, key, token, action):
    with api['view']():
        rows = rel._snapshot(bpy.context, key)[1]
        index = next(i for i, row in enumerate(rows) if row.token == token)
        result = bpy.ops.object.axismeld_selection_relationships(
            'INVOKE_DEFAULT', True, key=key, row_index=index, action='VIEW')
        assert result == {'RUNNING_MODAL'}, result
    yield from api['wait'](5)
    # The RNA callback for row_index disarms any action passed at invocation.
    # Choose the actual button after selecting the row (factory scale and theme).
    x, y = api['mid']()
    yield from api['tap']('LEFTMOUSE', (x + {'ADD': 54, 'REMOVE': 220}[action], y + 55))
    if key == rel.LAYERS and action == 'REMOVE':
        api['grab']('collection-remove')


def _relationships(api):
    ctx = bpy.context
    with api['view']():
        assert ctx.mode == 'OBJECT'
        scene = ctx.scene
        previous = tuple(ctx.selected_objects)
        active = ctx.active_object
        layer = bpy.data.collections.new('R6 Links')
        scene.collection.children.link(layer)
        a, b, c = [bpy.data.objects.new('R6 ' + name, None) for name in 'ABC']
        for obj in (a, b, c):
            scene.collection.objects.link(obj)
        layer.objects.link(a)
        ctx.view_layer.update()
        _choose(a, c)
        token = str(layer.session_uid)
        labels = ('R6 Set A', 'R6 Set B')
        assert not any(name in labels for _, name, _ in quick_sets.rows(scene))
        first, second = [quick_sets.edit(bpy.data, scene, 'CREATE', name=name, members=[obj])
                         for name, obj in zip(labels, (a, b))]
        part = object_partitions.edit(scene, 'CREATE', name='R6 Partition', tokens=[first, second])

    def current(name):
        return next(t for t, n, _ in quick_sets.rows(scene) if name == n)

    try:
        yield from api['wait'](6)
        with api['view']():
            row = next(r for r in rel._snapshot(ctx, rel.LAYERS)[1] if r.token == token)
            assert (row.hits, row.count, row.add, row.remove) == (1, 1, True, True)
            assert menubar_actions.run(ctx, rel.LAYERS) == {'RUNNING_MODAL'}
        yield from api['wait'](4)
        yield from api['tap']('RET')
        assert set(layer.objects) == {a}
        yield from _invoke(api, rel.LAYERS, token, 'ADD')
        with api['view']():
            _choose(a, b)
        yield from api['tap']('RET')
        assert set(layer.objects) == {a}, 'Stale selection was accepted'
        with api['view']():
            _choose(a, c)
        yield from _invoke(api, rel.LAYERS, token, 'ADD')
        yield from api['tap']('RET')
        assert set(layer.objects) == {a, c}
        with api['view']():
            _choose(c)
        yield from _invoke(api, rel.LAYERS, token, 'REMOVE')
        yield from api['tap']('RET')
        assert set(layer.objects) == {a} and c in set(scene.collection.objects)

        with api['view']():
            _choose(a, c)
            rows = {r.token: r for r in rel._snapshot(ctx, rel.PARTS)[1]}
            assert rows[first].add and not rows[first].remove and not rows[second].add
        assert api['dispatch'](rel.PARTS) == {'FINISHED'}
        yield from api['wait'](10)
        # invoke_props_dialog owns a UI handler, not a window.modal_operators entry.
        api['grab']('partition-membership')
        yield from api['tap']('ESC')
        assert quick_sets.members(scene, first) == (a,)
        yield from _invoke(api, rel.PARTS, second, 'ADD')
        yield from api['tap']('RET')
        assert quick_sets.members(scene, second) == (b,), 'Overlapping sets must be rejected'
        yield from _invoke(api, rel.PARTS, first, 'ADD')
        yield from api['tap']('RET')
        renewed = current(labels[0])
        assert set(quick_sets.members(scene, renewed)) == {a, c}
        assert renewed in next(tokens for p, _, tokens in object_partitions.rows(scene) if p == part)
        assert quick_sets.members(scene, second) == (b,) and set(layer.objects) == {a}
    finally:
        with api['view']():
            object_partitions.edit(scene, 'DISSOLVE', key=part)
            for name in labels:
                quick_sets.edit(bpy.data, scene, 'DELETE', token=current(name))
            for obj in (a, b, c):
                bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.collections.remove(layer)
            for obj in previous:
                obj.select_set(True)
            ctx.view_layer.objects.active = active


def cases():
    return [('selection_relationships', _relationships)]
