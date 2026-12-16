# SPDX-FileCopyrightText: 2009-2023 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

import bpy
from bpy.props import IntProperty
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
        if (event.type != 'LEFTMOUSE' or not _maya_timeline(context) or not context.scene.is_editable or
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
                not _maya_timeline(context)):
            self.cancel(context)
            return {'CANCELLED'}
        release = event.type == 'LEFTMOUSE' and event.value == 'RELEASE'
        if event.type == 'MOUSEMOVE' or release:
            self._write(scene, self._target(event.mouse_x))
        if release:
            context.window.cursor_modal_restore()
            return {'FINISHED'} if self._state(scene) != self._initial else {'CANCELLED'}
        return {'RUNNING_MODAL'}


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
