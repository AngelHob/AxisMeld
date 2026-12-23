# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Conversion dialogs for the isolated axismeld_r3_window runner."""

from contextlib import contextmanager

import bpy


@contextmanager
def _fixture(api, action):
    ctx = bpy.context
    with api['view']():
        assert ctx.mode == 'OBJECT'
        previous, active = tuple(ctx.selected_objects), ctx.active_object
        for obj in previous:
            obj.select_set(False)
        if action == 'TEXT':
            data = bpy.data.curves.new('R3 Outline', 'FONT')
            data.body = 'O'
            data.extrude = 0.2
        else:
            data = bpy.data.meshes.new('R3 Displace')
            data.from_pydata([(0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
            attr = data.attributes.new('ArtistID', 'INT', 'POINT')
            attr.data.foreach_set('value', [23, 17, 42, 9])
        src = bpy.data.objects.new(data.name, data)
        ctx.collection.objects.link(src)
        src.location = (1, -2, 3)
        if action != 'TEXT':
            mod = src.modifiers.new('R3 Offset', 'DISPLACE')
            mod.direction, mod.strength, mod.mid_level = 'Z', 2.0, 0.25
        ctx.view_layer.update()
        src.select_set(True)
        ctx.view_layer.objects.active = src
        created = [src]
    try:
        yield src, created
    finally:
        with api['view']():
            for obj in reversed(created):
                block = obj.data
                trees = [m.node_group for m in obj.modifiers if m.type == 'NODES' and m.node_group]
                bpy.data.objects.remove(obj, do_unlink=True)
                if not block.users:
                    (bpy.data.meshes if action != 'TEXT' else bpy.data.curves).remove(block)
                for tree in trees:
                    if not tree.users:
                        bpy.data.node_groups.remove(tree)
            for obj in previous:
                obj.select_set(True)
            ctx.view_layer.objects.active = active


def _ids():
    return tuple({item.session_uid for item in pool} for pool in
                 (bpy.data.objects, bpy.data.meshes, bpy.data.curves, bpy.data.node_groups))


def _convert(api, action, src, created):
    ctx = bpy.context
    with api['view']():
        op = bpy.ops.object.axismeld_convert_type_displace
        before = _ids()
        matrix, data = src.matrix_world.copy(), src.data
        wrong = 'STATIC' if action == 'TEXT' else 'TEXT'
        assert op('INVOKE_DEFAULT', action=wrong) == {'CANCELLED'}, action
        assert _ids() == before and ctx.active_object == src
        assert op('INVOKE_DEFAULT', action=action, placement='RIGHT') == {'RUNNING_MODAL'}
    yield from api['wait'](6)
    assert _ids() == before, 'Conversion wrote before confirmation'
    yield from api['tap']('RET', count=7)
    with api['view']():
        ctx.view_layer.update()
        out = ctx.active_object
        assert out and out.session_uid not in before[0], action
        assert _ids()[0] == before[0] | {out.session_uid}
        assert out.data != data and out.data.session_uid not in before[1] | before[2]
        created.append(out)
        assert tuple(ctx.selected_objects) == (out,) and out.hide_render
        assert out.location.x > src.location.x and out.location[1:] == src.location[1:]
        assert src.data == data and src.matrix_world == matrix and not src.hide_render
        return out


def _text(api):
    with _fixture(api, 'TEXT') as (src, created):
        out = yield from _convert(api, 'TEXT', src, created)
        assert src.type == 'FONT' and src.data.body == 'O' and src.data.extrude > 0
        assert out.type == 'CURVE' and out.data.dimensions == '2D' and out.data.fill_mode == 'NONE'
        assert not out.data.extrude and not out.data.bevel_depth
        assert len(out.data.splines) == 2, 'O needs both outer contour and counter'
        for row in out.data.splines:
            assert row.type == 'BEZIER' and row.use_cyclic_u and len(row.bezier_points) >= 3
            assert any((p.handle_left - p.co).length > 1e-5 for p in row.bezier_points)


def _mesh(data, z):
    assert [tuple(v.co) for v in data.vertices] == [(0, 0, z), (2, 0, z), (2, 1, z), (0, 1, z)]
    assert [tuple(p.vertices) for p in data.polygons] == [(0, 1, 2, 3)]
    assert [p.value for p in data.attributes['ArtistID'].data] == [23, 17, 42, 9]


def _displaced(api, action):
    with _fixture(api, action) as (src, created):
        mod = src.modifiers[0]
        out = yield from _convert(api, action, src, created)
        with api['view']():
            assert out.type == 'MESH' and tuple(src.modifiers) == (mod,)
            assert (mod.direction, mod.strength, mod.mid_level) == ('Z', 2.0, 0.25)
            _mesh(src.data, 0)
            if action == 'STATIC':
                assert not out.modifiers
                _mesh(out.data, 1.5)
            else:
                assert not out.data.vertices
                nodes, = out.modifiers
                assert nodes.type == 'NODES' and not nodes.show_render
                info, = (n for n in nodes.node_group.nodes if n.bl_idname == 'GeometryNodeObjectInfo')
                assert info.inputs['Object'].default_value == src
            for strength in (2.0, 4.0):
                mod.strength = strength
                bpy.context.view_layer.update()
                graph = bpy.context.evaluated_depsgraph_get()
                _mesh(src.evaluated_get(graph).data, strength * 0.75)
                _mesh(out.evaluated_get(graph).data, strength * 0.75 if action == 'LIVE' else 1.5)
                _mesh(src.data, 0)


def cases():
    return [('convert-text', _text), ('convert-static', lambda api: _displaced(api, 'STATIC')),
            ('convert-live', lambda api: _displaced(api, 'LIVE'))]
