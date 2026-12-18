# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Strip legacy edge markings on AxisMeld file saves, independently of UV coordinates."""
from array import array
import os

import bmesh
import bpy
from bpy.app.handlers import persistent


_pending = []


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


def _strip(data):
    if data.is_editmode:
        bm = bmesh.from_edit_mesh(data)
        marked = array('I', (i for i, edge in enumerate(bm.edges) if edge.seam))
        if marked:
            _pending.append((data, marked, True))
            for edge in bm.edges:
                edge.seam = False
            bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)
    elif (attr := _attribute(data)) is not None:
        flags = array('b', [0]) * len(data.edges)
        attr.data.foreach_get('value', flags)
        _pending.append((data, flags, False))
        data.attributes.remove(attr)
        data.update()


@persistent
def restore(*_):
    # A failed save or a copy must leave the live document unchanged.
    while _pending:
        data, values, edit = _pending.pop()
        if edit:
            bm = bmesh.from_edit_mesh(data)
            bm.edges.ensure_lookup_table()
            for index in values:
                bm.edges[index].seam = True
            bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)
        else:
            attr = _attribute(data) or data.attributes.new('uv_seam', 'BOOLEAN', 'EDGE')
            attr.data.foreach_set('value', values)
            data.update()


@persistent
def before_save(path):
    if not path or not _enabled(bpy.context):
        return
    try:
        # Visit each local mesh once, including shared users, hidden objects
        # and meshes outside the current scene or view layer. Never touch links.
        for data in bpy.data.meshes:
            if data.is_editable and not data.library and data.uv_layers:
                _strip(data)
    except Exception:
        restore()
        raise


@persistent
def after_save(path):
    if not _pending:
        return
    if not bpy.data.filepath or os.path.normcase(os.path.abspath(path)) != os.path.normcase(bpy.data.filepath):
        restore()
    else:
        _pending.clear()


def register():
    for handlers, fn in ((bpy.app.handlers.save_pre, before_save), (bpy.app.handlers.save_post, after_save),
                         (bpy.app.handlers.save_post_fail, restore)):
        if fn not in handlers:
            handlers.append(fn)


def unregister():
    restore()
    for handlers, fn in ((bpy.app.handlers.save_pre, before_save), (bpy.app.handlers.save_post, after_save),
                         (bpy.app.handlers.save_post_fail, restore)):
        if fn in handlers:
            handlers.remove(fn)
