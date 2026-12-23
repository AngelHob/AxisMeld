# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed surface and cutter roles for the native, non-rendering Boolean copies."""

import bpy
from bpy.props import BoolProperty, EnumProperty

from . import boolean_options, menubar_runtime
from .translations import iface


_OPERATIONS = (
    ('SLICE', 'Slice', 'Separate the surface along the intersection.'),
    ('HOLE_PUNCH', 'Hole Punch', 'Keep the surface outside the convex cutter, without caps.'),
    ('CUT_OUT', 'Cut Out', 'Keep the surface inside the convex cutter, without caps.'),
    ('SPLIT', 'Split Edges', 'Insert intersection edges and keep the surface connected.'),
)


def allowed(context):
    return bpy.ops.mesh.axismeld_split_edges_copy.poll() and boolean_options.allowed(context)


def _snapshot(context, operation):
    if not bpy.ops.mesh.axismeld_split_edges_copy.poll():
        return None
    pair = boolean_options._pair(context)
    if not pair or not context.collection:
        return None
    inputs = tuple((obj.name, obj.session_uid, obj.data.session_uid,
                    len(obj.data.vertices), len(obj.data.edges), len(obj.data.polygons),
                    tuple(map(tuple, obj.matrix_world))) for obj in pair)
    return (operation, context.collection.session_uid,
            context.view_layer.active_layer_collection.as_pointer(), inputs)


class OBJECT_OT_axismeld_boolean_copy_options(bpy.types.Operator):
    bl_idname = 'object.axismeld_boolean_copy_options'
    bl_label = 'Boolean Copy Options'
    bl_options = {'INTERNAL', 'UNDO'}

    operation: EnumProperty(items=_OPERATIONS, options={'HIDDEN', 'SKIP_SAVE'})
    reverse: BoolProperty(name='Swap Surface and Cutter', options={'SKIP_SAVE'})
    solid_display: BoolProperty(name='Solid Copy', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return allowed(context)

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        self._snapshot = _snapshot(context, self.operation)
        if not self._source or not self._snapshot:
            return {'CANCELLED'}
        _, title, self._effect = next(item for item in _OPERATIONS if item[0] == self.operation)
        return context.window_manager.invoke_props_dialog(
            self, width=455, title=iface(title), confirm_text=iface('Create Copy'), translate=False)

    def draw(self, context):
        layout = self.layout
        pair = self._snapshot[-1]
        layout.label(text=self._effect)
        layout.prop(self, 'reverse')
        for role, index in (('Surface', int(self.reverse)), ('Cutter', int(not self.reverse))):
            row = layout.split(factor=0.24)
            row.label(text=role)
            row.label(text=('A · ' if index == 0 else 'B · ') + pair[index][0], translate=False)
        layout.prop(self, 'solid_display')
        layout.label(text='Only the copy is added. Rendering is disabled for it.', icon='INFO')
        if self.solid_display:
            layout.label(text='Hide the original manually if it overlaps the copy.', icon='INFO')

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not owner:
            return {'CANCELLED'}
        self._source = ''
        with menubar_runtime._override(owner):
            if _snapshot(bpy.context, self.operation) != self._snapshot:
                self.report({'WARNING'}, iface('Inputs or destination changed. Reopen the options.'))
                return {'CANCELLED'}
            return bpy.ops.mesh.axismeld_split_edges_copy(
                'EXEC_DEFAULT', False, operation=self.operation,
                reverse=self.reverse, solid_display=self.solid_display)


COMMAND_POLLS = {'mesh.boolean_' + key + '.options': allowed
                 for key in ('slice', 'hole_punch', 'cut_out', 'split_edges')}
classes = (OBJECT_OT_axismeld_boolean_copy_options,)
