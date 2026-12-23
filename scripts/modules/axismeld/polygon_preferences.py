# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Apply a set of guide changes without replacing other viewport options."""
import bpy
from bpy.props import EnumProperty

from . import polygon_display as guides
from .polygon_display_keys import LIMIT
from .translations import iface


_FIELDS = (
    ('vertex_dots', 'Vertices'),
    ('border_edges', 'Border Edges'),
    ('hard_edges', 'Hard Edges'),
    ('soft_hard_edges', 'Soft/Hard Edges'),
    ('face_centers', 'Face Centers'),
    ('face_triangles', 'Face Triangles'),
    ('vertex_normals', 'Vertex Normals'),
    ('face_normals', 'Face Normals'),
)


def _option():
    return EnumProperty(items=(('KEEP', 'Keep', ''), ('ON', 'On', ''), ('OFF', 'Off', '')),
                        default='KEEP', options={'SKIP_SAVE'})


def available(context, command):
    return bool(context.mode == 'OBJECT' and guides.in_maya(context) and
                (command == LIMIT or (guides.can_draw(context) and guides._targets(context) is not None)))


def _target(context):
    if not available(context, ''):
        return None
    key = guides._key(context)
    view = guides._views.get(key)
    return key, guides._targets(context), view.revision if view else 0


def _apply(context, targets, preset):
    view = guides._views.get(guides._key(context)) or guides._View()
    for flag, value in preset:
        view.change(flag, targets, value)
    view.preset = preset
    guides.commit(context, view)
    return {'FINISHED'}


class VIEW3D_OT_axismeld_polygon_display_preferences(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_polygon_display_preferences'
    bl_label = 'Custom Polygon Display'
    bl_options = {'INTERNAL'}

    action: EnumProperty(items=(('LIMIT', 'Limit to Selected', ''), ('APPLY', 'Apply', ''),
                                ('OPTIONS', 'Options', '')), options={'HIDDEN', 'SKIP_SAVE'})
    vertex_dots: _option()
    border_edges: _option()
    hard_edges: _option()
    soft_hard_edges: _option()
    face_centers: _option()
    face_triangles: _option()
    vertex_normals: _option()
    face_normals: _option()

    @classmethod
    def poll(cls, context):
        return available(context, LIMIT)

    def invoke(self, context, event):
        if self.action == 'LIMIT':
            return self.execute(context)
        from . import menubar_runtime
        self._source = _target(context)
        if self._source is None:
            return {'CANCELLED'}
        view = guides._views.get(self._source[0])
        if view and view.preset:
            if self.action == 'APPLY':
                return _apply(context, self._source[1], view.preset)
            for flag, value in view.preset:
                setattr(self, flag, 'ON' if value else 'OFF')
        self._token = menubar_runtime.source_token(context)
        return context.window_manager.invoke_props_dialog(
            self, width=356, title=iface('Custom Polygon Display'), translate=False)

    def draw(self, context):
        layout = self.layout
        targets = self._source[1]
        label = (iface('Selected Meshes') + ' (' + str(len(targets)) + ')' if targets
                 else iface('All Meshes in This View'))
        layout.label(text=label, translate=False, icon='RESTRICT_SELECT_OFF' if targets else 'VIEW3D')
        layout.separator()
        for flag, label in _FIELDS:
            split = layout.split(factor=0.40, align=True)
            split.label(text=iface(label), translate=False)
            split.row(align=True).prop(self, flag, text='', expand=True)

    def execute(self, context):
        if self.action == 'LIMIT':
            if not available(context, LIMIT):
                return {'CANCELLED'}
            view = guides._views.get(guides._key(context)) or guides._View()
            view.limit = not view.limit
            view.revision += 1
            guides.commit(context, view)
            return {'FINISHED'}
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source or not getattr(self, '_source', None):
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            if self._source != _target(bpy.context):
                self.report({'WARNING'}, iface('Reopen Polygon Display for the current selection and view.'))
                return {'CANCELLED'}
            preset = tuple((flag, getattr(self, flag) == 'ON') for flag, _ in _FIELDS
                           if getattr(self, flag) != 'KEEP')
            if not preset:
                self.report({'INFO'}, iface('Choose On or Off for at least one guide.'))
                return {'CANCELLED'}
            targets = self._source[1]
            self._source = None
            return _apply(bpy.context, targets, preset)
