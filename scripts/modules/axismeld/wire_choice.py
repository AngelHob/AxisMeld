# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Choose one registered wire operation without changing the active mesh."""

from functools import partial

import bpy
from bpy.props import EnumProperty, StringProperty

from . import menubar_runtime, popup_choices, wire_controls, wire_rest as wire
from .cleanup_selection import _text


_ACTIONS = {
    'GROUP': ('Group the control and reference under a new Empty', '将控制线与基准副本编组至新空物体'),
    'REMOVE': ('Detach the target and keep the modifier and curves', '仅解除目标，保留修改器和曲线'),
    'RESET': ('Retarget to a new non-rendering rest copy', '将修改器指向不参与渲染的新基准副本'),
}


def _candidate(context, obj, action):
    if obj.hide_select or not wire._eligible(context, obj):
        return False
    rest = wire._records[obj.session_uid]
    return action != 'GROUP' or bool(rest.reference and not rest.parent_uid)


def _available(action, context):
    active = context.active_object
    if (action not in _ACTIONS or context.mode != 'OBJECT' or not active or active.type != 'MESH' or
            context.view_layer.objects.active != active or not active.select_get() or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps):
        return False
    selected = context.selected_objects
    return 1 <= len(selected) <= 32 and any(_candidate(context, obj, action) for obj in selected)


def _plan(context, action):
    if not _available(action, context):
        return None
    states = {}
    selected = sorted(context.selected_objects, key=lambda o: o.session_uid)
    for obj in selected:
        if not _candidate(context, obj, action):
            continue
        state = wire._snapshot(context, obj)
        if not state or (action == 'RESET' and wire._at_rest(state[1], state[0].shape)):
            continue
        if action == 'GROUP':
            # Full dependency and ownership checks stay in _group, once, for the chosen pair.
            ref = context.view_layer.objects.get(state[0].reference[0])
            if (not ref or ref.type != 'CURVE' or not ref.hide_render or ref.hide_select or
                    not ref.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                    wire._reference(ref) != state[0].reference):
                continue
        states[str(obj.session_uid)] = state
    if not states:
        return None
    return action, context.active_object.session_uid, tuple(o.session_uid for o in selected), states


class OBJECT_OT_axismeld_wire_choice(bpy.types.Operator):
    bl_idname = 'object.axismeld_wire_choice'
    bl_label = 'Choose Wire Binding'
    bl_options = {'INTERNAL', 'UNDO'}

    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: EnumProperty(items=popup_choices.items('target'), options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._token = menubar_runtime.source_token(context)
        self._plan = _plan(context, self.action)
        if not self._token or not self._plan:
            self.report({'WARNING'}, _text(context, 'No eligible selected wire binding in this session.',
                                           '所选网格没有适用于此操作的本次会话曲线绑定。'))
            return {'CANCELLED'}
        items = [('NONE', _text(context, 'Choose a mesh…', '请选择网格…'), '')]
        items.extend((uid, state[2], ' / '.join(state[3:5])) for uid, state in self._plan[-1].items())
        popup_choices.bind(self, target=items)
        self.target = 'NONE'
        return context.window_manager.invoke_props_dialog(
            self, width=475, title=_text(context, 'Choose Wire Binding', '选择曲线绑定'), translate=False,
            confirm_text=_text(context, 'Apply to One Binding', '仅应用到所选绑定'))

    def draw(self, context):
        layout = self.layout
        layout.label(text=_text(context, *_ACTIONS[self._plan[0]]), translate=False)
        layout.prop(self, 'target', text=_text(context, 'Mesh', '网格'), translate=False)
        state = self._plan[-1].get(self.target)
        if state:
            layout.label(text=state[3], icon='MOD_CURVE', translate=False)
            layout.label(text=state[4], icon='CURVE_DATA', translate=False)
            if self._plan[0] == 'GROUP':
                layout.label(text=state[0].reference[0], icon='CURVE_DATA', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source or not getattr(self, '_plan', None) or self.target not in self._plan[-1]:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            if _plan(ctx, self.action) != self._plan:
                self.report({'WARNING'}, _text(ctx, 'Selection or binding changed. Reopen the options.',
                                               '选择或绑定已变化，请重新打开选项。'))
                return {'CANCELLED'}
            obj = next(o for o in ctx.selected_objects if str(o.session_uid) == self.target)
            state = self._plan[-1][self.target]
            try:
                if self.action == 'GROUP':
                    wire_controls._group(ctx, state[0], obj=obj)
                else:
                    wire._apply(ctx, self.action, state, obj=obj)
            except Exception as error:
                if error.__context__ is not None:
                    self.report({'WARNING'}, _text(ctx, 'Curve cleanup incomplete. Undo this operation.',
                                                   '曲线清理未完成，请撤销本次操作。'))
                    return {'FINISHED'}
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {
    'deform.wire_parent.options': partial(_available, 'GROUP'),
    'deform.wire_reset.options': partial(_available, 'RESET'),
    'deform.wire_detach.options': partial(_available, 'REMOVE'),
}
classes = (OBJECT_OT_axismeld_wire_choice,)
