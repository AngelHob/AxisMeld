# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Conform one complete mesh to the current viewport's live surface."""

from array import array
from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty

from . import menubar_runtime


_settings = ('PROJECT', 0.0)
_ERRORS = (AttributeError, ReferenceError, ValueError, RuntimeError, TypeError, ArithmeticError, MemoryError)


def _text(context, en, zh):
    from bl_ui.space_axismeld_layout import _t
    return _t(context, en, zh)


def _mesh(obj):
    if (not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.parent or obj.is_instancer or
            obj.modifiers or obj.constraints or obj.rigid_body or obj.rigid_body_constraint):
        return False
    data = obj.data
    if (data.users != 1 or data.is_editmode or data.shape_keys or not data.polygons or
            len(data.vertices) > 250000 or len(data.edges) > 750000 or len(data.loops) > 1000000 or
            any(not x.is_editable or x.library or x.override_library or x.animation_data for x in (obj, data))):
        return False
    matrix = obj.matrix_world
    scale = matrix.to_scale()
    return (all(isfinite(x) for row in matrix for x in row) and min(scale) > 1e-6 and
            max(scale) <= min(scale) * 1.000001 and
            abs(matrix.to_3x3().normalized().determinant() - 1.0) <= 1e-6)


def _pair(context):
    view = context.space_data
    getter = getattr(view, 'axismeld_live_object', None)
    if (not getter or context.mode != 'OBJECT' or view.local_view or not context.scene.is_editable or
            not context.region or context.region.type != 'WINDOW'):
        return None
    source = context.active_object
    if (not _mesh(source) or source.hide_select or source != context.view_layer.objects.active or
            tuple(context.selected_objects) != (source,) or
            not source.visible_get(view_layer=context.view_layer, viewport=view)):
        return None
    target = getter()
    if not _mesh(target) or source == target or source.data == target.data:
        return None
    return source, target


def available(context):
    return _pair(context) is not None


def _read(items, field, width=1, code='i'):
    values = array(code, [0]) * (len(items) * width)
    items.foreach_get(field, values)
    return values


def _geometry(context, obj):
    mesh = obj.data
    for layer in ('.hide_vert', '.hide_edge', '.hide_poly'):
        attr = mesh.attributes.get(layer)
        if attr and any(_read(attr.data, 'value', code='b')):
            raise ValueError(_text(context, 'Reveal all mesh components first', '请先显示所有网格组件'))
    coords = _read(mesh.vertices, 'co', 3, 'f')
    if not all(map(isfinite, coords)):
        raise ValueError(_text(context, 'Invalid mesh coordinates', '网格坐标无效'))
    return (obj.session_uid, mesh.session_uid, obj.name, tuple(map(tuple, obj.matrix_world)), coords,
            _read(mesh.edges, 'vertices', 2), _read(mesh.polygons, 'loop_start'), _read(mesh.loops, 'vertex_index'))


def _request(context):
    pair = _pair(context)
    if not pair or pair[0].users_scene != (context.scene,):
        raise ValueError(_text(context, 'Set a live mesh, then select one independent static mesh',
                               '请先设置吸附目标，再单选一个独立的静态网格'))
    return pair, tuple(_geometry(context, obj) for obj in pair)


class OBJECT_OT_axismeld_mesh_conform(bpy.types.Operator):
    bl_idname = 'object.axismeld_mesh_conform'
    bl_label = 'Conform Mesh to Live Target'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    method: EnumProperty(items=(('PROJECT', 'Along Normals', ''),
                                ('NEAREST_SURFACEPOINT', 'Closest Point', '')), options={'SKIP_SAVE'})
    offset: FloatProperty(subtype='DISTANCE', min=-100, max=100, precision=4, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context)

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            pair, self._stamp = _request(context)
        except _ERRORS as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        self._names = tuple(obj.name for obj in pair)
        self.method, self.offset = _settings
        return context.window_manager.invoke_props_dialog(
            self, width=420, title=_text(context, 'Conform Mesh to Live Target', '将网格贴合至吸附目标'),
            translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._names[0] + ' → ' + self._names[1], translate=False)
        row = layout.row(align=True)
        row.prop_enum(self, 'method', 'PROJECT', text=_text(context, 'Both Normal Directions', '沿源法线双向'),
                      translate=False)
        row.prop_enum(self, 'method', 'NEAREST_SURFACEPOINT', text=_text(context, 'Closest Point', '最近点'),
                      translate=False)
        layout.prop(self, 'offset', text=_text(context, 'Target Normal Offset', '目标法线偏移'), translate=False)
        if self.method == 'PROJECT':
            layout.label(text=_text(context, 'Missed vertices stay in place.', '未投中的顶点保持原位。'),
                         translate=False)
        layout.label(text=_text(context, 'Adds a live Shrinkwrap modifier for viewport and render.',
                                '添加动态缩裹修改器，影响视口和渲染。'), translate=False)

    def execute(self, context):
        try:
            if not self.show_options:
                return self._apply(context, *_settings)
            source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
            if not source:
                return {'CANCELLED'}
            with menubar_runtime._override(source):
                return self._apply(bpy.context, self.method, self.offset)
        except _ERRORS as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}

    def _apply(self, context, method, offset):
        global _settings
        (obj, target), stamp = _request(context)
        if self.show_options and stamp != getattr(self, '_stamp', None):
            raise ValueError(_text(context, 'Inputs changed. Reopen Conform.', '输入已变化，请重新打开贴合。'))
        # PROJECT offsets in source space, NEAREST_SURFACEPOINT in target space.
        owner = obj if method == 'PROJECT' else target
        distance = offset / owner.matrix_world.to_scale().x
        if not isfinite(distance):
            raise ValueError(_text(context, 'Invalid offset', '偏移无效'))
        mod = obj.modifiers.new('Conform', 'SHRINKWRAP')
        try:
            mod.target = target
            mod.wrap_method = method
            mod.wrap_mode = 'ABOVE_SURFACE'
            mod.offset = distance
            if method == 'PROJECT':
                mod.use_project_x = mod.use_project_y = mod.use_project_z = False
                mod.use_positive_direction = mod.use_negative_direction = True
                mod.cull_face = 'OFF'
                mod.project_limit = 0
                mod.subsurf_levels = 0
            context.view_layer.update()
            result = obj.evaluated_get(context.evaluated_depsgraph_get()).data
            coords = _read(result.vertices, 'co', 3, 'f')
            original = stamp[0][4]
            if mod.target != target or len(coords) != len(original) or not all(map(isfinite, coords)):
                raise ValueError(_text(context, 'Invalid projection result', '投射结果无效'))
            if coords == original:
                raise ValueError(_text(context, 'No vertex moved. Check the projection or try Closest Point.',
                                       '没有顶点移动，请检查投射方向或试用最近点。'))
        except Exception:
            try:
                obj.modifiers.remove(mod)
            except _ERRORS as error:
                self.report({'ERROR'}, _text(context, 'Undo required. Could not remove modifier: ',
                                             '未能撤回修改器，请撤销：') + str(error))
                return {'FINISHED'}
            raise
        _settings = method, offset
        return {'FINISHED'}


COMMAND_POLLS = {'mesh.conform': available, 'mesh.conform.options': available}
classes = (OBJECT_OT_axismeld_mesh_conform,)
