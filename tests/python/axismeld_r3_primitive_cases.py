# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Factory-window R3 cases for volume primitives, sample ranges and weight paint."""
from functools import partial
from math import isclose, pi

import bmesh
import bpy


def _volume(api, shape, expected):
    with api['view']():
        before = {item.session_uid for item in bpy.data.objects}
        materials = {item.session_uid for item in bpy.data.materials}
        cursor = bpy.context.scene.cursor.location.copy()
    result = api['dispatch']('object.volume_' + shape)
    assert 'FINISHED' in result, (shape, result)
    yield from api['wait'](5)
    with api['view']():
        obj, = (o for o in bpy.data.objects if o.session_uid not in before)
        assert obj.type == 'MESH' and obj.location == cursor and not obj.hide_render, shape
        assert bpy.context.active_object == obj and tuple(bpy.context.selected_objects) == (obj,), shape
        bm = bmesh.new()
        try:
            bm.from_mesh(obj.data)
            assert bm.faces and all(e.is_contiguous for e in bm.edges), (shape, 'open boundary')
            volume = bm.calc_volume(signed=True)
            assert isclose(volume, expected, rel_tol=0.01), (shape, volume)
        finally:
            bm.free()
        mat, = obj.data.materials
        assert mat.session_uid not in materials and mat.users == 1, (shape, 'material ownership')
        output, = (n for n in mat.node_tree.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output)
        link, = output.inputs['Volume'].links
        assert not output.inputs['Surface'].is_linked and link.from_node.type == 'VOLUME_SCATTER', shape
        assert link.from_node.inputs['Density'].default_value == 0.5, (shape, 'density')


def _quad(name):
    assert bpy.context.mode == 'OBJECT', name
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.update()
    for previous in tuple(bpy.context.selected_objects):
        previous.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    return obj


def _samples(api):
    from axismeld import polygon_attributes as attrs, polygon_display as guides

    with api['view']():
        ctx = bpy.context
        obj = _quad('R3Samples')
        name = obj.name
        attr = obj.data.attributes.new('R3Scalar', 'FLOAT', 'POINT')
        attr.data.foreach_set('value', [-2.0, 12.0, 7.0, 3.0])
        obj.data.attributes.active = attr
        ctx.view_layer.update()
        assert bpy.ops.ed.undo_push(message='R3 Sample Source') == {'FINISHED'}
        key = guides._key(ctx)
        before = guides._views.get(key) or guides._View()
        original = before.sample_settings, before.attribute_owner
        result = bpy.ops.ui.axismeld_attribute_sample_options(
            'INVOKE_DEFAULT', limit=2, size=11, mode='MANUAL', low=-4.0, high=8.0)
        assert result == {'RUNNING_MODAL'}, ('sample dialog', result)
    yield from api['wait'](6)
    view = guides._views.get(key) or guides._View()
    assert (view.sample_settings, view.attribute_owner) == original, 'sample changes before confirmation'
    yield from api['tap']('RET', count=6)
    with api['view']():
        view = guides._views[key]
        cfg = view.sample_settings
        assert view.attribute_owner == original[1], 'sample dialog toggled visibility'
        assert cfg == attrs.SampleSettings(2, 11, 'MANUAL', (-4, 8), attrs.target_key(obj)), cfg
        _, pairs, legend = attrs._samples(ctx, settings=cfg)
        assert [v for _, v in pairs] == [-2, 3] and legend[-2:] == (-4, 8), legend
        # Display settings have no undo step. Undo a real scene edit to invalidate the manual owner.
        assert bpy.ops.object.empty_add('EXEC_DEFAULT', True, type='PLAIN_AXES') == {'FINISHED'}
        marker = ctx.active_object.name
    yield from api['wait'](4)
    with api['view']():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from api['wait'](6)
    with api['view']():
        assert marker not in bpy.data.objects and ctx.active_object.name == name, 'sample scene undo'
        after = guides._key(ctx)
        assert after in guides._views, ('sample ownership after undo', key, after, list(guides._views))
        cfg = guides._views[after].sample_settings
        assert cfg == attrs.SampleSettings(2, 11), cfg
        assert attrs._samples(ctx, settings=cfg)[2][-2:] == (-2, 3), 'automatic range after undo'


def _paint(api):
    with api['view']():
        obj = _quad('R3Paint')
        mask = obj.vertex_groups.new(name='TwistMask')
        mask.add([0, 1], 0.375, 'REPLACE')
        other = obj.vertex_groups.new(name='Other')
        other.add([2, 3], 0.75, 'REPLACE')
        obj.vertex_groups.active_index = other.index
        mod = obj.modifiers.new('R3Twist', 'SIMPLE_DEFORM')
        mod.deform_method = 'TWIST'
        mod.factor = 0.5
        mod.vertex_group = mask.name
        bpy.context.view_layer.update()
        result = bpy.ops.object.axismeld_deformer_paint('INVOKE_DEFAULT', target='nonlinear')
        assert result == {'RUNNING_MODAL'}, ('paint dialog', result)
    yield from api['wait'](6)
    assert obj.mode == 'OBJECT' and obj.vertex_groups.active == other, 'paint changed before confirmation'
    yield from api['tap']('RET', count=8)
    with api['view']():
        try:
            assert obj.mode == 'WEIGHT_PAINT' and bpy.context.weight_paint_object == obj, 'paint mode'
            assert obj.vertex_groups.active == mask and len(obj.vertex_groups) == 2, 'paint mask selection'
            assert len(obj.modifiers) == 1 and mod.vertex_group == mask.name, 'paint modifier changed'
            assert [tuple((w.group, w.weight) for w in v.groups) for v in obj.data.vertices] == [
                ((mask.index, 0.375),)] * 2 + [((other.index, 0.75),)] * 2, 'paint changed weights'
        finally:
            if obj.mode == 'WEIGHT_PAINT':
                assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def cases():
    return [
        ('volume-sphere', partial(_volume, shape='sphere', expected=4 * pi / 3)),
        ('volume-cube', partial(_volume, shape='cube', expected=8)),
        ('volume-cone', partial(_volume, shape='cone', expected=2 * pi / 3)),
        ('sample-range', _samples),
        ('paint-group', _paint),
    ]
