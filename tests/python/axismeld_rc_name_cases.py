# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Prefix a production-sized hierarchy only if it is still the approved hierarchy."""
from pathlib import Path

import bpy


def _names(api):
    ctx = bpy.context
    wait = api['wait']
    labels = ['支架_左_%03d' % i for i in range(96)]
    # 246 bytes leaves room for the seven-byte default prefix, but not another ideograph.
    labels[-1] = '端' * 82
    command = 'modify.prefix_hierarchy_names'
    prefixed = ['prefix_' + key for key in labels]

    def confirm():
        x, y = api['mid']()
        yield from api['tap']('LEFTMOUSE', (x - 52, y), count=7)

    def begin():
        api['put']('MOUSEMOVE', 'NOTHING')
        yield from wait(4)
        assert 'RUNNING_MODAL' in api['dispatch'](command)
        yield from wait(6)

    def hierarchy(objects, names):
        ordered = [objects[name] for name in names]
        assert ordered[0].parent is None
        assert all(child.parent == parent for child, parent in zip(ordered[1:], ordered))
        assert ordered[-1].hide_viewport
        assert [obj['chain_index'] for obj in ordered] == list(range(len(names)))

    with api['view']():
        assert ctx.mode == 'OBJECT'
        bpy.ops.object.select_all(action='DESELECT')
        chain = []
        for index, label in enumerate(labels):
            obj = bpy.data.objects.new(label, None)
            ctx.scene.collection.objects.link(obj)
            obj['chain_index'] = index
            if chain:
                obj.parent = chain[-1]
            chain.append(obj)
        chain[-1].hide_viewport = True
        ctx.view_layer.update()
        for index in (0, 23, 47):
            chain[index].select_set(True)
        ctx.view_layer.objects.active = chain[23]
        second = bpy.data.scenes.new('Second')
        sentinel = bpy.data.objects.new('外部占位', None)
        second.collection.objects.link(sentinel)
        sentinel.hide_viewport = True
        original = set(ctx.scene.objects.keys())
        hierarchy(ctx.scene.objects, labels)

    # The set of UIDs stays identical. Only a parent edge changes.
    yield from begin()
    chain[68].parent = chain[65]
    yield from confirm()
    assert set(ctx.scene.objects.keys()) == original and chain[68].parent == chain[65]
    chain[68].parent = chain[67]
    api['log']('RC_NAMES_REPARENT_PROTECTED')

    yield from begin()
    second.collection.objects.link(chain[-1])
    yield from confirm()
    assert set(ctx.scene.objects.keys()) == original and chain[-1].name == labels[-1]
    second.collection.objects.unlink(chain[-1])
    api['log']('RC_NAMES_SHARED_PROTECTED')

    yield from begin()
    sentinel.name = prefixed[83]
    yield from confirm()
    assert set(ctx.scene.objects.keys()) == original and sentinel.name == prefixed[83]
    sentinel.name = '外部占位'
    api['log']('RC_NAMES_CONFLICT_PROTECTED')

    chain[-1].name = labels[-1] + '界'
    assert len(('prefix_' + chain[-1].name).encode('utf8')) == 256
    yield from begin()
    yield from confirm()
    assert chain[-1].name == labels[-1] + '界'
    chain[-1].name = labels[-1]
    assert set(ctx.scene.objects.keys()) == original
    api['log']('RC_NAMES_OVERFLOW_PROTECTED')
    with api['view']():
        assert bpy.ops.ed.undo_push(message='RC hierarchy') == {'FINISHED'}
    yield from begin()
    yield from confirm()
    target = original.difference(labels).union(prefixed)
    assert set(ctx.scene.objects.keys()) == target
    path = Path(api['root']) / 'hierarchy.blend'
    with api['view']():
        hierarchy(ctx.scene.objects, prefixed)
        assert bpy.ops.ed.undo() == {'FINISHED'}
        assert set(ctx.scene.objects.keys()) == original
        hierarchy(ctx.scene.objects, labels)
        assert bpy.ops.ed.redo() == {'FINISHED'}
        assert set(ctx.scene.objects.keys()) == target
        hierarchy(ctx.scene.objects, prefixed)
        assert ctx.active_object.name == prefixed[23]
        assert {o.name for o in ctx.selected_objects} == {prefixed[i] for i in (0, 23, 47)}
        assert bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True) == {'FINISHED'}
    # Read the saved hierarchy back as a separate library, with all local names occupied.
    with bpy.data.libraries.load(str(path), link=True) as (src, dst):
        assert set(src.objects) == target.union({'外部占位'})
        dst.objects = prefixed[:]
    linked = {obj.name: obj for obj in dst.objects}
    assert len(linked) == len(labels) and all(o.library for o in linked.values())
    hierarchy(linked, prefixed)
    assert all(o != ctx.scene.objects[name] for name, o in linked.items())
    api['log']('RC_NAMES_LINK_READBACK', len(labels), len(prefixed[-1].encode('utf8')))


def cases():
    return [('prefix_deep_dialog', _names)]
