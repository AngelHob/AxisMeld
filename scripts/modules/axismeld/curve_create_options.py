# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native Curve Pen/Draw settings and one-shot EP/arc placement options."""
from functools import partial

import bpy
from bpy.props import IntProperty, StringProperty

from . import menubar_runtime, property_navigation
from .commands import PRESET_NAME
from .curve_create_entries import CURVE_CREATE_OPTIONS, SPECS
from .translations import iface


_EDIT = {'curve.pen.options', 'curve.draw.options'}
_EP = 'curve.ep_curve.options'
_TITLES = {spec.id: spec.label for spec in SPECS}


def _view(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    return bool(context.window and context.area and context.area.type == 'VIEW_3D' and
                context.region and context.region.type == 'WINDOW' and
                context.region_data and
                context.window_manager.keyconfigs.active.name == PRESET_NAME and
                not context.window_manager.is_interface_locked and is_maya_panel(context))


def _available(command, context):
    from . import modeling_adapter
    if command not in CURVE_CREATE_OPTIONS or not _view(context):
        return False
    if not modeling_adapter.available(context, command.removesuffix('.options'))[0]:
        return False
    if command in _EDIT:
        # The selected tool will be activated before the actual panel request.
        return property_navigation.menu_panel(context, 'TOOL', hotbox=True, activating_tool=True)[0]
    return all(op.bl_idname == 'VIEW3D_OT_axismeld_hotbox' for op in context.window.modal_operators)


def _stamp(context):
    return (menubar_runtime.source_token(context), context.window.as_pointer(),
            context.workspace.session_uid, context.scene.session_uid,
            context.space_data.as_pointer(), context.region_data.as_pointer(),
            context.view_layer.active_layer_collection.as_pointer(), context.collection.session_uid)


def _place(stamp, command, kwargs):
    # Never retain an operator or a Python RNA wrapper across the dialog's dismissal.
    ctx = bpy.context
    try:
        window = next((w for w in ctx.window_manager.windows if w.as_pointer() == stamp[1]), None)
        if not window or window.modal_operators:
            return
        with ctx.temp_override(window=window):
            source = menubar_runtime._from_token(ctx, stamp[0], True)
        if not source:
            return
        with menubar_runtime._override(source):
            if not _available(command, ctx) or _stamp(ctx) != stamp:
                return
            if command == _EP:
                bpy.ops.curve.axismeld_create_ep('INVOKE_DEFAULT', True, **kwargs)
            else:
                bpy.ops.curve.axismeld_create_arc('INVOKE_DEFAULT', True, **kwargs)
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        # The view or its editable collection may have gone away.
        return


class CURVE_OT_axismeld_curve_create_options(bpy.types.Operator):
    bl_idname = 'curve.axismeld_curve_create_options'
    bl_label = 'Curve Tool Settings'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    resolution_u: IntProperty(name='Resolution U', min=1, max=64, default=12, options={'SKIP_SAVE'})
    minimum_spans: IntProperty(name='Minimum Arc Spans', min=1, max=32, default=1,
                               options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode in {'OBJECT', 'EDIT_CURVE'} and _view(context)

    def invoke(self, context, _event):
        if self.command in _EDIT:
            return self.execute(context)
        if not _available(self.command, context):
            return {'CANCELLED'}
        self._command = self.command
        self._source = _stamp(context)
        if not self._source[0]:
            return {'CANCELLED'}
        if not self.properties.is_property_set("resolution_u"):
            self.resolution_u = 12 if self.command == _EP else 16
        return context.window_manager.invoke_props_dialog(
            self, width=390, title=iface(_TITLES[self.command]), confirm_text=iface('Start Tool'),
            translate=False)

    def draw(self, _context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, 'resolution_u')
        if self.command != _EP:
            layout.prop(self, 'minimum_spans')
            layout.label(text='Each arc span covers at most 90 degrees.')
        layout.label(text='Place points in the view. Enter or Q confirms.')

    def execute(self, context):
        if self.command in _EDIT:
            from . import modeling_adapter
            if not _available(self.command, context):
                return {'CANCELLED'}
            result = modeling_adapter.run(context, self.command.removesuffix('.options'))
            if 'FINISHED' not in result:
                return {'CANCELLED'}
            ok, reason = property_navigation.menu_panel(context, 'TOOL', hotbox=True, show=True)
            if not ok:
                self.report({'WARNING'}, iface(reason or 'Tool active. Open Tool Settings in the sidebar.'))
            return {'FINISHED'}
        if self.command != getattr(self, '_command', None) or context.window.as_pointer() != self._source[1]:
            return {'CANCELLED'}
        kwargs = {'resolution_u': self.resolution_u}
        if self.command != _EP:
            kwargs.update(three_points=self.command == 'curve.three_point_arc.options',
                          minimum_spans=self.minimum_spans)
        bpy.app.timers.register(partial(_place, self._source, self.command, kwargs), first_interval=0.025)
        return {'FINISHED'}


COMMAND_POLLS = {key: partial(_available, key) for key in CURVE_CREATE_OPTIONS}
classes = (CURVE_OT_axismeld_curve_create_options,)
