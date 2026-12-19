# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Scene camera cuts on existing timeline markers, independent of stereo rig settings."""

from collections import Counter

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, StringProperty

from . import menubar_runtime, time_bookmarks
from .custom_axis import text

KEY = 'window.camera_markers'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _id(obj):
    return (obj.session_uid, obj.name) if obj else ()


def _camera(context):
    obj = context.active_object
    if (obj and obj.type == 'CAMERA' and not obj.hide_render and
            obj == context.view_layer.objects.active and obj in context.selected_objects and
            obj in context.selectable_objects):
        return obj
    return None


def target(context, key):
    if key != KEY or context.mode != 'OBJECT':
        return None
    scene = context.scene
    return (scene.session_uid, context.workspace.session_uid, context.view_layer.as_pointer(),
            scene.frame_current, scene.frame_subframe, _id(scene.camera), _id(context.active_object),
            scene.tool_settings.lock_markers)


def available(context, key):
    try:
        scene = context.scene
        if (not target(context, key) or not scene.is_editable or scene.library or scene.override_library or
                context.window_manager.is_interface_locked or context.screen.is_animation_playing or
                bpy.app.is_job_running('RENDER')):
            return False, 'Stop playback and rendering and use Object Mode in a local scene'
        if not scene.timeline_markers:
            return False, 'Add a timeline marker first'
        return True, ''
    except _ERRORS:
        return False, 'Source window is unavailable'


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.axismeld.camera_markers('INVOKE_DEFAULT', True)


def _capture(context):
    scene = context.scene
    markers = tuple((m.as_pointer(), m.frame, m.name, m.select, _id(m.camera),
                     m.is_property_readonly('camera')) for m in scene.timeline_markers)
    return target(context, KEY), _id(_camera(context)), markers


class AXISMELD_PG_camera_marker(bpy.types.PropertyGroup):
    name: StringProperty()
    frame: IntProperty()
    camera_name: StringProperty()
    selected: BoolProperty()


class AXISMELD_UL_camera_markers(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.label(text=str(item.frame), translate=False,
                  icon='MARKER_HLT' if item.selected else 'MARKER')
        row.label(text=item.name, translate=False)
        row.label(text=item.camera_name or '—', translate=False,
                  icon='CAMERA_DATA' if item.camera_name else 'NONE')


class AXISMELD_OT_camera_markers(bpy.types.Operator):
    bl_idname = 'axismeld.camera_markers'
    bl_label = 'Camera Markers (Frame Switching)'
    bl_options = {'INTERNAL', 'UNDO'}

    rows: CollectionProperty(type=AXISMELD_PG_camera_marker, options={'SKIP_SAVE'})
    index: IntProperty(default=0, options={'SKIP_SAVE'})
    action: EnumProperty(items=(('VIEW', 'View', ''), ('JUMP', 'Go to Frame', ''),
                                ('BIND', 'Bind Active Camera', '')), default='VIEW', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        if not available(context, KEY)[0]:
            return {'CANCELLED'}
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        self._stamp = _capture(context)
        markers = self._stamp[2]
        # Count all markers for collisions, including the bookmarks omitted from the list.
        self._counts = Counter(m[1] for m in markers)
        self._order = sorted((i for i, m in enumerate(markers) if not time_bookmarks.decode(m[2])),
                             key=lambda i: markers[i][1])
        if not self._order:
            self.report({'WARNING'}, text(context, 'Add a regular timeline marker first.',
                                         '请先添加普通时间标记。'))
            return {'CANCELLED'}
        selected = []
        for index, original in enumerate(self._order):
            _, frame, name, chosen, camera, _ = markers[original]
            item = self.rows.add()
            item.name, item.frame, item.selected = name, frame, chosen
            item.camera_name = camera[1] if camera else ''
            if chosen:
                selected.append(index)
        self.index = selected[0] if len(selected) == 1 else 0
        limit = context.scene.bl_rna.properties['frame_current']
        self._limits = limit.hard_min, limit.hard_max
        return context.window_manager.invoke_props_dialog(
            self, width=540, title=text(context, 'Camera Markers (Frame Switching)',
                                        '摄影机与时间标记（按帧切换）'), translate=False)

    def _allowed(self, bind):
        if not 0 <= self.index < len(self._order):
            return False
        origin, camera, markers = self._stamp
        _, frame, _, _, existing, readonly = markers[self._order[self.index]]
        if not self._limits[0] <= frame <= self._limits[1]:
            return False
        return not bind or bool(camera and not origin[-1] and not existing and
                                not readonly and self._counts[frame] == 1)

    def draw(self, context):
        layout = self.layout
        layout.label(text=text(context, 'Frame · Timeline marker · Camera', '帧 · 时间标记 · 摄影机'),
                     translate=False)
        layout.template_list('AXISMELD_UL_camera_markers', '', self, 'rows', self, 'index', rows=7)
        if not 0 <= self.index < len(self._order):
            return
        camera = self._stamp[1]
        _, frame, name, _, existing, _ = self._stamp[2][self._order[self.index]]
        layout.label(text=f"{frame}  ·  {name}  →  {existing[1] if existing else '—'}", translate=False)
        buttons = layout.row(align=True)
        for value, en, zh in (('VIEW', 'View', '查看'), ('JUMP', 'Go to Frame', '定位到帧'),
                              ('BIND', 'Bind Active Camera', '绑定活动摄影机')):
            cell = buttons.row(align=True)
            cell.enabled = value == 'VIEW' or self._allowed(value == 'BIND')
            cell.prop_enum(self, 'action', value, text=text(context, en, zh), translate=False)
        if not camera:
            layout.label(text=text(context, 'To bind, select a render-enabled camera first.',
                                   '绑定前请选中一台允许渲染的活动摄影机。'), translate=False)
        elif not self._allowed(True):
            layout.label(text=text(context, 'Binding needs an unlocked, unbound marker alone on its frame.',
                                   '仅可绑定未锁定、未绑定且同帧唯一的标记。'), translate=False)
        else:
            layout.label(text=text(context, 'Active camera: ', '活动摄影机：') + camera[1], translate=False)
        if self.action != 'VIEW':
            layout.label(text=text(context, 'May switch the scene and render camera immediately.',
                                   '可能立即切换场景与渲染摄影机。'), icon='ERROR', translate=False)

    def execute(self, context):
        if self.action == 'VIEW':
            return {'CANCELLED'}
        token = getattr(self, '_source', '')
        self._source = ''
        owner = token and menubar_runtime._from_token(context, token, True)
        if owner:
            with menubar_runtime._override(owner):
                ctx = bpy.context
                bind = self.action == 'BIND'
                if (available(ctx, KEY)[0] and self._allowed(bind) and
                        self._stamp == _capture(ctx)):
                    marker = tuple(ctx.scene.timeline_markers)[self._order[self.index]]
                    if bind:
                        camera = _camera(ctx)
                        if not camera or marker.camera or marker.is_property_readonly('camera'):
                            return {'CANCELLED'}
                        # Native camera update handles dependency relations and synced windows.
                        marker.camera = camera
                    else:
                        ctx.scene.frame_set(marker.frame)
                    return {'FINISHED'}
        self.report({'WARNING'}, text(context, 'Camera or marker unavailable. Reopen Camera Markers.',
                                      '摄影机或标记不可用，请重新打开摄影机与时间标记。'))
        return {'CANCELLED'}


classes = (AXISMELD_PG_camera_marker, AXISMELD_UL_camera_markers, AXISMELD_OT_camera_markers)
