# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private-window driver: native settings, no synthetic brush strokes."""
import bpy
from axismeld import adapter, sculpt_brushes


def _fixture(name):
    assert bpy.context.mode == 'OBJECT'
    assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
    obj = bpy.context.active_object
    obj.name = name
    obj.shape_key_add(name='Basis', from_mix=False)
    target = obj.shape_key_add(name='Target', from_mix=False)
    target.data[0].co.z += 0.5
    target.value = 1.0
    obj.active_shape_key_index = 1
    bpy.context.view_layer.update()
    return obj, target


def _positions(obj):
    return tuple((key.name, tuple(tuple(p.co) for p in key.data)) for key in obj.data.shape_keys.key_blocks)


def _tool(api):
    area, _ = api['loc']()
    sidebar = next(r for r in area.regions if r.type == 'UI')
    assert sidebar.width > 40 and sidebar.active_panel_category == 'Tool', sidebar.active_panel_category


def _smooth(api):
    cmd = 'sculpt.smooth_target.options'
    with api['view']():
        obj, target = _fixture('R5 Smooth')
        other = obj.shape_key_add(name='Dependent', from_mix=False)
        other.relative_key = target
        obj.active_shape_key_index = 1
        before = _positions(obj)
        assert not adapter.available(bpy.context, cmd)[0]
        assert bpy.ops.object.mode_set(mode='SCULPT') == {'FINISHED'}
    try:
        yield from api['wait'](8)
        with api['view']():
            assert not adapter.available(bpy.context, cmd)[0], 'dependent key'
            other.relative_key = obj.data.shape_keys.reference_key
            other.value = 1.0
            assert not adapter.available(bpy.context, cmd)[0], 'second contributing key'
            other.value = 0.0
            target.lock_shape = True
            assert not adapter.available(bpy.context, cmd)[0], 'locked target'
            target.lock_shape = False
            bpy.context.view_layer.update()
            valid, reason = adapter.available(bpy.context, cmd)
            assert valid, reason
        result = api['dispatch'](cmd)
        assert result == {'FINISHED'}, result
        yield from api['wait'](10)
        with api['view']():
            _tool(api)
            assert sculpt_brushes.active(bpy.context, 'sculpt.smooth')
            assert obj.active_shape_key == target and _positions(obj) == before
    finally:
        with api['view']():
            bpy.ops.object.mode_set(mode='OBJECT')


def _mask(api):
    cmd = 'sculpt.mask_target.options'
    with api['view']():
        obj, target = _fixture('R5 Mask')
        before = _positions(obj)
        assert not adapter.available(bpy.context, cmd)[0], 'missing group'
        group = obj.vertex_groups.new(name='Target Mask')
        group.add([0], 0.5, 'REPLACE')
        target.vertex_group = group.name
        previous = obj.vertex_groups.new(name='Keep')
        obj.vertex_groups.active_index = previous.index
        group.lock_weight = True
        assert not adapter.available(bpy.context, cmd)[0], 'locked mask'
        group.lock_weight = False
        bpy.context.view_layer.update()
    try:
        for key in ('ESC', 'RET'):
            with api['view']():
                valid, reason = adapter.available(bpy.context, cmd)
                assert valid, reason
            result = api['dispatch'](cmd)
            assert result == {'RUNNING_MODAL'}, result
            yield from api['wait'](6)
            assert obj.mode == 'OBJECT' and obj.vertex_groups.active == previous
            yield from api['tap'](key, count=10)
            if key == 'ESC':
                assert obj.mode == 'OBJECT' and obj.vertex_groups.active == previous
        _tool(api)
        assert obj.mode == 'WEIGHT_PAINT' and obj.vertex_groups.active == group
        assert group.weight(0) == 0.5 and _positions(obj) == before
    finally:
        with api['view']():
            if obj.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')


def cases():
    return [('smooth_target', _smooth), ('mask_target', _mask)]
