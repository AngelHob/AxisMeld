# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-command UV defaults, shared by menu options and Shift + tool buttons.

The dialog owns a copy of its properties. Closing it leaves the live fields,
native settings and selection untouched. Ordinary actions remain responsible
for their own undo, including modal operators started by a toolkit button.
"""
from math import radians

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Operator

from axismeld.workflows import uv
from . import can_edit, in_editor, settings, shelf, translate as t
from .geometry import edit_source


GROUPS = {
    'align_selected': 'align_direction',
    'distribute_points': 'uv_direction manual_spacing step_distance',
    'turn': 'angle clockwise angle_snap angle_increment',
    'flip': 'flip_axis pivot_region region_u region_v',
    'space_shells': 'distribute_axis gap',
    'layout_along': 'layout_axis along_margin along_align along_order',
    'pick drag': 'limit symmetry axis',
    'move_tool tweak move nudge': 'axis move_step move_snap move_increment keep_spacing',
    'rotate_tool rotate_left rotate_right': 'angle angle_snap angle_increment',
    'scale_tool scale': 'scale scale_snap scale_increment prevent_negative',
    'distribute_u distribute_v': 'manual_spacing step_distance',
    'flip_u flip_v mirror': 'pivot_region region_u region_v',
    'pin unpin': 'pin_scope',
    'pin_tool': 'pin_size',
    'lattice': 'lattice_u lattice_v lattice_smooth',
    'grab pinch optimize_tool': 'brush_size brush_strength',
    'unfold_tool smooth smudge smear': 'brush_size brush_strength brush_falloff brush_pin_border',
    'move_shell': 'shell_collision shell_gap axis',
    'symmetrize': 'symmetry symmetry_reverse symmetry_manual symmetry_position symmetry_tolerance',
    'symmetry_brush': 'symmetry symmetry_manual symmetry_position symmetry_step '
                      'symmetry_flood brush_size brush_strength',
    'smart': 'project_angle project_margin project_scale project_aspect',
    'normal': 'project_keep_ratio project_turn',
    'box_project': 'project_scale project_aspect project_clip',
    'cylinder': 'project_radius project_scale project_aspect project_clip',
    'sphere': 'project_scale project_aspect project_clip',
    'planar': 'mapping_axis planar_keep_ratio project_turn project_clip',
    'best_plane': 'planar_keep_ratio project_turn project_clip',
    'camera contour': 'project_turn project_clip',
    'unitize': 'unitize_square project_turn project_clip',
    'auto_seams': 'seam_angle cut_gap',
    'split separate create_shell': 'cut_gap',
    'cut_brush': 'edge_radius cut_gap',
    'sew_tool': 'edge_radius',
    'join stitch': 'stitch_snap stitch_midpoint stitch_limit stitch_distance',
    'merge': 'merge_threshold merge_unselected merge_shared',
    'optimize': 'stretch_iterations stretch_blend stretch_fill',
    'unfold': 'unfold_method unfold_iterations unfold_no_flip unfold_aspect unfold_holes unfold_margin',
    'map_border': 'border_shape border_auto border_keep border_relax',
    'straight_border': 'border_curve border_ratio border_fill border_gap straight_keep',
    'straight_shell': 'guide_axis border_ratio border_fill border_gap',
    'straight_uv': 'tolerance straight_axis',
    'rectangularize': 'rect_axis rect_corners rect_spacing',
    'snap_pair': 'snap_direction',
    'match_grid': 'grid_steps',
    'match_uvs': 'match_distance',
    'normalize': 'normalize_axis fill_square',
    'distribute target': 'gap',
    'unstack': 'gap unstack_flip',
    'similar': 'stack_tolerance select_stacked',
    'randomize': 'random_seed random_move random_rotate random_scale random_uniform',
    'layout': 'layout_target layout_margin layout_rotate layout_scale layout_pin layout_overlap',
    'layout_u layout_v': 'along_margin along_align along_order',
    'measure': 'measure_mode texture_size',
    'wire': 'wire_tint object_wire_color object_wire_alpha wire_color wire_alpha',
    'shade': 'shade_mode shade_seed shade_alpha front_color front_alpha back_color back_alpha shade_3d active_on_top',
    'distortion': 'distortion_mode distortion_alpha',
    'border': 'border_color border_width show_uv_seams show_uv_seams_without_editor',
    'grid': 'grid_mode grid_u grid_v grid_divisions grid_subdivisions grid_numbers grid_lines grid_color grid_alpha',
    'stats': 'hud_shells hud_overlap hud_reversed hud_used hud_u hud_v',
    'assign_checker checker': 'checker_mode checker_a checker_b checker_size checker_gradient '
                              'checker_labels checker_ink checker_opacity',
    'image_range': 'image_range image_u image_v',
    'dim': 'image_dim',
    'pixel_snap': 'pixel_center',
}
SPECS = {key: tuple(names.split()) for commands, names in GROUPS.items() for key in commands.split()}
_PROJECTION_PREVIEWS = {'planar', 'normal', 'best_plane', 'camera', 'contour', 'unitize'}
LABELS = {
    'pin_scope': ('Pin Scope', '固定范围'),
    'align_direction': ('Align', '对齐方向'), 'uv_direction': ('Distribute Along', '分布方向'),
    'flip_axis': ('Flip Axis', '翻转轴'), 'clockwise': ('Clockwise', '顺时针'),
    'distribute_axis': ('Direction', '分布方向'), 'layout_axis': ('Layout Along', '排布方向'),
    'symmetry_manual': ('Custom Axis Position', '自定义轴位置'),
    'symmetry_position': ('Axis Position', '轴位置'), 'symmetry_step': ('Axis Increment', '轴移动步长'),
    'symmetry_flood': ('Flood Shell', '整壳生效'),
    'limit': ('Select Constraint', '选择约束'), 'symmetry': ('Symmetry', '对称'), 'axis': ('Move Axis', '移动轴'),
    'move_step': ('Move Distance', '移动距离'), 'move_snap': ('Step Snap', '步长捕捉'),
    'move_increment': ('Increment', '步长'), 'keep_spacing': ('Retain Component Spacing', '保留组件间距'),
    'angle': ('Angle (°)', '角度 (°)'), 'angle_snap': ('Step Snap', '步长捕捉'),
    'angle_increment': ('Increment (°)', '步长 (°)'), 'scale': ('Scale', '缩放比例'),
    'scale_snap': ('Step Snap', '步长捕捉'), 'scale_increment': ('Increment', '步长'),
    'prevent_negative': ('Prevent Negative Scale', '防止负比例'),
    'manual_spacing': ('Use Fixed Spacing', '固定间距'), 'step_distance': ('Distance', '分布间距'),
    'pivot_region': ('Use UV Area', '使用 UV 区域'), 'region_u': ('U Range', 'U 范围'), 'region_v': ('V Range', 'V 范围'),
    'brush_size': ('Radius (px)', '半径 (像素)'), 'pin_size': ('Radius (px)', '半径 (像素)'),
    'brush_strength': ('Strength', '强度'), 'brush_falloff': ('Falloff', '衰减'),
    'brush_pin_border': ('Lock Borders', '锁定边界'),
    'lattice_u': ('U Divisions', 'U 控制点数'), 'lattice_v': ('V Divisions', 'V 控制点数'),
    'lattice_smooth': ('Smooth Falloff', '平滑衰减'), 'shell_collision': ('Prevent Overlap', '防止重叠'),
    'shell_gap': ('Shell Padding', '壳间距'), 'symmetry_reverse': ('Reverse Direction', '反向'),
    'symmetry_tolerance': ('Axis Tolerance', '轴容差'),
    'project_angle': ('Angle Limit (°)', '角度限制 (°)'), 'project_margin': ('Shell Padding', '壳间距'),
    'project_keep_ratio': ('Keep Ratio', '保持比例'),
    'planar_keep_ratio': ('Keep Planar Ratio', '保持平面比例'),
    'unitize_square': ('Follow Square Boundary', '沿正方形边界'),
    'project_scale': ('Scale to Bounds', '缩放到边界'), 'project_aspect': ('Correct Aspect', '校正宽高比'),
    'project_clip': ('Clip to Bounds', '限制在边界内'), 'project_radius': ('Radius', '半径'),
    'mapping_axis': ('Projection Axis', '投影轴'), 'project_turn': ('Rotate 90°', '旋转 90°'),
    'seam_angle': ('Angle (°)', '角度 (°)'), 'cut_gap': ('Cut Gap', '剪切间距'),
    'edge_radius': ('Brush Radius (px)', '笔刷半径 (像素)'),
    'stitch_snap': ('Snap Shells', '移动壳'), 'stitch_midpoint': ('Meet Halfway', '移动到中点'),
    'stitch_limit': ('Use Limit', '限制距离'), 'stitch_distance': ('Max Distance', '最大距离'),
    'merge_threshold': ('Threshold', '合并阈值'), 'merge_unselected': ('To Unselected', '合并到未选中点'),
    'merge_shared': ('Same Mesh Vertex Only', '仅同一网格点'),
    'stretch_iterations': ('Iterations', '迭代次数'), 'stretch_blend': ('Blend Original', '混合原始形状'),
    'stretch_fill': ('Fill Holes', '填充孔洞'),
    'unfold_method': ('Method', '方法'), 'unfold_aspect': ('Correct Aspect', '校正宽高比'),
    'unfold_holes': ('Fill Holes', '填充孔洞'), 'unfold_margin': ('Margin', '边距'),
    'unfold_no_flip': ('No Flip', '防止翻面'), 'unfold_iterations': ('Iterations', '迭代次数'),
    'straight_axis': ('Straighten Along', '拉直方向'), 'tolerance': ('Angle (°)', '角度 (°)'),
    'rect_axis': ('Long Side', '长边'), 'rect_corners': ('Use Selected Corners', '使用选定四角'),
    'rect_spacing': ('Spacing', '间距'), 'snap_direction': ('Direction', '方向'),
    'grid_steps': ('Steps per Tile', '每格细分数'), 'match_distance': ('Tolerance', '容差'),
    'normalize_axis': ('Axis', '方向'), 'fill_square': ('Fill Square', '填满正方形'),
    'gap': ('Shell Padding', '壳间距'), 'unstack_flip': ('Flip Reversed Shells', '翻转反向壳'),
    'stack_tolerance': ('Topology Tolerance', '拓扑容差'), 'select_stacked': ('Select Stacked Shells', '选中已堆叠壳'),
    'random_seed': ('Seed', '随机种子'), 'random_move': ('Max Offset U/V', '最大移动 U/V'),
    'random_rotate': ('Max Rotation (°)', '最大旋转角 (°)'), 'random_scale': ('Max Scale U/V', '最大缩放 U/V'),
    'random_uniform': ('Uniform Scale', '等比缩放'), 'layout_target': ('Target', '目标位置'),
    'layout_margin': ('UV Margin', 'UV 边距'), 'layout_rotate': ('Rotate', '允许旋转'),
    'layout_scale': ('Scale', '允许缩放'), 'layout_pin': ('Keep Pinned Shells', '保持固定壳'),
    'layout_overlap': ('Keep Stack', '保持堆叠'), 'along_align': ('Align', '对齐'),
    'along_margin': ('Margin', '边距'), 'along_order': ('Order', '排序'),
    'measure_mode': ('Measurement', '测量方式'), 'texture_size': ('Map Size', '贴图大小'),
    'border_shape': ('Target Shape', '目标形状'), 'border_auto': ('Automatic', '自动'),
    'border_keep': ('Preserve Original Shape', '保留原始形状'), 'border_relax': ('Relax Interior', '松弛内部'),
    'border_curve': ('Curvature', '曲率'), 'border_ratio': ('Preserve Length Ratio', '保留长度比'),
    'border_fill': ('Fill Selection Gaps', '填补选择间隙'), 'border_gap': ('UV Gap Tolerance', 'UV 间隙容差'),
    'straight_keep': ('Preserve Original Shape', '保留原始形状'), 'guide_axis': ('Guide Axis', '引导轴'),
    'hud_shells': ('UV Shell Count', 'UV 壳数量'), 'hud_overlap': ('Overlapping UVs', '重叠 UV'),
    'hud_reversed': ('Reversed UVs', '翻转 UV'), 'hud_used': ('Estimate Used Space', '估算空间占用率'),
    'hud_u': ('Range U', 'U 范围'), 'hud_v': ('Range V', 'V 范围'),
    'wire_tint': ('Tint Wireframe', '线框着色'),
    'object_wire_color': ('Object Wire Color', '物体线框颜色'), 'object_wire_alpha': ('Object Wire Alpha', '物体线框不透明度'),
    'wire_color': ('Component Wire Color', '组件线框颜色'),
    'wire_alpha': ('Component Wire Alpha', '组件线框不透明度'), 'shade_mode': ('Color Mode', '颜色模式'),
    'shade_seed': ('Multi-Color Seed', '多色种子'), 'shade_alpha': ('Multi-Color Alpha', '多色不透明度'),
    'front_color': ('Front Color', '正面颜色'), 'back_color': ('Back Color', '背面颜色'),
    'front_alpha': ('Front Alpha', '正面不透明度'), 'back_alpha': ('Back Alpha', '背面不透明度'),
    'shade_3d': ('Show in 3D', '在 3D 视图中显示'), 'active_on_top': ('Active Object on Top', '活动物体置顶'),
    'distortion_mode': ('Evaluation', '评估方式'), 'distortion_alpha': ('Alpha', '不透明度'),
    'border_color': ('Edge Color', '边颜色'), 'border_width': ('Edge Width', '边宽度'),
    'show_uv_seams': ('3D View with UV Editor', '打开 UV 编辑器时显示'),
    'show_uv_seams_without_editor': ('3D View without UV Editor', '关闭 UV 编辑器时显示'),
    'grid_mode': ('Grid Spacing', '栅格间隔'), 'grid_u': ('Grid Width', '栅格宽度'),
    'grid_v': ('Grid Height', '栅格高度'), 'grid_divisions': ('Lines per Unit', '每单位线数'),
    'grid_subdivisions': ('Subdivisions', '细分'), 'grid_numbers': ('Grid Numbers', '栅格编号'),
    'grid_lines': ('Tint Major Lines', '主线着色'), 'grid_color': ('Grid Color', '栅格颜色'),
    'grid_alpha': ('Grid Alpha', '栅格不透明度'), 'image_dim': ('Dimming', '变暗程度'),
    'checker_mode': ('Color Mode', '颜色模式'), 'checker_a': ('Checker 1', '棋盘色 1'),
    'checker_b': ('Checker 2', '棋盘色 2'), 'checker_size': ('Size', '大小'),
    'checker_gradient': ('Gradient Overlay', '叠加渐变'), 'checker_labels': ('Tile Labels', '平铺标签'),
    'checker_ink': ('Label Color', '标签颜色'), 'checker_opacity': ('Opacity', '不透明度'),
    'image_range': ('Presets', '预设'), 'image_u': ('Minimum / Maximum U', '最小 / 最大 U'),
    'image_v': ('Minimum / Maximum V', '最小 / 最大 V'),
    'pixel_center': ('Snap to Pixel Centers', '捕捉到像素中心'),
}


def arguments(context, key, defaults):
    f = context.window_manager.axismeld_uv_fields
    if key in {'grab', 'pinch', 'optimize_tool'}:
        if f.is_property_set('brush_size') or f.is_property_set('brush_strength'):
            sculpt = context.tool_settings.uv_sculpt
            sculpt.size, sculpt.strength = f.brush_size, f.brush_strength
    elif key == 'layout':
        if any(f.is_property_set(p) for p in SPECS[key]):
            return dict(udim_source=f.layout_target, margin=f.layout_margin, margin_method='ADD',
                        rotate=f.layout_rotate, scale=f.layout_scale, pin=f.layout_pin, merge_overlap=f.layout_overlap)
    elif key in {'layout_u', 'layout_v'}:
        return dict(defaults, margin=f.along_margin, order=f.along_order, align=f.along_align)
    elif key == 'randomize':
        return dict(random_seed=f.random_seed, use_loc=any(f.random_move), loc=tuple(f.random_move),
                    use_rot=f.random_rotate > 0, rot=radians(f.random_rotate),
                    use_scale=tuple(f.random_scale) != (1., 1.), scale=tuple(f.random_scale),
                    scale_even=f.random_uniform)
    elif key == 'smart':
        return dict(angle_limit=radians(f.project_angle), correct_aspect=f.project_aspect,
                    scale_to_bounds=f.project_scale, island_margin=f.project_margin)
    elif key in {'box_project', 'cylinder', 'sphere'}:
        args = dict(defaults, scale_to_bounds=f.project_scale, correct_aspect=f.project_aspect,
                    clip_to_bounds=f.project_clip)
        if key == 'cylinder':
            args['radius'] = f.project_radius
        return args
    elif key == 'merge':
        return dict(threshold=f.merge_threshold, use_shared_vertex=f.merge_shared, use_unselected=f.merge_unselected)
    elif key == 'optimize':
        return dict(iterations=f.stretch_iterations, blend=f.stretch_blend, fill_holes=f.stretch_fill)
    elif key == 'unfold' and any(f.is_property_set(p) for p in SPECS[key]):
        return dict(method=f.unfold_method, correct_aspect=f.unfold_aspect, fill_holes=f.unfold_holes,
                    iterations=f.unfold_iterations, no_flip=f.unfold_no_flip, margin=f.unfold_margin)
    return defaults


def directional(context, key, value):
    from .buttons import route
    f = context.window_manager.axismeld_uv_fields
    if key == 'distribute_points' and f.uv_direction == 'BOTH':
        from .transform import distribute
        return distribute(context, key, value)
    if key == 'space_shells':
        value = {'LEFT': -1, 'RIGHT': 1, 'DOWN': -2, 'UP': 2, 'TARGET': 0}[f.distribute_axis]
    name = {
        'space_shells': 'distribute' if value else 'target',
        'align_selected': f.align_direction,
        'layout_along': 'layout_' + f.layout_axis.lower(),
        'distribute_points': 'distribute_' + f.uv_direction.lower(),
        'flip': 'flip_' + f.flip_axis.lower(), 'turn': 'rotate_right' if f.clockwise else 'rotate_left',
    }[key]
    identifier, args = route(name, value)
    domain, method = identifier.split('.')
    return getattr(getattr(bpy.ops, domain), method)('EXEC_REGION_WIN', False, **arguments(context, name, args))


COMMANDS = dict.fromkeys(('space_shells', 'align_selected', 'layout_along',
                          'distribute_points', 'flip', 'turn'), directional)


def _enabled(operator, name):
    if name in {'move_increment', 'angle_increment', 'scale_increment'}:
        return getattr(operator, name.split('_')[0] + '_snap') != 'OFF'
    if name in {'unfold_no_flip', 'unfold_iterations'}:
        return operator.unfold_method == 'MINIMUM_STRETCH'
    if name in {'region_u', 'region_v'}:
        return operator.pivot_region
    if name == 'border_gap':
        return operator.border_fill
    if name in {'image_u', 'image_v'}:
        return operator.image_range == 'CUSTOM'
    if name in {'checker_a', 'checker_b', 'checker_gradient'}:
        return operator.checker_mode == 'TWO'
    if name == 'checker_ink':
        return operator.checker_labels
    if name in {'shade_seed', 'shade_alpha'}:
        return operator.shade_mode == 'MULTI'
    if name in {'front_color', 'front_alpha', 'back_color', 'back_alpha'}:
        return operator.shade_mode == 'FACING'
    if name in {'hud_u', 'hud_v'}:
        return operator.hud_used
    if name in {'wire_color', 'wire_alpha', 'object_wire_color', 'object_wire_alpha'}:
        return operator.wire_tint
    if name in {'grid_divisions', 'grid_subdivisions'}:
        return operator.grid_mode == 'FIXED'
    if name in {'grid_color', 'grid_alpha'}:
        return operator.grid_lines
    check = {'step_distance': 'manual_spacing', 'stitch_distance': 'stitch_limit', 'shell_gap': 'shell_collision'}
    return name not in check or getattr(operator, check[name])


def _name(context, key):
    entry = uv.EDITOR_ACTIONS.get(key) or uv.TOOLKIT_ACTIONS.get(key)
    return t(context, *entry[:2]) if entry else key


def _run(context, key, value):
    from .shortcuts import run
    result = run(context, key, value=value, direct=key in {'smart', 'layout', 'randomize'})
    return {'FINISHED'} if 'RUNNING_MODAL' in result else result


class UV_OT_axismeld_uv_options(Operator):
    bl_idname = 'uv.axismeld_uv_options'
    bl_label = 'UV Tool Options'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL'}

    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    value: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})
    run_after: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return in_editor(context)

    @classmethod
    def description(cls, context, properties):
        return _name(context, properties.action) + t(context, ' Options', '选项')

    def invoke(self, context, event):
        fields = context.window_manager.axismeld_uv_fields
        if self.action not in SPECS:
            return {'CANCELLED'}
        for prop in SPECS[self.action]:
            setattr(self, prop, getattr(fields, prop))
        self._source = edit_source(context)
        title = self.description(context, self)
        if self.action in _PROJECTION_PREVIEWS and can_edit(context, owner=self):
            from .planar_preview import Preview
            self._preview = Preview(context, self)
        try:
            result = context.window_manager.invoke_props_dialog(
                self, width=330, title=title, confirm_text=t(context, 'Apply', '应用'), translate=False)
        except Exception:
            self.cancel(context)
            raise
        if 'RUNNING_MODAL' not in result:
            self.cancel(context)
        return result

    def check(self, context):
        preview = getattr(self, '_preview', None)
        return preview.update(context, self) if preview else False

    def cancel(self, context):
        preview = getattr(self, '_preview', None)
        if preview:
            preview.close(context)
            self._preview = None

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        for name in SPECS[self.action]:
            row = layout.row()
            row.enabled = _enabled(self, name)
            row.prop(self, name, text=t(context, *LABELS[name]), translate=False)
        preview = getattr(self, '_preview', None)
        if preview:
            layout.label(text=preview.message, translate=False, icon='MESH_GRID' if preview.lines else 'INFO')
        if self.action != 'image_range':
            layout.separator()
            layout.prop(self, 'run_after', text=t(context, 'Run after applying', '应用后执行'), translate=False)

    def execute(self, context):
        preview = getattr(self, '_preview', None)
        if preview:
            try:
                preview.validate(context, self)
            except (ValueError, RuntimeError, ReferenceError) as error:
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
            finally:
                self.cancel(context)
        if self.action not in SPECS or getattr(self, '_source', None) != edit_source(context):
            return {'CANCELLED'}
        fields = context.window_manager.axismeld_uv_fields
        if self.action in _PROJECTION_PREVIEWS and self.run_after:
            if not preview:
                return {'CANCELLED'}
            # The nested UV operator owns the only undo step. Restore option defaults
            # too if it cannot finish (including over-limit, unpreviewed inputs).
            old = {k: getattr(fields, k) if fields.is_property_set(k) else None for k in SPECS[self.action]}
            result = {'CANCELLED'}
            try:
                for name in old:
                    setattr(fields, name, getattr(self, name))
                result = _run(context, self.action, self.value)
                return result
            finally:
                if result != {'FINISHED'}:
                    for name, value in old.items():
                        if value is None:
                            fields.property_unset(name)
                        else:
                            setattr(fields, name, value)
        from . import display
        invalid_stats = self.action == 'stats' and self.hud_used and (
            self.hud_u[0] >= self.hud_u[1] or self.hud_v[0] >= self.hud_v[1])
        invalid_range = self.action == 'image_range' and self.image_range == 'CUSTOM' and (
            self.image_u[0] >= self.image_u[1] or self.image_v[0] >= self.image_v[1])
        if invalid_stats or invalid_range:
            self.report({'WARNING'}, t(context, 'The maximum must exceed the minimum', '最大值必须大于最小值'))
            return {'CANCELLED'}
        for name in SPECS[self.action]:
            setattr(fields, name, getattr(self, name))
        if display.apply_settings(context, self.action):
            return {'FINISHED'}
        context.area.tag_redraw()
        return _run(context, self.action, self.value) if self.run_after else {'FINISHED'}


# Share the property limits, enum identifiers and defaults. Deliberately omit
# live update callbacks because the dialog must be safe to cancel.
for _name_id in LABELS:
    _definition = settings.AXISMELD_PG_uv_fields.__annotations__[_name_id]
    _args = {k: v for k, v in _definition.keywords.items() if k not in {'update', 'options'}}
    UV_OT_axismeld_uv_options.__annotations__[_name_id] = _definition.function(**_args, options={'SKIP_SAVE'})


MASK_MODIFIERS = {
    'vertex': ('to_vertices', 'vertex_perimeter'),
    'edge': ('to_edges', 'to_perimeter'),
    'face': ('direct_faces', 'face_perimeter'),
    'uv': ('to_uv', 'uv_perimeter'),
    'island': ('shell', 'shell'),
}


class UV_OT_axismeld_uv_button(Operator):
    bl_idname = 'uv.axismeld_uv_button'
    bl_label = 'UV Toolkit'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL'}

    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    value: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return in_editor(context)

    @classmethod
    def description(cls, context, properties):
        from .actions import UV_OT_axismeld_uv_command
        label = UV_OT_axismeld_uv_command.description(context, properties) or _name(context, properties.action)
        if properties.action in MASK_MODIFIERS:
            return label + t(context, '\nCtrl converts the selection. Ctrl Shift converts the perimeter',
                             '\nCtrl 转换选择，Ctrl Shift 转换周界')
        if properties.action in SPECS:
            label += t(context, '\nShift-click for options', '\nShift 点击打开选项')
        return label + t(context, '\nCtrl Shift Click on or off the shelf', '\nCtrl Shift 点击添加到工具架或移除')

    def invoke(self, context, event):
        from .buttons import VIEW_ACTIONS
        if event.ctrl and self.action in MASK_MODIFIERS:
            return _run(context, MASK_MODIFIERS[self.action][int(event.shift)], 0)
        if event.shift and event.ctrl and shelf.eligible(self.action):
            return shelf.update(context, self.action, self.value)
        if self.action not in SPECS and not shelf.eligible(self.action):
            return {'CANCELLED'}
        if self.action not in VIEW_ACTIONS and not can_edit(context):
            return {'CANCELLED'}
        if self.action == 'image_range' or (event.shift and self.action in SPECS):
            return bpy.ops.uv.axismeld_uv_options('INVOKE_REGION_WIN', action=self.action, value=self.value)
        return _run(context, self.action, self.value)


def extra_options(self, context):
    op = getattr(context, 'button_operator', None)
    if not op:
        from .presets import menu
        menu(self.layout, context)
        return
    if op.bl_rna.identifier not in {'UV_OT_axismeld_uv_button', 'UV_OT_axismeld_uv_sets'} or not in_editor(context):
        return
    from .buttons import button
    layout = self.layout
    if op.bl_rna.identifier == 'UV_OT_axismeld_uv_sets':
        obj = context.active_object
        if op.action == 'active_set' and obj and obj.type == 'MESH' and op.value == obj.data.uv_layers.active_index:
            layout.separator()
            for action in ('duplicate_set', 'rename_set', 'copy_layer', 'paste_layer', 'move_set_up', 'move_set_down',
                           'remove_set'):
                button(layout, context, action)
        return
    shelf.context_menu(layout, context, op)
    if op.action in MASK_MODIFIERS:
        button(layout, context, 'none')
        for key in dict.fromkeys(MASK_MODIFIERS[op.action]):
            button(layout, context, key)
    if op.action not in SPECS:
        return
    layout.separator()
    layout.operator_context = 'INVOKE_REGION_WIN'
    control = layout.operator(UV_OT_axismeld_uv_options.bl_idname, text=UV_OT_axismeld_uv_options.description(context, op),
                              translate=False, icon='PREFERENCES')
    control.action, control.value = op.action, op.value
    if op.action in {'rotate_left', 'rotate_right'}:
        for angle in (15, 45):
            button(layout, context, op.action, value=angle, text=f'{_name(context, op.action)}  {angle}°')
    if op.action == 'scale':
        factor = context.window_manager.axismeld_uv_fields.scale
        if factor:
            button(layout, context, 'scale', value=-1 - op.value,
                   text=t(context, 'Scale', '缩放') + f' ×{1 / factor:.4g}')
    if op.action in {'flip_u', 'flip_v'}:
        button(layout, context, op.action, value=1, text=t(context, 'Flip in 0–1 Space', '在 0–1 空间翻转'))
    if op.action == 'normalize':
        button(layout, context, 'unitize')
    if op.action in {'distribute_u', 'distribute_v'}:
        button(layout, context, op.action, value=1, text=t(context, 'Use Move Step', '使用移动步长分布'))


class UV_OT_axismeld_uv_marking_selection(Operator):
    """Select a component mask or convert the current selection in the originating viewport"""
    bl_idname = 'uv.axismeld_uv_marking_selection'
    bl_label = 'UV Component Selection'
    bl_options = {'INTERNAL', 'UNDO'}

    row: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        from axismeld.context_hotbox import UV_MASKS, UV_ROWS
        from . import selection, viewport
        from .geometry import mesh_busy
        key = UV_ROWS.get(self.row)
        ob = context.active_object
        if getattr(context.area, 'type', '') == 'IMAGE_EDITOR':
            from . import shortcuts
            if self.row not in UV_MASKS or shortcuts.object_source(context) is None:
                return {'CANCELLED'}
        elif getattr(context.area, 'type', '') != 'VIEW_3D':
            return {'CANCELLED'}
        if (not key or getattr(context.region, 'type', '') != 'WINDOW' or mesh_busy(context) or
                not ob or ob.type != 'MESH' or not ob.is_editable or not ob.data.is_editable or
                not ob.data.uv_layers.active):
            return {'CANCELLED'}
        if self.row in UV_MASKS:
            if context.mode == 'OBJECT':
                if not ob.select_get() or not bpy.ops.object.mode_set.poll():
                    return {'CANCELLED'}
                if bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='EDIT') != {'FINISHED'}:
                    return {'CANCELLED'}
            if context.mode != 'EDIT_MESH':
                return {'CANCELLED'}
            return selection.select_mask(context, key, 0)
        if not viewport.ready(context, 'to_shell'):
            return {'CANCELLED'}
        try:
            return selection.select(context, key, 0)
        except (ValueError, RuntimeError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}


classes = (UV_OT_axismeld_uv_options, UV_OT_axismeld_uv_button, UV_OT_axismeld_uv_marking_selection)
