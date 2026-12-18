# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""The UV Toolkit lives only in the Image Editor's UV mode."""
from bpy.types import Panel

from axismeld.workflows import uv
from . import in_editor, sets, translate as t, unavailable
from .buttons import active_mask, active_tool, button


def _label(layout, ctx, en, zh, icon='NONE'):
    layout.label(text=t(ctx, en, zh), icon=icon, translate=False)


def _section(layout, ctx, key, en, zh, *, closed=True):
    heading, body = layout.panel('AxisMeld_UV_' + key, default_closed=closed)
    _label(heading, ctx, en, zh)
    return body


_SHORT = {
    'grid_shell': ('Grid Shell', '栅格壳'), 'nonoverlap': ('No Overlap', '非重叠'),
    'boundary': ('UV Borders', '纹理边界'), 'stack_orient': ('Stack + Orient', '堆叠和定向'),
    'orient_edge': ('Orient to Edge', '定向到边'), 'invert_pin': ('Invert Pins', '反转固定'),
    'contour': ('Contour', '轮廓拉伸'), 'optimize_tool': ('Relax Tool', '优化工具'),
}


def _pairs(layout, ctx, rows):
    col = layout.column(align=True)
    narrow = ctx.region.width < 245 * ctx.preferences.system.ui_scale
    for keys in rows:
        row = col if narrow else col.row(align=True)
        for key in keys:
            name = t(ctx, *_SHORT[key]) if key in _SHORT else None
            button(row, ctx, key, text=name)


def _field(layout, ctx, fields, prop, en, zh):
    row = layout.split(factor=.56, align=True)
    _label(row, ctx, en, zh)
    row.prop(fields, prop, text='')


def _axes(layout, ctx, fields, option, key, en, zh):
    row = layout.row(align=True)
    button(row, ctx, key, text=t(ctx, en, zh))
    row.prop(fields, option, text='')


def _selection(layout, ctx, fields):
    ts = ctx.tool_settings
    mesh = ctx.edit_object.data if ctx.mode == 'EDIT_MESH' else None
    row = layout.row(align=True)
    row.scale_y = 1.6
    row.scale_x = 1.85
    row.alignment = 'CENTER'
    selected = active_mask(ts)
    for key in uv.MASKS:
        if key == 'uv':
            row.separator(factor=.6)
        button(row, ctx, key, text='', pressed=key == selected)
    if mesh:
        row = layout.row()
        row.alignment = 'CENTER'
        objects = ctx.objects_in_mode_unique_data
        if ts.use_uv_select_sync and selected != 'island':
            count = sum(getattr(obj.data, 'total_' + ('vert' if selected == 'vertex' else selected) + '_sel')
                        for obj in objects)
            kind = t(ctx, *uv.TOOLKIT_ACTIONS[selected][:2])
            summary = t(ctx, f'{kind} selection · {count}', f'已选择 {count} 个{kind}')
        else:
            name = mesh.uv_layers.active.name if mesh.uv_layers.active else '—'
            summary = t(ctx, f'Objects · {len(objects)}   {name}', f'对象 · {len(objects)}   {name}')
        row.label(text=summary, translate=False)
    tools = layout.column(align=True)
    method = active_tool(ctx)
    for key in ('pick', 'drag', 'tweak'):
        button(tools, ctx, key, icon='RADIOBUT_ON' if method == key else 'RADIOBUT_OFF', pressed=method == key)
    col = layout.column(align=True)
    row = col.row(align=True)
    _field(row, ctx, fields, 'symmetry', 'Symmetry', '对称')
    button(row, ctx, 'symmetry_select', text='')
    row = col.row(align=True)
    _field(row, ctx, fields, 'limit', 'Select Constraint', '选择约束')
    button(row, ctx, 'constraint', text='')
    _field(col, ctx, fields, 'axis', 'Move Constraint', '变换约束')
    row = layout.row(align=True)
    for key in ('all', 'none', 'inverse'):
        button(row, ctx, key, icon='NONE')
    row = layout.row(align=True)
    row.alignment = 'CENTER'
    row.scale_x = 1.5
    for key in ('loop_shrink', 'loop_grow', 'grow', 'shrink'):
        button(row, ctx, key, text='')
    body = _section(layout, ctx, 'pinning', 'Pinning', '固定')
    if body:
        _pairs(body, ctx, (('pin', 'pin_tool'), ('invert_pin', 'pinned'), ('unpin', 'unpin_all')))
    body = _section(layout, ctx, 'select_by_type', 'Select By Type', '按类型选择')
    if body:
        _pairs(body, ctx, uv.SELECTION_TYPES)
        _pairs(body, ctx, (('shell', 'bounded'),))
    body = _section(layout, ctx, 'soft', 'Soft Selection', '软选择')
    if body:
        body.prop(ts, 'use_proportional_edit', text=t(ctx, 'Soft Selection', '软选择'), translate=False)
        col = body.column(align=True)
        col.enabled = ts.use_proportional_edit
        col.prop(ts, 'proportional_edit_falloff', text='')
        col.prop(ts, 'proportional_size', text=t(ctx, 'Radius', '半径'), translate=False)
        col.prop(ts, 'use_proportional_connected', text=t(ctx, 'Connected', '仅相连'), translate=False)


def _region(layout, fields, prefix):
    for coord in ('u', 'v'):
        row = layout.row(align=True)
        row.label(text=coord.upper(), translate=False)
        for i in (0, 1):
            row.prop(fields, prefix + '_' + coord, text='', index=i)


def _nine(layout, ctx, fields, *, is_pivot):
    split = layout.split(factor=.48)
    grid = split.column(align=True)
    for y in (2, 1, 0):
        row = grid.row(align=True)
        for x in range(3):
            index = y * 3 + x
            if is_pivot:
                icon = 'RADIOBUT_ON' if fields.pivot == index else 'RADIOBUT_OFF'
                button(row, ctx, 'pivot', text='', icon=icon, value=index)
            else:
                button(row, ctx, 'snap', text='', value=index)
    col = split.column(align=True)
    if is_pivot:
        col.prop(fields, 'pivot_region', text=t(ctx, 'UV Region', 'UV 区域'), translate=False)
        col = col.column(align=True)
        col.enabled = fields.pivot_region
    _region(col, fields, 'region' if is_pivot else 'snap')


def _step(layout, ctx, fields, key):
    row = layout.row(align=True)
    _label(row, ctx, 'Step Snap', '步长捕捉')
    row.prop(fields, key + '_snap', text='')
    cell = row.row(align=True)
    cell.enabled = getattr(fields, key + '_snap') != 'OFF'
    cell.prop(fields, key + '_increment', text='')


def _arrows(layout, ctx, fields, *, nudge):
    key, prop = ('nudge', 'move_step') if nudge else ('distribute', 'gap')
    col = layout.column(align=True)
    row = col.row(align=True)
    row.alignment = 'CENTER'
    button(row, ctx, key, text='', value=2, icon='TRIA_UP')
    row = col.row(align=True)
    button(row, ctx, key, text='', value=-1, icon='TRIA_LEFT')
    row.prop(fields, prop, text='')
    button(row, ctx, key, text='', value=1, icon='TRIA_RIGHT')
    row = col.row(align=True)
    row.alignment = 'CENTER'
    button(row, ctx, key, text='', value=-2, icon='TRIA_DOWN')


def _transform(layout, ctx, fields):
    _label(layout, ctx, 'Pivot', '枢轴')
    _nine(layout, ctx, fields, is_pivot=True)
    _pairs(layout, ctx, (('edit_pivot', 'reset_pivot'),))
    layout.separator()
    row = layout.split(factor=.44)
    col = row.column(align=True)
    for i, axis in enumerate('UV'):
        col.prop(fields, 'position', text=axis, index=i)
    controls = col.row(align=True)
    button(controls, ctx, 'get_position', text='')
    button(controls, ctx, 'move', icon='NONE')
    col.prop(fields, 'absolute', text=t(ctx, 'Absolute', '绝对'), translate=False)
    _arrows(row, ctx, fields, nudge=True)
    _step(layout, ctx, fields, 'move')
    layout.prop(fields, 'keep_spacing', text=t(ctx, 'Retain Component Spacing', '保留组件间距'), translate=False)
    row = layout.row(align=True)
    _label(row, ctx, 'Distribute', '分布')
    for axis in 'UV':
        button(row, ctx, 'distribute_' + axis.lower(), text=axis, icon='NONE')
    body = _section(layout, ctx, 'tools', 'Tools', '工具')
    if body:
        _pairs(body, ctx, (('grab', 'lattice'), ('pinch', 'smear'), ('mirror',)))
    row = layout.row(align=True)
    row.prop(fields, 'angle', text=t(ctx, 'Rotate', '旋转'), translate=False)
    button(row, ctx, 'rotate_left', text='')
    button(row, ctx, 'rotate_right', text='')
    _step(layout, ctx, fields, 'angle')
    layout.separator()
    row = layout.row(align=True)
    _label(row, ctx, 'Scale', '缩放')
    row.prop(fields, 'scale', text='')
    for i, axis in enumerate(('', 'U', 'V')):
        button(row, ctx, 'scale', text=axis, value=i, icon='NONE' if i else 'FULLSCREEN_ENTER')
    _step(layout, ctx, fields, 'scale')
    layout.prop(fields, 'prevent_negative', text=t(ctx, 'Prevent Negative Scale', '防止负比例'), translate=False)
    row = layout.row(align=True)
    _label(row, ctx, 'Flip', '翻转')
    button(row, ctx, 'flip_u', text='U')
    button(row, ctx, 'flip_v', text='V')
    _label(layout, ctx, 'Texel Density (px/unit)', 'Texel 密度 (px/单位)')
    row = layout.row(align=True)
    button(row, ctx, 'density_get', icon='NONE')
    row.prop(fields, 'density', text='')
    button(row, ctx, 'density_set', icon='NONE')
    layout.prop(fields, 'texture_size', text=t(ctx, 'Map Size', '贴图大小'), translate=False)


def _create(layout, ctx, fields):
    _pairs(layout, ctx, uv.PROJECTIONS)


def _cut_sew(layout, ctx, fields):
    row = layout.row(align=True)
    button(row, ctx, 'auto_seams')
    row.prop(fields, 'seam_angle', text='°')
    _pairs(layout, ctx, (('split', 'cut_brush'), ('create_shell', 'grid_shell'), ('sew', 'sew_tool')))
    split = layout.split(factor=.49, align=True)
    button(split, ctx, 'join', icon='NONE')
    row = split.row(align=True)
    button(row, ctx, 'sew_ab', icon='NONE')
    button(row, ctx, 'sew_ba', icon='NONE')
    layout.separator(factor=.6)
    _pairs(layout, ctx, (('mark', 'clear'), ('separate', 'move_sew'), ('cut', 'stitch')))
    _field(layout, ctx, fields, 'cut_gap', 'Cut Gap', '剪切间距')
    if ctx.tool_settings.uv_sticky_select_mode == 'SHARED_VERTEX':
        _label(layout, ctx, 'Rip needs separate UVs', '撕开需关闭共享顶点粘连', icon='INFO')


def _direction(layout, ctx, key, en, zh):
    row = layout.row(align=True)
    _label(row, ctx, en, zh)
    for axis in 'UV':
        button(row, ctx, key + '_' + axis.lower(), text=axis, icon='NONE')


def _unfold(layout, ctx, fields):
    _pairs(layout, ctx, (('optimize', 'optimize_tool'), ('unfold', 'unfold_tool')))
    _direction(layout, ctx, 'unfold', 'Unfold Along', '展开方向')
    row = layout.row(align=True)
    button(row, ctx, 'straight_uv')
    row.prop(fields, 'tolerance', text='')
    row.prop(fields, 'straight_axis', text='')
    button(layout, ctx, 'straight_shell')
    layout.separator(factor=.6)
    _pairs(layout, ctx, (('angle', 'conformal'), ('stretch',)))


def _align(layout, ctx, fields):
    row = layout.row(align=True)
    _label(row, ctx, 'Align', '对齐')
    for key in ('left', 'mean_u', 'right', 'top', 'mean_v', 'bottom'):
        button(row, ctx, key, text='')
    button(layout, ctx, 'straight')
    layout.separator()
    _label(layout, ctx, 'Snap', '捕捉')
    _nine(layout, ctx, fields, is_pivot=False)
    row = layout.row(align=True)
    button(row, ctx, 'snap_pair')
    button(row, ctx, 'snap_ab', text='AB', icon='NONE')
    button(row, ctx, 'snap_ba', text='BA', icon='NONE')
    button(layout, ctx, 'snap_stack')
    row = layout.row(align=True)
    button(row, ctx, 'match_grid')
    if ctx.space_data.uv_editor.grid_shape_source == 'DYNAMIC':
        row.prop(fields, 'grid_steps', text='')
    row = layout.row(align=True)
    button(row, ctx, 'match_uvs')
    row.prop(fields, 'match_distance', text='')
    _axes(layout, ctx, fields, 'normalize_axis', 'normalize', 'Normalize', '归一化')
    if fields.normalize_axis == 'BOTH':
        layout.prop(fields, 'fill_square', text=t(ctx, 'Fill Square', '填满正方形'), translate=False)


def _arrange(layout, ctx, fields):
    row = layout.row(align=True)
    _label(row, ctx, 'Distribute', '分布')
    _arrows(row, ctx, fields, nudge=False)
    button(row, ctx, 'target', icon='NONE')
    _pairs(layout, ctx, uv.LAYOUT_PAIRS)
    row = layout.row(align=True)
    button(row, ctx, 'measure')
    row.prop(fields, 'measure_mode', text='')
    row = layout.row()
    row.enabled = False
    row.prop(fields, 'distance', text='')
    button(layout, ctx, 'layout')
    _direction(layout, ctx, 'layout', 'Layout Along', '排布方向')
    layout.separator(factor=.6)
    _pairs(layout, ctx, (('average', 'pack'), ('pixels',)))


def _sets(layout, ctx, fields):
    obj = ctx.active_object
    if not obj or obj.type != 'MESH':
        _label(layout, ctx, 'Select a mesh', '请选中网格', icon='INFO')
        return
    layers = obj.data.uv_layers
    row = layout.row(align=True)
    row.alignment = 'RIGHT'
    button(row, ctx, 'new_set', text='')
    row.menu('IMAGE_MT_axismeld_uv_copy_sets', text='', icon='COPYDOWN')
    button(row, ctx, 'duplicate_set', text='')
    button(row, ctx, 'propagate', text='')
    button(row, ctx, 'remove_set', text='')
    split = layout.split(factor=.44)
    meshes = split.column(align=True)
    _label(meshes, ctx, 'Objects', '对象')
    for i, item in enumerate(sets.objects(ctx)):
        button(meshes, ctx, 'active_mesh', text=item.name, value=i, pressed=item == obj, icon='NONE')
    column = split.column(align=True)
    _label(column, ctx, 'UV Sets', 'UV 集')
    for i, layer in enumerate(layers):
        row = column.row(align=True)
        button(row, ctx, 'active_set', text=layer.name, pressed=i == layers.active_index, value=i, icon='NONE')
        row.prop(layer, 'active_render', text='', icon='RESTRICT_RENDER_OFF')
    if layers.active:
        layout.prop(layers.active, 'name', text=t(ctx, 'Name', '名称'), translate=False)
    row = layout.row(align=True)
    for key in ('instance', 'select_instances'):
        button(row, ctx, key, text='')
    row.separator_spacer()
    row.menu('IMAGE_MT_axismeld_uv_links', text='', icon='MATERIAL_DATA')
    button(row, ctx, 'auto_load', text='', pressed=fields.auto_load)
    button(row, ctx, 'snapshot', text='')
    if ctx.mode != 'OBJECT':
        _label(layout, ctx, 'Instances in Object Mode', '实例和传播请在物体模式使用', icon='INFO')


_DRAW = {'selection': _selection, 'transform': _transform, 'create': _create, 'cut_sew': _cut_sew,
         'unfold': _unfold, 'align': _align, 'arrange': _arrange, 'sets': _sets}


class IMAGE_PT_axismeld_uv_tools(Panel):
    bl_label = 'UV Toolkit'
    bl_translation_context = 'AxisMeldUV'
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = 'UV Toolkit'
    bl_options = {'HIDE_HEADER'}
    bl_ui_units_x = 16

    @classmethod
    def poll(cls, context):
        return in_editor(context)

    def draw(self, context):
        layout = self.layout
        layout.use_property_decorate = False
        fields = context.window_manager.axismeld_uv_fields
        title = layout.row(align=True)
        _label(title, context, 'UV Toolkit', 'UV 工具包', icon='UV')
        title.menu('IMAGE_MT_axismeld_uv_view', text=t(context, 'Options', '选项'), translate=False)
        button(title, context, 'help', text='')
        reason = unavailable(context)
        if reason:
            layout.label(text=reason, icon='INFO', translate=False)
            obj = context.active_object
            if context.mode == 'OBJECT' and obj and obj.type == 'MESH':
                layout.operator('object.mode_set', text=t(context, 'Enter Edit Mode', '进入编辑模式'),
                                icon='EDITMODE_HLT', translate=False).mode = 'EDIT'
            if (context.mode == 'EDIT_MESH' and context.edit_object and
                    len(context.objects_in_mode_unique_data) == 1 and
                    context.edit_object.data.uv_layers.active is None):
                button(layout, context, 'new_set')
        for key, (en, zh) in uv.SECTIONS.items():
            body = _section(layout, context, key, en, zh, closed=key != 'selection')
            if body:
                body.enabled = not reason or key == 'sets'
                _DRAW[key](body, context, fields)
