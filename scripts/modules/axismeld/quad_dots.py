# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Track only dots created by this tool. Never clear arbitrary loose geometry."""

import bpy
import bmesh

from bpy.app.handlers import persistent

# The native BMesh and element hash functions use their underlying pointers.
# Combine with session, element count and coordinates. Do not keep wrappers
# across events or reuse a ledger across an Undo or a changed topology.
_owners = {}


def _key(obj):
    return obj.session_uid, obj.data.session_uid


def _state(bm):
    return hash(bm), len(bm.verts), len(bm.edges), len(bm.faces)


def tracked(obj, bm):
    entry = _owners.get(_key(obj))
    if not entry or entry[0] != _state(bm):
        return ()
    known = entry[1]
    return tuple(v for v in bm.verts if not v.hide and not v.link_edges and
                 known.get(hash(v)) == tuple(v.co))


def remember(obj, bm, previous, added=None):
    entries = {hash(v): tuple(v.co) for v in previous if v.is_valid and not v.hide and not v.link_edges}
    if added is not None and added.is_valid and not added.link_edges:
        entries[hash(added)] = tuple(added.co)
    if entries:
        _owners[_key(obj)] = _state(bm), entries
    else:
        _owners.pop(_key(obj), None)


def clear(obj, bm):
    verts = tracked(obj, bm)
    if not verts:
        return False
    bmesh.ops.delete(bm, geom=verts, context='VERTS')
    _owners.pop(_key(obj), None)
    return True


@persistent
def reset(*_args):
    _owners.clear()


def register():
    for handlers in (bpy.app.handlers.load_pre, bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre):
        if reset not in handlers:
            handlers.append(reset)


def unregister():
    for handlers in (bpy.app.handlers.load_pre, bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre):
        if reset in handlers:
            handlers.remove(reset)
    reset()
