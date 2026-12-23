# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Guard native data linking and offer confirmed, independent mesh replacements."""

import bpy
from bpy.props import EnumProperty

from .custom_axis import text


_DIRECT_TYPES = {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META', 'LATTICE'}
# No cached binding or required input object. External users are checked separately.
_STATIC = {'SUBSURF', 'TRIANGULATE', 'EDGE_SPLIT', 'SOLIDIFY', 'WIREFRAME', 'SMOOTH',
           'WEIGHTED_NORMAL', 'DECIMATE', 'REMESH', 'WELD'}


def _plain(obj, direct):
    data = obj.data
    if (not data or obj.mode != 'OBJECT' or obj.hide_select or obj.is_property_readonly('data') or
            getattr(data, 'is_editmode', False) or getattr(data, 'shape_keys', None) or
            obj.vertex_groups or obj.constraints or obj.rigid_body or obj.rigid_body_constraint or
            obj.instance_type != 'NONE' or (obj.parent and obj.parent_type != 'OBJECT') or
            getattr(obj, 'axismeld_component_sets', '') or getattr(obj, 'axismeld_face_bookmarks', '') or
            '_axismeld_source_v1' in obj or
            any(not block.is_editable or block.library or block.override_library or
                block.animation_data or block.is_evaluated for block in (obj, data))):
        return False
    if not direct:
        return not obj.modifiers and bool(data.vertices) and data.users == 1
    return all(mod.type in _STATIC and not getattr(mod, 'vertex_group', '') for mod in obj.modifiers)


def allowed(context, *, direct=False):
    """Menu check. Defer reverse references and per-layer scans until invocation."""
    scene, source = context.scene, context.active_object
    if (context.mode != 'OBJECT' or not scene or not scene.is_editable or scene.override_library or
            not source or source.type not in _DIRECT_TYPES or (context.screen and context.screen.is_animation_playing)):
        return False
    if not direct:
        undo = context.preferences.edit
        if (source.type != 'MESH' or getattr(context.space_data, 'type', '') != 'VIEW_3D' or
                not undo.use_global_undo or not undo.undo_steps):
            return False
    selected = context.selected_objects
    return (len(selected) > 1 and source in selected and
            all(obj.type == source.type and _plain(obj, direct) and
                (obj.data == source.data or obj.data.users == 1) for obj in selected) and
            any(obj.data != source.data for obj in selected))


def ready(context, *, direct=False):
    """Run immediately before assigning data, including native Link Object Data."""
    if not allowed(context, direct=direct):
        return False
    layer = context.view_layer
    objects = set(context.selected_objects)
    if (objects != set(context.selected_editable_objects) or
            objects != {ob for ob in layer.objects if ob.select_get(view_layer=layer)}):
        return False
    users = bpy.data.user_map(subset=objects | {obj.data for obj in objects})
    for obj in objects:
        data = obj.data
        if (tuple(obj.users_scene) != (context.scene,) or
                not obj.visible_get(view_layer=layer, viewport=context.space_data) or
                any(slot.link != 'DATA' for slot in obj.material_slots) or
                any(attr.name.startswith('.axm_') for attr in getattr(data, 'attributes', ()))):
            return False
        if any(user not in objects or user.data != data for user in users[data]):
            return False
        # Ordinary object parenting follows the unchanged Object transform. Vertex
        # parenting, curve paths, tracking, and other dependencies must not slip through.
        for user in users[obj] - set(obj.users_collection) - {context.scene}:
            if (obj.type != 'MESH' or not isinstance(user, bpy.types.Object) or
                    user.parent != obj or user.parent_type != 'OBJECT' or user.user_of_id(obj) != 1):
                return False
    return not any(obj in objects for inst in bpy.data.objects if inst.instance_collection
                   for obj in inst.instance_collection.all_objects)


def _snapshot(context):
    from .menubar_runtime import source_token

    token = source_token(context)
    if not token or not ready(context):
        return None
    rows = []
    for obj in context.selected_objects:
        mesh = obj.data
        rows.append((obj.session_uid, obj.name, mesh.session_uid, mesh.name,
                     obj.parent.session_uid if obj.parent else 0, tuple(map(tuple, obj.matrix_world)),
                     len(mesh.vertices), len(mesh.edges), len(mesh.polygons), obj.active_material_index,
                     tuple(ma.session_uid if ma else 0 for ma in mesh.materials),
                     tuple((attr.name, attr.domain, attr.data_type) for attr in mesh.attributes)))
    return token, context.active_object.session_uid, tuple(sorted(rows))


def _replace(context, op):
    source = context.active_object
    targets = [obj for obj in context.selected_objects if obj != source]
    original = [(obj, obj.data, obj.active_material_index) for obj in targets]
    copies, plan, written = [], [], []
    try:
        for obj, old, index in original:
            data = source.data
            if op.copy_mode == 'COPY':
                data = data.copy()
                copies.append(data)
            plan.append((obj, old, index, data))
        for obj, old, index, data in plan:
            written.append((obj, old, index, data))
            obj.data = data
        context.view_layer.update()
        if any(obj.data != data for obj, _, _, data in plan):
            raise RuntimeError('Object data assignment failed')
    except Exception:
        restored = True
        for obj, old, index, data in reversed(written):
            try:
                if obj.data == data:
                    obj.data = old
                if obj.data == old and obj.active_material_index != index:
                    obj.active_material_index = index
                if obj.data != old or obj.active_material_index != index:
                    restored = False
            except Exception:
                restored = False
        for mesh in copies:
            try:
                if not mesh.users:
                    bpy.data.meshes.remove(mesh, do_unlink=False)
                else:
                    restored = False
            except Exception:
                restored = False
        if not restored:
            op.report({'ERROR'}, text(context, 'Incomplete rollback. Undo this operation.',
                                      '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        op.report({'WARNING'}, text(context, 'Could not replace mesh data. Original data restored.',
                                    '无法替换网格，原数据已恢复。'))
        return {'CANCELLED'}
    return {'FINISHED'}


class OBJECT_OT_axismeld_replace_options(bpy.types.Operator):
    bl_idname = 'object.axismeld_replace_options'
    bl_label = 'Replace Object Data Options'
    bl_options = {'INTERNAL', 'UNDO'}

    copy_mode: EnumProperty(items=(('COPY', 'Copy', ''), ('LINK', 'Instance', '')),
                            default='COPY', options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._stamp = _snapshot(context)
        if not self._stamp:
            self.report({'WARNING'}, text(context, 'Use independent static meshes without bindings or object materials',
                                          '请使用无绑定、无物体级材质的独立静态网格'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=510, title=text(context, 'Replace Object Data Options', '替换物体数据选项'),
            translate=False, confirm_text=text(context, 'Replace', '替换'))

    def draw(self, context):
        layout = self.layout
        _, active, rows = self._stamp
        name = next(row[1] for row in rows if row[0] == active)
        layout.label(text=text(context, f'Keep source: {name}   ·   Targets: {len(rows) - 1}',
                               f'保留源物体 {name}   ·   目标 {len(rows) - 1} 个'), translate=False)
        buttons = layout.row(align=True)
        buttons.prop_enum(self, 'copy_mode', 'COPY', text=text(context, 'Independent Meshes', '独立网格'),
                          translate=False)
        buttons.prop_enum(self, 'copy_mode', 'LINK', text=text(context, 'Link to Source Mesh', '链接源网格'),
                          translate=False)
        layout.label(text=text(context, 'Keep target objects, transforms and hierarchy.',
                               '保留目标物体、变换与层级。'), translate=False)
        layout.label(text=text(context, 'Replace geometry, attributes and slots. Source materials stay shared.',
                               '替换几何、属性和材质槽。两种方式都与源共用材质。'), translate=False)
        if self.copy_mode == 'LINK':
            layout.label(text=text(context, 'Editing any linked mesh also changes the source.',
                                   '编辑任一链接网格也会改变源网格。'), translate=False, icon='INFO')
        layout.label(text=text(context, 'Old meshes may be lost when reopening. Save a copy first if needed.',
                               '原网格在重新打开后可能丢失，如需保留请先另存。'), translate=False, icon='ERROR')

    def execute(self, context):
        from . import menubar_runtime

        stamp = getattr(self, '_stamp', None)
        source = menubar_runtime._from_token(context, stamp[0], True) if stamp else None
        if source:
            with menubar_runtime._override(source):
                if _snapshot(bpy.context) == stamp:
                    return _replace(bpy.context, self)
        self.report({'WARNING'}, text(context, 'Selection or data changed. Confirm again.',
                                      '选择或数据已变，请重新确认。'))
        return {'CANCELLED'}


COMMAND_POLLS = {'object.replace_data.options': allowed}
classes = (OBJECT_OT_axismeld_replace_options,)
