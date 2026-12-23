# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Parameter dialogs for the existing edit-mesh normal commands."""
from math import pi, radians

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from bpy.types import Operator

from .modeling_mesh import NORMAL_OPTIONS
from .translations import iface


_ACTIONS = {slug: (key, title) for key, (slug, _, title, _) in NORMAL_OPTIONS.items()}


def _selection(context, action):
    from . import modeling_adapter
    if not modeling_adapter.available(context, _ACTIONS[action][0])[0]:
        return None
    return selection_signature(context, action)


def selection_signature(context, action):
    # Only when opening/confirming. Compare iteration positions, never touch BM indices.
    meshes = []
    for obj in context.objects_in_mode_unique_data:
        if obj.type != 'MESH' or not obj.data.is_editmode:
            return None
        bm = bmesh.from_edit_mesh(obj.data)
        flags = tuple(bytes(elem.select | (elem.hide << 1) for elem in domain)
                      for domain in (bm.verts, bm.edges, bm.faces))
        meshes.append((obj.session_uid, obj.data.session_uid, flags))
    return (action, context.window.as_pointer(), context.area.as_pointer(), context.scene.session_uid,
            context.edit_object.session_uid, tuple(context.tool_settings.mesh_select_mode), sorted(meshes))


class MESH_OT_axismeld_normal_options(Operator):
    bl_idname = 'mesh.axismeld_normal_options'
    bl_label = 'Normal Options'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=[(key, title, '') for key, (_, title) in _ACTIONS.items()],
                         options={'HIDDEN', 'SKIP_SAVE'})
    average_type: EnumProperty(name='Type', items=(
        ('CUSTOM_NORMAL', 'Custom Normal', ''),
        ('FACE_AREA', 'Face Area', ''),
        ('CORNER_ANGLE', 'Corner Angle', ''),
    ), options={'SKIP_SAVE'})
    weight: IntProperty(name='Weight', min=1, max=100, default=50, options={'SKIP_SAVE'})
    threshold: FloatProperty(name='Threshold', min=0, max=10, default=0.01, options={'SKIP_SAVE'})
    only_clnors: BoolProperty(name='Custom Normals Only', options={'SKIP_SAVE'})
    keep_sharp: BoolProperty(name='Keep Sharp Edges', options={'SKIP_SAVE'})
    angle: FloatProperty(name='Angle', subtype='ANGLE', min=radians(0.01), max=pi,
                         default=radians(30), options={'SKIP_SAVE'})
    extend: BoolProperty(name='Keep Existing Sharp Edges', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH' and context.area and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        from . import menubar_runtime
        self._token = menubar_runtime.source_token(context)
        self._source = _selection(context, self.action)
        if not self._source:
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=330, title=iface(_ACTIONS[self.action][1]), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        if self.action == 'average':
            layout.prop(self, 'average_type')
            if self.average_type != 'CUSTOM_NORMAL':
                layout.prop(self, 'weight')
                layout.prop(self, 'threshold')
        elif self.action == 'reverse':
            layout.prop(self, 'only_clnors')
        elif self.action == 'set_to_face':
            layout.prop(self, 'keep_sharp')
        else:
            layout.prop(self, 'angle')
            layout.prop(self, 'extend')

    def execute(self, context):
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source or not getattr(self, '_source', None):
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            return self._apply(bpy.context)

    def _apply(self, context):
        if self._source != _selection(context, self.action):
            self.report({'WARNING'}, iface('Reopen normal options for the current selection.'))
            return {'CANCELLED'}
        self._source = None
        if self.action == 'average':
            return bpy.ops.mesh.average_normals('EXEC_DEFAULT', False, average_type=self.average_type,
                                                weight=self.weight, threshold=self.threshold)
        if self.action == 'reverse':
            return bpy.ops.mesh.flip_normals('EXEC_DEFAULT', False, only_clnors=self.only_clnors)
        if self.action == 'set_to_face':
            return bpy.ops.mesh.set_normals_from_faces('EXEC_DEFAULT', False, keep_sharp=self.keep_sharp)
        if self.action == 'soften_harden_edges':
            return bpy.ops.mesh.set_sharpness_by_angle('EXEC_DEFAULT', False, angle=self.angle,
                                                      extend=self.extend)
        return {'CANCELLED'}


class MESH_OT_axismeld_edge_shading(Operator):
    bl_idname = 'mesh.axismeld_edge_shading'
    bl_label = 'Edge Shading'
    bl_options = {'INTERNAL', 'UNDO'}

    soften: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        changed = False
        for obj in context.objects_in_mode_unique_data:
            if obj.type != 'MESH':
                continue
            mesh = obj.data
            bm = bmesh.from_edit_mesh(mesh)
            touched = False
            for edge in bm.edges:
                if edge.hide or not edge.select:
                    continue
                if self.soften:
                    for face in edge.link_faces:
                        if face.smooth or face.hide:
                            continue
                        # Flat shading already split every boundary normal. Preserve those
                        # splits explicitly except where the user asked for continuity.
                        for other in face.edges:
                            if other.hide or not other.select:
                                other.smooth = False
                        face.smooth = True
                edge.smooth = self.soften
                touched = True
            if touched:
                bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
                changed = True
        return {'FINISHED'} if changed else {'CANCELLED'}


classes = (MESH_OT_axismeld_normal_options, MESH_OT_axismeld_edge_shading)
