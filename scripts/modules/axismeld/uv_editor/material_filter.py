# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-based material visibility in Blender's synchronized edit mode.

UV visibility under sync is the native mesh hide flag. The temporary edit
layer lets undo and topology edits follow exactly the faces *we* hid, without
ever calling reveal-all or relying on stale face indices. Remove it before
serialization, on exit from the UV editor and on leaving Edit Mode.
"""
from uuid import uuid4

import bmesh
import bpy
from bpy.app.handlers import persistent

from . import in_editor, translate as t
from .geometry import mesh_busy
from .selection import enable_sync

_LAYER = '.uv_filter_' + uuid4().hex
_active = {}
_suspended = {}
_seen = False


def filter_id(context):
    obj = context.edit_object
    return _active.get(obj.data.session_uid, 0) if obj and obj.type == 'MESH' else 0


def used(context):
    """Read the edit mesh only when the menu opens, never in a redraw loop."""
    labels = {}
    for obj in context.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(obj.data)
        layer = bm.faces.layers.int.get(_LAYER)
        indices = {f.material_index for f in bm.faces if not f.hide or (layer and f[layer] > 0)}
        for index in indices:
            if index < len(obj.material_slots):
                labels.setdefault(index + 1, set()).add(obj.material_slots[index].name)
    return {i: next(iter(names)) if len(names) == 1 else t(context, 'Multiple', '多个材质')
            for i, names in labels.items()}


def _release_object(data):
    # Leaving Edit Mode flushes the mask into native attributes. Restore just
    # the faces we hid and their incident elements. Rebuilding a BMesh here
    # would also rewrite unrelated attributes, custom normals and shape keys.
    layer = data.attributes.get(_LAYER)
    if not layer:
        return
    for face, value in zip(data.polygons, layer.data):
        if value.value > 0 and face.hide:
            face.hide = False
            for index in face.loop_indices:
                loop = data.loops[index]
                data.edges[loop.edge_index].hide = False
                data.vertices[loop.vertex_index].hide = False
    data.attributes.remove(layer)
    data.update()


def _change(data, number):
    key = data.session_uid
    _active.pop(key, None)
    if not data.is_editmode:
        _release_object(data)
        return
    bm = bmesh.from_edit_mesh(data)
    layer = bm.faces.layers.int.get(_LAYER)
    if layer:
        for face in bm.faces:
            if face[layer] > 0 and face.hide:
                face.hide_set(False)
        bm.faces.layers.int.remove(layer)
    if number:
        layer = bm.faces.layers.int.new(_LAYER)
        for face in bm.faces:
            if face.hide:
                continue
            exclude = face.material_index != number - 1
            face[layer] = number if exclude else -number
            if exclude:
                # hide_set deselects mesh components, but Blender may retain
                # their UV flags. Do not resurrect stale UVs on All IDs.
                face.uv_select = False
                for loop in face.loops:
                    loop.uv_select_vert = loop.uv_select_edge = False
                face.hide_set(True)
        _active[key] = number
    if layer is not None:
        if bm.uv_select_sync_valid:
            bm.uv_select_sync_to_mesh()
        bm.select_history.validate()
        bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)


def apply(context, key, value):
    global _seen
    if value and value not in used(context):
        raise ValueError(t(context, 'No visible faces with this ID', '没有此 ID 的可见面'))
    objects = tuple(context.objects_in_mode_unique_data)
    if value:
        enable_sync(context)
        _seen = True
    for obj in objects:
        if value or obj.data.session_uid in _active:
            _change(obj.data, value)
    if value:
        fields = context.window_manager.axismeld_uv_fields
        fields.select_id = fields.assign_id = value
        _watch()
    return {'FINISHED'}


def _release(keep=()):
    for data in bpy.data.meshes:
        key = data.session_uid
        # A duplicate made between leaving Edit Mode and the next timer
        # tick can inherit our layer but has a new session UID.
        if key not in keep and data.is_editable and (key in _active or _LAYER in data.attributes):
            _change(data, 0)
    for key in set(_active).difference(keep):
        _active.pop(key)


def _tick():
    ctx = bpy.context
    if not _active:
        return None
    if mesh_busy(ctx):
        return .25
    keep = set()
    for win in ctx.window_manager.windows:
        for area in win.screen.areas:
            if area.ui_type == 'UV':
                with ctx.temp_override(window=win, area=area):
                    if ctx.mode == 'EDIT_MESH' and in_editor(ctx):
                        keep.update(obj.data.session_uid for obj in ctx.objects_in_mode_unique_data)
                break
    if not _active.keys() <= keep:
        _release(keep)
    return .25 if _active else None


def _watch():
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=.25)


def suspend():
    # Keep _seen for undo records that can still bring back our private face layer.
    _suspended.clear()
    if _active:
        if mesh_busy(bpy.context):
            _watch()
            return
        _release()
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)


@persistent
def _history(*_):
    if not _seen:
        return
    _active.clear()
    for data in bpy.data.meshes:
        if not data.is_editable or _LAYER not in data.attributes:
            continue
        if data.is_editmode:
            bm = bmesh.from_edit_mesh(data)
            layer = bm.faces.layers.int.get(_LAYER)
            if layer:
                _active[data.session_uid] = next((abs(f[layer]) for f in bm.faces if f[layer]), 0)
        else:
            _release_object(data)
    if bpy.context.preferences.view.use_axismeld_blender_ui:
        suspend()
    elif _active:
        _watch()


@persistent
def _before_save(*_):
    if _seen:
        _suspended.update(_active)
        _release()


@persistent
def _resume(*_):
    if _suspended:
        if bpy.context.preferences.view.use_axismeld_blender_ui:
            _suspended.clear()
            return
        for data in bpy.data.meshes:
            number = _suspended.get(data.session_uid)
            if number and data.is_editmode:
                _change(data, number)
        _suspended.clear()
        _watch()


@persistent
def _reset(*_):
    global _seen
    _seen = False
    _active.clear()
    _suspended.clear()
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)


def _handlers():
    h = bpy.app.handlers
    return ((h.undo_post, _history), (h.redo_post, _history), (h.save_pre, _before_save),
            (h.save_post, _resume), (h.save_post_fail, _resume), (h.load_pre, _reset))


def register():
    for handlers, fn in _handlers():
        if fn not in handlers:
            handlers.append(fn)


def unregister():
    if _active and hasattr(bpy.data, 'meshes'):
        _release()
    _reset()
    for handlers, fn in _handlers():
        if fn in handlers:
            handlers.remove(fn)
