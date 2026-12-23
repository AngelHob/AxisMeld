# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Copy original mesh coordinates into relative shape keys."""

from array import array
from hashlib import sha256
from math import isfinite

import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty

from .context_history import _identity, _text
from .shape_target_entries import COMMAND


_ERRORS = (AttributeError, ReferenceError, RuntimeError, ValueError, TypeError, OverflowError, MemoryError)
_PAGE = 6


def _allowed(context):
    obj = context.active_object
    if (context.mode != 'OBJECT' or getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            not obj or obj.type != 'MESH' or not obj.data.vertices or obj.data.users != 1 or
            not context.scene.is_editable or context.screen.is_animation_playing or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps):
        return False
    keys = obj.data.shape_keys
    if keys and (not keys.use_relative or not keys.reference_key or
                 len(keys.reference_key.points) != len(obj.data.vertices)):
        return False
    if any(item.library or item.override_library or not item.is_editable
           for item in (obj, obj.data, keys) if item is not None):
        return False
    objects = tuple(context.selected_objects)
    return (len(objects) > 1 and obj in objects and
            all(o.type == 'MESH' and o.mode == 'OBJECT' and not o.data.is_editmode and
                len(o.data.vertices) == len(obj.data.vertices) and
                len(o.data.edges) == len(obj.data.edges) and len(o.data.loops) == len(obj.data.loops) and
                len(o.data.polygons) == len(obj.data.polygons) and
                o.visible_get(view_layer=context.view_layer, viewport=context.space_data) for o in objects))


def _digest(collection, field, width, kind='i'):
    values = array(kind, [0]) * (len(collection) * width)
    if values:
        collection.foreach_get(field, values)
    return sha256(values).digest()


def _mesh_stamp(obj):
    mesh = obj.data
    return (_identity(obj), tuple(tuple(row) for row in obj.matrix_world),
            _digest(mesh.vertices, 'co', 3, 'f'), _digest(mesh.edges, 'vertices', 2),
            _digest(mesh.loops, 'vertex_index', 1), _digest(mesh.polygons, 'loop_start', 1))


def _plan(context):
    from .modeling_shapes_ops import _shape_targets, _targets
    if not _allowed(context) or not _shape_targets(context):
        return None
    obj = context.active_object
    targets = tuple(_targets(context, 'MESH'))
    keys = obj.data.shape_keys
    existing = None
    if keys:
        existing = (keys.session_uid, keys.reference_key.as_pointer(),
                    _digest(keys.reference_key.points, 'co', 3, 'f'),
                    tuple((k.as_pointer(), k.name, k.value, k.mute, k.lock_shape,
                           k.relative_key.as_pointer() if k.relative_key else 0) for k in keys.key_blocks))
    stamp = (context.scene.frame_current_final, _mesh_stamp(obj), obj.active_shape_key_index,
             existing, tuple(_mesh_stamp(o) for o in targets))
    return stamp, obj, targets


def append_targets(operator, context, obj, targets, influence, *, world=True):
    previous = obj.active_shape_key_index
    created = []
    try:
        inverse = obj.matrix_world.inverted() if world else None
        if not obj.data.shape_keys:
            created.append(obj.shape_key_add(name='Basis', from_mix=False))
        first = len(obj.data.shape_keys.key_blocks)
        for index, target in enumerate(targets):
            matrix = inverse @ target.matrix_world if world else None
            key = obj.shape_key_add(name=target.name, from_mix=False)
            created.append(key)
            if len(key.data) != len(target.data.vertices):
                raise ValueError(_text(context, 'Different vertex counts.', '顶点数量不一致。'))
            for point, vertex in zip(key.data, target.data.vertices):
                co = matrix @ vertex.co if world else vertex.co
                if not all(map(isfinite, co)):
                    raise ValueError(_text(context, 'Invalid target coordinates.', '目标坐标无效。'))
                point.co = co
            key.value = influence if index == 0 else 0.0
        obj.active_shape_key_index = first
    except _ERRORS as error:
        try:
            for key in reversed(created):
                obj.shape_key_remove(key)
            if obj.active_shape_key_index != previous:
                obj.active_shape_key_index = previous
        except _ERRORS:
            operator.report({'ERROR'}, _text(context, 'Restore failed. Undo this operation.',
                                             '恢复失败，请立即撤销本次操作。'))
            return {'FINISHED'}
        operator.report({'WARNING'}, str(error))
        return {'CANCELLED'}
    return {'FINISHED'}


class OBJECT_OT_axismeld_shape_target_options(bpy.types.Operator):
    bl_idname = 'object.axismeld_shape_target_options'
    bl_label = 'Selected Targets to Shape Keys Options'
    bl_options = {'INTERNAL', 'UNDO'}

    space: EnumProperty(items=(('WORLD', 'World', ''), ('LOCAL', 'Local', '')),
                        default='WORLD', options={'SKIP_SAVE'})
    value: FloatProperty(default=1.0, min=0.0, max=1.0, options={'SKIP_SAVE'})
    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _allowed(context)

    def invoke(self, context, event):
        from .menubar_runtime import source_token
        self._token = source_token(context)
        try:
            plan = _plan(context)
        except _ERRORS:
            plan = None
        if not self._token or not plan:
            self.report({'WARNING'}, _text(context, 'Select meshes with matching vertex, edge and face order.',
                                           '请选取点、边和面顺序一致的网格。'))
            return {'CANCELLED'}
        self._stamp, obj, targets = plan
        self._base = obj.name_full
        self._names = tuple(o.name_full for o in targets)
        self._pages = (len(targets) + _PAGE - 1) // _PAGE
        return context.window_manager.invoke_props_dialog(
            self, width=500, title=_text(context, 'Selected Targets to Shape Keys', '所选目标转形态键'),
            confirm_text=_text(context, 'Add Shape Keys', '添加形态键'), translate=False)

    def check(self, context):
        if self.page > self._pages:
            self.page = self._pages
        return True

    def draw(self, context):
        ui = self.layout
        ui.label(text=_text(context, 'Receiver: ', '接收网格：') + self._base, translate=False)
        ui.label(text=_text(context, 'First target: ', '首目标：') + self._names[0], translate=False)
        if self._pages > 1:
            ui.prop(self, 'page', text=_text(context, 'Page', '页码') + f' / {self._pages}', translate=False)
        start = (min(self.page, self._pages) - 1) * _PAGE
        for index in range(max(start, 1), min(start + _PAGE, len(self._names))):
            ui.label(text=f'{index + 1}. {self._names[index]}', translate=False)
        row = ui.row(align=True)
        row.prop_enum(self, 'space', 'WORLD', text=_text(context, 'World', '世界空间'), translate=False)
        row.prop_enum(self, 'space', 'LOCAL', text=_text(context, 'Local', '局部空间'), translate=False)
        ui.prop(self, 'value', text=_text(context, 'First Target Influence', '首目标影响'), translate=False)
        ui.label(text=_text(context, 'Other new keys start at zero. Target modifiers are ignored.',
                            '其余新增键的初始影响为零。忽略目标修改器。'), translate=False)
        ui.label(text=_text(context, 'Vertices must correspond by index. No automatic matching.',
                            '顶点必须按索引一一对应，不会自动匹配。'), icon='INFO', translate=False)

    def execute(self, context):
        from . import menubar_runtime
        expected = getattr(self, '_stamp', None)
        self._stamp = None
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source or not expected:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            try:
                plan = _plan(context)
            except _ERRORS:
                plan = None
            if not plan or plan[0] != expected:
                self.report({'WARNING'}, _text(context, 'Selection or shape data changed. Reopen options.',
                                               '选区或形态数据已变化，请重新打开选项。'))
                return {'CANCELLED'}
            return append_targets(self, context, plan[1], plan[2], self.value, world=self.space == 'WORLD')


COMMAND_POLLS = {COMMAND: _allowed}
classes = (OBJECT_OT_axismeld_shape_target_options,)
