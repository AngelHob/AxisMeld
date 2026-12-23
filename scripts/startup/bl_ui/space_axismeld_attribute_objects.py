# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Browse visible objects in this Attribute Editor without changing the active object."""

from hashlib import sha256

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from axismeld import context_view, menubar_runtime, popup_choices
from . import space_axismeld_attribute_pin as pins
from .space_axismeld_layout import _t, is_maya_panel


_LIMIT = 8
_searches = {}
_epoch = 0


def clear():
    global _epoch
    _epoch += 1
    _searches.clear()


def _identity(obj):
    if obj is None:
        return None
    return obj.session_uid, obj.name_full, obj.type, obj.data.session_uid if obj.data else 0


def _eligible(context, obj):
    return (obj.mode == 'OBJECT' and not obj.library and not obj.override_library and
            not obj.is_evaluated and not obj.is_runtime_data and obj.session_uid and
            obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) and
            not context_view.camera_hidden(context, obj))


def _source(context, token=''):
    from . import space_axismeld_dock as dock

    area, window = context.area, context.window
    if (context.mode != 'OBJECT' or not area or area.type != 'VIEW_3D' or not window or
            area.spaces.active != context.space_data or not is_maya_panel(context) or
            window.scene != context.scene or window.view_layer != context.view_layer or
            context.view_layer.objects.active != context.active_object or
            dock._current(area) != dock._ATTRIBUTE):
        return None
    source = (menubar_runtime._from_token(context, token, True) if token else
              menubar_runtime.resolve_source(context))
    return source if source and source.area == area else None


def _snapshot(context):
    from . import space_axismeld_dock as dock

    active = context.view_layer.objects.active
    selected = [obj for obj in context.selected_objects
                if _eligible(context, obj) and obj.select_get(view_layer=context.view_layer)]
    if active in selected:
        selected.remove(active)
        selected.insert(0, active)
    from . import space_axismeld_attribute_focus as focus
    pin = focus.preview(context) or pins.current(context)
    stamp = (_epoch, pins._view(context), context.area.as_pointer(), context.region.as_pointer(),
             context.view_layer.as_pointer(), _identity(active),
             dock._attribute_page(context, dock._attribute_pages(context)),
             (pin.number, pin.active) if pin else None, tuple(map(_identity, selected)))
    return sha256(repr(stamp).encode('utf8')).hexdigest(), selected


def _icon(obj):
    return bpy.types.Object.bl_rna.properties['type'].enum_items[obj.type].icon or 'OBJECT_DATA'


class UI_OT_axismeld_browse_attribute_object(bpy.types.Operator):
    bl_idname = 'ui.axismeld_browse_attribute_object'
    bl_label = 'Browse Object Attributes'
    bl_options = {'INTERNAL'}
    bl_property = 'choice'

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    selected_only: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})
    target_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice: EnumProperty(items=popup_choices.items('choice'), options={'SKIP_SAVE'},
                         translation_context='AXISMELD_ATTRIBUTE_OBJECT_NAME')

    @classmethod
    def description(cls, context, props):
        return _t(context, 'View local object attributes here without changing the selection or active object',
                  '在此查看本地物体属性，保留当前选择和活动物体')

    def invoke(self, context, event):
        if self.target_uid:
            return self.execute(context)
        source = _source(context, self.token)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            stamp, objects = _snapshot(ctx)
            if stamp != self.stamp:
                return {'CANCELLED'}
            if not self.selected_only:
                active = ctx.view_layer.objects.active
                objects = [obj for obj in ctx.view_layer.objects
                           if (not active or obj.type == active.type) and _eligible(ctx, obj)]
            if not objects:
                self.report({'INFO'}, _t(ctx, 'No matching visible local objects', '没有匹配的可见本地物体'))
                return {'CANCELLED'}
            objects.sort(key=lambda obj: obj.name_full.casefold())
            identities = {str(obj.session_uid): _identity(obj) for obj in objects}
            items = [(str(obj.session_uid), obj.name_full, '', _icon(obj), index)
                     for index, obj in enumerate(objects, 1)]

        popup_choices.bind(self, choice=items)
        # The native search copies properties, not the Python operator owning the enum strings.
        window = context.window.as_pointer()
        _searches.pop(window, None)
        if len(_searches) >= 4:
            del _searches[next(iter(_searches))]
        _searches[window] = (self.choice_request, stamp, self.selected_only, identities, self._popup_choices)
        context.window_manager.invoke_search_popup(self)
        return {'INTERFACE'}

    def execute(self, context):
        source = _source(context, self.token)
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, selected = _snapshot(ctx)
                if stamp == self.stamp:
                    obj = self._resolve(ctx, selected)
                    if obj and _eligible(ctx, obj):
                        from . import space_axismeld_attribute_focus
                        if space_axismeld_attribute_focus.show(ctx, obj):
                            ctx.area.tag_redraw()
                            return {'FINISHED'}
        self.report({'WARNING'}, _t(context, 'Object or editor changed. Reopen the menu.',
                                    '物体或编辑器已更改，请重新打开菜单。'))
        return {'CANCELLED'}

    def _resolve(self, context, selected):
        if self.target_uid:
            if self.selected_only and not self.choice_request:
                return next((obj for obj in selected[:_LIMIT] if str(obj.session_uid) == self.target_uid), None)
            return None
        window = context.window.as_pointer()
        entry = _searches.get(window)
        if (not entry or entry[:3] != (self.choice_request, self.stamp, self.selected_only) or
                not self.properties.is_property_set('choice')):
            return None
        expected = entry[3].get(self.choice)
        del _searches[window]
        if not expected:
            return None
        if self.selected_only:
            return next((obj for obj in selected if _identity(obj) == expected), None)
        # Look up local IDs only. Another library can have the same name.
        obj = bpy.data.objects.get((expected[1], None))
        return obj if _identity(obj) == expected else None


classes = (UI_OT_axismeld_browse_attribute_object,)


def draw(layout, context):
    """Called by the Selected menu only. Never populate the full view layer during drawing."""
    source = _source(context)
    if not source:
        return
    with menubar_runtime._override(source):
        ctx = bpy.context
        token = menubar_runtime.source_token(ctx)
        stamp, selected = _snapshot(ctx)
        active = ctx.view_layer.objects.active
        rows = [(obj.name_full, _icon(obj), str(obj.session_uid)) for obj in selected[:_LIMIT]]
        icon = _icon(active) if active else 'VIEWZOOM'
    if not token:
        return
    col = layout.column()
    col.operator_context = 'INVOKE_REGION_WIN'

    def button(label, symbol, uid='', selected_only=True):
        op = col.operator('ui.axismeld_browse_attribute_object', text=label, icon=symbol, translate=False)
        op.token, op.stamp = token, stamp
        op.target_uid, op.selected_only = uid, selected_only

    if rows:
        col.label(text=_t(context, 'View Selected Objects', '查看所选物体'), translate=False)
        for label, symbol, uid in rows:
            button(label, symbol, uid)
        if len(selected) > _LIMIT:
            button(_t(context, 'Search Selected…', '搜索所选物体…'), 'VIEWZOOM')
        col.separator()
    label = (_t(context, 'Find Same Type…', '查找同类物体…') if active else
             _t(context, 'Find Visible Object…', '查找可见物体…'))
    button(label, icon, selected_only=False)
