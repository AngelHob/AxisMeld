# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session-only controls for navigating existing scene camera markers."""

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty

from . import popup_choices
from .custom_axis import text

KEY = 'display.cut_slider'
_visible = set()


def _key(context):
    return context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid


def checked(context):
    return bool(_visible and context.window and context.workspace and context.screen and
                _key(context) in _visible)


def _timeline(context):
    from bl_ui.space_axismeld_layout import is_maya

    if (not context.window or not context.workspace or not context.screen or
            context.screen.show_fullscreen or not is_maya(context)):
        return None
    areas = context.screen.areas
    bottom = min((area.y for area in areas), default=None)
    timelines = [area for area in areas if area.y == bottom and area.type == 'DOPESHEET_EDITOR'
                 and area.spaces.active.mode == 'TIMELINE' and area.spaces.active.show_region_header]
    return timelines[0] if len(timelines) == 1 else None


def available(context):
    return bool(context.window and (checked(context) or _timeline(context) is not None))


class AXISMELD_OT_cut_slider(bpy.types.Operator):
    bl_idname = 'axismeld.cut_slider'
    bl_label = 'Camera Cut Navigation (Timeline)'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return available(context)

    def execute(self, context):
        key = _key(context)
        if key in _visible:
            _visible.remove(key)
        else:
            windows = {w.as_pointer() for w in context.window_manager.windows}
            screens = {screen.session_uid for screen in bpy.data.screens}
            _visible.difference_update({item for item in _visible
                                        if item[0] not in windows or item[2] not in screens})
            _visible.add(key)
        for area in context.screen.areas:
            if area.type in {'TOPBAR', 'DOPESHEET_EDITOR'}:
                area.tag_redraw()
        return {'FINISHED'}


def _segments(scene):
    start, end = ((scene.frame_preview_start, scene.frame_preview_end) if scene.use_preview_range
                  else (scene.frame_start, scene.frame_end))
    cameras = {}
    for marker in scene.timeline_markers:
        camera = marker.camera
        if camera and camera.type == 'CAMERA' and not camera.hide_render and marker.frame <= end:
            # Match BKE_scene_camera_switch_find: first usable marker wins an exact tie.
            cameras.setdefault(marker.frame, (marker.as_pointer(), camera.session_uid, camera.name))
    frames = sorted(cameras)
    return tuple((max(start, frame), stop - 1, *cameras[frame])
                 for frame, stop in zip(frames, frames[1:] + [end + 1]) if stop > start)


def _can_jump(context):
    scene = context.scene
    return (checked(context) and context.area is not None and context.area == _timeline(context) and
            scene is not None and scene.is_editable and
            scene.render.frame_map_old == scene.render.frame_map_new and
            not context.screen.is_animation_playing and not context.window_manager.is_interface_locked and
            not bpy.app.is_job_running('RENDER'))


def _origin(context):
    return (_key(context), context.area.as_pointer(), context.space_data.as_pointer(),
            context.scene.session_uid, context.view_layer.as_pointer())


class AXISMELD_OT_camera_cut_jump(bpy.types.Operator):
    bl_idname = 'axismeld.camera_cut_jump'
    bl_label = 'Go to Camera Cut'
    bl_options = {'INTERNAL'}
    bl_property = 'shot'

    step: IntProperty(default=0, min=-1, max=1, options={'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    shot: EnumProperty(items=popup_choices.items('shot'), options={'SKIP_SAVE'},
                       translation_context='AXISMELD_CAMERA_NAME')

    @classmethod
    def description(cls, context, properties):
        if properties.step < 0:
            return text(context, 'Go to the previous camera segment', '定位到上一切镜区段')
        if properties.step > 0:
            return text(context, 'Go to the next camera segment', '定位到下一切镜区段')
        return text(context, 'Find a camera segment and jump to its start. This can switch the render camera.',
                    '查找并定位到区段起点，可能切换渲染摄影机。')

    @classmethod
    def poll(cls, context):
        return _can_jump(context)

    def invoke(self, context, event):
        self._origin = _origin(context)
        self._shots = _segments(context.scene)
        if not self._shots:
            self.report({'INFO'}, text(context, 'No camera cuts in the playback range.',
                                      '播放范围内没有摄影机切镜区段。'))
            return {'CANCELLED'}
        current = context.scene.frame_current
        if self.step:
            if self.step > 0:
                match = next((shot for shot in self._shots if shot[0] > current), None)
            else:
                match = next((shot for shot in reversed(self._shots) if shot[1] < current), None)
            if match is None:
                self.report({'INFO'}, text(context, 'No further camera cuts in this direction.',
                                          '此方向没有更多切镜区段。'))
                return {'CANCELLED'}
            context.scene.frame_set(match[0])
            return {'FINISHED'}
        labels = []
        for index, (first, last, _, _, name) in enumerate(self._shots):
            prefix = '● ' if first <= current <= last else ''
            labels.append((str(index), f'{prefix}{first}…{last}  ·  {name}', ''))
        popup_choices.bind(self, shot=labels)
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        if (not self.step and _can_jump(context) and getattr(self, '_origin', None) == _origin(context)
                and self._shots == _segments(context.scene) and self.shot.isdecimal()):
            index = int(self.shot)
            if 0 <= index < len(self._shots):
                context.scene.frame_set(self._shots[index][0])
                return {'FINISHED'}
        self.report({'WARNING'}, text(context, 'Camera cuts changed. Reopen the list.',
                                     '切镜区段已变更，请重新打开列表。'))
        return {'CANCELLED'}


def draw(layout, context):
    if (not checked(context) or context.region.type != 'HEADER' or
            context.area != _timeline(context)):
        return
    wide = context.area.width >= 1250 * context.preferences.system.ui_scale
    row = layout.row(align=True)
    row.operator_context = 'INVOKE_DEFAULT'
    command = AXISMELD_OT_camera_cut_jump.bl_idname
    if wide:
        row.operator(command, text='', icon='TRIA_LEFT').step = -1
    label = text(context, 'Cuts', '切镜') if wide else ''
    row.operator(command, text=label, icon='CAMERA_DATA', translate=False).step = 0
    if wide:
        row.operator(command, text='', icon='TRIA_RIGHT').step = 1


def _owns_shortcut(configs, operator, event):
    # Resolve conflicts in the actual merged keymap, including late add-on registrations.
    shared = {'Time Scrub', 'Dopesheet', 'Dopesheet Generic', 'Animation', 'Animation Channels',
              'Frames', 'Markers', 'View2D', 'View2D Buttons List', 'Screen', 'Screen Editing',
              'Window', 'User Interface'}
    modifiers = ('ctrl', 'shift', 'alt', 'oskey', 'hyper')
    found = False
    for config in (configs.addon, configs.user):
        for km in getattr(config, 'keymaps', ()):
            if km.is_modal or (km.name not in shared and km.space_type != 'DOPESHEET_EDITOR'):
                continue
            for item in km.keymap_items:
                if not item.active or item.type != event.type:
                    continue
                if not item.any and any(getattr(item, mod) not in (-1, int(getattr(event, mod)))
                                        for mod in modifiers):
                    continue
                if (config == configs.addon or found or km.name != 'Dopesheet' or
                        item.idname != operator or item.map_type != 'KEYBOARD' or
                        item.value != 'PRESS' or item.key_modifier != 'NONE' or item.any or
                        any(getattr(item, mod) == -1 for mod in modifiers)):
                    return False
                found = True
    return found


class _CutShortcut:
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        from .commands import PRESET_NAME

        return (context.region is not None and context.region.type == 'WINDOW' and
                context.window_manager.keyconfigs.active.name == PRESET_NAME and _can_jump(context))

    def invoke(self, context, event):
        if event.value != 'PRESS' or not _owns_shortcut(
                context.window_manager.keyconfigs, type(self).bl_idname, event):
            return {'PASS_THROUGH'}
        return bpy.ops.axismeld.camera_cut_jump('INVOKE_DEFAULT', step=self.step)


class AXISMELD_OT_previous_camera_cut(_CutShortcut, bpy.types.Operator):
    bl_idname = 'axismeld.previous_camera_cut'
    bl_label = 'Previous Camera Cut'
    step = -1


class AXISMELD_OT_next_camera_cut(_CutShortcut, bpy.types.Operator):
    bl_idname = 'axismeld.next_camera_cut'
    bl_label = 'Next Camera Cut'
    step = 1


classes = (AXISMELD_OT_cut_slider, AXISMELD_OT_camera_cut_jump,
           AXISMELD_OT_previous_camera_cut, AXISMELD_OT_next_camera_cut)
