# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent indexed inner-object projection with native geometry nodes."""

from math import isfinite

import bpy
from bpy.props import EnumProperty


_issued = {}


def _selection(context, count):
    view = context.space_data
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            view.use_local_collections or not view.show_object_viewport_mesh or
            not view.show_object_select_mesh or not context.scene.is_editable):
        return ()
    selected = tuple(context.selected_objects)
    active = context.active_object
    if len(selected) != count or active not in selected or context.view_layer.objects.active != active:
        return ()
    return (active, *(obj for obj in selected if obj != active))


def _mesh(obj):
    return (obj and obj.type == 'MESH' and obj.mode == 'OBJECT' and not obj.is_instancer and
            not obj.parent and not obj.constraints and not obj.data.shape_keys and not obj.rigid_body and
            all(x.is_editable and not x.library and not x.override_library and not x.animation_data
                for x in (obj, obj.data)) and not obj.data.is_editmode and
            3 <= len(obj.data.vertices) <= 125000 and 3 <= len(obj.data.edges) <= 375000 and
            3 <= len(obj.data.loops) <= 500000 and abs(obj.matrix_world.to_3x3().determinant()) > 1e-10)


def _inputs(context):
    pair = _selection(context, 2)
    if not pair or not context.collection or not context.collection.is_editable:
        return ()
    outer, inner = pair
    if not _mesh(outer) or not _mesh(inner) or inner.modifiers or len(outer.modifiers) != 1:
        return ()
    mod = outer.modifiers[0]
    if mod.type != 'SHRINKWRAP' or not mod.show_viewport or not mod.target:
        return ()
    target = mod.target
    if (target in pair or not _mesh(target) or target.modifiers or
            len(outer.data.vertices) != len(inner.data.vertices) or
            len(outer.data.edges) != len(inner.data.edges) or
            len(outer.data.polygons) != len(inner.data.polygons) or
            any(obj.hide_select or not obj.visible_get(view_layer=context.view_layer,
                                                      viewport=context.space_data)
                for obj in (outer, inner, target))):
        return ()
    return outer, inner, target


def _graph(tree, target, inner, count):
    tree.is_modifier = True
    for direction in ('INPUT', 'OUTPUT'):
        tree.interface.new_socket(name='Geometry', in_out=direction, socket_type='NodeSocketGeometry')

    def node(kind, x, y, **settings):
        n = tree.nodes.new(kind)
        n.location = (x, y)
        for key, value in settings.items():
            setattr(n, key, value)
        return n

    def geometry(obj, y):
        n = node('GeometryNodeObjectInfo', -1120, y, transform_space='RELATIVE')
        n.inputs['Object'].default_value = obj
        n.inputs['As Instance'].default_value = False
        return n.outputs['Geometry']

    link = tree.links.new
    base = node('NodeGroupInput', -1120, 520).outputs['Geometry']
    guide = geometry(inner, 200)
    surface = geometry(target, -490)
    pos = node('GeometryNodeInputPosition', -880, -170).outputs['Position']
    index = node('GeometryNodeInputIndex', -880, -290).outputs['Index']
    sample = node('GeometryNodeSampleIndex', -670, -40,
                  data_type='FLOAT_VECTOR', domain='POINT', clamp=False)
    link(guide, sample.inputs['Geometry'])
    link(pos, sample.inputs['Value'])
    link(index, sample.inputs['Index'])

    ray = node('GeometryNodeRaycast', -140, -20)
    link(surface, ray.inputs['Target Geometry'])
    link(pos, ray.inputs['Source Position'])
    for op, output, input_name, y in (('SUBTRACT', 'Vector', 'Ray Direction', 0),
                                      ('DISTANCE', 'Value', 'Ray Length', -285)):
        vector = node('ShaderNodeVectorMath', -415, y, operation=op)
        link(sample.outputs['Value'], vector.inputs[0])
        link(pos, vector.inputs[1])
        link(vector.outputs[output], ray.inputs[input_name])

    valid = ray.outputs['Is Hit']
    for i, source in enumerate((base, guide)):
        size = node('GeometryNodeAttributeDomainSize', -850, 720 - 260 * i, component='MESH')
        link(source, size.inputs['Geometry'])
        same = node('FunctionNodeCompare', -600, 720 - 260 * i, data_type='INT', operation='EQUAL')
        link(size.outputs['Point Count'], same.inputs['A'])
        same.inputs['B'].default_value = count
        both = node('FunctionNodeBooleanMath', 75 + 195 * i, 430, operation='AND')
        link(valid, both.inputs[0])
        link(same.outputs['Result'], both.inputs[1])
        valid = both.outputs[0]
    move = node('GeometryNodeSetPosition', 485, 320)
    link(base, move.inputs['Geometry'])
    link(valid, move.inputs['Selection'])
    link(ray.outputs['Hit Position'], move.inputs['Position'])
    output = node('NodeGroupOutput', 690, 320)
    link(move.outputs['Geometry'], output.inputs['Geometry'])


def _signature(obj):
    if (not _mesh(obj) or obj.data.users != 1 or not obj.hide_render or len(obj.modifiers) != 1 or
            len(obj.users_scene) != 1):
        return None
    mod = obj.modifiers[0]
    if mod.type != 'NODES' or not mod.node_group or not mod.show_viewport or mod.show_render:
        return None
    tree = mod.node_group
    if tree.users != 1 or tree.animation_data or tree.library or tree.override_library:
        return None
    nodes = []
    for n in tree.nodes:
        settings = tuple(getattr(n, key, None) for key in (
            'operation', 'component', 'data_type', 'domain', 'clamp', 'transform_space'))
        defaults = []
        for s in n.inputs:
            if s.is_linked or not s.enabled or s.type not in {'VECTOR', 'OBJECT', 'INT', 'BOOLEAN', 'VALUE'}:
                continue
            value = s.default_value
            if s.type == 'VECTOR':
                value = tuple(value)
            elif s.type == 'OBJECT':
                value = value.session_uid if value else None
            defaults.append((s.identifier, value))
        nodes.append((n.name, n.bl_idname, n.mute, settings, tuple(defaults)))
    links = tuple((link.from_node.name, link.from_socket.identifier,
                   link.to_node.name, link.to_socket.identifier, link.is_muted, link.is_valid)
                  for link in tree.links)
    return (obj.data.session_uid, mod.persistent_uid, mod.name, tree.session_uid, tuple(nodes), links)


def _preview(context):
    objects = _selection(context, 1)
    if objects:
        obj = objects[0]
        issued = _issued.get(obj.session_uid)
        if issued and _signature(obj) == issued:
            return obj
    return None


def _request(context, action):
    if action == 'CREATE':
        objects = _inputs(context)
    else:
        obj = _preview(context)
        objects = (obj,) if obj else ()
    if not objects:
        return (), None
    return objects, (context.scene.session_uid, context.view_layer.as_pointer(),
                     context.collection.session_uid if context.collection else None,
                     tuple((o.session_uid, o.data.session_uid, o.name, tuple(map(tuple, o.matrix_world)),
                            len(o.data.vertices), len(o.data.edges), len(o.data.polygons)) for o in objects))


def _create(context, objects):
    from bl_ui.space_axismeld_layout import _t
    outer, inner, target = objects
    mesh = outer.data
    if (any(sorted(a.vertices) != sorted(b.vertices) for a, b in zip(mesh.edges, inner.data.edges)) or
            any(tuple(a.vertices) != tuple(b.vertices)
                for a, b in zip(mesh.polygons, inner.data.polygons))):
        raise ValueError(_t(context, 'Duplicate the wrapper for matching vertex, edge and face order',
                            '请复制外壳作为内件，保持点、边、面次序一致'))
    layer = context.view_layer
    data = obj = tree = None
    try:
        data = bpy.data.meshes.new('Inner Projection')
        data.from_pydata([tuple(v.co) for v in mesh.vertices],
                         [tuple(e.vertices) for e in mesh.edges],
                         [tuple(f.vertices) for f in mesh.polygons])
        data.update()
        obj = bpy.data.objects.new('Inner Projection', data)
        obj.matrix_world = outer.matrix_world.copy()
        obj.hide_render = True
        obj.display_type = 'WIRE'
        tree = bpy.data.node_groups.new('Indexed Inner Projection', 'GeometryNodeTree')
        _graph(tree, target, inner, len(mesh.vertices))
        mod = obj.modifiers.new('Inner Projection', 'NODES')
        mod.show_render = False
        mod.node_group = tree
        context.collection.objects.link(obj)
        layer.update()
        result = obj.evaluated_get(context.evaluated_depsgraph_get()).data
        if (len(result.vertices) != len(mesh.vertices) or
                not obj.visible_get(view_layer=layer, viewport=context.space_data) or
                obj not in context.selectable_objects):
            raise ValueError(_t(context, 'Cannot display the independent mesh', '无法显示独立网格'))
        relative = obj.matrix_world.inverted() @ inner.matrix_world
        for v, end, hit in zip(data.vertices, inner.data.vertices, result.vertices):
            direction = relative @ end.co - v.co
            delta = hit.co - v.co
            length = direction.length
            along = delta.dot(direction.normalized())
            if (not isfinite(length) or not 1e-6 * length < along < length or
                    not delta.cross(direction.normalized()).length <= length * 1e-4):
                raise ValueError(_t(context, 'Every wrapper-to-inner segment must hit the target in between',
                                    '每条外壳至内件的连线均须在两端之间命中目标'))
        if any(not isfinite(f.area) or f.area <= 0 for f in result.polygons):
            raise ValueError(_t(context, 'Projection produced collapsed faces', '投射结果存在退化面'))
        signature = _signature(obj)
        if not signature:
            raise ValueError(_t(context, 'Cannot identify the new modifier', '无法确认新修改器身份'))
        obj.select_set(True, view_layer=layer)
        for previous in (outer, inner):
            previous.select_set(False, view_layer=layer)
        layer.objects.active = obj
        if len(_issued) >= 256:
            _issued.pop(next(iter(_issued)))
        _issued[obj.session_uid] = signature
    except Exception:
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
        if data is not None and not data.users:
            bpy.data.meshes.remove(data)
        if tree is not None and not tree.users:
            bpy.data.node_groups.remove(tree)
        for previous in (outer, inner):
            previous.select_set(True, view_layer=layer)
        layer.objects.active = outer
        raise


class OBJECT_OT_axismeld_inner_shrinkwrap(bpy.types.Operator):
    bl_idname = 'object.axismeld_inner_shrinkwrap'
    bl_label = 'Inner Projection'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=(('CREATE', 'New Copy', ''), ('DISABLE', 'Disable', '')),
                         options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, _event):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        self._token = runtime.source_token(context)
        objects, self._stamp = _request(context, self.action)
        if not objects or not self._token:
            return {'CANCELLED'}
        self._names = tuple(o.name for o in objects)
        title = (_t(context, 'Project a Copy Toward Inner Object', '朝向内件投射副本')
                 if self.action == 'CREATE' else _t(context, 'Disable Inner Projection', '停用内件投射'))
        return context.window_manager.invoke_props_dialog(self, title=title, width=450, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        if self.action == 'CREATE':
            for name, en, zh in zip(self._names, ('Wrapper', 'Inner', 'Target'), ('外壳', '内件', '目标')):
                layout.label(text=_t(context, en, zh) + ' · ' + name, translate=False)
            notes = (('Independent base mesh in place. Wire only, render off.', '原位独立基础网格副本，线框显示，不渲染。'),
                     ('Live target and inner object. Zero offset.', '动态引用目标和内件，零偏移。'),
                     ('Keep point order. Later misses retain base positions.', '请保持点序，后续漏投的点保留基础位置。'))
        else:
            layout.label(text=self._names[0], translate=False)
            notes = (('Return to base shape. Keep the nodes and links.', '恢复基础形状，保留节点和连接。'),
                     ('Re-enable in the modifier panel.', '可在修改器面板重新启用。'))
        for note in notes:
            layout.label(text=_t(context, *note), translate=False)

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            try:
                objects, stamp = _request(bpy.context, self.action)
                if not objects or stamp != getattr(self, '_stamp', None):
                    raise ValueError(_t(bpy.context, 'Inputs changed. Reopen the command', '输入已变化，请重开命令'))
                if self.action == 'CREATE':
                    _create(bpy.context, objects)
                else:
                    objects[0].modifiers[0].show_viewport = False
                return {'FINISHED'}
            except (RuntimeError, TypeError, ValueError, ArithmeticError, KeyError, ReferenceError,
                    AttributeError, MemoryError) as error:
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}


COMMAND_POLLS = {
    'deform.shrinkwrap_inner': lambda context: bool(_inputs(context)),
    'deform.shrinkwrap_inner_clear': lambda context: bool(_preview(context)),
}
classes = (OBJECT_OT_axismeld_inner_shrinkwrap,)
