# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""The active UV layer determines all cuts. Blender solver flags are call-local."""
from contextlib import contextmanager

import bmesh


def split_edge(edge, layer):
    """Compare corresponding face corners in edge order, including reversed windings."""
    anchor = edge.verts[0]
    first = None
    for side in edge.link_loops:
        end = side.link_loop_next
        a, b = (side, end) if side.vert == anchor else (end, side)
        pair = tuple(a[layer].uv), tuple(b[layer].uv)
        if first is None:
            first = pair
        elif pair != first:
            return True
    # A loose edge or open geometry border has no other UV side to sew.
    return False


@contextmanager
def solver_input(context):
    """Translate UV discontinuities for a native solver that accepts only BM_ELEM_SEAM.

    Never hold a borrowed edge across events, undo steps or topology changes.
    Blender's UV operators here move corners only. Leave legacy file data
    untouched even if the operator fails or cancels.
    """
    changed = []
    try:
        for obj in context.objects_in_mode_unique_data:
            bm = bmesh.from_edit_mesh(obj.data)
            layer = bm.loops.layers.uv.active
            if layer is None:
                continue
            for edge in bm.edges:
                cut = split_edge(edge, layer)
                if edge.seam != cut:
                    changed.append((edge, edge.seam))
                    edge.seam = cut
        yield
    finally:
        for edge, original in changed:
            edge.seam = original
