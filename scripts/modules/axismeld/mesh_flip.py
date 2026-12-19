# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Swap selected components with their topology partners across a local zero-plane seam."""
from math import isfinite

import bmesh
import bpy

from .cleanup_selection import _text
from .reorder_vertices import _Issue, _local
from .transfer_vertex_order import _transfer


def _axis(mesh):
    axes = (mesh.use_mirror_x, mesh.use_mirror_y, mesh.use_mirror_z)
    return axes.index(True) if sum(axes) == 1 and mesh.use_mirror_topology else None


def allowed(context):
    ob = context.edit_object
    view = context.space_data
    if (context.mode != 'EDIT_MESH' or not ob or ob != context.active_object or
            not view or view.type != 'VIEW_3D' or view.local_view or
            tuple(context.objects_in_mode) != (ob,) or not _local(ob) or
            ob.modifiers or ob.animation_data or sum(context.tool_settings.mesh_select_mode) != 1):
        return False
    mesh = ob.data
    return bool(_local(mesh) and mesh.users == 1 and not mesh.shape_keys and
                not mesh.animation_data and _axis(mesh) is not None and mesh.total_vert_sel and
                not mesh.has_custom_normals and mesh.attributes.get('custom_normal') is None)


def _partners(bm, verts, axis):
    ids = {v: i for i, v in enumerate(verts)}
    sides = []
    for v in verts:
        if v.hide or not v.is_manifold or not all(map(isfinite, v.co)):
            raise _Issue('Use a visible manifold mesh', '请使用未隐藏的流形网格')
        x = v.co[axis]
        sides.append(1 if x > 0 else -1 if x < 0 else 0)

    seeds = None
    for edge in bm.edges:
        if edge.hide or not (edge.is_boundary or edge.is_contiguous):
            raise _Issue('Check hidden edges and winding', '请检查隐藏边和面绕向')
        a, b = edge.verts
        if not sides[ids[a]] and not sides[ids[b]]:
            if not edge.is_contiguous:
                raise _Issue('The center seam must have faces on both sides', '中缝边两侧均须有面')
            if seeds is None:
                # Keep the seam endpoints fixed. Walk forward on one face, backward on the other.
                left, right = edge.link_loops
                base = (ids[left.vert], ids[left.link_loop_next.vert])
                seeds = ((*base, ids[left.link_loop_next.link_loop_next.vert]),
                         (*base, ids[right.link_loop_prev.vert]))
    if seeds is None:
        raise _Issue('No shared seam on the local zero plane', '局部零平面上没有共边缝')

    rings = []
    for f in bm.faces:
        ring = tuple(ids[v] for v in f.verts)
        if f.hide or len({sides[i] for i in ring if sides[i]}) != 1:
            raise _Issue('Faces must be visible and lie on one side of the seam',
                         '请取消隐藏，确保每个面只在中缝的一侧')
        rings.append(ring)
    mapping = _transfer(len(verts), rings, rings, *seeds)
    for i, j in enumerate(mapping):
        if mapping[j] != i or sides[i] != -sides[j] or (not sides[i] and i != j):
            raise _Issue('Topology does not match across this seam', '中缝两侧的拓扑无法一一对应')
    return mapping


def _corners(points):
    for i, point in enumerate(points):
        yield (points[i-2] - points[i-1]).cross(point - points[i-1])


def _plan(bm, axis):
    if len(bm.verts) > 100000 or len(bm.edges) > 400000 or len(bm.faces) > 133333 or (
            sum(len(f.verts) for f in bm.faces) > 400000):
        raise _Issue('Limit: 100,000 vertices and 400,000 corners', '限十万顶点和四十万面角')
    verts = tuple(bm.verts)
    mapping = _partners(bm, verts, axis)
    changes = {}
    for i, j in enumerate(mapping):
        a, b = verts[i], verts[j]
        if i >= j or not (a.select or b.select):
            continue
        for v, partner in ((a, b), (b, a)):
            point = partner.co.copy()
            point[axis] = -point[axis]
            if tuple(point) != tuple(v.co):
                changes[v] = point
    if not changes:
        raise _Issue('No unequal selected pairs to flip', '所选范围内没有位置不同的对称点对')

    for face in {f for v in changes for f in v.link_faces}:
        if len(face.verts) not in (3, 4):
            raise _Issue('Edited faces must be triangles or convex quads', '受影响面须为三角面或凸四边面')
        old = tuple(_corners([v.co.copy() for v in face.verts]))
        new = tuple(_corners([changes.get(v, v.co) for v in face.verts]))
        for a, b in zip(old, new):
            if not all(0 < dot < float('inf') for dot in (a.dot(old[0]), b.dot(new[0]), a.dot(b))):
                raise _Issue('Flip would fold or collapse a face', '翻转可能造成面折叠或退化')
    return changes


def _write(mesh, bm, values):
    for v, point in values.items():
        v.co = point
    bm.normal_update()
    bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=False)


class AXISMELD_OT_flip_mesh(bpy.types.Operator):
    bl_idname = 'axismeld.flip_mesh'
    bl_label = 'Flip Components Across Symmetry Seam'
    bl_description = 'Swap selected vertices and their opposite partners using one local mirror axis and topology'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return allowed(context)

    def execute(self, context):
        if not allowed(context):
            return {'CANCELLED'}
        mesh = context.edit_object.data
        try:
            bm = bmesh.from_edit_mesh(mesh)
            changes = _plan(bm, _axis(mesh))
            before = {v: v.co.copy() for v in changes}
            try:
                _write(mesh, bm, changes)
            except Exception:
                try:
                    _write(mesh, bm, before)
                except Exception:
                    self.report({'WARNING'}, _text(context, 'Incomplete rollback. Undo to restore',
                                                  '未能完整回滚，请撤销以恢复网格'))
                    return {'FINISHED'}
                raise
            return {'FINISHED'}
        except _Issue as exc:
            self.report({'WARNING'}, _text(context, *exc.args))
        except (ValueError, RuntimeError, ReferenceError, TypeError, KeyError, ArithmeticError, MemoryError) as exc:
            self.report({'WARNING'}, str(exc))
        return {'CANCELLED'}


classes = (AXISMELD_OT_flip_mesh,)
COMMAND_POLLS = {'mesh.flip': allowed}
