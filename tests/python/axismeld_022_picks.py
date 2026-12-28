# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Coordinate picks for private 3D View tests. This path does not simulate physical mouse events."""

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d


def pick_vertices(ctx, obj, indices, *, extend=False):
    """Use native hit testing, checking each visible vertex before proceeding to the next."""
    assert ctx.area.type == 'VIEW_3D' and ctx.region.type == 'WINDOW' and ctx.mode == 'EDIT_MESH'
    region, rv3d = ctx.region, ctx.region_data
    assert tuple(ctx.tool_settings.mesh_select_mode) == (True, False, False)
    for rank, index in enumerate(indices):
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        vert = bm.verts[index]
        position = location_3d_to_region_2d(region, rv3d, obj.matrix_world @ vert.co)
        assert position is not None and not vert.hide, (index, position)
        pixel = tuple(round(v) for v in position)
        assert 0 <= pixel[0] < region.width and 0 <= pixel[1] < region.height, pixel
        toggle = extend or rank > 0
        expected = not (toggle and vert.select)
        result = bpy.ops.view3d.select('EXEC_DEFAULT', False, location=pixel,
                                      toggle=toggle, deselect_all=not toggle)
        assert 'FINISHED' in result, (index, pixel, result)
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        selected = bm.verts[index]
        assert selected.select == expected and (not expected or bm.select_history.active == selected), (
            index, pixel, expected, [(type(v).__name__, v.index) for v in bm.select_history])
