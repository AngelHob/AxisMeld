# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate menu aliases for native Grease Pencil brush asset operations."""

import os

import bpy

from . import generate_draw

SAVE = 'save_brush_preset'
RESET = 'reset_template_brush'
SUPPORTED = frozenset({SAVE, RESET})
COMMANDS = frozenset('generate.' + suffix for suffix in SUPPORTED)
_ERRORS = generate_draw._ERRORS + (OSError,)


def _text(en, zh):
    return zh if bpy.app.translations.locale.startswith('zh') else en


def available(context, command, *, cache=None):
    from .hotbox_generate import _view

    try:
        suffix = command.removeprefix('generate.')
        if suffix not in SUPPORTED:
            return False, 'Unknown Generate command'
        if not _view(context) or context.window.screen != context.screen:
            return False, 'Stop playback and use the original Maya viewport'
        ok, reason = generate_draw.available(context, 'template_brush_settings')
        if not ok:
            return False, reason
        brush = generate_draw._brush(context)
        ref = context.tool_settings.gpencil_paint.brush_asset_reference
        if not brush.asset_data or not ref or not ref.relative_asset_identifier:
            return False, 'Choose a Grease Pencil brush asset'
        if suffix == SAVE:
            if not bpy.ops.brush.asset_save_as.poll():
                return False, 'Save as Brush Asset is unavailable'
        else:
            if not brush.library or ref.asset_library_type == 'LOCAL':
                return False, 'Assets in the current file cannot be reverted'
            if not brush.has_unsaved_changes:
                return False, 'The brush has no unsaved changes'
            if not bpy.ops.brush.asset_revert.poll():
                return False, 'The brush cannot be reloaded from its asset library'
        return True, ''
    except _ERRORS:
        return False, 'Grease Pencil drawing is unavailable'


def target(context, command, *, cache=None):
    from .hotbox_generate import _target

    try:
        if not available(context, command)[0]:
            return None
        brush = generate_draw._brush(context)
        ref = context.tool_settings.gpencil_paint.brush_asset_reference
        return (command.removeprefix('generate.'), context.window.as_pointer(),
                context.screen.session_uid, context.area.as_pointer(), context.space_data.as_pointer(),
                _target(context), brush.name, brush.has_unsaved_changes, ref.asset_library_type,
                ref.asset_library_identifier, ref.relative_asset_identifier,
                brush.library.filepath if brush.library else '')
    except _ERRORS:
        return None


class PAINT_OT_axismeld_revert_gp_brush(bpy.types.Operator):
    bl_idname = 'paint.axismeld_revert_gp_brush'
    bl_label = 'Revert Grease Pencil Brush'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        self._source = target(context, RESET)
        if not self._source or context.window.modal_operators:
            return {'CANCELLED'}
        self._name = generate_draw._brush(context).name
        return context.window_manager.invoke_props_dialog(
            self, width=420, cancel_default=True,
            title=_text('Revert Grease Pencil Brush', '还原蜡笔笔刷资产'),
            confirm_text=_text('Discard Changes and Reload', '放弃修改并重新加载'))

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._name, icon='BRUSH_DATA', translate=False)
        layout.label(text=_text('Discard unsaved brush changes. This cannot be undone.',
                                '将丢弃笔刷未保存的修改，此操作无法撤销。'), icon='ERROR', translate=False)
        layout.label(text=_text('Other uses of this brush may be affected.',
                                '其他共用此笔刷的地方也可能受影响。'), translate=False)
        layout.label(text=_text('Reload failure may activate the default brush.',
                                '重新加载失败时可能切换到默认笔刷。'), translate=False)

    def execute(self, context):
        source = getattr(self, '_source', None)
        if not source or source != target(context, RESET):
            self.report({'WARNING'}, _text('The active brush or source changed', '当前笔刷或来源已改变'))
            return {'CANCELLED'}
        self._source = None
        # Native revert unloads the old ID even if re-linking fails. Do not hold a brush RNA
        # reference across the call, or attempt to reload a missing library.
        try:
            if not os.path.isfile(bpy.path.abspath(source[-1])):
                self.report({'WARNING'}, _text('Brush library file not found', '未找到笔刷资产库文件'))
                return {'CANCELLED'}
            return bpy.ops.brush.asset_revert('EXEC_DEFAULT', False)
        except _ERRORS:
            self.report({'ERROR'}, _text('Unable to reload the brush asset', '无法重新加载笔刷资产'))
            return {'CANCELLED'}


def run(context, command, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    source = target(context, command)
    if not source:
        return {'CANCELLED'}

    def open_dialog(ctx, _token):
        if ctx.window.modal_operators or target(ctx, command) != source:
            return {'CANCELLED'}
        if source[0] == SAVE:
            # Even without an external user library, the native dialog can save a local copy.
            return bpy.ops.brush.asset_save_as('INVOKE_DEFAULT', False, asset_library_reference='LOCAL')
        return bpy.ops.paint.axismeld_revert_gp_brush('INVOKE_DEFAULT', False)

    return _after_hotbox_release(context, open_dialog, defer=True)


classes = (PAINT_OT_axismeld_revert_gp_brush,)
