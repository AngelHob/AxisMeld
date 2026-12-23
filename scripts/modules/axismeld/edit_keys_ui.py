# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later

import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty, StringProperty

from . import edit_keys, menubar_runtime, scale_keys
from .translations import iface


def _issue(signature, grid):
    step, issue = dict(signature[-4])[grid]
    if not issue and all(edit_keys.grid_frame(p[1][0], step) == p[1][0]
                         for row in signature[-1] for p in row[-1]):
        return 'Selected keys are already on this time grid.'
    return issue


class ANIM_OT_axismeld_edit_keys(bpy.types.Operator):
    bl_idname = 'anim.axismeld_edit_keys'
    bl_label = 'Edit Selected Keyframes'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    start_frame: IntProperty(name='Start Frame', min=-1048574, max=1048574, options={'SKIP_SAVE'})
    factor: FloatProperty(name='Time Scale Factor', min=0.001, max=1000.0, default=1.0,
                          soft_min=0.1, soft_max=4.0, precision=4, options={'SKIP_SAVE'})
    pivot: EnumProperty(name='Time Pivot', items=(('CURRENT', 'Current Frame', ''),
                                                 ('FIRST', 'First Selected Key', ''),
                                                 ('CUSTOM', 'Custom Frame', '')),
                        default='CURRENT', options={'SKIP_SAVE'})
    custom_frame: FloatProperty(name='Custom Frame', min=-1048574.0, max=1048574.0,
                                precision=4, options={'SKIP_SAVE'})
    grid: EnumProperty(items=(('NEAREST_FRAME', 'Whole Frames', ''),
                              ('NEAREST_SECOND', 'Whole Seconds', '')),
                       default='NEAREST_FRAME', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        if (self.command not in edit_keys.ROWS or self.command == edit_keys.COPY or
                self.command in edit_keys.RANGE_BODIES or self.command in edit_keys.BAKING):
            return {'CANCELLED'}
        self._source = menubar_runtime.source_token(context)
        target, _reason = edit_keys.targets(context, self.command)
        if not target or not menubar_runtime._from_token(context, self._source, True):
            return {'CANCELLED'}
        self._signature = target[0]
        if self.command in edit_keys.SCALING:
            if not self.properties.is_property_set('custom_frame'):
                self.custom_frame = self._signature[-4]
            return context.window_manager.invoke_props_dialog(
                self, width=495, title=iface('Scale Selected Key Times'),
                confirm_text=iface('Scale Keys'), translate=False)
        if self.command == edit_keys.SNAP_OPTIONS:
            title = 'Snap Selected Keys'
            if (not self.properties.is_property_set('grid') and _issue(self._signature, self.grid) and
                    not _issue(self._signature, 'NEAREST_SECOND')):
                self.grid = 'NEAREST_SECOND'
        elif self.command in edit_keys.PASTING:
            if self.command == edit_keys.PASTE_OPTIONS:
                self.start_frame = self._signature[-5]
            title = 'Paste Single Channel Keys'
        elif self.command == edit_keys.SNAP:
            if all(p[1][0].is_integer() for row in self._signature[-1] for p in row[-1]):
                self.report({'INFO'}, iface('Selected keys are already on whole frames.'))
                return {'CANCELLED'}
            title = 'Snap Selected Keys to Nearest Whole Frames'
        else:
            title = 'Cut Keys' if self.command == edit_keys.CUT else 'Delete Keys'
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=iface(title), confirm_text=iface(title), translate=False)

    def draw(self, context):
        if self.command in edit_keys.SCALING:
            scale_keys.draw(self)
            return
        if self.command in edit_keys.PASTING:
            count, frame, obj, action, path, index = self._signature[-6:]
            self.layout.label(text=obj, icon='OBJECT_DATA', translate=False)
            self.layout.label(text=action, icon='ACTION', translate=False)
            channel = f"{path}[{'XYZ'[index]}]  × {count}"
            if self.command == edit_keys.PASTE_OPTIONS:
                self.layout.label(text=channel, translate=False)
                self.layout.prop(self, 'start_frame')
                self.layout.label(text=iface('Only empty intervals are allowed. The playhead stays in place.'),
                                  icon='INFO', translate=False)
            else:
                self.layout.label(text=channel + '   ' + iface('Starting at frame') + f' {frame}', translate=False)
            self.layout.label(text=iface('Pasted keys become selected. Blender recalculates handles.'),
                              translate=False)
            return
        obj, action, rows = self._signature[-3:]
        if self.command == edit_keys.SNAP_OPTIONS:
            grids = dict(self._signature[-4])
            row = self.layout.row(align=True)
            row.prop_enum(self, 'grid', 'NEAREST_FRAME', text=iface('Whole Frames'), translate=False)
            row.prop_enum(self, 'grid', 'NEAREST_SECOND', text=iface('Whole Seconds'), translate=False)
            step = grids[self.grid][0]
            self.layout.label(text=iface('Frame spacing from frame 0') + f'  {step:.9g}', translate=False)
            self.layout.label(text=iface('Blender recalculates handles on visible editable curves.'),
                              translate=False)
            issue = _issue(self._signature, self.grid)
            if issue:
                self.layout.label(text=iface(issue), icon='ERROR', translate=False)
        self.layout.label(text=obj, icon='OBJECT_DATA', translate=False)
        self.layout.label(text=action, icon='ACTION', translate=False)
        for path, index, _pointer, _size, points in rows:
            if self.command == edit_keys.SNAP_OPTIONS:
                times = ', '.join(f'{p[1][0]:.9g} → {edit_keys.grid_frame(p[1][0], step):.9g}' for p in points[:3])
                if len(points) > 3:
                    times += ', …'
            elif self.command == edit_keys.SNAP:
                times = ', '.join(f'{p[1][0]:g} → {edit_keys.nearest_frame(p[1][0])}' for p in points[:5])
            else:
                times = ', '.join(str(p[1][0]) for p in points[:5])
            if self.command != edit_keys.SNAP_OPTIONS and len(points) > 5:
                times += ', …'
            self.layout.label(text=f'{path}[{index}]  × {len(points)}  ({times})', translate=False)
        if self.command == edit_keys.CUT:
            self.layout.label(text='Undo restores keys but not the previous keyframe clipboard.')

    def execute(self, context):
        expected = getattr(self, '_signature', None)
        if not expected:
            return {'CANCELLED'}
        self._signature = None
        source = menubar_runtime._from_token(context, self._source, True)
        if source:
            with menubar_runtime._override(source):
                target, _reason = edit_keys.targets(bpy.context, self.command)
                if target and target[0] == expected:
                    with bpy.context.temp_override(area=target[1], region=target[2]):
                        if self.command in edit_keys.SCALING:
                            return scale_keys.apply(self, bpy.context, expected)
                        if self.command == edit_keys.SNAP_OPTIONS:
                            issue = _issue(expected, self.grid)
                            if issue:
                                self.report({'WARNING'}, iface(issue))
                                return {'CANCELLED'}
                            return bpy.ops.graph.snap('EXEC_DEFAULT', False, type=self.grid)
                        if self.command == edit_keys.SNAP:
                            return bpy.ops.graph.snap('EXEC_DEFAULT', False, type='NEAREST_FRAME')
                        if self.command == edit_keys.PASTE_OPTIONS:
                            graph = bpy.context.space_data
                            if not graph.axismeld_paste_available(start_frame=self.start_frame):
                                self.report({'WARNING'}, iface('Choose an empty interval within the frame range'))
                                return {'CANCELLED'}
                            return bpy.ops.graph.axismeld_paste_keys(
                                'EXEC_DEFAULT', False, revision=expected[-7], start_frame=self.start_frame)
                        if self.command == edit_keys.PASTE:
                            return bpy.ops.graph.axismeld_paste_keys('EXEC_DEFAULT', False,
                                                                     revision=expected[-7])
                        if self.command not in {edit_keys.CUT, edit_keys.DELETE}:
                            return {'CANCELLED'}
                        if self.command == edit_keys.CUT:
                            if 'FINISHED' not in bpy.ops.graph.copy('EXEC_DEFAULT', False):
                                return {'CANCELLED'}
                        return bpy.ops.graph.delete('EXEC_DEFAULT', False, confirm=False)
        self.report({'WARNING'}, iface('Source or selection changed. Reopen the command.'))
        return {'CANCELLED'}


classes = (ANIM_OT_axismeld_edit_keys,)
