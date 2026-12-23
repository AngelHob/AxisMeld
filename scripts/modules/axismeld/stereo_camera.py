# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native cameras for an already configured Stereo 3D project."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty

from . import create_camera
from .custom_axis import text

KEY = 'create.stereo_camera'
GROUP = 'create.multi_stereo_rig'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ArithmeticError, ValueError)


def available(context, key=KEY):
    try:
        render = context.scene.render
        if not render.use_multiview or render.views_format != 'STEREO_3D':
            return False, "Enable Multi-View with Stereo 3D in Output Properties first"
        if (key in {KEY, GROUP} and create_camera._allowed(context, key == GROUP) and
                context.window.scene == context.scene and context.window.view_layer == context.view_layer and
                context.area.spaces.active == context.space_data and
                context.view_layer.active_layer_collection.visible_get() and
                not context.window_manager.is_interface_locked and not context.screen.is_animation_playing):
            return True, ""
    except _ERRORS:
        pass
    if key == GROUP:
        return False, "Use Object Mode with cameras and empties visible and selectable in a writable collection"
    return False, "Use Object Mode and a visible, writable camera collection in a 3D Viewport"


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_stereo_camera('INVOKE_DEFAULT', True, group=key == GROUP)


def snapshot(context, key=KEY):
    if not available(context, key)[0]:
        return None
    source = create_camera._source(context, 'CAMERA')
    if not source:
        return None
    return (source, key, context.screen.session_uid, context.region_data.as_pointer(),
            getattr(context.scene.camera, 'session_uid', None),
            getattr(context.space_data.camera, 'session_uid', None),
            getattr(context.view_layer.objects.active, 'session_uid', None),
            frozenset(obj.session_uid for obj in context.selected_objects))


def after_release(context, key):
    from bl_ui import space_axismeld_dock
    from . import menubar_actions, window_stereo

    editor = key in menubar_actions.STEREO_EDITS
    identify = window_stereo.target if editor else snapshot
    open_popup = window_stereo.run if editor else run
    origin = identify(context, key)
    if not origin:
        return {'CANCELLED'}

    def submitted(ctx, _token):
        if identify(ctx, key) != origin:
            return {'CANCELLED'}
        return open_popup(ctx, key)

    return space_axismeld_dock._after_hotbox_release(context, submitted, defer=True)


def _create(context, op):
    location = context.scene.cursor.location.copy()
    rotation = context.region_data.view_rotation.copy()
    if not all(map(isfinite, (*location, *rotation, op.lens, op.separation, op.distance))):
        op.report({'WARNING'}, text(context, "Invalid camera parameters.", "摄影机参数无效。"))
        return {'CANCELLED'}

    if op.group:
        if not (isfinite(op.near_distance) and isfinite(op.far_distance) and
                0 < op.near_distance < op.distance < op.far_distance):
            op.report({'WARNING'}, text(context, "Require 0 < Near < Mid < Far.",
                                        "会聚距离须满足 0 < 近 < 中 < 远。"))
            return {'CANCELLED'}
        shots = (("Stereo Near", op.near_distance), ("Stereo Mid", op.distance),
                 ("Stereo Far", op.far_distance))
    else:
        shots = (("Stereo Camera", op.distance),)

    objects, cameras = [], []
    try:
        parent = None
        if op.group:
            parent = bpy.data.objects.new("Stereo Camera Group", None)
            objects.append(parent)
            parent.location = location
            parent.rotation_euler = rotation.to_euler()
            context.collection.objects.link(parent)
        for name, distance in shots:
            data = bpy.data.cameras.new(name)
            cameras.append(data)
            data.type = 'PERSP'
            data.lens = op.lens
            stereo = data.stereo
            stereo.use_spherical_stereo = False
            stereo.pivot = 'CENTER' if op.group else op.pivot
            stereo.interocular_distance = op.separation
            stereo.convergence_mode = 'OFFAXIS' if op.group else op.convergence
            if stereo.convergence_mode != 'PARALLEL':
                stereo.convergence_distance = distance

            camera = bpy.data.objects.new(data.name, data)
            objects.append(camera)
            if parent is not None:
                camera.parent = parent
            else:
                camera.location = location
                camera.rotation_euler = rotation.to_euler()
            context.collection.objects.link(camera)
        if op.group:
            near, mid, far = (data.stereo.convergence_distance for data in cameras)
            if not 0 < near < mid < far:
                raise ValueError(text(context, "Convergence distances overlap after clamping.",
                                      "会聚距离超出可用范围，无法区分近中远。"))
        context.view_layer.update()
        selectable = set(context.selectable_objects)
        if any(obj not in selectable or
               not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)
               for obj in objects):
            raise RuntimeError(text(context, "A new camera or controller would be hidden or unselectable.",
                                    "新摄影机或控制器会被隐藏或禁止选择。"))
    except _ERRORS as exc:
        for obj in reversed(objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        for data in cameras:
            if not data.users:
                bpy.data.cameras.remove(data)
        op.report({'WARNING'}, str(exc))
        return {'CANCELLED'}
    return {'FINISHED'}


class OBJECT_OT_axismeld_stereo_camera(bpy.types.Operator):
    bl_idname = 'object.axismeld_stereo_camera'
    bl_label = "Create Stereo Camera"
    bl_options = {'UNDO'}

    group: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    near_distance: FloatProperty(default=1.0, min=0.00001, soft_max=10, subtype='DISTANCE',
                                 options={'SKIP_SAVE'})
    far_distance: FloatProperty(default=6.0, min=0.00001, soft_max=50, subtype='DISTANCE',
                                options={'SKIP_SAVE'})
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
        self._origin = snapshot(context, GROUP if self.group else KEY)
        if not self._origin:
            return {'CANCELLED'}
        title = (text(context, "Near/Mid/Far Stereo Camera Group", "近中远立体摄影机组") if self.group
                 else text(context, "Create Stereo Camera", "创建立体摄影机"))
        return context.window_manager.invoke_props_dialog(
            self, width=450 if self.group else 400, title=title, translate=False)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        fields = (('lens', "Focal Length (mm)", "焦距（毫米）"),
                  ('separation', "Interocular Distance", "双眼间距"))
        if self.group:
            fields += (('near_distance', "Near Convergence", "近景会聚距离"),
                       ('distance', "Mid Convergence", "中景会聚距离"),
                       ('far_distance', "Far Convergence", "远景会聚距离"))
        else:
            fields += (('convergence', "Convergence Mode", "会聚方式"),
                       ('distance', "Convergence Distance", "会聚距离"),
                       ('pivot', "Pivot", "枢轴"))
        for prop, en, zh in fields:
            row = layout.row()
            row.active = self.group or prop != 'distance' or self.convergence != 'PARALLEL'
            row.prop(self, prop, text=text(context, en, zh), translate=False)
        if self.group:
            layout.label(text=text(context, "Three off-axis cameras at the cursor share one Empty.",
                                   "在游标处创建三台离轴立体摄影机，共用一个空物体父级。"),
                         translate=False, icon='INFO')
            layout.label(text=text(context, "Choose each in the Outliner. No layer compositing.",
                                   "请在大纲中分别选择摄影机，不自动分层合成。"), translate=False)
        else:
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
                if snapshot(bpy.context, GROUP if self.group else KEY) == origin:
                    return _create(bpy.context, self)
        self.report({'WARNING'}, text(context, "Stereo settings, source view or selection changed.",
                                      "立体设置、来源视图或选择已改变。"))
        return {'CANCELLED'}


classes = (OBJECT_OT_axismeld_stereo_camera,)
