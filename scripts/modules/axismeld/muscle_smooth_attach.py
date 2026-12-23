# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Copy three-vertex attachments onto independent pre-subdivision cage faces."""

from math import isfinite

import bpy
from bpy.props import StringProperty
from mathutils import Vector

from . import context_view, menubar_runtime, set_management
from .context_history import _text


KEY = 'deform.smooth_surface_attach'
_REASON = 'Select 1–64 unoffset three-vertex Empties on one visible mesh with only Subdivision Surface'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, ValueError, TypeError, IndexError)


def _source(context):
    view = context.space_data
    scene = context.scene
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view or view.use_local_collections or view.axismeld_isolate_session or
            not view.show_object_viewport_empty or not view.show_object_viewport_mesh or
            not view.overlay.show_overlays or not view.overlay.show_extras or
            context.screen.is_animation_playing or context.window_manager.is_interface_locked or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps or
            not set_management.writable(scene)):
        raise ValueError
    selected = tuple(context.selected_objects)
    if not 1 <= len(selected) <= 64 or context.active_object not in selected:
        raise ValueError
    obj = selected[0].parent
    if (not obj or obj.type != 'MESH' or obj.display_type == 'BOUNDS' or
            not set_management.writable(obj.data) or obj.data.users != 1 or
            obj.data.shape_keys or obj.data.animation_data or
            any(m.type != 'SUBSURF' for m in obj.modifiers) or
            not any(m.show_viewport and m.levels > 0 for m in obj.modifiers) or
            (scene.render.use_simplify and not scene.render.simplify_subdivision)):
        raise ValueError
    for item in (obj, *selected):
        if (item.mode != 'OBJECT' or item.is_instancer or item.hide_select or
                not set_management.writable(item) or
                not item.visible_get(view_layer=context.view_layer, viewport=view) or
                context_view.camera_hidden(context, item)):
            raise ValueError
    for empty in selected:
        if (empty.type != 'EMPTY' or empty.data or empty.parent != obj or
                empty.parent_type != 'VERTEX_3' or empty.use_parent_final_indices or
                empty.constraints or empty.animation_data or not empty.matrix_basis.is_identity or
                not empty.matrix_parent_inverse.is_identity or not isfinite(empty.empty_display_size)):
            raise ValueError
    return obj, selected


def available(context, command=KEY):
    if command == KEY:
        try:
            _source(context)
            return True, ''
        except _ERRORS:
            pass
    return False, _REASON


def target(context, command=KEY):
    """Keep menu snapshots bounded by the selected anchors, not the mesh size."""
    if command != KEY:
        return None
    try:
        obj, selected = _source(context)
        mesh = obj.data
        matrix = tuple(tuple(row) for row in obj.matrix_world)
        determinant = obj.matrix_world.determinant()
        if (not isfinite(determinant) or not determinant or
                not all(isfinite(x) for row in matrix for x in row)):
            return None
        rows = []
        for empty in selected:
            indices = tuple(empty.parent_vertices)
            if len(set(indices)) != 3 or min(indices) < 0 or max(indices) >= len(mesh.vertices):
                return None
            a, b, c = (mesh.vertices[i].co for i in indices)
            u, v = b - a, c - a
            area = u.cross(v).length
            if not isfinite(area) or area <= 1.0e-6 * max(u.length_squared, v.length_squared):
                return None
            rows.append((empty.session_uid, empty.name, empty.empty_display_size, indices,
                         (tuple(a), tuple(b), tuple(c))))
        return (context.workspace.session_uid, context.scene.session_uid, context.view_layer.as_pointer(),
                context.space_data.as_pointer(), context.scene.frame_current, context.scene.frame_subframe,
                obj.session_uid, mesh.session_uid, obj.name, matrix, context.active_object.session_uid,
                (len(mesh.vertices), len(mesh.edges), len(mesh.polygons)),
                tuple((m.as_pointer(), m.name, m.show_viewport, m.levels) for m in obj.modifiers),
                tuple(sorted(rows)))
    except _ERRORS:
        return None


def _faces(mesh, rows):
    # Match cyclic corner order, without allocating a full reverse face map.
    wanted = {row[3] for row in rows}
    starts = {indices[0] for indices in wanted}
    matched = set()
    result = []
    hide_v = mesh.attributes.get('.hide_vert')
    hide_e = mesh.attributes.get('.hide_edge')
    hide_f = mesh.attributes.get('.hide_poly')
    for face in mesh.polygons:
        if face.loop_total not in (3, 4):
            continue
        indices = tuple(face.vertices)
        if starts.isdisjoint(indices):
            continue
        wrapped = indices + indices[:2]
        hits = [wrapped[i:i + 3] for i in range(len(indices)) if wrapped[i:i + 3] in wanted]
        if not hits:
            continue
        if (not matched.isdisjoint(hits) or len(set(indices)) != len(indices) or
                (hide_f and hide_f.data[face.index].value) or
                (hide_v and any(hide_v.data[i].value for i in indices)) or
                (hide_e and any(hide_e.data[mesh.loops[i].edge_index].value for i in face.loop_indices))):
            raise ValueError
        coords = tuple(tuple(mesh.vertices[i].co) for i in indices)
        if not all(isfinite(x) for co in coords for x in co):
            raise ValueError
        result.append((face.index, indices, coords))
        matched.update(hits)
    if matched != wanted:
        raise ValueError
    return tuple(result)


def _plan(context, command):
    stamp = target(context, command)
    if not stamp:
        raise ValueError
    return stamp, _faces(context.active_object.parent.data, stamp[-1])


def _create(context, parent, rows, faces, objects, meshes):
    points = {}
    for _, indices, coords in faces:
        points.update(zip(indices, coords))
    remap = {index: i for i, index in enumerate(points)}
    mesh = bpy.data.meshes.new('Base Cage · ' + parent.name)
    meshes.append(mesh)
    mesh.from_pydata(list(points.values()), [], [tuple(remap[i] for i in ids) for _, ids, _ in faces])
    mesh.update()
    cage = bpy.data.objects.new(mesh.name, mesh)
    objects.append(cage)
    cage.parent = parent
    cage.hide_select = cage.hide_render = cage.hide_viewport = True
    root = context.scene.collection
    root.objects.link(cage)
    for _, name, size, indices, _ in rows:
        copy = bpy.data.objects.new('Base · ' + name, None)
        objects.append(copy)
        copy.empty_display_type = 'ARROWS'
        copy.empty_display_size = size
        copy.parent = cage
        copy.parent_type = 'VERTEX_3'
        mapped = tuple(remap[i] for i in indices)
        copy.parent_vertices = mapped
        copy.use_parent_final_indices = False
        if copy.parent != cage or copy.parent_type != 'VERTEX_3' or tuple(copy.parent_vertices) != mapped:
            raise ValueError
        root.objects.link(copy)

    context.view_layer.update()
    graph = context.evaluated_depsgraph_get()
    world = parent.evaluated_get(graph).matrix_world
    for copy, row in zip(objects[1:], rows):
        a, b, c = map(Vector, row[-1])
        expected = world @ ((a + b + c) / 3.0)
        actual = copy.evaluated_get(graph).matrix_world.translation
        error = (actual - expected).length
        if not isfinite(error) or error > 1.0e-5 * max(1.0, expected.length):
            raise ValueError


class OBJECT_OT_axismeld_muscle_smooth_attach(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_smooth_attach'
    bl_label = 'Copy Attachments to a Pre-Subdivision Cage'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(default=KEY, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        try:
            if not self._origin:
                raise ValueError
            self._plan = _plan(context, self.command)
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'Each attachment needs one visible, nondegenerate base triangle or quad.',
                                           '每个挂点必须对应唯一可见且未退化的基础三角面或四边面。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=470, title=_text(context, self.bl_label, '以细分前基础笼建立挂点副本'),
            confirm_text=_text(context, 'Create Copies', '创建副本'), translate=False)

    def draw(self, context):
        stamp, faces = self._plan
        count = len(stamp[-1])
        self.layout.label(text=stamp[8], icon='MESH_DATA', translate=False)
        self.layout.label(text=_text(context, f'One hidden cage with {len(faces)} base faces and {count} new attachments.',
                                     f'新建隐藏基础笼，含 {len(faces)} 个基础面，另建 {count} 个挂点。'), translate=False)
        self.layout.label(text=_text(context, 'Keep all original attachments and their child links.',
                                     '保留原挂点及其子级关系。'), translate=False)
        self.layout.label(text=_text(context, 'Copies follow object transforms only. Rebuild after editing the base mesh.',
                                     '副本只跟随物体变换，编辑原笼后需重建。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not source:
            return {'CANCELLED'}
        objects, meshes = [], []
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                if _plan(ctx, self.command) != self._plan:
                    raise ValueError
                stamp, faces = self._plan
                _create(ctx, ctx.active_object.parent, stamp[-1], faces, objects, meshes)
        except Exception:
            incomplete = False
            for obj in reversed(objects):
                try:
                    bpy.data.objects.remove(obj, do_unlink=True)
                except Exception:
                    incomplete = True
            for mesh in meshes:
                try:
                    if mesh.users:
                        incomplete = True
                    else:
                        bpy.data.meshes.remove(mesh)
                except Exception:
                    incomplete = True
            if incomplete:
                self.report({'WARNING'}, _text(context, 'Cleanup incomplete. Undo to remove the new cage and attachments.',
                                               '清理不完整，请撤销以移除新建的基础笼和挂点。'))
                return {'FINISHED'}
            self.report({'WARNING'}, _text(context, 'Source changed or cage attachment failed.',
                                           '来源已变化或基础笼挂点创建失败。'))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, command=KEY):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_smooth_attach('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {KEY: OBJECT_OT_axismeld_muscle_smooth_attach.poll}
classes = (OBJECT_OT_axismeld_muscle_smooth_attach,)
