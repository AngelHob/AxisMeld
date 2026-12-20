# SPDX-FileCopyrightText: 2009-2023 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from axismeld import time_bookmarks
from axismeld.modeling_common import BAR_BITS
from bpy.types import Menu, Operator, Panel
from bpy.app.translations import (
    pgettext_n as n_,
    contexts as i18n_contexts,
)


class TIME_PT_playhead_snapping(Panel):
    bl_space_type = 'DOPESHEET_EDITOR'
    bl_region_type = 'HEADER'
    bl_label = "Playhead"

    @classmethod
    def poll(cls, context):
        del context
        return True

    def draw(self, context):
        tool_settings = context.tool_settings
        layout = self.layout
        col = layout.column()

        col.prop(tool_settings, "playhead_snap_distance")
        col.separator()
        col.label(text="Snap Target")
        col.prop(tool_settings, "snap_playhead_element", expand=True)
        col.separator()

        if 'FRAME' in tool_settings.snap_playhead_element:
            col.prop(tool_settings, "snap_playhead_frame_step")
        if 'SECOND' in tool_settings.snap_playhead_element:
            col.prop(tool_settings, "snap_playhead_second_step")


def _maya_timeline(context):
    space = context.space_data
    if not space or space.type != 'DOPESHEET_EDITOR' or space.mode != 'TIMELINE':
        return False
    from bl_ui.space_axismeld_layout import is_maya
    return is_maya(context)


def _maya_range_visible(context):
    if not _maya_timeline(context):
        return False
    mask = context.workspace.get("axismeld_hidden_bars", 0)
    return not (type(mask) is int and mask & BAR_BITS['RANGE'])


class TIME_PT_axismeld_framerate(Panel):
    bl_space_type = 'DOPESHEET_EDITOR'
    bl_region_type = 'HEADER'
    bl_label = "Frame Rate"
    bl_ui_units_x = 12

    @classmethod
    def poll(cls, context):
        return _maya_timeline(context)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.menu("RENDER_MT_framerate_presets")
        layout.prop(context.scene.render, "fps")
        layout.prop(context.scene.render, "fps_base", text="Base")


class ACTION_OT_axismeld_preview_range(Operator):
    """Drag the preview endpoints or move the entire playback range"""
    bl_idname = "action.axismeld_preview_range"
    bl_label = "Set Preview Range"
    bl_options = {'INTERNAL', 'BLOCKING', 'UNDO'}

    # The timeline header computes both values from the actual, scrolled button positions.
    part: IntProperty(min=-1, max=1, options={'HIDDEN', 'SKIP_SAVE'})
    travel: IntProperty(min=1, options={'HIDDEN', 'SKIP_SAVE'})

    @staticmethod
    def _state(scene):
        return scene.use_preview_range, scene.frame_preview_start, scene.frame_preview_end

    @classmethod
    def _write(cls, scene, state):
        if cls._state(scene) == state:
            return
        enabled, start, end = state
        # Writing an endpoint while disabled resets the opposite endpoint in RNA.
        if not scene.use_preview_range:
            scene.use_preview_range = True
        scene.frame_preview_start = start
        scene.frame_preview_end = end
        if not enabled:
            scene.use_preview_range = False

    def invoke(self, context, event):
        if (event.type != 'LEFTMOUSE' or not _maya_range_visible(context) or not context.scene.is_editable or
                not context.region or context.region.type != 'HEADER'):
            return {'CANCELLED'}
        scene = context.scene
        self._scene_uid = scene.session_uid
        self._region = context.region.as_pointer()
        self._initial = self._state(scene)
        self._bounds = scene.frame_start, scene.frame_end
        self._x = event.mouse_x
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set('MOVE_X')
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        if context.window:
            context.window.cursor_modal_restore()
        scene = next((s for s in bpy.data.scenes if s.session_uid == self._scene_uid), None)
        if scene:
            self._write(scene, self._initial)

    def _target(self, x):
        first, last = self._bounds
        enabled, a, b = self._initial
        if not enabled:
            a, b = first, last
        delta = round((x - self._x) * (last - first) / self.travel)
        move_start, move_end = self.part <= 0, self.part >= 0
        low = first - a if move_start else max(a, first) - b
        high = last - b if move_end else min(b, last) - a
        # Numeric entry accepts out-of-scene values. Allow movement back into range,
        # but never reverse the direction of a drag to force an endpoint inside.
        delta = min(max(0, high), max(min(0, low), delta))
        if not delta:
            return self._initial
        return True, a + delta if move_start else a, b + delta if move_end else b

    def modal(self, context, event):
        scene = context.scene
        if (event.type in {'ESC', 'RIGHTMOUSE', 'WINDOW_DEACTIVATE'} or
                not scene or scene.session_uid != self._scene_uid or
                (scene.frame_start, scene.frame_end) != self._bounds or
                not context.region or context.region.as_pointer() != self._region or
                not _maya_range_visible(context)):
            self.cancel(context)
            return {'CANCELLED'}
        release = event.type == 'LEFTMOUSE' and event.value == 'RELEASE'
        if event.type == 'MOUSEMOVE' or release:
            self._write(scene, self._target(event.mouse_x))
        if release:
            context.window.cursor_modal_restore()
            return {'FINISHED'} if self._state(scene) != self._initial else {'CANCELLED'}
        return {'RUNNING_MODAL'}


# A time selection can include frames with no keys. Keep only numeric identities
# and frame pairs here, never RNA references or custom properties in the .blend.
_time_ranges = {}
_range_draw_handle = None


def _time_owner(context):
    return (context.window.as_pointer(), context.screen.session_uid,
            context.area.as_pointer(), context.scene.session_uid)


def _time_key_reserved(context, event, operator):
    # User and add-on shortcuts can be installed after the preset was built.
    # Check only on press, never during a drag or while drawing a frame.
    configs = context.window_manager.keyconfigs
    modifiers = ('ctrl', 'shift', 'alt', 'oskey')
    for config in (configs.user, configs.addon):
        if not config:
            continue
        for name in ('Time Scrub', 'Dopesheet', 'Dopesheet Generic', 'Animation', 'Frames',
                     'Markers', 'View2D', 'Screen', 'Screen Editing', 'Window'):
            keymap = config.keymaps.get(name)
            if not keymap or (config == configs.user and not keymap.is_user_modified):
                continue
            for item in keymap.keymap_items:
                if (not item.active or item.type != event.type or item.idname == operator or
                        item.key_modifier != 'NONE' or
                        (config == configs.user and not (item.is_user_defined or item.is_user_modified))):
                    continue
                if item.any or all(getattr(item, key) in {-1, getattr(event, key)} for key in modifiers):
                    return True
    return False


def _frame_at(scene, view, x):
    frame = round(view.region_to_view(x, 0)[0])
    prop = scene.bl_rna.properties['frame_current']
    low, high = prop.hard_min, prop.hard_max
    if scene.lock_frame_selection_to_range:
        if scene.use_preview_range:
            low, high = scene.frame_preview_start, scene.frame_preview_end
        else:
            low, high = scene.frame_start, scene.frame_end
    return max(low, min(high, frame))


def _range_pixels(view, selection):
    # The border covers both end-frame cells, even for a single frame.
    a, b = selection
    left = view.view_to_region(a - .5, 0, clip=False)[0]
    right = view.view_to_region(b + .5, 0, clip=False)[0]
    return left, max(left + 1, right)


def _draw_time_selection():
    context = bpy.context
    if not _maya_timeline(context):
        return
    selection = _time_ranges.get(_time_owner(context))
    if not selection:
        return
    region = context.region
    left, right = _range_pixels(region.view2d, selection)
    left, right = max(0, left), min(region.width, right)
    if left >= right:
        return

    import gpu
    from gpu_extras.batch import batch_for_shader
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    vertices = ((left, 0), (right, 0), (left, region.height), (right, region.height))
    batch = batch_for_shader(shader, 'TRI_STRIP', {"pos": vertices})
    blend = gpu.state.blend_get()
    try:
        gpu.state.blend_set('ALPHA')
        shader.bind()
        shader.uniform_float("color", (0.94, 0.18, 0.12, 0.30))
        batch.draw(shader)
    finally:
        gpu.state.blend_set(blend)


def _clear_time_ranges(_dummy=None):
    global _range_draw_handle
    _time_ranges.clear()
    if _range_draw_handle is not None:
        bpy.types.SpaceDopeSheetEditor.draw_handler_remove(_range_draw_handle, 'WINDOW')
        _range_draw_handle = None
    if _clear_time_ranges in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(_clear_time_ranges)


def _set_time_selection(owner, selection):
    global _range_draw_handle
    if len(_time_ranges) > 1 or (owner not in _time_ranges and _time_ranges):
        windows = {w.as_pointer() for w in bpy.context.window_manager.windows}
        for previous in tuple(_time_ranges):
            if previous[0] not in windows:
                del _time_ranges[previous]
    if selection is None:
        _time_ranges.pop(owner, None)
        if not _time_ranges:
            _clear_time_ranges()
        return
    if _range_draw_handle is None:
        _range_draw_handle = bpy.types.SpaceDopeSheetEditor.draw_handler_add(
            _draw_time_selection, (), 'WINDOW', 'POST_PIXEL')
        bpy.app.handlers.load_pre.append(_clear_time_ranges)
    # Closed editors do not keep an unbounded selection history.
    if owner not in _time_ranges and len(_time_ranges) >= 64:
        del _time_ranges[next(iter(_time_ranges))]
    _time_ranges[owner] = selection


class ACTION_OT_axismeld_clear_time_selection(Operator):
    """Clear a time highlight before passing the click to Blender"""
    bl_idname = "action.axismeld_clear_time_selection"
    bl_label = "Clear Time Selection"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return bool(_time_ranges and _maya_timeline(context) and _time_owner(context) in _time_ranges)

    def invoke(self, context, event):
        if _time_key_reserved(context, event, "action.axismeld_clear_time_selection"):
            return {'PASS_THROUGH'}
        _set_time_selection(_time_owner(context), None)
        context.region.tag_redraw()
        return {'PASS_THROUGH'}


class ACTION_OT_axismeld_select_time(Operator):
    """Drag across the time ruler to select keys. Hold Alt to keep the current time"""
    bl_idname = "action.axismeld_select_time"
    bl_label = "Select Time Range"
    bl_options = {'INTERNAL', 'BLOCKING', 'UNDO'}

    @classmethod
    def unregister(cls):
        _clear_time_ranges()

    @classmethod
    def poll(cls, context):
        return (_maya_timeline(context) and context.region and context.region.type == 'WINDOW' and
                not context.screen.is_animation_playing and bpy.ops.anim.change_frame.poll() and
                bpy.ops.action.select_box.poll())

    def invoke(self, context, event):
        if _time_key_reserved(context, event, "action.axismeld_select_time"):
            return {'PASS_THROUGH'}
        self._owner = _time_owner(context)
        self._region = context.region.as_pointer()
        self._previous = _time_ranges.get(self._owner)
        self._initial = context.scene.frame_current, context.scene.frame_subframe
        self._xy = event.mouse_region_x, event.mouse_region_y
        self._anchor = _frame_at(context.scene, context.region.view2d, self._xy[0])
        self._keep_time = event.alt
        self._dragging = False
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        if not self._dragging:
            return
        _set_time_selection(self._owner, self._previous)
        if not self._keep_time:
            scene = next((s for s in bpy.data.scenes if s.session_uid == self._owner[-1]), None)
            if scene and (scene.frame_current, scene.frame_subframe) != self._initial:
                scene.frame_set(self._initial[0], subframe=self._initial[1])
        if context.region:
            context.region.tag_redraw()

    def modal(self, context, event):
        if (event.type in {'ESC', 'RIGHTMOUSE', 'WINDOW_DEACTIVATE'} or
                not context.region or context.region.as_pointer() != self._region or
                not _maya_timeline(context) or _time_owner(context) != self._owner or
                context.screen.is_animation_playing):
            self.cancel(context)
            return {'CANCELLED'}
        release = event.type == 'LEFTMOUSE' and event.value == 'RELEASE'
        if event.type != 'MOUSEMOVE' and not release:
            return {'RUNNING_MODAL'}
        x = event.mouse_region_x
        if not self._dragging and abs(x - self._xy[0]) <= context.preferences.inputs.drag_threshold_mouse:
            if not release:
                return {'RUNNING_MODAL'}
            # Preserve Shift-click and Shift-Alt-click when the gesture is not a drag.
            return bpy.ops.action.clickselect('EXEC_DEFAULT', extend=True, column=self._keep_time,
                                              mouse_x=self._xy[0], mouse_y=self._xy[1])
        self._dragging = True
        scene, view = context.scene, context.region.view2d
        frame = _frame_at(scene, view, x)
        selection = min(self._anchor, frame), max(self._anchor, frame)
        _set_time_selection(self._owner, selection)
        if not self._keep_time and (frame != scene.frame_current or scene.frame_subframe):
            scene.frame_set(frame)
        context.region.tag_redraw()
        if not release:
            return {'RUNNING_MODAL'}
        left, right = _range_pixels(view, selection)
        # A zero-height box makes the native axis-range select operate on time,
        # across all visible channels, including NLA-remapped keys.
        result = bpy.ops.action.select_box('EXEC_DEFAULT', mode='SET', axis_range=True,
                                           xmin=left, xmax=right, ymin=0, ymax=0)
        if 'FINISHED' not in result:
            self.cancel(context)
        return result


# Playback ranges belong to scenes, including the hidden endpoints when preview
# is off. Keep these numeric checkpoints separate from the per-editor highlight.
_before_selection = {}
_loaded_preview = {}


@bpy.app.handlers.persistent
def _remember_loaded_preview(_filepath):
    _before_selection.clear()
    _loaded_preview.clear()
    if bpy.data.filepath:
        for scene in bpy.data.scenes:
            _loaded_preview[scene.session_uid] = ACTION_OT_axismeld_preview_range._state(scene)


class ACTION_OT_axismeld_use_time_selection(Operator):
    """Use the highlighted frames for playback without changing animation start or end"""
    bl_idname = "action.axismeld_use_time_selection"
    bl_label = "Set Playback Range to Selection"
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def register(cls):
        if _remember_loaded_preview not in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.append(_remember_loaded_preview)

    @classmethod
    def unregister(cls):
        if _remember_loaded_preview in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.remove(_remember_loaded_preview)
        _before_selection.clear()
        _loaded_preview.clear()

    @classmethod
    def poll(cls, context):
        return (_maya_timeline(context) and context.scene.is_editable and
                _time_owner(context) in _time_ranges)

    def execute(self, context):
        if not self.poll(context):
            return {'CANCELLED'}
        scene = context.scene
        previous = ACTION_OT_axismeld_preview_range._state(scene)
        target = (True, *_time_ranges[_time_owner(context)])
        if previous == target:
            return {'CANCELLED'}
        ACTION_OT_axismeld_preview_range._write(scene, target)
        if _before_selection:
            live = {s.session_uid for s in bpy.data.scenes}
            for uid in _before_selection.keys() - live:
                del _before_selection[uid]
        _before_selection[scene.session_uid] = previous
        return {'FINISHED'}


class _RecallPreview:
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not _maya_timeline(context) or not context.scene.is_editable or context.screen.is_animation_playing:
            return False
        target = cls._ranges.get(context.scene.session_uid)
        return target is not None and target != ACTION_OT_axismeld_preview_range._state(context.scene)

    def execute(self, context):
        if not self.poll(context):
            return {'CANCELLED'}
        ACTION_OT_axismeld_preview_range._write(context.scene, self._ranges[context.scene.session_uid])
        return {'FINISHED'}


class ACTION_OT_axismeld_before_selection(_RecallPreview, Operator):
    """Restore the playback range from before applying a selection, bookmark, visible keys or sound"""
    bl_idname = "action.axismeld_before_selection"
    bl_label = "Restore Preview Before Selection"
    _ranges = _before_selection


class ACTION_OT_axismeld_loaded_preview(_RecallPreview, Operator):
    """Restore this scene's preview as it was when the file opened"""
    bl_idname = "action.axismeld_loaded_preview"
    bl_label = "Restore Preview on File Open"
    _ranges = _loaded_preview


class ACTION_OT_axismeld_reset_playback_range(Operator):
    """Play the full animation range and retain the last preview for reuse"""
    bl_idname = "action.axismeld_reset_playback_range"
    bl_label = "Restore Animation Range"
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _maya_timeline(context) and context.scene.is_editable and context.scene.use_preview_range

    def invoke(self, context, event):
        if _time_key_reserved(context, event, "action.axismeld_reset_playback_range"):
            return {'PASS_THROUGH'}
        return self.execute(context)

    def execute(self, context):
        context.scene.use_preview_range = False
        return {'FINISHED'}


class ACTION_OT_axismeld_time_navigation(Operator):
    """Navigate or play the timeline using the current Blender playback range"""
    bl_idname = "action.axismeld_time_navigation"
    bl_label = "Time Slider Navigation"
    bl_options = {'INTERNAL'}

    command: EnumProperty(items=(
        ('PREV_KEY', "Previous Keyframe", ""),
        ('NEXT_KEY', "Next Keyframe", ""),
        ('PREV_FRAME', "Previous Frame", ""),
        ('NEXT_FRAME', "Next Frame", ""),
        ('PLAY', "Play or Pause", ""),
        ('START', "Jump to Start", ""),
    ), options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _maya_timeline(context) and context.region and context.region.type == 'WINDOW'

    def invoke(self, context, event):
        if _time_key_reserved(context, event, "action.axismeld_time_navigation"):
            return {'PASS_THROUGH'}
        return self.execute(context)

    def execute(self, context):
        from axismeld.viewport_time import run_action
        return run_action(context, self.command)


class TIME_MT_axismeld_playback_speed(Menu):
    bl_label = "Playback Speed"

    @classmethod
    def poll(cls, context):
        return _maya_timeline(context) and context.scene is not None

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        scene = context.scene
        # Share the native Playback > Sync property, including its editability and tooltips.
        for mode, en, zh in (
                ('FRAME_DROP', "Real-time (Allow Frame Dropping)", "实时（允许丢帧）"),
                ('NONE', "Play Every Frame", "逐帧播放（不丢帧）"),
                ('AUDIO_SYNC', "Sync to Audio", "音频同步")):
            icon = 'RADIOBUT_ON' if scene.sync_mode == mode else 'RADIOBUT_OFF'
            self.layout.prop_enum(scene, "sync_mode", mode, text=_t(context, en, zh),
                                  icon=icon, translate=False)


def _playback_speed_menu(layout, context):
    from bl_ui.space_axismeld_layout import _t
    layout.menu("TIME_MT_axismeld_playback_speed", text=_t(context, "Playback Speed", "播放速度"),
                translate=False)


class TIME_MT_axismeld_sound(Menu):
    bl_label = "Sound"

    @classmethod
    def poll(cls, context):
        return _maya_timeline(context) and context.scene is not None

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        scene = context.scene
        self.layout.prop(scene, "use_audio", text=_t(context, "Play Scene Audio", "场景播放声音"),
                         translate=False)
        # Keep the saved scrubbing choice visible while scene audio is muted.
        row = self.layout.row()
        row.enabled = scene.use_audio
        row.prop(scene, "use_audio_scrub", text=_t(context, "Audio Scrubbing", "拖帧试听"), translate=False)



class TIME_MT_axismeld_loop(Menu):
    bl_label = "Playback Looping"

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        for mode, label, zh in (
                ('STOP_END_FRAME', "Once", "单次"),
                ('BOUNCE', "Oscillate", "往复"),
                ('INFINITE', "Continuous", "连续"),
                ('STOP_START_FRAME', "Stop at Start Frame", "停在起始帧"),
                ('RESTORE', "Restore Frame", "恢复播放前的帧")):
            if mode == 'STOP_START_FRAME':
                layout.separator()
            icon = 'RADIOBUT_ON' if context.scene.playback_loop_mode == mode else 'RADIOBUT_OFF'
            op = layout.operator("wm.context_set_enum", text=_t(context, label, zh), translate=False, icon=icon)
            op.data_path = 'scene.playback_loop_mode'
            op.value = mode


def _active_sound_range(scene):
    editor = scene.sequence_editor
    if editor is None or editor.meta_stack:
        return None
    strip = editor.active_strip
    if (not strip or strip.type != 'SOUND' or not strip.select or not strip.sound or
            editor.strips.get(strip.name) != strip):
        return None
    # Strip handles are half-open, scene playback includes the last frame.
    first, last = strip.frame_final_start, strip.frame_final_end - 1
    bounds = scene.bl_rna.properties['frame_current']
    if not bounds.hard_min <= first <= last <= bounds.hard_max:
        return None
    token = repr((strip.as_pointer(), strip.sound.session_uid, strip.name, first, last))
    return token, first, last, strip.name


def _enabled_nla_range(scene):
    import hashlib
    import math

    if scene.is_nla_tweakmode:
        return None
    bounds = scene.bl_rna.properties['frame_current']
    first, last = math.inf, -math.inf
    digest = hashlib.sha256()
    for obj in scene.objects:
        anim = obj.animation_data
        if not anim or not anim.use_nla:
            continue
        if anim.use_tweak_mode:
            return None
        solo = any(track.is_solo for track in anim.nla_tracks)
        for track in anim.nla_tracks:
            # BKE_nlatrack_is_enabled gives solo precedence over track mute.
            if not (track.is_solo if solo else not track.mute):
                continue
            for strip in track.strips:
                if strip.type != 'CLIP' or strip.mute:
                    continue
                action = strip.action
                if not action or action.is_missing or not strip.action_slot:
                    continue
                # Scene-time endpoints include trimming, scaling and repeats.
                start, end = strip.frame_start, strip.frame_end
                if not bounds.hard_min <= start < end <= bounds.hard_max:
                    return None
                first, last = min(first, start), max(last, end)
                digest.update(repr((obj.session_uid, track.as_pointer(), strip.as_pointer(),
                                    action.session_uid, strip.action_slot_handle, start, end)).encode())
    if first > last:
        return None
    return digest.hexdigest(), math.floor(first), math.ceil(last)


class ACTION_OT_axismeld_source_range(Operator):
    """Use timeline keys, object NLA clips or the active sound strip without editing animation"""
    bl_idname = "action.axismeld_source_range"
    bl_label = "Set Playback Range"
    bl_options = {'INTERNAL', 'UNDO'}

    owner: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: EnumProperty(items=(('KEYS', "Visible Keys", ""), ('SOUND', "Sound Strip", ""),
                                ('NLA', "Enabled Top-Level Object NLA Action Clips", ""),
                                ('SELECTED_KEYS', "Selected Keys", "")),
                         options={'HIDDEN', 'SKIP_SAVE'})
    sound_token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    nla_token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _bookmark_context(context)

    @classmethod
    def description(cls, context, properties):
        if properties.source == 'SELECTED_KEYS':
            return bpy.app.translations.pgettext_tip(bpy.ops.action.previewrange_set.get_rna_type().description)
        return bpy.app.translations.pgettext_tip(cls.__doc__)


    def execute(self, context):
        scene = context.scene
        if not self.poll(context) or self.owner != str(scene.session_uid):
            return {'CANCELLED'}
        previous = ACTION_OT_axismeld_preview_range._state(scene)
        if self.source in {'SOUND', 'NLA'}:
            if self.source == 'NLA':
                source_range, token = _enabled_nla_range(scene), self.nla_token
            else:
                source_range, token = _active_sound_range(scene), self.sound_token
            if not source_range or source_range[0] != token:
                return {'CANCELLED'}
            target = (True, source_range[1], source_range[2])
            if previous == target:
                return {'CANCELLED'}
            ACTION_OT_axismeld_preview_range._write(scene, target)
        elif self.source == 'SELECTED_KEYS':
            # Keep Blender's selected-key extents, including its single-key padding.
            native = bpy.ops.action.previewrange_set
            if not native.poll() or 'FINISHED' not in native('EXEC_DEFAULT', False):
                return {'CANCELLED'}
            # Native also finishes for an identical range. Keep the previous recall point.
            if ACTION_OT_axismeld_preview_range._state(scene) == previous:
                return {'CANCELLED'}
        else:
            if 'axismeld_preview_visible' not in dir(bpy.ops.action):
                return {'CANCELLED'}
            native = bpy.ops.action.axismeld_preview_visible
            if not native.poll() or 'FINISHED' not in native('EXEC_DEFAULT', False):
                return {'CANCELLED'}
        if self.source == 'NLA':
            _before_selection.setdefault(scene.session_uid, previous)
        else:
            _before_selection[scene.session_uid] = previous
        return {'FINISHED'}


class TIME_MT_axismeld_range(Menu):
    bl_label = "Set Range To"

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.operator_context = 'EXEC_REGION_WIN'
        layout.operator("action.axismeld_reset_playback_range", translate=False,
                        text=_t(context, "Animation Start/End", "动画起止帧"))
        selection = _time_ranges.get(_time_owner(context))
        label = _t(context, "Selected Time Range", "选中的时间范围")
        if selection:
            label += "  {} – {}".format(*selection)
        layout.operator("action.axismeld_use_time_selection", text=label, translate=False)
        scene = context.scene
        op = layout.operator("action.axismeld_source_range", translate=False,
                             text=_t(context, "Selected Keys", "选中的关键帧"))
        op.source, op.owner = 'SELECTED_KEYS', str(scene.session_uid)
        row = layout.row()
        row.enabled = 'axismeld_preview_visible' in dir(bpy.ops.action)
        op = row.operator("action.axismeld_source_range", translate=False,
                          text=_t(context, "All Visible Timeline Keys", "时间轴全部可见关键帧"))
        op.source, op.owner = 'KEYS', str(scene.session_uid)
        nla = _enabled_nla_range(scene)
        label = _t(context, "Enabled Top-Level Object NLA Action Clips", "已启用的物体顶层 NLA 动作片段")
        if nla:
            label += f"  {nla[1]} – {nla[2]}"
        row = layout.row()
        row.enabled = bool(nla and (True, nla[1], nla[2]) != ACTION_OT_axismeld_preview_range._state(scene))
        op = row.operator("action.axismeld_source_range", text=label, translate=False)
        op.source, op.owner = 'NLA', str(scene.session_uid)
        op.nla_token = nla[0] if nla else ''
        sound = _active_sound_range(scene)
        label = _t(context, "Active Sound Strip", "活动声音条")
        if sound:
            label += f"  {sound[1]} – {sound[2]}  {sound[3]}"
        row = layout.row()
        row.enabled = bool(sound and (True, sound[1], sound[2]) != ACTION_OT_axismeld_preview_range._state(scene))
        op = row.operator("action.axismeld_source_range", text=label, translate=False)
        op.source, op.owner = 'SOUND', str(scene.session_uid)
        op.sound_token = sound[0] if sound else ''
        layout.separator()
        for op, label in (
                (ACTION_OT_axismeld_before_selection, _t(context, "Before Selection", "套用选段前")),
                (ACTION_OT_axismeld_loaded_preview, _t(context, "On File Open", "打开文件时"))):
            state = op._ranges.get(context.scene.session_uid)
            if state:
                label += "  " + ("{} – {}".format(*state[1:]) if state[0] else _t(context, "Preview Off", "预览关"))
            layout.operator(op.bl_idname, text=label, translate=False)


def _bookmark_context(context):
    return (_maya_timeline(context) and context.scene.is_editable and
            not context.screen.is_animation_playing)


def _bookmark_reserved(context, event, operator):
    if event.type not in {'T', 'QUOTE', 'SEMI_COLON', 'BACK_SLASH'}:
        return False  # Explicit menu action.
    return (not context.region or context.region.type != 'WINDOW' or
            bool(context.window.modal_operators) or _time_key_reserved(context, event, operator))


class ACTION_OT_axismeld_add_bookmark(Operator):
    bl_idname = 'action.axismeld_add_bookmark'
    bl_label = 'Create Time Bookmark'
    bl_options = {'INTERNAL', 'UNDO'}

    name: StringProperty(name='Name', maxlen=63, options={'SKIP_SAVE'})
    quick: BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return (_bookmark_context(context) and not context.scene.tool_settings.lock_markers and
                _time_owner(context) in _time_ranges)

    def invoke(self, context, event):
        from bl_ui.space_axismeld_layout import _t
        if _bookmark_reserved(context, event, 'action.axismeld_add_bookmark'):
            return {'PASS_THROUGH'}
        self._owner = _time_owner(context)
        self._selected = _time_ranges[self._owner]
        self.name = _t(context, 'Bookmark', '书签') + ' {}–{}'.format(*self._selected)
        if self.quick:
            return self.execute(context)
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, 'Create Time Bookmark', '创建时间书签'))

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        if not self.poll(context):
            return {'CANCELLED'}
        owner = _time_owner(context)
        start, end = _time_ranges[owner]
        if hasattr(self, '_owner') and (self._owner != owner or self._selected != (start, end)):
            return {'CANCELLED'}
        try:
            name = time_bookmarks.encode(self.name.strip(), end - start + 1)
        except ValueError:
            self.report({'WARNING'}, _t(context, 'Use a shorter nonempty name (63 bytes including duration)',
                                        '请填写较短的有效名称，含时长前缀最多 63 字节'))
            return {'CANCELLED'}
        marker = context.scene.timeline_markers.new(name, frame=start)
        marker.select = False
        return {'FINISHED'}


class ACTION_OT_axismeld_jump_bookmark(Operator):
    bl_idname = 'action.axismeld_jump_bookmark'
    bl_label = 'Jump to Time Bookmark'
    bl_options = {'INTERNAL'}

    direction: EnumProperty(items=(('NEXT', 'Next', ''), ('PREVIOUS', 'Previous', '')), options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _bookmark_context(context)

    def invoke(self, context, event):
        if _bookmark_reserved(context, event, 'action.axismeld_jump_bookmark'):
            return {'PASS_THROUGH'}
        return self.execute(context)

    def execute(self, context):
        scene = context.scene
        target = time_bookmarks.jump(scene, time_bookmarks.intervals(scene), self.direction == 'NEXT')
        if target is None or target == scene.frame_current + scene.frame_subframe:
            return {'CANCELLED'}
        scene.frame_set(target)
        return {'FINISHED'}


class _TimeBookmarkTarget:
    start: IntProperty(options={'SKIP_SAVE'})
    end: IntProperty(options={'SKIP_SAVE'})
    name: StringProperty(options={'SKIP_SAVE'})
    owner: StringProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _bookmark_context(context)

    def _matches(self, scene):
        entry = (self.start, self.end, self.name)
        return self.owner == str(scene.session_uid) and entry in time_bookmarks.intervals(scene)

    def _outside(self, scene):
        return not self.start <= scene.frame_current + scene.frame_subframe <= self.end


class ACTION_OT_axismeld_apply_bookmark_range(_TimeBookmarkTarget, Operator):
    bl_idname = 'action.axismeld_apply_bookmark_range'
    bl_label = 'Set Playback to Time Bookmark'
    bl_options = {'INTERNAL', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        previous = ACTION_OT_axismeld_preview_range._state(scene)
        target = (True, self.start, self.end)
        if target == previous or not self._matches(scene):
            return {'CANCELLED'}
        ACTION_OT_axismeld_preview_range._write(scene, target)
        _before_selection[scene.session_uid] = previous
        if self._outside(scene):
            scene.frame_set(self.start)
        return {'FINISHED'}


class ACTION_OT_axismeld_frame_bookmark(_TimeBookmarkTarget, Operator):
    bl_idname = 'action.axismeld_frame_bookmark'
    bl_label = 'Set Playback to Time Bookmark'
    bl_options = {'INTERNAL'}

    relative: EnumProperty(items=(('EXPLICIT', 'Menu Entry', ''), ('CURRENT', 'Current Bookmark', ''),
                                  ('PREVIOUS', 'Previous Bookmark', ''), ('NEXT', 'Next Bookmark', '')),
                           default='EXPLICIT', options={'SKIP_SAVE', 'HIDDEN'})

    def invoke(self, context, event):
        if _bookmark_reserved(context, event, 'action.axismeld_frame_bookmark'):
            return {'PASS_THROUGH'}
        if self.relative != 'EXPLICIT':
            scene = context.scene
            entries = time_bookmarks.intervals(scene)
            time = scene.frame_current + scene.frame_subframe
            if self.relative == 'CURRENT':
                entry = time_bookmarks.current(entries, time)
            else:
                previous = self.relative == 'PREVIOUS'
                # Stable sorting keeps the first marker in case of equal starts.
                entries.sort(key=lambda item: item[0], reverse=previous)
                entry = next((item for item in entries if (item[0] < time if previous else item[0] > time)),
                             entries[0] if entries else None)
            if not entry:
                return {'CANCELLED'}
            self.start, self.end, self.name = entry
            self.owner = str(scene.session_uid)
        return self.execute(context)

    def execute(self, context):
        scene = context.scene
        # Only a changed playback range should replace the user's redo branch.
        if ACTION_OT_axismeld_preview_range._state(scene) != (True, self.start, self.end):
            return bpy.ops.action.axismeld_apply_bookmark_range(
                'EXEC_DEFAULT', True, start=self.start, end=self.end, name=self.name, owner=self.owner)
        if not self._outside(scene) or not self._matches(scene):
            return {'CANCELLED'}
        scene.frame_set(self.start)
        return {'FINISHED'}


class TIME_MT_axismeld_bookmarks(Menu):
    bl_label = 'Time Bookmarks'

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        scene = context.scene
        selected = _time_ranges.get(_time_owner(context))
        text = _t(context, 'Create from Selection', '从选段创建')
        if selected:
            text += '  {}–{}'.format(*selected)
        layout.operator('action.axismeld_add_bookmark', text=text, icon='ADD', translate=False).quick = False
        layout.operator('action.axismeld_add_bookmark',
                        text=_t(context, 'Quick Create from Selection', '从选段快速创建'),
                        translate=False).quick = True
        entries = time_bookmarks.intervals(scene)
        if not entries:
            return
        layout.operator_context = 'EXEC_REGION_WIN'
        layout.separator()
        for direction, en, zh in (('PREVIOUS', 'Previous Bookmark', '上一书签'), ('NEXT', 'Next Bookmark', '下一书签')):
            row = layout.row()
            row.enabled = time_bookmarks.jump(scene, entries, direction == 'NEXT') is not None
            row.operator('action.axismeld_jump_bookmark', text=_t(context, en, zh), translate=False).direction = direction
        layout.separator()
        layout.label(text=_t(context, 'Set Playback Range', '设置播放范围'), translate=False)
        active = time_bookmarks.current(entries, scene.frame_current + scene.frame_subframe)
        for entry in sorted(entries):
            start, end, name = entry
            op = layout.operator('action.axismeld_frame_bookmark', text=f'{start}–{end}  {name}',
                                 icon='TIME' if active == entry else 'NONE', translate=False)
            op.start, op.end, op.name, op.owner = start, end, name, str(scene.session_uid)


class ACTION_OT_axismeld_frame_time_selection(Operator):
    """Fit the highlighted time interval without changing playback or selecting keys"""
    bl_idname = "action.axismeld_frame_time_selection"
    bl_label = "Frame Highlighted Time Range"
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (_maya_timeline(context) and context.region and context.region.type == 'WINDOW' and
                not context.screen.is_animation_playing and _time_owner(context) in _time_ranges and
                bpy.ops.view2d.zoom_border.poll())

    def execute(self, context):
        owner = _time_owner(context)
        selection = _time_ranges.get(owner)
        region = context.region
        if not selection or self.source != str((owner, selection)) or min(region.width, region.height) < 2:
            return {'CANCELLED'}
        # Keep complete endpoint cells, including a highlight without any keys.
        # Timeline locks vertical zoom. Let View2D handle horizontal limits and syncing.
        left, right = _range_pixels(region.view2d, selection)
        pad = max(1, (right - left) // 20)
        if left - pad < -2147483648 or right + pad > 2147483647:
            return {'CANCELLED'}
        return bpy.ops.view2d.zoom_border('EXEC_DEFAULT', False, zoom_out=False,
                                          xmin=left - pad, xmax=right + pad,
                                          ymin=0, ymax=region.height - 1)


class TIME_MT_axismeld_frame_time(Menu):
    bl_label = "Frame Timeline"

    @classmethod
    def poll(cls, context):
        return _maya_timeline(context)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.operator_context = 'EXEC_REGION_WIN'
        owner = _time_owner(context)
        selection = _time_ranges.get(owner)
        label = _t(context, "Highlighted Time Range", "高亮选段")
        if selection:
            label += "  {} – {}".format(*selection)
        op = layout.operator("action.axismeld_frame_time_selection", text=label, translate=False)
        op.source = str((owner, selection))
        layout.operator("anim.scene_range_frame", translate=False,
                        text=_t(context, "Playback Range", "播放范围"))
        layout.operator("action.view_frame", translate=False,
                        text=_t(context, "Center Current Frame", "居中当前帧"))


def maya_timeline_context_menu(layout, context):
    if not _maya_timeline(context):
        return
    from bl_ui.space_axismeld_layout import _t
    layout.menu("TIME_MT_axismeld_bookmarks", text=_t(context, "Time Bookmarks", "时间书签"), translate=False)
    _playback_speed_menu(layout, context)
    layout.menu("TIME_MT_axismeld_loop", text=_t(context, "Playback Looping", "循环播放"), translate=False)
    layout.menu("TIME_MT_axismeld_range", text=_t(context, "Set Range To", "将范围设为"), translate=False)
    layout.menu("TIME_MT_axismeld_frame_time", text=_t(context, "Frame Timeline", "适配显示"), translate=False)
    layout.menu("TIME_MT_axismeld_sound", text=_t(context, "Sound", "声音"), translate=False)
    layout.prop(context.space_data, "show_seconds",
                text=_t(context, "Use Timecode on Ruler", "标尺使用时间码"), translate=False)
    layout.separator()


def _maya_ranges(layout, context):
    from bl_ui.space_axismeld_layout import _t

    scene = context.scene
    compact = context.area.width < 1180 * context.preferences.system.ui_scale
    pair_width = 4.75 if compact else 6.6
    row = layout.row(align=True)
    row.label(text=_t(context, "Scene", "场景"), translate=False)
    pair = row.row(align=True)
    pair.ui_units_x = pair_width
    pair.prop(scene, "frame_start", text="")
    pair.prop(scene, "frame_end", text="")
    row = layout.row(align=True)
    row.prop(scene, "use_preview_range", text=_t(context, "Preview", "预览"), toggle=True, translate=False)
    pair = row.row(align=True)
    # Blender resets the opposite preview endpoint when editing with preview disabled.
    pair.enabled = scene.use_preview_range
    pair.ui_units_x = pair_width
    pair.prop(scene, "frame_preview_start", text="")
    pair.prop(scene, "frame_preview_end", text="")
    render = scene.render
    effective_fps = render.fps / render.fps_base
    rate = f"{effective_fps:.3f}".rstrip("0").rstrip(".") if effective_fps >= 0.001 else f"{effective_fps:g}"
    label = rate if compact and len(rate) > 3 else rate + " fps"
    layout.popover(panel="TIME_PT_axismeld_framerate", text=label, translate=False)
    if not _maya_range_visible(context):
        return
    # Give the two handles a minimum width. The spacer adds all remaining header space.
    slot = layout.row(align=True)
    slot.ui_units_x = 2.2 if compact else 4.0
    slot.label(text="")


def playback_controls(layout, context):
    st = context.space_data
    is_sequencer = st.type == 'SEQUENCE_EDITOR'

    scene = context.scene if not is_sequencer else context.sequencer_scene
    tool_settings = scene.tool_settings if scene else None
    screen = context.screen

    if not scene:
        return

    layout.popover(
        panel="TIME_PT_playback",
        text="Playback",
    )

    maya = _maya_timeline(context)
    if maya:
        from axismeld import camera_cuts
        camera_cuts.draw(layout, context)
        _maya_ranges(layout, context)
    layout.separator_spacer()

    if maya:
        row = layout.row(align=True)
        compact = context.area.width < 1180 * context.preferences.system.ui_scale
        row.ui_units_x = 4.5 if scene.show_subframe else 3.0 if compact else 3.5
        row.prop(scene, "frame_float" if scene.show_subframe else "frame_current", text="")

    if tool_settings:
        row = layout.row(align=True)
        if maya:
            row.operator("anim.keyframe_insert", text="", icon='KEY_HLT')
        row.prop(tool_settings, "use_keyframe_insert_auto", text="", toggle=True)
        sub = row.row(align=True)
        icon_keytype = 'KEYTYPE_{:s}_VEC'.format(tool_settings.keyframe_type)
        sub.popover(
            panel="TIME_PT_keyframing",
            text="",
            icon=icon_keytype,
        )

    row = layout.row(align=True)
    row.operator("screen.frame_jump", text="", icon='REW').end = False
    if maya:
        row.operator("screen.frame_offset", text="", icon='FRAME_PREV').delta = -1
    else:
        row.operator("screen.time_jump", text="", icon='FRAME_PREV').backward = True
    row.operator("screen.keyframe_jump", text="", icon='PREV_KEYFRAME').next = False

    if not screen.is_animation_playing:
        # if using JACK and A/V sync:
        #   hide the play-reversed button
        #   since JACK transport doesn't support reversed playback
        if scene and scene.sync_mode == 'AUDIO_SYNC' and context.preferences.system.audio_device == 'JACK':
            row.scale_x = 2
            row.operator("screen.animation_play", text="", icon='PLAY')
            row.scale_x = 1
        else:
            row.operator("screen.animation_play", text="", icon='PLAY_REVERSE').reverse = True
            row.operator("screen.animation_play", text="", icon='PLAY')
    else:
        row.scale_x = 2
        row.operator("screen.animation_pause", text="", icon='PAUSE')
        row.scale_x = 1

    row.operator("screen.keyframe_jump", text="", icon='NEXT_KEYFRAME').next = True
    if maya:
        row.operator("screen.frame_offset", text="", icon='FRAME_NEXT').delta = 1
    else:
        row.operator("screen.time_jump", text="", icon='FRAME_NEXT').backward = False
    row.operator("screen.frame_jump", text="", icon='FF').end = True

    row.popover(panel="TIME_PT_playback_options", text="")

    if tool_settings:
        row = layout.row(align=True)
        row.prop(tool_settings, "use_snap_playhead", text="")
        sub = row.row(align=True)
        sub.popover(panel="TIME_PT_playhead_snapping", text="")

    if maya:
        return
    layout.separator_spacer()

    if scene:
        row = layout.row()
        if scene.show_subframe:
            row.scale_x = 1.15
            row.prop(scene, "frame_float", text="")
        else:
            row.scale_x = 0.95
            row.prop(scene, "frame_current", text="")

        row = layout.row(align=True)
        row.prop(scene, "use_preview_range", text="", toggle=True)
        sub = row.row(align=True)
        sub.scale_x = 0.8
        if not scene.use_preview_range:
            sub.prop(scene, "frame_start", text="Start")
            sub.prop(scene, "frame_end", text="End")
        else:
            sub.prop(scene, "frame_preview_start", text="Start")
            sub.prop(scene, "frame_preview_end", text="End")


class TIME_MT_view(Menu):
    bl_label = "View"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        st = context.space_data
        layout.prop(st, "show_region_hud")
        layout.prop(st, "show_region_channels")
        layout.separator()
        layout.operator("action.view_all")
        if context.scene.use_preview_range:
            layout.operator("anim.scene_range_frame", text="Frame Preview Range")
        else:
            layout.operator("anim.scene_range_frame", text="Frame Scene Range")
        layout.operator("action.view_frame")
        layout.separator()
        layout.prop(st, "show_markers")
        layout.prop(st, "show_seconds")
        layout.prop(st, "show_locked_time")
        layout.separator()
        layout.prop(scene, "show_keys_from_selected_only")
        layout.prop(st.dopesheet, "show_only_errors")
        layout.separator()
        layout.menu("DOPESHEET_MT_cache")
        layout.separator()
        layout.menu("INFO_MT_area")


def marker_menu_generic(layout, context):

    # layout.operator_context = 'EXEC_REGION_WIN'

    layout.column()

    tool_settings = context.tool_settings
    layout.prop(tool_settings, "lock_markers")

    layout.separator()

    layout.operator("screen.marker_jump", text="Jump to Previous Marker").next = False
    layout.operator("screen.marker_jump", text="Jump to Next Marker").next = True

    layout.separator()

    layout.operator("marker.camera_bind")

    layout.separator()

    layout.menu("NLA_MT_marker_select")

    layout.separator()

    layout.operator("marker.move", text="Move Marker")
    props = layout.operator("wm.call_panel", text="Rename Marker")
    props.name = "TOPBAR_PT_name_marker"
    props.keep_open = False

    layout.separator()

    layout.operator("marker.delete", text="Delete Marker")

    if len(bpy.data.scenes) > 10:
        layout.operator_context = 'INVOKE_DEFAULT'
        layout.operator("marker.make_links_scene", text="Duplicate Marker to Scene...", icon='OUTLINER_OB_EMPTY')
    else:
        layout.operator_menu_enum("marker.make_links_scene", "scene", text="Duplicate Marker to Scene")

    layout.operator("marker.duplicate", text="Duplicate Marker", icon='DUPLICATE')
    layout.operator("marker.add", text="Add Marker")


###################################


class TimelinePanelButtons:
    bl_space_type = 'DOPESHEET_EDITOR'
    bl_region_type = 'UI'


class TIME_PT_playback(TimelinePanelButtons, Panel):
    bl_label = "Playback"
    bl_region_type = 'HEADER'
    bl_ui_units_x = 13

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False

        screen = context.screen
        st = context.space_data
        is_sequencer = st.type == 'SEQUENCE_EDITOR' and st.view_type == 'SEQUENCER'
        scene = context.scene if not is_sequencer else context.sequencer_scene

        # Timeline settings.
        header, panel = layout.panel("TIME_PT_playback_timeline")
        header.label(text="Timeline")
        if panel:
            panel.prop(scene, "sync_mode", text="Sync")

            col = panel.column(heading="Playback")
            col.prop(scene, "lock_frame_selection_to_range", text="Limit to Frame Range")
            row = col.row()
            row.active = not scene.lock_frame_selection_to_range
            row.prop(scene, "allow_preroll")
            col.prop(screen, "use_follow", text="Follow Current Frame")

            col = panel.column()
            col.prop(scene, "playback_loop_mode", text="Loop")
            col.separator()

            col = panel.column(heading="Show")
            col.prop(scene, "show_subframe", text="Subframes")

        # Audio settings.
        header, panel = layout.panel("TIME_PT_playback_audio")
        header.label(text="Audio")
        if panel:
            col = panel.column()
            col.prop(scene, "use_audio")
            col.prop(scene, "use_audio_scrub", text="Scrubbing")

        # Region playback settings.
        header, panel = layout.panel("TIME_PT_playback_editors", default_closed=True)
        header.label(text="Editors")
        if panel:
            col = panel.column(heading="Play In")
            col.prop(screen, "use_play_top_left_3d_editor", text="Active Editor")
            col.prop(screen, "use_play_3d_editors", text="3D Viewport")
            col.prop(screen, "use_play_animation_editors", text="Animation Editors")
            col.prop(screen, "use_play_image_editors", text="Image Editor")
            col.prop(screen, "use_play_properties_editors", text="Properties and Sidebars")
            col.prop(screen, "use_play_clip_editors", text="Movie Clip Editor")
            col.prop(screen, "use_play_node_editors", text="Node Editors")
            col.prop(screen, "use_play_sequence_editors", text="Video Sequencer")
            col.prop(screen, "use_play_spreadsheet_editors", text="Spreadsheet")

        # Sequencer settings.
        if st.type == 'SEQUENCE_EDITOR':
            header, panel = layout.panel("TIME_PT_playback_sequencer")
            header.label(text="Sequencer")
            if panel:
                col = panel.column(heading="Sync")
                col.prop(context.workspace, "use_scene_time_sync", text="Scene Time")

        layout.separator()

        row = layout.row(align=True)
        row.operator("anim.start_frame_set")
        row.operator("anim.end_frame_set")


class TIME_PT_keyframing(TimelinePanelButtons, Panel):
    bl_label = "Keyframing"
    bl_region_type = 'HEADER'
    bl_ui_units_x = 13

    # The actual content is within child sub-panels.
    def draw(self, _context):
        pass


class TIME_PT_keyframing_settings(TimelinePanelButtons, Panel):
    bl_label = "Keyframing"
    bl_region_type = 'HEADER'
    bl_description = "Active keying set and keyframing settings"
    bl_parent_id = 'TIME_PT_keyframing'

    @classmethod
    def poll(cls, context):
        # The keyframe settings are not exposed in the Timeline.
        st = context.space_data
        is_sequencer = st.type == 'SEQUENCE_EDITOR'

        scene = context.scene if not is_sequencer else context.sequencer_scene
        tool_settings = scene.tool_settings if scene else None

        return tool_settings

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False

        st = context.space_data
        is_sequencer = st.type == 'SEQUENCE_EDITOR' and st.view_type == 'SEQUENCER'
        scene = context.scene if not is_sequencer else context.sequencer_scene
        tool_settings = context.tool_settings

        col = layout.column()
        row = col.row(align=True)
        row.prop_search(scene.keying_sets_all, "active", scene, "keying_sets_all", text="")
        row.operator("anim.keyframe_insert", text="", icon='KEY_HLT')
        row.operator("anim.keyframe_delete", text="", icon='KEY_DEHLT')

        col.separator()

        layout.prop(tool_settings, "keyframe_type", text="New Keyframes")
        layout.prop(tool_settings, "use_keyframe_cycle_aware", text="Cycle Aware")


class TIME_PT_auto_keyframing(TimelinePanelButtons, Panel):
    bl_label = "Auto Keying"
    bl_region_type = 'HEADER'
    bl_parent_id = 'TIME_PT_keyframing'

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False

        tool_settings = context.tool_settings
        prefs = context.preferences

        layout.active = tool_settings.use_keyframe_insert_auto

        col = layout.column()
        col.prop(tool_settings, "auto_keying_mode", expand=True, text="Mode")

        col = layout.column()
        col.prop(tool_settings, "use_keyframe_insert_keyingset", text="Only Active Keying Set", toggle=False)
        if not prefs.edit.use_keyframe_insert_available:
            col.prop(tool_settings, "use_record_with_nla", text="Layered Recording")


class TIME_PT_playback_options(TimelinePanelButtons, Panel):
    bl_label = "Playback Options"
    bl_options = {'HIDE_HEADER'}
    bl_region_type = 'HEADER'
    bl_ui_units_x = 14

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False

        st = context.space_data
        is_sequencer = st.type == 'SEQUENCE_EDITOR' and st.view_type == 'SEQUENCER'
        scene = context.scene if not is_sequencer else context.sequencer_scene

        if _maya_timeline(context):
            _playback_speed_menu(layout, context)
            layout.separator()
        layout.prop(scene, "wrap_timeline_navigation", text="Wrap Timeline Navigation")
        layout.separator()
        layout.prop(scene, "time_jump_unit", expand=True, text="Jump Unit")
        layout.prop(scene, "time_jump_delta", text="Delta")
        if _maya_timeline(context):
            from bl_ui.space_axismeld_layout import _t
            row = layout.row(align=True)
            row.operator("screen.time_jump", text=_t(context, "Jump Back", "按步长后退"),
                         translate=False).backward = True
            row.operator("screen.time_jump", text=_t(context, "Jump Forward", "按步长前进"),
                         translate=False).backward = False


###################################

classes = (
    ACTION_OT_axismeld_preview_range,
    ACTION_OT_axismeld_select_time,
    ACTION_OT_axismeld_clear_time_selection,
    ACTION_OT_axismeld_use_time_selection,
    ACTION_OT_axismeld_source_range,
    ACTION_OT_axismeld_before_selection,
    ACTION_OT_axismeld_loaded_preview,
    ACTION_OT_axismeld_reset_playback_range,
    ACTION_OT_axismeld_time_navigation,
    ACTION_OT_axismeld_add_bookmark,
    ACTION_OT_axismeld_jump_bookmark,
    ACTION_OT_axismeld_apply_bookmark_range,
    ACTION_OT_axismeld_frame_bookmark,
    ACTION_OT_axismeld_frame_time_selection,
    TIME_MT_axismeld_frame_time,
    TIME_MT_axismeld_bookmarks,
    TIME_MT_axismeld_playback_speed,
    TIME_MT_axismeld_sound,
    TIME_MT_axismeld_loop,
    TIME_MT_axismeld_range,
    TIME_MT_view,
    TIME_PT_axismeld_framerate,
    TIME_PT_playback,
    TIME_PT_keyframing,
    TIME_PT_keyframing_settings,
    TIME_PT_auto_keyframing,
    TIME_PT_playback_options,
    TIME_PT_playhead_snapping,
)

if __name__ == "__main__":  # only for live edit.
    from bpy.utils import register_class
    for cls in classes:
        register_class(cls)
