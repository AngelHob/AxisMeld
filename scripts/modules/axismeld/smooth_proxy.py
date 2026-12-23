# SPDX-License-Identifier: GPL-2.0-or-later
"""Explicit independent, non-rendering smooth wire previews."""

from secrets import token_hex

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, IntProperty

from . import smooth_display
from .modeling_mesh import PROXY_DISPLAY
from .translations import iface


_pairs = {}
_mirrors = {}
_UNMIRROR_MODES = {'UNMIRROR', 'UNMIRROR_OPTIONS'}
_MIRROR_MODES = {'MIRROR'} | _UNMIRROR_MODES


@persistent
def _clear(_unused):
    _pairs.clear()
    _mirrors.clear()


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


def _mirror_key(mod):
    if (mod.type != 'MIRROR' or mod.show_render or mod.mirror_object or mod.use_clip or
            mod.use_mirror_merge or sum(mod.use_axis) != 1 or any(mod.use_bisect_axis)):
        return None
    # persistent_uid is derived before renaming. Never claim a modifier by UID alone.
    return (mod.name, mod.persistent_uid, mod.as_pointer(), tuple(mod.use_axis),
            tuple(mod.use_bisect_flip_axis), mod.merge_threshold, mod.bisect_threshold,
            mod.use_mirror_vertex_groups, mod.show_in_editmode, mod.show_on_cage,
            mod.use_mirror_u, mod.use_mirror_v, mod.use_mirror_udim,
            mod.mirror_offset_u, mod.mirror_offset_v, mod.offset_u, mod.offset_v)


def _signature(context, source, preview):
    if (not _source(source) or not preview or preview.type != 'MESH' or not _local(preview)
            or not _local(preview.data) or preview.data.users != 1 or len(preview.data.vertices)
            or preview.parent != source or preview.parent_type != 'OBJECT'
            or not preview.matrix_basis.is_identity or not preview.matrix_parent_inverse.is_identity
            or preview.constraints or preview.animation_data or preview.data.animation_data
            or preview.hide_select or preview.hide_viewport or not preview.hide_render
            or preview.display_type != 'WIRE' or not preview.show_in_front or len(preview.modifiers) not in {2, 3}):
        return None
    if len(preview.modifiers) == 3:
        key = _mirror_key(preview.modifiers[2])
        if not key or key != _mirrors.get(preview.session_uid):
            return None
    nodes, sub = preview.modifiers[0], preview.modifiers[1]
    if (nodes.type != 'NODES' or sub.type != 'SUBSURF' or not nodes.show_viewport or nodes.show_render
            or not sub.show_viewport or sub.show_render or sub.levels not in {1, 2, 3} or not nodes.node_group):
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
    if current not in (source, preview) or not source or not preview:
        return None
    signature = _signature(context, source, preview)
    if signature != record:
        from .subdiv_visibility import hidden_wire
        if not hidden_wire(context, record, signature):
            return None
    return source, preview


def _fits_preview(context, mesh, levels, mirrored):
    render = context.scene.render
    if render.use_simplify and render.simplify_subdivision < levels:
        return False
    if not smooth_display._fits(mesh, levels):
        return False
    return (not mirrored or (len(mesh.loops) <= smooth_display._limit(levels) // 2 and
                             len(mesh.vertices) <= 125_000 and len(mesh.edges) <= 150_000))


def _allowed(context, mode):
    obj = _selected(context)
    if not obj:
        return False
    if mode in {'CREATE', 'CREATE_OPTIONS'}:
        # Offer the dialog if at least the lowest level is available.
        levels = 2 if mode == 'CREATE' else 1
        return (_source(obj) and _pair(context, obj) is None and
                _fits_preview(context, obj.data, levels, False))
    pair = _pair(context, obj)
    if pair and mode not in _UNMIRROR_MODES:
        source, preview = pair
        mirrored = mode == 'MIRROR' or (len(preview.modifiers) == 3 and preview.modifiers[2].show_viewport)
        if not _fits_preview(context, source.data, preview.modifiers[1].levels, mirrored):
            return False
    if pair and mode in _MIRROR_MODES:
        source, preview = pair
        if not preview.visible_get(view_layer=context.view_layer, viewport=context.space_data):
            return False
        mirror = preview.modifiers[2] if len(preview.modifiers) == 3 else None
        if mode in _UNMIRROR_MODES:
            return bool(mirror and mirror.show_viewport)
        return not (mirror and mirror.show_viewport)
    return bool(pair and (mode == 'TOGGLE' or any(o.hide_get(view_layer=context.view_layer) for o in pair)))


def _remember(context, source, preview):
    signature = _signature(context, source, preview)
    if not signature:
        raise ValueError('Cannot confirm the smooth preview connection')
    _pairs[source.session_uid] = _pairs[preview.session_uid] = signature


def _create(context, source, collection, *, levels=2, mirror_axis=None):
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
        sub.levels = levels
        sub.show_only_control_edges = False
        if mirror_axis:
            _mirror(preview, 'Preview Mirror ' + token_hex(8), mirror_axis, True)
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
            _mirrors.pop(preview.session_uid, None)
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
        if mode == 'ORIGINAL' and current == source:
            # Only the preview needs hiding. Keep the already active original selected.
            preview.hide_set(True, view_layer=layer)
            layer.update()
            if not preview.hide_get(view_layer=layer) or not source.visible_get(
                    view_layer=layer, viewport=context.space_data):
                raise ValueError('Cannot switch the preview in this view layer')
        elif mode in {'TOGGLE', 'ORIGINAL'}:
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


def _create_target(context, obj):
    mesh = obj.data
    return (context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
            context.area.as_pointer(), context.space_data.as_pointer(), context.scene.session_uid,
            context.view_layer.as_pointer(), obj.session_uid, obj.name, mesh.session_uid,
            len(mesh.vertices), len(mesh.edges), len(mesh.loops), len(mesh.polygons),
            tuple(collection.session_uid for collection in obj.users_collection))


def _mirror_target(context, mode, pair):
    source, preview = pair
    mirror = preview.modifiers[2] if len(preview.modifiers) == 3 else None
    return (mode, context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.space_data.as_pointer(), context.active_object.session_uid,
            _signature(context, source, preview), tuple(c.session_uid for c in source.users_collection),
            (_mirror_key(mirror), mirror.show_viewport) if mirror else None)


def _unmirror_target(context, pair):
    return (_mirror_target(context, 'UNMIRROR_OPTIONS', pair), context.workspace.session_uid,
            tuple(obj.select_get(view_layer=context.view_layer) for obj in pair))


def _unmirror_options(context, source, preview, display):
    layer = context.view_layer
    current = layer.objects.active
    other = preview if current == source else source
    if display != 'KEEP' and other.select_get(view_layer=layer):
        raise ValueError('Preview or mirror changed. Reopen the menu.')
    mirror = preview.modifiers[2]
    original = _signature(context, source, preview)
    try:
        mirror.show_viewport = False
        if mirror.show_viewport:
            raise ValueError('Cannot confirm the preview mirror')
        if display != 'KEEP':
            # _display rolls back layer changes on failure and remembers the pair last.
            _display(context, source, preview, display)
    except Exception:
        mirror.show_viewport = True
        if (not mirror.show_viewport or _signature(context, source, preview) != original
                or layer.objects.active != current or not current.select_get(view_layer=layer)
                or (display != 'KEEP' and other.select_get(view_layer=layer))):
            raise ValueError('Preview cleanup incomplete. Undo this operation.')
        raise


def _mirror(preview, name, axis, enabled):
    stack = preview.modifiers
    if len(stack) == 3:
        # The confirmed, matching third modifier is the only one we may toggle.
        stack[2].show_viewport = enabled
        return
    if not enabled or len(stack) != 2:
        raise ValueError('Preview modifier stack changed')
    previous = stack.active
    mirror = stack.new(name, 'MIRROR')
    try:
        mirror.show_render = False
        mirror.use_mirror_merge = False
        mirror.use_clip = False
        mirror.use_bisect_axis = (False, False, False)
        mirror.use_axis = tuple(axis == item for item in 'XYZ')
        mirror.show_viewport = True
        if previous is not None:
            stack.active = previous
        key = _mirror_key(mirror)
        if not key or mirror.name != name or len(stack) != 3 or stack[2] != mirror:
            raise ValueError('Cannot confirm the preview mirror')
        _mirrors[preview.session_uid] = key
    except Exception:
        stack.remove(mirror)
        if previous is not None:
            stack.active = previous
        raise


class OBJECT_OT_axismeld_smooth_proxy(bpy.types.Operator):
    bl_idname = 'object.axismeld_smooth_proxy'
    bl_label = 'Independent Smooth Preview'
    bl_options = {'INTERNAL', 'UNDO'}

    mode: EnumProperty(items=(('CREATE', 'Create', ''), ('TOGGLE', 'Switch', ''), ('BOTH', 'Show Both', ''),
                              ('MIRROR', 'Mirror Preview', ''), ('UNMIRROR', 'Turn Off Mirror Preview', ''),
                              ('CREATE_OPTIONS', 'Create with Options', ''),
                              ('UNMIRROR_OPTIONS', 'Turn Off Mirror Preview with Options', '')),
                       options={'SKIP_SAVE'})
    after_unmirror: EnumProperty(
        name='After Turning Off Mirror',
        items=(('KEEP', 'Keep Current Display', ''),
               ('ORIGINAL', 'Show Original Only', 'Hide the wire preview and select the original'),
               ('BOTH', 'Show Both', 'Show the original and wire preview without changing selection')),
        default='KEEP', options={'SKIP_SAVE'})
    axis: EnumProperty(items=(('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', '')),
                       default='X', options={'SKIP_SAVE'})
    levels: IntProperty(name='Viewport Subdivisions', min=1, max=3, default=2, options={'SKIP_SAVE'})
    mirror_preview: BoolProperty(name='Mirror Wire Preview', default=False, options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        if _clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(_clear)

    @classmethod
    def unregister(cls):
        _clear(None)
        if _clear in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.remove(_clear)

    def invoke(self, context, event):
        if self.mode == 'CREATE_OPTIONS':
            if not _allowed(context, self.mode):
                return {'CANCELLED'}
            obj = context.active_object
            self._target = _create_target(context, obj)
            self._preview = obj.name
            if not _fits_preview(context, obj.data, self.levels, False):
                self.levels = 1
            return context.window_manager.invoke_props_dialog(
                self, width=420, title=iface('Smooth Wire Preview Options'),
                confirm_text=iface('Create Preview'), translate=False)
        if self.mode not in _MIRROR_MODES:
            return self.execute(context)
        if not _allowed(context, self.mode):
            return {'CANCELLED'}
        pair = _pair(context, context.active_object)
        if self.mode == 'UNMIRROR_OPTIONS':
            self._target = _unmirror_target(context, pair)
            self._original = pair[0].name
        else:
            self._target = _mirror_target(context, self.mode, pair)
        self._preview = pair[1].name
        self._new = len(pair[1].modifiers) == 2
        if self._new:
            self._name = 'Preview Mirror ' + token_hex(8)
        else:
            mirror = pair[1].modifiers[2]
            self._name = mirror.name
            self.axis = 'XYZ'[tuple(mirror.use_axis).index(True)]
        title = 'Turn Off Proxy Mirror Preview' if self.mode in _UNMIRROR_MODES else 'Mirror Smooth Wire Preview'
        if self.mode == 'UNMIRROR_OPTIONS':
            title = 'Turn Off Proxy Mirror Preview Options'
        return context.window_manager.invoke_props_dialog(self, width=410, title=iface(title), translate=False)

    def draw(self, context):
        if not getattr(self, '_target', None):
            return
        layout = self.layout
        layout.label(text=self._preview, icon='OBJECT_DATA', translate=False)
        if self.mode == 'CREATE_OPTIONS':
            layout.prop(self, 'levels')
            layout.prop(self, 'mirror_preview')
            if self.mirror_preview:
                layout.row(align=True).prop(self, 'axis', text=iface('Local Axis'), expand=True, translate=False)
                layout.label(text=iface('Add one Mirror modifier without merging or clipping'), translate=False)
            layout.label(text=iface('Independent wire preview · Render unchanged'), translate=False)
            obj = _selected(context)
            if obj and not _fits_preview(context, obj.data, self.levels, self.mirror_preview):
                layout.label(text=iface('Mesh size or scene simplification limits this preview.'),
                             icon='ERROR', translate=False)
            return
        layout.label(text=self._name, icon='MOD_MIRROR', translate=False)
        row = layout.row(align=True)
        row.enabled = self._new
        row.prop(self, 'axis', text=iface('Local Axis'), expand=True, translate=False)
        layout.label(text=iface('Local origin plane · All viewports · Render unchanged'), translate=False)
        if self._new:
            layout.label(text=iface('Add one Mirror modifier without merging or clipping'), translate=False)
        elif self.mode in _UNMIRROR_MODES:
            layout.label(text=iface('Disable viewport display and keep the modifier'), translate=False)
            if self.mode == 'UNMIRROR_OPTIONS':
                layout.separator()
                layout.label(text=iface('Original') + ': ' + self._original, icon='OBJECT_DATA', translate=False)
                layout.prop(self, 'after_unmirror', text=iface('Current View Layer'), translate=False)
                if self.after_unmirror == 'ORIGINAL':
                    layout.label(text=iface('Hide the wire preview and select the original'), translate=False)
        else:
            layout.label(text=iface('Enable viewport display of this modifier'), translate=False)

    def execute(self, context):
        if not _allowed(context, self.mode):
            return {'CANCELLED'}
        obj = context.active_object
        creating = self.mode in {'CREATE', 'CREATE_OPTIONS'}
        pair = (obj,) if creating else _pair(context, obj)
        if not pair:
            return {'CANCELLED'}
        levels, mirror_axis = 2, None
        if self.mode == 'CREATE_OPTIONS':
            if getattr(self, '_target', None) != _create_target(context, obj):
                self.report({'WARNING'}, iface('Preview source changed. Reopen the menu.'))
                return {'CANCELLED'}
            if not _fits_preview(context, obj.data, self.levels, self.mirror_preview):
                self.report({'WARNING'}, iface('Mesh size or scene simplification limits this preview.'))
                return {'CANCELLED'}
            levels = self.levels
            mirror_axis = self.axis if self.mirror_preview else None
        elif self.mode in _MIRROR_MODES:
            expected = (_unmirror_target(context, pair) if self.mode == 'UNMIRROR_OPTIONS'
                        else _mirror_target(context, self.mode, pair))
            if getattr(self, '_target', None) != expected:
                self.report({'WARNING'}, iface('Preview or mirror changed. Reopen the menu.'))
                return {'CANCELLED'}
        elif getattr(self, '_target', None):
            return {'CANCELLED'}
        collections = pair[0].users_collection
        if (len(collections) != 1 or not _local(collections[0]) or collections[0].hide_select
                or any(o.users_collection != collections or o.users_scene != (context.scene,) for o in pair)
                or tuple(pair[0].children) != pair[1:] or (len(pair) == 2 and pair[1].children)):
            self.report({'WARNING'}, 'Use one local collection and no unrelated child objects')
            return {'CANCELLED'}
        try:
            if creating:
                preview = _create(context, obj, collections[0], levels=levels, mirror_axis=mirror_axis)
                self.report({'INFO'}, iface('Non-rendering wire preview') + ': ' + preview.name)
            elif self.mode == 'UNMIRROR_OPTIONS':
                _unmirror_options(context, *pair, self.after_unmirror)
            elif self.mode in _MIRROR_MODES:
                _mirror(pair[1], self._name, self.axis, self.mode == 'MIRROR')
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
COMMAND_POLLS['mesh.smooth_proxy.options'] = lambda context: _allowed(context, 'CREATE_OPTIONS')
COMMAND_POLLS['mesh.unmirror_smooth_proxy.options'] = lambda context: _allowed(context, 'UNMIRROR_OPTIONS')
