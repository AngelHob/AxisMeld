# SPDX-License-Identifier: GPL-2.0-or-later
"""Native Grease Pencil onion skinning controls for the source viewport."""

from types import SimpleNamespace

import bpy

from .commands import PRESET_NAME
from .translations import iface


KEY = 'window.ghosting_editor'


def target(context, key):
    obj = context.active_object
    if (key != KEY or not obj or obj.type != 'GREASEPENCIL' or
            obj != context.view_layer.objects.active or context.area.type != 'VIEW_3D' or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return None
    data = obj.data
    layer = data.layers.active
    return (context.scene.session_uid, context.view_layer.as_pointer(), context.space_data.as_pointer(),
            obj.session_uid, data.session_uid, layer.as_pointer() if layer else 0, context.mode)


def available(context, key):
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
            return False, 'Make a visible Grease Pencil object active'
        if not bpy.ops.wm.call_panel.poll():
            return False, 'Native operation is unavailable'
        return True, ''
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return False, 'Source window is unavailable'


class VIEW3D_PT_axismeld_ghost(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Grease Pencil Onion Skinning'
    bl_ui_units_x = 24

    @classmethod
    def poll(cls, context):
        return available(context, KEY)[0]

    def draw(self, context):
        from bl_ui import properties_data_grease_pencil as panels

        obj = context.active_object
        data = obj.data
        layout = self.layout
        layout.label(text=obj.name, icon='OBJECT_DATA', translate=False)
        overlay = context.space_data.overlay
        row = layout.row(align=True)
        row.prop(overlay, 'use_gpencil_onion_skin', text='Onion Skin')
        sub = row.row(align=True)
        sub.active = overlay.use_gpencil_onion_skin
        sub.prop(overlay, 'use_gpencil_onion_skin_active_object', text='Active Object Only')
        if not overlay.show_overlays or context.screen.is_animation_playing:
            layout.label(text=iface('Enable overlays and stop playback to see onion skins'),
                         icon='INFO', translate=False)

        layout.separator()
        editable = all(item.is_editable and not item.library and not item.override_library
                       for item in (obj, data))
        if not editable:
            layout.label(text=iface('Grease Pencil data is read-only'), icon='LOCKED', translate=False)
        elif data.users > 1:
            layout.label(text=iface('Shared data: changes affect all users'), icon='INFO', translate=False)
        body = layout.column()
        body.enabled = editable
        layer = data.layers.active
        if layer:
            row = body.row()
            row.label(text=layer.name, translate=False)
            row.prop(layer, 'use_onion_skinning', text='Onion Skinning')

        # A 3D View lacks the Properties editor's grease_pencil context member.
        # Supply the actual active ID and isolate native layout flags in child columns.
        source = SimpleNamespace(grease_pencil=data)
        panels.DATA_PT_grease_pencil_onion_skinning.draw(
            SimpleNamespace(layout=body.column()), source)
        body.prop(data, 'use_ghost_custom_colors', text='Custom Colors')
        panels.DATA_PT_grease_pencil_onion_skinning_custom_colors.draw(
            SimpleNamespace(layout=body.column()), source)
        panels.DATA_PT_grease_pencil_onion_skinning_display.draw(
            SimpleNamespace(layout=body.column()), source)


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False, name=VIEW3D_PT_axismeld_ghost.__name__,
                                   keep_open=True)
    return {'FINISHED'} if 'INTERFACE' in result else result


classes = (VIEW3D_PT_axismeld_ghost,)
