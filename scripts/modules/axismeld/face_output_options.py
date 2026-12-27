# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Choose separate or same-mesh face output without chaining destructive operations."""

from hashlib import blake2b
from math import isfinite
from struct import pack

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty

from .custom_axis import text


def allowed(context):
    obj, view = context.edit_object, context.space_data
    undo = context.preferences.edit
    return bool(context.mode == 'EDIT_MESH' and obj and obj == context.active_object and
                len(context.objects_in_mode) == 1 and tuple(context.tool_settings.mesh_select_mode) ==
                (False, False, True) and getattr(view, 'type', '') == 'VIEW_3D' and not view.local_view and
                undo.use_global_undo and undo.undo_steps and not context.screen.is_animation_playing and
                obj.data.total_face_sel and obj.data.users == 1 and not obj.data.shape_keys and
                not obj.modifiers and not obj.constraints and not obj.rigid_body and not obj.rigid_body_constraint and
                not obj.parent and obj.instance_type == 'NONE' and not obj.hide_select and
                obj.visible_get(view_layer=context.view_layer, viewport=view) and context.scene.is_editable and
                all(block.is_editable and not block.library and not block.override_library and
                    not block.animation_data for block in (obj, obj.data)))


def _tracked(obj):
    return (getattr(obj, 'axismeld_component_sets', ''), getattr(obj, 'axismeld_face_bookmarks', ''))


def _has_layers(mesh, bm):
    if any(attr.name.startswith('.axm_') for attr in mesh.attributes):
        return True
    return any(name.startswith('.axm_') for seq in (bm.verts, bm.edges, bm.faces)
               for layers in (seq.layers.int, seq.layers.float_vector) for name in layers.keys())


def _snapshot(context, action):
    from .menubar_runtime import source_token

    if not allowed(context):
        return None
    token = source_token(context)
    obj = context.edit_object
    mesh = obj.data
    collections = obj.users_collection
    if (not token or tuple(obj.users_scene) != (context.scene,) or obj.children or len(collections) != 1 or
            any(slot.link != 'DATA' for slot in obj.material_slots)):
        return None
    owners = bpy.data.user_map(subset={obj, mesh})
    if (owners[mesh] - {obj} or owners[obj] - set(collections) - {context.scene} or
            any(inst.instance_collection and inst.instance_collection.all_objects.get(obj.name) == obj
                for inst in bpy.data.objects)):
        return None
    collection = collections[0]
    bm = bmesh.from_edit_mesh(mesh)
    if action == 'EXTRACT' and mesh.total_face_sel == len(bm.faces):
        return None
    bm.verts.index_update()
    digest = blake2b(digest_size=24)
    connected = False
    for vert in bm.verts:
        if vert.select:
            if vert.hide or not any(face.select for face in vert.link_faces):
                return None
            connected |= any(not face.select for face in vert.link_faces)
        digest.update(pack('<3f??', *vert.co, vert.select, vert.hide))
    for edge in bm.edges:
        if edge.select and (edge.hide or not any(face.select for face in edge.link_faces)):
            return None
        digest.update(pack('<II??', edge.verts[0].index, edge.verts[1].index, edge.select, edge.hide))
    for face in bm.faces:
        if face.select and (face.hide or any(not v.select for v in face.verts) or
                            any(not e.select for e in face.edges)):
            return None
        digest.update(pack('<I??I', len(face.verts), face.select, face.hide, face.material_index))
        for v in face.verts:
            digest.update(pack('<I', v.index))
    tracked = _tracked(obj)
    if not any(tracked) and _has_layers(mesh, bm):
        return None
    matrix = tuple(map(tuple, obj.matrix_world))
    if not all(isfinite(x) for row in matrix for x in row):
        return None
    return (token, action, obj.session_uid, mesh.session_uid, collection.session_uid, obj.name, matrix,
            mesh.total_face_sel, connected, tracked, digest.digest(),
            tuple((group.name, group.lock_weight) for group in obj.vertex_groups),
            tuple(mat.session_uid if mat else 0 for mat in mesh.materials))


def _copy_selected(obj):
    # Use the live edit geometry, not potentially stale Mesh polygons. All deletes
    # operate on the detached BMesh. Loose source elements never reach the result.
    private = bmesh.from_edit_mesh(obj.data).copy()
    try:
        for seq in (private.verts, private.edges, private.faces):
            for elem in seq:
                elem.hide = False
        unused = [f for f in private.faces if not f.select]
        if unused:
            bmesh.ops.delete(private, geom=unused, context='FACES_ONLY')
        wires = [e for e in private.edges if not e.link_faces]
        if wires:
            bmesh.ops.delete(private, geom=wires, context='EDGES')
        loose = [v for v in private.verts if not v.link_faces]
        if loose:
            bmesh.ops.delete(private, geom=loose, context='VERTS')
        if len(private.faces) != obj.data.total_face_sel or any(not f.select for f in private.faces):
            raise ValueError('Unexpected face selection')
        private.normal_update()
        return private
    except Exception:
        private.free()
        raise


def _new_object(context, operator, obj):
    mesh = result = None
    try:
        private = _copy_selected(obj)
        try:
            # Start from a Mesh copy for the deform-group definitions, material
            # slots and active attribute names. Never copy Object identities.
            mesh = obj.data.copy()
            mesh.use_fake_user = False
            private.to_mesh(mesh)
            mesh.update()
        finally:
            private.free()
        result = bpy.data.objects.new(obj.name + ' Faces', mesh)
        result.matrix_world = obj.matrix_world.copy()
        result.hide_render = True
        obj.users_collection[0].objects.link(result)
        context.view_layer.update()
        if (len(mesh.polygons) != obj.data.total_face_sel or
                tuple(mesh.materials) != tuple(obj.data.materials) or
                tuple(g.name for g in result.vertex_groups) != tuple(g.name for g in obj.vertex_groups) or
                tuple(result.users_scene) != (context.scene,) or not result.hide_render or
                not result.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                any(abs(a - b) > 1e-5 * max(1, abs(b)) for row, original in
                    zip(result.matrix_world, obj.matrix_world) for a, b in zip(row, original))):
            raise ValueError(text(context, 'Cannot preserve the selected surface', '无法保留所选面的数据或位置'))
    except Exception as error:
        try:
            if result is not None:
                bpy.data.objects.remove(result, do_unlink=True)
            if mesh is not None:
                bpy.data.meshes.remove(mesh, do_unlink=False)
        except Exception:
            operator._incomplete = True
            operator.report({'ERROR'}, text(context, 'Incomplete rollback. Undo this operation.',
                                            '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        operator.report({'WARNING'}, str(error))
        return {'CANCELLED'}
    return {'FINISHED'}


# Like Duplicate Special, this state belongs to the running app. Never store an
# object, selection or an operation in an old file, a hotkey or a shelf button.
_ACTIONS = {'mesh.duplicate_faces': 'DUPLICATE', 'mesh.extract_faces': 'EXTRACT'}
_ITEMS = (('DUPLICATE', 'Duplicate', ''), ('EXTRACT', 'Extract', ''))
_session = {action: (0, None) for action in _ACTIONS.values()}


def _remember(action, separate):
    _session[action] = (_session[action][0] + 1, separate)


def saved_call(command):
    from .modeling_schema import NativeCall

    action = _ACTIONS.get(command)
    if action and _session[action][1] is not None:
        return NativeCall('mesh.axismeld_face_output', ('EDIT_MESH',), (('action', action),))
    return None


def _usable(context, operator, stamp):
    from . import component_duplicate, component_partition

    obj = context.edit_object
    duplicate = operator.action == 'DUPLICATE'
    if operator.separate:
        collection = obj.users_collection[0]
        if not collection.is_editable or collection.library or collection.override_library:
            operator.report({'WARNING'}, text(context, 'Use a writable local collection', '需要可写的本地集合'))
            return False
    if any(_tracked(obj)):
        prepare = component_duplicate.prepare if duplicate else component_partition.prepare
        if duplicate == operator.separate or not prepare(obj):
            operator.report({'WARNING'}, text(context, 'Cannot safely map component sets or face bookmarks',
                                               '无法安全映射组件集或面书签'))
            return False
    if duplicate and operator.separate and obj.data.has_custom_normals:
        operator.report({'WARNING'}, text(context, 'Use in-place duplication for custom normals',
                                           '自定义法线网格请用原位复制'))
        return False
    if not duplicate and not operator.separate and not stamp[8]:
        operator.report({'WARNING'}, text(context, 'Selection is already disconnected', '所选区域已断开'))
        return False
    return True


class MESH_OT_axismeld_face_output(bpy.types.Operator):
    """Only this step owns undo. A saved choice never authorizes a stale target."""
    bl_idname = 'mesh.axismeld_face_output'
    bl_label = 'Face Output Options'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=_ITEMS, options={'HIDDEN', 'SKIP_SAVE'})
    separate: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return allowed(context)

    def execute(self, context):
        explicit = self.properties.is_property_set('separate')
        if not explicit:
            saved = _session[self.action][1]
            if saved is None:
                return {'CANCELLED'}
            self.separate = saved
        stamp = _snapshot(context, self.action)
        if not stamp:
            self.report({'WARNING'}, text(context, 'Confirm the current face selection', '请重新确认当前面选择'))
            return {'CANCELLED'}
        if not _usable(context, self, stamp):
            return {'CANCELLED'}
        if self.action == 'DUPLICATE':
            result = (_new_object(context, self, context.edit_object) if self.separate else
                      bpy.ops.mesh.duplicate('EXEC_DEFAULT', False))
        elif self.separate:
            result = bpy.ops.mesh.separate('EXEC_DEFAULT', False, type='SELECTED')
        else:
            result = bpy.ops.mesh.split('EXEC_DEFAULT', False)
        if explicit and not any(stamp[9]) and result == {'FINISHED'} and not getattr(self, '_incomplete', False):
            _remember(self.action, self.separate)
        return result


class MESH_OT_axismeld_face_output_options(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_face_output_options'
    bl_label = 'Face Output Options'
    bl_options = {'INTERNAL'}

    action: EnumProperty(items=_ITEMS, options={'HIDDEN', 'SKIP_SAVE'})
    separate: BoolProperty(default=True, options={'SKIP_SAVE'})
    operation: EnumProperty(items=(('APPLY', 'Apply', ''), ('SAVE', 'Save', ''), ('RESET', 'Reset', '')),
                            options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._stamp = _snapshot(context, self.action)
        if not self._stamp:
            self.report({'WARNING'}, text(context, 'Use a visible face selection on one independent mesh. '
                                          'Extraction must leave faces behind.',
                                          '请在单个独立网格上选择可见面。提取后原件须有剩余面。'))
            return {'CANCELLED'}
        duplicate = self.action == 'DUPLICATE'
        self._version, saved = _session[self.action]
        if any(self._stamp[9]):
            self.separate = not duplicate
        elif saved is not None and not self.properties.is_property_set('separate'):
            self.separate = saved
        title = ('Duplicate Faces', '复制面') if duplicate else ('Extract Faces', '提取面')
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=text(context, *title), translate=False)

    def draw(self, context):
        layout = self.layout
        count = self._stamp[7]
        layout.label(text=text(context, f'{self._stamp[5]} · {count} selected faces',
                               f'{self._stamp[5]} · 已选 {count} 个面'), translate=False)
        restricted = any(self._stamp[9])
        choices = layout.row(align=True)
        choices.prop_enum(self, 'operation', 'APPLY', translate=False,
                          text=text(context, 'Apply', '执行') if restricted else
                          text(context, 'Apply and Remember', '执行并记住'))
        if not restricted:
            choices.prop_enum(self, 'operation', 'SAVE', text=text(context, 'Remember Only', '仅记住'),
                              translate=False)
        choices.prop_enum(self, 'operation', 'RESET', text=text(context, 'Reset', '重置'), translate=False)
        if self.operation == 'RESET':
            info = (('Restore in-place duplication. Leave geometry unchanged.', '恢复原位复制，不改变几何。')
                    if self.action == 'DUPLICATE' else
                    ('Restore extraction to a new object. Leave geometry unchanged.', '恢复分离至新物体，不改变几何。'))
            layout.label(text=text(context, *info), translate=False, icon='INFO')
            return
        row = layout.row()
        row.enabled = not restricted
        row.prop(self, 'separate', text=text(context, 'Separate into a new object', '分离为新物体'), translate=False)
        if restricted:
            layout.label(text=text(context, 'Output restricted to preserve component sets and face bookmarks.',
                                   '为保护组件集和面书签，已限定输出方式。'), translate=False, icon='INFO')
        else:
            layout.label(text=text(context, 'Remember for this command until reset or exit.',
                                   '仅此命令使用，重置或退出程序后失效。'), translate=False, icon='INFO')
        if self.action == 'DUPLICATE':
            info = (('Overlapping copy. Rendering off. Object sets are not inherited.',
                     '同位副本，不参与渲染，不继承物体组。') if self.separate else
                    ('Duplicate in place inside this mesh.', '在当前网格内原位复制。'))
        elif self.separate:
            info = ('Move selected faces to one new object.', '将所选面移入一个新物体。')
        else:
            info = ('Disconnect the selection inside this mesh.', '在当前网格内断开所选区域。')
        layout.label(text=text(context, *info), translate=False)

    def execute(self, context):
        from . import menubar_runtime

        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        source = menubar_runtime._from_token(context, stamp[0], True) if stamp else None
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                if self._version == _session[self.action][0] and stamp == _snapshot(ctx, self.action):
                    if self.operation == 'RESET':
                        _remember(self.action, None)
                        return {'FINISHED'}
                    if self.operation == 'SAVE':
                        if any(stamp[9]) or not _usable(ctx, self, stamp):
                            return {'CANCELLED'}
                        _remember(self.action, self.separate)
                        return {'FINISHED'}
                    return bpy.ops.mesh.axismeld_face_output('EXEC_DEFAULT', True, action=self.action,
                                                              separate=self.separate)
        self.report({'WARNING'}, text(context, 'Selection or settings changed. Reopen the options.',
                                      '选区或设置已变化，请重新打开选项。'))
        return {'CANCELLED'}


COMMAND_POLLS = {'mesh.duplicate_faces.options': allowed, 'mesh.extract_faces.options': allowed}
classes = (MESH_OT_axismeld_face_output, MESH_OT_axismeld_face_output_options,)
