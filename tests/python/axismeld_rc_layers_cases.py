# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Operate the last occurrence of a shared collection in a long Display list."""

import bpy
import numpy as np
from bl_ui import space_axismeld_layer_bar as bar
from axismeld_r4_channel_cases import (
    LAYER_FIRST_1X, LAYER_FOCUS_X_1X, LAYER_STEP_1X, _changed, _divider, _panel_image,
)


def _layer_shared_depth(api):
    win, wait, put = api['win'], api['wait'], api['put']
    assert bpy.context.mode == 'OBJECT' and bpy.context.preferences.system.ui_scale == 1
    assert not api['loc']()[0].spaces.active.use_local_collections
    scene_name, layer_name = win.scene.name, win.view_layer.name
    original_active = win.view_layer.objects.active.name
    original_selection = {o.name for o in win.view_layer.objects if o.select_get(view_layer=win.view_layer)}
    assert original_active in original_selection
    groups, objects = [], []
    other_scene = other_layer = None

    def group(label, *parents):
        coll = bpy.data.collections.new('RC ' + label)
        groups.append(coll.name)
        for parent in parents:
            parent.children.link(coll)
        return coll

    def member(label, *parents):
        obj = bpy.data.objects.new('RC ' + label, None)
        objects.append(obj.name)
        for parent in parents:
            parent.objects.link(obj)
        return obj.name

    def branch(label):
        parent = win.scene.collection
        path = []
        for depth in range(12):
            parent = group(f'{label} {depth:02d}', parent)
            path.append(parent.name)
        return tuple(path)

    def occurrence(layer, path):
        node = layer.layer_collection
        for name in path:
            node = node.children[name]
        return node

    def eyes(layer):
        result = {}
        pending = [(layer.layer_collection, ())]
        while pending:
            parent, path = pending.pop()
            for child in parent.children:
                key = (*path, child.name)
                result[key] = (child.hide_viewport, child.exclude, child.collection.hide_viewport)
                pending.append((child, key))
        return result

    def side():
        area, _ = api['loc']()
        region = next(r for r in area.regions if r.type == 'UI')
        assert region.active_panel_category == 'Channel Box' and region.width >= 224
        return region

    def capture(tag):
        put('MOUSEMOVE', 'NOTHING')
        yield from wait(8)
        image = _panel_image(api, side(), 'shared-depth-' + tag)
        grip = _divider(image)
        api['log']('RC_LAYER_PANEL', tag, grip, image.shape)
        assert grip > LAYER_FIRST_1X + 3 * LAYER_STEP_1X
        return grip, image

    def check_state(tag, hidden):
        # Reacquire every ID and LayerCollection after native Undo.
        assert (win.scene.name, win.view_layer.name) == (scene_name, layer_name)
        controls = (win.scene.view_layers[other_layer], bpy.data.scenes[other_scene].view_layers[0])
        for index, layer in enumerate((win.view_layer, *controls)):
            layer.update()
            expected = baseline[index].copy()
            if index == 0:
                expected[right] = (hidden, False, False)
            actual = eyes(layer)
            assert actual == expected, (tag, index, actual.items() ^ expected.items())
            assert layer.active_layer_collection.name == destinations[index]
            selected = {o.name for o in layer.objects if o.select_get(view_layer=layer)}
            assert selected == selections[index], (tag, index, selected)
            assert (layer.objects.active.name if layer.objects.active else None) == actives[index]
            visibility = {name: bpy.data.objects[name].visible_get(view_layer=layer) for name in objects}
            api['log']('RC_LAYER_PATH', tag, index, len(actual), sorted(selected), visibility)
            assert visibility == {single: not (index == 0 and hidden), multi: True}, (tag, index, visibility)
        assert {c.name for c in bpy.data.objects[multi].users_collection} == {shared_name, spare_name}
        assert {c.name for c in bpy.data.objects[single].users_collection} == {shared_name}
        assert win.view_layer.objects.active.name == original_active and selections[0] == original_selection

    try:
        root = win.scene.collection
        spare_name = group('Independent', root).name
        for i in range(72):
            group(f'Scroll {i:02d}', root)
        left, right = branch('Left'), branch('Right')
        shared = group('Shared leaf', bpy.data.collections[left[-1]], bpy.data.collections[right[-1]])
        shared_name = shared.name
        single = member('Leaf only', shared)
        multi = member('Two owners', shared, bpy.data.collections[spare_name])
        left, right = (*left, shared_name), (*right, shared_name)
        other_scene = bpy.data.scenes.new('RC reference scene').name
        reference = bpy.data.scenes[other_scene]
        for name in (left[0], right[0], spare_name):
            reference.collection.children.link(bpy.data.collections[name])
        other_layer = win.scene.view_layers.new('RC reverse eyes').name
        layers = (win.view_layer, win.scene.view_layers[other_layer], reference.view_layers[0])
        for layer in layers:
            layer.update()
        occurrence(layers[0], left).hide_viewport = True
        occurrence(layers[1], right).hide_viewport = True
        for layer in layers:
            layer.update()
        baseline = [eyes(layer) for layer in layers]
        destinations = [layer.active_layer_collection.name for layer in layers]
        selections = [{o.name for o in layer.objects if o.select_get(view_layer=layer)} for layer in layers]
        actives = [layer.objects.active.name if layer.objects.active else None for layer in layers]
        check_state('baseline', False)
        grip, top = yield from capture('top')
        panel = side()
        point = panel.x + panel.width // 3, panel.y + grip // 3
        put('MOUSEMOVE', 'NOTHING', point)
        yield from wait(3)
        for _ in range(len(baseline[0])):
            put('WHEELDOWNMOUSE', pt=point)
        split, bottom = yield from capture('bottom')
        assert split == grip
        assert _changed(top[grip + 9:-8, 7:-39], bottom[grip + 9:-8, 7:-39]) < 12
        assert _changed(top[6:grip - LAYER_FIRST_1X], bottom[6:grip - LAYER_FIRST_1X]) > 100

        # Match the open eye from the first row against the bottom screenshot.
        # Neither the panel height nor the final scroll offset is fixed.
        x = round(.8 * LAYER_STEP_1X)
        y = grip - LAYER_FIRST_1X
        sample = top[y - 6:y + 7, x - 8:x + 8]
        assert np.ptp(sample) > .04
        matches = [i for i in range(6, y + 7)
                   if np.mean(np.abs(bottom[i - 6:i + 7, x - 8:x + 8] - sample)) < .008]
        assert matches and matches[-1] - matches[0] >= 2 * LAYER_STEP_1X, matches
        row_y = side().y + matches[0]
        api['log']('RC_LAYER_HIT', matches, row_y, right)
        yield from api['tap']('LEFTMOUSE', (side().x + LAYER_FOCUS_X_1X, row_y))
        with api['view']():
            state = bar._display(bpy.context)
            target = bar._identity(occurrence(win.view_layer, right))
            assert state.row == target, (state.row, target)
            assert target != bar._identity(occurrence(win.view_layer, left))
            assert bpy.ops.ed.undo_push(message='Before hiding shared leaf occurrence') == {'FINISHED'}
        check_state('focused', False)
        yield from api['tap']('LEFTMOUSE', (side().x + x, row_y))
        split, after = yield from capture('hidden')
        assert split == grip and _changed(bottom[grip - 32:grip - 10], after[grip - 32:grip - 10]) < 12
        check_state('hidden', True)
        yield from api['tap']('Z', ctrl=True, count=10)
        split, restored = yield from capture('undo')
        assert split == grip and _changed(top[grip - 32:grip - 10], restored[grip - 32:grip - 10]) < 12
        check_state('undo', False)
    finally:
        if other_layer and other_layer in win.scene.view_layers:
            win.scene.view_layers.remove(win.scene.view_layers[other_layer])
        if other_scene and other_scene in bpy.data.scenes:
            bpy.data.scenes.remove(bpy.data.scenes[other_scene])
        for name in objects:
            if name in bpy.data.objects:
                bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
        for name in reversed(groups):
            if name in bpy.data.collections:
                bpy.data.collections.remove(bpy.data.collections[name], do_unlink=True)


def cases():
    return [('layer_shared_depth', _layer_shared_depth)]
