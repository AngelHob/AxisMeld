# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Inspect scene Keying Sets and edit their explicit RNA paths in place."""

import bpy

from .commands import PRESET_NAME


KEY = 'window.key_links'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _custom_set(scene):
    # The active pointer can refer to a built-in even though the list excludes them.
    sets = scene.keying_sets
    if sets.active_index < 0:
        return None
    active = sets.active
    return active if active and active.is_path_absolute else None


def target(context, key):
    if key != KEY:
        return None
    scene = context.scene
    active = _custom_set(scene)
    path = active.paths.active if active else None
    return (scene.session_uid, context.workspace.session_uid, context.view_layer.as_pointer(),
            scene.keying_sets.active_index, active.as_pointer() if active else 0,
            path.as_pointer() if path else 0)


def available(context, key):
    from bl_ui.space_axismeld_layout import is_maya_panel
    try:
        win = context.window
        wm = context.window_manager
        scene = context.scene
        if (key != KEY or not win or win.screen != context.screen or win.scene != scene or
                win.workspace != context.workspace or win.view_layer != context.view_layer or
                context.area.type != 'VIEW_3D' or context.area.spaces.active != context.space_data or
                context.region.type != 'WINDOW' or wm.is_interface_locked or
                wm.keyconfigs.active.name != PRESET_NAME or not is_maya_panel(context)):
            return False, 'Source window is unavailable'
        if not scene.is_editable or scene.library or scene.override_library:
            return False, 'Use an editable local scene'
        if context.screen.is_animation_playing or bpy.app.is_job_running('RENDER'):
            return False, 'Stop playback and rendering first'
        if not bpy.ops.wm.call_panel.poll():
            return False, 'Native operation is unavailable'
        return True, ''
    except _ERRORS:
        return False, 'Source window is unavailable'


class VIEW3D_PT_axismeld_key_links(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Keying Sets and Channels'
    bl_ui_units_x = 29

    @classmethod
    def poll(cls, context):
        return available(context, KEY)[0]

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        layout.use_property_decorate = False
        layout.label(text=scene.name, icon='SCENE_DATA', translate=False)
        if not scene.keying_sets:
            layout.label(text='Add a custom set in Scene Properties > Keying Sets', icon='INFO')
            return

        layout.label(text='Selecting a set changes the active keying set', icon='INFO')
        active = _custom_set(scene)
        columns = layout.split(factor=0.42)
        left = columns.column()
        left.label(text='Keying Sets')
        left.template_list('UI_UL_list', 'axismeld_key_links', scene, 'keying_sets',
                           scene.keying_sets, 'active_index', rows=4, maxrows=4)
        right = columns.column()
        right.label(text='Paths')
        if active is None:
            right.label(text='Select a custom keying set')
            return
        right.template_list('SCENE_UL_keying_set_paths', 'axismeld_key_links', active, 'paths',
                            active.paths, 'active_index', rows=4, maxrows=4)

        layout.label(text='Edits apply immediately. No keys are inserted.', icon='INFO')
        settings = layout.column()
        settings.use_property_split = True
        settings.prop(active, 'bl_label', text='Name')
        settings.prop(active, 'bl_description')
        path = active.paths.active
        if not path:
            if active.paths:
                layout.label(text='Select a path to edit its target')
            else:
                layout.label(text='Add paths in Scene Properties > Keying Sets', icon='INFO')
            return

        # Same controls as SCENE_PT_keying_set_paths. Leave removal in Scene Properties.
        settings.separator()
        settings.template_any_ID(path, 'id', 'id_type', text='Target ID-Block')
        settings.template_path_builder(path, 'data_path', path.id, text='Data Path')
        settings.prop(path, 'use_entire_array', text='Array All Items')
        if not path.use_entire_array:
            settings.prop(path, 'array_index', text='Index')
        settings.prop(path, 'group_method', text='F-Curve Grouping')
        if path.group_method == 'NAMED':
            settings.prop(path, 'group')


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False,
                                   name=VIEW3D_PT_axismeld_key_links.__name__, keep_open=True)
    return {'FINISHED'} if 'INTERFACE' in result else result


classes = (VIEW3D_PT_axismeld_key_links,)
