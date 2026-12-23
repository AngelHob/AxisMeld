# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Single navigation steps, continuous angle tools and global Walk preferences."""

from math import isfinite, pi

from . import viewport_actions
from .custom_axis import text

ROWS = viewport_actions.NAVIGATION_OPTIONS
_WALK = 'view.walk.options'
_WALK_PANEL = 'VIEW3D_PT_axismeld_walk_preferences'
_ANGLES = {
    'view.azimuth_elevation': ('Azimuth / Elevation', '方位 / 仰角'),
    'view.yaw_pitch': ('Yaw / Pitch', '偏航 / 俯仰'),
}
_TITLES = {
    'view.tumble': ('Orbit Once', '单次环绕'),
    'view.roll': ('Roll Once', '单次滚转'),
    'view.track': ('Pan One Step', '平移一步'),
    'view.dolly': ('Dolly One Step', '推拉一步'),
    'view.zoom_box': ('Zoom to Center Box Once', '单次中心框缩放'),
}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def available(context, command):
    if command not in ROWS:
        return False, 'Unknown AxisMeld command'
    return viewport_actions.available(context, command.removesuffix('.options'))


def run(context, command):
    import bpy
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.view3d.axismeld_navigation_options('INVOKE_DEFAULT', False, command=command)


def _source(context):
    from . import menubar_runtime, view_bookmarks
    token = menubar_runtime.source_token(context)
    view = context.space_data
    if (not token or context.mode != 'OBJECT' or not view_bookmarks.available(view) or
            context.region.type != 'WINDOW' or context.region_data != view.region_3d or
            view.region_3d.view_perspective != 'PERSP'):
        return None
    return (token, context.workspace.session_uid, view.as_pointer(), context.region.width,
            context.region.height, view_bookmarks._state(view))


def _step(context, body, settings):
    import bpy
    native = bpy.ops.view3d
    if body in {'view.tumble', 'view.roll'}:
        if not isfinite(settings.angle) or not settings.angle:
            return {'CANCELLED'}
        if body == 'view.roll':
            return native.view_roll('EXEC_DEFAULT', False, type='ANGLE', angle=settings.angle)
        return native.view_orbit('EXEC_DEFAULT', False, type='ORBIT' + settings.direction,
                                 angle=settings.angle)
    if body == 'view.track':
        # view_pan has only an invoke callback, which completes the step synchronously.
        return native.view_pan('INVOKE_DEFAULT', False, type='PAN' + settings.direction)
    if body == 'view.dolly':
        return native.dolly('EXEC_DEFAULT', False, delta=-1 if settings.reverse else 1, use_cursor_init=False)
    if body == 'view.zoom_box':
        w, h = context.region.width, context.region.height
        x, y = (round(n * (100 - settings.percent) / 200) for n in (w, h))
        if x < 1 or y < 1 or w - 2 * x < 2 or h - 2 * y < 2:
            return {'CANCELLED'}
        return native.zoom_border('EXEC_DEFAULT', False, xmin=x, xmax=w-x, ymin=y, ymax=h-y,
                                  zoom_out=settings.reverse)
    return {'CANCELLED'}


# The menu catalog imports ROWS without loading Blender.
try:
    import bpy
except ModuleNotFoundError:
    classes = ()
else:
    from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty

    class VIEW3D_PT_axismeld_walk_preferences(bpy.types.Panel):
        bl_space_type = 'VIEW_3D'
        bl_region_type = 'HEADER'
        bl_label = 'Walk Navigation Preferences (Global)'
        bl_ui_units_x = 24

        @classmethod
        def poll(cls, context):
            return available(context, _WALK)[0]

        def draw(self, context):
            from bl_ui import space_userpref as prefs

            layout = self.layout
            layout.label(text=text(context, self.bl_label, '行走导航首选项（全局）'),
                         icon='PREFERENCES', translate=False)
            layout.label(text=text(context, 'Edits immediately change preferences for all windows.',
                                   '调整会立即修改所有窗口共用的首选项。'), translate=False)
            layout.label(text=text(context, 'Used the next time you start Walk.',
                                   '下次启动行走时使用。'), translate=False)
            layout.use_property_split = True
            layout.use_property_decorate = False
            prefs.USERPREF_PT_navigation_fly_walk_navigation.draw_centered(self, context, layout)
            layout.separator()
            layout.prop(context.preferences.inputs.walk_navigation, 'use_gravity')
            prefs.USERPREF_PT_navigation_fly_walk_gravity.draw_centered(self, context, layout.column())

    class VIEW3D_OT_axismeld_navigation_options(bpy.types.Operator):
        bl_idname = 'view3d.axismeld_navigation_options'
        bl_label = 'Single Navigation Step'
        bl_description = 'Perform one navigation step without changing drag settings'
        bl_options = {'INTERNAL'}

        command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
        direction: EnumProperty(items=(('LEFT', 'Left', ''), ('RIGHT', 'Right', ''),
                                       ('UP', 'Up', ''), ('DOWN', 'Down', '')),
                                default='LEFT', options={'SKIP_SAVE'})
        angle: FloatProperty(subtype='ANGLE', unit='ROTATION', default=pi / 12,
                             min=-pi, max=pi, options={'SKIP_SAVE'})
        percent: IntProperty(min=5, max=95, default=50, subtype='PERCENTAGE', options={'SKIP_SAVE'})
        reverse: BoolProperty(options={'SKIP_SAVE'})
        angle_tool: EnumProperty(items=tuple((key, label, '') for key, (label, _) in _ANGLES.items()),
                                 options={'SKIP_SAVE'})
        angle_scale: FloatProperty(default=1.0, min=0.01, max=10.0, precision=2, options={'SKIP_SAVE'})

        @classmethod
        def description(cls, context, properties):
            if properties.command.removesuffix('.options') in _ANGLES:
                return text(context, 'Choose the rotation center and angle scale for this tool session',
                            '选择本次连续工具的旋转中心和角度倍率')
            if properties.command == _WALK:
                return text(context, 'Edit global Walk preferences without starting navigation',
                            '调整全局行走导航首选项，不启动行走')
            return cls.bl_description

        def invoke(self, context, event):
            if not available(context, self.command)[0]:
                return {'CANCELLED'}
            self._body = self.command.removesuffix('.options')
            self._origin = _source(context)
            if not self._origin:
                return {'CANCELLED'}
            if self.command == _WALK:
                if not bpy.ops.wm.call_panel.poll():
                    return {'CANCELLED'}
                result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False, name=_WALK_PANEL, keep_open=True)
                return {'FINISHED'} if 'INTERFACE' in result else result
            if self._body in _ANGLES:
                self.angle_tool = self._body
                self.angle_scale = 1.0
                return context.window_manager.invoke_props_dialog(
                    self, width=380, title=text(context, 'Continuous Rotation', '连续旋转'),
                    confirm_text=text(context, 'Start Tool', '启动工具'), translate=False)
            return context.window_manager.invoke_props_dialog(
                self, width=340, title=text(context, *_TITLES[self._body]), translate=False)

        def draw(self, context):
            body, layout = self._body, self.layout
            if body in _ANGLES:
                row = layout.row(align=True)
                for key, labels in _ANGLES.items():
                    row.prop_enum(self, 'angle_tool', key, text=text(context, *labels), translate=False)
                if self.angle_tool == 'view.azimuth_elevation':
                    hint = text(context, 'Orbit the view center.', '绕视图中心旋转。')
                else:
                    hint = text(context, 'Keep the eye position fixed.', '保持观察位置不动。')
                layout.label(text=hint, icon='INFO', translate=False)
                layout.prop(self, 'angle_scale', text=text(context, 'Angle Scale (This Session)',
                                                           '角度倍率（仅本次工具）'), translate=False)
                layout.label(text=text(context, 'Drag with LMB. Hold Shift to constrain direction.',
                                       '左键拖动，按住 Shift 限制方向。'), translate=False)
                layout.label(text=text(context, 'Q returns to selection. Esc exits.',
                                       'Q 切回选择，Esc 退出。'), translate=False)
                return
            if body in {'view.tumble', 'view.track'}:
                row = layout.row(align=True)
                for key, en, zh in (('LEFT', 'Left', '左'), ('RIGHT', 'Right', '右'),
                                    ('UP', 'Up', '上'), ('DOWN', 'Down', '下')):
                    row.prop_enum(self, 'direction', key, text=text(context, en, zh), translate=False)
            if body in {'view.tumble', 'view.roll'}:
                layout.prop(self, 'angle', text=text(context, 'Angle', '角度'), translate=False)
            elif body == 'view.dolly':
                layout.prop(self, 'reverse', text=text(context, 'Move Backward', '向后拉远'), translate=False)
            elif body == 'view.zoom_box':
                layout.prop(self, 'percent', text=text(context, 'Box Width and Height', '框宽高占比'),
                            translate=False)
                layout.prop(self, 'reverse', text=text(context, 'Zoom Out', '缩小'), translate=False)
                layout.label(text=text(context, 'Requires geometry in the center box.',
                                       '中心框内需有可见几何体。'), translate=False)
            layout.label(text=text(context, 'One step only. Drag settings stay unchanged.',
                                   '仅执行一次，不改变拖动设置。'), icon='INFO', translate=False)

        def execute(self, context):
            from . import menubar_runtime
            origin = getattr(self, '_origin', None)
            self._origin = None
            source = origin and menubar_runtime._from_token(context, origin[0], True)
            if source:
                try:
                    with menubar_runtime._override(source):
                        if _source(bpy.context) == origin:
                            if self._body in _ANGLES:
                                tool = bpy.ops.view3d.axismeld_camera_tool
                                if (self.angle_tool not in _ANGLES or not isfinite(self.angle_scale)
                                        or not tool.poll()):
                                    return {'CANCELLED'}
                                return tool('EXEC_DEFAULT', False, action=self.angle_tool,
                                            angle_scale=self.angle_scale)
                            result = _step(bpy.context, self._body, self)
                            if 'FINISHED' in result:
                                return result
                except _ERRORS as exc:
                    self.report({'WARNING'}, str(exc))
                    return {'CANCELLED'}
            self.report({'WARNING'}, text(context, 'View changed or step unavailable.',
                                          '来源视图已改变或无法执行该步。'))
            return {'CANCELLED'}

    classes = (VIEW3D_PT_axismeld_walk_preferences, VIEW3D_OT_axismeld_navigation_options)
