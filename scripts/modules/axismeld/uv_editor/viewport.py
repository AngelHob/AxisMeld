# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""F2 UV rows dispatch only to the original 3D view, never another editor or window."""
from collections import defaultdict
from math import radians

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator
from mathutils import Vector

from axismeld import menubar_runtime
from axismeld.workflows import uv
from . import checker, projection, seams, surface, translate as t
from .geometry import apply, maps, mesh_busy, viewport_scope

_NATIVE = {'smart': 'smart_project', 'normal': 'cube_project',
           'cylinder': 'cylinder_project', 'sphere': 'sphere_project'}
_SETTINGS = {
    'checker_size': ('Checker Tiles', '棋盘格数量'),
    'edge_radius': ('Pick Radius (px)', '拾取半径 (px)'),
    'surface_radius': ('Brush Radius (px)', '笔刷半径 (px)'),
    'surface_strength': ('Strength', '强度'),
    'project_angle': ('Angle Limit (°)', '角度限制 (°)'),
    'project_margin': ('Island Margin', '壳间距'),
    'project_clip': ('Clip to 0–1', '限制在 0–1'),
    'project_turn': ('Rotate 90°', '旋转 90°'),
    'project_scale': ('Scale to Bounds', '缩放至边界'),
    'project_aspect': ('Correct Aspect', '校正宽高比'),
    'seam_angle': ('Seam Angle (°)', '接缝角度 (°)'),
    'merge_threshold': ('Merge Distance', '合并距离'),
}
_OPTIONS = {
    'preview': ('checker_size',),
    'surface_cut': ('edge_radius',), 'surface_grab': ('surface_radius', 'surface_strength'),
    'smart': ('project_angle', 'project_margin', 'project_aspect', 'project_scale'),
    'camera': ('project_clip',), 'contour': ('project_turn',), 'planar': ('project_turn',),
    'auto_seams': ('seam_angle',), 'merge': ('merge_threshold',),
    **dict.fromkeys(('normal', 'cylinder', 'sphere'), ('project_aspect', 'project_scale', 'project_clip')),
}
_TITLES = {
    'surface_cut': ('3D Cut and Sew UV Tool', '3D 切割和缝合 UV 工具'),
    'surface_grab': ('3D Grab UV Tool', '3D 抓取 UV 工具'),
    'preview': ('Checker Preview in 3D', '3D 棋盘格预览'),
    'map_list': ('UV Set Editor', 'UV 集编辑器'),
    'remove_map': ('Remove UV Set', '移除 UV 集'),
    'normal': ('Normal-Based (Box)', '基于法线的盒投影'),
    'unmap': ('Reset Face UVs to Zero…', '将选中面的 UV 归零…'),
    'merge': ('Merge UVs at Shared Vertices', '合并同顶点的 UV'),
}


def _title(context, key):
    entry = _TITLES.get(key) or uv.EDITOR_ACTIONS.get(key) or uv.TOOLKIT_ACTIONS.get(key)
    return t(context, *entry[:2]) if entry else 'UV'


def _active(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    return (not context.preferences.view.use_axismeld_blender_ui and is_maya_panel(context)
            and hasattr(context.window_manager, 'axismeld_uv_fields'))


def ready(context, key):
    if mesh_busy(context):
        return False
    obj = context.active_object
    if key == 'preview':
        return bool(obj and obj.type == 'MESH' and obj.data.uv_layers.active and
                    context.mode in {'OBJECT', 'EDIT_MESH'})
    if not (obj and obj.type == 'MESH' and obj.data.is_editable):
        return False
    if key in {'map_list', 'remove_map'}:
        if key == 'remove_map' and not obj.data.uv_layers.active:
            return False
        return context.mode in {'OBJECT', 'EDIT_MESH'} and (
            context.mode == 'OBJECT' or len(context.objects_in_mode_unique_data) == 1)
    if context.mode != 'EDIT_MESH':
        return False
    if key in surface.TOOLS:
        return bool(len(context.objects_in_mode_unique_data) == 1 and obj.data.uv_layers.active)
    if key == 'camera' and not context.scene.camera:
        return False
    meshes = context.objects_in_mode_unique_data
    return (bool(meshes) and all(o.data.uv_layers.active and o.data.is_editable for o in meshes)
            and (key in seams.COMMANDS or key == 'merge' or any(o.data.total_face_sel for o in meshes)))


def _stamp(context):
    obj = context.active_object
    if not obj or obj.type != 'MESH':
        return ''
    layer = obj.data.uv_layers.active
    return f'{obj.session_uid}/{obj.data.session_uid}/{layer.name if layer else ""}'


def draw_item(layout, context, node, caption):
    key = uv.VIEWPORT_ACTIONS.get(node['id'].removeprefix('maya.modeling.uv.'))
    if not key or not _active(context):
        return False
    token = menubar_runtime.source_token(context)
    source = menubar_runtime.resolve_source(context)
    row = layout.row(align=True)
    entry = uv.EDITOR_ACTIONS.get(key) or uv.TOOLKIT_ACTIONS.get(key)
    if entry:
        caption['icon'] = entry[2]
    if key == 'preview':
        cell = row.row(align=True)
        cell.enabled = bool(source and ready(context, key))
        icon = 'CHECKBOX_HLT' if checker.active(source, context.active_object) else 'CHECKBOX_DEHLT'
        op = cell.operator(AXISMELD_OT_uv_preview.bl_idname, text=_title(context, key), icon=icon, translate=False)
        op.source, op.stamp = token, _stamp(context)
        cells = (True,)
    else:
        cells = (False, True) if node.get('options') else (False,)
    if key in _TITLES:
        icons = {'map_list': 'UV_DATA', 'surface_cut': 'MOD_EDGESPLIT', 'surface_grab': 'SCULPTMODE_HLT'}
        caption = dict(text=_title(context, key), icon=icons.get(key, caption['icon']), translate=False)
    for options in cells:
        cell = row.row(align=True)
        cell.enabled = bool(source and (key in _OPTIONS if options else ready(context, key)))
        cell.operator_context = 'INVOKE_DEFAULT'
        args = dict(text='', icon='PREFERENCES') if options else caption
        brush = key in surface.TOOLS and not options
        owner = surface.AXISMELD_OT_uv_surface if brush else AXISMELD_OT_uv_viewport
        op = cell.operator(owner.bl_idname, **args)
        op.action, op.source, op.stamp = key, token, _stamp(context)
        if not brush:
            op.options_only = options
    return True


def _merge(context, threshold):
    # UV operators in a 3D region can see different UV flags from the actual
    # mesh selection. Compare only visible corners of the same mesh vertex.
    changes = []
    for m in maps(context):
        vertices = defaultdict(list)
        for l in m.selected:
            vertices[l.vert].append(l)
        for loops in vertices.values():
            pending = set(loops)
            for start in loops:
                if start not in pending:
                    continue
                pending.remove(start)
                group = [start]
                for l in group:
                    neighbours = [p for p in pending if (m.co(l) - m.co(p)).length <= threshold]
                    pending.difference_update(neighbours)
                    group.extend(neighbours)
                if len(group) > 1 and any(m.co(l) != m.co(start) for l in group):
                    co = sum((m.co(l) for l in group), Vector((0, 0))) / len(group)
                    changes.extend((m, l, co) for l in group)
    if not changes:
        raise ValueError(t(context, 'No UVs in range at a shared vertex', '共享顶点上没有距离足够近的 UV'))
    return apply(context, changes)


def _execute(context, key):
    fields = context.window_manager.axismeld_uv_fields
    if key in _NATIVE:
        # These operators read the full mesh selection even inside local view.
        # Never move hidden UVs or temporarily overwrite a user's selection.
        if viewport_scope(context) is not None and any(
                f.select and i not in m.scope for m in maps(context) for i, f in enumerate(m.bm.faces)):
            raise ValueError(t(context, 'Deselect faces outside the isolated view before projecting',
                               '投影前请取消独立显示范围外的面选择，或退出独立显示'))
        args = dict(correct_aspect=fields.project_aspect, scale_to_bounds=fields.project_scale)
        if key == 'smart':
            args.update(angle_limit=radians(fields.project_angle), island_margin=fields.project_margin)
        else:
            args['clip_to_bounds'] = fields.project_clip
            if key in {'cylinder', 'sphere'}:
                args['direction'] = 'ALIGN_TO_OBJECT'
        return getattr(bpy.ops.uv, _NATIVE[key])('EXEC_REGION_WIN', False, **args)
    if key in {'camera', 'best_plane', 'contour', 'planar'}:
        return projection.project(context, key, 0, clip=key == 'camera' and fields.project_clip,
                                  turn=key in {'planar', 'contour'} and fields.project_turn)
    if key in seams.COMMANDS:
        return seams.COMMANDS[key](context, key, 0)
    if key == 'merge':
        return _merge(context, fields.merge_threshold)
    if key == 'unmap':
        return apply(context, ((m, l, (0., 0.)) for m in maps(context)
                               for face in m.faces if m.face(face) for l in face.loops))
    if key == 'remove_map' and context.active_object.data.uv_layers.active:
        return bpy.ops.mesh.uv_texture_remove('EXEC_REGION_WIN', False)
    return {'CANCELLED'}


class AXISMELD_OT_uv_preview(Operator):
    bl_idname = 'axismeld.uv_preview'
    bl_label = 'Checker Preview in 3D'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL'}
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        source = menubar_runtime.resolve_source(context)
        if (not source or not _active(context) or not ready(context, 'preview') or
                self.source != menubar_runtime.source_token(context) or self.stamp != _stamp(context)):
            return {'CANCELLED'}
        with context.temp_override(window=source.window, area=source.area, region=source.region):
            try:
                return checker.toggle(context)
            except (ValueError, RuntimeError) as error:
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}


class AXISMELD_OT_uv_viewport(Operator):
    bl_idname = 'axismeld.uv_viewport'
    bl_label = 'UV Toolkit'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL', 'UNDO'}

    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    options_only: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _active(context)

    @classmethod
    def description(cls, context, properties):
        if properties.options_only:
            return t(context, 'Change parameters without applying the operation', '仅设置选项，不执行操作')
        return _title(context, properties.action)

    def _source(self, context):
        if (self.source != menubar_runtime.source_token(context) or self.stamp != _stamp(context) or
                self.action not in {*uv.VIEWPORT_ACTIONS.values(), 'remove_map'}):
            return None
        return menubar_runtime.resolve_source(context)

    def draw(self, context):
        layout = self.layout
        layout.label(text=_title(context, self.action), icon='UV', translate=False)
        if self.options_only:
            fields = context.window_manager.axismeld_uv_fields
            for prop in _OPTIONS.get(self.action, ()):
                layout.prop(fields, prop, text=t(context, *_SETTINGS[prop]), translate=False)
            return
        if self.action != 'map_list' or not ready(context, 'map_list'):
            return
        data = context.active_object.data
        row = layout.row()
        row.template_list('MESH_UL_uvmaps', 'axismeld_uv_sets', data, 'uv_layers',
                          data.uv_layers, 'active_index', rows=4)
        col = row.column(align=True)
        col.operator('mesh.uv_texture_add', icon='ADD', text='')
        if data.uv_layers.active:
            prop = col.operator(self.bl_idname, icon='REMOVE', text='')
            prop.action, prop.source, prop.stamp = 'remove_map', self.source, _stamp(context)

    def invoke(self, context, event):
        if not self._source(context):
            return {'CANCELLED'}
        if self.options_only:
            if self.action not in _OPTIONS:
                return {'CANCELLED'}
            return context.window_manager.invoke_popup(self, width=300)
        if not ready(context, self.action):
            return {'CANCELLED'}
        if self.action == 'map_list':
            return context.window_manager.invoke_popup(self, width=320)
        if self.action in {'unmap', 'remove_map'}:
            return context.window_manager.invoke_confirm(
                self, event, title=_title(context, self.action),
                message=context.active_object.data.uv_layers.active.name,
                confirm_text=t(context, 'Confirm', '确认'), translate=False)
        return self.execute(context)

    def execute(self, context):
        source = self._source(context)
        if not source or self.options_only or not ready(context, self.action):
            return {'CANCELLED'}
        try:
            with context.temp_override(window=source.window, area=source.area, region=source.region):
                return _execute(context, self.action)
        except (ValueError, RuntimeError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
