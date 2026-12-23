# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed creation of a new light at the native object-add placement."""

from math import isfinite, pi, radians

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty
from bpy_extras.object_utils import add_object_align_init
from mathutils import Matrix

from . import menubar_runtime
from .custom_axis import text


_KINDS = {
    'SUN': ('Sun', 'Directional Light (Sun)', '定向光（太阳光）'),
    'POINT': ('Point', 'Point Light', '点光源'),
    'SPOT': ('Spot', 'Spot Light', '聚光灯'),
    'AREA': ('Area', 'Area Light', '区域光'),
}


def allowed(context):
    view = context.space_data
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view or view.use_local_collections or
            not view.show_object_viewport_light or not view.show_object_select_light or
            context.screen.is_animation_playing or not bpy.ops.object.light_add.poll()):
        return False
    layer = context.view_layer.active_layer_collection
    collection = context.collection
    edit = context.preferences.edit
    return bool(edit.use_global_undo and edit.undo_steps and collection and
                layer.collection == collection and layer.visible_get() and
                not collection.hide_select and not collection.hide_viewport and
                all(item.is_editable and not item.library and not item.override_library
                    for item in (context.scene, collection)))


def _snapshot(context, kind):
    if kind not in _KINDS or not allowed(context):
        return None
    collection = context.collection
    if collection != context.scene.collection and any(
            scene != context.scene and collection in tuple(scene.collection.children_recursive)
            for scene in bpy.data.scenes):
        return None
    matrix = add_object_align_init(context, None)
    if not all(isfinite(x) for row in matrix for x in row):
        return None
    active = context.view_layer.objects.active
    return (kind, context.engine, collection.session_uid, collection.name,
            context.view_layer.active_layer_collection.as_pointer(),
            active.session_uid if active else None,
            frozenset(obj.session_uid for obj in context.selected_objects),
            tuple(map(tuple, matrix)))


class OBJECT_OT_axismeld_create_light_options(bpy.types.Operator):
    bl_idname = 'object.axismeld_create_light_options'
    bl_label = 'Create Light Options'
    bl_options = {'INTERNAL', 'UNDO'}

    kind: EnumProperty(items=tuple((key, values[1], '') for key, values in _KINDS.items()),
                       options={'HIDDEN', 'SKIP_SAVE'})
    color: FloatVectorProperty(subtype='COLOR', size=3, min=0, max=1, default=(1, 1, 1),
                               options={'SKIP_SAVE'})
    strength: FloatProperty(default=1, min=0, soft_max=10, options={'SKIP_SAVE'})
    power: FloatProperty(default=10, min=0, soft_max=1000000, options={'SKIP_SAVE'})
    angle: FloatProperty(subtype='ANGLE', default=radians(0.526), min=0, max=pi,
                         options={'SKIP_SAVE'})
    radius: FloatProperty(subtype='DISTANCE', default=0.25, min=0, options={'SKIP_SAVE'})
    beam: FloatProperty(subtype='ANGLE', default=radians(45), min=radians(1), max=pi,
                        options={'SKIP_SAVE'})
    blend: FloatProperty(subtype='FACTOR', default=0.15, min=0, max=1, options={'SKIP_SAVE'})
    shape: EnumProperty(items=(('SQUARE', 'Square', ''), ('RECTANGLE', 'Rectangle', ''),
                               ('DISK', 'Disk', ''), ('ELLIPSE', 'Ellipse', '')),
                        options={'SKIP_SAVE'})
    size: FloatProperty(subtype='DISTANCE', default=1, min=1e-6, options={'SKIP_SAVE'})
    size_y: FloatProperty(subtype='DISTANCE', default=1, min=1e-6, options={'SKIP_SAVE'})
    custom_distance: BoolProperty(options={'SKIP_SAVE'})
    distance: FloatProperty(subtype='DISTANCE', default=40, min=1e-6, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return allowed(context)

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        self._stamp = _snapshot(context, self.kind)
        if not self._source or not self._stamp:
            self.report({'WARNING'}, text(context, 'Choose a local collection used only by this scene.',
                                          '请选择仅供当前场景使用的本地集合。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=370, title=text(context, *_KINDS[self.kind][1:]),
            confirm_text=text(context, 'Create', '创建'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._stamp[3], icon='OUTLINER_COLLECTION', translate=False)
        layout.use_property_split = True

        def field(key, en, zh):
            layout.prop(self, key, text=text(context, en, zh), translate=False)

        field('color', 'Color', '颜色')
        if self.kind == 'SUN':
            field('strength', 'Strength (W/m²)', '强度 (W/m²)')
            field('angle', 'Angular Diameter', '角直径')
            return
        if self.kind == 'SPOT':
            field('power', 'Power Before Cone (W)', '限制锥角前功率 (W)')
        else:
            field('power', 'Power (W)', '功率 (W)')
        if self.kind == 'AREA':
            field('shape', 'Shape', '形状')
            if self.shape in {'RECTANGLE', 'ELLIPSE'}:
                field('size', 'Size X', 'X 尺寸')
                field('size_y', 'Size Y', 'Y 尺寸')
            else:
                field('size', 'Size', '尺寸')
        else:
            field('radius', 'Light Radius', '光源半径')
            if self.kind == 'SPOT':
                field('beam', 'Beam Angle', '光束角')
                field('blend', 'Spot Blend', '边缘柔和度')
        if self._stamp[1] == 'BLENDER_EEVEE':
            field('custom_distance', 'Custom Attenuation', '自定义衰减距离')
            if self.custom_distance:
                field('distance', 'Cutoff Distance', '截止距离')

    def _configure(self, light):
        light.color = self.color
        light.energy = self.strength if self.kind == 'SUN' else self.power
        if self.kind == 'SUN':
            light.angle = self.angle
            return
        if self.kind == 'AREA':
            light.shape = self.shape
            light.size = self.size
            if self.shape in {'RECTANGLE', 'ELLIPSE'}:
                light.size_y = self.size_y
        else:
            light.shadow_soft_size = self.radius
            if self.kind == 'SPOT':
                light.spot_size = self.beam
                light.spot_blend = self.blend
        if self._stamp[1] == 'BLENDER_EEVEE' and self.custom_distance:
            light.cutoff_distance = self.distance
            light.use_custom_distance = True

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not owner:
            return {'CANCELLED'}
        self._source = ''
        with menubar_runtime._override(owner):
            ctx = bpy.context
            if _snapshot(ctx, self.kind) != self._stamp:
                self.report({'WARNING'}, text(ctx, 'Destination or placement changed. Reopen the options.',
                                              '目标集合、选择或放置位置已变更，请重新打开选项。'))
                return {'CANCELLED'}
            return self._create(ctx)

    def _create(self, context):
        layer = context.view_layer
        active = layer.objects.active
        selected = tuple(context.selected_objects)
        name = _KINDS[self.kind][0]
        obj = light = None
        try:
            light = bpy.data.lights.new(name, self.kind)
            self._configure(light)
            obj = bpy.data.objects.new(name, light)
            obj.matrix_world = Matrix(self._stamp[-1])
            context.collection.objects.link(obj)
            layer.update()
            if obj not in context.selectable_objects:
                raise ValueError(text(context, 'The new light is not selectable in this view.',
                                      '当前视图无法选择新灯光。'))
            obj.select_set(True, view_layer=layer)
            layer.objects.active = obj
            for old in selected:
                old.select_set(False, view_layer=layer)
        except Exception as error:
            try:
                if obj is not None:
                    bpy.data.objects.remove(obj, do_unlink=True)
                if light is not None and not light.users:
                    bpy.data.lights.remove(light)
                for old in selected:
                    old.select_set(True, view_layer=layer)
                layer.objects.active = active
            except Exception:
                self.report({'ERROR'}, text(context, 'Incomplete rollback. Undo this operation.',
                                            '回滚未完成，请撤销本次操作。'))
                return {'FINISHED'}
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {'object.create_light_' + kind.lower() + '.options': allowed for kind in _KINDS}
classes = (OBJECT_OT_axismeld_create_light_options,)
