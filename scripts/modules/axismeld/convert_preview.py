# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Convert a native surface or one subdivision preview without applying the source stack."""

from array import array
from hashlib import blake2s
from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty
from mathutils import Vector

from . import menubar_runtime, set_management, smooth_display
from .translations import iface


def _surface_size(spline, u, v):
    return (spline.point_count_u * u) * (spline.point_count_v * v)


def _target(context, surface):
    view = context.space_data
    obj = context.active_object
    collection = context.collection
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view or view.use_local_collections or not collection or
            not view.show_object_viewport_mesh or not view.show_object_select_mesh or
            not obj or tuple(context.selected_objects) != (obj,) or obj.mode != 'OBJECT' or
            obj.type != ('SURFACE' if surface else 'MESH') or not obj.data or
            obj.hide_select or obj.constraints or obj.parent or obj.is_instancer or
            obj.animation_data or obj.data.animation_data or obj.data.shape_keys or obj.rigid_body or
            not all(set_management.writable(id_) for id_ in (context.scene, collection, obj, obj.data)) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing):
        return None
    if surface:
        data = obj.data
        if (obj.modifiers or data.bevel_object or data.taper_object or data.bevel_depth or data.extrude or
                len(data.splines) != 1):
            return None
        spline = data.splines[0]
        if (spline.type != 'NURBS' or spline.hide or spline.point_count_u < 2 or spline.point_count_v < 2 or
                not 2 <= spline.order_u <= spline.point_count_u or not 2 <= spline.order_v <= spline.point_count_v or
                _surface_size(spline, spline.resolution_u, spline.resolution_v) > 1_000_000):
            return None
        return obj
    if len(obj.modifiers) != 1:
        return None
    mod = obj.modifiers[0]
    render = context.scene.render
    if (mod.type != 'SUBSURF' or not mod.show_viewport or not 1 <= mod.levels <= 3 or
            mod.use_adaptive_subdivision or (render.use_simplify and render.simplify_subdivision < mod.levels) or
            not smooth_display._fits(obj.data, mod.levels) or obj.vertex_groups):
        return None
    return obj


def _mesh_stamp(obj):
    mesh = obj.data
    digest = blake2s()
    for seq, field, dimension, dtype in (
            (mesh.vertices, 'co', 3, 'f'), (mesh.edges, 'vertices', 2, 'i'),
            (mesh.polygons, 'loop_start', 1, 'i'), (mesh.loops, 'vertex_index', 1, 'i'),
            (mesh.polygons, 'material_index', 1, 'i')):
        values = array(dtype, [0]) * (dimension * len(seq))
        seq.foreach_get(field, values)
        digest.update(values)
    for key in ('crease_vert', 'crease_edge'):
        attr = mesh.attributes.get(key)
        if attr and attr.data_type == 'FLOAT':
            values = array('f', [0]) * len(attr.data)
            attr.data.foreach_get('value', values)
            digest.update(key.encode())
            digest.update(values)
    mod = obj.modifiers[0]
    return smooth_display._signature(obj, mod), mod.uv_smooth, digest.digest()


def _stamp(context, obj):
    if obj is None or tuple(obj.users_scene) != (context.scene,):
        raise ValueError(iface('Select one supported static mesh or NURBS surface'))
    matrix = tuple(tuple(row) for row in obj.matrix_world)
    if (not all(isfinite(v) for row in matrix for v in row) or
            abs(obj.matrix_world.to_3x3().determinant()) < 1e-12 or
            any(slot.link != 'DATA' for slot in obj.material_slots)):
        raise ValueError(iface('Use a non-degenerate transform and data-linked materials'))
    if obj.type == 'SURFACE':
        s = obj.data.splines[0]
        source = (s.point_count_u, s.point_count_v, s.resolution_u, s.resolution_v,
                  s.order_u, s.order_v, s.use_cyclic_u, s.use_cyclic_v, s.use_endpoint_u, s.use_endpoint_v,
                  s.use_bezier_u, s.use_bezier_v, s.use_smooth, s.material_index,
                  tuple(tuple(p.co) for p in s.points))
    else:
        source = _mesh_stamp(obj)
    return (context.workspace.session_uid, context.scene.session_uid, context.scene.frame_current_final,
            context.view_layer.as_pointer(), context.collection.session_uid, obj.session_uid,
            obj.data.session_uid, obj.name, matrix, source,
            tuple(mat.session_uid if mat else 0 for mat in obj.data.materials))


def _evaluated_copy(context, obj, operator):
    # Only the duplicate is evaluated at a different resolution. The original
    # must not flash a different cage or dirty its animation and undo state.
    temp = data = None
    surface = obj.type == 'SURFACE'
    try:
        source = obj
        if operator.show_options and operator.custom:
            if surface:
                if _surface_size(obj.data.splines[0], operator.steps_u, operator.steps_v) > 1_000_000:
                    raise ValueError(iface('Lower the output resolution'))
                data = obj.data.copy()
                data.resolution_u = operator.steps_u
                data.resolution_v = operator.steps_v
                data.splines[0].resolution_u = operator.steps_u
                data.splines[0].resolution_v = operator.steps_v
                temp = bpy.data.objects.new('Surface Evaluation', data)
            else:
                render = context.scene.render
                if (not smooth_display._fits(obj.data, operator.level) or
                        (render.use_simplify and render.simplify_subdivision < operator.level)):
                    raise ValueError(iface('Lower the level or check scene Simplify settings'))
                temp = obj.copy()
                temp.modifiers[0].levels = operator.level
            temp.hide_render = True
            context.collection.objects.link(temp)
            context.view_layer.update()
            temp.select_set(False, view_layer=context.view_layer)
            source = temp
        graph = context.evaluated_depsgraph_get()
        evaluated = source.evaluated_get(graph)
        result = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=graph)
        return result
    finally:
        if temp is not None:
            bpy.data.objects.remove(temp, do_unlink=True)
        if data is not None and data.users == 0:
            bpy.data.curves.remove(data)


def _finish_mesh(mesh, source, triangles, shading):
    if not mesh or not mesh.polygons or len(mesh.polygons) > 1_000_000 or len(mesh.vertices) > 1_500_000:
        raise ValueError(iface('The evaluated mesh is empty or too dense'))
    if source.type == 'MESH' and len(mesh.polygons) <= len(source.data.polygons):
        raise ValueError(iface('No visible subdivision was evaluated'))
    # Component membership relates to the source cage only.
    for name in [a.name for a in mesh.attributes if a.name.startswith('.axm_')]:
        mesh.attributes.remove(mesh.attributes[name])
    if triangles:
        if len(mesh.loops) - 2 * len(mesh.polygons) > 1_000_000:
            raise ValueError(iface('Lower the output resolution'))
        bm = bmesh.new()
        try:
            bm.from_mesh(mesh)
            bmesh.ops.triangulate(bm, faces=list(bm.faces))
            bm.to_mesh(mesh)
        finally:
            bm.free()
    if shading != 'KEEP':
        mesh.polygons.foreach_set('use_smooth', [shading == 'SMOOTH'] * len(mesh.polygons))
    mesh.update()
    if mesh.validate():
        raise ValueError(iface('Unable to preserve the evaluated mesh'))


def _publish(context, obj, operator, stamp):
    layer = context.view_layer
    mesh = copy = None
    committed = False
    try:
        mesh = _evaluated_copy(context, obj, operator)
        _finish_mesh(mesh, obj, operator.triangles, operator.shading)
        matrix = obj.matrix_world.copy()
        mesh.name = obj.name + ' Polygons'
        copy = bpy.data.objects.new(mesh.name, mesh)
        copy.hide_render = True
        copy.matrix_world = matrix
        context.collection.objects.link(copy)
        layer.update()
        if operator.placement == 'RIGHT':
            before = [matrix @ Vector(p) for p in obj.bound_box]
            after = [matrix @ Vector(p) for p in copy.bound_box]
            gap = max(1e-5, max(max(v) - min(v) for v in zip(*before)) * .1)
            delta = max(p.x for p in before) - min(p.x for p in after) + gap
            if not isfinite(delta):
                raise ValueError(iface('Invalid object bounds'))
            matrix.translation.x += delta
            copy.matrix_world = matrix
            layer.update()
        if (tuple(copy.users_scene) != (context.scene,) or
                not copy.visible_get(view_layer=layer, viewport=context.space_data) or
                copy not in context.selectable_objects or
                any(abs(a - b) > max(1., abs(b)) * 1e-5
                    for u, v in zip(copy.matrix_world, matrix) for a, b in zip(u, v)) or
                _stamp(context, _target(context, obj.type == 'SURFACE')) != stamp):
            raise ValueError(iface('The source or output collection changed'))
        copy.select_set(True, view_layer=layer)
        obj.select_set(False, view_layer=layer)
        layer.objects.active = copy
        if layer.objects.active != copy or not copy.select_get(view_layer=layer):
            raise ValueError(iface('Cannot select the converted object'))
        committed = True
        return len(mesh.polygons)
    finally:
        if not committed:
            if copy is not None:
                bpy.data.objects.remove(copy, do_unlink=True)
            if mesh is not None and mesh.users == 0:
                bpy.data.meshes.remove(mesh)
            if layer.objects.get(obj.name) == obj:
                obj.select_set(True, view_layer=layer)
                layer.objects.active = obj


class OBJECT_OT_axismeld_convert_preview(bpy.types.Operator):
    bl_idname = 'object.axismeld_convert_preview'
    bl_label = 'Convert to Polygon Copy'
    bl_options = {'UNDO', 'INTERNAL'}

    action: EnumProperty(items=(('SURFACE', 'NURBS to Polygons', ''),
                                ('PREVIEW', 'Smooth Mesh Preview to Polygons', ''),
                                ('SUBDIV', 'Subdiv to Polygons', '')), options={'SKIP_SAVE', 'HIDDEN'})
    show_options: BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})
    custom: BoolProperty(name='Override Resolution', options={'SKIP_SAVE'})
    steps_u: IntProperty(name='Resolution U', min=1, max=64, default=4, options={'SKIP_SAVE'})
    steps_v: IntProperty(name='Resolution V', min=1, max=64, default=4, options={'SKIP_SAVE'})
    level: IntProperty(name='Subdivision Level', min=1, max=3, default=1, options={'SKIP_SAVE'})
    triangles: BoolProperty(name='Triangulate Output', options={'SKIP_SAVE'})
    shading: EnumProperty(name='Face Shading', items=(('KEEP', 'As Evaluated', ''), ('SMOOTH', 'Smooth', ''),
                                                     ('FLAT', 'Flat', '')), options={'SKIP_SAVE'})
    placement: EnumProperty(name='Copy Position', items=(('RIGHT', 'To the Right (+X)', ''),
                                                        ('SOURCE', 'At Source', '')), options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(context.mode == 'OBJECT' and context.active_object and
                    _target(context, context.active_object.type == 'SURFACE'))

    def invoke(self, context, _event):
        self._token = menubar_runtime.source_token(context)
        obj = _target(context, self.action == 'SURFACE')
        if not obj or not self._token:
            return {'CANCELLED'}
        try:
            self._stamp = _stamp(context, obj)
        except (AttributeError, ValueError, RuntimeError, ReferenceError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        if self.action == 'SURFACE':
            spline = obj.data.splines[0]
            self.steps_u = min(64, spline.resolution_u)
            self.steps_v = min(64, spline.resolution_v)
            self._resolution = f'{spline.resolution_u} × {spline.resolution_v}'
        else:
            self.level = obj.modifiers[0].levels
            self._resolution = str(self.level)
        self._title = {'SURFACE': 'NURBS to Polygons', 'PREVIEW': 'Smooth Mesh Preview to Polygons',
                       'SUBDIV': 'Subdiv to Polygons'}[self.action]
        return context.window_manager.invoke_props_dialog(
            self, width=438, title=iface(self._title), confirm_text=iface('Create Copy'), translate=False)

    def draw(self, context):
        layout = self.layout
        row = layout.row()
        row.label(text=self._stamp[7], icon='OBJECT_DATA', translate=False)
        row.label(text=iface('Viewport Resolution') + '  ' + self._resolution, translate=False)
        if self.show_options:
            layout.prop(self, 'custom')
            if self.custom:
                if self.action == 'SURFACE':
                    row = layout.row(align=True)
                    row.prop(self, 'steps_u')
                    row.prop(self, 'steps_v')
                else:
                    layout.prop(self, 'level')
            layout.prop(self, 'triangles')
            layout.prop(self, 'shading')
        layout.prop(self, 'placement', expand=True)
        layout.label(text='Keep the original. The new mesh is excluded from renders.', icon='INFO')
        if self.placement == 'SOURCE':
            layout.label(text='The copy can overlap its source.', icon='ERROR')

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not owner:
            return {'CANCELLED'}
        self._token = ''
        try:
            with menubar_runtime._override(owner):
                ctx = bpy.context
                ctx.view_layer.update()
                obj = _target(ctx, self.action == 'SURFACE')
                if _stamp(ctx, obj) != self._stamp:
                    raise ValueError(iface('The source or output collection changed'))
                count = _publish(ctx, obj, self, self._stamp)
        except (ValueError, TypeError, RuntimeError, ReferenceError, AttributeError, OverflowError, MemoryError) as exc:
            self.report({'WARNING'}, str(exc) or iface('Lower the output resolution'))
            return {'CANCELLED'}
        self.report({'INFO'}, iface('Polygons in copy') + '  ' + str(count))
        return {'FINISHED'}


def _can_subdivide(context):
    return _target(context, False) is not None


COMMAND_POLLS = {
    'object.convert_mesh.options': lambda context: _target(context, True) is not None,
    'object.smooth_preview_mesh': _can_subdivide,
    'object.subdiv_to_polygons': _can_subdivide,
    'object.subdiv_to_polygons.options': _can_subdivide,
}
classes = (OBJECT_OT_axismeld_convert_preview,)
