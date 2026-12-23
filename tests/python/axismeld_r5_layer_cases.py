# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Display order, original collection indices and creation from selection in a private window."""

import bpy
from bl_ui import space_axismeld_layer_bar as bar
from bl_ui.space_view3d import VIEW3D_PT_collections
from axismeld_r4_channel_cases import LAYER_FIRST_1X, LAYER_FOCUS_X_1X, LAYER_STEP_1X, _divider, _panel_image


class _Rows:
    def __init__(self, order):
        self.indices = []
        self.order = order

    def _draw_collection(self, *args):
        return VIEW3D_PT_collections._draw_collection(self, *args, order_children=self.order)

    def row(self, **kwargs):
        return self

    split = row

    def separator(self):
        pass

    def operator(self, name, **kwargs):
        assert name == 'object.hide_collection'
        if kwargs['text']:
            self.indices.append([kwargs['text']])
        return self

    @property
    def collection_index(self):
        return self.indices[-1][-1]

    @collection_index.setter
    def collection_index(self, value):
        self.indices[-1].append(value)


def _order(api):
    ctx, win = bpy.context, api['win']
    made = []

    def new(name, *parents):
        group = bpy.data.collections.new(name)
        made.append(group)
        for parent in parents:
            parent.children.link(group)
        return group

    with api['view']():
        root = win.scene.collection
        z = new('Zulu', root)
        skip = new('Excluded', root)
        skip.hide_viewport = True
        a = new('Alpha', root)
        shared = new('Repeated', z, a)
        new('Nested', a)
        win.view_layer.update()
        master = ctx.view_layer.layer_collection
        original = (tuple(root.children), ctx.view_layer.active_layer_collection, tuple(ctx.selected_objects))
        source = repr(bar._source(ctx))

        def run(action, token='', src=source):
            return bpy.ops.outliner.axismeld_layer_row(action=action, token=token, source=src)

        def order():
            rows = _Rows(bar._display(ctx).ordered)
            rows._draw_collection(rows, win.view_layer, True, master, 0)
            assert all(a == b for _, a, b in rows.indices)
            return rows.indices

        try:
            target = bar._identity(master.children[a.name])
            before = order()
            assert all(row[0] != skip.name for row in before)
            assert [row[0] for row in before[-5:]] == [z.name, a.name, shared.name, shared.name, 'Nested']
            assert run('FOCUS', target, 'old') == {'CANCELLED'}
            assert run('FOCUS', target) == {'FINISHED'}
            assert run('UP', target) == {'FINISHED'}
            manual = order()
            assert manual[-5:] == [before[-4], before[-5], *before[-3:]]
            assert run('ALPHA') == {'FINISHED'}
            assert order()[0] == before[-4] and run('DOWN', target) == {'CANCELLED'}
            assert run('MANUAL') == {'FINISHED'} and order() == manual
            first = bar._identity(master.children[z.name].children[shared.name])
            last = bar._identity(master.children[a.name].children[shared.name])
            assert first != last and run('FOCUS', last) == {'FINISHED'}
            assert run('DOWN', first) == {'CANCELLED'}
            assert run('DOWN', last) == {'FINISHED'}
            assert order()[-3:] == [before[-3], before[-1], before[-2]]
            assert run('RESET') == {'FINISHED'} and order() == before
            assert original == (tuple(root.children), ctx.view_layer.active_layer_collection, tuple(ctx.selected_objects))
            api['log']('LAYER_ORDER', before, manual)
        finally:
            bar.reset()
            for group in reversed(made):
                bpy.data.collections.remove(group, do_unlink=True)
    yield from api['wait'](6)


def _input(api):
    ctx, win = bpy.context, api['win']
    area, _ = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    assert side.active_panel_category == 'Channel Box'
    layer = win.view_layer
    obj = layer.objects.active
    assert obj and obj.select_get()
    root = win.scene.collection
    initial = set(root.children)
    original = set(obj.users_collection)
    language, translate = ctx.preferences.view.language, ctx.preferences.view.use_translate_interface

    def shot(name):
        img = _panel_image(api, side, 'layer-actions-' + name)
        return _divider(img)

    def settle():
        api['put']('MOUSEMOVE', 'NOTHING')
        yield from api['wait'](7)

    def click(x, dy):
        yield from api['tap']('LEFTMOUSE', (side.x + x, side.y + grip - dy))
        yield from settle()

    try:
        yield from settle()
        grip = shot('display')
        api['log']('LAYER_BAR', side.width, grip)
        yield from click(side.width - 38, 62)
        api['grab']('layer-actions-selection')
        yield from api['tap']('RET')
        yield from settle()
        new, = set(root.children) - initial
        assert set(new.objects) == {obj} and set(obj.users_collection) == original | {new}
        assert obj.select_get() and layer.objects.active == obj
        yield from click(side.width - 58, 62)
        api['grab']('layer-actions-empty')
        yield from api['tap']('RET')
        yield from settle()
        empty, = set(root.children) - initial - {new}
        assert not empty.objects and set(obj.users_collection) == original | {new}
        api['log']('LAYER_NEW', new.name, empty.name)
        master = layer.layer_collection
        before = layer.active_layer_collection, tuple(child.hide_viewport for child in master.children)
        dy = LAYER_FIRST_1X + LAYER_STEP_1X
        yield from click(LAYER_FOCUS_X_1X, dy)
        api['grab']('layer-actions-focus')
        with api['view']():
            state = bar._display(ctx)
            target = bar._identity(master.children[new.name])
            api['log']('LAYER_FOCUS', side.x + LAYER_FOCUS_X_1X, side.y + grip - dy, state.row, target)
            assert state.row == target
            assert before == (layer.active_layer_collection, tuple(child.hide_viewport for child in master.children))
        yield from click(side.width - 98, 62)
        assert next(iter(state.ordered(master, enumerate(master.children))))[1].collection == new
        yield from click(side.width - 78, 62)
        assert next(iter(state.ordered(master, enumerate(master.children))))[1].collection != new
        assert layer.objects.active == obj and obj.select_get()
        assert tuple(root.children)[1:] == (new, empty)
        yield from click(29, 43)
        api['grab']('layer-actions-menu')
        yield from api['tap']('ESC')
        yield from settle()
        ctx.preferences.view.language = 'zh_HANS'
        ctx.preferences.view.use_translate_interface = True
        yield from settle()
        assert shot('zh') == grip
    finally:
        ctx.preferences.view.language = language
        ctx.preferences.view.use_translate_interface = translate
        for group in set(root.children) - initial:
            bpy.data.collections.remove(group, do_unlink=True)
        bar.reset()


def cases():
    return [('layer_order', _order), ('layer_input', _input)]
