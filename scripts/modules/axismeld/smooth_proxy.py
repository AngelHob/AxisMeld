# SPDX-License-Identifier: GPL-2.0-or-later
"""Explicit independent, non-rendering smooth wire previews."""

from secrets import token_hex

import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty

from . import smooth_display
from .modeling_mesh import PROXY_DISPLAY
from .translations import iface


_pairs = {}


@persistent
def _clear(_unused):
    _pairs.clear()


def _local(item):
    return item and item.is_editable and not item.library and not item.override_library


def _source(obj):
    return (obj and obj.type == 'MESH' and _local(obj) and _local(obj.data) and obj.data.users == 1
            and not obj.parent and not obj.constraints and not obj.modifiers and not obj.animation_data
            and not obj.data.animation_data and not obj.data.shape_keys and not obj.rigid_body
            and not obj.rigid_body_constraint and obj.instance_type == 'NONE'
            and not obj.hide_select and not obj.hide_viewport and smooth_display._fits(obj.data))


def _selected(context):
    obj = context.active_object
    view = context.space_data
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view
            or view.use_local_collections or not view.show_object_select_mesh or not _local(context.scene)
            or not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.hide_select
            or context.view_layer.objects.active != obj or tuple(context.selected_objects) != (obj,)
            or not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return None
    return obj


def _signature(context, source, preview):
    if (not _source(source) or not preview or preview.type != 'MESH' or not _local(preview)
            or not _local(preview.data) or preview.data.users != 1 or len(preview.data.vertices)
            or preview.parent != source or preview.parent_type != 'OBJECT'
            or not preview.matrix_basis.is_identity or not preview.matrix_parent_inverse.is_identity
            or preview.constraints or preview.animation_data or preview.data.animation_data
            or preview.hide_select or preview.hide_viewport or not preview.hide_render
            or preview.display_type != 'WIRE' or not preview.show_in_front or len(preview.modifiers) != 2):
        return None
    nodes, sub = preview.modifiers
    if (nodes.type != 'NODES' or sub.type != 'SUBSURF' or not nodes.show_viewport or nodes.show_render
            or not sub.show_viewport or sub.show_render or sub.levels != 2 or not nodes.node_group):
        return None
    tree = nodes.node_group
    if (tree.animation_data or not _local(tree) or len(tree.nodes) != 2 or len(tree.links) != 1):
        return None
    link = tree.links[0]
    info, output = link.from_node, link.to_node
    if (info.bl_idname != 'GeometryNodeObjectInfo' or output.bl_idname != 'NodeGroupOutput'
            or link.is_muted or not link.is_valid or info.mute or output.mute
            or link.from_socket != info.outputs['Geometry'] or link.to_socket != output.inputs[0]
            or not output.is_active_output or info.transform_space != 'RELATIVE'
            or info.inputs['Object'].default_value != source or info.inputs['As Instance'].default_value):
        return None
    layer = context.view_layer
    return (source.name, preview.name, source.session_uid, preview.session_uid, source.data.session_uid,
            preview.data.session_uid, context.scene.session_uid, layer.as_pointer(), tree.session_uid,
            nodes.name, nodes.persistent_uid, smooth_display._signature(preview, sub),
            source.hide_get(view_layer=layer), preview.hide_get(view_layer=layer))


def _pair(context, current):
    record = _pairs.get(current.session_uid)
    if not record or (context.scene.session_uid, context.view_layer.as_pointer()) != record[6:8]:
        return None
    source, preview = (context.view_layer.objects.get(name) for name in record[:2])
    if current not in (source, preview) or _signature(context, source, preview) != record:
        return None
    return source, preview


def _allowed(context, mode):
    obj = _selected(context)
    if not obj:
        return False
    render = context.scene.render
    if render.use_simplify and render.simplify_subdivision < 2:
        return False
    if mode == 'CREATE':
        return _source(obj) and _pair(context, obj) is None
    pair = _pair(context, obj)
    return bool(pair and (mode == 'TOGGLE' or any(o.hide_get(view_layer=context.view_layer) for o in pair)))


def _remember(context, source, preview):
    signature = _signature(context, source, preview)
    if not signature:
        raise ValueError('Cannot confirm the smooth preview connection')
    _pairs[source.session_uid] = _pairs[preview.session_uid] = signature


def _create(context, source, collection):
    mesh = preview = tree = None
    try:
        mesh = bpy.data.meshes.new('Smooth Preview ' + source.name)
        preview = bpy.data.objects.new(mesh.name, mesh)
        preview.hide_render = True
        preview.display_type = 'WIRE'
        preview.show_in_front = True
        preview.parent = source
        tree = bpy.data.node_groups.new('Smooth Preview ' + token_hex(6), 'GeometryNodeTree')
        tree.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
        info = tree.nodes.new('GeometryNodeObjectInfo')
        info.transform_space = 'RELATIVE'
        info.inputs['Object'].default_value = source
        info.inputs['As Instance'].default_value = False
        output = tree.nodes.new('NodeGroupOutput')
        output.location.x = 280
        tree.links.new(info.outputs['Geometry'], output.inputs[0])
        nodes = preview.modifiers.new(tree.name, 'NODES')
        nodes.show_render = False
        nodes.node_group = tree
        sub = preview.modifiers.new('Smooth Preview', 'SUBSURF')
        sub.show_render = False
        sub.levels = 2
        sub.show_only_control_edges = False
        collection.objects.link(preview)
        context.view_layer.update()
        evaluated = preview.evaluated_get(context.evaluated_depsgraph_get())
        if (not preview.visible_get(view_layer=context.view_layer, viewport=context.space_data)
                or len(evaluated.data.polygons) <= len(source.data.polygons)):
            raise ValueError('No visible subdivided mesh was produced')
        _remember(context, source, preview)
        return preview
    except Exception:
        if preview is not None:
            bpy.data.objects.remove(preview, do_unlink=True)
        if mesh is not None and not mesh.users:
            bpy.data.meshes.remove(mesh)
        if tree is not None and not tree.users:
            bpy.data.node_groups.remove(tree)
        raise


def _display(context, source, preview, mode):
    layer = context.view_layer
    current = layer.objects.active
    other = preview if current == source else source
    was_hidden = other.hide_get(view_layer=layer)
    try:
        if was_hidden:
            other.hide_set(False, view_layer=layer)
            layer.update()
        if not other.visible_get(view_layer=layer, viewport=context.space_data):
            raise ValueError('The other object is unavailable in this view')
        if mode == 'TOGGLE':
            other.select_set(True, view_layer=layer)
            layer.objects.active = other
            if not other.select_get(view_layer=layer) or layer.objects.active != other:
                raise ValueError('Cannot select the other object')
            current.select_set(False, view_layer=layer)
            current.hide_set(True, view_layer=layer)
            layer.update()
            if not current.hide_get(view_layer=layer) or not other.visible_get(
                    view_layer=layer, viewport=context.space_data):
                raise ValueError('Cannot switch the preview in this view layer')
        _remember(context, source, preview)
    except Exception:
        current.hide_set(False, view_layer=layer)
        other.select_set(False, view_layer=layer)
        other.hide_set(was_hidden, view_layer=layer)
        layer.update()
        current.select_set(True, view_layer=layer)
        layer.objects.active = current
        raise


class AXISMELD_OT_smooth_proxy(bpy.types.Operator):
    bl_idname = 'axismeld.smooth_proxy'
    bl_label = 'Independent Smooth Preview'
    bl_options = {'INTERNAL', 'UNDO'}

    mode: EnumProperty(items=(('CREATE', 'Create', ''), ('TOGGLE', 'Switch', ''), ('BOTH', 'Show Both', '')),
                       options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        if _clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(_clear)

    @classmethod
    def unregister(cls):
        _clear(None)
        if _clear in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.remove(_clear)

    def execute(self, context):
        if not _allowed(context, self.mode):
            return {'CANCELLED'}
        obj = context.active_object
        pair = (obj,) if self.mode == 'CREATE' else _pair(context, obj)
        if not pair:
            return {'CANCELLED'}
        collections = pair[0].users_collection
        if (len(collections) != 1 or not _local(collections[0]) or collections[0].hide_select
                or any(o.users_collection != collections or o.users_scene != (context.scene,) for o in pair)
                or tuple(pair[0].children) != pair[1:] or (len(pair) == 2 and pair[1].children)):
            self.report({'WARNING'}, 'Use one local collection and no unrelated child objects')
            return {'CANCELLED'}
        try:
            if self.mode == 'CREATE':
                preview = _create(context, obj, collections[0])
                self.report({'INFO'}, iface('Non-rendering wire preview') + ': ' + preview.name)
            else:
                _display(context, *pair, self.mode)
        except Exception as error:
            # If unwinding itself failed, retain an undo step for any remaining native changes.
            if error.__context__ is not None:
                self.report({'WARNING'}, iface('Preview cleanup incomplete. Undo this operation.'))
                return {'FINISHED'}
            self.report({'WARNING'}, iface(str(error)))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {
    key: (lambda context, mode=spec[0]: _allowed(context, mode))
    for key, spec in PROXY_DISPLAY.items()
}
