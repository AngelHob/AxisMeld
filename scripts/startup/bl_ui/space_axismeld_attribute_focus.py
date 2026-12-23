# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""The Attribute Editor's Focus menu. Selection and the saved pin are separate."""

from dataclasses import dataclass, field

import bpy
from bpy.props import StringProperty
from axismeld import context_view
from . import space_axismeld_attribute_pin as pins
from .space_axismeld_layout import _t, is_maya_panel


@dataclass
class _History:
    active: int = 0
    visits: list = field(default_factory=list)
    item: object = None


_views = {}


def clear():
    _views.clear()


def _history(context):
    key = pins._view(context)
    if key not in _views:
        if len(_views) >= 128:
            del _views[next(iter(_views))]
        _views[key] = _History()
    return _views[key]


def _here(context):
    from . import space_axismeld_dock as dock
    return (context.mode == 'OBJECT' and context.area and context.area.type == 'VIEW_3D' and
            is_maya_panel(context) and context.space_data == context.area.spaces.active and
            dock._current(context.area) == dock._ATTRIBUTE and
            context.scene == context.window.scene and context.view_layer == context.window.view_layer and
            context.active_object == context.view_layer.objects.active)


def _active(context):
    obj = context.active_object
    return obj.session_uid if obj and obj.select_get(view_layer=context.view_layer) else 0


def _visible(context, obj):
    return (obj and not obj.library and not obj.override_library and not obj.is_evaluated and
            not obj.is_runtime_data and obj.mode == 'OBJECT' and obj == context.view_layer.objects.get(obj.name) and
            obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) and
            not context_view.camera_hidden(context, obj))


def _record(history, obj):
    uid = obj.session_uid
    history.visits = [(uid, obj.name)] + [entry for entry in history.visits if entry[0] != uid][:23]


def observe(context):
    """Only on a visible AE draw. A redraw alone must not reorder or refill a cleared list."""
    if not _here(context):
        follow(context)
        return
    history = _history(context)
    uid = _active(context)
    if history.active != uid:
        history.active = uid
        history.item = None
        if uid and _visible(context, context.active_object):
            _record(history, context.active_object)


def follow(context):
    history = _views.get(pins._view(context))
    if history:
        history.item = None


def preview(context):
    history = _views.get(pins._view(context))
    if history and history.item:
        if context.mode != 'OBJECT' or history.active != _active(context):
            history.item = None
        else:
            return history.item
    return None


def show(context, obj):
    """Use the bound object body. No active-base switch, selection operation or mode change."""
    if not _here(context) or not _visible(context, obj):
        return False
    history = _history(context)
    history.active = _active(context)
    _record(history, obj)
    pins.follow(context)
    history.item = pins.object_page(obj)
    context.area.tag_redraw()
    return True


def _stamp(context, history):
    return str(hash((pins._view(context), context.area.as_pointer(), context.view_layer.as_pointer(),
                     _active(context), tuple(history.visits), history.item.number if history.item else '')))


def _recent(context, history):
    # A renamed ID can be found by session_uid. Resolve all misses in one pass, only on menu open.
    objects = context.view_layer.objects
    found = {}
    for uid, name in history.visits:
        obj = objects.get(name)
        if obj and obj.session_uid == uid:
            found[uid] = obj
    if len(found) != len(history.visits):
        wanted = {uid for uid, _ in history.visits} - found.keys()
        for obj in objects:
            if obj.session_uid in wanted:
                found[obj.session_uid] = obj
                wanted.remove(obj.session_uid)
                if not wanted:
                    break
    for uid, _ in history.visits:
        obj = found.get(uid)
        if _visible(context, obj):
            yield obj


class UI_OT_axismeld_attribute_focus(bpy.types.Operator):
    bl_idname = 'ui.axismeld_attribute_focus'
    bl_label = 'Attribute Editor Focus'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    object_name: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        if props.choice == 'FOLLOW':
            return _t(context, 'Follow the current selection again', '重新跟随当前选择')
        if props.choice == 'CLEAR':
            return _t(context, 'Clear the history of this editor', '清除此属性编辑器的访问历史')
        return _t(context, 'View this object without changing the selection', '查看此物体，保持场景选区')

    def execute(self, context):
        if not _here(context):
            return {'CANCELLED'}
        history = _history(context)
        if self.source != _stamp(context, history):
            return {'CANCELLED'}
        if self.choice == 'CLEAR':
            history.visits.clear()
        elif self.choice == 'FOLLOW':
            follow(context)
            pins.follow(context)
        else:
            obj = context.view_layer.objects.get(self.object_name)
            if (not obj or self.choice != str(obj.session_uid) or
                    not any(uid == obj.session_uid for uid, _ in history.visits) or not show(context, obj)):
                return {'CANCELLED'}
        context.area.tag_redraw()
        return {'FINISHED'}


def _button(layout, context, text, choice, icon, obj=None):
    layout.operator_context = 'EXEC_DEFAULT'
    op = layout.operator('ui.axismeld_attribute_focus', text=text, icon=icon, translate=False)
    op.source = _stamp(context, _history(context))
    op.choice = choice
    if obj:
        op.object_name = obj.name


def draw_follow(layout, context):
    _button(layout, context, _t(context, 'Back to Selection', '返回所选'), 'FOLLOW', 'LOOP_BACK')


def draw(layout, context):
    if not _here(context):
        return
    history = _history(context)
    pin = pins.current(context)
    if preview(context) or (pin and pin.active):
        draw_follow(layout, context)
        layout.separator()
    items = tuple(_recent(context, history))
    if not items:
        layout.label(text=_t(context, 'No recent objects', '暂无最近物体'), translate=False)
    for obj in items:
        icon = bpy.types.Object.bl_rna.properties['type'].enum_items[obj.type].icon
        _button(layout, context, obj.name, str(obj.session_uid), icon, obj)
    if history.visits:
        layout.separator()
        _button(layout, context, _t(context, 'Clear History', '清空历史'), 'CLEAR', 'X')


classes = (UI_OT_axismeld_attribute_focus,)
