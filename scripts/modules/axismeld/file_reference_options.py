# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-use options for the native Link file selector."""

import bpy
from bpy.props import BoolProperty

from . import file_references
from .translations import iface


_FLAGS = ('relative_path', 'autoselect', 'active_collection', 'instance_collections',
          'instance_object_data')
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def available(context):
    return file_references.available(context, file_references.CREATE)


def _origin(context):
    if not available(context)[0]:
        return None
    layer = context.view_layer
    active = layer.active_layer_collection
    if not active:
        return None
    return (context.window.as_pointer(), context.screen.session_uid, context.workspace.session_uid,
            context.scene.session_uid, layer.as_pointer(), layer.name, active.as_pointer(),
            active.collection.session_uid, context.mode, context.blend_data.filepath)


class WM_OT_axismeld_file_reference_options(bpy.types.Operator):
    bl_idname = 'wm.axismeld_file_reference_options'
    bl_label = 'Create Reference Options'
    bl_options = {'INTERNAL'}

    relative_path: BoolProperty(name='Relative Path', options={'SKIP_SAVE'})
    autoselect: BoolProperty(name='Select New Objects', options={'SKIP_SAVE'})
    active_collection: BoolProperty(name='Active Collection', options={'SKIP_SAVE'})
    instance_collections: BoolProperty(name='Instance Collections', options={'SKIP_SAVE'})
    instance_object_data: BoolProperty(name='Instance Object Data', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._source = _origin(context)
            if not self._source:
                return {'CANCELLED'}
            props = bpy.ops.wm.link.get_rna_type().properties
            for key in _FLAGS:
                prop = props[key]
                if prop.type != 'BOOLEAN':
                    return {'CANCELLED'}
                default = (context.preferences.filepaths.use_relative_paths
                           if key == 'relative_path' else prop.default)
                setattr(self, key, default)
            self._collection = context.view_layer.active_layer_collection.collection.name
        except _ERRORS:
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=380, title=iface('Create Reference Options'),
            confirm_text=iface('Choose Blender Library...'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'relative_path')
        if self.relative_path and not context.blend_data.is_saved:
            layout.label(text='Relative paths need a saved blend file', icon='INFO')
        layout.prop(self, 'autoselect')
        layout.prop(self, 'active_collection')
        if self.active_collection:
            layout.label(text=self._collection, icon='OUTLINER_COLLECTION', translate=False)
        layout.separator()
        layout.prop(self, 'instance_collections')
        layout.prop(self, 'instance_object_data')

    def execute(self, context):
        source = getattr(self, '_source', None)
        self._source = None
        try:
            if not source or source != _origin(context):
                self.report({'WARNING'}, iface('Source window or active collection changed'))
                return {'CANCELLED'}
            # The native dialog closes before execute. The file selector owns its
            # own modal handler, so this wrapper must finish rather than stay modal.
            flags = {key: getattr(self, key) for key in _FLAGS}
            result = bpy.ops.wm.link('INVOKE_DEFAULT', True, **flags)
            return {'FINISHED'} if 'RUNNING_MODAL' in result else {'CANCELLED'}
        except _ERRORS:
            self.report({'WARNING'}, iface('Native operation is unavailable'))
            return {'CANCELLED'}


def run(context):
    if not available(context)[0]:
        return {'CANCELLED'}
    return bpy.ops.wm.axismeld_file_reference_options('INVOKE_DEFAULT', False)


classes = (WM_OT_axismeld_file_reference_options,)
