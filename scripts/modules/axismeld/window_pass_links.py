# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Expose the active view layer's existing engine-specific pass controls."""
import bpy

from .commands import PRESET_NAME

KEY = 'window.pass_links'
_PANELS = {
    'BLENDER_WORKBENCH': ('VIEWLAYER_PT_workbench_layer_passes_data',),
    'BLENDER_EEVEE': ('VIEWLAYER_PT_eevee_layer_passes_data',
                      'VIEWLAYER_PT_eevee_layer_passes_light',
                      'VIEWLAYER_PT_layer_passes_cryptomatte',
                      'VIEWLAYER_PT_layer_passes_aov'),
    'CYCLES': ('CYCLES_RENDER_PT_passes_data',
               'CYCLES_RENDER_PT_passes_light',
               'CYCLES_RENDER_PT_passes_crypto',
               'CYCLES_RENDER_PT_passes_aov',
               'CYCLES_RENDER_PT_passes_lightgroups'),
}
_UNSUPPORTED = 'Use View Layer Properties for this render engine'


def target(context, key):
    if key != KEY or not context.view_layer or not context.scene:
        return None
    return context.scene.session_uid, context.view_layer.as_pointer(), context.engine


def _panels(context):
    names = _PANELS.get(context.engine)
    if not names or context.engine != context.scene.render.engine:
        return ()
    # Only these built-in panels use scene and view layer data independent of a
    # pinned Properties editor. Never guess a type or switch engines on fallback.
    data = getattr(bpy.types, names[0], None)
    if not data or not data.poll(context):
        return ()
    return (data, *(cls for name in names[1:]
                    if (cls := getattr(bpy.types, name, None)) and cls.poll(context)))


def available(context, key):
    from bl_ui.space_axismeld_layout import is_maya_panel

    try:
        win = context.window
        wm = context.window_manager
        if (not win or win.screen != context.screen or win.workspace != context.workspace or
                win.scene != context.scene or win.view_layer != context.view_layer or
                context.area.type != 'VIEW_3D' or context.area.spaces.active != context.space_data or
                context.region.type != 'WINDOW' or wm.keyconfigs.active.name != PRESET_NAME or
                not is_maya_panel(context) or not target(context, key)):
            return False, 'Source window is unavailable'
        if wm.is_interface_locked or bpy.app.is_job_running('RENDER'):
            return False, 'Stop rendering before editing passes'
        scene = context.scene
        if not scene.is_editable or scene.library or scene.override_library:
            return False, 'Use an editable local scene'
        if not _panels(context):
            return False, _UNSUPPORTED
        if not bpy.ops.wm.call_panel.poll():
            return False, 'Native operation is unavailable'
        return True, ''
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return False, 'Source window is unavailable'


class VIEW3D_PT_axismeld_pass_links(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'View Layer and Render Passes'
    bl_ui_units_x = 23

    @classmethod
    def poll(cls, context):
        return available(context, KEY)[0]

    def draw(self, context):
        layout = self.layout
        panels = _panels(context)
        if not panels:
            layout.label(text=_UNSUPPORTED, icon='INFO')
            return
        layer = context.view_layer
        row = layout.row()
        row.label(text=layer.name, icon='RENDERLAYERS', translate=False)
        row.label(text={'BLENDER_WORKBENCH': 'Workbench', 'BLENDER_EEVEE': 'EEVEE',
                        'CYCLES': 'Cycles'}[context.engine], translate=False)
        if not layer.use:
            layout.label(text='This view layer is disabled for rendering', icon='INFO')
        layout.enabled = not (context.window_manager.is_interface_locked or bpy.app.is_job_running('RENDER'))
        # Keep the primary switches in reach and secondary lists out of the
        # main popover. Both use the original RNA, labels and engine limits.
        panels[0].draw(self, context)
        if len(panels) > 1:
            group = layout.grid_flow(columns=2, even_columns=True, row_major=True, align=True)
            group.use_property_split = False
            for panel in panels[1:]:
                group.popover(panel=panel.__name__, text=panel.bl_label)


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False,
                                   name=VIEW3D_PT_axismeld_pass_links.__name__, keep_open=True)
    return {'FINISHED'} if 'INTERFACE' in result else result


classes = (VIEW3D_PT_axismeld_pass_links,)
