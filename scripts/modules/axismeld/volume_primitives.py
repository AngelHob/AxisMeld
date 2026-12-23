# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create one closed mesh with a private, volume-only material."""
from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty
from mathutils import Matrix

from . import menubar_runtime
from .custom_axis import text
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


def _boundary(mesh, shape, size):
    bm = bmesh.new()
    try:
        matrix = Matrix.Scale(size * 0.5, 4)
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


class OBJECT_OT_axismeld_volume_primitive(bpy.types.Operator):
    bl_idname = 'object.axismeld_volume_primitive'
    bl_label = 'Create Volume Primitive'
    bl_options = {'INTERNAL', 'UNDO'}

    shape: EnumProperty(items=tuple((name.upper(), name, '') for name in SHAPES),
                        options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _allowed(context)

    def execute(self, context):
        return _create(self, context, self.shape)


def _create(op, context, shape, *, luminous=False):
    if not _allowed(context):
        return {'CANCELLED'}
    scene, layer, collection = context.scene, context.view_layer, context.collection
    if (not _render_path(layer.layer_collection, layer.active_layer_collection) or
            (collection != scene.collection and any(
                other != scene and collection in tuple(other.collection.children_recursive)
                for other in bpy.data.scenes))):
        op.report({'WARNING'}, iface('Choose a renderable collection used only by this scene'))
        return {'CANCELLED'}
    previous, active = tuple(context.selected_objects), layer.objects.active
    name = ('Volume Light ' if luminous else 'Volume ') + shape.title()
    mesh = material = obj = None
    try:
        mesh = bpy.data.meshes.new(name)
        _boundary(mesh, shape, op.size if luminous else 2.0)
        material = bpy.data.materials.new(name + (' Emission' if luminous else ' Fog'))
        if luminous:
            _emission(material, op)
        else:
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
        op.report({'WARNING'}, iface('Could not create the volume mesh and material'))
        return {'CANCELLED'}
    return {'FINISHED'}


def _emission(material, op):
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new('ShaderNodeOutputMaterial')
    node = tree.nodes.new('ShaderNodeVolumePrincipled')
    node.location = (-360, 0)
    node.inputs['Density Attribute'].default_value = ''
    node.inputs['Density'].default_value = op.density
    node.inputs['Emission Color'].default_value = (*op.color, 1)
    node.inputs['Emission Strength'].default_value = op.strength
    tree.links.new(node.outputs['Volume'], output.inputs['Volume'])
    output.is_active_output = True


def _stamp(context):
    if not _allowed(context) or context.window_manager.is_interface_locked or bpy.app.is_job_running('RENDER'):
        return None
    layer = context.view_layer
    return (context.scene.session_uid, context.engine, layer.as_pointer(), context.collection.session_uid,
            layer.active_layer_collection.as_pointer(), tuple(context.scene.cursor.location),
            getattr(layer.objects.active, 'session_uid', None),
            frozenset(obj.session_uid for obj in context.selected_objects))


class OBJECT_OT_axismeld_volume_light(bpy.types.Operator):
    bl_idname = 'object.axismeld_volume_light'
    bl_label = 'Volume Light (Emissive Volume)'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    shape: EnumProperty(items=tuple((name.upper(), name, '') for name in SHAPES), default='SPHERE',
                        options={'SKIP_SAVE'})
    size: FloatProperty(subtype='DISTANCE', min=1e-5, default=2, options={'SKIP_SAVE'})
    color: FloatVectorProperty(subtype='COLOR', size=3, min=0, max=1, default=(1, 1, 1),
                               options={'SKIP_SAVE'})
    strength: FloatProperty(min=0, max=1000, soft_max=10, default=1, options={'SKIP_SAVE'})
    density: FloatProperty(min=0, max=1000, soft_max=1, default=0, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _allowed(context) and not bpy.app.is_job_running('RENDER') and not context.window_manager.is_interface_locked

    def invoke(self, context, _event):
        if not self.show_options:
            return _create(self, context, self.shape, luminous=True)
        self._source = menubar_runtime.source_token(context)
        self._stamp = _stamp(context)
        if not self._source or not self._stamp:
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=405, title=text(context, 'Volume Light (Emissive Volume)', '体积光（发光体积）'),
            translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=text(context, 'Solid view shows the boundary mesh. Render to see emission.',
                               '实体视图显示边界网格，渲染时可见体积发光。'), translate=False)
        for prop, en, zh in (('shape', 'Shape', '形状'), ('size', 'Size', '尺寸'), ('color', 'Color', '颜色'),
                             ('strength', 'Emission Strength', '发光强度'), ('density', 'Density', '密度')):
            layout.prop(self, prop, text=text(context, en, zh), translate=False)

    def execute(self, context):
        if not all(map(isfinite, (*self.color, self.size, self.strength, self.density))):
            return {'CANCELLED'}
        if not self.show_options:
            return _create(self, context, self.shape, luminous=True)
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not owner:
            return {'CANCELLED'}
        with menubar_runtime._override(owner):
            if not getattr(self, '_stamp', ()) or self._stamp != _stamp(bpy.context):
                self.report({'WARNING'}, text(context, 'Target changed. Reopen Volume Light.',
                                              '目标已变化，请重新打开体积光。'))
                return {'CANCELLED'}
            return _create(self, bpy.context, self.shape, luminous=True)


COMMAND_POLLS = {spec.id: _allowed for spec in SPECS}
COMMAND_POLLS.update(dict.fromkeys(('object.create_volume_light', 'object.create_volume_light.options'), _allowed))
classes = (OBJECT_OT_axismeld_volume_primitive, OBJECT_OT_axismeld_volume_light)
