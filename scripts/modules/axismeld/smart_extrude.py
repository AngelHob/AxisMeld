# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One interactive sweep, with Exact Boolean wire preview and a single undo step."""

from math import degrees, radians
from time import monotonic

import bpy
from bpy.props import FloatProperty

from .custom_axis import text
from .smart_extrude_geometry import PARAMS, Session


_KEYS = dict(zip('DXYSTUV', PARAMS))
_LABELS = (
    ('Depth', '深度'), ('Offset X', '偏移 X'), ('Offset Y', '偏移 Y'), ('Scale', '缩放'),
    ('Rotation', '旋转'), ('Tilt X', '倾斜 X'), ('Tilt Y', '倾斜 Y'),
)
_NUMERIC = {k: str(i) for i, k in enumerate('ZERO ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE'.split())}
_NUMERIC.update({f'NUMPAD_{i}': str(i) for i in range(10)})
_NUMERIC.update(PERIOD='.', NUMPAD_PERIOD='.', MINUS='-', NUMPAD_MINUS='-')
_ERRORS = (ArithmeticError, AttributeError, IndexError, KeyError, ReferenceError, RuntimeError,
           TypeError, ValueError, StopIteration)


def _wire(session, area):
    import gpu
    from .parameter_draw import _line
    ctx = bpy.context
    if not ctx.area or ctx.area.as_pointer() != area or not session.result:
        return
    depth, mask = gpu.state.depth_test_get(), gpu.state.depth_mask_get()
    try:
        gpu.state.depth_test_set('NONE')
        gpu.state.depth_mask_set(False)
        _line(session.lines, (1.0, .58, .08, 1.0), ctx.preferences.system.ui_scale * 2, 'LINES')
    finally:
        gpu.state.depth_mask_set(mask)
        gpu.state.depth_test_set(depth)


class MESH_OT_axismeld_smart_extrude(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_smart_extrude'
    bl_label = 'Smart Extrude'
    bl_description = 'Push or pull coplanar faces on a closed solid with Exact Boolean'
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}

    distance: FloatProperty(name='Depth', default=0.1, subtype='DISTANCE', unit='LENGTH',
                            precision=5, options={'SKIP_SAVE'})
    offset_x: FloatProperty(name='Offset X', subtype='DISTANCE', unit='LENGTH', precision=5, options={'SKIP_SAVE'})
    offset_y: FloatProperty(name='Offset Y', subtype='DISTANCE', unit='LENGTH', precision=5, options={'SKIP_SAVE'})
    scale: FloatProperty(name='Scale', default=1.0, soft_min=0.01, soft_max=4.0, options={'SKIP_SAVE'})
    rotation: FloatProperty(name='Rotation', subtype='ANGLE', options={'SKIP_SAVE'})
    tilt_x: FloatProperty(name='Tilt X', subtype='ANGLE', options={'SKIP_SAVE'})
    tilt_y: FloatProperty(name='Tilt Y', subtype='ANGLE', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH' and context.edit_object is not None

    def draw(self, context):
        for name, labels in zip(PARAMS, _LABELS):
            self.layout.prop(self, name, text=text(context, *labels), translate=False)

    def _values(self):
        return tuple(getattr(self, key) for key in PARAMS)

    def execute(self, context):
        try:
            session = Session(context)
            session.solve(context, self._values())
            session.commit(context)
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}

    def invoke(self, context, event):
        if not context.area or context.area.type != 'VIEW_3D':
            self.report({'WARNING'}, text(context, 'Start in a 3D View', '请在三维视图内启动'))
            return {'CANCELLED'}
        try:
            self._session = Session(context)
            self._area = context.area.as_pointer()
            self._workspace = context.workspace
            self._param = 'distance'
            self._drag = None
            self._typed = ''
            self._dirty = True
            self._preview(context)
            self._handle = bpy.types.SpaceView3D.draw_handler_add(
                _wire, (self._session, self._area), 'WINDOW', 'POST_VIEW')
            self._timer = context.window_manager.event_timer_add(.04, window=context.window)
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        except _ERRORS as exc:
            self.cancel(context)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}

    def cancel(self, context):
        if getattr(self, '_handle', None):
            bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
            self._handle = None
        if getattr(self, '_timer', None):
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        if getattr(self, '_workspace', None):
            if self._workspace in bpy.data.workspaces.values():
                self._workspace.status_text_set(None)
            self._workspace = None
        if context.area and context.area.as_pointer() == getattr(self, '_area', None):
            context.area.tag_redraw()
        self._session = None

    def _preview(self, context):
        if self._dirty:
            self._error = ''
            if self._typed in ('-', '.', '-.'):
                self._error = text(context, 'Finish number', '请补全数值')
            else:
                try:
                    self._session.solve(context, self._values())
                except (ArithmeticError, RuntimeError, ValueError) as exc:
                    self._error = str(exc)
            self._dirty = False
            self._next = monotonic() + .035
        index = PARAMS.index(self._param)
        value = getattr(self, self._param)
        number = self._typed or format(degrees(value) if index >= 4 else value, '.6g')
        label = text(context, *_LABELS[index])
        guide = self._error or text(
            context, 'MMB Drag   D Depth   X/Y Offset   S Scale   T Spin   U/V Tilt   Shift Fine   '
            'Enter Apply   Esc Cancel',
            '中键拖动   D 深度   X/Y 偏移   S 缩放   T 旋转   U/V 倾斜   Shift 微调   回车 确认   Esc 取消')
        unit = '°' if index >= 4 else ''
        self._workspace.status_text_set(f'{label}  {number}{unit}    |    {guide}')
        context.area.tag_redraw()

    def modal(self, context, event):
        try:
            return self._event(context, event)
        except _ERRORS as exc:
            self.cancel(context)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}

    def _event(self, context, event):
        key = event.type
        obj = context.edit_object
        if (key == 'WINDOW_DEACTIVATE' or
                (key in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS') or not obj or
                context.workspace != self._workspace or
                (obj.session_uid, obj.data.session_uid) != self._session.target[:2] or
                not context.area or context.area.type != 'VIEW_3D' or context.area.as_pointer() != self._area):
            self.cancel(context)
            return {'CANCELLED'}
        if key == 'TIMER':
            if self._dirty and monotonic() >= self._next:
                self._preview(context)
        elif key == 'MIDDLEMOUSE' and event.value == 'PRESS':
            self._drag = event.mouse_x
            self._typed = ''
            self._dirty = True
        elif self._drag is not None and key in {'MOUSEMOVE', 'MIDDLEMOUSE'}:
            delta = (event.mouse_x - self._drag) / max(.1, context.preferences.system.ui_scale)
            self._drag = event.mouse_x if key == 'MOUSEMOVE' else None
            step = self._session.size / 160 if self._param in PARAMS[:3] else .005
            value = getattr(self, self._param) + delta * step * (.1 if event.shift else 1)
            setattr(self, self._param, value)
            self._dirty = True
            if self._drag is None or monotonic() >= self._next:
                self._preview(context)
        elif event.value == 'PRESS':
            from .face_corners import _handoff

            # Numeric entry and the displayed local parameter keys own plain presses.
            local = (key in _KEYS or key in _NUMERIC or key == 'BACK_SPACE') and not (
                event.ctrl or event.alt or event.oskey)
            handoff = not local and _handoff(context, event)
            if handoff or key in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'}:
                self._preview(context)
                if not self._error:
                    self._session.commit(context)
                    self.cancel(context)
                    return {'FINISHED', 'PASS_THROUGH'} if handoff else {'FINISHED'}
            elif local and key in _KEYS:
                self._param = _KEYS[key]
                self._typed = ''
                self._drag = None
                self._dirty = True
                self._preview(context)
            elif local:
                self._drag = None
                if key == 'BACK_SPACE':
                    self._typed = self._typed[:-1]
                elif _NUMERIC[key] == '-':
                    self._typed = self._typed[1:] if self._typed.startswith('-') else '-' + self._typed
                elif len(self._typed) < 14 and not (_NUMERIC[key] == '.' and '.' in self._typed):
                    self._typed += _NUMERIC[key]
                if not self._typed:
                    self.property_unset(self._param)
                elif self._typed not in ('-', '.', '-.'):
                    value = float(self._typed)
                    setattr(self, self._param, radians(value) if self._param in PARAMS[4:] else value)
                self._dirty = True
                self._preview(context)
        return {'RUNNING_MODAL'}


classes = (MESH_OT_axismeld_smart_extrude,)
