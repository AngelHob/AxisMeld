# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-way, evaluated-only color preview on an independent topology snapshot."""
from array import array
from math import isfinite

import bpy


_PREVIEW = 'Linked Color Preview'
_COUNTS = ('Point Count', 'Edge Count', 'Face Count', 'Face Corner Count')


def _counts(mesh):
    return len(mesh.vertices), len(mesh.edges), len(mesh.polygons), len(mesh.loops)


def _inputs(context):
    view = context.space_data
    if (context.mode != 'OBJECT' or getattr(view, 'type', None) != 'VIEW_3D' or
            view.local_view or view.use_local_collections or not view.show_object_viewport_mesh or
            not context.collection or not context.collection.is_editable or
            context.collection.library or context.collection.override_library or
            not context.scene.is_editable or context.scene.library or context.scene.override_library):
        return None
    source = context.active_object
    selected = tuple(context.selected_objects)
    if len(selected) != 2 or source not in selected or source != context.view_layer.objects.active:
        return None
    target = next(obj for obj in selected if obj != source)
    for obj in selected:
        if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.is_instancer or obj.hide_select or
                obj.parent or obj.constraints or obj.modifiers or obj.rigid_body or obj.data.shape_keys or
                obj.data.is_editmode or obj.data.users != 1 or
                not obj.visible_get(view_layer=context.view_layer, viewport=view) or
                any(x.library or x.override_library or not x.is_editable or x.animation_data
                    for x in (obj, obj.data)) or not abs(obj.matrix_world.determinant()) > 1e-12):
            return None
    counts = _counts(source.data)
    if (target.data == source.data or _counts(target.data) != counts or not counts[2] or
            counts[0] > 100000 or counts[1] > 300000 or counts[3] > 300000):
        return None
    color = source.data.color_attributes.active_color
    if (color is None or color.is_internal or color.name.startswith('.') or
            color.domain not in {'POINT', 'CORNER'} or color.data_type not in {'FLOAT_COLOR', 'BYTE_COLOR'}):
        return None
    stamp = (context.collection.session_uid, counts, color.name, color.domain, color.data_type,
             color.as_pointer(), tuple((obj.session_uid, obj.data.session_uid, tuple(map(tuple, obj.matrix_world)))
                                       for obj in (source, target)))
    return source, target, color, stamp


def _values(items, key, width=1, code='i'):
    values = array(code, [0]) * (width * len(items))
    items.foreach_get(key, values)
    return values


def _topology(mesh):
    return (_values(mesh.edges, 'vertices', 2), _values(mesh.polygons, 'loop_start'),
            _values(mesh.loops, 'vertex_index'), _values(mesh.loops, 'edge_index'))


def _graph(tree, source, color):
    tree.is_modifier = True
    for direction in ('INPUT', 'OUTPUT'):
        tree.interface.new_socket(name='Geometry', in_out=direction, socket_type='NodeSocketGeometry')
    link = tree.links.new

    def node(kind, x, y, **props):
        n = tree.nodes.new(kind)
        n.location = (x, y)
        for key, value in props.items():
            setattr(n, key, value)
        return n

    base = node('NodeGroupInput', -1650, 550).outputs[0]
    info = node('GeometryNodeObjectInfo', -1650, 240, transform_space='ORIGINAL')
    info.inputs['Object'].default_value = source
    info.inputs['As Instance'].default_value = False
    original = info.outputs['Geometry']
    index = node('GeometryNodeInputIndex', -1650, -140).outputs[0]
    named = node('GeometryNodeInputNamedAttribute', -1280, 1180, data_type='FLOAT_COLOR')
    named.inputs['Name'].default_value = color.name

    def sample(value, domain, kind, y):
        n = node('GeometryNodeSampleIndex', -930, y, data_type=kind, domain=domain, clamp=False)
        link(original, n.inputs['Geometry'])
        link(value, n.inputs['Value'])
        link(index, n.inputs['Index'])
        return n.outputs['Value']

    def compare(a, b, y, operation):
        n = node('FunctionNodeCompare', -680, y, data_type='INT', operation=operation)
        link(a, n.inputs['A'])
        if isinstance(b, int):
            n.inputs['B'].default_value = b
        else:
            link(b, n.inputs['B'])
        return n.outputs[0]

    def statistic(geometry, field, domain, y, output):
        n = node('GeometryNodeAttributeStatistic', -410, y, data_type='FLOAT', domain=domain)
        link(geometry, n.inputs['Geometry'])
        link(field, n.inputs['Attribute'])
        return n.outputs[output]

    # Exists is a field on the source. Compare integer indices before reducing
    # booleans, so no index ever passes through a floating-point sum or hash.
    gates = [statistic(original, named.outputs['Exists'], color.domain, 780, 'Min')]
    for i, geometry in enumerate((original, base)):
        size = node('GeometryNodeAttributeDomainSize', -1180, 560 - 780 * i, component='MESH')
        link(geometry, size.inputs['Geometry'])
        for j, (name, count) in enumerate(zip(_COUNTS, _counts(source.data))):
            gates.append(compare(size.outputs[name], count, 600 - 190 * (4 * i + j), 'EQUAL'))

    edges = node('GeometryNodeInputMeshEdgeVertices', -1330, -1060)
    for i, (domain, field) in enumerate((
            ('EDGE', edges.outputs['Vertex Index 1']),
            ('EDGE', edges.outputs['Vertex Index 2']),
            ('CORNER', node('GeometryNodeFaceOfCorner', -1330, -1770).outputs['Face Index']),
            ('CORNER', node('GeometryNodeVertexOfCorner', -1330, -2130).outputs['Vertex Index']),
            ('CORNER', node('GeometryNodeEdgesOfCorner', -1330, -2490).outputs['Next Edge Index']),
    )):
        y = -1050 - i * 360
        equal = compare(field, sample(field, domain, 'INT', y), y, 'EQUAL')
        gates.append(statistic(base, equal, domain, y, 'Min'))

    column = 0
    while len(gates) > 1:
        reduced = []
        for i in range(0, len(gates) - 1, 2):
            both = node('FunctionNodeBooleanMath', -140 + column * 210, 600 - i * 240, operation='AND')
            link(gates[i], both.inputs[0])
            link(gates[i + 1], both.inputs[1])
            reduced.append(both.outputs[0])
        gates = reduced + (gates[-1:] if len(gates) % 2 else [])
        column += 1

    store = node('GeometryNodeStoreNamedAttribute', 510, 1130, domain=color.domain, data_type='FLOAT_COLOR')
    store.inputs['Name'].default_value = _PREVIEW
    link(base, store.inputs['Geometry'])
    link(sample(named.outputs['Attribute'], color.domain, 'FLOAT_COLOR', 1150), store.inputs['Value'])
    # An invalid reference produces an empty preview, never a partial transfer.
    switch = node('GeometryNodeSwitch', 790, 940, input_type='GEOMETRY')
    link(gates[0], switch.inputs['Switch'])
    link(store.outputs['Geometry'], switch.inputs['True'])
    link(switch.outputs[0], node('NodeGroupOutput', 1050, 920).inputs[0])


def _create(context, source, target, color):
    from bl_ui.space_axismeld_layout import _t
    mesh = target.data
    topology = _topology(mesh)
    if topology != _topology(source.data) or len(set(topology[2])) != len(mesh.vertices):
        raise ValueError(_t(context, 'Matching indexed faces and edges without loose vertices required',
                            '需要点全部属于面、边和面角索引顺序完全相同的网格'))
    positions = _values(mesh.vertices, 'co', 3, 'f')
    bounds = [(obj.matrix_world @ corner).x for obj in (source, target)
              for corner in _corners(obj)]
    if not all(map(isfinite, bounds)) or not all(map(isfinite, positions)):
        raise ValueError(_t(context, 'Non-finite mesh coordinates', '网格坐标无效'))
    matrix = target.matrix_world.copy()
    matrix.translation.x += max(bounds) - min(bounds[8:]) + max(0.1, target.dimensions.length * 0.1)
    data = obj = tree = None
    try:
        data = bpy.data.meshes.new(_PREVIEW)
        data.vertices.add(len(mesh.vertices))
        data.edges.add(len(mesh.edges))
        data.loops.add(len(mesh.loops))
        data.polygons.add(len(mesh.polygons))
        data.vertices.foreach_set('co', positions)
        data.edges.foreach_set('vertices', topology[0])
        data.polygons.foreach_set('loop_start', topology[1])
        data.loops.foreach_set('vertex_index', topology[2])
        data.loops.foreach_set('edge_index', topology[3])
        data.update()
        layer = data.color_attributes.new(name=_PREVIEW, type='FLOAT_COLOR', domain=color.domain)
        data.color_attributes.active_color = layer
        obj = bpy.data.objects.new(_PREVIEW, data)
        obj.matrix_world = matrix
        obj.hide_render = True
        tree = bpy.data.node_groups.new(_PREVIEW, 'GeometryNodeTree')
        _graph(tree, source, color)
        mod = obj.modifiers.new(_PREVIEW, 'NODES')
        mod.show_render = False
        mod.node_group = tree
        context.collection.objects.link(obj)
        context.view_layer.update()
        evaluated = obj.evaluated_get(context.evaluated_depsgraph_get()).data
        if (not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                _counts(evaluated) != _counts(mesh) or _topology(evaluated) != topology or
                evaluated.color_attributes.get(_PREVIEW) is None):
            raise ValueError(_t(context, 'Could not display the indexed preview', '无法显示索引匹配的预览副本'))
    except Exception:
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
        if tree is not None and not tree.users:
            bpy.data.node_groups.remove(tree)
        if data is not None and not data.users:
            bpy.data.meshes.remove(data)
        raise


def _corners(obj):
    from mathutils import Vector
    return map(Vector, obj.bound_box)


class OBJECT_OT_axismeld_color_link_preview(bpy.types.Operator):
    bl_idname = 'object.axismeld_color_link_preview'
    bl_label = 'Create One-Way Color Preview Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(_inputs(context))

    def invoke(self, context, _event):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime
        values = _inputs(context)
        self._origin = menubar_runtime.source_token(context)
        if not self._origin or not values:
            return {'CANCELLED'}
        source, target, color, self._stamp = values
        self._labels = source.name, color.name, target.name
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, 'Create One-Way Color Preview Copy', '创建单向颜色引用预览副本'),
            translate=False, width=490)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        source, color, target = self._labels
        for en, zh in (
            (f'Source: {source} / {color}', f'颜色源：{source} / {color}'),
            (f'Geometry snapshot: {target}', f'静态几何来源：{target}'),
            ('New non-rendering copy offset along world +X', '沿世界 +X 偏移新副本，不参与渲染'),
            ('Reads by layer name and index. No two-way sharing.', '按名称和索引单向读取，同名替换会重新引用。'),
            ('Missing layer or topology mismatch hides the preview.', '色层缺失或拓扑不匹配时不显示预览。'),
            ('Use Solid > Attribute. Disable the modifier to stop.', '请用实体着色的属性颜色查看。关闭修改器可停用。'),
        ):
            self.layout.label(text=_t(context, en, zh), translate=False)

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime
        values = _inputs(context)
        if (not values or getattr(self, '_origin', '') != menubar_runtime.source_token(context) or
                values[-1] != getattr(self, '_stamp', None)):
            self.report({'WARNING'}, _t(context, 'Selection or color source changed', '选择或颜色来源已更改'))
            return {'CANCELLED'}
        try:
            _create(context, *values[:3])
        except (AttributeError, RuntimeError, TypeError, ValueError, OverflowError, MemoryError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_color_link_preview,)
