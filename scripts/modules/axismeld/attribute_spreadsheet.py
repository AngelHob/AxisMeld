# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Immediate, native RNA editing for one selected object per row."""

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty

from . import channel_actions
from .translations import iface


KEY = 'window.attribute_spreadsheet'
_FOUR = {'rotation_quaternion', 'rotation_axis_angle'}


def _origin(context):
    win = context.window
    if (not win or bpy.app.background or context.mode != 'OBJECT' or win.scene != context.scene or
            win.screen != context.screen or win.view_layer != context.view_layer):
        return None
    return (win.as_pointer(), win.screen.session_uid, win.workspace.session_uid,
            win.scene.session_uid, win.view_layer.as_pointer())


def available(context):
    if not _origin(context):
        return False, 'Requires Object mode'
    if not context.selected_objects:
        return False, 'Select at least one object'
    return True, ''


def run(context):
    if not available(context)[0]:
        return {'CANCELLED'}
    return bpy.ops.ui.axismeld_attribute_spreadsheet('INVOKE_DEFAULT', False)


def _editable(obj, path, count, autokey):
    if not obj.is_editable or obj.library or obj.override_library or obj.mode != 'OBJECT':
        return set()
    data = obj.animation_data
    if autokey and data and (channel_actions._shared_nla_slot(data) or
                              (data.action and data.action_slot and channel_actions._shared_constraint_slot(obj, data))):
        return set()
    protected, unkeyable = channel_actions._protected_curves(obj, autokey, {})
    if protected is None:
        return set()
    writable = set()
    for index in range(count):
        field = path, index
        lock, axis = channel_actions.lock_field(path, index)
        flags = getattr(obj, lock)
        locked = flags if axis is None else flags[axis]
        if locked:
            continue
        if (field in protected or field in unkeyable or channel_actions._readonly(obj, path, index)):
            continue
        writable.add(index)
    # Non-4D rotation locks protect orientation, not individual quaternion components.
    if path in _FOUR and not obj.lock_rotations_4d and any(obj.lock_rotation):
        return set()
    if autokey and path == 'rotation_quaternion' and channel_actions._partial_nla_rotation(
            obj, {(path, i) for i in writable}, protected | unkeyable):
        return set()
    return writable


def _cells(layout, rotation):
    row = layout.row(align=True)
    split = row.split(factor=.30)
    name = split.row(align=True)
    values = split.row(align=True)
    return name, values.grid_flow(row_major=True, columns=4 if rotation else 3,
                                  even_columns=True, even_rows=True, align=True)


def _row(layout, obj, group, autokey):
    rotation = group == 'ROTATION'
    path = channel_actions.rotation_path(obj) if rotation else group.lower()
    name, values = _cells(layout, rotation)
    count = 4 if path in _FOUR else 3
    writable = _editable(obj, path, count, autokey)
    label = obj.name_full
    if rotation:
        mode = {'AXIS_ANGLE': 'A', 'QUATERNION': 'W'}.get(obj.rotation_mode, obj.rotation_mode)
        label = f'[{mode}] {label}'
    name.label(text=label, translate=False, icon='NONE' if writable else 'LOCKED')
    if rotation and count == 3:
        values.label(text='—', translate=False)
    for index in range(count):
        cell = values.row(align=True)
        cell.context_string_set('axismeld_attribute_cell', '1')
        cell.enabled = index in writable
        cell.prop(obj, path, index=index, text='')


class UI_OT_axismeld_attribute_spreadsheet(bpy.types.Operator):
    bl_idname = 'ui.axismeld_attribute_spreadsheet'
    bl_label = 'Selected Object Transforms'
    bl_options = {'INTERNAL'}

    group: EnumProperty(items=(('LOCATION', 'Location', ''), ('ROTATION', 'Rotation', ''),
                               ('SCALE', 'Scale', '')), options={'SKIP_SAVE'})
    query: StringProperty(name='Filter by Name', options={'SKIP_SAVE', 'TEXTEDIT_UPDATE'})
    page: IntProperty(name='Page', min=1, default=1, options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        if not available(context)[0]:
            return {'CANCELLED'}
        self._source = _origin(context)
        self._rows = sorted((obj.name.casefold(), obj.name_full, obj.session_uid)
                            for obj in context.selected_objects)
        scale = max(.5, context.preferences.system.ui_scale)
        self._size = max(1, min(12, int(context.window.height / scale / 26) - 9))
        self._filter = ''
        self._visible = self._rows
        width = max(320, min(740, int(context.window.width / scale) - 48))
        return context.window_manager.invoke_popup(self, width=width)

    def check(self, context):
        query = self.query.strip().casefold()
        if query != self._filter:
            self._filter = query
            self._visible = [row for row in self._rows if query in row[0]] if query else self._rows
            self.page = 1
        elif self.page > self._pages():
            self.page = self._pages()
        return True

    def execute(self, context):
        # WM_operator_repeat_check requires an exec callback to draw the popup.
        # Only the native property buttons commit changes, never this operator.
        return {'FINISHED'} if getattr(self, '_source', None) and self._source == _origin(context) else {'CANCELLED'}

    def _pages(self):
        return max(1, (len(self._visible) + self._size - 1) // self._size)

    def draw(self, context):
        layout = self.layout
        layout.use_property_decorate = False
        if self._source != _origin(context):
            layout.label(text='Source window is unavailable', icon='ERROR')
            return
        layout.label(text=self.bl_label, icon='OBJECT_DATA')
        layout.prop(self, 'group', expand=True)
        controls = layout.row()
        controls.prop(self, 'query', text='', icon='VIEWZOOM', placeholder=iface('Filter by Name'))
        pages = self._pages()
        if pages > 1:
            controls.prop(self, 'page', text=iface('Page') + f' / {pages}', translate=False)
        controls.label(text=f'{len(self._visible)} / {len(self._rows)}', translate=False)
        if not self._visible:
            layout.label(text='No matching objects', icon='INFO')
            return
        rotation = self.group == 'ROTATION'
        name, headings = _cells(layout, rotation)
        name.label(text='Object')
        if rotation:
            headings.label(text='W / ' + iface('Angle'), translate=False)
        for axis in 'XYZ':
            headings.label(text=axis, translate=False)
        start = (self.page - 1) * self._size
        rows = self._visible[start:start + self._size]
        wanted = {uid for _, _, uid in rows}
        live = {o.session_uid: o for o in context.selected_objects if o.session_uid in wanted}
        autokey = context.scene.tool_settings.use_keyframe_insert_auto
        for _, label, uid in rows:
            obj = live.get(uid)
            if obj is None or obj.name_full != label:
                layout.label(text=label, icon='ERROR', translate=False)
                continue
            _row(layout, obj, self.group, autokey)
        layout.label(text='Cell edits apply immediately. Closing keeps committed changes.', icon='INFO')


classes = (UI_OT_axismeld_attribute_spreadsheet,)
