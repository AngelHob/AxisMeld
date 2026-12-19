# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One native perspective camera for an already configured Stereo 3D project."""

from math import isfinite

import bpy
from bpy.props import EnumProperty, FloatProperty

from . import create_camera
from .custom_axis import text

KEY = 'create.stereo_camera'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ArithmeticError, ValueError)


def available(context, key=KEY):
    try:
        render = context.scene.render
        if not render.use_multiview or render.views_format != 'STEREO_3D':
            return False, "Enable Multi-View with Stereo 3D in Output Properties first"
        if (key == KEY and create_camera._allowed(context, False) and
                context.window.scene == context.scene and context.window.view_layer == context.view_layer and
                context.area.spaces.active == context.space_data and
                context.view_layer.active_layer_collection.visible_get() and
                not context.window_manager.is_interface_locked and not context.screen.is_animation_playing):
            return True, ""
    except _ERRORS:
        pass
    return False, "Use Object Mode and a visible, writable camera collection in a 3D Viewport"


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.axismeld.stereo_camera('INVOKE_DEFAULT', True)


def snapshot(context):
    if not available(context)[0]:
        return None
    source = create_camera._source(context, 'CAMERA')
    if not source:
        return None
    return (source, context.screen.session_uid, context.region_data.as_pointer(),
            getattr(context.scene.camera, 'session_uid', None),
            getattr(context.space_data.camera, 'session_uid', None),
            getattr(context.view_layer.objects.active, 'session_uid', None),
            frozenset(obj.session_uid for obj in context.selected_objects))


def _create(context, op):
    location = context.scene.cursor.location.copy()
    rotation = context.region_data.view_rotation.copy()
    if not all(map(isfinite, (*location, *rotation, op.lens, op.separation, op.distance))):
        op.report({'WARNING'}, text(context, "Invalid camera parameters.", "摄影机参数无效。"))
        return {'CANCELLED'}

    camera = data = None
    try:
        data = bpy.data.cameras.new("Stereo Camera")
        data.type = 'PERSP'
        data.lens = op.lens
        stereo = data.stereo
        stereo.use_spherical_stereo = False
        stereo.pivot = op.pivot
        stereo.interocular_distance = op.separation
        stereo.convergence_mode = op.convergence
        if op.convergence != 'PARALLEL':
            stereo.convergence_distance = op.distance

        camera = bpy.data.objects.new(data.name, data)
        camera.location = location
        camera.rotation_euler = rotation.to_euler()
        context.collection.objects.link(camera)
        context.view_layer.update()
        if (not camera.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                camera not in context.selectable_objects):
            raise RuntimeError(text(context, "The camera would be hidden or unselectable.",
                                    "摄影机会被隐藏或禁止选择。"))
    except _ERRORS as exc:
        if camera is not None:
            bpy.data.objects.remove(camera, do_unlink=True)
        if data is not None and not data.users:
            bpy.data.cameras.remove(data)
        op.report({'WARNING'}, str(exc))
        return {'CANCELLED'}
    return {'FINISHED'}


class AXISMELD_OT_stereo_camera(bpy.types.Operator):
    bl_idname = 'axismeld.stereo_camera'
    bl_label = "Create Stereo Camera"
    bl_options = {'UNDO'}

    lens: FloatProperty(default=50, min=1, soft_max=5000, options={'SKIP_SAVE'})
    separation: FloatProperty(default=0.065, min=0.00001, soft_max=1, precision=4,
                              subtype='DISTANCE', options={'SKIP_SAVE'})
    convergence: EnumProperty(items=(('OFFAXIS', "Off-Axis", ""), ('PARALLEL', "Parallel", ""),
                                     ('TOE', "Toe-in", "")), default='OFFAXIS', options={'SKIP_SAVE'})
    distance: FloatProperty(default=1.95, min=0.00001, soft_max=15, subtype='DISTANCE',
                            options={'SKIP_SAVE'})
    pivot: EnumProperty(items=(('LEFT', "Left", ""), ('CENTER', "Center", ""), ('RIGHT', "Right", "")),
                        default='CENTER', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def invoke(self, context, event):
        self._origin = snapshot(context)
        if not self._origin:
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=400, title=text(context, "Create Stereo Camera", "创建立体摄影机"), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        for prop, en, zh in (('lens', "Focal Length (mm)", "焦距（毫米）"),
                             ('separation', "Interocular Distance", "双眼间距"),
                             ('convergence', "Convergence Mode", "会聚方式"),
                             ('distance', "Convergence Distance", "会聚距离"),
                             ('pivot', "Pivot", "枢轴")):
            row = layout.row()
            row.active = prop != 'distance' or self.convergence != 'PARALLEL'
            row.prop(self, prop, text=text(context, en, zh), translate=False)
        layout.label(text=text(context, "One perspective camera at the cursor, facing along the view.",
                               "在游标处按视图方向创建一台透视摄影机。"), translate=False, icon='INFO')
        layout.label(text=text(context, "Keep selection, view, render camera and output settings.",
                               "保留选择、视图、渲染摄影机和输出设置。"), translate=False)

    def execute(self, context):
        from . import menubar_runtime

        origin = getattr(self, '_origin', None)
        self._origin = None
        source = origin and menubar_runtime._from_token(context, origin[0][0], True)
        if source:
            with menubar_runtime._override(source):
                if snapshot(bpy.context) == origin:
                    return _create(bpy.context, self)
        self.report({'WARNING'}, text(context, "Stereo settings, source view or selection changed.",
                                      "立体设置、来源视图或选择已改变。"))
        return {'CANCELLED'}


classes = (AXISMELD_OT_stereo_camera,)
