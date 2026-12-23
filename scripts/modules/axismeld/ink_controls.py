# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Grease Pencil scene controls and a name search that does not require an active stroke."""

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty

from . import context_view, menubar_runtime, namespace_io, set_management
from .custom_axis import text
from .hotbox_generate import _view

GLOBALS = 'paint_effects_globals'
NAMES = 'select_brush_stroke_names_containing'
SUPPORTED = frozenset((GLOBALS, NAMES))
_ERRORS = (AttributeError, ReferenceError, RuntimeError, KeyError, IndexError, TypeError, ValueError)
_STALE = 'The view, selection or Grease Pencil data changed. Reopen the search'


def available(context, suffix, *, cache=None):
    if suffix not in SUPPORTED or not _view(context):
        return False, 'Stop playback and use the original Maya viewport'
    if suffix == NAMES:
        return (True, '') if context.mode == 'OBJECT' else (False, 'Use Object Mode for object selection')
    return (True, '') if getattr(context.scene, 'grease_pencil_settings', None) else (
        False, 'Grease Pencil rendering settings unavailable')


def target(context, suffix, *, cache=None):
    if not available(context, suffix)[0]:
        return None
    return (context.window.as_pointer(), context.space_data.as_pointer(), context.workspace.session_uid,
            context.scene.session_uid, context.view_layer.as_pointer(), context.mode,
            context.active_object.session_uid if context.active_object else 0)


def _rows(ctx):
    out = []
    for obj in context_view.selectable(ctx):
        if (obj.type != 'GREASEPENCIL' or obj.mode != 'OBJECT' or obj.hide_select or
                not obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data)):
            continue
        layers = tuple(layer.name for layer in obj.data.layers if not layer.hide and layer.opacity > 0)
        mats = tuple(slot.material.name for slot in obj.material_slots if slot.material)
        out.append((obj.session_uid, obj.name_full, layers, mats))
    return tuple(sorted(out, key=lambda r: (r[1].casefold(), r[0])))


def _reset(props, _context):
    props.page = 1


class GREASE_PENCIL_OT_axismeld_ink_names(bpy.types.Operator):
    bl_idname = 'grease_pencil.axismeld_ink_names'
    bl_label = 'Select Grease Pencil Objects by Name'
    bl_options = {'INTERNAL', 'UNDO'}

    query: StringProperty(options={'SKIP_SAVE', 'TEXTEDIT_UPDATE'}, update=_reset)
    source: EnumProperty(items=(('OBJECT', 'Object', ''), ('LAYER', 'Layer', ''), ('MATERIAL', 'Material', '')),
                         options={'SKIP_SAVE'}, update=_reset)
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        if not self._origin or not available(context, NAMES)[0]:
            return {'CANCELLED'}
        try:
            self._snapshot = namespace_io.capture(context)
            self._rows = _rows(context)
            if not self._rows:
                self.report({'INFO'}, text(context, 'No selectable Grease Pencil objects here',
                                            '这里没有可选的蜡笔物体'))
                return {'CANCELLED'}
            self._size = min(12, max(2, int((context.window.height / max(0.5, context.preferences.system.ui_scale)
                                             - 278) / 26)))
        except _ERRORS:
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=450, title=text(context, self.bl_label, '按名称选择蜡笔物体'),
            confirm_text=text(context, 'Select', '选择'), translate=False)

    def _matches(self):
        term = self.query.strip().casefold()
        if not term:
            return ()
        found = []
        for uid, obj, layers, materials in self._rows:
            names = layers if self.source == 'LAYER' else materials if self.source == 'MATERIAL' else (obj,)
            match = next((name for name in names if term in name.casefold()), None)
            if match:
                found.append((uid, obj, match))
        return found

    def check(self, context):
        last = max(1, (len(self._matches()) + self._size - 1) // self._size)
        if self.page > last:
            self.page = last
        return True

    def draw(self, context):
        ui = self.layout
        ui.prop(self, 'source', text=text(context, 'Match', '匹配'), translate=False)
        ui.prop(self, 'query', text=text(context, 'Contains', '包含'), icon='VIEWZOOM', translate=False)
        items = self._matches()
        pages = (len(items) + self._size - 1) // self._size
        row = ui.row(align=True)
        row.label(text=text(context, f'{len(items)} objects', f'匹配 {len(items)} 个物体'), translate=False)
        if pages > 1:
            row.prop(self, 'page', text=text(context, 'Page', '页码') + f' / {pages}', translate=False)
        start = (self.page - 1) * self._size
        for _, name, match in items[start:start + self._size]:
            row = ui.row()
            row.label(text=name, icon='OUTLINER_OB_GREASEPENCIL', translate=False)
            if self.source != 'OBJECT':
                row.label(text=match, translate=False)
        ui.label(text=text(context, 'Replaces the selectable object selection in this view.',
                           '替换本视窗可选物体的选择。'), icon='INFO', translate=False)

    def execute(self, context):
        origin = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not origin:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(origin):
                ctx = bpy.context
                if not available(ctx, NAMES)[0] or _rows(ctx) != self._rows:
                    raise ValueError
                matched = self._matches()
                if not matched:
                    self.report({'INFO'}, text(ctx, 'No matches. Selection unchanged.', '无匹配，保留原选择。'))
                    return {'CANCELLED'}
                if namespace_io.select(ctx, self._snapshot, (row[0] for row in matched)):
                    return {'FINISHED'}
        except namespace_io.RollbackError:
            self.report({'WARNING'}, text(context, 'Selection recovery incomplete. Undo this operation.',
                                          '选择恢复不完整，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS:
            self.report({'WARNING'}, text(context, _STALE, '视图、选择或蜡笔数据已变化，请重新打开搜索。'))
        return {'CANCELLED'}


class VIEW3D_PT_axismeld_ink_globals(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Grease Pencil Scene Settings'
    bl_ui_units_x = 20

    def draw(self, context):
        scene = context.scene
        settings, render = scene.grease_pencil_settings, scene.render
        ui = self.layout
        ui.label(text=scene.name_full, icon='SCENE_DATA', translate=False)
        ui.enabled = set_management.writable(scene) and not bpy.app.is_job_running('RENDER')
        ui.use_property_split = True
        ui.use_property_decorate = False
        ui.label(text=text(context, 'Viewport', '视窗'), translate=False)
        ui.prop(settings, 'antialias_threshold', text=text(context, 'SMAA Threshold', 'SMAA 阈值'), translate=False)
        ui.label(text=text(context, 'Render', '渲染'), translate=False)
        ui.prop(settings, 'antialias_threshold_render', text=text(context, 'SMAA Threshold', 'SMAA 阈值'),
                translate=False)
        ui.prop(settings, 'aa_samples', text=text(context, 'SSAA Samples', 'SSAA 采样数'), translate=False)
        blur = ui.column()
        blur.active = render.use_motion_blur
        blur.prop(settings, 'motion_blur_steps')
        ui.separator()
        ui.prop(render, 'use_simplify', text=text(context, 'Scene Simplify', '全场景简化'), translate=False)
        col = ui.column()
        col.active = render.use_simplify
        col.prop(render, 'simplify_gpencil', text=text(context, 'Simplify Grease Pencil', '简化蜡笔'), translate=False)
        group = col.column()
        group.active = render.use_simplify and render.simplify_gpencil
        for prop in ('onplay', 'view_fill', 'modifier', 'shader_fx', 'tint', 'antialiasing'):
            group.prop(render, 'simplify_gpencil_' + prop)


def run(context, suffix, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release
    source = target(context, suffix)
    if not source:
        return {'CANCELLED'}

    def open_control(ctx, _token):
        if target(ctx, suffix) != source:
            return {'CANCELLED'}
        if suffix == NAMES:
            return bpy.ops.grease_pencil.axismeld_ink_names('INVOKE_DEFAULT', True)
        result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False,
                                       name=VIEW3D_PT_axismeld_ink_globals.__name__, keep_open=True)
        return {'FINISHED'} if 'INTERFACE' in result else result

    return _after_hotbox_release(context, open_control, defer=True)


classes = (GREASE_PENCIL_OT_axismeld_ink_names, VIEW3D_PT_axismeld_ink_globals)
