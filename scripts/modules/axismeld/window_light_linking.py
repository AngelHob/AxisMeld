# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native receiver collections and an explicit, direct-member reverse lookup."""

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import menubar_runtime, popup_choices, window_lights
from .translations import iface

LIGHT = 'window.light_centric'
OBJECT = 'window.object_centric'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _uid(item):
    return item.session_uid if item else 0


def _collection(light):
    return light.light_linking.receiver_collection


def _editable(item):
    return (item.is_editable and not item.library and not item.override_library and
            not getattr(item, 'animation_data', None))


def _can_edit(context, light):
    collection = _collection(light)
    return (light.visible_get(view_layer=context.view_layer, viewport=context.space_data) and
            _editable(light) and not light.light_linking.is_property_readonly('receiver_collection') and
            (not collection or (_editable(collection) and collection.users == 1)))


def available(context, key):
    from bl_ui.properties_object import OBJECT_PT_shading, has_geometry_visibility

    ok, reason = window_lights.available(context)
    if not ok:
        return False, reason
    try:
        obj = context.view_layer.objects.active
        if (not obj or context.object != obj or not obj.select_get(view_layer=context.view_layer) or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            return False, 'Select an active object in this view'
        if key == OBJECT:
            if not obj.data or obj.type == 'LIGHT' or not has_geometry_visibility(obj):
                return False, 'Select an active geometry object'
        elif key == LIGHT:
            if obj.type != 'LIGHT':
                return False, 'Select an active light'
            if not _can_edit(context, obj):
                return False, 'Requires an editable static light and an unshared receiver collection'
        else:
            return False, 'Native operation is unavailable'
        if not OBJECT_PT_shading.poll(context):
            return False, 'Light linking is unavailable in this render engine'
        return True, ''
    except _ERRORS:
        return False, 'Source window is unavailable'


def target(context, key):
    if not available(context, key)[0]:
        return None
    obj = context.view_layer.objects.active
    return (_uid(obj), _uid(obj.data), _uid(_collection(obj)) if key == LIGHT else 0,
            *sorted(_uid(item) for item in context.selected_objects))


def _direct(collection, obj):
    # Both RNA collections iterate Collection.gobject, in the same order.
    for member, entry in zip(collection.objects, collection.collection_objects):
        if member == obj:
            return entry.light_linking.link_state
    return None


def _links(layer, obj):
    states = {}
    for light in layer.objects:
        if light.type != 'LIGHT':
            continue
        collection = _collection(light)
        if not collection:
            continue
        uid = _uid(collection)
        if uid not in states:
            states[uid] = _direct(collection, obj)
        if states[uid] in {'INCLUDE', 'EXCLUDE'}:
            yield light.name_full, _uid(light), _uid(light.data), uid, states[uid]


class OBJECT_OT_axismeld_light_linking(bpy.types.Operator):
    bl_idname = 'object.axismeld_light_linking'
    bl_label = 'Light Linking'
    bl_options = {'INTERNAL'}

    reverse: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    receiver: EnumProperty(name='Explicit Links', items=popup_choices.items('receiver'), options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._key = OBJECT if self.reverse else LIGHT
        self._source = menubar_runtime.source_token(context)
        self._target = target(context, self._key)
        if not self._source or not self._target:
            return {'CANCELLED'}
        if self.reverse:
            self._links = {str(row[1]): row for row in sorted(_links(context.view_layer, context.object))}
            choices = [('NONE', iface('Choose a linked light'), '', 0)]
            for index, (name, uid, _, _, state) in enumerate(self._links.values(), 1):
                text = iface('Include' if state == 'INCLUDE' else 'Exclude')
                choices.append((str(uid), f'{text} — {name}', '', index))
            popup_choices.bind(self, receiver=choices)
            self.receiver = 'NONE'
        scale = max(.5, context.preferences.system.ui_scale)
        return context.window_manager.invoke_popup(
            self, width=max(300, min(470, int(context.window.width / scale) - 48)))

    def check(self, _context):
        return True

    def execute(self, _context):
        # Native controls own their own edits. Closing never applies another operation.
        return {'FINISHED'}

    def draw(self, context):
        source = window_lights._source(context, self._source)
        if source:
            with menubar_runtime._override(source):
                if target(bpy.context, self._key) == self._target:
                    self._draw_source(bpy.context)
                    return
        self.layout.label(text='Source or selection changed. Reopen Light Linking.', icon='ERROR')

    def _draw_source(self, context):
        from bl_ui.properties_object import OBJECT_PT_light_linking

        layout = self.layout
        layout.use_property_decorate = False
        obj = context.view_layer.objects.active
        light = obj
        if self.reverse:
            layout.label(text=obj.name_full, translate=False, icon='OBJECT_DATA')
            layout.label(text='Direct links at opening only. Lighting is not evaluated.', icon='INFO')
            if not self._links:
                layout.label(text='No direct light links in this view layer')
                return
            layout.prop(self, 'receiver', text='')
            selected = self._links.get(self.receiver)
            if not selected:
                return
            name, uid, data_uid, collection_uid, state = selected
            light = next((item for item in context.view_layer.objects if _uid(item) == uid), None)
            if (not light or light.type != 'LIGHT' or light.name_full != name or
                    _uid(light.data) != data_uid or _uid(_collection(light)) != collection_uid or
                    _direct(_collection(light), obj) != state):
                layout.label(text='Link changed. Reopen Light Linking.', icon='ERROR')
                return
            if self._target[3:] != (_uid(obj),) or not _can_edit(context, light):
                layout.label(text='Read only. Select one receiver and use an editable visible light.')
                return
        layout.label(text=light.name_full, translate=False, icon='LIGHT')
        layout.label(text='Edits apply immediately. Add links the selection.', icon='INFO')
        # Object operators resolve context_object() on click, after draw has returned.
        layout.context_pointer_set('object', light)
        layout.context_pointer_set('active_object', light)
        with context.temp_override(object=light, active_object=light):
            OBJECT_PT_light_linking.draw(self, context)


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_light_linking('INVOKE_DEFAULT', False, reverse=key == OBJECT)


classes = (OBJECT_OT_axismeld_light_linking,)
