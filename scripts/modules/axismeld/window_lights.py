# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-light native RNA controls for the originating view layer."""
import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from .commands import PRESET_NAME
from .translations import iface

KEY = 'window.light_editor'
_MAX_OBJECTS = 50000
_MAX_LIGHTS = 512
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def available(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    try:
        win = context.window
        if (not win or not context.area or context.area.type != 'VIEW_3D' or
                not context.region or context.region.type != 'WINDOW' or
                context.area.spaces.active != context.space_data or win.screen != context.screen or
                win.scene != context.scene or win.view_layer != context.view_layer or
                context.window_manager.keyconfigs.active.name != PRESET_NAME or not is_maya_panel(context)):
            return False, 'Source window is unavailable'
        if context.mode != 'OBJECT':
            return False, 'Requires Object mode'
        return True, ''
    except _ERRORS:
        return False, 'Source window is unavailable'


def run(context):
    if not available(context)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_light_editor('INVOKE_DEFAULT', False)


def _source(context, token):
    from . import menubar_runtime
    source = menubar_runtime._from_token(context, token, True)
    if not source or context.mode != 'OBJECT':
        return None
    with menubar_runtime._override(source):
        return source if available(bpy.context)[0] else None


def _identity(obj):
    return obj.session_uid, obj.name_full, obj.data.session_uid, obj.data.name_full


class OBJECT_OT_axismeld_select_light_row(bpy.types.Operator):
    bl_idname = 'object.axismeld_select_light_row'
    bl_label = 'Select Light in View'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        from . import menubar_runtime
        source = _source(context, self.source)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            layer = ctx.view_layer
            obj = next((o for o in ctx.selectable_objects
                        if o.type == 'LIGHT' and repr(_identity(o)) == self.target), None)
            if not obj or not obj.visible_get(view_layer=layer, viewport=ctx.space_data):
                self.report({'WARNING'}, iface('Light is unavailable or cannot be selected'))
                return {'CANCELLED'}
            selected = set(ctx.selected_objects)
            active = layer.objects.active
            if selected == {obj} and active == obj:
                return {'CANCELLED'}
            try:
                obj.select_set(True, view_layer=layer)
                if not obj.select_get(view_layer=layer):
                    return {'CANCELLED'}
                for other in selected - {obj}:
                    other.select_set(False, view_layer=layer)
                layer.objects.active = obj
            except RuntimeError as error:
                for other in selected | {obj}:
                    other.select_set(other in selected, view_layer=layer)
                layer.objects.active = active
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
        return {'FINISHED'}


def _status(obj, visible):
    light = obj.data
    if not visible:
        return 'Hidden'
    if any(id_.library or id_.override_library or not id_.is_editable for id_ in (obj, light)):
        return 'Linked'
    if light.users - int(light.use_fake_user) != 1:
        return 'Shared'
    anim = light.animation_data
    if anim and (anim.action or anim.drivers or anim.nla_tracks):
        return 'Animated'
    return ''


def _columns(layout, compact):
    if compact:
        stack = layout.column(align=True)
        top = stack.split(factor=.52, align=True)
        name, note = top.row(align=True), top.row(align=True)
        bottom = stack.split(factor=.42, align=True)
        return name, bottom.row(align=True), bottom.row(align=True), note
    row = layout.row(align=True)
    left = row.split(factor=.39, align=True)
    name = left.row(align=True)
    middle = left.split(factor=.33, align=True)
    color = middle.row(align=True)
    right = middle.split(factor=.51, align=True)
    return name, color, right.row(align=True), right.row(align=True)


def _draw_light(layout, source, token, row, compact):
    _, identity, obj = row
    layer, view = source.view_layer, source.area.spaces.active
    try:
        if obj.type != 'LIGHT' or _identity(obj) != identity:
            raise ReferenceError
        visible = obj.visible_get(view_layer=layer, viewport=view)
    except _ERRORS:
        layout.label(text=identity[1] + ' — ' + iface('Reopen to refresh'), translate=False, icon='ERROR')
        return
    light = obj.data
    status = _status(obj, visible)
    name, color, energy, note = _columns(layout, compact)
    pick = name.row(align=True)
    pick.enabled = visible and view.show_object_select_light and not obj.hide_select
    button = pick.operator('object.axismeld_select_light_row', text='', icon='RESTRICT_SELECT_OFF',
                           depress=layer.objects.active == obj)
    button.source, button.target = token, repr(identity)
    name.label(text=obj.name_full, icon='LIGHT_' + light.type, translate=False)
    for cell, path in ((color, 'color'), (energy, 'energy')):
        cell.enabled = not status and not light.is_property_readonly(path)
        cell.context_string_set('axismeld_light_cell', '1')
        cell.prop(light, path, text='')
    if light.use_temperature:
        color.label(text='Tint')
    unit = 'W/m²' if light.type == 'SUN' else 'W'
    if status:
        note.label(text=unit + ' · ' + iface(status), icon='LOCKED', translate=False)
    else:
        note.label(text=unit, translate=False)


class OBJECT_OT_axismeld_light_editor(bpy.types.Operator):
    bl_idname = 'object.axismeld_light_editor'
    bl_label = 'Light Editor'
    bl_options = {'INTERNAL'}

    query: StringProperty(name='Filter by Name', options={'TEXTEDIT_UPDATE', 'SKIP_SAVE'})
    page: IntProperty(name='Page', min=1, default=1, options={'SKIP_SAVE'})
    full: BoolProperty(name='Read Entire View Layer', options={'SKIP_SAVE'})

    def _collect(self, layer):
        self._partial = False
        rows = []
        for index, obj in enumerate(layer.objects):
            if not self.full and (index >= _MAX_OBJECTS or len(rows) >= _MAX_LIGHTS):
                self._partial = True
                break
            if obj.type == 'LIGHT':
                key = (obj.name_full + '\n' + obj.data.name_full).casefold()
                rows.append((key, _identity(obj), obj))
        rows.sort(key=lambda item: item[0])
        self._rows = rows
        self._filter = None

    def _pages(self):
        return max(1, (len(self._matches) + self._size - 1) // self._size)

    def invoke(self, context, _event):
        from . import menubar_runtime
        if not available(context)[0]:
            return {'CANCELLED'}
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        scale = max(.5, context.preferences.system.ui_scale)
        width = max(320, min(790, int(context.window.width / scale) - 48))
        self._compact = width < 620
        lines = int(context.window.height / scale / 28) - 9
        self._size = max(1, min(14, lines // 2 if self._compact else lines))
        self._collect(context.view_layer)
        self.check(context)
        return context.window_manager.invoke_popup(self, width=width)

    def check(self, context):
        if self._partial and self.full:
            source = _source(context, self._token)
            if source:
                self._collect(source.view_layer)
        query = self.query.strip().casefold()
        if query != self._filter:
            self._filter = query
            self._matches = [row for row in self._rows if query in row[0]] if query else self._rows
            self.page = 1
        elif self.page > self._pages():
            self.page = self._pages()
        return True

    def execute(self, context):
        # All changes belong to the native cells or the explicit selection operator.
        return {'FINISHED'} if _source(context, getattr(self, '_token', '')) else {'CANCELLED'}

    def draw(self, context):
        layout = self.layout
        layout.use_property_decorate = False
        source = _source(context, self._token)
        if not source:
            layout.label(text='Source window is unavailable', icon='ERROR')
            return
        header = layout.row()
        header.label(text='Light Editor', icon='LIGHT')
        header.label(text=source.view_layer.name, translate=False, icon='RENDERLAYERS')
        if self._partial:
            warning = layout.row()
            warning.label(text='Partial list. Filter searches loaded lights only.', icon='INFO')
            warning.prop(self, 'full')
        controls = layout.row()
        controls.prop(self, 'query', text='', icon='VIEWZOOM', placeholder=iface('Filter by Name'))
        if self._pages() > 1:
            controls.prop(self, 'page', text=iface('Page') + f' / {self._pages()}', translate=False)
        controls.label(text=f'{len(self._matches)} / {len(self._rows)}', translate=False)
        if not self._matches:
            layout.label(text='No matching lights', icon='INFO')
            return
        name, color, energy, note = _columns(layout, self._compact)
        name.label(text='Object')
        color.label(text='Color')
        energy.label(text='Power / Strength')
        note.label(text='Unit / Status')
        start = (self.page - 1) * self._size
        for row in self._matches[start:start + self._size]:
            _draw_light(layout, source, self._token, row, self._compact)
        layout.label(text='Cell edits apply immediately. Closing keeps committed changes.', icon='INFO')


classes = (OBJECT_OT_axismeld_select_light_row, OBJECT_OT_axismeld_light_editor)
