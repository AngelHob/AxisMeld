# SPDX-License-Identifier: GPL-2.0-or-later
"""Direction and cyclic edits on one complete spline, with optional native duplication."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatVectorProperty
from mathutils import Vector

from . import curve_edit_options as edit
from .custom_axis import text


_PATCH = 'surface.duplicate'
_CYCLIC = {'curve.open_close', 'surface.choose_open_close'}
_TITLES = {
    'curve.reverse': ('Reverse Curve', '反转曲线方向'),
    'curve.open_close': ('Open/Close Curve', '打开或闭合曲线'),
    'surface.reverse': ('Reverse Surface U', '反转曲面 U 方向'),
    'surface.choose_open_close': ('Open/Close Surface', '打开或闭合曲面'),
    _PATCH: ('Duplicate NURBS Patch', '复制 NURBS 曲面片'),
}


def _kind(action):
    return 'SURFACE' if action.startswith('surface.') else 'CURVE'


def _selected(row, value):
    if row.type == 'BEZIER':
        if value:
            return all(not p.hide and p.select_control_point for p in row.bezier_points)
        return all(not (p.select_control_point or p.select_left_handle or p.select_right_handle)
                   for p in row.bezier_points)
    return all(not p.hide and p.select == value for p in row.points)


def _eligible(context, action):
    row = edit._target(context, _kind(action))
    if not row or row.type not in {'NURBS', 'BEZIER', 'POLY'}:
        return False
    u, v = row.point_count_u, row.point_count_v
    if action == _PATCH and v > 127:
        return False
    if row.type == 'NURBS' and (
            row.use_bezier_u or not 2 <= row.order_u <= u or
            (v > 1 and (row.use_bezier_v or not 2 <= row.order_v <= v))):
        return False
    if action in _CYCLIC and u < 3 and v < 3 and not (row.use_cyclic_u or row.use_cyclic_v):
        return False
    return _selected(row, True)


def _capture(context, action):
    if not _eligible(context, action):
        return None
    snapshot = edit._capture(context, _kind(action))
    if not snapshot or not edit._size(snapshot, 0):
        return None
    obj = context.edit_object
    row = obj.data.splines[0]
    points = row.bezier_points if row.type == 'BEZIER' else row.points
    if row.type == 'NURBS' and any(not isfinite(p.weight) or p.weight <= 0 for p in points):
        return None
    attrs = tuple((p.radius, p.tilt, p.weight_softbody) for p in points)
    return (action, snapshot, tuple(map(tuple, obj.matrix_world)), attrs, row.material_index,
            row.use_smooth, obj.data.dimensions, obj.data.splines.active == row)


def _copy_selected(splines, original):
    if len(splines) != 2 or splines[0].as_pointer() != original:
        return False
    a, b = splines
    return (a.type == b.type and a.point_count_u == b.point_count_u and
            a.point_count_v == b.point_count_v and _selected(a, False) and _selected(b, True))


def _reverse(splines, surface):
    if not surface:
        return bpy.ops.curve.switch_direction('EXEC_DEFAULT', False)
    # The native active-point remap uses only pntsu, not the full surface index.
    active = splines.active
    splines.active = None
    try:
        return bpy.ops.curve.switch_direction('EXEC_DEFAULT', False)
    finally:
        splines.active = active


class CURVE_OT_axismeld_curve_direction_options(bpy.types.Operator):
    bl_idname = 'curve.axismeld_curve_direction_options'
    bl_label = 'Curve and Surface Options'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((key, label, '') for key, (label, _) in _TITLES.items()),
                         options={'HIDDEN', 'SKIP_SAVE'})
    keep_original: BoolProperty(default=False, options={'SKIP_SAVE'})
    direction: EnumProperty(items=(('U', 'U', ''), ('V', 'V', '')), options={'SKIP_SAVE'})
    close: BoolProperty(default=False, options={'SKIP_SAVE'})
    world: BoolProperty(default=False, options={'SKIP_SAVE'})
    offset: FloatVectorProperty(size=3, default=(1, 0, 0), subtype='TRANSLATION', options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        self._snapshot = _capture(context, self.action)
        if not self._source or not self._snapshot:
            self.report({'WARNING'}, text(context, 'Select one complete editable spline or patch.',
                                          '请完整选择一条可编辑样条或一张曲面片。'))
            return {'CANCELLED'}
        row = context.edit_object.data.splines[0]
        self._cyclic = (row.use_cyclic_u, row.use_cyclic_v)
        if self.action in _CYCLIC:
            if self.action.startswith('surface.') and row.point_count_u < 3 and not row.use_cyclic_u:
                self.direction = 'V'
            if not self.properties.is_property_set('close'):
                self.close = not self._cyclic[self.direction == 'V']
        return context.window_manager.invoke_props_dialog(
            self, width=420, title=text(context, *_TITLES[self.action]), translate=False)

    def draw(self, context):
        layout = self.layout
        if self.action == _PATCH:
            layout.prop(self, 'world', text=text(context, 'World Space', '世界空间'), translate=False)
            layout.prop(self, 'offset', text=text(context, 'Offset', '偏移'), translate=False)
            layout.label(text=text(context, 'Copy in the same object. Zero offset overlaps the original.',
                                   '在同一物体内复制。零偏移会与原件重叠。'), translate=False)
            return
        if self.action in _CYCLIC:
            if self.action.startswith('surface.'):
                layout.prop(self, 'direction', text=text(context, 'Direction', '方向'), expand=True,
                            translate=False)
            closed = self._cyclic[self.direction == 'V']
            layout.label(text=text(context, 'Currently closed', '当前闭合') if closed else
                         text(context, 'Currently open', '当前打开'), translate=False)
            layout.prop(self, 'close', text=text(context, 'Close (off to open)', '闭合（取消勾选则打开）'),
                        translate=False)
            if self.close == closed:
                layout.label(text=text(context, 'Already in this state.', '已处于目标状态。'),
                             translate=False, icon='INFO')
        layout.prop(self, 'keep_original', text=text(context, 'Keep Original', '保留原件'), translate=False)
        if self.keep_original:
            layout.label(text=text(context, 'Copy in place in the same object. Overlap is possible.',
                                   '在同一物体内原位复制，可能与原件重叠。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not owner:
            return {'CANCELLED'}
        with menubar_runtime._override(owner):
            ctx = bpy.context
            if not self._snapshot or _capture(ctx, self.action) != self._snapshot:
                self.report({'WARNING'}, text(ctx, 'Source changed. Reopen the options.',
                                              '来源已改变，请重新打开选项。'))
                return {'CANCELLED'}
            return self._apply(ctx)

    def _apply(self, context):
        obj = context.edit_object
        splines = obj.data.splines
        row = splines[0]
        surface = _kind(self.action) == 'SURFACE'
        copying = self.keep_original or self.action == _PATCH
        if copying and row.point_count_v > 127:
            self.report({'WARNING'}, text(context, 'Copy supports up to 127 rows in V.',
                                          '仅支持复制 V 向不超过 127 行的曲面。'))
            return {'CANCELLED'}
        if self.action in _CYCLIC:
            v = surface and self.direction == 'V'
            if self.close == (row.use_cyclic_v if v else row.use_cyclic_u):
                return {'CANCELLED'}
            if self.close and (row.point_count_v if v else row.point_count_u) < 3:
                self.report({'WARNING'}, text(context, 'Closing requires at least three control points.',
                                              '闭合方向至少需要三个控制点。'))
                return {'CANCELLED'}
        if self.action == _PATCH:
            delta = Vector(self.offset)
            if self.world:
                try:
                    delta = obj.matrix_world.to_3x3().inverted() @ delta
                except ValueError:
                    self.report({'WARNING'}, text(context, 'Cannot invert the object transform.',
                                                  '物体变换不可逆。'))
                    return {'CANCELLED'}
            # RNA may include the rational weight in co. Translate XYZ only,
            # preserving the native stride for the bulk write to the duplicate.
            if len(row.points[0].co) not in (3, 4):
                return {'CANCELLED'}
            coords = [p.co.copy() for p in row.points]
            for co in coords:
                co.x += delta.x
                co.y += delta.y
                co.z += delta.z
            if any(not isfinite(n) for co in coords for n in co):
                return {'CANCELLED'}

        original = row.as_pointer()
        try:
            if copying:
                if 'FINISHED' not in bpy.ops.curve.duplicate('EXEC_DEFAULT', False):
                    return {'CANCELLED'}
                if not _copy_selected(splines, original):
                    raise RuntimeError('Incomplete duplicate')
            if self.action == _PATCH:
                splines[1].points.foreach_set('co', [n for co in coords for n in co])
                obj.data.update_tag()
                return {'FINISHED'}
            if self.action in _CYCLIC:
                result = bpy.ops.curve.cyclic_toggle('EXEC_DEFAULT', False, direction='CYCLIC_V' if v else 'CYCLIC_U')
            else:
                result = _reverse(splines, surface)
            if not copying or 'FINISHED' in result:
                return result
        except (RuntimeError, TypeError, ValueError, OverflowError) as error:
            self.report({'WARNING'}, str(error))
        if copying and len(splines) > 1:
            try:
                if (_copy_selected(splines, original) and
                        'FINISHED' in bpy.ops.curve.delete('EXEC_DEFAULT', False, type='VERT') and
                        len(splines) == 1 and splines[0].as_pointer() == original):
                    bpy.ops.curve.select_all('EXEC_DEFAULT', False, action='SELECT')
                    return {'CANCELLED'}
            except RuntimeError:
                pass
            self.report({'WARNING'}, text(context, 'Could not safely remove the copy. Undo to restore.',
                                          '无法安全移除副本，请撤销恢复。'))
            return {'FINISHED'}
        return {'CANCELLED'}


COMMAND_POLLS = {key + '.options': lambda c, action=key: _eligible(c, action) for key in _TITLES}
classes = (CURVE_OT_axismeld_curve_direction_options,)
