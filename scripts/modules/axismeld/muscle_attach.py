# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Attach new Empties to three face corners with native vertex parenting."""

from math import isfinite

import bmesh
import bpy

from . import context_view, menubar_runtime, set_management
from .context_history import _text


KEY = 'deform.surface_attach'
_LIMIT = 64
_DEFORM = frozenset({
    'ARMATURE', 'CAST', 'CORRECTIVE_SMOOTH', 'CURVE', 'DISPLACE', 'HOOK',
    'LAPLACIANDEFORM', 'LAPLACIANSMOOTH', 'LATTICE', 'MESH_DEFORM', 'SHRINKWRAP',
    'SIMPLE_DEFORM', 'SMOOTH', 'SURFACE_DEFORM', 'WARP', 'WAVE',
})
_REASON = 'Edit one visible local mesh outside isolation with global undo and visible Empties'
_SELECTION = 'Select 1–64 triangles or quads in Face mode, or two opposite edges of one quad'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, ValueError, TypeError, IndexError)


def _source(context):
    view, obj = context.space_data, context.edit_object
    if (getattr(view, 'type', '') != 'VIEW_3D' or context.mode != 'EDIT_MESH' or
            not obj or obj != context.active_object or obj != context.view_layer.objects.active or
            tuple(context.objects_in_mode) != (obj,) or obj.data.users != 1 or
            obj.is_instancer or obj.hide_select or obj.display_type == 'BOUNDS' or
            not all(set_management.writable(d) for d in (context.scene, obj, obj.data)) or
            view.local_view or view.use_local_collections or view.axismeld_isolate_session or
            not view.show_object_viewport_mesh or not view.show_object_viewport_empty or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            context_view.camera_hidden(context, obj) or context.screen.is_animation_playing or
            context.window_manager.is_interface_locked or not context.preferences.edit.use_global_undo or
            not context.preferences.edit.undo_steps):
        raise ValueError(_REASON)
    if any(m.type not in _DEFORM for m in obj.modifiers):
        raise ValueError('Use a mesh with only vertex-order-preserving deformers')
    mode = tuple(context.tool_settings.mesh_select_mode)
    if not ((mode == (False, False, True) and 0 < obj.data.total_face_sel <= _LIMIT) or
            (mode == (False, True, False) and obj.data.total_edge_sel == 2)):
        raise ValueError(_SELECTION)
    return obj, mode


def available(context, command=KEY):
    if command != KEY:
        return False, _REASON
    try:
        _source(context)
        return True, ''
    except ValueError as exc:
        return False, str(exc)
    except _ERRORS:
        return False, _REASON


def _capture(context):
    obj, mode = _source(context)
    bm = bmesh.from_edit_mesh(obj.data)
    edges = ()
    if mode[1]:
        edges = tuple(e for e in bm.edges if e.select)
        if len(edges) != 2 or len({v for e in edges for v in e.verts}) != 4:
            raise ValueError
        faces = [f for f in edges[0].link_faces if len(f.verts) == 4 and edges[1] in f.edges]
        if len(faces) != 1:
            raise ValueError
    else:
        faces = [f for f in bm.faces if f.select]
    if not 0 < len(faces) <= _LIMIT:
        raise ValueError

    # Native vertex parenting follows the edit vertex table order, not stale BMVert.index.
    points = set()
    for face in faces:
        if (face.hide or len(face.verts) not in {3, 4} or any(e.hide for e in face.edges) or
                any(v.hide or not v.select for v in face.verts)):
            raise ValueError
        points.update(face.verts)
    index = {v: i for i, v in enumerate(bm.verts) if v in points}
    if len(index) != len(points):
        raise ValueError
    rows = []
    for face in faces:
        verts = tuple(face.verts)
        coords = tuple(tuple(v.co) for v in verts)
        if not all(isfinite(x) for co in coords for x in co):
            raise ValueError
        a, b, c = (v.co for v in verts[:3])
        u, v = b - a, c - a
        size = max(u.length, v.length)
        area = u.cross(v).length
        if not isfinite(area) or area <= 1.0e-6 * size * size:
            raise ValueError
        rows.append((tuple(index[v] for v in verts), coords, size))
    scene = context.scene
    matrix = tuple(tuple(row) for row in obj.matrix_world)
    if not all(isfinite(x) for row in matrix for x in row) or not obj.matrix_world.determinant():
        raise ValueError
    return (context.workspace.session_uid, scene.session_uid, context.view_layer.as_pointer(),
            context.space_data.as_pointer(), scene.frame_current, scene.frame_subframe,
            obj.session_uid, obj.data.session_uid, obj.name, mode, matrix,
            tuple((m.as_pointer(), m.name, m.type, m.show_viewport, m.show_in_editmode)
                  for m in obj.modifiers),
            (len(bm.verts), len(bm.edges), len(bm.faces)),
            tuple(tuple(index[v] for v in e.verts) for e in edges), tuple(rows))


def target(context, command=KEY):
    if command == KEY:
        try:
            return _capture(context)
        except _ERRORS:
            pass
    return None


class OBJECT_OT_axismeld_muscle_attach(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_attach'
    bl_label = 'Surface Attach (Three-Vertex Empties)'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        self._stamp = target(context)
        if not self._origin or not self._stamp:
            self.report({'WARNING'}, _text(context, 'Use visible, nondegenerate triangles or quads, or two opposite edges of a single quad.',
                                           '请选择可见且未退化的三角面、四边面，或同一四边面的两条对边。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=450, title=_text(context, self.bl_label, '表面附着（三顶点空物体）'),
            confirm_text=_text(context, 'Create Attachments', '创建挂点'), translate=False)

    def draw(self, context):
        count = len(self._stamp[-1])
        self.layout.label(text=self._stamp[8] + ' · ' + _text(
            context, f'{count} new Empties in the scene root', f'在场景根集合新建 {count} 个空物体'),
            translate=False, icon='EMPTY_AXIS')
        self.layout.label(text=_text(context, 'Follow the first three corners’ centroid and orientation.',
                                     '跟随每个面的前三个角点的重心和朝向。'), translate=False)
        self.layout.label(text=_text(context, 'Changing vertex order can invalidate attachments.',
                                     '改变顶点顺序可能导致挂点失效。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not source:
            return {'CANCELLED'}
        created = []
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                if not self._stamp or target(ctx) != self._stamp:
                    raise ValueError
                mesh_object = ctx.edit_object
                root = ctx.scene.collection
                for indices, _coords, size in self._stamp[-1]:
                    empty = bpy.data.objects.new('Surface Attach', None)
                    created.append(empty)
                    empty.empty_display_type = 'ARROWS'
                    empty.empty_display_size = max(0.0001, min(size * 0.25, 100.0))
                    empty.parent = mesh_object
                    empty.parent_type = 'VERTEX_3'
                    empty.parent_vertices = indices[:3]
                    empty.use_parent_final_indices = False
                    if (empty.parent != mesh_object or empty.parent_type != 'VERTEX_3' or
                            tuple(empty.parent_vertices) != indices[:3]):
                        raise ValueError
                for empty in created:
                    root.objects.link(empty)
        except Exception:
            incomplete = False
            for empty in reversed(created):
                try:
                    bpy.data.objects.remove(empty, do_unlink=True)
                except Exception:
                    incomplete = True
            if incomplete:
                self.report({'WARNING'}, _text(context, 'Incomplete cleanup. Undo to remove new attachments.',
                                               '清理不完整，请撤销以移除新挂点。'))
                return {'FINISHED'}
            self.report({'WARNING'}, _text(context, 'Source changed or attachment failed.',
                                           '来源已变化或挂点创建失败。'))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, command=KEY):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_attach('INVOKE_DEFAULT', True)


COMMAND_POLLS = {KEY: OBJECT_OT_axismeld_muscle_attach.poll}
classes = (OBJECT_OT_axismeld_muscle_attach,)
