# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Assign a material to a single unambiguous, latest-timed native stroke."""

from array import array
from math import isfinite

import bpy

from . import context_view, menubar_runtime, set_management
from .custom_axis import text
from .hotbox_generate import _view
from .translations import iface

KEY = 'apply_settings_to_last_stroke'
SUPPORTED = frozenset({KEY})
_NEED = 'Use one editable Grease Pencil drawing keyframe in Draw or Object Mode'
_TIME = 'The active drawing needs one stroke with a unique latest recorded start time'
_STYLE = 'Use a different visible unlocked stroke material and a single stroke without a shared fill'
_CHANGED = 'The active drawing or material changed. Reopen the command'
_ERRORS = (AttributeError, IndexError, KeyError, MemoryError, ReferenceError, RuntimeError, TypeError, ValueError)


def _slot(obj, index):
    if not 0 <= index < len(obj.material_slots):
        raise ValueError(_STYLE)
    mat = obj.material_slots[index].material
    style = mat.grease_pencil if mat else None
    if not style or style.hide or style.lock or not style.show_stroke or not style.color[3]:
        raise ValueError(_STYLE)
    return index, mat.session_uid, mat.name_full


def _record(ctx, *, full=False):
    obj = ctx.active_object
    edit = ctx.preferences.edit
    if (not _view(ctx) or ctx.mode not in {'OBJECT', 'PAINT_GREASE_PENCIL'} or not obj or
            obj.type != 'GREASEPENCIL' or obj.hide_select or not edit.use_global_undo or not edit.undo_steps or
            ctx.tool_settings.use_grease_pencil_multi_frame_editing or
            tuple(ctx.selected_objects) != (obj,) or obj.data.users - int(obj.data.use_fake_user) != 1 or
            not obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) or
            context_view.camera_hidden(ctx, obj) or not all(set_management.writable(x) for x in
                                                           (ctx.scene, obj, obj.data))):
        raise ValueError(_NEED)
    layer = obj.data.layers.active
    if (not layer or obj.data.layer_groups or layer.hide or layer.lock or layer.lock_frame or layer.opacity <= 0 or
            layer.viewlayer_render or (layer.use_masks and layer.mask_layers)):
        raise ValueError(_NEED)
    frame = layer.current_frame()
    drawing = frame.drawing if frame else None
    if not drawing or frame.frame_number != ctx.scene.frame_current or drawing.user_count != 1:
        raise ValueError(_NEED)
    count = len(drawing.curve_offsets) - 1
    attr = drawing.attributes.get('init_time')
    if (not attr or attr.domain != 'CURVE' or attr.data_type != 'FLOAT' or
            not 1 <= count <= 50000 or len(attr.data) != count):
        raise ValueError(_TIME)
    goal = _slot(obj, obj.active_material_index)
    stamp = (ctx.scene.session_uid, ctx.view_layer.as_pointer(), ctx.space_data.as_pointer(),
             obj.session_uid, obj.data.session_uid, obj.name_full, layer.as_pointer(), layer.name,
             frame.frame_number, drawing.as_pointer(), ctx.mode, count, goal)
    if not full:
        return stamp, None
    times = array('f', [0]) * count
    attr.data.foreach_get('value', times)
    latest = max(times)
    if latest <= 0 or times.count(latest) != 1 or not all(map(isfinite, times)):
        raise ValueError(_TIME)
    index = times.index(latest)
    stroke = drawing.strokes[index]
    attr = drawing.attributes.get('material_index')
    if (stroke.hide_stroke or stroke.fill_id or stroke.material_index == goal[0] or
            (attr and (attr.domain != 'CURVE' or attr.data_type != 'INT'))):
        raise ValueError(_STYLE)
    old = _slot(obj, stroke.material_index)
    return (*stamp, index, latest, old, bool(attr), len(stroke.points)), drawing


def available(context, suffix, *, cache=None):
    try:
        _record(context)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _NEED


def target(context, suffix, *, cache=None):
    try:
        return _record(context, full=True)[0]
    except _ERRORS:
        return None


class GREASE_PENCIL_OT_axismeld_ink_latest(bpy.types.Operator):
    bl_idname = 'grease_pencil.axismeld_ink_latest'
    bl_label = 'Assign Material to Latest Timed Stroke'
    bl_options = {'INTERNAL', 'UNDO'}

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        if not self._origin:
            return {'CANCELLED'}
        try:
            self._stamp = _record(context, full=True)[0]
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _NEED))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=480, title=text(context, self.bl_label, '给记录时间最晚的笔画指定材质'),
            confirm_text=text(context, 'Assign', '指定'), translate=False)

    def draw(self, context):
        ui = self.layout
        s = self._stamp
        ui.label(text=f'{s[5]}   ·   {s[7]}', icon='OUTLINER_DATA_GP_LAYER', translate=False)
        ui.label(text=text(context, f'Frame {s[8]}  ·  Stroke {s[13] + 1} of {s[11]}  ·  {s[-1]} points',
                           f'第 {s[8]} 帧  ·  第 {s[13] + 1} / {s[11]} 笔  ·  {s[-1]} 个点'), translate=False)
        ui.label(text=f'{s[15][2]}  →  {s[12][2]}', icon='MATERIAL', translate=False)
        ui.label(text=text(context, 'Recorded start time can differ from edit order after reopening.',
                           '重开文件后，记录的起笔时间可能与编辑顺序不同。'), translate=False, icon='INFO')

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            try:
                stamp, drawing = _record(ctx, full=True)
                if stamp != self._stamp:
                    raise ValueError
            except _ERRORS:
                self.report({'WARNING'}, iface(_CHANGED))
                return {'CANCELLED'}
            index, old, new, existed = stamp[13], stamp[15][0], stamp[12][0], stamp[16]
            try:
                drawing.strokes[index].material_index = new
                if drawing.strokes[index].material_index != new:
                    raise ValueError
                ctx.active_object.data.update_tag()
                ctx.area.tag_redraw()
            except _ERRORS:
                try:
                    if existed:
                        drawing.strokes[index].material_index = old
                    elif attr := drawing.attributes.get('material_index'):
                        drawing.attributes.remove(attr)
                    ctx.active_object.data.update_tag()
                except _ERRORS:
                    self.report({'WARNING'}, text(ctx, 'Incomplete edit. Undo this operation.',
                                                 '未能完整恢复，请撤销本次操作。'))
                    return {'FINISHED'}
                return {'CANCELLED'}
        return {'FINISHED'}


def run(context, suffix, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    try:
        # A full scan belongs to command execution, never the hotbox draw loop.
        expected = _record(context)[0]
        stroke = target(context, suffix)
    except _ERRORS:
        return {'CANCELLED'}

    def open_panel(ctx, _token):
        try:
            if _record(ctx)[0] != expected or target(ctx, suffix) != stroke:
                return {'CANCELLED'}
        except _ERRORS:
            return {'CANCELLED'}
        # Invoke explains ambiguous or missing timestamps after the hotbox closes.
        return bpy.ops.grease_pencil.axismeld_ink_latest('INVOKE_DEFAULT', True)

    return _after_hotbox_release(context, open_panel, defer=True)


classes = (GREASE_PENCIL_OT_axismeld_ink_latest,)
