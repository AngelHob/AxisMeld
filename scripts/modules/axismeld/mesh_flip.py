# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Swap selected components with their topology partners across a local zero-plane seam."""

import bmesh
import bpy

from .cleanup_selection import _text
from .reorder_vertices import _Issue, _local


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


def _plan(bm, axis):
    try:
        return bmesh.axismeld_flip_mesh(bm, axis)
    except ValueError as exc:
        translations = {
            'Use a visible manifold mesh': '请使用未隐藏的流形网格',
            'Check hidden edges and winding': '请检查隐藏边和面绕向',
            'The center seam must have faces on both sides': '中缝边两侧均须有面',
            'No shared seam on the local zero plane': '局部零平面上没有共边缝',
            'Faces must be visible and lie on one side of the seam': '请取消隐藏，确保每个面只在中缝的一侧',
            'Topology does not match across this seam': '中缝两侧的拓扑无法一一对应',
            'Limit: 100,000 vertices and 400,000 corners': '限十万顶点和四十万面角',
            'No unequal selected pairs to flip': '所选范围内没有位置不同的对称点对',
            'Flip would fold or collapse a face': '翻转可能造成面折叠或退化',
        }
        raise _Issue(str(exc), translations.get(str(exc), str(exc))) from exc


def _write(mesh, bm, values):
    for v, point in values.items():
        v.co = point
    bm.normal_update()
    bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=False)


class MESH_OT_axismeld_flip_mesh(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_flip_mesh'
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


classes = (MESH_OT_axismeld_flip_mesh,)
COMMAND_POLLS = {'mesh.flip': allowed}
