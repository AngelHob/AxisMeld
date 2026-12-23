# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Attach a native, editable text label to a geometry object's bounding-box center."""

from math import isfinite

import bpy
from bpy.props import StringProperty
from mathutils import Vector

from .set_management import writable


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _target(context):
    view, col, obj = context.space_data, context.collection, context.active_object
    if (context.mode == 'OBJECT' and getattr(view, 'type', '') == 'VIEW_3D' and context.region_data
            and view.local_view is None and not view.use_local_collections
            and context.preferences.edit.use_global_undo and context.preferences.edit.undo_steps
            and view.show_object_viewport_font and view.show_object_select_font
            and view.show_object_viewport_empty and view.show_object_select_empty
            and col and writable(context.scene) and writable(col) and not col.hide_select
            and not col.hide_viewport and (col == context.scene.collection or context.layer_collection.is_visible)
            and obj and obj.type in {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}
            and writable(obj) and not obj.hide_select and tuple(context.selected_objects) == (obj,)
            and obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return obj
    return None


def _snapshot(context):
    from .menubar_runtime import source_token

    obj = _target(context)
    token = source_token(context)
    if not obj or not token:
        return None
    matrix = obj.matrix_world.copy()
    rotation = context.region_data.view_rotation.copy()
    corners = [matrix @ Vector(point) for point in obj.bound_box]
    center = sum(corners, Vector((0, 0, 0))) / 8
    radius = max((point - center).length for point in corners)
    if not isfinite(radius) or radius < 1e-6:
        return None
    try:
        inverse = matrix.inverted()
    except ValueError:
        return None
    if not all(isfinite(v) for row in inverse for v in row):
        return None
    stamp = (token, context.collection.session_uid, obj.session_uid, obj.data.session_uid, obj.name,
             tuple(tuple(row) for row in matrix), tuple(map(tuple, corners)), tuple(rotation))
    return stamp, obj, center, radius, rotation, inverse


class VIEW3D_OT_axismeld_m3_object_annotation(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_m3_object_annotation'
    bl_label = 'Annotation...'
    bl_options = {'INTERNAL', 'UNDO'}

    body: StringProperty(maxlen=256, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _target(context) is not None

    def invoke(self, context, _event):
        state = _snapshot(context)
        if not state:
            self.report({'WARNING'}, _text(context, 'Choose geometry with nonzero bounds and scale',
                                          '请选择包围盒和缩放有效的几何物体'))
            return {'CANCELLED'}
        self._stamp = state[0]
        self.body = ''
        return context.window_manager.invoke_props_dialog(
            self, width=430, title=_text(context, 'Object Annotation', '物体标注'), translate=False)

    def draw(self, context):
        self.layout.label(text=_text(context, 'Attach to    ', '附着到    ') + self._stamp[4], translate=False)
        self.layout.prop(self, 'body', text=_text(context, 'Text', '文字'), translate=False)
        self.layout.label(text=_text(context, 'Editable text faces this view at creation. Excluded from rendering.',
                                     '文字可编辑，创建时朝向当前视图，不参与渲染。'), translate=False)
        overlay = context.space_data.overlay
        if not overlay.show_overlays or not overlay.show_relationship_lines:
            self.layout.label(text=_text(context, 'Leader hidden. Enable Overlays and Relationship Lines.',
                                         '引线已隐藏。可开启叠加层和关系线。'), icon='INFO', translate=False)

    def execute(self, context):
        if not self.body.strip() or not self.body.isprintable():
            self.report({'WARNING'}, _text(context, 'Enter one line of text', '请输入一行文字'))
            return {'CANCELLED'}
        state = _snapshot(context)
        if not state or state[0] != getattr(self, '_stamp', None):
            self.report({'WARNING'}, _text(context, 'Target or view changed. Reopen Annotation.',
                                          '目标或视图已改变，请重新打开标注。'))
            return {'CANCELLED'}
        _, target, center, radius, rotation, inverse = state
        layer, col = context.view_layer, context.collection
        anchor = label = data = None
        try:
            anchor = bpy.data.objects.new('Annotation Anchor', None)
            anchor.empty_display_type = 'PLAIN_AXES'
            anchor.empty_display_size = radius * 0.05
            anchor.parent = target
            anchor.matrix_parent_inverse = inverse
            anchor.location = center
            data = bpy.data.curves.new('Annotation', 'FONT')
            data.body = self.body
            data.size = radius * 0.12
            label = bpy.data.objects.new('Annotation', data)
            label.parent = anchor
            label.location = rotation @ Vector((0.85 * radius, 0.85 * radius, 0))
            label.rotation_mode = 'QUATERNION'
            label.rotation_quaternion = rotation
            label.show_in_front = True
            for item in (anchor, label):
                item.hide_render = True
                col.objects.link(item)
            layer.update()
            for item in (anchor, label):
                if (tuple(item.users_scene) != (context.scene,) or
                        not item.visible_get(view_layer=layer, viewport=context.space_data)):
                    raise ValueError('Cannot use the destination collection')
            target.select_set(False, view_layer=layer)
            label.select_set(True, view_layer=layer)
            layer.objects.active = label
            if layer.objects.active != label or not label.select_get(view_layer=layer):
                raise ValueError('Cannot select the new annotation')
        except Exception as error:
            try:
                for item in (label, anchor):
                    if item is not None:
                        bpy.data.objects.remove(item, do_unlink=True)
                if data is not None and not data.users:
                    bpy.data.curves.remove(data)
                layer.update()
                target.select_set(True, view_layer=layer)
                layer.objects.active = target
            except Exception as cleanup:
                self.report({'WARNING'}, _text(context, 'Cleanup incomplete. Use Undo. ',
                                              '清理未完成，请撤销。') + str(cleanup))
                return {'FINISHED'}
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}
