# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Choose the survivor before a single native mesh Join."""

from math import isfinite

import bpy
from bpy.props import EnumProperty, StringProperty

from . import popup_choices
from .custom_axis import text


def allowed(context):
    view = context.space_data
    undo = context.preferences.edit
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            not context.scene or not context.scene.is_editable or context.scene.override_library or
            context.screen.is_animation_playing or not undo.use_global_undo or not undo.undo_steps):
        return False
    objects = context.selected_objects
    return (len(objects) >= 2 and context.active_object in objects and
            all(obj.type == 'MESH' and obj.mode == 'OBJECT' and not obj.hide_select and
                not obj.modifiers and not obj.constraints and obj.instance_type == 'NONE' and
                not obj.rigid_body and not obj.rigid_body_constraint and
                (not obj.parent or obj.parent_type == 'OBJECT') and
                obj.data.users == 1 and obj.data.vertices and not obj.data.is_editmode and
                not obj.data.shape_keys and obj.visible_get(view_layer=context.view_layer, viewport=view) and
                all(block.is_editable and not block.is_evaluated and not block.library and
                    not block.override_library and not block.animation_data for block in (obj, obj.data))
                for obj in objects))


def _stamp(context):
    from .menubar_runtime import source_token

    token = source_token(context)
    if not token or not allowed(context):
        return None
    objects = set(context.selected_objects)
    layer = context.view_layer
    if (objects != set(context.selected_editable_objects) or
            objects != {obj for obj in layer.objects if obj.select_get(view_layer=layer)} or
            any(obj in objects for inst in bpy.data.objects if inst.instance_collection
                for obj in inst.instance_collection.all_objects)):
        return None

    users = bpy.data.user_map(subset=objects | {obj.data for obj in objects})
    attributes, weights, materials, rows = {}, {}, set(), []
    totals = [0] * 4
    for obj in objects:
        mesh = obj.data
        collections = obj.users_collection
        matrix = tuple(map(tuple, obj.matrix_world))
        if (len(collections) != 1 or not collections[0].is_editable or collections[0].override_library or
                tuple(obj.users_scene) != (context.scene,) or users[mesh] - {obj} or
                users[obj] - set(collections) - {context.scene} or
                not all(isfinite(x) for row in matrix for x in row) or
                abs(obj.matrix_world.determinant()) <= 1e-12 or
                any(slot.link != 'DATA' for slot in obj.material_slots)):
            return None
        sizes = len(mesh.vertices), len(mesh.edges), len(mesh.polygons), len(mesh.loops)
        for i, n in enumerate(sizes):
            totals[i] += n
        slots = tuple(mat.session_uid if mat else 0 for mat in mesh.materials)
        materials.update(slots or (0,))
        attrs = tuple((attr.name, attr.domain, attr.data_type) for attr in mesh.attributes)
        for name, domain, kind in attrs:
            if kind == 'STRING' or attributes.setdefault(name, (domain, kind)) != (domain, kind):
                return None
        groups = tuple((group.name, group.lock_weight) for group in obj.vertex_groups)
        for name, locked in groups:
            if weights.setdefault(name, locked) != locked:
                return None
        directories = tuple(getattr(obj, key, '') for key in (
            'axismeld_component_sets', 'axismeld_face_bookmarks', 'axismeld_quick_members', 'axismeld_isolate_tags'))
        rows.append((obj.session_uid, obj.name, mesh.session_uid, sizes, collections[0].session_uid,
                     obj.parent.session_uid if obj.parent else 0, matrix, slots, attrs, groups, directories,
                     tuple(obj.keys()), tuple(mesh.keys())))
    # mesh_join.cc skips generic attributes named after any deform group.
    if (attributes.keys() & weights.keys() or len(materials) > 32766 or max(totals) > 2**31 - 1 or
            sum(spec == ('CORNER', 'FLOAT2') for spec in attributes.values()) > 8):
        return None
    return token, context.active_object.session_uid, tuple(sorted(rows))


class MESH_OT_axismeld_combine_options(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_combine_options'
    bl_label = 'Combine Mesh Options'
    bl_options = {'INTERNAL', 'UNDO'}

    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: EnumProperty(items=popup_choices.items('target'), options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._stamp = _stamp(context)
        if not self._stamp:
            self.report({'WARNING'}, text(context, 'Use visible independent static meshes. Check dependencies, '
                                          'shared data, attributes and vertex group names.',
                                          '请选择可见的独立静态网格，检查外部依赖、共享数据、属性和顶点组重名。'))
            return {'CANCELLED'}
        _, active, rows = self._stamp
        protected = [row[0] for row in rows if row[-2] or row[-1]]
        if len(protected) > 1:
            self.report({'WARNING'}, text(context, 'Multiple inputs have custom properties that Join cannot retain.',
                                          '多个输入含有无法同时保留的自定义属性。'))
            return {'CANCELLED'}
        self._choices = tuple((str(row[0]), row[1], '') for row in rows if not protected or row[0] in protected)
        popup_choices.bind(self, target=self._choices)
        self.target = str(protected[0] if protected else active)
        return context.window_manager.invoke_props_dialog(
            self, width=490, title=text(context, 'Combine Mesh Options', '合并网格选项'),
            translate=False, confirm_text=text(context, 'Combine', '合并'))

    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'target', text=text(context, 'Keep Object and Pivot', '保留物体及枢轴'), translate=False)
        if len(self._choices) == 1:
            layout.label(text=text(context, 'Keep this object to preserve custom properties.',
                                   '保留该物体以保护自定义属性。'), translate=False, icon='INFO')
        count = len(self._stamp[2]) - 1
        layout.label(text=text(context, f'Join and remove {count} other selected objects.',
                               f'合入并移除其余 {count} 个选中物体。'), translate=False, icon='ERROR')
        layout.label(text=text(context, 'Object sets retain surviving members only. Vertices are not welded.',
                               '物体组只保留存续成员。顶点不焊接。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime

        stamp = getattr(self, '_stamp', None)
        source = menubar_runtime._from_token(context, stamp[0], True) if stamp else None
        if source:
            with menubar_runtime._override(source):
                if stamp == _stamp(bpy.context) and self.target in {item[0] for item in self._choices}:
                    return self._join(bpy.context)
        self.report({'WARNING'}, text(context, 'Selection or inputs changed. Confirm again.',
                                      '选择或输入已变化，请重新确认。'))
        return {'CANCELLED'}

    def _join(self, context):
        layer = context.view_layer
        original = layer.objects.active
        target = next(obj for obj in context.selected_objects if str(obj.session_uid) == self.target)
        try:
            layer.objects.active = target
            expected = (self._stamp[0], target.session_uid, self._stamp[2])
            if context.active_object != target or _stamp(context) != expected or not bpy.ops.object.join.poll():
                raise RuntimeError(text(context, 'Cannot activate the chosen target', '无法激活所选目标'))
            # Let the editor own the exact ordering and the component/whole-object commit.
            if 'FINISHED' in bpy.ops.object.join('EXEC_DEFAULT', False):
                return {'FINISHED'}
            reason = text(context, 'Native Join cancelled', '原生合并已取消')
        except (RuntimeError, ReferenceError, ValueError, TypeError) as error:
            reason = str(error)
        try:
            # An operator may already have deleted the previous active ID. Never
            # access it before establishing that every original input still exists.
            current = {ob.session_uid for ob in layer.objects}
            if all(row[0] in current for row in self._stamp[2]):
                layer.objects.active = original
                if self._stamp == _stamp(context):
                    self.report({'WARNING'}, reason)
                    return {'CANCELLED'}
        except (RuntimeError, ReferenceError, ValueError, TypeError):
            pass
        self.report({'ERROR'}, text(context, 'Join state changed. Undo this operation.',
                                    '合并状态已改变，请撤销本次操作。'))
        return {'FINISHED'}


COMMAND_POLLS = {'mesh.combine_objects.options': allowed}
classes = (MESH_OT_axismeld_combine_options,)
