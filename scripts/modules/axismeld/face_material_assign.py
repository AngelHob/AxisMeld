# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""New surface materials on confirmed, visible edit faces only."""

from hashlib import sha256
from struct import Struct

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import context_materials as materials, context_view, face_material_clipboard, menubar_runtime, surface_shaders
from .context_materials import NEW, SURFACE, _text


COMMANDS = frozenset({NEW, SURFACE})
_FACE = Struct('=qi??')
_REASON = 'Select visible faces on one local single-user mesh with data-linked slots'


def _target(context):
    obj = face_material_clipboard._target(context)
    if (not obj or not context.window or context.window.scene != context.scene or
            context.window.view_layer != context.view_layer or not context.region or
            context.region.type != 'WINDOW' or context.area.spaces.active != context.space_data or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps or
            not materials._local(context.scene) or context_view.camera_hidden(context, obj) or
            not obj.data.total_face_sel or len(obj.users_scene) != 1 or
            len(obj.material_slots) != len(obj.data.materials) or
            len(obj.material_slots) >= materials._MAXMAT or
            any(slot.link != 'DATA' for slot in obj.material_slots)):
        return None
    return obj


def available(context, command, *, cache=None):
    try:
        if command not in COMMANDS:
            return False, _REASON
        if command == SURFACE and not surface_shaders.supported(context.engine):
            return False, 'Surface shader presets require EEVEE or Cycles'
        if cache is None:
            cache = {}
        if 'face_material_target' not in cache:
            cache['face_material_target'] = bool(_target(context))
        return (True, '') if cache['face_material_target'] else (False, _REASON)
    except materials._ERRORS:
        return False, _REASON


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.axismeld.face_assign_material('INVOKE_DEFAULT', True, command=command)


def _slots(obj):
    return tuple(mat.session_uid if mat else 0 for mat in obj.data.materials)


def _snapshot(context, command, include_default):
    token = menubar_runtime.source_token(context)
    if (not token or command not in COMMANDS or (include_default and command != SURFACE) or
            (command == SURFACE and not surface_shaders.supported(context.engine))):
        return None
    obj = _target(context)
    if not obj:
        return None
    mesh = obj.data
    slots = _slots(obj)
    active = obj.active_material_index
    if not 0 <= active < max(1, len(slots)):
        return None
    bm = bmesh.from_edit_mesh(mesh)
    digest = sha256()
    count = 0
    for face in bm.faces:
        if not 0 <= face.material_index < max(1, len(slots)) or (face.select and face.hide):
            return None
        count += face.select
        digest.update(_FACE.pack(hash(face), face.material_index, face.select, face.hide))
    reserve = not slots and count < len(bm.faces)
    if not count or count != mesh.total_face_sel:
        return None
    return (token, context.workspace.session_uid, context.space_data.as_pointer(), context.engine,
            command, include_default, obj.session_uid, mesh.session_uid, slots, active, digest.digest(),
            count, reserve)


def _assign(obj, mat, reserve):
    mesh = obj.data
    slots, active = _slots(obj), obj.active_material_index
    faces = [(face, face.material_index) for face in bmesh.from_edit_mesh(mesh).faces if face.select]
    expected = slots + ((0,) if reserve else ()) + (mat.session_uid,)
    try:
        if reserve:
            mesh.materials.append(None)
        mesh.materials.append(mat)
        if (_slots(obj) != expected or len(obj.material_slots) != len(expected) or
                any(slot.link != 'DATA' for slot in obj.material_slots) or obj.active_material_index != active):
            raise RuntimeError('Material slots changed')
        index = len(expected) - 1
        for face, _ in faces:
            face.material_index = index
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        if any(face.material_index != index for face, _ in faces):
            raise RuntimeError('Face assignment failed')
    except Exception as error:
        try:
            for face, previous in faces:
                face.material_index = previous
            current = _slots(obj)
            if current != expected[:len(current)] or len(current) < len(slots):
                raise RuntimeError('Unexpected slot change')
            if not slots:
                if current:
                    mesh.materials.clear()
            elif len(current) > len(slots):
                mesh.materials.pop(index=len(slots))
            if slots and obj.active_material_index != active:
                obj.active_material_index = active
            bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
            if (_slots(obj) != slots or obj.active_material_index != active or
                    any(face.material_index != previous for face, previous in faces)):
                raise RuntimeError('Incomplete material restore')
        except Exception as rollback:
            raise _PartialRestore from rollback
        raise error


class _PartialRestore(RuntimeError):
    pass


class AXISMELD_OT_face_assign_material(bpy.types.Operator):
    bl_idname = 'axismeld.face_assign_material'
    bl_label = 'Assign New Material to Selected Faces'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    new_name: StringProperty(options={'SKIP_SAVE'})
    shader: EnumProperty(items=surface_shaders.items, default=0, options={'SKIP_SAVE'})
    include_default: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    assign_shader: EnumProperty(items=surface_shaders.assign_items, default=100, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context, NEW)[0]

    def invoke(self, context, event):
        self._stamp = _snapshot(context, self.command, self.include_default)
        if not self._stamp:
            self.report({'WARNING'}, _text(context, _REASON, '请选择单用户本地网格中的可见面，并使用数据关联材质槽'))
            return {'CANCELLED'}
        self.new_name = _text(context, 'Material', '材质')
        self.shader = 'DIFFUSE'
        if self.include_default:
            self.assign_shader = 'PRINCIPLED'
        return context.window_manager.invoke_props_dialog(
            self, width=390, title=_text(context, 'Assign New Material to Selected Faces', '为选中面指定新材质'),
            translate=False)

    def draw(self, context):
        count, reserve = self._stamp[-2:]
        self.layout.label(text=_text(context, f'{count} selected faces only', f'仅指派到 {count} 个选中面'),
                          translate=False)
        if reserve:
            self.layout.label(text=_text(context, 'Keep an empty slot for unselected faces',
                                         '为未选面保留空材质槽'), icon='INFO', translate=False)
        if self.command == SURFACE:
            self.layout.prop(self, 'assign_shader' if self.include_default else 'shader',
                             text=_text(context, 'Surface', '表面'), translate=False)
        self.layout.prop(self, 'new_name', text=_text(context, 'Material', '材质'), translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or stamp != _snapshot(context, self.command, self.include_default):
            self.report({'WARNING'}, _text(context, 'Selection or material slots changed', '选择或材质槽已改变'))
            return {'CANCELLED'}
        name = self.new_name.strip()
        if not name or len(name.encode('utf-8')) > 63:
            self.report({'WARNING'}, _text(context, 'Enter a name up to 63 UTF-8 bytes', '请输入名称，最多 63 个 UTF-8 字节'))
            return {'CANCELLED'}
        mat = None
        try:
            mat = bpy.data.materials.new(name)
            if self.command == SURFACE:
                shader = self.assign_shader if self.include_default else self.shader
                if shader != 'PRINCIPLED':
                    surface_shaders.configure(mat, context.engine, shader)
            _assign(context.edit_object, mat, stamp[-1])
        except Exception as error:
            incomplete = isinstance(error, _PartialRestore)
            if mat is not None:
                try:
                    if mat.users:
                        incomplete = True
                    else:
                        bpy.data.materials.remove(mat, do_unlink=False)
                except Exception:
                    incomplete = True
            if incomplete:
                self.report({'ERROR'}, _text(context, 'Incomplete rollback. Undo this operation.', '回滚未完成，请撤销本次操作。'))
                return {'FINISHED'}
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (AXISMELD_OT_face_assign_material,)
