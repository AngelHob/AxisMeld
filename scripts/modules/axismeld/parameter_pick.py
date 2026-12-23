# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Transient parameter selections in a single source viewport."""

from array import array
from math import isfinite

import bpy
from bpy.props import EnumProperty
from bpy_extras import view3d_utils

from . import mask_menu, parameter_actions, parameter_draw
from .modal_timer import timer_advanced
from .parameter_project import ParameterProjector
from .polygon_display import in_maya

MODES = {
    'selection.curve_point': 'CURVE',
    'selection.edit_point': 'KNOT',
    'selection.surface_point': 'SURFACE',
    'selection.isoparm': 'ISO_U',
}
MAX_SELECTED = 128
_ISO = {'ISO_U', 'ISO_V'}
_ERRORS = (ReferenceError, AttributeError, ValueError, RuntimeError, TypeError,
           IndexError, KeyError, ArithmeticError)
_live = None
_last = {}


def _t(context, en, zh):
    from bl_ui.space_axismeld_layout import _t
    return _t(context, en, zh)


def _source(context, mode):
    """Object-only contract shared with surface editing tools."""
    return _pick_source(context, mode) if context.mode == 'OBJECT' else None


def _pick_source(context, mode):
    editing = context.mode != 'OBJECT'
    if (not in_maya(context) or not context.region or
            context.region.type != 'WINDOW' or not context.region_data or
            context.region_data.use_clip_planes or context.screen.is_animation_playing):
        return None
    obj = context.active_object
    view = context.space_data
    curve = mode in {'CURVE', 'KNOT', 'CURVE_ALL'}
    if editing and (context.mode != ('EDIT_CURVE' if curve else 'EDIT_SURFACE') or
                    not obj or context.edit_object != obj or tuple(context.objects_in_mode) != (obj,)):
        return None
    flag = 'curve' if curve else 'surf'
    if (view.local_view or not view.overlay.show_overlays or
            not getattr(view, 'show_object_viewport_' + flag) or
            not getattr(view, 'show_object_select_' + flag) or
            not obj or obj.type != ('CURVE' if curve else 'SURFACE') or
            obj.mode != ('EDIT' if editing else 'OBJECT') or obj.hide_select or obj.display_type == 'BOUNDS' or
            obj.instance_type != 'NONE' or obj.modifiers or obj.constraints or obj.parent or
            obj.animation_data or not obj.is_editable or obj.library or obj.override_library or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            tuple(context.selected_objects) != (obj,)):
        return None
    data = obj.data
    if (data.users != 1 or not data.is_editable or data.library or data.override_library or
            data.animation_data or data.shape_keys or len(data.splines) != 1 or
            data.bevel_object or data.bevel_depth or data.taper_object or data.extrude or data.offset):
        return None
    s = data.splines[0]
    if (s.type != 'NURBS' or s.hide or s.use_bezier_u or s.use_cyclic_u or
            not hasattr(s, 'axismeld_parameter_samples') or
            not 2 <= s.order_u <= min(6, s.point_count_u) or len(s.points) > 4096 or
            (curve and s.point_count_v != 1) or
            (not curve and (s.use_bezier_v or s.use_cyclic_v or
                            not 2 <= s.order_v <= min(6, s.point_count_v) or
                            max(s.point_count_u, s.point_count_v) > 256))):
        return None
    det = obj.matrix_world.to_3x3().determinant()
    if not isfinite(det) or abs(det) < 1e-12:
        return None
    identity = (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.region.as_pointer(), view.as_pointer(), context.region_data.as_pointer(),
            context.workspace.session_uid, context.scene.session_uid, context.view_layer.as_pointer(),
            obj.session_uid, data.session_uid, s.as_pointer(),
            s.point_count_u, s.point_count_v, s.order_u, s.order_v, s.use_endpoint_u, s.use_endpoint_v,
            tuple(value for row in obj.matrix_world for value in row))
    if editing:
        return (*identity, context.mode, getattr(view, 'axismeld_surface_cvs', None) if not curve else None)
    return identity


def all_mode(context):
    """Use the active NURBS domain. Only a curve also has discrete edit-point markers."""
    if _live is not None:
        return None
    mode = 'SURFACE' if getattr(context.active_object, 'type', '') == 'SURFACE' else 'CURVE_ALL'
    return mode if _pick_source(context, mode) else None


def _geometry(obj):
    points = obj.data.splines[0].points
    # Keep the exact RNA buffer for both change detection and foreach_set rollback.
    stride = len(points[0].co) if points else 0
    if stride not in (3, 4):
        raise ValueError('Unsupported control point layout')
    coords = array('f', [0.0]) * (len(points) * stride)
    weights = array('f', [0.0]) * len(points)
    points.foreach_get('co', coords)
    points.foreach_get('weight', weights)
    if any(p.hide for p in points):
        raise ValueError('Hidden control points')
    return coords.tobytes(), weights.tobytes()


def _pick_geometry(obj):
    geometry = _geometry(obj)  # Hidden points invalidate the entire session.
    if obj.mode != 'EDIT':
        return geometry
    points = obj.data.splines[0].points
    return (*geometry, bytes(p.select for p in points))


def _group(mode, editing=False):
    group = 'ISO_U' if mode in _ISO else mode
    return ('EDIT', group) if editing else group


def _read(context, mode, source):
    if not source:
        return ()
    saved = _last.get(_group(mode, context.mode != 'OBJECT'))
    if saved and saved[0] == source and saved[1] == _pick_geometry(context.active_object):
        return saved[2]
    return ()


def last_isoparm(context):
    try:
        rows = _read(context, 'ISO_U', _source(context, 'ISO_U'))
        if rows:
            mode, u, v = rows[-1]
            return ('U', u) if mode == 'ISO_U' else ('V', v)
    except _ERRORS:
        pass
    return None


def _visible(context, point):
    view, rv = context.space_data, context.region_data
    region = context.region
    h = rv.perspective_matrix @ point.to_4d()
    if h.w <= 0 or max(abs(h.x), abs(h.y), abs(h.z)) > h.w:
        return False
    if (context.active_object.show_in_front or
            (view.shading.show_xray_wireframe if view.shading.type == 'WIREFRAME' else
             view.shading.type == 'SOLID' and view.shading.show_xray)):
        return True
    xy = ((1 + h.x / h.w) * region.width * 0.5, (1 + h.y / h.w) * region.height * 0.5)
    origin = view3d_utils.region_2d_to_origin_3d(region, rv, xy)
    ray = point - origin
    length = ray.length
    if length < 1e-7:
        return False
    # Exclude the target itself: its tessellated display can sit in front of the exact patch.
    hit, _pos, _normal, _index, obj, _matrix = context.scene.ray_cast(
        context.evaluated_depsgraph_get(), origin, ray / length, distance=max(0.0, length - 1e-5))
    return not hit or obj == context.active_object


def _key(record):
    mode, u, v = record[:3]
    # The same U on a knot and a continuous curve is one location.
    if mode == 'KNOT':
        mode = 'CURVE'
    return (mode, None if mode == 'ISO_V' else round(u, 6),
            None if mode == 'ISO_U' else round(v, 6))


def _box(context, session, pos):
    x0, x1 = sorted((pos[0], session.anchor[0]))
    y0, y1 = sorted((pos[1], session.anchor[1]))
    seen = set()

    def samples():
        if session.mode == 'CURVE_ALL':
            yield from (r for r in session.selected.values() if r[0] == 'CURVE')
        for sample in session.projector.knot_records:
            yield ('KNOT', *sample)

    for row in samples():
        point = row[-1]
        xy = view3d_utils.location_3d_to_region_2d(context.region, context.region_data, point)
        if xy is None or not (x0 <= xy.x <= x1 and y0 <= xy.y <= y1):
            continue
        key = _key(row)
        if key in seen or not _visible(context, point):
            continue
        seen.add(key)
        yield row
        if len(seen) > MAX_SELECTED:
            break


def _handoff(context, event):
    config = context.window_manager.keyconfigs.user
    domain = 'Curve' if context.mode in {'EDIT_CURVE', 'EDIT_SURFACE'} else 'Object Mode'
    for name in (domain, '3D View', '3D View Generic'):
        keymap = config.keymaps.get(name)
        if not keymap:
            continue
        for item in keymap.keymap_items:
            if (item.active and item.idname == 'wm.axismeld_command' and item.type == event.type and
                    item.value in {'PRESS', 'ANY'} and item.key_modifier == 'NONE' and
                    getattr(item.properties, 'command', '') in {
                        *mask_menu.TOOLS, 'tool.select', 'transform.move', 'transform.rotate', 'transform.scale'} and
                    (item.any or all(getattr(item, mod) in {-1, getattr(event, mod)}
                                     for mod in ('shift', 'ctrl', 'alt', 'oskey')))):
                return True
    return False


class _Session:
    def __init__(self, context, mode, source):
        self.source = source
        self.editing = context.mode != 'OBJECT'
        self.geometry = _pick_geometry(context.active_object)
        self.manager = context.window_manager
        self.workspace = context.workspace
        self.timer = self.anchor = self.pressed = self.hover = None
        self.timer_elapsed = 0.0
        self.failed = False
        self.handles = []
        self.buttons = ()
        self.pos = (-1, -1)
        self.scale = max(0.75, context.preferences.system.ui_scale)
        self.mode = mode
        self.projector = ParameterProjector(context, context.active_object, mode)
        self.selected = {}
        self.lines = {}
        self.history = []
        self.hover_line = ()
        self.enabled = set()
        self.restore(_read(context, mode, source))

    def restore(self, rows):
        self.selected = {}
        for mode, u, v in rows:
            row = (mode, *self.projector.at(u, v))
            self.selected[_key(row)] = row
        if self.selected and self.mode in _ISO:
            self.mode = rows[-1][0]

    def current(self, context):
        return (_pick_source(context, self.mode) == self.source and
                _pick_geometry(context.active_object) == self.geometry)

    def rows(self):
        return tuple(row[:3] for row in self.selected.values())

    def refresh(self, context):
        records = tuple(self.selected.values())
        if self.mode in _ISO:
            self.lines = {key: self.lines.get(key) or self.projector.guide(u, v, mode)
                          for key, (mode, u, v, _p) in self.selected.items()}
        self.distance = ''
        if self.editing and len(records) == 2 and self.mode not in _ISO:
            length = (records[0][3] - records[1][3]).length
            if isfinite(length):
                self.distance = parameter_actions.distance_text(context.scene, length)
        self.enabled = {action for action in parameter_draw.actions(self.mode, self.editing)
                        if not action.startswith('ISO_') and
                        parameter_actions.available(context, context.active_object, records, action)}
        line = _t(context, 'LMB pick   Shift toggle   Ctrl remove   Ctrl+Shift add   ',
                           '左键选择   Shift 切换   Ctrl 移除   Ctrl+Shift 添加   ')
        if self.mode in {'KNOT', 'CURVE_ALL'}:
            line += _t(context, 'Box edit points   ', '框选编辑点   ')
        if self.mode in _ISO:
            line += _t(context, 'U/V direction   ', 'U/V 方向   ')
        self.workspace.status_text_set(line + _t(context, 'Enter keep   Esc cancel', 'Enter 保留   Esc 取消'))
        context.area.tag_redraw()

    def hit(self, context, pos):
        if not (0 <= pos[0] < context.region.width and 0 <= pos[1] < context.region.height):
            return None
        if self.mode not in _ISO and self.selected:
            row = self.projector.marker(context, pos, self.scale * 5, self.selected.values())
            if row and _visible(context, row[-1]):
                return row
        mode = self.mode
        if mode == 'CURVE_ALL':
            row = self.projector.marker(context, pos, self.scale * 7,
                                        (('KNOT', *sample) for sample in self.projector.knot_records))
            if row and _visible(context, row[-1]):
                return row
            mode = 'CURVE'
        result = self.projector.pick(context, pos, self.scale * 10)
        return (mode, *result) if result and _visible(context, result[-1]) else None

    def combine(self, rows):
        before = self.rows()
        shift, ctrl = self.mods
        new = self.selected.copy() if shift or ctrl else {}
        for row in rows:
            key = _key(row)
            if (ctrl and not shift) or (shift and not ctrl and key in new):
                new.pop(key, None)
            else:
                new[key] = row
            if len(new) > MAX_SELECTED:
                return False
        self.selected = new
        if before != self.rows():
            self.history.append(before)
            del self.history[:-32]
        return True


def _close():
    global _live
    s, _live = _live, None
    if not s:
        return
    for handle in s.handles:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
        except _ERRORS:
            pass
    try:
        if s.timer is not None:
            s.manager.event_timer_remove(s.timer)
    except _ERRORS:
        pass
    try:
        s.workspace.status_text_set(None)
    except _ERRORS:
        pass


def clear_session(*_args):
    _close()
    _last.clear()


class VIEW3D_OT_axismeld_parameter_pick(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_parameter_pick'
    bl_label = 'Pick NURBS Parameters'
    bl_description = 'Pick temporary points or isoparms without changing the control cage'
    bl_options = {'UNDO', 'BLOCKING'}

    mode: EnumProperty(items=tuple((m, m, '') for m in (*MODES.values(), 'CURVE_ALL')),
                       default='CURVE', options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return _live is None and any(_pick_source(context, mode) for mode in ('CURVE', 'SURFACE'))

    def invoke(self, context, _event):
        global _live
        source = _pick_source(context, self.mode)
        if _live is not None or not source:
            return {'CANCELLED'}
        try:
            self._active = _live = s = _Session(context, self.mode, source)
            for callback, stage in ((parameter_draw.guide_draw, 'POST_VIEW'),
                                    (parameter_draw.controls_draw, 'POST_PIXEL')):
                s.handles.append(bpy.types.SpaceView3D.draw_handler_add(callback, (s,), 'WINDOW', stage))
            s.timer = s.manager.event_timer_add(0.35, window=context.window)
            s.refresh(context)
            # Scene ray occlusion below must agree with the visible surfaces.
            from . import flat_viewport
            flat_viewport.exit_bounds(context.space_data)
            s.manager.modal_handler_add(self)
        except _ERRORS as exc:
            _close()
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        if getattr(self, '_active', None) is _live:
            _close()
        if context.area:
            context.area.tag_redraw()

    def _finish(self, context, *, keep=False, handoff=False):
        s = self._active
        if keep and s is _live and s.current(context):
            key = _group(s.mode, s.editing)
            if s.selected:
                _last[key] = (s.source, s.geometry, s.rows())
            else:
                _last.pop(key, None)
        self.cancel(context)
        # Keeping a transient selection alone should not add an undo step.
        return {'CANCELLED', 'PASS_THROUGH'} if handoff else {'CANCELLED'}

    def _action(self, context, action):
        s = self._active
        if action in _ISO:
            s.mode = action
            s.hover = None
            s.hover_line = ()
            s.refresh(context)
            return {'RUNNING_MODAL'}
        if not s.current(context):
            return self._finish(context)
        rows = tuple((mode, *s.projector.at(u, v)) for mode, u, v in s.rows())
        obj = context.active_object
        if not parameter_actions.available(context, obj, rows, action):
            self.report({'INFO'}, _t(context, 'Select valid points and enable the required overlays',
                                             '请选择有效的参数点并打开相应叠加层'))
            s.refresh(context)
            return {'RUNNING_MODAL'}
        self._finish(context, keep=True)
        return parameter_actions.execute(context, obj, rows, action)

    def modal(self, context, event):
        try:
            return self._event(context, event)
        except _ERRORS as exc:
            self.report({'WARNING'}, str(exc))
            return self._finish(context)

    def _event(self, context, event):
        s = self._active
        if s is not _live or s.failed or _pick_source(context, s.mode) != s.source:
            return self._finish(context)
        key = event.type
        if key == 'WINDOW_DEACTIVATE' or (event.value == 'PRESS' and key in {'RIGHTMOUSE', 'ESC'}
                                           and not event.alt):
            return self._finish(context)
        if key == 'TIMER':
            if not timer_advanced(s):
                return {'PASS_THROUGH'}
            if not s.current(context):
                return self._finish(context)
            return {'PASS_THROUGH'}
        if s.anchor is None and s.pressed is None and (
                key in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'TRACKPADPAN',
                        'TRACKPADZOOM', 'NDOF_MOTION'} or
                (event.alt and key in {'LEFTMOUSE', 'RIGHTMOUSE', 'MOUSEMOVE'})):
            s.hover = None
            s.hover_line = ()
            return {'PASS_THROUGH'}
        pos = s.pos = (event.mouse_region_x, event.mouse_region_y)
        button = parameter_draw.button_at(s, pos)
        if key == 'LEFTMOUSE':
            if event.value == 'PRESS':
                s.pressed = button
                if not button:
                    s.anchor = pos
                    s.mods = event.shift, event.ctrl
            elif event.value == 'RELEASE':
                if s.pressed:
                    action, s.pressed = s.pressed, None
                    if action == button:
                        return self._action(context, action)
                elif s.anchor is not None:
                    if not s.current(context):
                        return self._finish(context)
                    if (s.mode in {'KNOT', 'CURVE_ALL'} and
                            max(abs(x - y) for x, y in zip(pos, s.anchor)) > s.scale * 4):
                        rows = tuple(_box(context, s, pos))
                    else:
                        hit = s.hit(context, pos)
                        rows = (hit,) if hit and not button else ()
                    s.anchor = None
                    if not button and not s.combine(rows):
                        self.report({'INFO'}, _t(context, 'Select up to 128 points or isoparms',
                                                         '一次最多选择 128 个点或等参线'))
                    s.refresh(context)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if key == 'MOUSEMOVE':
            s.hover = None if button or s.pressed or s.anchor is not None else s.hit(context, pos)
            s.hover_line = (s.projector.guide(s.hover[1], s.hover[2], s.mode)
                            if s.hover and s.mode in _ISO else ())
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.value != 'PRESS' or event.is_repeat or s.anchor is not None or s.pressed:
            return {'RUNNING_MODAL'}
        if _handoff(context, event):
            return self._finish(context, keep=True, handoff=True)
        if key == 'Z' and event.ctrl and not event.shift:
            if s.history:
                s.restore(s.history.pop())
                s.refresh(context)
            return {'RUNNING_MODAL'}
        if event.ctrl or event.alt or event.oskey:
            return {'RUNNING_MODAL'}
        if key in {'RET', 'NUMPAD_ENTER'}:
            return self._finish(context, keep=True)
        if key in {'U', 'V'} and s.mode in _ISO:
            return self._action(context, 'ISO_' + key)
        if key in {'BACK_SPACE', 'DEL'} and s.selected:
            s.history.append(s.rows())
            del s.history[:-32]
            s.selected.popitem()
            s.refresh(context)
        return {'RUNNING_MODAL'}


def _can(mode):
    return lambda context: _live is None and _pick_source(context, mode) is not None


classes = (VIEW3D_OT_axismeld_parameter_pick,)
COMMAND_POLLS = {key: _can(mode) for key, mode in MODES.items()}
