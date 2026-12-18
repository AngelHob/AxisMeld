# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One material identity for this open file. Never retain an RNA wrapper or clipboard bytes."""
import bmesh
import bpy
from bpy.app.handlers import persistent
from bpy.types import Operator

from .translations import iface


_material_uid = None


@persistent
def _clear(*_args):
    global _material_uid
    _material_uid = None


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


class AXISMELD_OT_copy_face_material(Operator):
    bl_idname = 'axismeld.copy_face_material'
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


class AXISMELD_OT_paste_face_material(Operator):
    bl_idname = 'axismeld.paste_face_material'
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


class AXISMELD_OT_clear_face_material(Operator):
    bl_idname = 'axismeld.clear_face_material'
    bl_label = 'Clear Face Material Clipboard'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return bool(_material_uid is not None and context.area and context.area.type == 'VIEW_3D')

    def execute(self, context):
        _clear()
        return {'FINISHED'}


classes = (AXISMELD_OT_copy_face_material, AXISMELD_OT_paste_face_material,
           AXISMELD_OT_clear_face_material)
