# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Mesh sculpt keys. Share the Mesh Tools actions, including Draw confirmation."""

from . import sculpt_brushes


_DIGITS = ('ZERO', 'ONE', 'TWO', 'THREE', 'FOUR', 'FIVE', 'SIX', 'SEVEN', 'EIGHT', 'NINE')
_NAMES = ('freeze', 'sculpt', 'smooth', 'relax', 'grab', 'pinch', 'flatten', 'foamy', 'spray', 'repeat')
_FRAME = 'axismeld.sculpt_frame'
SHORTCUTS = {'axismeld.sculpt_switch_' + name: digit for name, digit in zip(_NAMES, _DIGITS, strict=True)}
SHORTCUTS[_FRAME] = 'F'


class _SculptSwitch:
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        from bl_ui.space_axismeld_layout import is_maya_panel

        return bool(is_maya_panel(context) and context.region_data and
                    sculpt_brushes.available(context, 'sculpt.sculpt') and
                    not context.window_manager.is_interface_locked and
                    not context.screen.is_animation_playing and not context.screen.is_scrubbing and
                    not context.window.modal_operators)

    def invoke(self, context, event):
        from .sculpt_keys import claim
        from .translations import iface

        owned, _tap = claim(context, event, self.bl_idname)
        if not owned or event.value != 'PRESS' or event.is_repeat:
            return {'PASS_THROUGH'}
        if self.command == 'view.focus_selected':
            from . import adapter

            if adapter.available(context, self.command)[0]:
                return {'PASS_THROUGH'}
            if context.space_data.lock_camera and context.region_data.view_perspective == 'CAMERA':
                return {'PASS_THROUGH'}
            name, kwargs = adapter.VIEW_OPS[self.command]
            op = getattr(bpy.ops.view3d, name)
            if not op.poll():
                return {'PASS_THROUGH'}
            return op('INVOKE_DEFAULT', **kwargs)

        from . import modeling_adapter

        try:
            ok, reason = modeling_adapter.available(context, self.command)
            if not ok:
                self.report({'WARNING'}, iface(reason))
                return {'CANCELLED'}
            result = modeling_adapter.run(context, self.command, invoke=True)
        except (RuntimeError, ValueError) as exc:
            self.report({'WARNING'}, iface(str(exc)))
            return {'CANCELLED'}
        # The child Draw dialog owns both confirmation and cancellation.
        if 'RUNNING_MODAL' in result:
            return {'FINISHED'}
        if 'FINISHED' not in result and self.command in sculpt_brushes.BRUSHES:
            self.report({'WARNING'}, iface('The sculpt brush could not be activated.'))
            return {'CANCELLED'}
        return result


def _operator(identifier):
    if identifier == _FRAME:
        command = 'view.focus_selected'
        label = 'Center on Sculpt Stroke'
        hint = 'Center this view on the last sculpt stroke without zooming'
    else:
        command = 'sculpt.' + identifier.removeprefix('axismeld.sculpt_switch_')
        if command in sculpt_brushes.STROKES:
            _, label, hint = sculpt_brushes.STROKES[command]
        else:
            stem, asset, _ = sculpt_brushes.BRUSHES[command]
            label = sculpt_brushes.BRUSH_LABELS.get(command, stem + ' Tool')
            hint = sculpt_brushes.BRUSH_HINTS.get(command, asset)

    return type('AXISMELD_OT_' + identifier.partition('.')[2], (_SculptSwitch, bpy.types.Operator), {
        '__module__': __name__,
        'bl_idname': identifier,
        'bl_label': label,
        'bl_description': hint,
        'command': command,
    })


# The offline keymap imports SHORTCUTS without loading Blender or the modeling adapter.
try:
    import bpy
except ModuleNotFoundError:
    classes = ()
else:
    classes = tuple(_operator(identifier) for identifier in SHORTCUTS)
