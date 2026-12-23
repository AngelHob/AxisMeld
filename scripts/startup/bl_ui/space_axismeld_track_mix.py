# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Edit mixing on a single NLA action strip from the Anim tab."""

from dataclasses import dataclass
from functools import partial
from math import isfinite

import bpy
from bpy.props import EnumProperty, FloatProperty, StringProperty
from axismeld import popup_choices


_BLENDS = (('REPLACE', 'Replace', '替换'), ('COMBINE', 'Combine', '组合'),
           ('ADD', 'Add', '相加'), ('SUBTRACT', 'Subtract', '相减'), ('MULTIPLY', 'Multiply', '相乘'))
_ERRORS = (AttributeError, ReferenceError, TypeError, ValueError, RuntimeError, LookupError)


@dataclass(frozen=True)
class _Clip:
    index: int
    uid: int
    name: str
    action: str
    action_uid: int
    slot: int
    selected: bool
    start: float
    end: float
    blend: str
    fade_in: float
    fade_out: float
    animated: bool
    auto: bool
    editable: bool
    fades: bool


def _state(context):
    from . import space_axismeld_dock as dock
    source = dock._animation_track_source(context)
    if (not source or dock._attribute_view(context) not in dock._anim_views or
            context.screen.is_animation_playing or context.window_manager.is_interface_locked):
        return None
    obj = context.active_object
    data = obj.animation_data
    track = data and data.nla_tracks.active
    if not track or track.lock:
        return None
    clips = {}
    for i, s in enumerate(track.strips):
        if s.type != 'CLIP' or not s.action:
            continue
        a = s.action
        edit = bool(a.is_editable and not a.library and not a.override_library and
                    not s.is_property_readonly('blend_type'))
        fades = (not s.use_auto_blend and not s.use_animated_influence and
                 not s.is_property_readonly('blend_in') and not s.is_property_readonly('blend_out'))
        clips[str(i)] = _Clip(i, s.as_pointer(), s.name, a.name, a.session_uid, s.action_slot_handle,
                              s.select, s.frame_start, s.frame_end, s.blend_type, s.blend_in, s.blend_out,
                              s.use_animated_influence, s.use_auto_blend, edit, fades)
    if not clips:
        return None
    stamp = repr((source, obj.name, track.as_pointer(), track.name, len(track.strips), clips))
    return stamp, track, clips


def draw_settings(layout, context):
    from .space_axismeld_layout import _t
    state = _state(context)
    row = layout.row()
    row.enabled = bool(state and any(c.editable for c in state[2].values()))
    row.operator_context = 'INVOKE_DEFAULT'
    op = row.operator('anim.axismeld_track_mix', icon='NLA', translate=False,
                      text=_t(context, 'NLA Action Strip Blending…', 'NLA 动作条带混合…'))
    op.token = state[0] if state else ''


def _set(strip, blend, fade_in, fade_out):
    # RNA limits each fade to the space left by its peer. Apply reductions first.
    if fade_in is not None:
        values = (('blend_in', fade_in), ('blend_out', fade_out))
        for key, value in sorted(values, key=lambda item: item[1] - getattr(strip, item[0])):
            if getattr(strip, key) != value:
                setattr(strip, key, value)
        if strip.blend_in != fade_in or strip.blend_out != fade_out:
            raise ValueError('NLA fade was clamped')
    if strip.blend_type != blend:
        strip.blend_type = blend
    if strip.blend_type != blend:
        raise ValueError('NLA blending unavailable')


class ANIM_OT_axismeld_track_mix(bpy.types.Operator):
    bl_idname = 'anim.axismeld_track_mix'
    bl_label = 'NLA Action Strip Blending'
    bl_options = {'INTERNAL', 'UNDO'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    clip: EnumProperty(items=popup_choices.items('clip'), options={'SKIP_SAVE'})
    blend: EnumProperty(items=popup_choices.items('blend'), options={'SKIP_SAVE'})
    fade_in: FloatProperty(min=0, precision=3, options={'SKIP_SAVE'})
    fade_out: FloatProperty(min=0, precision=3, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, _props):
        from .space_axismeld_layout import _t
        return _t(context, 'Choose an unlocked track with a local Action strip. Exit Tweak Mode first.',
                  '请先退出微调模式，选择含本地动作条带的未锁定轨道。')

    def _load(self):
        self._loaded = self.clip
        item = self._clips.get(self.clip)
        if item:
            self.blend = item.blend
            self.fade_in, self.fade_out = item.fade_in, item.fade_out

    def invoke(self, context, _event):
        from .space_axismeld_layout import _t
        tr = partial(_t, context)
        state = _state(context)
        if not state or state[0] != self.token:
            self.report({'WARNING'}, tr('Track changed. Reopen the menu.', '轨道已变化，请重新打开菜单。'))
            return {'CANCELLED'}
        self._original, track, self._clips = state
        self._owner = f'{context.active_object.name} · {track.name}'
        self._weights = {key: track.strips[c.index].influence for key, c in self._clips.items()}
        selected = [key for key, c in self._clips.items() if c.selected]
        choices = [('NONE', tr('Choose a strip', '请选择条带'), '', 0)]
        for key, c in self._clips.items():
            label = f'{c.index + 1} · {c.name} [{c.start:g} – {c.end:g}]'
            choices.append((key, label, c.action, c.index + 1))
        popup_choices.bind(self, clip=choices,
                           blend=[(key, tr(en, zh), '', i) for i, (key, en, zh) in enumerate(_BLENDS)])
        self.clip = (selected[0] if len(selected) == 1 else
                     next(iter(self._clips)) if len(self._clips) == 1 else 'NONE')
        self._load()
        return context.window_manager.invoke_props_dialog(
            self, width=390, title=tr('NLA Action Strip Blending', 'NLA 动作条带混合'),
            confirm_text=tr('Apply', '应用'))

    def check(self, _context):
        if self.clip != self._loaded:
            self._load()
        return True

    def draw(self, context):
        from .space_axismeld_layout import _t
        tr = partial(_t, context)
        ui = self.layout
        ui.use_property_decorate = False
        ui.label(text=self._owner, icon='NLA', translate=False)
        ui.prop(self, 'clip', text=tr('Strip', '条带'), translate=False)
        item = self._clips.get(self.clip)
        if not item:
            return
        ui.label(text=item.action, icon='ACTION', translate=False)
        if not item.editable:
            ui.label(text=tr('Linked or read-only action strip', '动作条带已链接或只读'),
                     translate=False, icon='ERROR')
            return
        ui.prop(self, 'blend', text=tr('Blending', '混合方式'), translate=False)
        ui.label(text=tr('Influence at opening: {:.3f}', '打开时的影响力读数：{:.3f}').format(
            self._weights[self.clip]), translate=False)
        if item.animated:
            ui.label(text=tr('Animated Influence is on. Edit its curve in the NLA Editor.',
                             '动画影响力已开启。请在 NLA 编辑器中调整曲线。'), translate=False, icon='INFO')
        elif item.auto:
            ui.label(text=tr('Auto Blend sets fades from strip overlap.',
                             '自动混合按条带重叠范围控制淡入淡出。'), translate=False, icon='INFO')
        elif item.fades:
            ui.label(text=tr('Influence follows the fade lengths in frames.',
                             '影响力由淡入淡出的帧数决定。'), translate=False)
            row = ui.row(align=True)
            row.prop(self, 'fade_in', text=tr('In', '淡入'), translate=False)
            row.prop(self, 'fade_out', text=tr('Out', '淡出'), translate=False)
            if self.fade_in + self.fade_out > item.end - item.start:
                ui.label(text=tr('Fades exceed the strip length.', '淡入淡出总长超过条带长度。'),
                         icon='ERROR', translate=False)

    def execute(self, context):
        from .space_axismeld_layout import _t
        tr = partial(_t, context)
        state = _state(context)
        if (not state or state[0] != getattr(self, '_original', None) or self.clip != self._loaded):
            self.report({'WARNING'}, tr('Strip or context changed. Reopen the dialog.',
                                        '条带或上下文已变化，请重新打开对话框。'))
            return {'CANCELLED'}
        _, track, clips = state
        item = clips.get(self.clip)
        if not item or not item.editable:
            self.report({'WARNING'}, tr('Choose a writable action strip.', '请选择可写的动作条带。'))
            return {'CANCELLED'}
        change_fades = item.fades and (self.fade_in, self.fade_out) != (item.fade_in, item.fade_out)
        if change_fades and (not isfinite(self.fade_in + self.fade_out) or
                             self.fade_in + self.fade_out > item.end - item.start):
            self.report({'WARNING'}, tr('Fades must fit within the strip.', '淡入淡出总长不能超过条带长度。'))
            return {'CANCELLED'}
        if not change_fades and self.blend == item.blend:
            return {'CANCELLED'}
        strip = track.strips[item.index]
        try:
            _set(strip, self.blend, self.fade_in if change_fades else None, self.fade_out)
        except _ERRORS:
            try:
                _set(strip, item.blend, item.fade_in if change_fades else None, item.fade_out)
            except _ERRORS:
                self.report({'ERROR'}, tr('Incomplete rollback. Undo this change.',
                                          '未能完整恢复，请撤销此次更改。'))
                return {'FINISHED'}
            self.report({'WARNING'}, tr('Strip settings were not applied.', '未应用条带设置。'))
            return {'CANCELLED'}
        context.area.tag_redraw()
        return {'FINISHED'}


classes = (ANIM_OT_axismeld_track_mix,)
