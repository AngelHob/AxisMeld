# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-click world-space alignment to the active mesh."""

from hashlib import blake2s

import bpy
from bpy.props import StringProperty

from . import align_objects_options as align
from . import menubar_runtime
from .translations import iface


_ROWS = (
    ('X', (('Left (−X)', 'ALIGN_LEFT'), ('Center', 'ALIGN_CENTER'), ('Right (+X)', 'ALIGN_RIGHT'))),
    ('Y', (('Front (−Y)', 'TRIA_DOWN_BAR'), ('Center', 'PIVOT_BOUNDBOX'), ('Back (+Y)', 'TRIA_UP_BAR'))),
    ('Z', (('Bottom (−Z)', 'ALIGN_BOTTOM'), ('Center', 'ALIGN_MIDDLE'), ('Top (+Z)', 'ALIGN_TOP'))),
)
_SIDES = ('MIN', 'CENTER', 'MAX')


def _signature(state):
    # The snapshot contains primitive identities, transforms, locks and bounds only.
    # Avoid copying it into every button or retaining mutable session state.
    return blake2s(repr(state).encode('utf-8', 'surrogatepass')).hexdigest()


class TRANSFORM_OT_axismeld_align_tool_step(bpy.types.Operator):
    bl_idname = 'transform.axismeld_align_tool_step'
    bl_label = 'Align to Active Object'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    signature: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axis: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    side: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    # Match the options operator's apply interface without exposing a second reference.
    reference = 'ACTIVE'

    @property
    def axes(self):
        return {self.axis}

    def execute(self, context):
        if self.axis not in ('X', 'Y', 'Z') or self.side not in _SIDES:
            return {'CANCELLED'}
        owner = menubar_runtime._from_token(context, self.source, True)
        if owner:
            with menubar_runtime._override(owner):
                state, objects = align._snapshot(bpy.context)
                if state and _signature(state) == self.signature:
                    return align._apply(self, objects, state[-1])
        self.report({'WARNING'}, iface('Source, selection or bounds changed. Reopen Align Objects.'))
        return {'CANCELLED'}


class TRANSFORM_OT_axismeld_align_tool(bpy.types.Operator):
    bl_idname = 'transform.axismeld_align_tool'
    bl_label = 'Align Tool'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return align.available(context)

    def execute(self, context):
        source = menubar_runtime.source_token(context)
        state, objects = align._snapshot(context)
        if not state or not menubar_runtime._from_token(context, source, True):
            self.report({'WARNING'}, iface('Select independent static meshes in one scene'))
            return {'CANCELLED'}
        signature = _signature(state)
        active_name = objects[0].name
        locked = tuple(any(obj.lock_location[i] for obj in objects[1:]) for i in range(3))

        def draw(menu, _context):
            layout = menu.layout
            layout.operator_context = 'EXEC_DEFAULT'
            layout.label(text=active_name, icon='OBJECT_DATA', translate=False)
            layout.label(text='World Axes')
            for index, (axis, buttons) in enumerate(_ROWS):
                line = layout.split(factor=.13, align=True)
                line.label(text=axis, translate=False, icon='LOCKED' if locked[index] else 'NONE')
                row = line.row(align=True)
                row.enabled = not locked[index]
                for side, (label, icon) in zip(_SIDES, buttons):
                    props = row.operator(TRANSFORM_OT_axismeld_align_tool_step.bl_idname, text=label, icon=icon)
                    props.source = source
                    props.signature = signature
                    props.axis = axis
                    props.side = side

        context.window_manager.popup_menu(draw, title=iface('Align to Active Object'), icon='PIVOT_BOUNDBOX')
        return {'FINISHED'}


COMMAND_POLLS = {'transform.align_tool': align.available}
classes = (TRANSFORM_OT_axismeld_align_tool_step, TRANSFORM_OT_axismeld_align_tool)
