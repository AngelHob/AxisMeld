# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ask before invoking Blender's existing non-blocking viewport animation render."""

import os
from textwrap import wrap

import bpy
from bpy.props import BoolProperty

from . import menubar_runtime, playblast_display, view_target_filters
from .translations import iface

_keyed_only = False
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OSError)


def _range(scene):
    if scene.use_preview_range:
        return scene.frame_preview_start, scene.frame_preview_end
    return scene.frame_start, scene.frame_end


def available(context, *, options):
    try:
        win = context.window
        if (bpy.app.background or not win or win.screen != context.screen or win.scene != context.scene or
                win.view_layer != context.view_layer or not context.area or context.area.type != 'VIEW_3D' or
                context.area.spaces.active != context.space_data or not context.region or
                context.region.type != 'WINDOW' or not context.region_data or
                context.region.width < 2 or context.region.height < 2):
            return False, 'Source window is unavailable'
        if context.screen.is_animation_playing or bpy.app.is_job_running('RENDER') or context.window_manager.is_interface_locked:
            return False, 'Stop playback or rendering before starting a Playblast'
        render = context.scene.render
        if not render.save_output or render.use_multiview or not render.filepath.strip():
            return False, 'Enable Save Output, set an output path and use a single view'
        if render.filepath.startswith('//') and not bpy.data.filepath:
            return False, 'Save the project before using a relative output path'
        if not options and _keyed_only and not context.selected_objects:
            return False, 'Select objects or clear Keyframes Only in Playblast Options'
        if bpy.ops.render.opengl.poll():
            return True, ''
    except _ERRORS:
        pass
    return False, 'Native operation is unavailable'


def _capture(context):
    scene, view = context.scene, context.space_data
    render, rv = scene.render, context.region_data
    start, end = _range(scene)
    token = menubar_runtime.source_token(context)
    if not token or end < start:
        raise ValueError('Source window is unavailable')
    # MOV_filepath_from_settings creates the parent directory even for frame_path()
    # queries. Only display the output prefix here. Resolution of movie suffixes,
    # animation templates and frame numbers belongs to the confirmed native call.
    prefix = bpy.path.abspath(render.filepath)
    if not os.path.isabs(prefix):
        raise ValueError('Choose an absolute or project-relative output path')
    x = max(1, render.resolution_x * render.resolution_percentage // 100)
    y = max(1, render.resolution_y * render.resolution_percentage // 100)
    camera = view.camera if rv.view_perspective == 'CAMERA' else None
    display = playblast_display.capture(context)
    images = playblast_display.capture_images(context, display[0])
    overlays = playblast_display.capture_overlays(context, display[0])
    edit_overlays = playblast_display.capture_edit_overlays(context, display[0])
    changes = (playblast_display.overlay_changes(context, overlays) +
               playblast_display.edit_overlay_changes(display[0], edit_overlays))
    frame_hud = playblast_display.capture_hud(context, display[0])
    return dict(token=token, workspace=context.workspace.session_uid, scene=scene.session_uid,
                name=scene.name, mode=context.mode, source=view.as_pointer(), pane=rv.as_pointer(),
                display=display, roles=playblast_display.capture_roles(context, display[0]), images=images,
                overlays=overlays, edit_overlays=edit_overlays, overlay_changes=changes,
                targets=view_target_filters.capture(context, display[0] >= 0),
                lines=playblast_display.line_snapshot(context, display[0]),
                handles=playblast_display.capture_handles(context, display[0]),
                frame_hud=frame_hud, camera=camera.session_uid if camera else 0, perspective=rv.view_perspective,
                shading=view.shading.type, file=bpy.data.filepath, prefix=prefix, raw=render.filepath,
                start=start, end=end, preview=scene.use_preview_range, step=scene.frame_step,
                width=x, height=y, fps=render.fps / render.fps_base,
                format=render.image_settings.file_format, extension=render.use_file_extension,
                movie=render.is_movie_format, container=render.ffmpeg.format if render.is_movie_format else '',
                overwrite=render.use_overwrite, placeholders=render.use_placeholder)


def _selection(context):
    return frozenset(obj.session_uid for obj in context.selected_objects)


class SCREEN_OT_axismeld_playblast(bpy.types.Operator):
    bl_idname = 'screen.axismeld_playblast'
    bl_label = 'Playblast'
    bl_options = {'INTERNAL'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    keyed_only: BoolProperty(name='Render Keyframes Only', options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        ok, reason = available(context, options=self.show_options)
        if not ok:
            self.report({'WARNING'}, iface(reason))
            return {'CANCELLED'}
        try:
            self._source = _capture(context)
            self._selection = _selection(context) if self.show_options or _keyed_only else frozenset()
        except _ERRORS as error:
            self.report({'WARNING'}, iface(str(error)))
            return {'CANCELLED'}
        self.keyed_only = _keyed_only
        title = 'Playblast Options' if self.show_options else 'Playblast'
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=iface(title), confirm_text=iface('Render Playblast'))

    def draw(self, context):
        source = self._source
        layout = self.layout
        layout.use_property_decorate = False
        layout.label(text=source['name'], icon='SCENE_DATA', translate=False)
        title = iface('Preview Range' if source['preview'] else 'Frame Range')
        layout.label(text=f"{title}   {source['start']} – {source['end']}    "
                     f"{iface('Step')} {source['step']}    {source['fps']:.3g} fps", translate=False)
        layout.label(text=f"{source['width']} × {source['height']}    "
                     f"{source['format']} {source['container']}", translate=False)
        override, viewport, _revision, quad = source['display']
        bits = viewport if override < 0 else override
        title = iface('Follow Viewport Types' if override < 0 else 'Playblast Type Override')
        layout.label(text=f"{title}   {bits.bit_count()} / {len(playblast_display.TYPES)}",
                     icon='HIDE_ON' if not bits else 'HIDE_OFF', translate=False)
        custom, inherited, supported = source['roles']
        hidden = custom if custom >= 0 else inherited
        if hidden >= 0 and supported:
            hidden &= supported
            title = iface('Excluded Roles (Viewport)' if custom < 0 else 'Excluded Roles (Playblast)')
            layout.label(text=f"{title}   {hidden.bit_count()} / {supported.bit_count()}",
                         icon='FILTER', translate=False)
            if hidden and self.show_options:
                entries = layout.column(align=True)
                for bit, _, _, title, _ in playblast_display.PLAYBLAST_ROLES.values():
                    if hidden & bit:
                        entries.label(text=iface(title), icon='HIDE_ON', translate=False)
        lines = source['lines']
        if lines:
            count = (lines.count(';') + 1) // 8
            layout.label(text=iface('Static VR landmarks in front of geometry') + f'  {count}',
                         icon='CAMERA_DATA', translate=False)
        elif lines is None:
            layout.label(text=iface('VR landmarks unavailable in this view. They will be omitted.'),
                         icon='INFO', translate=False)
        handles, can_draw = source['handles']
        if handles:
            layout.label(text=iface('Include marked selection handles' if can_draw else
                                    'Selection handles unavailable in this view. They will be omitted.'),
                         icon='PIVOT_CURSOR' if can_draw else 'INFO', translate=False)
        target_mask, _target_revision = source['targets']
        if target_mask > 0:
            layout.label(text=iface('Hidden control groups') + f'  {target_mask.bit_count()}',
                         icon='FILTER', translate=False)
            if self.show_options:
                for bit, _, _, title, _ in view_target_filters.ROWS.values():
                    if target_mask & bit:
                        layout.label(text=iface(title), icon='HIDE_ON', translate=False)
        images, inherited_images, _available = source['images']
        if bits & (1 << playblast_display.TYPES.index('empty')):
            if images == 0:
                layout.label(text='Image empties are hidden by the Playblast override.', icon='INFO')
            elif images < 0 and not inherited_images:
                layout.label(text='Image empties stay hidden by the source viewport.', icon='INFO')
            elif images == 1 and not inherited_images:
                layout.label(text='Playblast allows image empties hidden by the viewport filter.', icon='INFO')
        frame_hud, stamp, _supports_hud = source['frame_hud']
        if stamp:
            layout.label(text='Scene Stamp Output takes priority.', icon='INFO')
        elif frame_hud:
            layout.label(text='Frame number and timecode will be burned in.', icon='TIME')
        if override >= 0:
            if not source['overlays'][3]:
                layout.label(text='Overlays are off in the source viewport.', icon='INFO')
            elif source['overlay_changes']:
                if self.show_options:
                    entries = layout.column(align=True)
                    for label, visible in source['overlay_changes']:
                        entries.label(text=iface(label), icon='HIDE_OFF' if visible else 'HIDE_ON', translate=False)
                else:
                    layout.label(text='Playblast uses custom overlays.', icon='OVERLAY')
            layout.label(text='Only the Playblast changes. The source viewport is unchanged.', icon='INFO')
            if quad:
                layout.label(text='All four panes share this type filter.')
        if self.show_options:
            layout.prop(self, 'keyed_only')
        if self.keyed_only:
            layout.label(text='Updates on selected keyframes. Other frames can repeat.', icon='INFO')
            if not self._selection:
                layout.label(text='Select at least one object', icon='ERROR')
        box = layout.box()
        box.label(text='Scene Output Path', icon='OUTPUT')
        # Use the configured prefix, without claiming a guessed final file name.
        for line in wrap(source['prefix'], width=42, replace_whitespace=False, drop_whitespace=False):
            box.label(text=line, translate=False)
        if source['movie'] or source['overwrite']:
            box.label(text='Existing outputs may be overwritten', icon='ERROR')
        else:
            box.label(text='Existing image frames will be skipped', icon='INFO')

    def execute(self, context):
        global _keyed_only
        source = getattr(self, '_source', None)
        if not source:
            return {'CANCELLED'}
        try:
            owner = menubar_runtime._from_token(context, source['token'], True)
            if owner is None:
                raise ValueError('Source window is unavailable')
            with menubar_runtime._override(owner):
                current = bpy.context
                ok, reason = available(current, options=True)
                if not ok:
                    raise ValueError(reason)
                if (source != _capture(current) or (not self.show_options and self.keyed_only != _keyed_only) or
                        (self.keyed_only and (not self._selection or self._selection != _selection(current)))):
                    raise ValueError('Viewport, selection or output settings changed. Reopen Playblast.')
                self._source = None
                mask = source['display'][0]
                extra = {}
                if mask >= 0 or source['targets'][0] >= 0:
                    # Explicit -1 is reserved for Playblast following the source viewport.
                    extra['axismeld_playblast_types'] = mask
                hidden = source['roles'][0]
                if mask >= 0 and hidden >= 0:
                    extra['axismeld_playblast_hidden_roles'] = hidden
                if mask >= 0 and source['images'][0] >= 0:
                    extra['axismeld_playblast_image_empties'] = source['images'][0]
                if mask >= 0 and source['overlays'][0] >= 0:
                    extra['axismeld_playblast_overlays'] = source['overlays'][0]
                if mask >= 0 and source['edit_overlays'][0] >= 0:
                    extra['axismeld_playblast_edit_overlays'] = source['edit_overlays'][0]
                if mask >= 0 and source['lines']:
                    extra['axismeld_playblast_lines'] = source['lines']
                if mask >= 0 and all(source['handles']):
                    extra['axismeld_playblast_handles'] = True
                frame_hud, stamp, _supports_hud = source['frame_hud']
                if mask >= 0 and frame_hud and not stamp:
                    extra['axismeld_playblast_frame_hud'] = True
                result = bpy.ops.render.opengl(
                    'INVOKE_DEFAULT', False, animation=True, render_keyed_only=self.keyed_only,
                    view_context=True, sequencer=False, write_still=False, **extra)
        except _ERRORS as error:
            self.report({'WARNING'}, iface(str(error)))
            return {'CANCELLED'}
        if not {'RUNNING_MODAL', 'FINISHED'}.intersection(result):
            return {'CANCELLED'}
        if self.show_options:
            _keyed_only = self.keyed_only
        return {'FINISHED'}


classes = (SCREEN_OT_axismeld_playblast,)
