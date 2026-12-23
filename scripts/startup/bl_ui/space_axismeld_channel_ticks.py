# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Highlight active transform keys without filtering the native timeline selection."""

from bisect import bisect_left, bisect_right
from operator import attrgetter

import bpy
from axismeld import channel_actions
from bpy_extras.anim_utils import action_get_channelbag_for_slot
from .space_axismeld_channel_host import is_common


_sessions = {}
_handle = None
_frame = attrgetter('co.x')


def reset():
    global _handle
    _sessions.clear()
    if _handle is not None:
        bpy.types.SpaceDopeSheetEditor.draw_handler_remove(_handle, 'WINDOW')
        _handle = None


def _scope(context):
    return context.window.as_pointer(), context.screen.session_uid


def _area(area):
    return area.as_pointer(), area.spaces.active.as_pointer()


def _timeline(context):
    found = None
    for area in context.screen.areas:
        if area.type != 'DOPESHEET_EDITOR' or area.spaces.active.mode != 'TIMELINE':
            continue
        for region in area.regions:
            if region.type == 'WINDOW' and region.width > 1 and region.height > 1:
                if found is not None:
                    return None
                found = area, region
    return found


def _destination(pair):
    return (_area(pair[0]), pair[1].as_pointer()) if pair else None


def _target_id(context, target):
    return (context.scene.session_uid, context.view_layer.name, context.active_object.session_uid,
            context.mode, target.name if context.mode == 'POSE' else '', target.rotation_mode)


def changed(context, token):
    from .space_axismeld_dock import _target
    session = _sessions.get(_scope(context))
    if not session or session['source'] != _area(context.area):
        return
    pair = _timeline(context)
    target = _target(context)
    if not target or _destination(pair) != session['destination']:
        session.pop('target', None)
        return
    session.update(token=token, target=_target_id(context, target))
    pair[1].tag_redraw()


def _pixels(points, view, width, left, right, pixels):
    # Blender stores keyframe points in time order. Skip dense runs in one pixel.
    start = bisect_left(points, left, key=_frame)
    end = bisect_right(points, right, lo=start, key=_frame)
    while start < end:
        x = view.view_to_region(points[start].co.x, 0, clip=False)[0]
        if 0 <= x < width:
            pixels.add(x)
        start += 1
        if start < end and end - start > width:
            boundary = view.region_to_view(x + 1, 0)[0]
            start = bisect_left(points, boundary, lo=start, hi=end, key=_frame)


def _draw():
    from .space_time import _maya_timeline
    from .space_axismeld_dock import _target, _channel_view
    context = bpy.context
    if not _maya_timeline(context):
        return
    session = _sessions.get(_scope(context))
    region = context.region
    if (not session or session['destination'] != (_area(context.area), region.as_pointer()) or
            context.mode not in {'OBJECT', 'POSE'} or _destination(_timeline(context)) != session['destination']):
        return
    target = _target(context)
    if (not target or session.get('target') != _target_id(context, target) or
            (context.mode == 'POSE' and not target.select) or
            not any((a.type == 'VIEW_3D' or is_common(a)) and _area(a) == session['source']
                    for a in context.screen.areas)):
        return
    data = context.active_object.animation_data
    if (not data or data.use_tweak_mode or not data.action or not data.action_slot or
            len(data.action.layers) != 1 or len(data.action.layers[0].strips) != 1):
        return
    mask = _channel_view(context, session['token'])[2]
    if not mask:
        return
    bag = action_get_channelbag_for_slot(data.action, data.action_slot)
    scale = context.preferences.system.ui_scale
    if not bag or region.height < 32 * scale:
        return
    view = region.view2d
    left, right = (view.region_to_view(x, 0)[0] for x in (0, region.width))
    pixels = set()
    for path, index in channel_actions.fields(target, mask):
        if context.mode == 'POSE':
            path = target.path_from_id(path)
        curve = bag.fcurves.find(path, index=index)
        if curve and curve.keyframe_points:
            _pixels(curve.keyframe_points, view, region.width, left, right, pixels)
    if not pixels:
        return

    import gpu
    from gpu_extras.batch import batch_for_shader
    # Lower edge of UI_TIME_SCRUB_MARGIN_Y. Leave the key diamonds and handles alone.
    y = region.height - round(23 * scale)
    top = y + max(2, round(3 * scale))
    half = max(1, round(scale))
    vertices = []
    for x in pixels:
        a, b = x - half, x + half
        vertices.extend(((a, y), (b, y), (b, top), (a, y), (b, top), (a, top)))
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    batch = batch_for_shader(shader, 'TRIS', {'pos': vertices})
    blend = gpu.state.blend_get()
    try:
        gpu.state.blend_set('ALPHA')
        shader.bind()
        shader.uniform_float('color', (0.1, 0.85, 1.0, 0.85))
        batch.draw(shader)
    finally:
        gpu.state.blend_set(blend)


class ANIM_OT_axismeld_channel_ticks(bpy.types.Operator):
    bl_idname = 'anim.axismeld_channel_ticks'
    bl_label = 'Mark Highlighted Channel Keys on Timeline'
    bl_options = {'INTERNAL'}
    source: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    enable: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        return _t(context, 'Use one timeline in this window. Mark highlighted transform keys from the active '
                  'action. All keys and the native selection range remain available',
                  '本窗口需有一条时间轴。标出当前动作中高亮变换通道的键，保留全部键及原生选择范围')

    def execute(self, context):
        global _handle
        from .space_axismeld_dock import _channel_token
        token = _channel_token(context)
        pair = _timeline(context)
        scope = _scope(context)
        session = _sessions.get(scope)
        if (not token or self.source != repr((token, _destination(pair), session and session['source'])) or
                self.enable == bool(session)):
            return {'CANCELLED'}
        if self.enable:
            if not pair:
                return {'CANCELLED'}
            if _handle is None:
                _handle = bpy.types.SpaceDopeSheetEditor.draw_handler_add(_draw, (), 'WINDOW', 'POST_PIXEL')
            if len(_sessions) >= 64:
                _sessions.pop(next(iter(_sessions)))
            _sessions[scope] = dict(source=_area(context.area), destination=_destination(pair))
            changed(context, token)
        else:
            del _sessions[scope]
            if not _sessions:
                reset()
            for area in context.screen.areas:
                if area.type == 'DOPESHEET_EDITOR' and _area(area) == session['destination'][0]:
                    for region in area.regions:
                        if region.as_pointer() == session['destination'][1]:
                            region.tag_redraw()
        return {'FINISHED'}


def draw(layout, context, token):
    from .space_axismeld_layout import _t
    pair = _timeline(context)
    session = _sessions.get(_scope(context))
    row = layout.row()
    # A surviving sidebar can turn this off after the original source was closed.
    row.enabled = bool(session or pair)
    text = _t(context, 'Mark Highlighted Channel Keys on Timeline', '在时间轴标出高亮通道的键')
    if session and (_destination(pair) != session['destination'] or session['source'] != _area(context.area)):
        text += _t(context, ' (Paused)', '（暂停）')
    op = row.operator(ANIM_OT_axismeld_channel_ticks.bl_idname, text=text, translate=False,
                      icon='CHECKBOX_HLT' if session else 'CHECKBOX_DEHLT')
    op.source, op.enable = repr((token, _destination(pair), session and session['source'])), not session


classes = (ANIM_OT_axismeld_channel_ticks,)
