# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Map an edit-mode bookmark to one SpaceView3D, without selecting its members."""
from array import array

from . import component_sets, face_bookmarks, view_isolation as isolation


KIND = 'FACE_BOOKMARK'
# Session numbers are per activation. Store no ID, mesh, area or window references.
_checked = {}


def reset():
    _checked.clear()


def _discard_closed():
    # Match free_localview_bit: inactive workspaces and switched editors can own a bit.
    # At most sixteen local views coexist. Do not evict a live panel by insertion age.
    import bpy
    live = {view.axismeld_isolate_session
            for screen in bpy.data.screens for area in screen.areas for view in area.spaces
            if view.type == 'VIEW_3D' and view.local_view is not None}
    for serial in _checked.keys() - live:
        del _checked[serial]


def _entry(context, available):
    entry = _checked.get(context.space_data.axismeld_isolate_session)
    if entry and all(key in available for key in entry[1]):
        return entry
    return None


def _active(context, available=None):
    if not _checked or not supported(context) or context.space_data.local_view is None:
        return ()
    entry = _entry(context, state(context) if available is None else available)
    return entry[1] if entry and visible(context) else ()


def checks(context, available=None):
    return frozenset(_active(context, available))


def checked(context):
    """Most recently checked bookmark, for single-entry consumers."""
    active = _active(context)
    return active[-1] if active else ''


def supported(context):
    if (context.mode != 'EDIT_MESH' or not context.area or context.area.type != 'VIEW_3D'
            or not face_bookmarks.available()):
        return False
    obj = context.edit_object
    view = context.space_data
    return bool(obj and obj == context.active_object and view == context.area.spaces.active and
                hasattr(view, 'axismeld_component_isolation_supported') and
                view.axismeld_component_isolation_supported() and tuple(context.objects_in_mode) == (obj,))


def origin(context):
    if not supported(context):
        return ''
    return KIND + ':' + component_sets.signature(context)


def visible(context):
    if not supported(context) or context.space_data.local_view is None:
        return ()
    return tuple(context.space_data.axismeld_isolate_faces() or ())


def delete_kind(mode):
    """Highest active domain, matching the original Delete Selected adapter."""
    return 'FACE' if mode[2] else ('EDGE' if mode[1] else 'VERT')


def _delete_impact(bm, kind, scope):
    """Count faces lost to this deletion, not just directly selected faces."""
    from hashlib import sha256

    targets = {'FACE': bm.faces, 'EDGE': bm.edges, 'VERT': bm.verts}[kind]
    visible_bits = bytearray(len(bm.faces))
    for index in scope:
        if not 0 <= index < len(visible_bits):
            raise ValueError('Invalid face scope')
        visible_bits[index] = 1

    # Cache only ordinal indices. Do not retain elements or overwrite selection or hide flags.
    if kind != 'FACE':
        bm.faces.index_update()
    selected = bytearray(len(targets))
    outside = bytearray(len(bm.faces))
    loose = 0
    wires = bytearray()
    for index, item in enumerate(targets):
        if not item.select:
            continue
        selected[index] = 1
        if kind == 'FACE':
            outside[index] = not visible_bits[index]
            continue
        links = item.link_faces
        if not links:
            loose += 1
        if kind == 'VERT':
            # A visible corner can also own a wire, never part of a face mask.
            for edge in item.link_edges:
                if edge.is_wire:
                    if not wires:
                        bm.edges.index_update()
                        wires = bytearray(len(bm.edges))
                    wires[edge.index] = 1
        for face in links:
            if not visible_bits[face.index]:
                outside[face.index] = 1
    count = outside.count(1)
    loose += wires.count(1)
    if not count and not loose:
        return None
    stamp = sha256(kind.encode('ascii'))
    for data in (visible_bits, selected, outside, wires):
        stamp.update(len(data).to_bytes(8, 'little'))
        stamp.update(data)
    return count, loose, stamp.hexdigest()


def delete_impact(context):
    """Only a live per-view face mask needs a confirmation."""
    if (context.mode != 'EDIT_MESH' or not context.area or context.area.type != 'VIEW_3D'
            or context.space_data.local_view is None):
        return None
    scope = visible(context)
    if not scope:
        return None
    import bmesh
    from hashlib import sha256

    obj = context.edit_object
    mode = tuple(context.tool_settings.mesh_select_mode)
    result = _delete_impact(bmesh.from_edit_mesh(obj.data), delete_kind(mode), scope)
    if result is None:
        return None
    count, loose, stamp = result
    owner = (context.space_data.axismeld_isolate_session, obj.session_uid, obj.data.session_uid, mode)
    return count, loose, sha256((repr(owner) + stamp).encode('ascii')).hexdigest()


def rows(context):
    if not supported(context):
        raise isolation.IsolationError('FACE_CONTEXT')
    return face_bookmarks.rows(context)


def members(context, token):
    if not supported(context) or not token:
        raise isolation.IsolationError('FACE_CONTEXT')
    parts = face_bookmarks.members(context, token)
    if len(parts) != 1 or context.edit_object not in parts:
        raise isolation.IsolationError('FACE_CONTEXT')
    domains = parts[context.edit_object]
    if set(domains) != {'FACE'} or not domains['FACE']:
        raise isolation.IsolationError('FACE_MEMBERS')
    return tuple(sorted(domains['FACE']))


def _replace(context, target):
    view = context.space_data
    if target is None:
        import bpy
        result = bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False, allow_empty=True)
        if result != {'FINISHED'}:
            raise isolation.IsolationError('CHANGED')
    elif target:
        if not view.axismeld_restore_faces(tuple(target)):
            raise isolation.IsolationError('FACE_MEMBERS')
    elif not view.axismeld_clear_isolated_faces():
        raise isolation.IsolationError('CHANGED')


def _union(groups):
    if len(groups) == 1:
        return next(iter(groups.values()))
    return tuple(sorted({i for group in groups.values() for i in group}))


def change(context, token, toggle):
    requested = members(context, token)
    view = context.space_data
    session = view.axismeld_isolate_session
    before = visible(context)
    entry = _entry(context, state(context)) if toggle and before else None
    if entry:
        manual, active = entry
        # Topology checks do not detect a directory edited by an add-on.
        groups = {key: requested if key == token else members(context, key) for key in active}
        if _union(groups) != before:
            raise isolation.IsolationError('CHANGED')
    else:
        # None means an ordinary viewport. Empty means a whole-object local view.
        manual = array('I', before) if view.local_view is not None else None
        groups = {}
    if token in groups:
        del groups[token]
    else:
        groups[token] = requested
    with isolation.changing_faces(context):
        _replace(context, _union(groups) if groups else manual)
    _checked.pop(session, None)
    if groups:
        if len(_checked) >= 16:
            _discard_closed()
        _checked[view.axismeld_isolate_session] = manual, tuple(groups)
    return {'FINISHED'}


def edit(context, action, name, token):
    if not supported(context):
        raise isolation.IsolationError('FACE_CONTEXT')
    saving = action in {'CREATE', 'UPDATE'}
    faces = visible(context) if saving else None
    if saving and not faces:
        raise isolation.IsolationError('FACE_MEMBERS')
    return face_bookmarks.edit(context, action, name=name, token=token, visible_faces=faces)


def state(context):
    """Read only bookmark headers at menu-open time. Never touch edit BMesh while drawing."""
    if not supported(context):
        return set()
    try:
        return {token for token, _, _ in rows(context)}
    except (ReferenceError, RuntimeError, ValueError):
        return set()
