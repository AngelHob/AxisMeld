# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Live UV sharing using linked meshes and Blender's native Data Transfer modifier."""
import bpy

from . import translate as t

_PREFIX = 'AxisMeld UV Share'


def _links(obj):
    for mod in obj.modifiers:
        if (mod.type == 'DATA_TRANSFER' and mod.name.startswith(_PREFIX) and mod.object
                and mod.use_loop_data and mod.data_types_loops == {'UV'} and mod.loop_mapping == 'TOPOLOGY'
                and mod.layers_uv_select_dst == 'NAME'
                and not (mod.data_types_edges or mod.data_types_verts or mod.data_types_polys)):
            yield mod


def family(obj, objects):
    layer = obj.data.uv_layers.active
    if not layer:
        return [other for other in objects if other.data == obj.data]
    parent = obj
    name = layer.name
    for mod in _links(obj):
        if mod.layers_uv_select_src == name:
            parent, name = mod.object, mod.layers_uv_select_src
            break
    return [other for other in objects if other.type == 'MESH' and (
        other.data == parent.data or other.data == obj.data or
        any(mod.object == parent and mod.layers_uv_select_src == name for mod in _links(other)))]


def _bound(data):
    for other in bpy.data.objects:
        if other.type != 'MESH':
            continue
        for mod in _links(other):
            if other.data == data or mod.object.data == data:
                yield mod, 'layers_uv_select_src'


def bindings(data):
    # These dynamic RNA enums store numeric layer indices, not names.
    return [(mod, prop, getattr(mod, prop)) for mod, prop in _bound(data)]


def restore_bindings(entries):
    for mod, prop, name in entries:
        if getattr(mod, prop) != name:
            setattr(mod, prop, name)


def unshare(context):
    from .sets import objects
    targets = [(ob, mod) for ob in objects(context) for mod in _links(ob)
               if ob.data.uv_layers.active and mod.layers_uv_select_src == ob.data.uv_layers.active.name]
    if not targets or not all(ob.is_editable and not ob.library for ob, _ in targets):
        raise ValueError(t(context, 'Select a writable receiving object and its shared set',
                           '请选择可写的接收物体及其共享 UV 集'))
    for ob, mod in targets:
        ob.modifiers.remove(mod)
    return len(targets)


def share(context):
    from .sets import _propagate, _topology, objects
    source = context.active_object
    selected = objects(context)
    targets = [o for o in selected if o.data != source.data]
    if source not in selected or len(selected) < 2:
        raise ValueError(t(context, 'Select instances with their source active', '请多选实例并激活源物体'))
    if not targets:
        # Native linked duplicates already share the complete Mesh datablock.
        return 0
    layer = source.data.uv_layers.active
    if not layer or layer.name in {'ALL', 'INDEX', 'NAME', 'ACTIVE'}:
        raise ValueError(t(context, 'Choose an unambiguous UV set name', '请使用无歧义的 UV 集名称'))
    name = layer.name
    graph = context.evaluated_depsgraph_get()
    topology = _topology(source.data)
    if (any(_topology(o.evaluated_get(graph).data) != topology for o in [source, *targets])
            or any(m.type == 'DATA_TRANSFER' and m.object in targets for m in source.modifiers)
            or any(m.layers_uv_select_src == name for m in _links(source))):
        raise ValueError(t(context, 'Use a source without incoming transfers and matching evaluated topology',
                           '请使用没有传入共享的源物体，并检查求值后拓扑是否一致'))
    pending = []
    for ob in targets:
        if not ob.is_editable or ob.library or _topology(ob.data) != topology:
            raise ValueError(t(context, 'Check mesh permissions and topology', '请检查网格权限和拓扑'))
        found = next((m for m in _links(ob) if m.layers_uv_select_src == name), None)
        if found:
            if found.object == source and found.layers_uv_select_src == name:
                continue
            raise ValueError(t(context, 'Remove the previous UV share first', '请先解除已有的 UV 共享'))
        pending.append(ob)

    old = {o.data: (o.data.uv_layers.active_index, name in o.data.uv_layers) for o in targets}
    created = []
    _propagate(context)
    try:
        for ob in pending:
            mod = ob.modifiers.new(_PREFIX, 'DATA_TRANSFER')
            created.append((ob, mod))
            mod.object = source
            mod.use_object_transform = False
            mod.use_loop_data = True
            mod.data_types_loops = {'UV'}
            mod.loop_mapping = 'TOPOLOGY'
            mod.layers_uv_select_src = name
            # Both dynamic RNA enums can enumerate source names. Match
            # by name on the receiver even if its layer order differs.
            mod.layers_uv_select_dst = 'NAME'
            mod.mix_mode = 'REPLACE'
            mod.mix_factor = 1.
            if mod.layers_uv_select_src != name or mod.layers_uv_select_dst != 'NAME':
                raise ValueError(t(context, 'Could not link these layers', '无法链接这些 UV 集'))
    except (RuntimeError, TypeError, ValueError) as exc:
        for ob, mod in reversed(created):
            ob.modifiers.remove(mod)
        for data, (active, existed) in old.items():
            layers = data.uv_layers
            if not existed and name in layers:
                layers.remove(layers[name])
            if layers:
                layers.active_index = active
        raise ValueError(t(context, 'Could not create a native UV transfer', '无法建立原生 UV 传递')) from exc
    return len(created)
