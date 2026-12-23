# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Snapshot an existing viewport liquid surface, never the input domain."""

from math import isfinite

import bpy
from bpy.props import BoolProperty
from mathutils import Matrix, Vector

from . import menubar_runtime, set_management
from .cleanup_selection import _text
from .convert_type_displace import _ERRORS, _geometry


_PARTICLES = {'FLIP', 'SPRAY', 'BUBBLE', 'FOAM', 'TRACER', 'SPRAYFOAM',
              'SPRAYBUBBLE', 'FOAMBUBBLE', 'SPRAYFOAMBUBBLE'}


def _domain(obj, frame):
    result = None
    for mod in obj.modifiers:
        if mod.type == 'PARTICLE_SYSTEM':
            # Liquid domains can own a companion particle system. It does not
            # generate faces and is never copied to the output.
            if mod.particle_system.settings.type not in _PARTICLES:
                return None
            continue
        if (result is not None or mod.type != 'FLUID' or mod.fluid_type != 'DOMAIN' or
                not mod.show_viewport):
            return None
        domain = mod.domain_settings
        if (not domain or domain.domain_type != 'LIQUID' or not domain.use_mesh or
                domain.cache_type not in {'ALL', 'MODULAR'} or domain.is_cache_baking_any or
                not domain.has_cache_baked_data or not domain.has_cache_baked_mesh or
                domain.cache_frame_offset or not domain.cache_frame_start <= frame <= domain.cache_frame_end or
                frame > domain.cache_frame_pause_data or
                (domain.cache_type == 'MODULAR' and frame > domain.cache_frame_pause_mesh)):
            return None
        result = (mod.persistent_uid, mod.name, domain.cache_type, domain.cache_directory,
                  domain.cache_frame_start, domain.cache_frame_end, domain.cache_frame_pause_data,
                  domain.cache_frame_pause_mesh, domain.mesh_scale)
    return result


def _result(context):
    obj, scene, view = context.active_object, context.scene, context.space_data
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or not obj.data or
            view.local_view or view.use_local_collections or not view.show_object_viewport_mesh or
            not view.show_object_select_mesh or context.screen.is_animation_playing or
            context.window_manager.is_interface_locked or not context.preferences.edit.use_global_undo or
            not context.preferences.edit.undo_steps or scene.frame_subframe or
            scene.frame_current_final != scene.frame_current or obj.display_type == 'BOUNDS' or
            obj.hide_select or obj.data.shape_keys or obj.data.is_editmode or
            not len(obj.data.polygons) or len(obj.data.loops) <= 3 * len(obj.data.polygons) or
            any(slot.link != 'DATA' for slot in obj.material_slots) or
            not all(set_management.writable(owner) for owner in (scene, obj, obj.data)) or
            tuple(context.selected_objects) != (obj,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return None
    frame = scene.frame_current
    settings = _domain(obj, frame)
    if not settings:
        return None

    # The existing graph only. Never request evaluation or advance the frame.
    graph = context.view_layer.depsgraph
    if not graph or graph.mode != 'VIEWPORT':
        return None
    evaluated = obj.evaluated_get(graph)
    if (not evaluated or not evaluated.is_evaluated or evaluated.original != obj or
            graph.scene_eval.frame_current_final != frame or _domain(evaluated, frame) != settings):
        return None
    mesh = evaluated.data
    # An unchanged input mesh contains at least one non-triangle. A successful
    # create_liquid_geometry() emits triangles only, even for a single droplet.
    if (not mesh or not 0 < len(mesh.polygons) <= 2_000_000 or
            not 0 < len(mesh.vertices) <= 1_500_000 or len(mesh.edges) > 6_000_000 or
            len(mesh.loops) != 3 * len(mesh.polygons)):
        return None
    return obj, evaluated, settings


def _available(context):
    try:
        return _result(context) is not None
    except _ERRORS:
        return False


def _capture(context):
    result = _result(context)
    if not result:
        raise ValueError
    obj, evaluated, settings = result
    mesh = evaluated.data
    matrix = evaluated.matrix_world.copy()
    if (not all(isfinite(v) for row in matrix for v in row) or
            not abs(matrix.to_3x3().determinant()) > 1e-12 or
            not matrix.to_3x3().is_orthogonal_axis_vectors):
        raise ValueError
    stamp = (context.workspace.session_uid, context.space_data.as_pointer(), context.scene.session_uid,
             context.scene.frame_current, obj.session_uid, obj.data.session_uid, obj.name, settings,
             tuple(tuple(row) for row in matrix), tuple(m.session_uid if m else 0 for m in obj.data.materials),
             len(mesh.vertices), len(mesh.polygons), _geometry(mesh))
    return evaluated, matrix, stamp


def _publish(context, evaluated, matrix, stamp, right):
    name = f'{evaluated.name} Liquid {context.scene.frame_current}'
    if right:
        corners = [matrix @ Vector(co) for co in evaluated.bound_box]
        width = max(p.x for p in corners) - min(p.x for p in corners)
        matrix.translation.x += width + max(width * 0.1, 1e-5)
        if not isfinite(matrix.translation.x):
            raise ValueError
    data = copy = None
    linked = False
    try:
        # preserve_all_data_layers=True would run mesh_create_eval_final again.
        data = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=False)
        if not data or _geometry(data) != stamp[-1]:
            raise ValueError
        data.name = name
        copy = bpy.data.objects.new(name, data)
        copy.hide_render = True
        copy.matrix_world = matrix
        local = Matrix.LocRotScale(copy.location, copy.rotation_euler, copy.scale)
        if any(not abs(a - b) <= 1e-5 * max(1, abs(b))
               for row, desired in zip(local, matrix) for a, b in zip(row, desired)):
            raise ValueError
        context.scene.collection.objects.link(copy)
        linked = True
    finally:
        if not linked:
            if copy is not None:
                bpy.data.objects.remove(copy, do_unlink=True)
            if data is not None and not data.users:
                bpy.data.meshes.remove(data)


class OBJECT_OT_axismeld_liquid_mesh(bpy.types.Operator):
    bl_idname = 'object.axismeld_liquid_mesh'
    bl_label = 'Liquid Surface to Mesh Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    right: BoolProperty(default=True, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _available(context)

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            evaluated, matrix, self._stamp = _capture(context)
            self._name = evaluated.name
            self._frame = context.scene.frame_current
            self._faces = len(evaluated.data.polygons)
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'No usable liquid surface at this frame.',
                                          '当前帧没有可用的液体表面。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=405, title=_text(context, self.bl_label, '液体表面转网格副本'),
            confirm_text=_text(context, 'Create Copy', '创建副本'), translate=False)

    def draw(self, context):
        ui = self.layout
        ui.label(text=self._name, icon='MOD_FLUIDSIM', translate=False)
        ui.label(text=_text(context, f'Frame {self._frame} · {self._faces:,} triangles',
                            f'第 {self._frame} 帧 · {self._faces:,} 个三角面'), translate=False)
        ui.label(text=_text(context, 'Static viewport copy in the scene root. Materials are shared.',
                            '视区静态副本放在场景根集合，共用材质。'), translate=False)
        ui.label(text=_text(context, 'Keep the source. The copy is excluded from renders.',
                            '保留原件，副本不参与渲染。'), icon='INFO', translate=False)
        ui.prop(self, 'right', text=_text(context, 'Offset to the Right (+X)', '向右偏移（世界 +X）'),
                translate=False)
        if not self.right:
            ui.label(text=_text(context, 'The copy may overlap the source.', '副本可能与原件重叠。'),
                     icon='ERROR', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                evaluated, matrix, current = _capture(ctx)
                if current != self._stamp:
                    raise ValueError
                _publish(ctx, evaluated, matrix, current, self.right)
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'Liquid source changed or could not be copied.',
                                          '液体来源有变化或无法复制。'))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {'object.fluid_to_polygons': _available}
classes = (OBJECT_OT_axismeld_liquid_mesh,)
