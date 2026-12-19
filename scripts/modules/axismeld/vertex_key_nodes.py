# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native evaluated vertex-color tracks. Only the value sockets are user data."""

import re

import bpy


_OWNER = '_axm_vertex_key_nodes_v1'
_COUNTS = ('Point Count', 'Edge Count', 'Face Count', 'Face Corner Count')
_CHANGED = 'Vertex color track nodes have changed'


def _require(condition):
    if not condition:
        raise ValueError(_CHANGED)


def _parameters(name, domain, data_type, marker, counts, size):
    if (not isinstance(name, str) or not name or name.startswith('.') or '\0' in name or
            len(name.encode('utf8')) > 63 or domain not in ('POINT', 'CORNER') or
            data_type not in ('FLOAT_COLOR', 'BYTE_COLOR') or not isinstance(marker, str) or
            not re.fullmatch(r'\.amvc_[0-9a-f]{32}', marker) or
            type(size) is not int or not 1 <= size <= 128 or
            not isinstance(counts, (list, tuple)) or len(counts) != 4 or
            not all(type(n) is int and 0 <= n <= 2147483647 for n in counts) or
            counts[0 if domain == 'POINT' else 3] < size):
        raise ValueError('Invalid vertex color track parameters')


def _graph(tree, name, domain, data_type, marker, counts, size, *, build):
    # Resolve the same graph without creating temporary reference nodes when reading.
    names = set()
    edges = set()

    def node(key, kind, x, y, **properties):
        key = 'AXM ' + key
        names.add(key)
        if build:
            n = tree.nodes.new(kind)
            n.name = key
            n.location = (x, y)
            for attr, value in properties.items():
                setattr(n, attr, value)
        else:
            n = tree.nodes.get(key)
            _require(n and n.bl_idname == kind and not n.mute)
            _require(all(getattr(n, attr) == value for attr, value in properties.items()))
        return n

    def constant(socket, value):
        if build:
            socket.default_value = value
        else:
            _require(not socket.is_linked and socket.default_value == value)

    def link(src, dst):
        if build:
            tree.links.new(src, dst)
        else:
            edges.add((src, dst))

    def both(key, left, right, x, y):
        gate = node(key, 'FunctionNodeBooleanMath', x, y, operation='AND')
        link(left, gate.inputs[0])
        link(right, gate.inputs[1])
        return gate.outputs[0]

    def compare(key, src, op, value, x, y):
        cmp = node(key, 'FunctionNodeCompare', x, y, data_type='INT', operation=op)
        link(src, cmp.inputs['A'])
        constant(cmp.inputs['B'], value)
        return cmp.outputs['Result']

    geometry = node('Source', 'NodeGroupInput', -1520, 480).outputs[0]
    source = node('Color', 'GeometryNodeInputNamedAttribute', -1250, 110, data_type='FLOAT_COLOR')
    slots = node('Slots', 'GeometryNodeInputNamedAttribute', -1250, -150, data_type='INT')
    constant(source.inputs['Name'], name)
    constant(slots.inputs['Name'], marker)
    index = slots.outputs['Attribute']

    # Exists is a field. Sample one element on the incoming geometry to obtain
    # a single boolean that can guard a geometry switch, not just a selection.
    present = both('Exists', source.outputs['Exists'], slots.outputs['Exists'], -980, 330)
    sample = node('Present', 'GeometryNodeSampleIndex', -720, 400,
                  data_type='BOOLEAN', domain=domain, clamp=False)
    link(geometry, sample.inputs['Geometry'])
    link(present, sample.inputs['Value'])
    constant(sample.inputs['Index'], 0)

    dimensions = node('Counts', 'GeometryNodeAttributeDomainSize', -1250, 1110, component='MESH')
    link(geometry, dimensions.inputs['Geometry'])
    matches = [compare(label, dimensions.outputs[label], 'EQUAL', count, -980, 1330 - i * 235)
               for i, (label, count) in enumerate(zip(_COUNTS, counts))]
    vertices = both('Vertices Edges', *matches[:2], -720, 1230)
    faces = both('Faces Corners', *matches[2:], -720, 770)
    same_size = both('Same Size', vertices, faces, -470, 1010)
    valid = both('Valid', same_size, sample.outputs['Value'], -230, 790)

    lower = compare('Member', index, 'GREATER_THAN', 0, -950, -130)
    upper = compare('In Range', index, 'LESS_EQUAL', size, -950, -380)
    selection = both('Selection', lower, upper, -670, -140)
    picker = node('Colors', 'GeometryNodeIndexSwitch', -410, 60, data_type='RGBA')
    if build:
        # The native node starts with two items (zero and the first member).
        for _ in range(size - 1):
            picker.index_switch_items.new()
    _require(len(picker.index_switch_items) == size + 1)
    link(index, picker.inputs['Index'])
    link(source.outputs['Attribute'], picker.inputs[1])
    values = []
    for i in range(size + 1):
        socket = picker.inputs[i + 1]
        _require(socket.identifier == f'Item_{i}' and socket.type == 'RGBA')
        if i:
            _require(not socket.is_linked)
            values.append(socket)

    store = node('Store', 'GeometryNodeStoreNamedAttribute', 0, 300, domain=domain, data_type=data_type)
    constant(store.inputs['Name'], name)
    link(geometry, store.inputs['Geometry'])
    link(selection, store.inputs['Selection'])
    link(picker.outputs['Output'], store.inputs['Value'])
    bypass = node('Guard', 'GeometryNodeSwitch', 270, 620, input_type='GEOMETRY')
    link(valid, bypass.inputs['Switch'])
    link(geometry, bypass.inputs['False'])
    link(store.outputs['Geometry'], bypass.inputs['True'])
    result = node('Result', 'NodeGroupOutput', 540, 620)
    link(bypass.outputs[0], result.inputs[0])
    if not build:
        _require(result.is_active_output and len(tree.nodes) == len(names))
        _require(len(tree.links) == len(edges) and
                 all(e.is_valid and not e.is_muted and (e.from_socket, e.to_socket) in edges
                     for e in tree.links))
    return tuple(values)


def create(name, domain, data_type, marker, counts, size):
    """Create an unbound modifier tree. The caller initializes and keys the returned tree."""
    _parameters(name, domain, data_type, marker, counts, size)
    tree = bpy.data.node_groups.new('Vertex Color Track', 'GeometryNodeTree')
    try:
        tree.is_modifier = True
        tree[_OWNER] = marker
        for direction in ('INPUT', 'OUTPUT'):
            tree.interface.new_socket(name='Geometry', in_out=direction, socket_type='NodeSocketGeometry')
        _graph(tree, name, domain, data_type, marker, counts, size, build=True)
    except Exception:
        if not tree.users:
            bpy.data.node_groups.remove(tree, do_unlink=False)
        raise
    return tree


def sockets(tree, name, domain, data_type, marker, counts, size):
    """Return unlinked animation sockets in marker order. Never repair an unfamiliar tree."""
    _parameters(name, domain, data_type, marker, counts, size)
    try:
        _require(tree and tree.bl_idname == 'GeometryNodeTree' and tree.is_modifier and
                 not tree.library and not tree.override_library and tree.is_editable and
                 tree.users in (0, 1) and not tree.use_fake_user and tree.get(_OWNER) == marker and
                 not (tree.animation_data and tree.animation_data.drivers))
        interface = tree.interface.items_tree
        _require(len(interface) == 2 and all(item.item_type == 'SOCKET' and item.name == 'Geometry' and
                                             item.socket_type == 'NodeSocketGeometry' for item in interface)
                 and {item.in_out for item in interface} == {'INPUT', 'OUTPUT'})
        return _graph(tree, name, domain, data_type, marker, counts, size, build=False)
    except (AttributeError, IndexError, KeyError, ReferenceError, RuntimeError, TypeError) as exc:
        raise ValueError(_CHANGED) from exc
