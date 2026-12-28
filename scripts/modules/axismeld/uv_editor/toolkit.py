# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Scrollable tool list above an independent, collapsible UV Set editor."""
import bpy
from bpy.types import Panel, UIList

from axismeld.workflows import uv
from . import in_editor, materials, pivot as uv_pivot, sets, translate as t, unavailable
from .buttons import active_mask, active_tool, button


def _label(layout, ctx, en, zh, icon='NONE'):
    layout.label(text=t(ctx, en, zh), icon=icon, translate=False)


_SHORT = {
    'grid_shell': ('Grid Shell', '栅格壳'), 'nonoverlap': ('No Overlap', '非重叠'),
    'boundary': ('UV Borders', '纹理边界'), 'stack_orient': ('Stack+Orient', '堆叠和定向'),
    'orient_edge': ('To Edges', '定向到边'), 'invert_pin': ('Invert Pins', '反转固定'),
    'contour': ('Contour', '轮廓拉伸'), 'optimize_tool': ('Relax Tool', '优化工具'),
    'unstack': ('Unstack', '取消堆叠壳'), 'move_sew': ('Move + Sew', '移动并缝合'),
    'create_shell': ('Create Shell', '创建壳'), 'randomize': ('Randomize', '随机排列'),
}


def _buttons(row, ctx, fields, *keys):
    for key in keys:
        name = t(ctx, *_SHORT[key]) if key in _SHORT else None
        small = ctx.region.width < 320 * ctx.preferences.system.ui_scale
        icon = 'NONE' if small and key in {'stack_orient', 'move_sew', 'to_border', 'uv_seams'} else None
        button(row, ctx, key, text=name, icon=icon)


def _prop(row, ctx, fields, key, en, zh):
    row.prop(fields, key, text=t(ctx, en, zh), translate=False)


def _field(row, ctx, fields, key, en, zh, action=None):
    if ctx.region.width < 320 * ctx.preferences.system.ui_scale:
        en = {'limit': 'Select Filter', 'axis': 'Move Axis'}.get(key, en)
    cell = row.split(factor=.55, align=True)
    _label(cell, ctx, en, zh)
    cell.prop(fields, key, text='')
    if action:
        button(row, ctx, action, text='')


def _masks(row, ctx, fields):
    row.alignment = 'CENTER'
    row.scale_x = 1.65
    selected = active_mask(ctx.tool_settings)
    for key in uv.MASKS:
        if key == 'uv':
            row.separator(factor=.5)
        button(row, ctx, key, text='', pressed=key == selected)


def _counts(row, ctx, fields):
    if ctx.mode != 'EDIT_MESH':
        return
    selected = active_mask(ctx.tool_settings)
    component = {'island': 'face', 'uv': 'vertex'}.get(selected, selected)
    suffix = 'vert' if component == 'vertex' else component
    count = sum(getattr(obj.data, 'total_' + suffix + '_sel') for obj in ctx.objects_in_mode_unique_data)
    kind = t(ctx, *uv.TOOLKIT_ACTIONS[component][:2])
    row.alignment = 'CENTER'
    if ctx.tool_settings.use_uv_select_sync:
        _label(row, ctx, f'3D Sync · {kind} · {count}', f'3D 同步 · {kind} · {count}')
    else:
        _label(row, ctx, 'UV selection', 'UV 选择')


def _pick(row, ctx, fields, key):
    pressed = active_tool(ctx) == key
    button(row, ctx, key, icon='RADIOBUT_ON' if pressed else 'RADIOBUT_OFF', pressed=pressed)


def _select(row, ctx, fields):
    for key in ('all', 'none', 'inverse'):
        button(row, ctx, key, icon='NONE')


def _grow(row, ctx, fields):
    row.alignment = 'CENTER'
    row.scale_x = 1.5
    for key in ('loop_shrink', 'loop_grow', 'grow', 'shrink'):
        button(row, ctx, key, text='')


def _soft(row, ctx, fields, key, en, zh):
    row.enabled = key == 'use_proportional_edit' or ctx.tool_settings.use_proportional_edit
    row.prop(ctx.tool_settings, key, text=t(ctx, en, zh), translate=False)


def _grid(row, ctx, fields, key, y):
    split = row.split(factor=.44, align=True)
    grid = split.row(align=True)
    pivot = key == 'pivot'
    if pivot:
        active, _ = uv_pivot.info(ctx)
        if active == uv_pivot.INACTIVE:
            active = uv_pivot.CENTER
    for x in range(3):
        index = y * 3 + x
        icon = ('RADIOBUT_ON' if active == index else 'RADIOBUT_OFF') if pivot else 'CHECKBOX_DEHLT'
        button(grid, ctx, key, text='', icon=icon, value=index)
    cell = split.row(align=True)
    if y == 2:
        if pivot:
            _prop(cell, ctx, fields, 'pivot_region', 'Region', 'UV 区域')
        else:
            _label(cell, ctx, 'Snap', '捕捉')
        return
    cell.enabled = not pivot or fields.pivot_region
    axis = 'u' if y else 'v'
    cell.label(text=axis.upper(), translate=False)
    for i in (0, 1):
        cell.prop(fields, ('region_' if pivot else 'snap_') + axis, text='', index=i)


def _step(row, ctx, fields, key):
    _label(row, ctx, 'Snap', '步长捕捉')
    row.prop(fields, key + '_snap', text='')
    cell = row.row(align=True)
    cell.enabled = getattr(fields, key + '_snap') != 'OFF'
    cell.prop(fields, key + '_increment', text='')


def _arrows(row, ctx, fields, key, y):
    nudge = key == 'nudge'
    if nudge:
        split = row.split(factor=.46, align=True)
        cell = split.row(align=True)
        if y:
            cell.prop(fields, 'position', text='U' if y > 0 else 'V', index=0 if y > 0 else 1)
        else:
            button(cell, ctx, 'get_position', text='')
            button(cell, ctx, 'move', icon='NONE')
        row = split.row(align=True)
    if y:
        row.alignment = 'LEFT'
        if not nudge:
            row.separator(factor=3.8)
        else:
            row.separator(factor=3.2)
        button(row, ctx, key, text='', value=y, icon='TRIA_UP' if y > 0 else 'TRIA_DOWN')
    else:
        button(row, ctx, key, text='', value=-1, icon='TRIA_LEFT')
        row.prop(fields, 'move_step' if nudge else 'gap', text='')
        button(row, ctx, key, text='', value=1, icon='TRIA_RIGHT')
        if not nudge:
            button(row, ctx, 'target', icon='NONE')


def _direction(row, ctx, fields, key, en, zh):
    _label(row, ctx, en, zh)
    for axis in 'UV':
        button(row, ctx, key + '_' + axis.lower(), text=axis, icon='NONE')


def _rotate(row, ctx, fields):
    _prop(row, ctx, fields, 'angle', 'Rotate', '旋转')
    button(row, ctx, 'rotate_left', text='')
    button(row, ctx, 'rotate_right', text='')


def _scale(row, ctx, fields):
    _label(row, ctx, 'Scale', '缩放')
    row.prop(fields, 'scale', text='')
    for i, axis in enumerate(('', 'U', 'V')):
        button(row, ctx, 'scale', text=axis, value=i, icon='NONE' if i else 'FULLSCREEN_ENTER')


def _density(row, ctx, fields):
    button(row, ctx, 'density_get', icon='NONE')
    row.prop(fields, 'density', text='')
    button(row, ctx, 'density_set', icon='NONE')


def _title(row, ctx, fields, en, zh):
    _label(row, ctx, en, zh)


def _cut(row, ctx, fields):
    button(row, ctx, 'auto_seams')
    row.prop(fields, 'seam_angle', text='°')


def _sides(row, ctx, fields, key, a, b):
    split = row.split(factor=.66, align=True)
    button(split, ctx, key)
    sides = split.row(align=True)
    button(sides, ctx, a, text='AB', icon='NONE')
    button(sides, ctx, b, text='BA', icon='NONE')


def _straight(row, ctx, fields):
    button(row, ctx, 'straight_uv', text=t(ctx, 'Straighten', '拉直'))
    row.prop(fields, 'tolerance', text='')
    row.prop(fields, 'straight_axis', text='')


def _align(row, ctx, fields):
    _label(row, ctx, 'Align', '对齐')
    for key in ('left', 'mean_u', 'right', 'top', 'mean_v', 'bottom'):
        button(row, ctx, key, text='')


def _linear(row, ctx, fields):
    button(row, ctx, 'straight', icon='NONE')
    row.operator_context = 'INVOKE_REGION_WIN'
    row.operator('uv.axismeld_uv_straight_chain', text=t(ctx, 'Straighten Chain', '拉直边链'), translate=False)


def _rectangle(row, ctx, fields):
    _label(row, ctx, 'Long Side', '长边')
    row.prop(fields, 'rect_axis', text='')
    row.prop(fields, 'rect_spacing', text='')


def _option(row, ctx, fields, key, prop):
    button(row, ctx, key)
    if key != 'match_grid' or ctx.space_data.uv_editor.grid_shape_source == 'DYNAMIC':
        row.prop(fields, prop, text='')


def _distance(row, ctx, fields):
    row.enabled = False
    row.prop(fields, 'distance', text='')


# Each native list row draws real controls. Collapsing a group changes the
# filter, not the scroll region or the position of the UV Set editor.
_HEADINGS = {
    **uv.SECTIONS,
    'pinning': ('Pinning', '固定'), 'select_by_type': ('Select By Type', '按类型选择'),
    'soft': ('Soft Selection', '软选择'), 'tools': ('Tools', '工具'),
}
_GROUPS = tuple(key for key in _HEADINGS if key != 'sets') + ('sets',)


def _heading(row, ctx, fields, key):
    index = _GROUPS.index(key)
    row.alignment = 'LEFT'
    if key not in uv.SECTIONS:
        row.separator(factor=.6)
    row.prop(fields, 'expanded', index=index, text=t(ctx, *_HEADINGS[key]), translate=False,
             icon='TRIA_DOWN' if fields.expanded[index] else 'TRIA_RIGHT', emboss=False)


def _pairs(rows):
    return tuple((_buttons, *pair) for pair in rows)


def _group(name, *rows, parent=None):
    yield parent, _heading, (name,)
    for fn, *args in rows:
        yield name, fn, tuple(args)


_ROWS = (
    *_group('selection', (_masks,), (_counts,), (_pick, 'pick'), (_pick, 'drag'), (_pick, 'tweak'),
            (_field, 'symmetry', 'Symmetry', '对称', 'symmetry_select'),
            (_field, 'limit', 'Select Constraint', '选择约束', 'constraint'),
            (_field, 'axis', 'Move Constraint', '变换约束'), (_select,), (_grow,)),
    *_group('pinning', *_pairs((('pin', 'pin_tool'), ('invert_pin', 'pinned'), ('unpin', 'unpin_all'))),
            parent='selection'),
    *_group('select_by_type', *_pairs(uv.SELECTION_TYPES), (_buttons, 'shell', 'uv_seams'), parent='selection'),
    *_group('soft', (_soft, 'use_proportional_edit', 'Soft Selection', '软选择'),
            (_soft, 'proportional_edit_falloff', '', ''), (_soft, 'proportional_size', 'Radius', '半径'),
            (_soft, 'use_proportional_connected', 'Connected', '仅相连'),
            (_field, 'soft_power', 'Falloff Power', '衰减指数'), (_buttons, 'reset_soft'), parent='selection'),
    *_group('transform', (_title, 'Pivot', '枢轴'), *((_grid, 'pivot', y) for y in (2, 1, 0)),
            (_buttons, 'edit_pivot', 'reset_pivot'), *((_arrows, 'nudge', y) for y in (2, 0, -2)),
            (_prop, 'absolute', 'Absolute', '绝对'), (_step, 'move'),
            (_prop, 'keep_spacing', 'Retain Component Spacing', '保留组件间距'),
            (_direction, 'distribute', 'Distribute', '分布')),
    *_group('tools', *_pairs((('grab', 'lattice'), ('pinch', 'smear'), ('symmetry_brush', 'mirror'),
                                ('smooth', 'smudge'), ('move_shell',))), parent='transform'),
    ('transform', _rotate, ()), ('transform', _step, ('angle',)), ('transform', _scale, ()),
    ('transform', _step, ('scale',)), ('transform', _prop, ('prevent_negative', 'Prevent Negative Scale', '防止负比例')),
    ('transform', _direction, ('flip', 'Flip', '翻转')),
    ('transform', _title, ('Texel Density (px/unit)', 'Texel 密度 (px/单位)')), ('transform', _density, ()),
    ('transform', _prop, ('texture_size', 'Map Size', '贴图大小')),
    *_group('create', *_pairs(uv.PROJECTIONS)),
    *_group('cut_sew', (_cut,), *_pairs((('split', 'cut_brush'), ('create_shell', 'grid_shell'), ('sew', 'sew_tool'))),
            (_sides, 'join', 'sew_ab', 'sew_ba'), (_buttons, 'uv_seams', 'to_border'),
            (_buttons, 'separate', 'move_sew'), (_buttons, 'cut', 'stitch'),
            (_prop, 'show_uv_seams', 'Show UV Seams in 3D', '在 3D 视图显示 UV 接缝'),
            (_field, 'cut_gap', 'Cut Gap', '剪切间距')),
    *_group('unfold', (_buttons, 'optimize', 'optimize_tool'), (_buttons, 'unfold', 'unfold_tool'),
            (_direction, 'unfold', 'Unfold Along', '展开方向'), (_straight,), (_buttons, 'straight_shell'),
            (_buttons, 'follow_quads'), (_buttons, 'angle', 'conformal'), (_buttons, 'stretch')),
    *_group('align', (_align,), (_linear,), (_buttons, 'rectangularize'), (_rectangle,),
            (_prop, 'rect_corners', 'Use 4 Selected Corners', '使用选中的 4 个角点'),
            *((_grid, 'snap', y) for y in (2, 1, 0)), (_sides, 'snap_pair', 'snap_ab', 'snap_ba'),
            (_buttons, 'snap_stack'), (_option, 'match_grid', 'grid_steps'), (_option, 'match_uvs', 'match_distance'),
            (_option, 'normalize', 'normalize_axis'), (_prop, 'fill_square', 'Fill Square', '填满正方形')),
    *_group('arrange', (_title, 'Distribute', '分布'), *((_arrows, 'distribute', y) for y in (2, 0, -2)),
            *_pairs(uv.LAYOUT_PAIRS), (_option, 'measure', 'measure_mode'), (_distance,),
            (_buttons, 'layout'), (_direction, 'layout', 'Layout Along', '排布方向'),
            (_buttons, 'average', 'pack'), (_buttons, 'pixels'), (_buttons, 'lightmap')),
)


def _fill_rows():
    fields = bpy.context.window_manager.axismeld_uv_fields
    if len(fields.tool_rows) > len(_ROWS):
        fields.tool_rows.clear()
    for _ in range(len(fields.tool_rows), len(_ROWS)):
        fields.tool_rows.add()
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.ui_type == 'UV':
                area.tag_redraw()


def clear():
    if bpy.app.timers.is_registered(_fill_rows):
        bpy.app.timers.unregister(_fill_rows)


def _visible_rows(fields):
    open_groups = {k for k, value in zip(_GROUPS, fields.expanded) if value}
    for key, fn, args in _ROWS:
        if key and key not in open_groups:
            if fn == _heading:
                open_groups.discard(args[0])
            continue
        if fn == _prop and args[0] == 'fill_square' and fields.normalize_axis != 'BOTH':
            continue
        yield fn, args


class AXISMELD_UL_uv_tools(UIList):
    # template_list draws synchronously. Count the rows the native grip
    # actually exposes, so dragging the divider trades space between the two
    # regions. No RNA writes during drawing, no retained screen references.
    _rows = ()
    _drawn = 0

    @classmethod
    def draw_tools(cls, layout, fields, upper, lower):
        rows = tuple(_visible_rows(fields))
        padding = max(0, upper + lower - 2 - len(rows))
        cls._rows = rows + (None,) * padding
        cls._drawn = 0
        try:
            layout.template_list(cls.__name__, 'tools', fields, 'tool_rows', fields, 'tool_index',
                                 rows=3, maxrows=upper, sort_lock=True)
            return max(2, upper + lower - cls._drawn)
        finally:
            cls._rows = ()

    def filter_items(self, context, data, propname):
        return [self.bitflag_filter_item if i < len(self._rows) else 0 for i in range(len(_ROWS))], []

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        type(self)._drawn += 1
        entry = self._rows[index] if index < len(self._rows) else None
        if entry is None:
            return
        fn, args = entry
        row = layout.row(align=True)
        if fn != _heading:
            row.enabled = unavailable(context) is None
        fn(row, context, data, *args)

    def draw_filter(self, context, layout):
        pass


class AXISMELD_UL_uv_objects(UIList):
    def filter_items(self, context, data, propname):
        selected = set(sets.objects(context))
        return [self.bitflag_filter_item if obj in selected else 0 for obj in data.objects], []

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        obj = context.active_object
        row = layout.row(align=True)
        if item != obj:
            row.emboss = 'NONE_OR_STATUS'
        button(row, context, 'active_mesh', text=item.name, value=sets.objects(context).index(item),
               pressed=item == obj, icon='NONE')

    def draw_filter(self, context, layout):
        pass


class AXISMELD_UL_uv_layers(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.emboss = 'NONE_OR_STATUS'
        button(row, context, 'active_set', text=item.name, value=index, icon='NONE')
        icon = 'RESTRICT_RENDER_OFF' if item.active_render else 'RESTRICT_RENDER_ON'
        row.prop(item, 'active_render', text='', icon=icon)

    def draw_filter(self, context, layout):
        pass


def _sets(layout, ctx, fields, *, rows=0):
    obj = ctx.active_object
    if not obj or obj.type != 'MESH':
        _label(layout, ctx, 'Select a mesh', '请选中网格', icon='INFO')
        return
    layers = obj.data.uv_layers
    row = layout.row(align=True)
    row.alignment = 'CENTER'
    button(row, ctx, 'new_set', text='')
    if ctx.space_data.type == 'IMAGE_EDITOR':
        button(row, ctx, 'copy_layer', text='')
        button(row, ctx, 'paste_layer', text='')
    button(row, ctx, 'duplicate_set', text='')
    button(row, ctx, 'rename_set', text='')
    button(row, ctx, 'propagate', text='')
    row.separator(factor=.5)
    button(row, ctx, 'move_set_up', text='')
    button(row, ctx, 'move_set_down', text='')
    button(row, ctx, 'remove_set', text='')
    split = layout.split(factor=.46, align=True)
    meshes = split.column(align=True)
    _label(meshes, ctx, 'Object', '对象')
    column = split.column(align=True)
    _label(column, ctx, 'UV Set', 'UV 集')
    if rows:
        meshes.template_list('AXISMELD_UL_uv_objects', 'objects', ctx.scene, 'objects', fields, 'object_index',
                             rows=rows, maxrows=rows, sort_lock=True)
        column.template_list('AXISMELD_UL_uv_layers', 'sets', obj.data, 'uv_layers', layers, 'active_index',
                             rows=rows, maxrows=rows, sort_lock=True)
    else:
        for i, item in enumerate(sets.objects(ctx)):
            button(meshes, ctx, 'active_mesh', text=item.name, value=i, pressed=item == obj, icon='NONE')
        for i, layer in enumerate(layers):
            row = column.row(align=True)
            button(row, ctx, 'active_set', text=layer.name, pressed=i == layers.active_index, value=i, icon='NONE')
            row.prop(layer, 'active_render', text='', icon='RESTRICT_RENDER_OFF')
        if layers.active and layers.active_index == 0:
            _label(layout, ctx, 'First set protected', '首个 UV 集受保护', icon='LOCKED')
    if ctx.space_data.type == 'VIEW_3D':
        return
    row = layout.row(align=True)
    for key in ('share_instances', 'select_instances'):
        button(row, ctx, key, text='')
    row.separator(factor=1.2)
    row.menu('IMAGE_MT_axismeld_uv_links', text='', icon='UV_DATA')
    row.menu('IMAGE_MT_axismeld_uv_texture_links', text='', icon='MATERIAL_DATA')
    button(row, ctx, 'auto_load', text='', pressed=fields.auto_load)
    button(row, ctx, 'snapshot', text='')
    if not rows and ctx.mode != 'OBJECT':
        _label(layout, ctx, 'Instances in Object Mode', '实例和传播请在物体模式使用', icon='INFO')


def _materials(layout, ctx, fields):
    obj = ctx.active_object
    if not obj or obj.type != 'MESH':
        _label(layout, ctx, 'Select a mesh', '请选中网格', icon='INFO')
        return
    slots = obj.material_slots
    row = layout.row(align=True)
    picker = row.row(align=True)
    picker.enabled = bool(slots)
    picker.menu('IMAGE_MT_axismeld_uv_materials', icon='MATERIAL',
                text=materials.slot_name(ctx, obj, fields.select_id - 1), translate=False)
    if not slots:
        _label(layout, ctx, 'Add a slot in Material Properties', '请在材质属性中添加材质槽', icon='INFO')
    if ctx.mode != 'EDIT_MESH':
        _label(layout, ctx, 'Edit Mode for face IDs', '编辑模式可选面与指定 ID', icon='INFO')
        return
    if len(ctx.objects_in_mode_unique_data) > 1:
        _label(layout, ctx, 'Same ID on each mesh', '按各网格的相同槽号操作', icon='INFO')
    body = layout.column(align=True)
    body.enabled = unavailable(ctx) is None and (bool(slots) or len(ctx.objects_in_mode_unique_data) > 1)
    row = body.row(align=True)
    row.prop(fields, 'select_id', text=t(ctx, 'Select ID', '选择 ID'), translate=False)
    button(row, ctx, 'mat_pick', text='')
    row = body.row(align=True)
    button(row, ctx, 'mat_shells')
    button(row, ctx, 'mat_faces')
    body.prop(fields, 'clear_mat_selection', text=t(ctx, 'Clear Selection', '清除原选择'), translate=False)
    body.separator(factor=.5)
    row = body.row(align=True)
    row.prop(fields, 'assign_id', text='ID', translate=False)
    button(row, ctx, 'mat_assign')
    if fields.assign_id > len(slots) and slots:
        _label(layout, ctx, 'Missing target slot', '请先添加目标材质槽', icon='INFO')


class _Manager:
    bl_translation_context = 'AxisMeldUV'
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'HEADER'
    bl_ui_units_x = 18

    @classmethod
    def poll(cls, context):
        return in_editor(context)

    def draw(self, context):
        layout = self.layout
        layout.use_property_decorate = False
        _label(layout, context, *self.title)
        self.draw_content(layout, context, context.window_manager.axismeld_uv_fields)


class IMAGE_PT_axismeld_uv_sets(_Manager, Panel):
    bl_label = 'UV Sets'
    title = uv.SECTIONS['sets']
    draw_content = staticmethod(_sets)


class IMAGE_PT_axismeld_uv_materials(_Manager, Panel):
    bl_label = 'Material IDs'
    title = ('Material IDs', '材质 ID')
    draw_content = staticmethod(_materials)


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
        if len(fields.tool_rows) != len(_ROWS):
            # A draw callback cannot modify RNA. Bootstrap in a one-shot timer
            # after window creation, file load or script reload.
            if not bpy.app.timers.is_registered(_fill_rows):
                bpy.app.timers.register(_fill_rows)
            return
        title = layout.row(align=True)
        title.alignment = 'LEFT'
        title.menu('IMAGE_MT_axismeld_uv_view', text=t(context, 'Options', '选项'), translate=False)
        title.menu('IMAGE_MT_axismeld_uv_help', text=t(context, 'Help', '帮助'), translate=False)
        lines = int(context.region.height / (20 * context.preferences.system.ui_scale))
        obj = context.active_object
        has_mesh = obj and obj.type == 'MESH'
        expanded = fields.expanded[-1]
        lower = min(8, max(2, lines // 7 + 1))
        reserve = 5 + (lower + 4 if expanded and has_mesh else int(expanded))
        reason = unavailable(context)
        if reason:
            reserve += 1
            if context.mode == 'OBJECT' and has_mesh:
                layout.operator('object.mode_set', text=t(context, 'Enter Edit Mode', '进入编辑模式'),
                                icon='EDITMODE_HLT', translate=False).mode = 'EDIT'
            elif (context.mode == 'EDIT_MESH' and context.edit_object and
                  len(context.objects_in_mode_unique_data) == 1 and not context.edit_object.data.uv_layers.active):
                button(layout, context, 'new_set')
            else:
                layout.label(text=reason, icon='INFO', translate=False)
        upper = max(3, lines - reserve)
        lower = AXISMELD_UL_uv_tools.draw_tools(layout, fields, upper, lower if expanded and has_mesh else 2)
        _heading(layout.row(align=True), context, fields, 'sets')
        if expanded:
            _sets(layout, context, fields, rows=lower)
