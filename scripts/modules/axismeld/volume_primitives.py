# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create one closed mesh with a private, volume-only material."""
from math import isfinite

import bmesh
import bpy
from bpy.props import EnumProperty
from mathutils import Matrix

from .translations import iface
from .volume_entries import SHAPES, SPECS


def _allowed(context):
    view = context.space_data
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            context.engine not in {'BLENDER_EEVEE', 'CYCLES'} or context.screen.is_animation_playing or
            view.local_view or view.use_local_collections or
            not view.show_object_viewport_mesh or not view.show_object_select_mesh):
        return False
    layer = context.view_layer.active_layer_collection
    collection = context.collection
    edit = context.preferences.edit
    return bool(edit.use_global_undo and edit.undo_steps and layer and collection and
                layer.collection == collection and layer.visible_get() and
                not collection.hide_render and not collection.hide_select and
                not layer.holdout and not layer.indirect_only and
                all(item.is_editable and not item.library and not item.override_library
                    for item in (context.scene, collection)) and
                all(map(isfinite, context.scene.cursor.location)))


def _render_path(layer, target):
    if layer.exclude or layer.holdout or layer.indirect_only or layer.collection.hide_render:
        return False
    return layer == target or any(_render_path(child, target) for child in layer.children)


def _boundary(mesh, shape):
    bm = bmesh.new()
    try:
        matrix = Matrix.Identity(4)
        if shape == 'SPHERE':
            bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=1, matrix=matrix)
        elif shape == 'CUBE':
            bmesh.ops.create_cube(bm, size=2, matrix=matrix)
        elif shape == 'CONE':
            bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=48,
                                  radius1=1, radius2=0, depth=2, matrix=matrix)
        if not bm.faces or not all(edge.is_contiguous for edge in bm.edges):
            raise ValueError
        bm.to_mesh(mesh)
        mesh.update()
    finally:
        bm.free()


def _fog(material):
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new('ShaderNodeOutputMaterial')
    scatter = tree.nodes.new('ShaderNodeVolumeScatter')
    scatter.location = (-300, 0)
    scatter.inputs['Density'].default_value = 0.5
    tree.links.new(scatter.outputs['Volume'], output.inputs['Volume'])
    output.is_active_output = True


class AXISMELD_OT_volume_primitive(bpy.types.Operator):
    bl_idname = 'axismeld.volume_primitive'
    bl_label = 'Create Volume Primitive'
    bl_options = {'INTERNAL', 'UNDO'}

    shape: EnumProperty(items=tuple((name.upper(), name, '') for name in SHAPES),
                        options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _allowed(context)

    def execute(self, context):
        if not _allowed(context):
            return {'CANCELLED'}
        scene, layer, collection = context.scene, context.view_layer, context.collection
        if (not _render_path(layer.layer_collection, layer.active_layer_collection) or
                (collection != scene.collection and any(
                    other != scene and collection in tuple(other.collection.children_recursive)
                    for other in bpy.data.scenes))):
            self.report({'WARNING'}, iface('Choose a renderable collection used only by this scene'))
            return {'CANCELLED'}
        previous, active = tuple(context.selected_objects), layer.objects.active
        name = 'Volume ' + self.shape.title()
        mesh = material = obj = None
        try:
            mesh = bpy.data.meshes.new(name)
            _boundary(mesh, self.shape)
            material = bpy.data.materials.new(name + ' Fog')
            _fog(material)
            mesh.materials.append(material)
            obj = bpy.data.objects.new(name, mesh)
            obj.location = scene.cursor.location
            collection.objects.link(obj)
            if not obj.visible_get(view_layer=layer, viewport=context.space_data):
                raise ValueError
            obj.select_set(True, view_layer=layer)
            if not obj.select_get(view_layer=layer):
                raise ValueError
            for item in previous:
                item.select_set(False, view_layer=layer)
            layer.objects.active = obj
        except Exception:
            if obj is not None:
                bpy.data.objects.remove(obj, do_unlink=True)
            if mesh is not None and not mesh.users:
                bpy.data.meshes.remove(mesh)
            if material is not None and not material.users:
                bpy.data.materials.remove(material)
            for item in previous:
                item.select_set(True, view_layer=layer)
            layer.objects.active = active
            self.report({'WARNING'}, iface('Could not create the volume mesh and material'))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {spec.id: _allowed for spec in SPECS}
classes = (AXISMELD_OT_volume_primitive,)
