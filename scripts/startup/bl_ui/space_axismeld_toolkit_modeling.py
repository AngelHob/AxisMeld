# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later

"""Session settings for the four mesh operators. The edit cage stays in C++."""
from math import tau

import bpy
from bpy.props import (BoolProperty, BoolVectorProperty, EnumProperty, FloatProperty,
                       FloatVectorProperty, IntProperty, PointerProperty, StringProperty)

from .space_axismeld_layout import _t

_ENTRIES = (
    ('smooth', 'Edge Smooth', '边线平滑', 'AriEdgeSmooth'),
    ('straight', 'Straight Vertex', '顶点拉直', 'AriStraightVertex'),
    ('circle', 'Circle Vertex', '圆形排列', 'AriCircleVertex'),
    ('select', 'Loop / Ring', '循环 / 并排边', 'AriSelectLoopRing'),
)


class AXISMELD_PG_modeling(bpy.types.PropertyGroup):
    active: StringProperty()
    power: IntProperty(default=1, min=1, max=100, soft_max=10)
    repeat: IntProperty(default=1, min=1, max=100, soft_max=10)
    uniform: BoolProperty(default=True)
    mode: EnumProperty(items=(('LINE', 'Linear 3D', '', 0), ('LINE_2D', 'Linear 2D', '', 1),
                              ('PLANE', 'Flatten', '', 2)))
    endpoints: BoolProperty(default=True)
    axis: EnumProperty(items=tuple((v, v, '') for v in 'XYZ'), default='Z')
    alignment: EnumProperty(items=(('FREE', 'Free', ''), ('HORIZONTAL', 'End Horizontal', ''),
                                   ('VERTICAL', 'End Vertical', '')))
    pos1: FloatVectorProperty(size=3, subtype='XYZ')
    pos2: FloatVectorProperty(size=3, subtype='XYZ', default=(1, 0, 0))
    pos3: FloatVectorProperty(size=3, subtype='XYZ', default=(0, 1, 0))
    lock: BoolVectorProperty(size=3, subtype='XYZ')
    equidistant: BoolProperty()
    use_diameter: BoolProperty()
    diameter: FloatProperty(default=1, min=0, subtype='DISTANCE')
    use_angle: BoolProperty()
    angle: FloatProperty(default=tau, min=0, max=tau, subtype='ANGLE')
    rotation: FloatProperty(min=-tau, max=tau, subtype='ANGLE')
    priority: IntProperty(default=-1, min=-1)
    priority_mesh: IntProperty()
    priority_count: IntProperty()
    regular: BoolProperty(default=True)
    planar: BoolProperty(default=True)

    loop_repeat: IntProperty(default=1, min=1, max=100000, soft_max=100)
    loop_jump: IntProperty(default=0, min=0, max=100000, soft_max=10)
    loop_reverse: BoolProperty()
    loop_max_count: IntProperty(default=500, min=1, soft_max=500)
    ring_repeat: IntProperty(default=1, min=1, max=100000, soft_max=100)
    ring_jump: IntProperty(default=0, min=0, max=100000, soft_max=10)
    ring_reverse: BoolProperty()
    ring_max_count: IntProperty(default=500, min=1, soft_max=500)


class WM_OT_axismeld_modeling_options(bpy.types.Operator):
    bl_idname = 'wm.axismeld_modeling_options'
    bl_label = 'Modeling Toolkit Options'
    bl_options = {'INTERNAL'}

    action: StringProperty(options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        bpy.types.WindowManager.axismeld_modeling = PointerProperty(type=AXISMELD_PG_modeling)

    @classmethod
    def unregister(cls):
        del bpy.types.WindowManager.axismeld_modeling

    def execute(self, context):
        state = context.window_manager.axismeld_modeling
        if self.action == 'clear':
            state.priority = -1
        elif self.action == 'reset':
            for key in ('power', 'repeat', 'uniform'):
                state.property_unset(key)
        elif self.action in {item[0] for item in _ENTRIES}:
            state.active = '' if state.active == self.action else self.action
        else:
            return {'CANCELLED'}
        if context.area:
            context.area.tag_redraw()
        return {'FINISHED'}


def parameters(state, tool):
    if tool == 'smooth':
        return dict(power=state.power, repeat=state.repeat, uniform=state.uniform)
    if tool == 'straight':
        return {key: getattr(state, key) for key in (
            'mode', 'endpoints', 'pos1', 'pos2', 'pos3', 'axis', 'alignment', 'lock', 'equidistant')}
    if tool == 'circle':
        return dict(diameter=state.diameter if state.use_diameter else 0,
                    angle=state.angle if state.use_angle else 0, rotation=state.rotation,
                    regular=state.regular, planar=state.planar, priority=state.priority,
                    priority_count=state.priority_count if state.priority >= 0 else 0)
    return dict(mode=tool.upper(), **{key: getattr(state, tool + '_' + key)
                                     for key in ('repeat', 'jump', 'reverse', 'max_count')})


def draw(body, context):
    state = context.window_manager.axismeld_modeling
    grid = body.grid_flow(row_major=True, columns=2, even_columns=True, even_rows=True)
    grid.scale_y = 1.12
    for key, en, zh, _ in _ENTRIES:
        grid.operator('wm.axismeld_modeling_options', text=_t(context, en, zh), translate=False,
                      depress=state.active == key).action = key
    title = next((item[3] for item in _ENTRIES if item[0] == state.active), None)
    if not title:
        return
    box = body.box()
    box.operator_context = 'EXEC_DEFAULT'
    box.use_property_decorate = False
    box.label(text=title, translate=False)

    def field(layout, key, en, zh, **kwargs):
        layout.prop(state, key, text=_t(context, en, zh), translate=False, **kwargs)

    def capture(layout, key, en='Get', zh='获取'):
        layout.operator('mesh.axismeld_modeling_capture', text=_t(context, en, zh),
                        translate=False).target = key

    def apply(layout, key, operator, en, zh):
        op = layout.operator('mesh.axismeld_' + operator, text=_t(context, en, zh), translate=False)
        for name, value in parameters(state, key).items():
            setattr(op, name, value)

    def expand():
        row = box.row(align=True)
        row.operator('mesh.select_edge_loop_multi', text=_t(context, 'Contiguous', '连续边'), translate=False)
        row.operator('mesh.select_edge_ring_multi', text=_t(context, 'Ring', '并排边'), translate=False)

    if state.active == 'smooth':
        field(box, 'power', 'Power', '强度', slider=True)
        field(box, 'repeat', 'Repeat', '重复', slider=True)
        row = box.row(align=True)
        field(row, 'uniform', 'Uniform', '均匀')
        row.operator('wm.axismeld_modeling_options', text=_t(context, 'Reset', '重置'),
                     translate=False).action = 'reset'
        expand()
        apply(box, 'smooth', 'edge_smooth', 'Apply', '应用')
    elif state.active == 'straight':
        for key, en, zh in (('LINE', 'Linear 3D', '三维直线'), ('LINE_2D', 'Linear 2D', '二维直线'),
                            ('PLANE', 'Flatten (3 points)', '三点共面')):
            box.prop_enum(state, 'mode', key, text=_t(context, en, zh), translate=False)
        if state.mode != 'PLANE':
            field(box, 'endpoints', 'Both Ends', '使用两端点')
        if state.mode == 'PLANE' or not state.endpoints:
            for i in range(1, 4 if state.mode == 'PLANE' else 3):
                row = box.row(align=True)
                capture(row, 'POS' + str(i), 'Pos' + str(i), '点' + str(i))
                for j in range(3):
                    row.prop(state, 'pos' + str(i), index=j, text='')
            capture(box, 'POSITION', 'Get Source Position', '获取参考点')
            capture(box, 'ENDS', 'Get Both Ends', '获取两端点')
        if state.mode == 'LINE_2D':
            field(box, 'axis', 'Fixed Axis', '固定轴', expand=True)
            field(box, 'alignment', 'Direction', '方向')
        field(box, 'lock', 'Fix Axis', '锁轴', toggle=True)
        if state.mode != 'PLANE':
            field(box, 'equidistant', 'Equidistant', '等距排列')
        apply(box, 'straight', 'straighten_vertices', 'Move Vertices', '移动顶点')
        if state.mode == 'PLANE':
            box.operator('mesh.flatten', text=_t(context, 'Best Fit Flatten', '最佳拟合平面'), translate=False)
    elif state.active == 'circle':
        for key, en, zh in (('diameter', 'Diameter', '直径'), ('angle', 'Angle', '角度')):
            row = box.row(align=True)
            field(row, 'use_' + key, en, zh)
            value = row.row(align=True)
            value.enabled = getattr(state, 'use_' + key)
            value.prop(state, key, text='')
            capture(row, key.upper())
        field(box, 'rotation', 'Rotation', '旋转')
        row = box.row(align=True)
        row.label(text=_t(context, 'Vertex ', '顶点 ') + (str(state.priority) if state.priority >= 0 else '—'))
        row.operator('wm.axismeld_modeling_options', text=_t(context, 'Clear', '清除'),
                     translate=False).action = 'clear'
        capture(row, 'PRIORITY', 'Get Priority', '取优先点')
        row = box.row(align=True)
        field(row, 'regular', 'Regular', '均匀')
        field(row, 'planar', 'Planarization', '平面化')
        expand()
        if state.priority >= 0 and context.edit_object.data.session_uid != state.priority_mesh:
            box.label(text=_t(context, 'Recapture priority on this mesh', '请在当前网格重取优先点'), icon='ERROR')
        else:
            apply(box, 'circle', 'circle_vertices', 'Alignment', '排列')
    else:
        for key, en, zh in (('loop', 'Edge Loop', '循环边'), ('ring', 'Edge Ring', '并排边')):
            col = box.column(align=True)
            col.label(text=_t(context, en, zh), translate=False)
            field(col, key + '_repeat', 'Repeat', '重复', slider=True)
            field(col, key + '_jump', 'Jump', '跳选', slider=True)
            row = col.row(align=True)
            field(row, key + '_reverse', 'Reversal', '反向')
            field(row, key + '_max_count', 'Max', '上限')
            row.operator('ed.undo', text='', icon='LOOP_BACK')
            apply(col, key, 'select_loop_ring', 'Select ' + en, '选择' + zh)


classes = (AXISMELD_PG_modeling, WM_OT_axismeld_modeling_options)
