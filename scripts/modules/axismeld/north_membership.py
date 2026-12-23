# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Direct membership controls for the temporary north Outliner and its source view."""

import bpy
from bpy.props import EnumProperty, StringProperty

from .custom_axis import text

_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, LookupError)


def _window(area):
    return next((r for r in area.regions if r.type == 'WINDOW' and r.width > 1 and r.height > 1), None)


def _source(context):
    from bl_ui.space_axismeld_layout import is_maya
    if (not is_maya(context) or context.area.type != 'OUTLINER' or
            context.space_data.display_mode != 'VIEW_LAYER' or
            not bpy.ops.view3d.axismeld_north_membership.poll()):
        return None
    areas = [a for a in context.screen.areas if a.type == 'VIEW_3D']
    layer = context.view_layer.active_layer_collection
    if len(areas) != 1 or not layer:
        return None
    view = areas[0]
    region = _window(view)
    if not region:
        return None
    token = repr((context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
                  context.scene.session_uid, context.view_layer.as_pointer(), view.as_pointer(),
                  view.spaces.active.as_pointer(), region.as_pointer(), context.area.as_pointer(),
                  context.space_data.as_pointer(), layer.as_pointer(), layer.collection.session_uid))
    return view, region, layer, token


def _usable(context, source):
    view, _, layer, _ = source
    return (not context.space_data.use_sync_select and context.space_data.use_filter_collection and
            not layer.exclude and layer.visible_get() and not view.spaces.active.local_view and
            not view.spaces.active.use_local_collections and not context.window_manager.is_interface_locked)


def still_open(context, token):
    """Called inside the original 3D view before committing a relationship dialog."""
    if not token:
        return False
    original = context.area
    for area in context.screen.areas:
        if area.type != 'OUTLINER' or not (region := _window(area)):
            continue
        with bpy.context.temp_override(area=area, region=region):
            ctx = bpy.context
            source = _source(ctx)
            if source and source[0] == original and source[3] == token:
                return _usable(ctx, source)
    return False


def draw(context, layout):
    from bl_ui.space_axismeld_layer_edit import _writable
    source = _source(context)
    if not source:
        return
    _, _, layer, token = source
    collection = layer.collection
    root = layer == context.view_layer.layer_collection
    space = context.space_data
    row = layout.row(align=True)
    row.prop(space, 'use_sync_select', text='', icon='UV_SYNC_SELECT')
    if space.use_sync_select:
        row.label(text=text(context, 'Turn off selection sync to edit', '关闭选择同步后编辑成员'),
                  translate=False, icon='INFO')
        return
    if not space.use_filter_collection:
        row.prop(space, 'use_filter_collection', icon='OUTLINER_COLLECTION',
                 text=text(context, 'Show Collections', '显示集合'), translate=False)
        return

    def button(action, icon, enabled, label=''):
        cell = row.row(align=True)
        if label:
            scale = max(.5, context.preferences.system.ui_scale)
            cell.ui_units_x = max(4, min(10, context.area.width / scale / 70))
        cell.enabled = enabled
        op = cell.operator('outliner.axismeld_north_collection', text=label, translate=False, icon=icon)
        op.action = action
        op.source = token

    usable = _usable(context, source) and context.mode == 'OBJECT'
    edit = usable and not root and _writable(collection) and context.scene.is_editable
    icon = 'OUTLINER_COLLECTION' if collection.color_tag == 'NONE' else 'COLLECTION_' + collection.color_tag
    button('SELECT', icon, usable, collection.name)
    button('ADD', 'ADD', edit)
    button('REMOVE', 'REMOVE', edit)
    button('BROWSE', 'LINKED', usable)


class OUTLINER_OT_axismeld_north_collection(bpy.types.Operator):
    bl_idname = 'outliner.axismeld_north_collection'
    bl_label = 'Collection Membership'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: EnumProperty(items=(('SELECT', 'Select', ''), ('ADD', 'Add', ''), ('REMOVE', 'Remove', ''),
                                ('BROWSE', 'Browse', '')), options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'BROWSE':
            return text(context, 'Review the selected objects’ memberships, starting with this collection',
                        '查看选中物体的集合归属，优先定位当前集合')
        if properties.action == 'SELECT':
            name = context.view_layer.active_layer_collection.collection.name
            return name + ' · ' + text(context, 'Select visible direct members. Shift-click to add',
                                        '选择可见的直属成员，Shift 单击追加选择')
        from bl_ui.space_axismeld_layer_edit import OUTLINER_OT_axismeld_layer_edit
        return OUTLINER_OT_axismeld_layer_edit.description(context, properties)

    def invoke(self, context, event):
        from bl_ui.space_axismeld_layer_edit import _writable
        try:
            source = _source(context)
            if not source or source[3] != self.source or not _usable(context, source):
                return {'CANCELLED'}
            view, region, layer, token = source
            collection = layer.collection
            root = layer == context.view_layer.layer_collection
            uid = str(collection.session_uid)
            with bpy.context.temp_override(area=view, region=region):
                ctx = bpy.context
                if (ctx.mode != 'OBJECT' or ctx.view_layer.active_layer_collection != layer or
                        ctx.space_data != view.spaces.active):
                    return {'CANCELLED'}
                if self.action == 'SELECT':
                    return bpy.ops.outliner.axismeld_layer_members('INVOKE_REGION_WIN', True, token=uid, direct_only=True)
                if self.action == 'BROWSE':
                    from . import selection_relationships as relations
                    if not relations.available(ctx, relations.LAYERS)[0]:
                        self.report({'INFO'}, text(ctx, 'Select an active object in the perspective view',
                                                  '请先在透视图中选中活动物体'))
                        return {'CANCELLED'}
                    opened = bpy.ops.object.axismeld_selection_relationships(
                        'INVOKE_REGION_WIN', True, key=relations.LAYERS, action='VIEW',
                        north_origin=token, initial_collection='' if root else uid)
                    # The dialog has its own undo step and event handler.
                    return {'FINISHED'} if 'RUNNING_MODAL' in opened else opened
                if root or not _writable(collection) or not bpy.ops.outliner.axismeld_layer_edit.poll():
                    return {'CANCELLED'}
                selected = tuple(ctx.selected_objects)
                if not selected or not set(selected).issubset(ctx.selectable_objects):
                    self.report({'INFO'}, text(ctx, 'Select editable objects in the perspective view',
                                              '请先在透视图中选中可编辑物体'))
                    return {'CANCELLED'}
                if any(o.library or o.override_library or not o.is_editable for o in selected):
                    self.report({'WARNING'}, text(ctx, 'Selection includes linked or read-only objects',
                                                  '选区包含链接或只读物体'))
                    return {'CANCELLED'}
                return bpy.ops.outliner.axismeld_layer_edit('EXEC_DEFAULT', True, token=uid, action=self.action)
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'The collection or source view changed',
                                         '集合或来源视图已改变'))
            return {'CANCELLED'}


classes = (OUTLINER_OT_axismeld_north_collection,)
