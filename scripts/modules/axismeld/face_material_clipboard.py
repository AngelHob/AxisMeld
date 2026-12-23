# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent material and corner-color slots for this open file. No retained RNA wrappers."""
from math import isfinite
from typing import NamedTuple

import bmesh
import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty
from bpy.types import Operator

from . import corner_colors, menubar_runtime
from .translations import iface


_material_uid = None
_colors = None


@persistent
def _clear(*_args):
    global _material_uid, _colors
    _material_uid = _colors = None


def _target(context):
    obj = context.edit_object
    view = context.space_data
    if (context.mode != 'EDIT_MESH' or not obj or obj != context.active_object or
            not context.area or context.area.type != 'VIEW_3D' or view.local_view is not None or
            not context.scene.is_editable or tuple(context.objects_in_mode) != (obj,) or
            obj.data.users != 1 or not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            not all(item.is_editable and not item.library and not item.override_library
                    for item in (obj, obj.data)) or
            tuple(context.tool_settings.mesh_select_mode) != (False, False, True)):
        return None
    return obj


def _selected(obj):
    # The native assign operator consumes SELECT even when HIDDEN is set.
    faces = [face for face in bmesh.from_edit_mesh(obj.data).faces if face.select]
    return [] if any(face.hide for face in faces) else faces


def _slot(obj):
    if _material_uid is None:
        return None
    matches = [i for i, slot in enumerate(obj.material_slots)
               if slot.material and slot.material.session_uid == _material_uid]
    return matches[0] if len(matches) == 1 else None


class MESH_OT_axismeld_copy_face_material(Operator):
    bl_idname = 'mesh.axismeld_copy_face_material'
    bl_label = 'Copy Face Material'
    bl_options = {'INTERNAL'}

    @classmethod
    def register(cls):
        if _clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(_clear)

    @classmethod
    def unregister(cls):
        if _clear in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.remove(_clear)
        _clear()

    @classmethod
    def poll(cls, context):
        obj = _target(context)
        return bool(obj and obj.data.total_face_sel == 1 and obj.material_slots)

    def execute(self, context):
        global _material_uid
        obj = _target(context)
        faces = _selected(obj) if obj else []
        if len(faces) == 1 and 0 <= faces[0].material_index < len(obj.material_slots):
            material = obj.material_slots[faces[0].material_index].material
            if material:
                _material_uid = material.session_uid
                return {'FINISHED'}
        self.report({'WARNING'}, iface('Select one visible face with a material.'))
        return {'CANCELLED'}


class MESH_OT_axismeld_paste_face_material(Operator):
    bl_idname = 'mesh.axismeld_paste_face_material'
    bl_label = 'Paste Face Material'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if _material_uid is None:
            return False
        obj = _target(context)
        return bool(obj and obj.data.total_face_sel and _slot(obj) is not None and
                    bpy.ops.object.material_slot_assign.poll())

    def execute(self, context):
        obj = _target(context)
        index = _slot(obj) if obj else None
        if index is None:
            return {'CANCELLED'}
        faces = _selected(obj)
        if not faces:
            self.report({'WARNING'}, iface('Select visible faces only.'))
            return {'CANCELLED'}
        if all(face.material_index == index for face in faces):
            self.report({'INFO'}, iface('Selected faces already use this material.'))
            return {'CANCELLED'}
        previous = obj.active_material_index
        if not 0 <= previous < len(obj.material_slots) or obj.is_property_readonly('active_material_index'):
            return {'CANCELLED'}
        try:
            if previous != index:
                obj.active_material_index = index
            if obj.active_material_index != index or _slot(obj) != index:
                return {'CANCELLED'}
            return bpy.ops.object.material_slot_assign('EXEC_DEFAULT', False)
        finally:
            if obj.active_material_index != previous:
                obj.active_material_index = previous


class MESH_OT_axismeld_clear_face_material(Operator):
    bl_idname = 'mesh.axismeld_clear_face_material'
    bl_label = 'Clear Face Material Clipboard'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return bool(_material_uid is not None and context.area and context.area.type == 'VIEW_3D')

    def execute(self, context):
        global _material_uid
        _material_uid = None
        return {'FINISHED'}


def _material(obj, face):
    if 0 <= face.material_index < len(obj.material_slots):
        material = obj.material_slots[face.material_index].material
        if material:
            return material.session_uid
    return None


class _Snapshot(NamedTuple):
    clipboard: tuple
    material: int | None
    colors: tuple | None
    identity: tuple = ()
    target: str = ''
    layer_name: str = ''


def _snapshot(context, action):
    clipboard = (_material_uid, _colors)
    if action == 'CLEAR':
        if context.mode not in {'OBJECT', 'EDIT_MESH'}:
            return None
        return _Snapshot(clipboard, _material_uid, _colors)
    obj = _target(context)
    if not obj or not 0 < obj.data.total_face_sel <= 65536 // 3:
        return None
    faces = _selected(obj)
    if (not faces or (action == 'COPY' and len(faces) != 1) or
            sum(len(f.loops) for f in faces) > 65536):
        return None
    mesh = obj.data
    bm = bmesh.from_edit_mesh(mesh)
    info = corner_colors._layer(bm, mesh)
    material = _material(obj, faces[0]) if action == 'COPY' else _slot(obj)
    identity = (obj.session_uid, mesh.session_uid,
                tuple((hash(f), f.material_index, tuple(hash(loop.vert) for loop in f.loops))
                      for f in faces))
    snapshot = _Snapshot(clipboard, material, None, identity, obj.name)
    if not info:
        return snapshot
    layer, byte = info
    if action == 'PASTE' and (not _colors or _colors[0] != byte or
                              any(len(f.loops) != len(_colors[1]) for f in faces)):
        return snapshot
    values = tuple(tuple(loop[layer]) for f in faces for loop in f.loops if corner_colors._visible(loop))
    if len(values) != sum(len(f.loops) for f in faces) or not all(isfinite(c) for v in values for c in v):
        return snapshot
    return snapshot._replace(layer_name=layer.name, colors=(byte, values))


def _paste(context, slot, colors):
    mesh = context.edit_object.data
    faces = _selected(context.edit_object)
    materials = [(face, face.material_index) for face in faces
                 if slot is not None and face.material_index != slot]
    corners = []
    if colors:
        layer, _ = corner_colors._layer(bmesh.from_edit_mesh(mesh), mesh)
        for face in faces:
            for loop, rgba in zip(face.loops, colors[1], strict=True):
                old = tuple(loop[layer])
                if old != rgba:
                    corners.append((loop, old, rgba))
    if not materials and not corners:
        return False
    try:
        for face, _ in materials:
            face.material_index = slot
        for loop, _, rgba in corners:
            loop[layer] = rgba
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    except Exception:
        for face, old in materials:
            face.material_index = old
        for loop, old, _ in corners:
            loop[layer] = old
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        raise
    return True


class _ClipboardOptions:
    material: BoolProperty(name='Material', options={'SKIP_SAVE'})
    colors: BoolProperty(name='Active Corner Colors', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        if cls.action == 'CLEAR':
            return bool(context.area and context.area.type == 'VIEW_3D' and
                        context.mode in {'OBJECT', 'EDIT_MESH'} and
                        (_material_uid is not None or _colors))
        obj = _target(context)
        if not obj:
            return False
        if cls.action == 'COPY':
            return obj.data.total_face_sel == 1
        return bool(obj.data.total_face_sel and (_colors or _slot(obj) is not None))

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        self._stamp = _snapshot(context, self.action)
        if (not self._source or not self._stamp or
                (self._stamp.material is None and self._stamp.colors is None)):
            self.report({'WARNING'}, iface('No compatible face material or corner colors.'))
            return {'CANCELLED'}
        self.material = self._stamp.material is not None
        self.colors = not self.material
        return context.window_manager.invoke_props_dialog(self, width=405)

    def draw(self, context):
        layout = self.layout
        if self.action != 'CLEAR':
            layout.label(text=self._stamp.target, translate=False, icon='MESH_DATA')
        for field in ('material', 'colors'):
            row = layout.row()
            row.enabled = getattr(self._stamp, field) is not None
            row.prop(self, field)
        if self._stamp.colors is not None:
            if self.action != 'CLEAR':
                layout.label(text=self._stamp.layer_name, translate=False, icon='GROUP_VCOL')
                layout.label(text='Match face corners in stored order.', icon='INFO')
            byte, values = self._stamp.clipboard[1] if self.action == 'PASTE' else self._stamp.colors
            layout.label(text=f"{'BYTE_COLOR' if byte else 'FLOAT_COLOR'} · {len(values)} RGBA", translate=False)
        if self.action == 'PASTE' and self._stamp.clipboard[1] and self._stamp.colors is None:
            layout.label(text='Match the active corner color type and face size.', icon='INFO')

    def execute(self, context):
        global _material_uid, _colors
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not owner or not (self.material or self.colors):
            return {'CANCELLED'}
        self._source = ''
        with menubar_runtime._override(owner):
            stamp = _snapshot(bpy.context, self.action)
            if (not stamp or stamp != self._stamp or (self.material and stamp.material is None) or
                    (self.colors and stamp.colors is None)):
                self.report({'WARNING'}, iface('Selection or clipboard changed. Reopen the options.'))
                return {'CANCELLED'}
            if self.action == 'PASTE':
                if not _paste(bpy.context, stamp.material if self.material else None,
                              _colors if self.colors else None):
                    self.report({'INFO'}, iface('Selected faces already match the clipboard.'))
                    return {'CANCELLED'}
            else:
                if self.material:
                    _material_uid = stamp.material if self.action == 'COPY' else None
                if self.colors:
                    _colors = stamp.colors if self.action == 'COPY' else None
            return {'FINISHED'}


class MESH_OT_axismeld_copy_face_material_options(_ClipboardOptions, Operator):
    bl_idname = 'mesh.axismeld_copy_face_material_options'
    bl_label = 'Copy Face Attributes'
    bl_options = {'INTERNAL'}
    action = 'COPY'


class MESH_OT_axismeld_paste_face_material_options(_ClipboardOptions, Operator):
    bl_idname = 'mesh.axismeld_paste_face_material_options'
    bl_label = 'Paste Face Attributes'
    bl_options = {'INTERNAL', 'UNDO'}
    action = 'PASTE'


class MESH_OT_axismeld_clear_face_material_options(_ClipboardOptions, Operator):
    bl_idname = 'mesh.axismeld_clear_face_material_options'
    bl_label = 'Clear Face Clipboard'
    bl_options = {'INTERNAL'}
    action = 'CLEAR'


classes = (MESH_OT_axismeld_copy_face_material, MESH_OT_axismeld_paste_face_material,
           MESH_OT_axismeld_clear_face_material, MESH_OT_axismeld_copy_face_material_options,
           MESH_OT_axismeld_paste_face_material_options, MESH_OT_axismeld_clear_face_material_options)
