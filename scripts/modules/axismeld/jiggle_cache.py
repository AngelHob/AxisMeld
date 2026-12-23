# SPDX-License-Identifier: GPL-2.0-or-later
"""Navigate the active Soft Body cache, inspect it or edit its memory simulation range."""

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty

from . import jiggle, menubar_runtime
from .cleanup_selection import _text
from .translations import iface

KEY = 'deform.jiggle_cache'
OPTIONS = KEY + '.options'
ATTRIBUTES = 'deform.jiggle_cache_attributes'
_ACTIONS = {KEY: 'OPEN', OPTIONS: 'RANGE', ATTRIBUTES: 'STATUS'}
_ERRORS = (AttributeError, IndexError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)
_SOURCE = 'Select one visible mesh with an enabled Soft Body goal'
_RANGE = 'Use a single unbaked memory cache for Soft Body'
_CHANGED = 'The viewport, Soft Body or active cache changed'
_PROPS = bpy.types.PointCache.bl_rna.properties


def _current(context, action):
    obj = jiggle._owner(context)
    if not obj.soft_body:
        raise ValueError(_SOURCE)
    mod = next((m for m in obj.modifiers if m.type == 'SOFT_BODY'), None)
    if not mod or not mod.show_viewport or not mod.settings.use_goal:
        raise ValueError(_SOURCE)
    cache = mod.point_cache
    if not cache or cache.id_data != obj:
        raise ValueError(_SOURCE)
    if action != 'STATUS' and any(item.is_baking for item in cache.point_caches):
        raise ValueError('Wait for the current bake to finish')
    if action == 'OPEN':
        from bl_ui.properties_physics_softbody import PHYSICS_PT_softbody_cache
        if context.engine not in PHYSICS_PT_softbody_cache.COMPAT_ENGINES:
            raise ValueError('Native Soft Body cache panel unavailable for this render engine')
    elif action == 'RANGE':
        if (len(cache.point_caches) != 1 or cache.is_baking or cache.is_baked or
                cache.use_external or cache.use_disk_cache or
                any(cache.is_property_readonly(k) for k in ('frame_start', 'frame_end'))):
            raise ValueError(_RANGE)
    return obj, mod, cache


def available(context, command):
    try:
        _current(context, _ACTIONS[command])
        return True, ''
    except ValueError as exc:
        return False, str(exc)
    except _ERRORS:
        return False, _SOURCE


def _playback(scene):
    if scene.use_preview_range:
        return scene.frame_preview_start, scene.frame_preview_end
    return scene.frame_start, scene.frame_end


def _capture(context, action):
    obj, mod, cache = _current(context, action)
    if tuple(obj.users_scene) != (context.scene,):
        raise ValueError('Object shared between scenes')
    motion = jiggle._motion(obj) if action != 'STATUS' else None
    identity = (action, context.window.as_pointer(), context.workspace.session_uid,
                context.screen.session_uid, context.area.as_pointer(), context.space_data.as_pointer(),
                context.scene.session_uid, context.view_layer.as_pointer(), context.engine,
                obj.session_uid, obj.data.session_uid, obj.name, mod.persistent_uid,
                mod.as_pointer(), mod.name, cache.as_pointer(), cache.name, motion,
                tuple(item.as_pointer() for item in cache.point_caches))
    if action == 'RANGE':
        return (identity, (cache.frame_start, cache.frame_end), _playback(context.scene),
                context.scene.frame_current_final, cache.frame_step, cache.is_outdated, cache.is_frame_skip)
    return identity


def _status(layout, context, cache):
    def line(en, zh, value):
        layout.label(text=_text(context, en, zh) + ' · ' + str(value), translate=False)

    storage = (('External', '外部') if cache.use_external else
               ('Disk', '磁盘') if cache.use_disk_cache else ('Memory', '内存'))
    state = (('Baking', '烘焙中') if cache.is_baking else
             ('Baked', '已烘焙') if cache.is_baked else ('Not baked', '未烘焙'))
    line('Cache slots', '缓存槽数量', len(cache.point_caches))
    line('Storage', '存储方式', _text(context, *storage))
    line('Simulation', '模拟区间', f'{cache.frame_start} … {cache.frame_end}')
    line('Step', '步长', cache.frame_step)
    line('Bake', '烘焙', _text(context, *state))
    for en, zh, flag in (('Outdated', '已过期', cache.is_outdated),
                         ('Skipped frames', '有跳帧', cache.is_frame_skip)):
        line(en, zh, _text(context, 'Yes', '是') if flag else _text(context, 'No', '否'))


def _show(context, action, stamp):
    from bl_ui.properties_physics_common import point_cache_ui
    from bl_ui.properties_physics_softbody import softbody_panel_enabled

    def draw(popup, ctx):
        layout = popup.layout
        try:
            if _capture(ctx, action) != stamp:
                raise ValueError(_CHANGED)
            obj, mod, cache = _current(ctx, action)
        except _ERRORS:
            layout.label(text=iface(_CHANGED), icon='ERROR', translate=False)
            return
        layout.label(text=obj.name + ' · ' + mod.name, icon='MOD_PHYSICS', translate=False)
        layout.label(text=_text(ctx, 'Active Cache', '活动缓存') + ' · ' +
                     (cache.name or _text(ctx, 'Unnamed', '未命名')), translate=False)
        if action == 'STATUS':
            _status(layout, ctx, cache)
            return
        warning = layout.box()
        warning.alert = True
        warning.label(text=_text(ctx, 'Changing disk storage or baking can write or clear caches.',
                                 '切换磁盘缓存或烘焙可能写入、清空缓存。'), icon='ERROR', translate=False)
        warning.label(text=_text(ctx, 'The All buttons below affect the entire scene.',
                                 '底部带“全部”的操作会影响整个场景。'), translate=False)
        # Same binding as PHYSICS_PT_softbody_cache.draw. The native UI owns every action.
        point_cache_ui(popup, cache, softbody_panel_enabled(mod), 'SOFTBODY')

    context.window_manager.popover(draw, ui_units_x=27 if action == 'OPEN' else 20)
    return {'FINISHED'}


class OBJECT_OT_axismeld_jiggle_cache(bpy.types.Operator):
    bl_idname = 'object.axismeld_jiggle_cache'
    bl_label = 'Soft Body Cache'
    bl_options = {'INTERNAL'}

    action: EnumProperty(items=(('OPEN', 'Native Cache Panel', ''), ('STATUS', 'Cache Status', '')),
                         options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        from bl_ui.space_axismeld_dock import _after_hotbox_release

        action = self.action
        try:
            stamp = _capture(context, action)
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _SOURCE))
            return {'CANCELLED'}

        def show(ctx, _token):
            if _capture(ctx, action) != stamp:
                return {'CANCELLED'}
            return _show(ctx, action, stamp)

        return _after_hotbox_release(context, show, defer=True)


def _set_limits(cache, start, end):
    if start > cache.frame_end:
        cache.frame_end = end
    if cache.frame_start != start:
        cache.frame_start = start
    if cache.frame_end != end:
        cache.frame_end = end
    if (cache.frame_start, cache.frame_end) != (start, end):
        raise RuntimeError


class OBJECT_OT_axismeld_jiggle_cache_range(bpy.types.Operator):
    bl_idname = 'object.axismeld_jiggle_cache_range'
    bl_label = 'Soft Body Memory Cache Range'
    bl_options = {'INTERNAL', 'UNDO'}

    use_playback: BoolProperty(options={'SKIP_SAVE'})
    start: IntProperty(min=_PROPS['frame_start'].hard_min, max=_PROPS['frame_start'].hard_max,
                       options={'SKIP_SAVE'})
    end: IntProperty(min=_PROPS['frame_end'].hard_min, max=_PROPS['frame_end'].hard_max,
                     default=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._source = _capture(context, 'RANGE')
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _RANGE))
            return {'CANCELLED'}
        self.start, self.end = self._source[1]
        self.use_playback = False
        return context.window_manager.invoke_props_dialog(
            self, width=410, title=_text(context, self.bl_label, '软体内存缓存范围'),
            confirm_text=_text(context, 'Apply Range', '应用范围'), translate=False)

    def _limits(self):
        return self._source[2] if self.use_playback else (self.start, self.end)

    def check(self, context):
        return True

    def draw(self, context):
        layout = self.layout
        identity, old, playback = self._source[:3]
        layout.label(text=identity[11] + ' · ' + identity[14], icon='MOD_PHYSICS', translate=False)
        layout.label(text=_text(context, 'Current range', '当前区间') + f' · {old[0]} … {old[1]}',
                     translate=False)
        layout.prop(self, 'use_playback', text=_text(context, 'Use playback range', '使用播放范围') +
                    f' · {playback[0]} … {playback[1]}', translate=False)
        if not self.use_playback:
            row = layout.row(align=True)
            row.prop(self, 'start', text=_text(context, 'Start', '起始'), translate=False)
            row.prop(self, 'end', text=_text(context, 'End', '结束'), translate=False)
        start, end = self._limits()
        if end < max(1, start):
            layout.label(text=_text(context, 'End must be at least 1 and not before Start.',
                                    '结束帧至少为 1 且不得早于起始帧。'), icon='ERROR', translate=False)
        layout.label(text=_text(context, 'No bake or disk writes. Replay may be needed.',
                                '不烘焙、不写盘。调整后可能需顺播重算。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                if _capture(ctx, 'RANGE') != self._source:
                    raise ValueError(_CHANGED)
                before = self._source[1]
                start, end = self._limits()
                if end < max(1, start) or before == (start, end):
                    return {'CANCELLED'}
                self._token = ''
                cache = _current(ctx, 'RANGE')[2]
                try:
                    _set_limits(cache, start, end)
                except _ERRORS:
                    try:
                        _set_limits(cache, *before)
                    except _ERRORS:
                        self.report({'ERROR'}, _text(context, 'Incomplete rollback. Undo this operation.',
                                                     '回滚未完成，请撤销本次操作。'))
                        return {'FINISHED'}
                    raise
                ctx.area.tag_redraw()
                return {'FINISHED'}
        except _ERRORS:
            self.report({'WARNING'}, iface(_CHANGED))
            return {'CANCELLED'}


COMMAND_POLLS = {key: (lambda context, command=key: available(context, command)[0]) for key in _ACTIONS}
classes = (OBJECT_OT_axismeld_jiggle_cache, OBJECT_OT_axismeld_jiggle_cache_range)
