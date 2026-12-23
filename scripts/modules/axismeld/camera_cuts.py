# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session-only controls for navigating existing scene camera markers."""

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import popup_choices, sequence_view
from .custom_axis import text

KEY = 'display.cut_slider'
VIEW_STEPS = {key: row[0] for key, row in sequence_view.CUTS.items()}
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


class ANIM_OT_axismeld_cut_slider(bpy.types.Operator):
    bl_idname = 'anim.axismeld_cut_slider'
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


def _segments(scene, viewport=None):
    start, end = ((scene.frame_preview_start, scene.frame_preview_end) if scene.use_preview_range
                  else (scene.frame_start, scene.frame_end))
    cameras = {}
    for marker in scene.timeline_markers:
        camera = marker.camera
        if camera and camera.type == 'CAMERA' and not camera.hide_render and marker.frame <= end:
            # Match BKE_scene_camera_switch_find: first usable marker wins an exact tie.
            token = marker.as_pointer()
            if viewport is not None:
                # Keep an unavailable cut as a boundary, never extend an earlier camera over it.
                token = (token, camera.data.session_uid) if sequence_view._camera(viewport, camera) else None
            name = camera.name
            if marker.name and marker.name != name:
                name = f'{marker.name}  ·  {name}'
            cameras.setdefault(marker.frame, (token, camera.session_uid, name))
    frames = sorted(cameras)
    return tuple((max(start, frame), stop - 1, *cameras[frame])
                 for frame, stop in zip(frames, frames[1:] + [end + 1]) if stop > start)


def _idle(context):
    scene = context.scene
    return (scene is not None and scene.is_editable and
            scene.render.frame_map_old == scene.render.frame_map_new and
            not context.screen.is_animation_playing and not context.window_manager.is_interface_locked and
            not bpy.app.is_job_running('RENDER'))


def _can_jump(context):
    return (checked(context) and context.area is not None and context.area == _timeline(context) and
            _idle(context))


def view_available(context, command):
    if command not in VIEW_STEPS or not sequence_view.checked(context):
        return False, 'Follow the scene camera in this viewport first'
    ok, reason = sequence_view.available(context)
    if not ok:
        return False, reason
    if not _idle(context):
        return False, 'Use an idle editable scene without time remapping'
    return True, ''


def view_execute(context, command):
    if not view_available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.anim.axismeld_camera_cut_jump('INVOKE_DEFAULT', from_view=True, step=VIEW_STEPS[command])


def _ready(context, from_view):
    if from_view:
        return view_available(context, 'view.find_camera_cut')[0]
    return _can_jump(context)


def _origin(context, from_view):
    origin = (_key(context), context.area.as_pointer(), context.space_data.as_pointer(),
              context.scene.session_uid, context.view_layer.as_pointer())
    if not from_view:
        return origin
    return (*origin, sequence_view._origin(context), sequence_view._identity(context.scene.camera),
            context.scene.frame_current, context.scene.frame_subframe)


def _shots(context, from_view, step):
    cuts = _segments(context.scene, context if from_view else None)
    if from_view and not step:
        return tuple(cut for cut in cuts if cut[2] is not None)
    return cuts


class ANIM_OT_axismeld_camera_cut_jump(bpy.types.Operator):
    bl_idname = 'anim.axismeld_camera_cut_jump'
    bl_label = 'Go to Camera Cut'
    bl_options = {'INTERNAL'}
    bl_property = 'shot'

    from_view: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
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
        return _ready(context, getattr(context.area, 'type', None) == 'VIEW_3D')

    def invoke(self, context, event):
        if not _ready(context, self.from_view):
            return {'CANCELLED'}
        shots = _shots(context, self.from_view, self.step)
        if not shots:
            if self.from_view:
                self.report({'INFO'}, text(context, 'No visible camera cuts in the playback range.',
                                          '播放范围内没有可见的摄影机切镜区段。'))
                return {'CANCELLED'}
            self.report({'INFO'}, text(context, 'No camera cuts in the playback range.',
                                      '播放范围内没有摄影机切镜区段。'))
            return {'CANCELLED'}
        current = context.scene.frame_current
        if self.step:
            if self.step > 0:
                match = next((shot for shot in shots if shot[0] > current), None)
            else:
                match = next((shot for shot in reversed(shots) if shot[1] < current), None)
            if match is None:
                self.report({'INFO'}, text(context, 'No further camera cuts in this direction.',
                                          '此方向没有更多切镜区段。'))
                return {'CANCELLED'}
            if match[2] is None:
                self.report({'INFO'}, text(context, 'The adjacent camera is not visible in this viewport.',
                                          '相邻区段的摄影机在此视区不可见。'))
                return {'CANCELLED'}
            context.scene.frame_set(match[0])
            return {'FINISHED'}
        labels = []
        for index, (first, last, _, _, name) in enumerate(shots):
            prefix = '● ' if first <= current <= last else ''
            labels.append((str(index), f'{prefix}{first}…{last}  ·  {name}', ''))
        return popup_choices.search(self, context, (_origin(context, self.from_view), shots), shot=labels)

    def execute(self, context):
        request = popup_choices.take_search(self, context)
        if request and not self.step and _ready(context, self.from_view):
            (origin, shots), choice = request
            if (origin == _origin(context, self.from_view) and
                    shots == _shots(context, self.from_view, self.step) and choice.isdecimal()):
                index = int(choice)
                if 0 <= index < len(shots):
                    context.scene.frame_set(shots[index][0])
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
    command = ANIM_OT_axismeld_camera_cut_jump.bl_idname
    if wide:
        row.operator(command, text='', icon='TRIA_LEFT').step = -1
    label = text(context, 'Cuts', '切镜') if wide else ''
    row.operator(command, text=label, icon='CAMERA_DATA', translate=False).step = 0
    if wide:
        row.operator(command, text='', icon='TRIA_RIGHT').step = 1


def _owns_shortcut(configs, operator, event, *, from_view=False):
    # Resolve conflicts in the actual merged keymap, including late add-on registrations.
    shared = {'Frames', 'Screen', 'Screen Editing', 'Window', 'User Interface', 'Animation', 'Markers'}
    if from_view:
        owner, space = '3D View', 'VIEW_3D'
        shared.update({'3D View', '3D View Generic', 'Object Mode', 'Object Non-modal', 'AxisMeld Hotbox'})
    else:
        owner, space = 'Dopesheet', 'DOPESHEET_EDITOR'
        shared.update({'Time Scrub', 'Dopesheet', 'Dopesheet Generic', 'Animation Channels',
                       'View2D', 'View2D Buttons List'})
    modifiers = ('ctrl', 'shift', 'alt', 'oskey', 'hyper')
    found = False
    for config in (configs.addon, configs.user):
        for km in getattr(config, 'keymaps', ()):
            if km.is_modal or (km.name not in shared and km.space_type != space):
                continue
            for item in km.keymap_items:
                if not item.active or item.type != event.type:
                    continue
                if not item.any and any(getattr(item, mod) not in (-1, int(getattr(event, mod)))
                                        for mod in modifiers):
                    continue
                if (config == configs.addon or found or km.name != owner or
                        (from_view and (km.space_type != space or km.region_type != 'WINDOW')) or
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
                context.window_manager.keyconfigs.active.name == PRESET_NAME and
                _ready(context, getattr(context.area, 'type', None) == 'VIEW_3D'))

    def invoke(self, context, event):
        from_view = context.area.type == 'VIEW_3D'
        if event.value != 'PRESS' or not _owns_shortcut(
                context.window_manager.keyconfigs, type(self).bl_idname, event, from_view=from_view):
            return {'PASS_THROUGH'}
        return bpy.ops.anim.axismeld_camera_cut_jump('INVOKE_DEFAULT', from_view=from_view, step=self.step)


class ANIM_OT_axismeld_previous_camera_cut(_CutShortcut, bpy.types.Operator):
    bl_idname = 'anim.axismeld_previous_camera_cut'
    bl_label = 'Previous Camera Cut'
    step = -1


class ANIM_OT_axismeld_next_camera_cut(_CutShortcut, bpy.types.Operator):
    bl_idname = 'anim.axismeld_next_camera_cut'
    bl_label = 'Next Camera Cut'
    step = 1


classes = (ANIM_OT_axismeld_cut_slider, ANIM_OT_axismeld_camera_cut_jump,
           ANIM_OT_axismeld_previous_camera_cut, ANIM_OT_axismeld_next_camera_cut)
