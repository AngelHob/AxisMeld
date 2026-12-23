# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Keep one ID in a particular Attribute Editor, without borrowing the current selection."""

from dataclasses import dataclass
from itertools import count

import bpy
from bpy.props import StringProperty

from .space_axismeld_layout import _t, is_maya_panel
from . import space_axismeld_attribute_tabs as tabs


_serial = count(1)
_pins = {}


@dataclass
class _Pin:
    number: str
    owner: int
    name: str
    page: str
    data: int
    active: bool = True
    missing_count: int = -1


def reset():
    _pins.clear()


def _view(context):
    return (context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
            context.space_data.as_pointer(), context.scene.session_uid, context.view_layer.name)


def current(context):
    return _pins.get(_view(context)) if context.mode == 'OBJECT' else None


def follow(context):
    pin = current(context)
    if pin:
        pin.active = False
        pin.number = str(next(_serial))


def object_page(obj):
    return _Pin(str(next(_serial)), obj.session_uid, obj.name, 'OBJECT', obj.session_uid)


def _keep(context, pin):
    # Keep views in inactive workspaces too. Prune only editors that were closed.
    live = {(screen.session_uid, space.as_pointer()) for screen in bpy.data.screens
            for area in screen.areas for space in area.spaces if space.type == 'VIEW_3D'}
    for saved in tuple(_pins):
        if saved[2:4] not in live:
            del _pins[saved]
    _pins[_view(context)] = pin


def _candidate(context):
    from . import space_axismeld_dock as dock
    obj = context.active_object
    if (not obj or context.mode != 'OBJECT' or dock._target(context) != obj or
            obj != context.view_layer.objects.active or obj.library or obj.is_evaluated):
        return None
    page = dock._attribute_page(context, dock._attribute_pages(context))
    if page == 'OBJECT' or tabs.resolve(obj, page) is not None:
        data = obj
    elif page in {'SHAPE', 'DATA'}:
        data = obj.data
    elif page == 'MATERIAL':
        data = obj.active_material
    else:
        return None
    if not data or data.library or data.is_evaluated:
        return None
    return obj, page, data


def _stamp(context, target):
    obj, page, data = target
    return str(hash((_view(context), obj.session_uid, page, data.session_uid, tabs.signature(context, obj))))


def _resolve(context, pin):
    # Names are only a lookup accelerator. Replacing an object with another of the same
    # name cannot take over its pinned page, even after a scene undo.
    values = bpy.data.materials if pin.page == 'MATERIAL' else context.view_layer.objects
    expected = pin.data if pin.page == 'MATERIAL' else pin.owner
    item = values.get(pin.name)
    if not item or item.session_uid != expected:
        if pin.missing_count == len(values):
            return None
        item = next((value for value in values if value.session_uid == expected), None)
        if not item:
            pin.missing_count = len(values)
            return None
    pin.missing_count = -1
    if item.library or item.is_evaluated:
        return None
    pin.name = item.name
    if pin.page == 'MATERIAL':
        return item
    if item.mode != 'OBJECT':
        return None
    if pin.page in {'SHAPE', 'DATA'}:
        if not item.data or item.data.session_uid != pin.data or item.data.library:
            return None
    elif pin.page != 'OBJECT' and tabs.resolve(item, pin.page) is None:
        return None
    return item


class UI_OT_axismeld_attribute_hold(bpy.types.Operator):
    bl_idname = 'ui.axismeld_attribute_hold'
    bl_label = 'Pin in Attribute Editor'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        if props.action == 'CLEAR':
            return _t(context, 'Unpin this tab and follow the selection', '解除固定并跟随当前选择')
        if props.action == 'RETURN':
            return _t(context, 'Return to the pinned tab', '返回固定的页签')
        return _t(context, 'Keep this tab here when the selection changes', '选择改变时仍在这里保留此页签')

    def execute(self, context):
        from . import space_axismeld_dock as dock
        if (context.mode != 'OBJECT' or not context.area or context.area.type != 'VIEW_3D' or
                not is_maya_panel(context) or dock._current(context.area) != dock._ATTRIBUTE):
            return {'CANCELLED'}
        key = _view(context)
        pin = _pins.get(key)
        from . import space_axismeld_attribute_focus as focus
        viewing = focus.preview(context)
        if self.action == 'KEEP' and not pin:
            if (not viewing or viewing.number != self.source or
                    not focus._visible(context, _resolve(context, viewing))):
                return {'CANCELLED'}
            _keep(context, viewing)
        elif self.action == 'SET' and not pin and not viewing:
            target = _candidate(context)
            if not target or self.source != _stamp(context, target):
                return {'CANCELLED'}
            obj, page, data = target
            name = data.name if page == 'MATERIAL' else obj.name
            _keep(context, _Pin(str(next(_serial)), obj.session_uid, name, page, data.session_uid))
        elif not pin or self.source != pin.number:
            return {'CANCELLED'}
        elif self.action == 'CLEAR':
            del _pins[key]
        elif self.action == 'RETURN':
            pin.active = True
            pin.number = str(next(_serial))
        else:
            return {'CANCELLED'}
        focus.follow(context)
        context.area.tag_redraw()
        return {'FINISHED'}


def draw_header(layout, context):
    if context.mode != 'OBJECT':
        return
    from . import space_axismeld_attribute_focus as focus
    pin = current(context)
    viewing = focus.preview(context)
    if pin:
        action = 'CLEAR' if pin.active else 'RETURN'
        stamp = pin.number
    elif viewing:
        if not focus._visible(context, _resolve(context, viewing)):
            return
        action, stamp = 'KEEP', viewing.number
    else:
        target = _candidate(context)
        if not target:
            return
        action, stamp = 'SET', _stamp(context, target)
    row = layout.row(align=True)
    row.operator_context = 'EXEC_DEFAULT'
    op = row.operator('ui.axismeld_attribute_hold', text='', emboss=False, depress=bool(pin and pin.active),
                      icon='PINNED' if pin else 'UNPINNED')
    op.action, op.source = action, stamp


def draw_body(layout, context, pin, *, temporary=False):
    from . import space_axismeld_object_fields as objects
    from . import space_axismeld_shape_fields as shapes
    from .space_axismeld_dock import _material_properties

    item = _resolve(context, pin)
    if temporary:
        from . import space_axismeld_attribute_focus as focus
        if not focus._visible(context, item):
            layout.label(text=_t(context, 'Object unavailable', '查看对象已不可用'), icon='ERROR', translate=False)
            return
    if not item:
        layout.label(text=_t(context, 'Pinned item unavailable', '固定项已失效'), icon='ERROR', translate=False)
        return
    if pin.page == 'MATERIAL':
        block = item
    elif pin.page in {'SHAPE', 'DATA'}:
        block = item.data
    else:
        block = item
    title = item.name
    if pin.page in {'SHAPE', 'DATA'}:
        title += ' · ' + item.data.name
    elif pin.page not in {'MATERIAL', 'OBJECT'}:
        title += ' · ' + tabs.resolve(item, pin.page).name
    layout.label(text=title, translate=False, icon='VIEWZOOM' if temporary else 'PINNED')
    body = layout.column(align=True)
    body.context_string_set('axismeld_pinned_attribute', '1')
    body.use_property_decorate = False
    body.enabled = (block.is_editable and not block.library and not block.override_library and
                    not context.screen.is_animation_playing and not context.window_manager.is_interface_locked)
    if pin.page == 'OBJECT':
        objects.draw(body, context, item, pinned=True)
    elif pin.page == 'MATERIAL':
        body.prop(item, 'name', text='Material')
        _material_properties(body, context, item, pinned=True)
    elif pin.page in {'SHAPE', 'DATA'}:
        shapes.draw(body, context, item, pinned=True)
    else:
        tabs.draw_input(body, context, item, tabs.resolve(item, pin.page), pinned=True)


classes = (UI_OT_axismeld_attribute_hold,)
