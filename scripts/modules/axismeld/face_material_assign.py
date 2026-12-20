# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Assign new or existing materials to confirmed, visible edit faces only."""

from hashlib import sha256
from struct import Struct

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import context_materials as materials, context_view, face_material_clipboard, menubar_runtime, surface_shaders
from .context_materials import ATTRIBUTES, EXISTING, FAVORITE, MANAGE, NEW, SURFACE, _text
from . import popup_choices


_ASSIGN = frozenset({NEW, SURFACE, EXISTING, FAVORITE})
COMMANDS = _ASSIGN | {MANAGE, ATTRIBUTES}
_REUSE = frozenset({EXISTING, FAVORITE})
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
            len(obj.material_slots) > materials._MAXMAT or
            any(slot.link != 'DATA' for slot in obj.material_slots)):
        return None
    return obj


def _indices(slots, active):
    # Missing means append, -1 means ambiguous. Only a matching active slot resolves a tie.
    result = {}
    for index, uid in enumerate(slots):
        if uid:
            result[uid] = -1 if uid in result else index
    if 0 <= active < len(slots) and slots[active]:
        result[slots[active]] = active
    return result


def _choices(command, indices, full):
    source = materials._favorite_materials() if command == FAVORITE else materials._materials()
    for mat in source:
        index = indices.get(mat.session_uid)
        if index != -1 and (index is not None or not full):
            yield mat


_bound_names = popup_choices.items('existing')


def _search(properties, context, _query):
    # RNA passes the operator properties, not the invoking Python instance.
    return _bound_names(properties, context)


def available(context, command, *, cache=None):
    try:
        if command not in COMMANDS:
            return False, _REASON
        if command == SURFACE and not surface_shaders.supported(context.engine):
            return False, 'Surface shader presets require EEVEE or Cycles'
        if cache is None:
            cache = {}
        if 'face_material_target' not in cache:
            obj = _target(context)
            cache['face_material_target'] = (_slots(obj), obj.active_material_index) if obj else None
        target = cache['face_material_target']
        if not target:
            return False, _REASON
        slots, active = target
        if command == MANAGE:
            return (True, '') if next(materials._materials(), None) else (False, materials._EMPTY)
        if command == ATTRIBUTES:
            from bl_ui import space_axismeld_dock as dock
            if not any(slots):
                return False, 'No material is assigned to this mesh'
            if not dock.is_maya(context) or 'MATERIAL' not in dock._attribute_pages(context):
                return False, 'Requires a Maya workspace sidebar'
            return dock.menu_panel(context, 'ATTRIBUTE', show=False)
        full = len(slots) >= materials._MAXMAT
        if command not in _REUSE:
            return (False, 'Too many material slots') if full else (True, '')
        if command == FAVORITE and not materials._favorites:
            return False, 'Add a local material in Manage Session Favorites first'
        if 'face_material_indices' not in cache:
            cache['face_material_indices'] = _indices(slots, active)
        if next(_choices(command, cache['face_material_indices'], full), None) is None:
            if next(materials._favorite_materials() if command == FAVORITE else materials._materials(), None) is None:
                return False, ('Add a local material in Manage Session Favorites first'
                               if command == FAVORITE else materials._EMPTY)
            return False, ('No matching material slot is available' if full else
                           'The same material occurs in multiple destination slots')
        return True, ''
    except materials._ERRORS:
        return False, _REASON


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    if command == MANAGE:
        return bpy.ops.axismeld.material_favorites('INVOKE_DEFAULT', False)
    if command == ATTRIBUTES:
        return bpy.ops.axismeld.face_material_attributes('INVOKE_DEFAULT', False)
    return bpy.ops.axismeld.face_assign_material('INVOKE_DEFAULT', True, command=command)


def _slots(obj):
    return tuple(mat.session_uid if mat else 0 for mat in obj.data.materials)


def _snapshot(context, command, include_default):
    if command not in _ASSIGN:
        return None
    return _capture(context, command, include_default)


def inspect_faces(context, command):
    """Read the actual selection on demand. Never infer face assignments from the active slot."""
    if command not in {ATTRIBUTES, MANAGE}:
        return None
    selected = set()
    stamp = _capture(context, command, False, selected)
    if not stamp:
        return None
    # Material identity, slot index and name only. The search popup must not hold RNA objects.
    unique = {}
    for index in sorted(selected):
        mat = context.edit_object.data.materials[index]
        if mat and materials._local(mat) and not mat.is_grease_pencil:
            unique.setdefault(mat.session_uid, (index, mat.name))
    return stamp, tuple((uid, slot, name) for uid, (slot, name) in unique.items())


def _capture(context, command, include_default, selected=None):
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
    if (not 0 <= active < max(1, len(slots)) or
            (command in {NEW, SURFACE} and len(slots) >= materials._MAXMAT)):
        return None
    bm = bmesh.from_edit_mesh(mesh)
    digest = sha256()
    count = 0
    for face in bm.faces:
        if not 0 <= face.material_index < max(1, len(slots)) or (face.select and face.hide):
            return None
        count += face.select
        if selected is not None and face.select and slots:
            selected.add(face.material_index)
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
    index = _indices(slots, active).get(mat.session_uid)
    if index == -1 or (index is None and len(slots) >= materials._MAXMAT):
        raise RuntimeError('Material slot is unavailable')
    append = index is None
    if append:
        expected = slots + ((0,) if reserve else ()) + (mat.session_uid,)
        index = len(expected) - 1
    else:
        if all(previous == index for _, previous in faces):
            return False
        expected = slots
    try:
        if append:
            if reserve:
                mesh.materials.append(None)
            mesh.materials.append(mat)
        if (_slots(obj) != expected or len(obj.material_slots) != len(expected) or
                any(slot.link != 'DATA' for slot in obj.material_slots) or obj.active_material_index != active):
            raise RuntimeError('Material slots changed')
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
    return True


class _PartialRestore(RuntimeError):
    pass


class AXISMELD_OT_face_assign_material(bpy.types.Operator):
    bl_idname = 'axismeld.face_assign_material'
    bl_label = 'Assign Material to Selected Faces'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    quick_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    quick_name: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    new_name: StringProperty(options={'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    existing: StringProperty(search=_search, options={'SKIP_SAVE'})
    shader: EnumProperty(items=surface_shaders.items, default=0, options={'SKIP_SAVE'})
    include_default: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    assign_shader: EnumProperty(items=surface_shaders.assign_items, default=100, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        # The action is only known on invoke. A full stack may still reuse a slot.
        try:
            return _target(context) is not None
        except materials._ERRORS:
            return False

    def invoke(self, context, event):
        quick = materials._quick_choice(self)
        if quick == ():
            return {'CANCELLED'}
        self._stamp = _snapshot(context, self.command, self.include_default)
        if not self._stamp:
            self.report({'WARNING'}, _text(context, _REASON, '请选择单用户本地网格中的可见面，并使用数据关联材质槽'))
            return {'CANCELLED'}
        if quick:
            return self._commit(context, quick)
        if self.command in _REUSE:
            slots, active = self._stamp[-5:-3]
            self._choices = {mat.name: mat.session_uid for mat in
                             _choices(self.command, _indices(slots, active), len(slots) >= materials._MAXMAT)}
            if not self._choices:
                return {'CANCELLED'}
            popup_choices.bind(self, existing=self._choices)
            self.existing = ''
            title = (_text(context, 'Assign Session Favorite', '指定本次会话收藏材质')
                     if self.command == FAVORITE else _text(context, 'Assign Existing Material', '指定现有材质'))
            return context.window_manager.invoke_props_dialog(self, width=390, title=title, translate=False)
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
        field = 'existing' if self.command in _REUSE else 'new_name'
        self.layout.prop(self, field, text=_text(context, 'Material', '材质'), translate=False)

    def execute(self, context):
        if materials._quick_choice(self) is not None:
            return {'CANCELLED'}
        return self._commit(context)

    def _commit(self, context, quick=None):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or stamp != _snapshot(context, self.command, self.include_default):
            self.report({'WARNING'}, _text(context, 'Selection or material slots changed', '选择或材质槽已改变'))
            return {'CANCELLED'}
        created = None
        try:
            if self.command in _REUSE:
                if quick:
                    name, uid = quick
                else:
                    name = self.existing
                    uid = self._choices.get(name)
                slots, active = stamp[-5:-3]
                source = _choices(self.command, _indices(slots, active), len(slots) >= materials._MAXMAT)
                mat = materials._resolve_choice(source, name, uid)
                if mat is None:
                    self.report({'WARNING'}, _text(context, 'Select an available material', '请选择可用材质'))
                    return {'CANCELLED'}
            else:
                name = self.new_name.strip()
                if not name or len(name.encode('utf-8')) > 63:
                    self.report({'WARNING'}, _text(context, 'Enter a name up to 63 UTF-8 bytes',
                                                   '请输入名称，最多 63 个 UTF-8 字节'))
                    return {'CANCELLED'}
                created = mat = bpy.data.materials.new(name)
            if self.command == SURFACE:
                shader = self.assign_shader if self.include_default else self.shader
                if shader != 'PRINCIPLED':
                    surface_shaders.configure(mat, context.engine, shader)
            if not _assign(context.edit_object, mat, stamp[-1]):
                return {'CANCELLED'}
        except Exception as error:
            incomplete = isinstance(error, _PartialRestore)
            if created is not None:
                try:
                    if created.users:
                        incomplete = True
                    else:
                        bpy.data.materials.remove(created, do_unlink=False)
                except Exception:
                    incomplete = True
            if incomplete:
                self.report({'ERROR'}, _text(context, 'Incomplete rollback. Undo this operation.', '回滚未完成，请撤销本次操作。'))
                return {'FINISHED'}
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class AXISMELD_OT_face_material_attributes(bpy.types.Operator):
    bl_idname = 'axismeld.face_material_attributes'
    bl_label = 'Material Attributes for Selected Faces'
    bl_options = {'INTERNAL'}
    bl_property = 'choice'

    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice: EnumProperty(items=popup_choices.items('choice'), options={'SKIP_SAVE'},
                         translation_context='AXISMELD_ATTRIBUTE_NAME')

    @staticmethod
    def _open(context, entry):
        from bl_ui import space_axismeld_dock as dock
        uid, index, _name = entry
        obj = context.edit_object
        if (not obj or index >= len(obj.material_slots) or not obj.material_slots[index].material or
                obj.material_slots[index].material.session_uid != uid or
                not dock.menu_panel(context, 'ATTRIBUTE', show=True)[0]):
            return {'CANCELLED'}
        dock._remember_attribute_page(context, obj, 'MATERIAL', face_material=(obj.data.session_uid, index, uid))
        context.area.tag_redraw()
        return {'FINISHED'}

    def invoke(self, context, event):
        if not available(context, ATTRIBUTES)[0]:
            return {'CANCELLED'}
        self._source = inspect_faces(context, ATTRIBUTES)
        if not self._source or not self._source[1]:
            self.report({'INFO'}, _text(context, 'No local material on the selected faces',
                                       '所选面没有可查看的本地材质'))
            return {'CANCELLED'}
        entries = self._source[1]
        if len(entries) == 1:
            return self._open(context, entries[0])
        popup_choices.bind(self, choice=[(str(uid), name, '', 'MATERIAL', i)
                                         for i, (uid, _, name) in enumerate(entries)])
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        if (not getattr(self, '_source', None) or not self.properties.is_property_set('choice') or
                not available(context, ATTRIBUTES)[0] or self._source != inspect_faces(context, ATTRIBUTES)):
            return {'CANCELLED'}
        selected = next((item for item in self._source[1] if str(item[0]) == self.choice), None)
        return self._open(context, selected) if selected else {'CANCELLED'}


classes = (AXISMELD_OT_face_assign_material, AXISMELD_OT_face_material_attributes)
