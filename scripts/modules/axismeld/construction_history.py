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


def _preview_lines(live, result, world):
    """Compare line positions only for display. Mesh replay uses the ordered recipe."""
    def segment(edge):
        a, b = (tuple(v.co) for v in edge.verts)
        return (a, b) if a < b else (b, a)

    old = {segment(e) for e in live.edges}
    selected, changed = [], []
    for edge in result.edges:
        if edge.select:
            selected.extend(world @ v.co for v in edge.verts)
        elif segment(edge) not in old:
            changed.extend(world @ v.co for v in edge.verts)
    return selected, changed


def _summary(context, live, result, faces, edges, saved):
    steps = text(context, f'Extrude {faces} face' + ('s' if faces != 1 else ''), f'挤出 {faces} 个面')
    if edges:
        steps += text(context, f'  →  Bevel {edges} edge' + ('s' if edges != 1 else ''), f'  →  倒角 {edges} 条边')
    totals = text(context, 'Vertices {} → {}    Faces {} → {}', '顶点 {} → {}    面 {} → {}')
    storage = text(context, 'In file', '随工程保存') if saved else text(context, 'Session only', '仅本次会话')
    layers = len(result.loops.layers.uv)
    return (steps, totals.format(len(live.verts), len(result.verts), len(live.faces), len(result.faces)),
            text(context, f'UV layers {layers}', f'UV 层 {layers}') + '    ·    ' + storage)


def _draw_preview(op):
    context = bpy.context
    if not context.area or context.area.as_pointer() != op._area or not (op._lines or op._changed):
        return
    obj = context.edit_object
    try:
        if (context.mode != 'EDIT_MESH' or not obj or
                mesh_ops.owner(obj, bmesh.from_edit_mesh(obj.data)) != op._origin.target or
                tuple(map(tuple, obj.matrix_world)) != op._origin.world):
            return
    except _ERRORS:
        return
    from .parameter_draw import _line
    _line(op._changed, (.15, .84, 1, 1), 1.5, 'LINES')
    _line(op._lines, (1, .58, .08, 1), 2, 'LINES')


class _History:
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH' and context.edit_object is not None

    def execute(self, context):
        try:
            if self.action == 'clear':
                mesh_ops.clear(context, getattr(self, '_clear_target', None))
            else:
                mesh_ops._commit(*mesh_ops.prepare(context, self.action, self, expected=getattr(self, '_origin', None)))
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
            if context.area:
                context.area.tag_redraw()
        if hasattr(self, '_lines'):
            self._lines, self._changed, self._summary = [], [], ()


class _Adjust(_History):
    def invoke(self, context, event):
        try:
            self._origin = mesh_ops.origin(context)
            self._area = context.area.as_pointer() if context.area else None
            self._last = None
            if self.action == 'edit':
                mesh, live = mesh_ops._target(context)
                recipe = data.load(mesh, live, data.header(live))
                data.require(recipe['extrude'], 'No extrusion to edit', '没有可编辑的挤出')
                self.height = recipe['extrude'][1]
                if recipe['bevel']:
                    self.width, self.segments = recipe['bevel'][1:]
            self.check(context)
            if context.area and context.area.type == 'VIEW_3D':
                self._handle = bpy.types.SpaceView3D.draw_handler_add(_draw_preview, (self,), 'WINDOW', 'POST_VIEW')
            return context.window_manager.invoke_props_dialog(self, width=390)
        except _ERRORS as exc:
            self.cancel(context)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}

    def check(self, context):
        params = tuple(getattr(self, k, None) for k in ('height', 'width', 'segments'))
        if params == getattr(self, '_last', None):
            return False
        self._last, self._error = params, ''
        self._lines, self._changed, self._summary = [], [], ()

        def preview(live, result, faces, edges, saved):
            self._lines, self._changed = _preview_lines(live, result, context.edit_object.matrix_world)
            self._summary = _summary(context, live, result, faces, edges, saved)

        try:
            mesh_ops.prepare(context, self.action, self, expected=getattr(self, '_origin', None), preview=preview)
        except _ERRORS as exc:
            self._error = str(exc) or text(context, 'Invalid history', '记录无效')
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
        elif getattr(self, '_summary', ()):
            col = self.layout.column(align=True)
            for line in self._summary:
                col.label(text=line, translate=False)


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
        try:
            _, live = mesh_ops._target(context)
            self._clear_target = mesh_ops.owner(context.edit_object, live)
            data.require(self._clear_target[2], 'No history to clear', '没有可清除的历史')
            return context.window_manager.invoke_confirm(self, event)
        except _ERRORS as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}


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
