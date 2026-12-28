# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Current edit picks. Never cache Python wrappers for an edit mesh between events."""

import bmesh


_DOMAINS = {
    'VERT': (bmesh.types.BMVert, 'total_vert_sel'),
    'EDGE': (bmesh.types.BMEdge, 'total_edge_sel'),
    'FACE': (bmesh.types.BMFace, 'total_face_sel'),
}


def token(context, obj, bm):
    """A file or undo step can restore a complete history, but never a live revision."""
    view = context.space_data
    if (context.mode != 'EDIT_MESH' or getattr(view, 'type', '') != 'VIEW_3D' or
            not obj or obj.type != 'MESH' or not obj.data.is_editmode or
            not bm.is_valid or not bm.is_wrapped or
            bm != bmesh.from_edit_mesh(obj.data)):
        return None
    revision = view.axismeld_pick_revision(obj)
    if not revision:
        return None
    return revision


def history(obj, bm, domain='VERT'):
    """Validate the actual Blender list, including for older tools accepting native history."""
    if domain not in _DOMAINS or bm.select_mode != {domain}:
        return ()
    cls, count_field = _DOMAINS[domain]
    items = tuple(bm.select_history)
    if not items or len(items) != getattr(obj.data, count_field):
        return ()
    if any(not isinstance(item, cls) or not item.select or item.hide for item in items):
        return ()
    if len(set(items)) != len(items):
        return ()
    return items


def read_order(context, obj, bm, domain='VERT'):
    """Return (revision key, live items) only if every selected element was picked."""
    stamp = token(context, obj, bm)
    items = history(obj, bm, domain) if stamp else ()
    return (stamp, items) if items else (None, ())


def ordered_elements(context, obj, bm, domain='VERT'):
    return read_order(context, obj, bm, domain)[1]
