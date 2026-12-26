# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-viewport Quad Draw reference management for the menu, tool and toolkit."""

from typing import NamedTuple

import bpy
from bpy.props import IntProperty, StringProperty

from . import menubar_runtime, quad_references
from .translations import iface, tip


class _Entry(NamedTuple):
    slot: int
    object_uid: int
    mesh_uid: int
    status: str
    name: str


_STATUS = {
    'MISSING': 'Missing reference',
    'HIDDEN': 'Hidden or not pickable',
    'EDIT': 'In use by the edit mesh',
    'UNAVAILABLE': 'Live surface unavailable',
}
_HINTS = {
    'ADD': 'Add selected meshes to Quad Draw without changing move snapping',
    'PICK': 'Find another mesh in this view layer to draw on',
    'REMOVE': 'Remove this reference from Quad Draw in this viewport',
    'CLEAR': 'Clear this list and use the original Live surface or world grid',
    'RESTORE': 'Append this recent reference to the current view',
}
_STALE = 'The view or reference changed. Open Quad Draw References again.'


def entries(table):
    for line in table.split('\n'):
        if line:
            slot, uid, mesh, status, name = line.split(' ', 4)
            yield _Entry(int(slot), int(uid), int(mesh), status, name)


def snapshot(items):
    """A popup opened before a replacement must not clear a different reference set."""
    return ','.join(f'{item.object_uid}:{item.mesh_uid}' for item in items)


def _source(context, token):
    source = menubar_runtime._from_token(context, token, True)
    if (not source or context.mode not in {'OBJECT', 'EDIT_MESH'} or
            not hasattr(source.area.spaces.active, 'axismeld_quad_reference_count')):
        return None
    return source


def _search(self, _context, query):
    needle = query.casefold()
    return (name for name in self._choices if needle in name.casefold())


class VIEW3D_OT_axismeld_quad_reference_action(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_quad_reference_action'
    bl_label = 'Quad Draw References'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    snapshot: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    slot: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})
    object_uid: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})
    mesh_uid: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: StringProperty(name='Reference Mesh', search=_search, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return tip(_HINTS.get(properties.action, cls.bl_label))

    def invoke(self, context, event):
        if self.action != 'PICK':
            return self.execute(context)
        source = _source(context, self.token)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            view = source.area.spaces.active
            current = {r.object_uid for r in entries(view.axismeld_quad_references(validate=False))}
            edit = bpy.context.edit_object
            self._choices = quad_references.search_choices(
                ob for ob in source.view_layer.objects
                if ob.type == 'MESH' and ob.data and ob.mode == 'OBJECT' and
                ob.session_uid not in current and (not edit or ob.data != edit.data) and
                ob.visible_get(view_layer=source.view_layer, viewport=view)
            )
        if not self._choices:
            self.report({'WARNING'}, iface('No other visible meshes to add'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=310)

    def draw(self, context):
        self.layout.prop(self, 'target', text='', icon='VIEWZOOM')

    def execute(self, context):
        source = _source(context, self.token)
        if not source or self.action not in _HINTS:
            self.report({'WARNING'}, iface(_STALE))
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            view = source.area.spaces.active
            if self.action in {'PICK', 'ADD', 'RESTORE'}:
                bpy.context.evaluated_depsgraph_get()
            if self.action == 'PICK':
                key = getattr(self, '_choices', {}).get(self.target)
                # The native lookup checks both session IDs and visibility in this
                # view. Looking up a display label by object name can select a namesake.
                if not key:
                    self.report({'WARNING'}, iface(_STALE))
                    return {'CANCELLED'}
                ok = view.axismeld_quad_reference_add(*key)
            elif self.action == 'ADD':
                count = view.axismeld_quad_references_add_selected()
                if count == 0:
                    self.report({'INFO'}, iface('Select mesh objects that are not yet in the list'))
                    return {'CANCELLED'}
                ok = count > 0
            elif self.action == 'CLEAR':
                current = entries(view.axismeld_quad_references(validate=False))
                ok = self.snapshot == snapshot(current) and view.axismeld_quad_references_clear()
            else:
                update = (view.axismeld_quad_reference_remove if self.action == 'REMOVE' else
                          view.axismeld_quad_restore)
                ok = update(self.slot, self.object_uid, self.mesh_uid)
        if not ok:
            reason = _STALE if self.action in {'CLEAR', 'REMOVE'} else (
                'Cannot add references. Check visibility, mesh surfaces and the 32-object limit.')
            self.report({'WARNING'}, iface(reason))
            return {'CANCELLED'}
        source.area.tag_redraw()
        return {'FINISHED'}


def draw_list(layout, context, token):
    source = _source(context, token)
    if not source:
        layout.label(text=iface(_STALE), icon='ERROR', translate=False)
        return
    with menubar_runtime._override(source):
        view = source.area.spaces.active
        items = tuple(entries(view.axismeld_quad_references(validate=False)))
        history = tuple(entries(view.axismeld_quad_history()))
        has_single = view.axismeld_quad_reference_active()

    def button(row, action, text, icon, item=None):
        op = row.operator('view3d.axismeld_quad_reference_action', text=text, icon=icon, translate=False)
        op.action, op.token = action, token
        if item:
            op.slot, op.object_uid, op.mesh_uid = item[:3]
        if action == 'CLEAR':
            op.snapshot = snapshot(items)

    col = layout.column(align=True)
    col.operator_context = 'INVOKE_DEFAULT'
    col.use_property_split = False
    col.use_property_decorate = False
    row = col.row(align=True)
    if context.mode == 'OBJECT':
        button(row, 'ADD', iface('Add Selected'), 'ADD')
    button(row, 'PICK', iface('Find Mesh…'), 'VIEWZOOM')
    if items:
        button(row, 'CLEAR', '', 'TRASH')
    else:
        col.label(text=iface('Live Surface' if has_single else 'Draw on World Grid'),
                  icon='MESH_DATA' if has_single else 'GRID', translate=False)
    for item in items:
        row = col.row(align=True)
        error = _STATUS.get(item.status)
        label = item.name or iface('Missing reference')
        if error and item.name:
            label += ' · ' + iface(error)
        row.alert = bool(error)
        row.label(text=label, icon='ERROR' if error else 'MESH_DATA', translate=False)
        button(row, 'REMOVE', '', 'X', item)
    used = {r[1:3] for r in items}
    recent = [r for r in history if r[1:3] not in used and r.status == 'OK']
    if recent:
        col.separator()
        col.label(text=iface('Recent Quad Draw References'), icon='RECOVER_LAST', translate=False)
        for item in recent:
            button(col, 'RESTORE', item.name, 'ADD', item)


class VIEW3D_OT_axismeld_quad_references(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_quad_references'
    bl_label = 'Quad Draw References'
    bl_description = 'Choose target surfaces for Quad Draw in this view without changing move snapping'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        if not self.token:
            self.token = menubar_runtime.source_token(context)
        if not _source(context, self.token):
            self.report({'WARNING'}, iface(_STALE))
            return {'CANCELLED'}
        return context.window_manager.invoke_popup(self, width=330)

    def execute(self, context):
        # invoke_popup requires an exec callback to draw. Only the child actions edit the list.
        return {'FINISHED'} if _source(context, self.token) else {'CANCELLED'}

    def draw(self, context):
        self.layout.label(text=iface('Quad Draw References'), icon='MOD_SHRINKWRAP', translate=False)
        draw_list(self.layout, context, self.token)


def draw_button(layout, context, token):
    source = _source(context, token)
    if source:
        with menubar_runtime._override(source):
            count = source.area.spaces.active.axismeld_quad_reference_count()
        row = layout.row(align=True)
        row.use_property_split = False
        row.operator_context = 'INVOKE_DEFAULT'
        text = iface('Quad Draw References') + (f' ({count})' if count else '')
        row.operator('view3d.axismeld_quad_references', text=text, translate=False, icon='MOD_SHRINKWRAP').token = token


classes = (VIEW3D_OT_axismeld_quad_reference_action, VIEW3D_OT_axismeld_quad_references)
