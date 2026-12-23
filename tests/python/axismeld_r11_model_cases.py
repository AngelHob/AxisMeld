# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use the R3 window runner for the independent pair of shape targets."""
from types import SimpleNamespace

import bpy
from axismeld import maya_options, modeling_adapter, shape_swap
from axismeld.maya_menu_reference import REFERENCE_MENUS as HOTBOX
from axismeld.menubar_reference import REFERENCE_MENUS as TOP


def _geometry(obj):
    return tuple(tuple(tuple(point.co) for point in block.points)
                 for block in obj.data.shape_keys.key_blocks)


def _make(x):
    bpy.ops.mesh.primitive_plane_add(location=(x, 0, 0))
    obj = bpy.context.object
    for i, name in enumerate(('Basis', 'Active', 'Left', 'Right')):
        block = obj.shape_key_add(name=name, from_mix=False)
        if i:
            block.points[0].co.z = i
    obj.active_shape_key_index = 1
    return obj


def _request(ctx):
    owner = shape_swap._source(ctx, shape_swap._targets(ctx, choose_both=True))
    op = SimpleNamespace(_owner=owner, left='Left', right='Right', _chosen=('', ''),
                         report=lambda level, message: print(level, message))
    assert shape_swap.OBJECT_OT_axismeld_shape_swap_options.check(op, ctx) and op._stamp
    return op


def _swap(api):
    body = 'deform.shape_key_swap'
    key = body + '.options'
    for menus in (TOP, HOTBOX):
        root = next(m for m in menus if m['id'] == 'modeling.deform')
        group = next(r for r in root['children'] if r['id'] == 'maya.modeling.deform.blend_shape_c35452f3a4_1')
        row = next(r for r in group['children'] if r['id'] == group['id'] + '.swap')
        assert maya_options.resolve(root['id'], row, body)[0] == key
    with api['view']():
        ctx = bpy.context
        guard = _make(-6)
        protected = _geometry(guard)
        obj = _make(0)
        keys = obj.data.shape_keys
        left = keys.key_blocks['Left']
        right = keys.key_blocks['Right']
        left.value = 0.25
        assert left.keyframe_insert(data_path='value', frame=ctx.scene.frame_current)
        driver = right.driver_add('value')
        driver.driver.expression = '0.5'
        ctx.view_layer.update()
        before = _geometry(obj)
        channels = tuple((k.name, k.value, k.relative_key.name) for k in keys.key_blocks)
        action = keys.animation_data.action
        path = driver.data_path
        assert modeling_adapter.available(ctx, body)[0]
        assert modeling_adapter.run(ctx, key, invoke=False) == {'CANCELLED'}
        assert modeling_adapter.run(ctx, key) == {'RUNNING_MODAL'}
    yield from api['wait'](5)
    yield from api['tap']('RET', count=7)
    with api['view']():
        assert _geometry(obj) == before
        # Use the real check/execute callbacks for named choices, independent of popup pixel positions.
        execute = shape_swap.OBJECT_OT_axismeld_shape_swap_options.execute
        stale = _request(ctx)
        left.points[1].co.z = 8
        changed = _geometry(obj)
        assert execute(stale, ctx) == {'CANCELLED'} and _geometry(obj) == changed
        left.points[1].co.z = 0
        stale = _request(ctx)
        right.lock_shape = True
        assert execute(stale, ctx) == {'CANCELLED'} and _geometry(obj) == before
        right.lock_shape = False
        assert execute(_request(ctx), ctx) == {'FINISHED'}
        assert _geometry(obj) == (before[0], before[1], before[3], before[2])
        assert _geometry(guard) == protected
        assert ctx.active_object == obj and obj.active_shape_key_index == 1
        assert tuple((k.name, k.value, k.relative_key.name) for k in keys.key_blocks) == channels
        assert keys.animation_data.action == action
        assert [(f.data_path, f.driver.expression) for f in keys.animation_data.drivers] == [(path, '0.5')]


def cases():
    return [('shape_swap_pair', _swap)]
