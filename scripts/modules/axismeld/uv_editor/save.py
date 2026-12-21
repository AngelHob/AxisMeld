# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Strip legacy edge markings on AxisMeld file saves, independently of UV coordinates."""
from array import array
from itertools import chain, compress
from operator import or_
import os
from typing import NamedTuple
import warnings

import bmesh
import bpy
from bpy.app.handlers import persistent


class _Seams(NamedTuple):
    mesh: 'bpy.types.Mesh'
    name: str
    flags: array
    endpoints: array
    vertex_count: int
    edit: bool
    active: str | None = None


# A plugin can start another save before the outer post callback runs.
_pending: list[list[_Seams]] = []


def _enabled(context):
    # A Save As file browser may own a temporary screen. The workspace and
    # interface choice still identify AxisMeld, independently of the area.
    from bl_ui import space_axismeld_menubar as bar
    return (not context.preferences.view.use_axismeld_blender_ui
            and context.workspace is not None and context.workspace.get('axismeld_maya_layout') == 1
            and (not bpy.app.factory_startup or bar.enabled(context)))


def _attribute(data):
    attr = data.attributes.get('uv_seam')
    if attr and attr.data_type == 'BOOLEAN' and attr.domain == 'EDGE':
        return attr
    return None


def _select_attribute(data, name):
    # Blender stores the active row by index. Removing a preceding layer shifts that index.
    attributes = data.attributes
    match = attributes.get(name) if name else None
    if attributes.active != match:
        attributes.active = match


def _pairs(endpoints):
    values = iter(endpoints)
    return zip(values, values)


def _edge_pairs(geometry, edit):
    if edit:
        geometry.verts.index_update()
        return ((edge.verts[0].index, edge.verts[1].index) for edge in geometry.edges)
    endpoints = array('i', [0]) * (2 * len(geometry.edges))
    geometry.edges.foreach_get('vertices', endpoints)
    return _pairs(endpoints)


def _marked_endpoints(geometry, edit, flags):
    if 1 not in flags:
        return array('i')
    return array('i', chain.from_iterable(compress(_edge_pairs(geometry, edit), flags)))


def _strip(data, snapshots):
    edit = data.is_editmode
    if edit:
        geometry = bmesh.from_edit_mesh(data)
        flags = array('b', (edge.seam for edge in geometry.edges))
        if 1 not in flags:
            return
        active = None
    else:
        attr = _attribute(data)
        if attr is None:
            return
        geometry = data
        flags = array('b', [0]) * len(data.edges)
        attr.data.foreach_get('value', flags)
        active = data.attributes.active
    endpoints = _marked_endpoints(geometry, edit, flags)
    vertex_count = len(geometry.verts if edit else data.vertices)
    active_name = active.name if active else None
    snapshots.append(_Seams(data, data.name, flags, endpoints, vertex_count, edit, active_name))
    if edit:
        for edge in geometry.edges:
            edge.seam = False
        bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)
    else:
        data.attributes.remove(attr)
        _select_attribute(data, active_name)
        data.update()


def _restored_flags(geometry, saved):
    if len(geometry.edges) != len(saved.flags) or (
            len(geometry.verts if saved.edit else geometry.vertices) != saved.vertex_count):
        raise RuntimeError('Mesh size changed during save')
    if _marked_endpoints(geometry, saved.edit, saved.flags) == saved.endpoints:
        return saved.flags

    # The order may change without a change in counts. Resolve by undirected edge
    # only on the exceptional path and validate all matches before editing.
    def key(a, b):
        return (a, b) if a < b else (b, a)

    matched = {key(a, b): False for a, b in _pairs(saved.endpoints)}
    if 2 * len(matched) != len(saved.endpoints):
        raise RuntimeError('Duplicate seam endpoints in saved mesh')
    flags = array('b', [0]) * len(saved.flags)
    for index, (a, b) in enumerate(_edge_pairs(geometry, saved.edit)):
        pair = key(a, b)
        if pair in matched:
            if matched[pair]:
                raise RuntimeError(f'Ambiguous seam edge {pair} after save')
            flags[index] = 1
            matched[pair] = True
    if not all(matched.values()):
        raise RuntimeError('Marked edge missing after save')
    return flags


def _restore_mesh(saved):
    data = saved.mesh
    try:
        edit = data.is_editmode
    except ReferenceError:
        # A same-name replacement is a different mesh and must not inherit these seams.
        warnings.warn(f'Skipped seam restoration on removed mesh {saved.name!r}', RuntimeWarning)
        return
    if edit != saved.edit:
        raise RuntimeError('Mesh mode changed during save')
    if edit:
        geometry = bmesh.from_edit_mesh(data)
        flags = _restored_flags(geometry, saved)
        for edge in compress(geometry.edges, flags):
            edge.seam = True
        bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)
    else:
        flags = _restored_flags(data, saved)
        attr = _attribute(data)
        if attr is not None:
            # Preserve markings created by another save handler as in Edit Mode.
            current = array('b', [0]) * len(flags)
            attr.data.foreach_get('value', current)
            flags = array('b', map(or_, flags, current))
        elif data.attributes.get('uv_seam') is not None:
            raise RuntimeError('The seam attribute changed type or domain during save')
        else:
            attr = data.attributes.new('uv_seam', 'BOOLEAN', 'EDGE')
        attr.data.foreach_set('value', flags)
        _select_attribute(data, saved.active)
        data.update()


def _restore_snapshots(snapshots):
    # Drain all snapshots even if one mesh no longer accepts its original edges.
    errors = []
    while snapshots:
        saved = snapshots.pop()
        try:
            _restore_mesh(saved)
        except Exception as error:
            error.add_note(f'While restoring UV seams on mesh {saved.name!r}')
            errors.append(error)
    if errors:
        raise ExceptionGroup('Could not restore all UV seams after saving', errors)


@persistent
def restore(*_):
    if _pending:
        _restore_snapshots(_pending.pop())


@persistent
def before_save(path):
    snapshots = []
    _pending.append(snapshots)
    if not path or not _enabled(bpy.context):
        return
    try:
        # Visit each local mesh once, including shared users and hidden objects.
        for data in bpy.data.meshes:
            if data.is_editable and not data.library and data.uv_layers:
                _strip(data, snapshots)
    except Exception:
        # Blender still emits post or fail after a Python exception. Keep its empty frame.
        _restore_snapshots(snapshots)
        raise


@persistent
def after_save(path):
    if not _pending:
        return
    snapshots = _pending.pop()
    if not snapshots:
        return
    copy = getattr(bpy.app, '_axismeld_save_as_copy', None)
    if copy is None:
        # Upstream Blender has no callback flag; keep the legacy different-path heuristic.
        copy = not bpy.data.filepath or os.path.normcase(os.path.abspath(path)) != os.path.normcase(bpy.data.filepath)
    if copy:
        _restore_snapshots(snapshots)


def register():
    for handlers, fn in ((bpy.app.handlers.save_pre, before_save), (bpy.app.handlers.save_post, after_save),
                         (bpy.app.handlers.save_post_fail, restore)):
        if fn not in handlers:
            handlers.append(fn)


def unregister():
    for handlers, fn in ((bpy.app.handlers.save_pre, before_save), (bpy.app.handlers.save_post, after_save),
                         (bpy.app.handlers.save_post_fail, restore)):
        if fn in handlers:
            handlers.remove(fn)
    snapshots = [snapshot for frame in _pending for snapshot in frame]
    _pending.clear()
    _restore_snapshots(snapshots)
