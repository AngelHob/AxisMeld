# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent quad cage from an open NURBS surface, with native viewport subdivision."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty
from mathutils import Vector

from . import smooth_display, subdiv_smoothness, surface_rails, surface_seams
from .surface_seams import _Issue


# Store only successful primitive options, never a reference to a scene or operator.
_last_settings = None


def _allowed(context):
    targets = surface_seams._targets(context, 'OFFSET')
    return bool(targets and hasattr(targets[0].data.splines[0], 'axismeld_parameter_samples') and
                targets[0].matrix_world.to_3x3().determinant() > 1e-12 and
                (not context.scene.render.use_simplify or context.scene.render.simplify_subdivision > 0))


def _source(context):
    if not _allowed(context):
        raise _Issue('Select one static open NURBS surface without a mirrored transform',
                     '请选中单片静态开放 NURBS 曲面，且不能有镜像变换')
    objects, state = surface_seams._read(context, 'OFFSET')
    obj = objects[0]
    controls = [obj.matrix_world @ Vector(p.co[:3]) for p in obj.data.splines[0].points]
    extents = [max(axis) - min(axis) for axis in zip(*controls)]
    size = max(extents)
    if not 1e-6 <= size <= 1e7 or not all(isfinite(v) for p in controls for v in p):
        raise _Issue('Invalid surface size', '曲面世界尺寸无效')
    return obj, state, extents[0], extents[0] + size * 0.1


def _cage(obj, steps):
    width = steps + 1
    values = obj.data.splines[0].axismeld_parameter_samples(mode='GRID', steps=steps)
    if len(values) != width * width * 5:
        raise _Issue('Unable to sample this NURBS patch', '无法采样此 NURBS 曲面')
    points = [Vector(values[k:k + 3]) for k in range(0, len(values), 5)]
    if not surface_rails._regular([points[i:i + width] for i in range(0, len(points), width)]):
        raise _Issue('Use a regular patch without folds or collapsed edges',
                     '请使用无折叠、无塌缩边的规则曲面')
    # DL_SURF increments V within each row. Our normalized grid increments U.
    faces = [(i, i + width, i + width + 1, i + 1)
             for j in range(steps) for i in range(j * width, j * width + steps)]
    return points, faces


def _create(operator, context, obj):
    render = context.scene.render
    if render.use_simplify and render.simplify_subdivision < operator.level:
        raise _Issue('Reduce the preview level to the scene simplification limit',
                     '请降低预览级别以符合场景简化限制')
    points, faces = _cage(obj, operator.steps)
    layer = context.view_layer
    mesh = result = uid = None
    try:
        mesh = bpy.data.meshes.new('NURBS Subdivision Cage')
        mesh.from_pydata(points, [], faces, shade_flat=False)
        mesh.update()
        result = bpy.data.objects.new('NURBS Subdivision Copy', mesh)
        uid = result.session_uid
        matrix = obj.matrix_world.copy()
        matrix[0][3] += operator.offset
        result.matrix_world = matrix
        result.hide_render = True
        context.collection.objects.link(result)
        smooth_display._switch(result, None, 'BOTH')
        mod = result.modifiers[0]
        if operator.level != mod.levels:
            subdiv_smoothness._set_level(result, mod, operator.level)
        layer.update()
        if (not result.hide_render or mod.show_render or not mod.show_viewport or
                mod.subdivision_type != 'CATMULL_CLARK' or not mod.use_creases or
                not result.visible_get(view_layer=layer, viewport=context.space_data) or
                result not in context.selectable_objects):
            raise _Issue('The subdivision copy must be visible and selectable in this collection',
                         '细分副本需在当前集合中可见且可选')
        result.select_set(True, view_layer=layer)
        obj.select_set(False, view_layer=layer)
        layer.objects.active = result
        if smooth_display._target(context) != (result, mod):
            raise _Issue('Could not activate the independent subdivision cage',
                         '无法激活独立细分控制笼')
    except Exception:
        try:
            if uid is not None:
                smooth_display._owned.pop(uid, None)
            if result is not None:
                bpy.data.objects.remove(result, do_unlink=True)
            if mesh is not None and not mesh.users:
                bpy.data.meshes.remove(mesh)
            obj.select_set(True, view_layer=layer)
            layer.objects.active = obj
        except Exception as error:
            operator.report({'WARNING'}, f'Cleanup incomplete. Undo required. {error}')
            return {'FINISHED'}
        raise
    return {'FINISHED'}


class MESH_OT_axismeld_subdiv_copy(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_subdiv_copy'
    bl_label = 'NURBS to Subdivision Cage Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    use_last: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    steps: IntProperty(min=2, max=64, default=16, options={'SKIP_SAVE'})
    level: IntProperty(min=1, max=3, default=2, options={'SKIP_SAVE'})
    offset: FloatProperty(min=0, max=2e7, precision=6, subtype='DISTANCE', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and getattr(context.space_data, 'type', '') == 'VIEW_3D'

    def invoke(self, context, _event):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        self._token = runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            obj, self._stamp, self._width, self.offset = _source(context)
        except _Issue as error:
            self.report({'WARNING'}, _t(context, *error.args))
            return {'CANCELLED'}
        self._name = obj.name
        if _last_settings is not None:
            self.steps, self.level, self.offset = _last_settings
        if self.use_last:
            return self.execute(context)
        return context.window_manager.invoke_props_dialog(
            self, width=410, title=_t(context, self.bl_label, 'NURBS 转细分控制笼副本'), translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.label(text=self._name, translate=False, icon='SURFACE_DATA')
        layout.prop(self, 'steps', text=_t(context, 'Segments per Axis', '每向分段数'), translate=False)
        layout.prop(self, 'level', text=_t(context, 'Viewport Subdivisions', '视区细分级别'), translate=False)
        layout.prop(self, 'offset', text=_t(context, 'World +X Offset', '世界 +X 偏移'), translate=False)
        if self.offset <= self._width:
            layout.label(text=_t(context, 'Zero keeps the original position. Surfaces may overlap.',
                                 '零偏移保留原位，副本可能与原件重叠。'), translate=False, icon='INFO')
        layout.label(text=_t(context, 'Approximate quad cage. The copy is excluded from rendering.',
                             '近似四边控制笼。保留原曲面，副本不参与渲染。'), translate=False)

    def execute(self, context):
        global _last_settings
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            try:
                obj, stamp, _, _ = _source(bpy.context)
                if stamp != getattr(self, '_stamp', None) or not isfinite(self.offset):
                    raise _Issue('Inputs changed. Reopen the command', '输入已变化，请重新打开命令')
                result = _create(self, bpy.context, obj)
                if result == {'FINISHED'}:
                    _last_settings = (self.steps, self.level, self.offset)
                return result
            except _Issue as error:
                self.report({'WARNING'}, _t(bpy.context, *error.args))
            except (RuntimeError, TypeError, ArithmeticError, ValueError, ReferenceError, MemoryError) as error:
                self.report({'WARNING'}, str(error))
        return {'CANCELLED'}


COMMAND_POLLS = {'surface.subdiv_copy': _allowed, 'surface.subdiv_copy.options': _allowed}
classes = (MESH_OT_axismeld_subdiv_copy,)
