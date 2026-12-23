# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Material actions for the checked, selected-object RMB target only."""
from array import array

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import context_view, menubar_runtime, surface_shaders
from .interaction_keys import ASSIGN_MATERIAL


ATTRIBUTES = 'context.material_attributes'
NEW = 'context.assign_new_material'
SURFACE = 'context.assign_surface_material'
EXISTING = 'context.assign_existing_material'
FAVORITE = 'context.assign_favorite_material'
MANAGE = 'context.material_favorites'
COMMANDS = frozenset({ATTRIBUTES, NEW, SURFACE, EXISTING, FAVORITE, MANAGE})
_favorites = set()
_MAXMAT = 32766  # MAXMAT in DNA_material_types.h
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, MemoryError)
_SELECT = 'Right-click the selected active mesh in Object Mode.'
_BATCH = 'Select only visible local meshes with faces, single-user data and data-linked slots.'
_EMPTY = 'No local mesh materials are available.'


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _local(block):
    return block.is_editable and not block.library and not block.override_library


def _materials():
    return (mat for mat in bpy.data.materials if _local(mat) and not mat.is_grease_pencil)


def _quick_choice(operator):
    """None opens the regular dialog. An empty tuple rejects malformed quick requests."""
    props = operator.properties
    has_uid = props.is_property_set('quick_uid')
    has_name = props.is_property_set('quick_name')
    if not has_uid and not has_name:
        return None
    if (not has_uid or not has_name or operator.command not in {EXISTING, FAVORITE} or
            any(key not in {'command', 'quick_uid', 'quick_name'} for key in props.keys())):
        return ()
    raw = operator.quick_uid
    if (not operator.quick_name or not 1 <= len(raw) <= 10 or raw[0] == '0' or
            not raw.isascii() or not raw.isdecimal() or int(raw) > 0xFFFFFFFF):
        return ()
    return operator.quick_name, int(raw)


def _resolve_choice(source, name, uid):
    if uid is None:
        return None
    # RNA may expose an unsigned ID.session_uid through a signed integer.
    return next((mat for mat in source
                 if (mat.session_uid & 0xFFFFFFFF) == (uid & 0xFFFFFFFF) and mat.name == name), None)


def clear_favorites(*_args):
    _favorites.clear()


def _favorite_materials():
    return (mat for mat in _materials() if mat.session_uid in _favorites)


def _active(context):
    obj = context.active_object
    return (context.mode == 'OBJECT' and context.area and context.area.type == 'VIEW_3D' and
            context.region and context.region.type == 'WINDOW' and context.window and
            context.window.view_layer == context.view_layer and context.window.scene == context.scene and
            obj and obj.type == 'MESH' and obj == context.view_layer.objects.active and
            obj.select_get(view_layer=context.view_layer) and
            obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) and
            not context_view.camera_hidden(context, obj))


def _targets(context):
    # A local view may omit selected objects. Never assign just the subset it exposes.
    if not _active(context) or not _local(context.scene):
        return ()
    targets = []
    for obj in context.view_layer.objects:
        if not obj.select_get(view_layer=context.view_layer):
            continue
        if (obj.type != 'MESH' or obj.mode != 'OBJECT' or not _local(obj) or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                context_view.camera_hidden(context, obj) or
                len(obj.users_scene) != 1 or obj.is_property_readonly('active_material_index')):
            return ()
        mesh = obj.data
        if (not _local(mesh) or mesh.users != 1 or mesh.is_editmode or not mesh.polygons or
                len(mesh.materials) >= _MAXMAT or len(mesh.materials) != len(obj.material_slots) or
                any(slot.link != 'DATA' for slot in obj.material_slots)):
            return ()
        attr = mesh.attributes.get('material_index')
        if attr is not None and (attr.domain != 'FACE' or attr.data_type != 'INT'):
            return ()
        targets.append(obj)
    return tuple(sorted(targets, key=lambda obj: obj.session_uid))


def available(context, command, *, cache=None):
    if command == ASSIGN_MATERIAL:
        if context.mode == 'EDIT_MESH':
            from . import face_material_assign
            return face_material_assign.available(context, NEW, cache=cache)
        command = NEW
    try:
        if command not in COMMANDS or not _active(context):
            return False, _SELECT
        if command == ATTRIBUTES:
            from bl_ui import space_axismeld_dock as dock
            if not dock.is_maya(context) or 'MATERIAL' not in dock._attribute_pages(context):
                return False, _SELECT
            return dock.menu_panel(context, 'ATTRIBUTE', show=False)
        if command == SURFACE and not surface_shaders.supported(context.engine):
            return False, 'Surface shader presets require EEVEE or Cycles'
        if command == MANAGE:
            return (True, '') if next(_materials(), None) else (False, _EMPTY)
        # Preview all assign rows with one scan. Invocation/commit always resolve fresh objects.
        if cache is None:
            cache = {}
        if 'can_assign_materials' not in cache:
            cache['can_assign_materials'] = bool(_targets(context))
        if not cache['can_assign_materials']:
            return False, _BATCH
        if command == EXISTING and next(_materials(), None) is None:
            return False, _EMPTY
        if command == FAVORITE and (not _favorites or next(_favorite_materials(), None) is None):
            return False, 'Add a local material in Manage Session Favorites first'
        return True, ''
    except _ERRORS:
        return False, _SELECT


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    if command == ASSIGN_MATERIAL:
        if context.mode == 'EDIT_MESH':
            presets = surface_shaders.supported(context.engine)
            return bpy.ops.mesh.axismeld_face_assign_material(
                'INVOKE_DEFAULT', True, command=SURFACE if presets else NEW, include_default=presets)
        if surface_shaders.supported(context.engine):
            return bpy.ops.object.axismeld_context_assign_material(
                'INVOKE_DEFAULT', True, command=SURFACE, include_default=True)
        command = NEW
    if command == ATTRIBUTES:
        from bl_ui import space_axismeld_dock as dock
        token = dock._attribute_token(context)
        if not dock.menu_panel(context, 'ATTRIBUTE', show=True)[0]:
            return {'CANCELLED'}
        return bpy.ops.ui.axismeld_attribute_tab('EXEC_DEFAULT', False, page='MATERIAL', token=token)
    if command == MANAGE:
        return bpy.ops.material.axismeld_material_favorites('INVOKE_DEFAULT', False)
    return bpy.ops.object.axismeld_context_assign_material('INVOKE_DEFAULT', True, command=command)


def _indices(mesh):
    attr = mesh.attributes.get('material_index')
    if attr is None:
        return None
    values = array('i', [0]) * len(mesh.polygons)
    attr.data.foreach_get('value', values)
    return values


def _snapshot(context, command, targets):
    token = menubar_runtime.source_token(context)
    if (not token or not targets or command not in {NEW, SURFACE, EXISTING, FAVORITE} or
            (command == SURFACE and not surface_shaders.supported(context.engine))):
        return None
    rows = tuple((obj.session_uid, obj.data.session_uid, len(obj.data.polygons),
                  tuple(mat.session_uid if mat else 0 for mat in obj.data.materials),
                  obj.active_material_index, _indices(obj.data)) for obj in targets)
    return (token, context.space_data.as_pointer(), context.workspace.session_uid,
            context.active_object.session_uid, command, context.engine if command == SURFACE else None, rows)


def _write_indices(mesh, values):
    attr = mesh.attributes.get('material_index')
    if values is None:
        if attr is not None:
            mesh.attributes.remove(attr)
    else:
        if attr is None:
            # Ask MeshPolygon RNA to create the native layer without changing the active attribute.
            mesh.polygons[0].material_index = values[0]
            attr = mesh.attributes['material_index']
        attr.data.foreach_set('value', values)
    mesh.update()


def _assign(obj, mat, row):
    mesh = obj.data
    slots, active, previous = row[3:]
    if mat.session_uid in slots:
        index = active if slots[active] == mat.session_uid else slots.index(mat.session_uid)
    else:
        index = len(slots)
        mesh.materials.append(mat)
    if obj.material_slots[index].link != 'DATA' or obj.material_slots[index].material != mat:
        raise RuntimeError('Material slot is unavailable')
    if previous is not None or index:
        _write_indices(mesh, array('i', [index]) * len(mesh.polygons))
    obj.active_material_index = index
    if obj.active_material != mat:
        raise RuntimeError('Active material changed')


def _restore(obj, mat, row):
    slots, active, previous = row[3:]
    mesh = obj.data
    if len(mesh.materials) == len(slots) + 1 and mesh.materials[-1] == mat:
        if slots:
            mesh.materials.pop(index=len(slots))
        else:
            mesh.materials.clear()
    _write_indices(mesh, previous)
    if slots:
        obj.active_material_index = active


def _search(_self, _context, _text):
    return [mat.name for mat in _materials()]


def _search_favorites(_self, _context, _text):
    return [mat.name for mat in _favorite_materials()]


def _search_unstarred(_self, _context, _text):
    return [mat.name for mat in _materials() if mat.session_uid not in _favorites]


def _owner(context):
    if context.mode == 'EDIT_MESH':
        from . import face_material_assign
        snapshot = face_material_assign.inspect_faces(context, MANAGE)
        return ('EDIT_MESH', snapshot) if snapshot else None
    if not _active(context):
        return None
    token = menubar_runtime.source_token(context)
    if not token:
        return None
    obj = context.active_object
    return (token, context.workspace.session_uid, context.space_data.as_pointer(),
            obj.session_uid, obj.data.session_uid,
            frozenset(o.session_uid for o in context.view_layer.objects
                      if o.select_get(view_layer=context.view_layer)))


class MATERIAL_OT_axismeld_material_favorites(bpy.types.Operator):
    bl_idname = 'material.axismeld_material_favorites'
    bl_label = 'Manage Session Favorites'
    bl_options = {'INTERNAL'}

    remove: BoolProperty(options={'SKIP_SAVE'})
    existing: StringProperty(search=_search_unstarred, options={'SKIP_SAVE'})
    favorite: StringProperty(search=_search_favorites, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = _owner(context)
        self._choices = {mat.name: mat.session_uid for mat in _materials()}
        if not self._source or not self._choices:
            return {'CANCELLED'}
        self._initial = _favorites.intersection(self._choices.values())
        if context.mode == 'EDIT_MESH':
            used = self._source[1][1]
            uid, _, name = used[0] if len(used) == 1 else (None, None, '')
        else:
            mat = context.active_object.active_material
            uid, name = (mat.session_uid, mat.name) if mat else (None, '')
        local = uid is not None and self._choices.get(name) == uid
        self.existing = name if local and uid not in self._initial else ''
        self.favorite = name if local and uid in self._initial else ''
        self.remove = False
        return context.window_manager.invoke_props_dialog(
            self, width=380, title=_text(context, 'Manage Session Favorites', '管理本次会话收藏'),
            confirm_text=_text(context, 'Apply', '应用'), translate=False)

    def draw(self, context):
        layout = self.layout
        row = layout.row()
        row.enabled = bool(self._initial)
        row.prop(self, 'remove', text=_text(context, 'Remove from favorites', '取消收藏'), translate=False)
        if not self.remove and len(self._initial) == len(self._choices):
            layout.label(text=_text(context, 'All available materials are already favorites',
                                    '可用材质均已收藏'), translate=False)
        layout.prop(self, 'favorite' if self.remove else 'existing',
                    text=(_text(context, 'Remove', '移出收藏') if self.remove else
                          _text(context, 'Add', '添加收藏')), translate=False)
        layout.label(text=_text(context, 'Cleared on file load. No material assignment',
                                '载入文件后清空，此处不指定材质'), icon='INFO', translate=False)

    def execute(self, context):
        if not getattr(self, '_source', None) or self._source != _owner(context):
            return {'CANCELLED'}
        name = self.favorite if self.remove else self.existing
        uid = self._choices.get(name)
        if (uid is None or (uid in self._initial) != self.remove or
                (uid in _favorites) != self.remove or
                not any(m.session_uid == uid and m.name == name for m in _materials())):
            self.report({'WARNING'}, _text(context, 'Choose an eligible material. Favorites may have changed',
                                           '请选择符合条件的材质，收藏可能已变化'))
            return {'CANCELLED'}
        if self.remove:
            _favorites.remove(uid)
        else:
            _favorites.add(uid)
        return {'FINISHED'}


class OBJECT_OT_axismeld_context_assign_material(bpy.types.Operator):
    bl_idname = 'object.axismeld_context_assign_material'
    bl_label = 'Assign Material'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    quick_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    quick_name: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    new_name: StringProperty(options={'SKIP_SAVE'})
    shader: EnumProperty(items=surface_shaders.items, default=0, options={'SKIP_SAVE'})
    include_default: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    assign_shader: EnumProperty(items=surface_shaders.assign_items, default=100, options={'SKIP_SAVE'})
    existing: StringProperty(search=_search, options={'SKIP_SAVE'})
    favorite: StringProperty(search=_search_favorites, options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        quick = _quick_choice(self)
        if quick == ():
            return {'CANCELLED'}
        targets = _targets(context)
        self._stamp = _snapshot(context, self.command, targets)
        if not self._stamp:
            return {'CANCELLED'}
        if quick:
            return self._commit(context, quick)
        self._choices = {}
        if self.command in {EXISTING, FAVORITE}:
            materials = _favorite_materials() if self.command == FAVORITE else _materials()
            self._choices = {mat.name: mat.session_uid for mat in materials}
            if not self._choices:
                return {'CANCELLED'}
            self.existing = ''
            self.favorite = ''
            title = (_text(context, 'Assign Session Favorite', '指定本次会话收藏材质')
                     if self.command == FAVORITE else _text(context, 'Assign Existing Material', '指定现有材质'))
        else:
            self.new_name = _text(context, 'Material', '材质')
            if self.command == SURFACE and not self.include_default:
                self.shader = 'DIFFUSE'
                title = _text(context, 'New Material from Surface Shader', '从表面着色器新建材质')
            else:
                title = _text(context, 'Assign New Material', '指定新材质')
        return context.window_manager.invoke_props_dialog(self, width=390, title=title, translate=False)

    def draw(self, context):
        count = len(self._stamp[-1])
        self.layout.label(text=_text(context, f'All faces of {count} selected meshes',
                                     f'为 {count} 个选中网格的全部面指定材质'), translate=False)
        if self.command == SURFACE:
            self.layout.prop(self, 'assign_shader' if self.include_default else 'shader',
                             text=_text(context, 'Surface', '表面'), translate=False)
        self.layout.prop(self, {EXISTING: 'existing', FAVORITE: 'favorite',
                                NEW: 'new_name', SURFACE: 'new_name'}[self.command],
                         text=_text(context, 'Material', '材质'), translate=False)

    def execute(self, context):
        if _quick_choice(self) is not None:
            return {'CANCELLED'}
        return self._commit(context)

    def _commit(self, context, quick=None):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        targets = _targets(context) if stamp else ()
        if not stamp or stamp != _snapshot(context, self.command, targets):
            self.report({'WARNING'}, _text(context, 'Selection or material slots changed',
                                           '选择或材质槽已改变'))
            return {'CANCELLED'}
        mat = None
        touched = []
        try:
            if self.command in {EXISTING, FAVORITE}:
                if quick:
                    name, uid = quick
                else:
                    name = self.favorite if self.command == FAVORITE else self.existing
                    uid = self._choices.get(name)
                materials = _favorite_materials() if self.command == FAVORITE else _materials()
                mat = _resolve_choice(materials, name, uid)
                if mat is None:
                    self.report({'WARNING'}, _text(context, 'Select an available material', '请选择可用材质'))
                    return {'CANCELLED'}
            else:
                name = self.new_name.strip()
                if not name or len(name.encode('utf-8')) > 63:
                    self.report({'WARNING'}, _text(context, 'Enter a name up to 63 UTF-8 bytes',
                                                   '请输入名称，最多 63 个 UTF-8 字节'))
                    return {'CANCELLED'}
                mat = bpy.data.materials.new(name)
                if self.command == SURFACE:
                    shader = self.assign_shader if self.include_default else self.shader
                    if shader != 'PRINCIPLED':
                        surface_shaders.configure(mat, context.engine, shader)
            for obj, row in zip(targets, stamp[-1]):
                touched.append((obj, row))
                _assign(obj, mat, row)
        except Exception as exc:
            failures = []
            for obj, row in reversed(touched):
                try:
                    _restore(obj, mat, row)
                except Exception as rollback:
                    failures.append(str(rollback))
            if self.command in {NEW, SURFACE} and mat and not mat.users:
                bpy.data.materials.remove(mat, do_unlink=False)
            if failures:
                # Keep an undo step if the host rejected restoration.
                self.report({'ERROR'}, _text(context, 'Incomplete rollback. Undo this operation.',
                                              '回滚未完成，请撤销本次操作。') + ' ' + failures[0])
                return {'FINISHED'}
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (MATERIAL_OT_axismeld_material_favorites, OBJECT_OT_axismeld_context_assign_material)
