# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded Skin cleanup on native deform data, without mode/selection mutation."""
import bpy
from bpy.types import Operator
from bpy.props import BoolProperty, FloatProperty



def context_error(context):
    """Cheap, read-only menu guard. Per-vertex validation happens before writing."""
    if getattr(getattr(context, 'area', None), 'type', '') != 'VIEW_3D':
        return 'Use the source 3D View'
    if context.mode not in {'OBJECT', 'EDIT_MESH', 'PAINT_WEIGHT'}:
        return 'Use Object, Mesh Edit or Weight Paint mode'
    obj = context.active_object
    if obj is None or obj.type != 'MESH' or not obj.select_get():
        return 'Select an active mesh'
    if not context.scene.is_editable or not obj.is_editable or not obj.data.is_editable:
        return 'The mesh and object must be editable'
    if obj.library or obj.data.library or obj.override_library or obj.data.override_library:
        return 'Linked and overridden meshes are not supported by this adapter'
    if obj.data.users - int(obj.data.use_fake_user) != 1:
        return 'Shared mesh data is not supported; make it single-user explicitly'
    if context.mode == 'EDIT_MESH' and len(context.objects_in_mode) != 1:
        return 'Multi-object Edit mode is not supported by this adapter'
    modifiers = [m for m in obj.modifiers if m.type == 'ARMATURE']
    if len(modifiers) != 1:
        return 'Exactly one Armature modifier is required, including disabled modifiers'
    mod = modifiers[0]
    if not mod.object or mod.object.type != 'ARMATURE' or not mod.show_viewport or not mod.use_vertex_groups:
        return 'Enable a valid Armature modifier with vertex group deformation'
    names = {b.name for b in mod.object.data.bones if b.use_deform}
    if not any(g.name in names for g in obj.vertex_groups):
        return 'No vertex groups match this armature\'s deform bones'
    return ''


def scope_label(context):
    if context.mode == 'EDIT_MESH':
        return 'Selected visible vertices of the active mesh'
    mesh = context.active_object.data
    if context.mode == 'PAINT_WEIGHT':
        if mesh.use_paint_mask_vertex:
            return 'Vertex mask: selected visible vertices'
        if mesh.use_paint_mask:
            return 'Face mask: visible vertices of selected visible faces'
    return 'All visible vertices of the active mesh'


class _SkinWeightOperation:
    bl_options = {'REGISTER', 'UNDO'}
    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        reason = context_error(context)
        if reason:
            cls.poll_message_set(reason)
        return not reason

    def invoke(self, context, event):
        if self.show_options:
            self._dialog_target = context.active_object.as_pointer()
            return context.window_manager.invoke_props_dialog(self, width=460)
        return self.execute(context)

    def draw(self, context):
        layout = self.layout
        reason = context_error(context)
        if reason:
            layout.label(text=reason, icon='ERROR')
            return
        layout.label(text='Active Mesh: ' + context.active_object.name, icon='MESH_DATA')
        mod = next(m for m in context.active_object.modifiers if m.type == 'ARMATURE')
        layout.label(text='Armature: ' + mod.object.name, icon='ARMATURE_DATA')
        layout.label(text=scope_label(context))
        layout.label(text='Deform bone groups only; group locks are always preserved')
        if self.operation == 'NORMALIZE':
            layout.prop(self, 'lock_active')
            layout.label(text='One-time operation; zero totals remain unassigned')
        else:
            layout.prop(self, 'threshold')
            layout.prop(self, 'keep_strongest')
            layout.prop(self, 'normalize_after')
            layout.label(text='Strictly below threshold; equal weights are retained')

    def execute(self, context):
        reason = context_error(context)
        if not reason and getattr(self, '_dialog_target', context.active_object.as_pointer()) != context.active_object.as_pointer():
            reason = 'The active mesh changed while Options was open'
        if reason:
            self.report({'WARNING'}, reason)
            return {'CANCELLED'}
        # F9 restores the undo state and can replace ID pointers. This guard is
        # only for the interval between opening Options and its first confirm.
        if hasattr(self, '_dialog_target'):
            del self._dialog_target
        prune = self.operation == 'PRUNE'
        try:
            visited, changed, zero = context.active_object.axismeld_skin_weights(
                prune=prune, lock_active=not prune and self.lock_active,
                keep_strongest=not prune or self.keep_strongest,
                normalize_after=not prune or self.normalize_after,
                threshold=self.threshold if prune else 0.0)
        except (RuntimeError, ValueError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        if not visited:
            self.report({'WARNING'}, 'No visible vertices in the current selection scope')
            return {'CANCELLED'}
        if not changed:
            self.report({'INFO'}, 'No weights changed; zero-total vertices: ' + str(zero))
            # Adjust Last Operation already restored the pre-operation state.
            if self.options.is_repeat and not self.options.is_repeat_last:
                return {'FINISHED'}
            return {'CANCELLED'}
        self.report({'INFO'}, 'Changed vertices: %d; zero-total vertices: %d' % (changed, zero))
        return {'FINISHED'}


class OBJECT_OT_axismeld_skin_normalize_weights(_SkinWeightOperation, Operator):
    bl_idname = 'object.axismeld_skin_normalize_weights'
    bl_label = 'Normalize Weights'
    bl_description = ('Normalize active mesh deform weights once, preserving locked and non-bone groups; '
                      'does not enable a persistent Maya normalization mode')
    operation = 'NORMALIZE'
    lock_active: BoolProperty(name='Lock Active', default=False,
        description='Additionally preserve the active group for this operation only')


class OBJECT_OT_axismeld_skin_prune_weights(_SkinWeightOperation, Operator):
    bl_idname = 'object.axismeld_skin_prune_weights'
    bl_label = 'Prune Small Weights'
    bl_description = ('Remove active mesh unlocked deform weights strictly below the threshold; '
                      'preserve non-bone groups and the current vertex selection scope')
    operation = 'PRUNE'
    threshold: FloatProperty(name='Prune Below', default=.01, min=0, max=1, precision=4,
        description='Remove weights strictly below this value; equal weights remain')
    keep_strongest: BoolProperty(name='Keep Strongest', default=True,
        description='Keep the strongest positive deform influence if pruning would clear the vertex')
    normalize_after: BoolProperty(name='Normalize After', default=True,
        description='Normalize remaining weights once, preserving locked weights; zero totals stay zero')


classes = (OBJECT_OT_axismeld_skin_normalize_weights, OBJECT_OT_axismeld_skin_prune_weights)
