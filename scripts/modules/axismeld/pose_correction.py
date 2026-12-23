# SPDX-License-Identifier: GPL-2.0-or-later
"""Inspect armature inputs and adjust existing, undriven relative shape weights."""

import bpy

from . import menubar_runtime
from .commands import PRESET_NAME
from .translations import iface


KEY = 'deform.pose_correction'
_SELECT = 'Select one visible mesh with an enabled Armature modifier and relative shape keys'


def _bindings(obj):
    return tuple((mod, mod.object) for mod in obj.modifiers
                 if mod.type == 'ARMATURE' and mod.show_viewport and mod.object and
                 mod.object.type == 'ARMATURE' and not mod.object.is_missing and
                 mod.object.pose and (mod.use_vertex_groups or mod.use_bone_envelopes))


def target(context, key=KEY):
    obj = context.active_object
    if (key != KEY or context.mode != 'OBJECT' or not obj or obj.type != 'MESH' or
            obj != context.view_layer.objects.active or tuple(context.selected_objects) != (obj,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return None
    keys = obj.data.shape_keys
    if not keys or not keys.use_relative or not keys.reference_key or len(keys.key_blocks) < 2:
        return None
    rigs = tuple((mod.as_pointer(), rig.session_uid, rig.data.session_uid, rig.data.pose_position)
                 for mod, rig in _bindings(obj))
    if not rigs:
        return None
    return (context.scene.session_uid, context.view_layer.as_pointer(), context.space_data.as_pointer(),
            obj.session_uid, obj.data.session_uid, keys.session_uid, rigs)


def available(context, key=KEY):
    from bl_ui.space_axismeld_layout import is_maya_panel
    try:
        win = context.window
        wm = context.window_manager
        if (not win or win.screen != context.screen or win.workspace != context.workspace or
                win.scene != context.scene or win.view_layer != context.view_layer or
                context.area.type != 'VIEW_3D' or context.area.spaces.active != context.space_data or
                context.region.type != 'WINDOW' or wm.is_interface_locked or
                wm.keyconfigs.active.name != PRESET_NAME or not is_maya_panel(context)):
            return False, 'Source window is unavailable'
        if not target(context, key):
            return False, _SELECT
        if not bpy.ops.wm.call_panel.poll():
            return False, 'Native operation is unavailable'
        return True, ''
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return False, 'Source window is unavailable'


def _driver(keys, block):
    data = keys.animation_data
    if data and data.drivers:
        return data.drivers.find(block.path_from_id('value'), index=0)
    return None


def _bone_inputs(curve, rigs):
    # Report direct variable targets, never infer relationships from names or scripts.
    seen = set()
    for var in curve.driver.variables:
        if var.type not in {'TRANSFORMS', 'ROTATION_DIFF', 'LOC_DIFF'}:
            continue
        for ref in var.targets:
            rig = ref.id
            if rig not in rigs or not ref.bone_target:
                continue
            bone = rig.pose.bones.get(ref.bone_target)
            if bone and (rig, bone.name) not in seen:
                seen.add((rig, bone.name))
                yield rig.name + ' / ' + bone.name


class AXISMELD_UL_pose_weights(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        from bl_ui.space_axismeld_channel_blends import _editable

        if item == data.reference_key:
            layout.label(text=item.name, icon='SHAPEKEY_DATA', translate=False)
            return
        driven = _driver(data, item) is not None
        locked = (item.mute or item.lock_shape or item.is_property_readonly('value') or
                  not _editable(context, active_data, data))
        row = layout.split(factor=0.55)
        row.label(text=item.name, translate=False,
                  icon='DRIVER' if driven else 'LOCKED' if locked else 'SHAPEKEY_DATA')
        value = row.row(align=True)
        value.enabled = not locked and not driven
        value.use_property_decorate = False
        value.context_string_set('axismeld_pinned_attribute', '1')
        value.prop(item, 'value', text='', slider=True)


class VIEW3D_PT_axismeld_pose_correction(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Armature and Shape Key Weights'
    bl_ui_units_x = 25

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def draw(self, context):
        from bl_ui.space_axismeld_channel_blends import _editable

        if not target(context):
            return
        obj = context.active_object
        keys = obj.data.shape_keys
        layout = self.layout
        layout.label(text=obj.name, icon='MESH_DATA', translate=False)
        bindings = _bindings(obj)
        for mod, rig in bindings:
            state = 'Pose Position' if rig.data.pose_position == 'POSE' else 'Rest Position'
            row = layout.row()
            row.label(text=mod.name + ' · ' + rig.name, icon='ARMATURE_DATA', translate=False)
            row.label(text=iface(state), translate=False)

        layout.label(text=iface('Relative Shape Keys'), translate=False)
        if not _editable(context, obj, keys):
            layout.label(text=iface('Read only'), icon='LOCKED', translate=False)
        listing = layout.row()
        listing.enabled = not obj.show_only_shape_key and not obj.is_property_readonly('active_shape_key_index')
        listing.template_list('AXISMELD_UL_pose_weights', '', keys, 'key_blocks',
                              obj, 'active_shape_key_index', rows=6, maxrows=8)
        block = obj.active_shape_key
        if block and block != keys.reference_key:
            if block.relative_key:
                layout.label(text=iface('Relative To') + ': ' + block.relative_key.name, translate=False)
            curve = _driver(keys, block)
            if curve:
                layout.label(text=iface('Driven weight (read only)'), icon='DRIVER', translate=False)
                for name in _bone_inputs(curve, {rig for _, rig in bindings}):
                    layout.label(text=name, icon='BONE_DATA', translate=False)
        token = menubar_runtime.source_token(context)
        row = layout.row()
        row.operator_context = 'EXEC_REGION_WIN'
        row.enabled = menubar_runtime.available(context, 'action', 'editor.shape', token)[0]
        op = row.operator('wm.axismeld_menubar_execute', text=iface('Shape Key Editor (New Window)'),
                          icon='SHAPEKEY_DATA', translate=False)
        op.kind, op.key, op.token = 'action', 'editor.shape', token


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    status = bpy.ops.wm.call_panel('EXEC_DEFAULT', False,
                                   name=VIEW3D_PT_axismeld_pose_correction.__name__, keep_open=True)
    return {'FINISHED'} if 'INTERFACE' in status else status


classes = (AXISMELD_UL_pose_weights, VIEW3D_PT_axismeld_pose_correction)
