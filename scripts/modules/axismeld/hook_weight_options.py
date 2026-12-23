# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded native Hook and active vertex group mirror dialogs."""
from array import array
from functools import partial
from math import isfinite

import bmesh
import bpy
from bpy.props import EnumProperty, FloatProperty, StringProperty

from .hook_weight_entries import HOOK, MIRROR, OPTIONS


_LIMIT = 250_000
_ERRORS = (AttributeError, IndexError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def _t(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _local(item):
    return item and item.is_editable and not item.library and not item.override_library


def _available(command, context):
    obj = context.active_object
    view = context.space_data
    if (not obj or obj != context.object or obj.type not in {'MESH', 'CURVE', 'SURFACE'} or
            getattr(view, 'type', None) != 'VIEW_3D' or view.local_view or
            context.screen.is_animation_playing or not _local(context.scene) or
            not _local(obj) or not _local(obj.data) or obj.data.users != 1 or obj.data.shape_keys or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return False
    if context.mode != 'OBJECT' and (
            context.edit_object != obj or tuple(context.objects_in_mode) != (obj,)):
        return False
    if command == HOOK:
        layer = context.view_layer.active_layer_collection
        return bool(context.mode in {'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE'} and
                    layer.is_visible and _local(layer.collection) and not layer.collection.hide_select and
                    view.show_object_viewport_empty and bpy.ops.object.hook_add_newob.poll() and
                    (obj.type != 'MESH' or obj.data.total_vert_sel))
    if command != MIRROR or obj.type != 'MESH' or context.mode not in {'OBJECT', 'EDIT_MESH'}:
        return False
    group = obj.vertex_groups.active
    if not group or group.lock_weight or not bpy.ops.object.vertex_group_mirror.poll():
        return False
    if context.mode == 'OBJECT':
        return (tuple(context.selected_objects) == (obj,) and
                not obj.data.use_paint_mask and not obj.data.use_paint_mask_vertex)
    bm = bmesh.from_edit_mesh(obj.data)
    return (0 < len(bm.verts) == obj.data.total_vert_sel and
            bm.verts.layers.int.get('__mirror_index') is None)


def _point_data(obj, mirror):
    """Copy scalar data only. Native Hook recreates the edit buffers."""
    coords = array('f')
    flags = bytearray()
    weights = array('f')
    edges = array('I')
    structure = []

    def add(co, selected, hidden):
        if len(flags) >= _LIMIT or (hidden and (selected or mirror)):
            raise ValueError
        flags.append(2 if hidden else int(selected))
        coords.extend(co)

    if obj.type == 'MESH':
        edit = obj.mode == 'EDIT'
        data = bmesh.from_edit_mesh(obj.data) if edit else obj.data
        verts = data.verts if edit else data.vertices
        if not 0 < len(verts) <= _LIMIT:
            raise ValueError
        if mirror:
            index = obj.vertex_groups.active.index
            if edit:
                layer = verts.layers.deform.active
                if layer is None:
                    raise ValueError
        for v in verts:
            add(v.co, v.select, v.hide)
            if mirror:
                value = (v[layer].get(index, -1.0) if edit else
                         next((g.weight for g in v.groups if g.group == index), -1.0))
                weights.append(value)
        if mirror:
            if len(data.edges) > 4 * _LIMIT or max(weights) <= 0:
                raise ValueError
            if edit:
                ordinal = {v: i for i, v in enumerate(verts)}
                for edge in data.edges:
                    edges.extend(ordinal[v] for v in edge.verts)
            else:
                for edge in data.edges:
                    edges.extend(edge.vertices)
    else:
        for spline in obj.data.splines:
            structure.append((spline.type, spline.point_count_u, spline.point_count_v))
            for p in spline.bezier_points:
                if not (p.select_left_handle == p.select_control_point == p.select_right_handle):
                    raise ValueError
                for co in (p.handle_left, p.co, p.handle_right):
                    add(co, p.select_control_point, spline.hide or p.hide)
            for p in spline.points:
                add(p.co, p.select, spline.hide or p.hide)
    if not mirror and 1 not in flags:
        raise ValueError
    if not all(map(isfinite, coords)) or not all(map(isfinite, weights)):
        raise ValueError
    return flags, coords, structure, weights, edges


def _snapshot(context, command):
    if not _available(command, context):
        raise ValueError
    obj = context.active_object
    layer = context.view_layer
    if len(obj.users_scene) != 1:
        raise ValueError
    if command == MIRROR:
        group = obj.vertex_groups.active
        target = (group.name, group.index, group.as_pointer())
    else:
        if not abs(obj.matrix_world.to_3x3().determinant()) > 1e-12:
            raise ValueError
        target = (layer.active_layer_collection.as_pointer(), layer.active_layer_collection.collection.session_uid,
                  tuple((m.as_pointer(), m.persistent_uid) for m in obj.modifiers))
    return (context.window.as_pointer(), context.screen.session_uid, context.workspace.session_uid,
            context.area.as_pointer(), context.space_data.as_pointer(), context.scene.session_uid,
            layer.as_pointer(), context.mode, obj.session_uid, obj.data.session_uid, obj.name,
            tuple(x.session_uid for x in context.selected_objects), obj.matrix_world.copy(),
            command, target, _point_data(obj, command == MIRROR))


def _hook(context, offset, flags):
    obj = context.edit_object
    collection = context.view_layer.active_layer_collection.collection
    old = {m.as_pointer() for m in obj.modifiers}
    existing = {item.session_uid for item in bpy.data.objects}
    # object_hook.cc rejects missing membership before allocating the new pair.
    if bpy.ops.object.hook_add_newob('EXEC_DEFAULT', False) != {'FINISHED'}:
        return {'CANCELLED'}
    hooks = [m for m in obj.modifiers if m.as_pointer() not in old and m.type == 'HOOK']
    if len(hooks) != 1:
        raise RuntimeError
    hook = hooks[0]
    target = hook.object
    if (not target or target.type != 'EMPTY' or target.session_uid in existing or
            tuple(target.users_collection) != (collection,)):
        raise RuntimeError
    try:
        if (hook.vertex_group or tuple(hook.vertex_indices) != tuple(i for i, f in enumerate(flags) if f == 1)
                or not target.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            raise ValueError
        target.location.z += offset
    except _ERRORS:
        obj.modifiers.remove(hook)
        if target.users == 1 and tuple(target.users_collection) == (collection,):
            bpy.data.objects.remove(target, do_unlink=True)
        raise
    return {'FINISHED'}


class OBJECT_OT_axismeld_hook_weight_options(bpy.types.Operator):
    bl_idname = 'object.axismeld_hook_weight_options'
    bl_label = 'Deform Options'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    offset: FloatProperty(name='Controller Z Offset', subtype='DISTANCE', default=0.25,
                          min=-100.0, max=100.0, options={'SKIP_SAVE'})
    method: EnumProperty(items=(('POSITION', 'Local X', ''), ('TOPOLOGY', 'Topology', '')),
                         options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._source = _snapshot(context, self.command)
        except _ERRORS:
            self.report({'WARNING'}, _t(context, 'Select visible points or a mesh with an unlocked weighted group.',
                                       '请选择可见控制点，或具有未锁定且非零权重组的网格。'))
            return {'CANCELLED'}
        title = (_t(context, 'Hook Selected Points', '钩挂所选控制点') if self.command == HOOK else
                 _t(context, 'Mirror Active Group Weights', '镜像活动顶点组权重'))
        return context.window_manager.invoke_props_dialog(self, title=title, width=410, translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._source[10], translate=False)
        if self.command == HOOK:
            layout.prop(self, 'offset', text=_t(context, 'World Z Offset', '世界 Z 偏移'), translate=False)
            layout.label(text=_t(context, 'Moving the new Empty also moves the bound points.',
                                 '新空物体偏移时，绑定点也会随之移动。'), translate=False)
        else:
            layout.label(text=self._source[-2][0], icon='GROUP_VERTEX', translate=False)
            row = layout.row(align=True)
            row.prop_enum(self, 'method', 'POSITION', text=_t(context, 'Local X', '局部 X'))
            row.prop_enum(self, 'method', 'TOPOLOGY', text=_t(context, 'Topology', '拓扑'))
            layout.label(text=_t(context, 'Swap paired weights. Unmatched vertices are skipped.',
                                 '交换成对权重，跳过未配对的顶点。'), translate=False)
            layout.label(text=_t(context, 'All users of this vertex group see the change.',
                                 '所有使用此顶点组的变形器都会受影响。'), translate=False)

    def execute(self, context):
        try:
            if getattr(self, '_source', None) != _snapshot(context, self.command):
                raise ValueError
            if self.command == HOOK:
                return _hook(context, self.offset, self._source[-1][0])
            return bpy.ops.object.vertex_group_mirror(
                'EXEC_DEFAULT', False, mirror_weights=True, flip_group_names=False,
                all_groups=False, use_topology=self.method == 'TOPOLOGY')
        except _ERRORS:
            self.report({'WARNING'}, _t(context, 'Check the selection, controller visibility and active group.',
                                       '请检查选择、控制器可见性及活动顶点组。'))
            return {'CANCELLED'}


COMMAND_POLLS = {key: partial(_available, key) for key in OPTIONS}
classes = (OBJECT_OT_axismeld_hook_weight_options,)
