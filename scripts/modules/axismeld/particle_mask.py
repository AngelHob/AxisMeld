# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Enter Blender's legacy hair point selection from the component mask."""

import bpy


_VIEW = 'Use a Maya 3D View in Object Mode'
_MESH = 'Select one visible local editable mesh'
_HAIR = 'Use one enabled local legacy hair system without dynamics or baked caches'
_MIXED = 'Use a hair mesh without cloth or soft body and set Particle Edit to Particles'
_MIRROR = 'Disable X Mirror before editing legacy hair points'
_DISPLAY = 'Show overlays and legacy hair in the viewport'
_INVALID = 'No editable legacy hair points are available'
_BOX = 'builtin.select_box'
_ERRORS = (AttributeError, IndexError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def _local(owner):
    return owner and owner.is_editable and not owner.library and not owner.override_library


def available(context):
    from bl_ui.space_axismeld_layout import is_maya_panel

    try:
        win, area, region = context.window, context.area, context.region
        view, layer = context.space_data, context.view_layer
        if (not win or not area or area.type != 'VIEW_3D' or not region or region.type != 'WINDOW' or
                area.spaces.active != view or not is_maya_panel(context) or context.mode != 'OBJECT' or
                win.scene != context.scene or win.view_layer != layer or not _local(context.scene) or
                context.window_manager.is_interface_locked or context.screen.is_animation_playing):
            return False, _VIEW
        obj = context.active_object
        if (not obj or obj != layer.objects.active or obj.type != 'MESH' or obj.mode != 'OBJECT' or
                not _local(obj) or not _local(obj.data) or tuple(context.selected_objects) != (obj,) or
                not obj.select_get(view_layer=layer) or not obj.visible_get(view_layer=layer, viewport=view)):
            return False, _MESH
        systems = obj.particle_systems
        if len(systems) != 1 or not systems.active:
            return False, _HAIR
        system = systems.active
        settings = system.settings
        if (not _local(settings) or settings.type != 'HAIR' or system.use_hair_dynamics or
                not system.point_cache or system.point_cache.is_baked or system.point_cache.use_external or
                system.point_cache.use_disk_cache):
            return False, _HAIR
        # Do not assign ParticleEdit.type: its RNA update can discard the current path cache.
        if (context.tool_settings.particle_edit.type != 'PARTICLES' or
                any(mod.type in {'CLOTH', 'SOFT_BODY'} for mod in obj.modifiers)):
            return False, _MIXED
        mods = [mod for mod in obj.modifiers if mod.type == 'PARTICLE_SYSTEM']
        if len(mods) != 1 or not mods[0].show_viewport or mods[0].particle_system != system:
            return False, _HAIR
        # Native initialization calls PE_apply_mirror, even before the first brush stroke.
        if obj.data.use_mirror_x:
            return False, _MIRROR
        if (not view.overlay.show_overlays or not settings.display_percentage or
                settings.display_method == 'NONE' or
                (settings.display_method == 'RENDER' and settings.render_type == 'NONE')):
            return False, _DISPLAY
        if not bpy.ops.object.mode_set.poll() or not bpy.ops.particle.particle_edit_toggle.poll():
            return False, _INVALID
        return True, ''
    except _ERRORS:
        return False, _INVALID


def _tool(context):
    tool = context.workspace.tools.from_space_view3d_mode('PARTICLE', create=False)
    return tool.idname if tool else ''


def _activate(context, name):
    if _tool(context) == name:
        return True
    result = bpy.ops.wm.tool_set_by_id('EXEC_DEFAULT', False, name=name, space_type='VIEW_3D')
    return 'FINISHED' in result and _tool(context) == name


def _restore(context, obj, previous, tool):
    if context.active_object != obj:
        return False
    if obj.mode == 'OBJECT':
        return True
    if obj.mode != 'PARTICLE_EDIT':
        return False
    restored = True
    try:
        edit = context.tool_settings.particle_edit
        if edit.select_mode != previous:
            edit.select_mode = previous
        restored = edit.select_mode == previous
    except _ERRORS:
        restored = False
    try:
        if tool and not _activate(context, tool):
            restored = False
    except _ERRORS:
        restored = False
    try:
        bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT', toggle=False)
        return restored and obj.mode == 'OBJECT'
    except _ERRORS:
        return False


class PARTICLE_OT_axismeld_particle_mask(bpy.types.Operator):
    bl_idname = 'particle.axismeld_particle_mask'
    bl_label = 'Edit Legacy Hair Points'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def execute(self, context):
        obj = context.active_object
        try:
            # ParticleSystem.is_editable reports past edits, not readiness of virgin hair.
            evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
            system = evaluated.particle_systems.active
            if (not system or not system.particles or not system.particles[0].hair_keys or
                    context.active_object != obj or not available(context)[0]):
                self.report({'WARNING'}, _INVALID)
                return {'CANCELLED'}
            previous = context.tool_settings.particle_edit.select_mode
            tool = _tool(context)
        except _ERRORS:
            self.report({'WARNING'}, _INVALID)
            return {'CANCELLED'}

        try:
            result = bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='PARTICLE_EDIT', toggle=False)
            edit = context.tool_settings.particle_edit
            # Mode entry alone may succeed without any PTCacheEdit. Poll, never select all.
            if ('FINISHED' not in result or context.active_object != obj or context.mode != 'PARTICLE' or
                    obj.mode != 'PARTICLE_EDIT' or edit.object != obj or edit.type != 'PARTICLES' or
                    not edit.is_hair or not bpy.ops.particle.select_all.poll()):
                raise RuntimeError
            if not tool:
                tool = _tool(context)
            if not _activate(context, _BOX):
                raise RuntimeError
            if edit.select_mode != 'POINT':
                edit.select_mode = 'POINT'
            if edit.select_mode != 'POINT' or _tool(context) != _BOX:
                raise RuntimeError
        except _ERRORS:
            if not _restore(context, obj, previous, tool):
                self.report({'ERROR'}, 'Could not restore the previous mode or tool. Undo immediately.')
                return {'FINISHED'}
            self.report({'WARNING'}, _INVALID)
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context):
    if not available(context)[0]:
        return {'CANCELLED'}
    return bpy.ops.particle.axismeld_particle_mask('EXEC_DEFAULT', True)


classes = (PARTICLE_OT_axismeld_particle_mask,)
