# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Opt-in, two-step construction history. No execution on file load."""

import zlib

import bmesh
import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty

from . import construction_history_data as data, construction_history_mesh as mesh_ops
from .custom_axis import text


_ERRORS = (ArithmeticError, AttributeError, IndexError, KeyError, ReferenceError, RuntimeError,
           TypeError, ValueError, RecursionError, zlib.error, StopIteration)


def _state(context):
    obj = context.edit_object
    if not obj or context.mode != 'EDIT_MESH':
        return None
    name = data.header(bmesh.from_edit_mesh(obj.data))
    return data.unpack(name) if name else None


def action_state(context, action):
    """Cheap menu state only. Full geometry and history validation happens on use."""
    try:
        obj = context.edit_object
        if not obj or context.mode != 'EDIT_MESH' or len(context.objects_in_mode) != 1:
            return False
        mesh = obj.data
        if mesh.users != 1 or not mesh.is_editable or not obj.is_editable or mesh.library or obj.library:
            return False
        state = _state(context)
        if action == 'clear':
            return bool(state)
        if (obj.animation_data or mesh.animation_data or mesh.shape_keys or
                obj.vertex_groups or obj.modifiers or obj.constraints):
            return False
        saved, stage, token = state or (False, 0, '')
        if state and not saved and not data.available(mesh, token):
            return False
        if action == 'enable':
            return not state
        if action == 'extrude':
            return stage == 0 and mesh.total_face_sel > 0
        if action == 'bevel':
            return stage == 1 and mesh.total_edge_sel > 0
        if action == 'edit':
            return stage > 0
        return bool(state and action == ('session' if saved else 'store'))
    except _ERRORS:
        return False


def _draw_preview(op):
    if bpy.context.area != op._area or not op._lines:
        return
    from .parameter_draw import _line
    _line(op._lines, (1, .58, .08, 1), 2, 'LINES')


class _History:
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH' and context.edit_object is not None

    def execute(self, context):
        try:
            if hasattr(self, '_origin'):
                data.require(self._origin == _origin(context), 'Edit target changed', '编辑目标已变化')
            if self.action == 'clear':
                mesh_ops.clear(context)
            else:
                mesh_ops._commit(*mesh_ops.prepare(context, self.action, self))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, str(exc) or text(context, 'Invalid history', '记录无效'))
            return {'CANCELLED'}
        finally:
            self.cancel(context)

    def cancel(self, context):
        if getattr(self, '_handle', None):
            bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
            self._handle = None
            self._lines = []
            if context.area:
                context.area.tag_redraw()


def _origin(context):
    mesh, live = mesh_ops._target(context)
    mesh_ops._bounds(live)
    return (context.edit_object.session_uid, mesh.session_uid, data.header(live),
            data.digest(mesh_ops.snapshot(live)), tuple(e.select for e in live.edges),
            tuple(f.select for f in live.faces))


class _Adjust(_History):
    def invoke(self, context, event):
        try:
            self._origin = _origin(context)
            self._area = context.area
            self._last = None
            if self.action == 'edit':
                mesh, live = mesh_ops._target(context)
                recipe = data.load(mesh, live, data.header(live))
                data.require(recipe['extrude'], 'No extrusion to edit', '没有可编辑的挤出')
                self.height = recipe['extrude'][1]
                if recipe['bevel']:
                    self.width, self.segments = recipe['bevel'][1:]
            self.check(context)
            if self._area and self._area.type == 'VIEW_3D':
                self._handle = bpy.types.SpaceView3D.draw_handler_add(_draw_preview, (self,), 'WINDOW', 'POST_VIEW')
            return context.window_manager.invoke_props_dialog(self, width=350)
        except _ERRORS as exc:
            self.cancel(context)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}

    def check(self, context):
        params = tuple(getattr(self, k, None) for k in ('height', 'width', 'segments'))
        if params == getattr(self, '_last', None):
            return False
        self._last, self._error, self._lines = params, '', []
        try:
            _, _, result, _ = mesh_ops.prepare(context, self.action, self)
            world = context.edit_object.matrix_world
            self._lines = [world @ v.co for e in result.edges if e.select for v in e.verts]
        except _ERRORS as exc:
            self._error = str(exc)
        if context.area:
            context.area.tag_redraw()
        return True

    def draw(self, context):
        if self.action != 'bevel':
            self.layout.prop(self, 'height', text=text(context, 'Extrusion Height', '挤出高度'), translate=False)
        state = _state(context) if self.action == 'edit' else None
        if self.action == 'bevel' or (state and state[1] == 2):
            self.layout.prop(self, 'width', text=text(context, 'Bevel Width', '倒角宽度'), translate=False)
            self.layout.prop(self, 'segments', text=text(context, 'Segments', '段数'), translate=False)
        if getattr(self, '_error', ''):
            self.layout.label(text=self._error, icon='ERROR', translate=False)


class MESH_OT_axismeld_history_enable(_History, bpy.types.Operator):
    bl_idname = 'mesh.axismeld_history_enable'
    bl_label = 'Enable Construction History'
    action = 'enable'


class MESH_OT_axismeld_history_extrude(_Adjust, bpy.types.Operator):
    bl_idname = 'mesh.axismeld_history_extrude'
    bl_label = 'Extrude with History'
    action = 'extrude'
    height: FloatProperty(name='Height', default=.25, subtype='DISTANCE', precision=5, options={'SKIP_SAVE'})


class MESH_OT_axismeld_history_bevel(_Adjust, bpy.types.Operator):
    bl_idname = 'mesh.axismeld_history_bevel'
    bl_label = 'Bevel with History'
    action = 'bevel'
    width: FloatProperty(name='Width', default=.05, subtype='DISTANCE', precision=5, options={'SKIP_SAVE'})
    segments: IntProperty(name='Segments', default=3, soft_min=1, soft_max=32, options={'SKIP_SAVE'})


class MESH_OT_axismeld_history_edit(_Adjust, bpy.types.Operator):
    bl_idname = 'mesh.axismeld_history_edit'
    bl_label = 'Edit Construction History'
    action = 'edit'
    height: FloatProperty(name='Height', default=.25, subtype='DISTANCE', precision=5, options={'SKIP_SAVE'})
    width: FloatProperty(name='Width', default=.05, subtype='DISTANCE', precision=5, options={'SKIP_SAVE'})
    segments: IntProperty(name='Segments', default=3, soft_min=1, soft_max=32, options={'SKIP_SAVE'})


class MESH_OT_axismeld_history_store(_History, bpy.types.Operator):
    bl_idname = 'mesh.axismeld_history_store'
    bl_label = 'Save History in File'
    action = 'store'
    save_in_file: BoolProperty(name='Save History in File', default=True, options={'SKIP_SAVE'})


class MESH_OT_axismeld_history_clear(_History, bpy.types.Operator):
    bl_idname = 'mesh.axismeld_history_clear'
    bl_label = 'Clear Construction History'
    action = 'clear'

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)


classes = (MESH_OT_axismeld_history_enable, MESH_OT_axismeld_history_extrude,
           MESH_OT_axismeld_history_bevel, MESH_OT_axismeld_history_edit,
           MESH_OT_axismeld_history_store, MESH_OT_axismeld_history_clear)


def draw_history(layout, context):
    col = layout.column(align=True)
    col.operator_context = 'INVOKE_DEFAULT'

    def button(action, en, zh):
        row = col.row(align=True)
        row.enabled = action_state(context, action)
        operator = 'store' if action == 'session' else action
        return row.operator('mesh.axismeld_history_' + operator, text=text(context, en, zh), translate=False)

    try:
        state = _state(context)
    except _ERRORS:
        col.label(text=text(context, 'Conflicting history data', '历史记录冲突'), icon='ERROR', translate=False)
        return
    if not state:
        button('enable', 'Enable Construction History', '开启建模历史')
        button('extrude', 'Extrude with History', '带历史的挤出')
        return
    saved, stage, token = state
    if not saved and not data.available(context.edit_object.data, token):
        col.label(text=text(context, 'Session expired', '会话记录已失效'), icon='ERROR', translate=False)
    else:
        if stage == 0:
            button('extrude', 'Extrude with History', '带历史的挤出')
        if stage == 1:
            button('bevel', 'Bevel with History', '带历史的倒角')
        if stage:
            button('edit', 'Edit Construction History', '编辑建模历史')
        if saved:
            button('session', 'Keep in Session Only', '仅保留在本次会话').save_in_file = False
        else:
            button('store', 'Save History in File', '随工程保存历史').save_in_file = True
    button('clear', 'Clear Construction History', '清除建模历史')


def register_runtime():
    if data.clear_cache not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(data.clear_cache)


def unregister_runtime():
    if data.clear_cache in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(data.clear_cache)
    data.clear_cache()
