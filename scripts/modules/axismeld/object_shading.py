# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object-mode edge shading. Preserve authored normals and all other mesh users."""
from contextlib import ExitStack
from math import isfinite, pi

import bpy

_FIELDS = (('sharp_face', 'FACE'), ('sharp_edge', 'EDGE'))
_ANGLE_INPUT = '_axismeld_shading_angle_v1'
_NORMAL_MODIFIERS = frozenset({'NORMAL_EDIT', 'WEIGHTED_NORMAL', 'DATA_TRANSFER', 'NODES'})
_ERRORS = (ValueError, TypeError, RuntimeError, ReferenceError, AttributeError, KeyError, MemoryError)


def available(targets):
    if not targets:
        return False, 'Select an editable mesh with faces'
    for obj in targets:
        if (obj.type != 'MESH' or obj.mode != 'OBJECT' or not obj.is_editable or obj.library or
                obj.override_library or not obj.data or not obj.data.is_editable or obj.data.library or
                obj.data.override_library or obj.data.is_editmode or not obj.data.polygons):
            return False, 'Select editable local meshes with faces'
    return True, ''


def _read(mesh, name, domain):
    attr = mesh.attributes.get(name)
    if not attr:
        return None
    if attr.domain != domain or attr.data_type != 'BOOLEAN':
        raise ValueError('Incompatible mesh attribute: ' + name)
    data = bytearray(len(attr.data))
    attr.data.foreach_get('value', memoryview(data).cast('?'))
    return data


def _set(mesh, name, domain, values):
    attr = mesh.attributes.get(name)
    if values is None:
        if attr is not None:
            mesh.attributes.remove(attr)
        return
    if attr is None:
        attr = mesh.attributes.new(name=name, type='BOOLEAN', domain=domain)
    if attr.name != name or attr.domain != domain or len(attr.data) != len(values):
        raise RuntimeError('Unable to write mesh shading attribute: ' + name)
    attr.data.foreach_set('value', memoryview(values).cast('?'))


def _active(mesh, name):
    if name:
        index = mesh.attributes.find(name)
        if index >= 0:
            mesh.attributes.active_index = index
    mesh.update()


def _restore(mesh, before, active):
    for name, domain in _FIELDS:
        _set(mesh, name, domain, before[name])
    _active(mesh, active)


def _apply_mesh(mesh, angle, rollback):
    before = {name: _read(mesh, name, domain) for name, domain in _FIELDS}
    active = mesh.attributes.active
    active_name = active.name if active else ''
    rollback.callback(_restore, mesh, before, active_name)
    if 0 < angle < pi:
        mesh.set_sharp_from_angle(angle=angle)
        for name, domain in _FIELDS:
            if before[name] is not None and mesh.attributes.get(name) is None:
                _set(mesh, name, domain, bytearray(len(before[name])))
    else:
        # Explicit edges keep the hard state visible to subsequent Edit Mode commands.
        if before['sharp_face'] is not None:
            _set(mesh, 'sharp_face', 'FACE', bytearray(len(mesh.polygons)))
        if before['sharp_edge'] is not None or angle <= 0:
            _set(mesh, 'sharp_edge', 'EDGE', bytearray([int(angle <= 0)]) * len(mesh.edges))
    _active(mesh, active_name)


def _shading_tree(rollback):
    tree = bpy.data.node_groups.new('AxisMeld Edge Shading', 'GeometryNodeTree')
    rollback.callback(bpy.data.node_groups.remove, tree)
    tree.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    angle = tree.interface.new_socket(name='Angle', in_out='INPUT', socket_type='NodeSocketFloat')
    angle.subtype = 'ANGLE'
    angle.min_value, angle.max_value = 0., pi
    tree[_ANGLE_INPUT] = angle.identifier
    tree.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')

    def node(kind, x, y=0):
        item = tree.nodes.new(kind)
        item.location = x, y
        return item

    source = node('NodeGroupInput', -720)
    remove = node('GeometryNodeRemoveAttribute', -490)
    remove.inputs['Name'].default_value = 'custom_normal'
    faces = node('GeometryNodeSetShadeSmooth', -250)
    faces.domain = 'FACE'
    faces.inputs['Shade Smooth'].default_value = True
    edges = node('GeometryNodeSetShadeSmooth', 220)
    edges.domain = 'EDGE'
    output = node('NodeGroupOutput', 450)
    connect = tree.links.new
    for a, b in ((source, remove), (remove, faces), (faces, edges), (edges, output)):
        connect(a.outputs[0], b.inputs[0])

    # Two coplanar faces must still split at the explicit zero (Harden) setting.
    edge_angle = node('GeometryNodeInputMeshEdgeAngle', -490, -290)
    compare = node('FunctionNodeCompare', -250, -290)
    compare.data_type, compare.operation = 'FLOAT', 'LESS_EQUAL'
    connect(edge_angle.outputs[0], compare.inputs[0])
    connect(source.outputs[1], compare.inputs[1])
    positive = node('ShaderNodeMath', -250, -560)
    positive.operation = 'GREATER_THAN'
    positive.inputs[1].default_value = 0.
    connect(source.outputs[1], positive.inputs[0])
    smooth = node('FunctionNodeBooleanMath', -15, -300)
    smooth.operation = 'AND'
    connect(compare.outputs[0], smooth.inputs[0])
    connect(positive.outputs[0], smooth.inputs[1])
    connect(smooth.outputs[0], edges.inputs['Shade Smooth'])
    return tree


def _requires_modifier(obj):
    mesh = obj.data
    return (mesh.users - int(mesh.use_fake_user) > 1 or mesh.has_custom_normals or mesh.animation_data or
            any(m.type in _NORMAL_MODIFIERS for m in obj.modifiers))


def _set_angle(obj, modifier, key, angle, visible):
    # Geometry Nodes in the bundled Blender exposes socket values through typed RNA.
    getattr(modifier.properties.inputs, key).value = float(angle)
    modifier.show_viewport = visible
    obj.update_tag()


def _apply_modifier(obj, angle, tree, rollback):
    for modifier in reversed(obj.modifiers):
        if modifier.type != 'NODES' or not modifier.node_group:
            continue
        key = modifier.node_group.get(_ANGLE_INPUT)
        if not isinstance(key, str):
            continue
        socket = next((s for s in modifier.node_group.interface.items_tree
                       if s.item_type == 'SOCKET' and s.in_out == 'INPUT' and s.identifier == key), None)
        if not socket or socket.socket_type != 'NodeSocketFloat' or socket.subtype != 'ANGLE':
            continue
        value = getattr(modifier.properties.inputs, key).value
        rollback.callback(_set_angle, obj, modifier, key, value, modifier.show_viewport)
        _set_angle(obj, modifier, key, angle, True)
        return tree
    if tree is None:
        tree = _shading_tree(rollback)
    modifier = obj.modifiers.new('Edge Shading', 'NODES')
    rollback.callback(obj.modifiers.remove, modifier)
    modifier.node_group = tree
    _set_angle(obj, modifier, tree[_ANGLE_INPUT], angle, True)
    return tree


def run(context, targets, operator, mode, angle):
    from bl_ui.space_axismeld_layout import _t
    valid, reason = available(targets)
    if not valid or mode not in {'HARD', 'SOFT', 'ANGLE'} or not isfinite(angle) or angle < 0:
        operator.report({'WARNING'}, reason or _t(context, 'Invalid edge angle', '无效的边角度'))
        return {'CANCELLED'}
    threshold = {'SOFT': pi, 'HARD': 0., 'ANGLE': min(angle, pi)}[mode]
    rollback = ExitStack()
    try:
        tree = None
        for obj in targets:
            if _requires_modifier(obj):
                tree = _apply_modifier(obj, threshold, tree, rollback)
            else:
                _apply_mesh(obj.data, threshold, rollback)
    except _ERRORS as exc:
        try:
            rollback.close()
        except _ERRORS as restore:
            # Retain an undo step if Blender also rejected rollback.
            operator.report({'ERROR'}, _t(context, 'Undo to restore shading: ', '请撤销以还原着色。') +
                            f'{exc} ({restore})')
            return {'FINISHED'}
        operator.report({'WARNING'}, str(exc) or type(exc).__name__)
        return {'CANCELLED'}
    rollback.pop_all()
    return {'FINISHED'}
