# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 window case for the Deform > Solidify option box."""

import bpy

from axismeld import maya_options, modeling_adapter
from axismeld.maya_menu_reference import REFERENCE_MENUS as HOTBOX
from axismeld.menubar_reference import REFERENCE_MENUS as MENUBAR


def _coordinates(obj):
    return tuple(v.co.copy() for v in obj.data.vertices)


def _evaluated(obj):
    return _coordinates(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))


def _rigid_strength(api):
    body = 'deform.rigid_translation_copy'
    key = body + '.options'
    for menus in (MENUBAR, HOTBOX):
        root = next(row for row in menus if row['id'] == 'modeling.deform')
        row, = (child for child in root['children'] if child['id'] == 'maya.modeling.deform.solidify')
        assert maya_options.resolve(root['id'], row, body)[0] == key

    with api['view']():
        ctx = bpy.context
        bpy.ops.object.select_all(action='DESELECT')
        bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0))
        obj = ctx.active_object
        rest = _coordinates(obj)
        inside = [i for i, p in enumerate(rest) if p.z > 0 and (p.x > 0 or p.y > 0)]
        assert len(inside) == 3
        group = obj.vertex_groups.new(name='R8 Corner')
        group.add(inside, 1.0, 'REPLACE')
        deform = obj.modifiers.new('R8 Taper', 'SIMPLE_DEFORM')
        deform.deform_method = 'TAPER'
        deform.deform_axis = 'Z'
        deform.factor = 0.4
        ctx.view_layer.update()
        moved = _evaluated(obj)
        delta = [moved[i] - rest[i] for i in inside]
        average = (delta[0] + delta[1] + delta[2]) / len(inside)
        assert average.length > 1e-4 and any((d - average).length > 1e-4 for d in delta)
        old_ids = {o.session_uid for o in bpy.data.objects}
        counts = len(bpy.data.meshes), len(bpy.data.node_groups)

    for confirm in (False, True):
        yield from api['wait'](5)
        with api['view']():
            ok, reason = modeling_adapter.available(ctx, key)
            assert ok, reason
            call = modeling_adapter.resolve(ctx, key)
            assert call.invoke and call.undo and dict(call.kwargs)['show_options']
            status = modeling_adapter.operation(call)('INVOKE_DEFAULT', True, **dict(call.kwargs), strength=0.5)
            assert status == {'RUNNING_MODAL'}, status
            assert {o.session_uid for o in bpy.data.objects} == old_ids
        yield from api['wait'](5)
        yield from api['tap']('RET' if confirm else 'ESC', count=7)
        with api['view']():
            assert ctx.active_object == obj and tuple(ctx.selected_objects) == (obj,)
            assert _coordinates(obj) == rest and _evaluated(obj) == moved and len(obj.modifiers) == 1
            assert not obj.add_rest_position_attribute and obj.vertex_groups.active == group
            added = [o for o in bpy.data.objects if o.session_uid not in old_ids]
            if not confirm:
                assert not added and counts == (len(bpy.data.meshes), len(bpy.data.node_groups))
                continue
            result, = added
            assert result.data != obj.data and result.hide_render and _coordinates(result) == rest
            assert [m.type for m in result.modifiers] == ['SIMPLE_DEFORM', 'NODES']
            actual = _evaluated(result)
            assert len(actual) == len(rest)
            for i, co in enumerate(actual):
                expected = moved[i].lerp(rest[i] + average, 0.5) if i in inside else moved[i]
                assert (co - expected).length < 2e-5, (i, tuple(co), tuple(expected))


def cases():
    return [('rigid_strength', _rigid_strength)]
