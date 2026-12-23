# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Channel Box manipulator modes and in-view handles. All changes go through channel_scrub."""

import math
from typing import NamedTuple

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import GizmoGroup, Operator
from mathutils import Matrix, Vector

from axismeld import channel_actions
from . import space_axismeld_channel_preview as preview
from .space_axismeld_channel_host import channel_area, is_common, is_host, source_area
from .space_axismeld_layout import _t, is_maya_panel


class Settings(NamedTuple):
    mode: str = 'INVISIBLE'
    speed: float = 1.0
    accelerate: bool = False
    names: str = 'AUTO'
    custom: bool = True
    precision: int = 4
    show_namespace: bool = True


_DEFAULT = Settings()
_MODES = ('OFF', 'INVISIBLE', 'STANDARD')
_SPEEDS = (0.01, 0.1, 1.0, 10.0)
_TYPES = ('location', 'rotation_euler', 'scale')
_VIEWS = {}


def reset():
    _VIEWS.clear()
    preview.reset()


def _key(context):
    area = channel_area(context) if context.area and context.area.type == 'VIEW_3D' else None
    space = area.spaces.active if area else context.space_data
    return context.screen.session_uid, space.as_pointer()


def settings(context):
    return _VIEWS.get(_key(context), _DEFAULT) if _VIEWS else _DEFAULT


def response(value, prefs):
    """Speed is a gain on the entire signed distance, never on individual event samples."""
    return value * prefs.speed * (math.hypot(1.0, value) if prefs.accelerate else 1.0)


def _token(context):
    from .space_axismeld_dock import _panel_token
    return _panel_token(context, context.area) + repr(settings(context)) + context.mode


def empty_display_source(context):
    """Display preferences are per view. Never pass this stamp to channel actions."""
    from .space_axismeld_dock import _CHANNEL, _current, _target
    area = context.area
    if (not is_host(context) or not is_maya_panel(context) or
            context.mode not in {'OBJECT', 'POSE'} or _target(context) is not None or
            _current(area) != _CHANNEL):
        return ''
    return repr((_token(context), context.workspace.session_uid, context.scene.session_uid,
                 context.view_layer.as_pointer(), context.mode))


def save(context, prefs):
    key = _key(context)
    if prefs == _DEFAULT:
        _VIEWS.pop(key, None)
    else:
        if key not in _VIEWS:
            live = {(scr.session_uid, space.as_pointer()) for scr in bpy.data.screens
                    for area in scr.areas for space in area.spaces if space.type in {'VIEW_3D', 'PROPERTIES'}}
            for stale in _VIEWS.keys() - live:
                del _VIEWS[stale]
        _VIEWS[key] = prefs
    context.area.tag_redraw()
    area = source_area(context)
    if area and area != context.area:
        area.tag_redraw()


_NAMES = (
    ('NICE', 'Nice', '易读'),
    ('LONG', 'Long', '长'),
    ('SHORT', 'Short', '短'),
    ('AUTO', 'Fit to Width', '适应宽度'),
)


def display_name(context, name):
    if ':' not in name or settings(context).show_namespace:
        return name
    from axismeld.namespace_plan import scope
    return name.rpartition(':')[2] if scope(name) else name


def row_label(mode, name, axis, compact):
    """Return a display label and whether to translate it. RNA paths stay unchanged."""
    if mode == 'SHORT':
        return name[0].lower() + axis.lower(), False
    if mode == 'LONG':
        return name.lower() + ('Angle' if axis == 'A' else axis), False
    if mode == 'AUTO' and compact:
        return name[0] + axis, False
    return name + ' ' + axis, True


class UI_OT_axismeld_channel_names(Operator):
    bl_idname = 'ui.axismeld_channel_names'
    bl_label = 'Channel Names'
    bl_options = {'INTERNAL'}

    mode: EnumProperty(items=tuple((key, en, '') for key, en, _ in _NAMES) +
                       (('NAMESPACE', 'Show Namespace', ''),), options={'HIDDEN', 'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        if (not is_host(context) or not is_maya_panel(context) or
                not self.source or (self.source != _token(context) and self.source != empty_display_source(context))):
            return {'CANCELLED'}
        prefs = settings(context)
        if self.mode == 'NAMESPACE':
            save(context, prefs._replace(show_namespace=not prefs.show_namespace))
        else:
            save(context, prefs._replace(names=self.mode))
        return {'FINISHED'}


class VIEW3D_MT_axismeld_channel_names(bpy.types.Menu):
    bl_label = 'Channel Names'

    def draw(self, context):
        draw_names(self.layout, context, _token(context))


def draw_names(layout, context, source):
    layout.operator_context = 'INVOKE_REGION_WIN'
    mode = settings(context).names
    for key, en, zh in _NAMES:
        if key == 'AUTO':
            layout.separator()
        op = layout.operator('ui.axismeld_channel_names', text=_t(context, en, zh), translate=False,
                             icon='RADIOBUT_ON' if mode == key else 'RADIOBUT_OFF')
        op.mode, op.source = key, source
    layout.separator()
    op = layout.operator('ui.axismeld_channel_names', text=_t(context, 'Show Namespace', '显示命名空间'),
                         translate=False, icon='CHECKBOX_HLT' if settings(context).show_namespace else 'CHECKBOX_DEHLT')
    op.mode, op.source = 'NAMESPACE', source


class UI_OT_axismeld_channel_controls(Operator):
    bl_idname = 'ui.axismeld_channel_controls'
    bl_label = 'Channel Box Controls'
    bl_options = {'INTERNAL'}

    action: EnumProperty(items=(('MODE', 'Manipulators', ''), ('SPEED', 'Adjustment Speed', ''),
                                ('CURVE', 'Hyperbolic', '')), options={'HIDDEN', 'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(is_host(context) and is_maya_panel(context) and
                    not context.area.axismeld_channel_detached and context.mode in {'OBJECT', 'POSE'})

    @classmethod
    def description(cls, context, properties):
        prefs = settings(context)
        if properties.action == 'MODE':
            labels = {
                'OFF': ('Off', '关闭'),
                'INVISIBLE': ('Invisible Manipulators', '隐藏操纵器'),
                'STANDARD': ('Standard Manipulators', '标准操纵器'),
            }
            if context.mode == 'POSE':
                return _t(context, *labels[prefs.mode]) + _t(
                    context, ' · Pose uses middle-drag only. Standard handles are for objects. Shift-click to reverse',
                    ' · 姿态下仅中键横拖调值。标准手柄仅用于物体，Shift 单击反向切换')
            return _t(context, *labels[prefs.mode]) + _t(
                context, ' · Cycle channel handles with the Select tool. Shift-click to reverse',
                ' · 选择工具下循环切换通道操纵器，Shift 单击反向切换')
        if properties.action == 'SPEED':
            return f'{prefs.speed:g}×' + _t(
                context, ' · Middle-drag speed. Shift-click to cycle in reverse',
                ' · 中键拖动速度。Shift 单击反向切换')
        return (_t(context, 'Hyperbolic · Long drags accelerate. Click for linear response',
                   '双曲响应 · 远拖加速，单击改为线性')
                if prefs.accelerate else
                _t(context, 'Linear · Click to accelerate longer middle drags',
                   '线性响应 · 单击开启中键远拖加速'))

    def invoke(self, context, event):
        from .space_axismeld_dock import _current, _CHANNEL
        if self.source != _token(context) or _current(context.area) != _CHANNEL:
            return {'CANCELLED'}
        prefs = settings(context)
        step = -1 if event.shift else 1
        if self.action == 'MODE':
            prefs = prefs._replace(mode=_MODES[(_MODES.index(prefs.mode) + step) % len(_MODES)])
        elif prefs.mode == 'OFF':
            return {'CANCELLED'}
        elif self.action == 'SPEED':
            prefs = prefs._replace(speed=_SPEEDS[(_SPEEDS.index(prefs.speed) + step) % len(_SPEEDS)])
        else:
            prefs = prefs._replace(accelerate=not prefs.accelerate)
        save(context, prefs)
        return {'FINISHED'}


# The same source used for cycling also guards a menu left open across a settings change.
_PRESETS = {
    'MODE': ('mode', (('OFF', 'Off', '关闭', 'OFF'),
                      ('INVISIBLE', 'Invisible Manipulators', '隐藏操纵器', 'INVISIBLE'),
                      ('STANDARD', 'Standard Manipulators', '标准操纵器', 'STANDARD'))),
    'SPEED': ('speed', tuple((f'SPEED_{i}', f'{v:g}×', f'{v:g}×', v) for i, v in enumerate(_SPEEDS))),
    'CURVE': ('accelerate', (('LINEAR', 'Linear', '线性', False),
                             ('HYPERBOLIC', 'Hyperbolic', '双曲响应', True))),
    'PRECISION': ('precision', tuple((f'DIGITS_{n}', str(n), str(n), n) for n in (2, 4, 6))),
}
_CHOICES = {key: (action, field, value) for action, (field, options) in _PRESETS.items()
            for key, _en, _zh, value in options}


def _valid_source(context, source):
    from .space_axismeld_dock import _current, _CHANNEL
    return (source and UI_OT_axismeld_channel_controls.poll(context) and
            _current(context.area) == _CHANNEL and source == _token(context))


class UI_OT_axismeld_channel_preset(Operator):
    bl_idname = 'ui.axismeld_channel_preset'
    bl_label = 'Channel Box Controls'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice: EnumProperty(items=tuple((key, key, '') for key in (*_CHOICES, 'RESET')),
                         options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.choice == 'RESET':
            return _t(context, 'Reset controls, preview precision, names and custom attribute display in this view',
                      '恢复当前视区的操纵器、速度、响应、预览精度、名称和自定义属性显示')
        if properties.choice.startswith('DIGITS_'):
            return _t(context, 'Only middle-drag readouts change. Input and applied values retain full precision',
                      '仅调整中键拖动的读数，输入框和实际变换精度不变')
        return _t(context, 'Apply to this Channel Box', '应用到当前通道盒')

    def execute(self, context):
        if not _valid_source(context, self.source):
            return {'CANCELLED'}
        prefs = settings(context)
        if self.choice == 'RESET':
            result = _DEFAULT
        else:
            action, field, value = _CHOICES[self.choice]
            if action in {'SPEED', 'CURVE'} and prefs.mode == 'OFF':
                return {'CANCELLED'}
            result = prefs._replace(**{field: value})
        if result == prefs:
            return {'CANCELLED'}
        save(context, result)
        return {'FINISHED'}


def draw_button_menu(layout, context):
    action = getattr(context, 'axismeld_control_action', None)
    source = getattr(context, 'axismeld_control_source', '')
    if action not in {'MODE', 'SPEED', 'CURVE'} or not _valid_source(context, source):
        return
    button = getattr(context, 'button_operator', None)
    if button is not None and (button.bl_rna.identifier != 'UI_OT_axismeld_channel_controls' or
                               button.action != action or button.source != source):
        return
    prefs = settings(context)
    column = layout.column()
    column.operator_context = 'EXEC_REGION_WIN'
    for group in (action, 'PRECISION'):
        column.separator()
        if group == 'PRECISION':
            column.label(text=_t(context, 'Middle-Drag Readout Precision', '中键拖动读数精度'), translate=False)
        field, options = _PRESETS[group]
        for key, en, zh, value in options:
            if context.mode == 'POSE' and key == 'STANDARD':
                en, zh = 'Standard (Handles in Object Mode Only)', '标准（仅物体模式显示手柄）'
            row = column.row()
            row.enabled = group not in {'SPEED', 'CURVE'} or prefs.mode != 'OFF'
            icon = 'RADIOBUT_ON' if getattr(prefs, field) == value else 'RADIOBUT_OFF'
            op = row.operator('ui.axismeld_channel_preset', text=_t(context, en, zh), icon=icon, translate=False)
            op.choice, op.source = key, source
    column.separator()
    row = column.row()
    row.enabled = prefs != _DEFAULT
    op = row.operator('ui.axismeld_channel_preset', icon='LOOP_BACK', translate=False,
                      text=_t(context, 'Reset Channel Box Settings (This View)', '恢复通道盒默认设置（当前视区）'))
    op.choice, op.source = 'RESET', source


def _in_header(context):
    return (is_common(context.area) and is_maya_panel(context) and not context.screen.show_fullscreen and
            context.space_data.show_properties_common and context.space_data.show_region_header)


def _button_width(narrow):
    return 3.0 if narrow else 4.4


def draw_common_search(layout, context):
    if not _in_header(context):
        return False
    width = context.region.width / context.preferences.system.ui_scale
    narrow = width < 240
    line = layout.row(align=True)
    search = line.row(align=True)
    # Reserve the editor selector, options popover and padding around the group.
    gap = 2 if narrow else 12
    search.ui_units_x = min(12.0, max(2.0, width / 20 - 4.5 - _button_width(narrow) - gap / 10))
    search.prop(context.space_data, 'search_filter', icon='VIEWZOOM', text='')
    # Keep the two outer gaps equal to the half-width padding around 1×.
    # The flexible header spacer stays outside this group, even in wide panels.
    line.separator(factor=gap / 6)
    _draw_buttons(line.row(align=True), context, narrow)
    line.separator(factor=gap / 6)
    line.popover(panel='PROPERTIES_PT_options', text='')
    return True


def draw(layout, context):
    if _in_header(context):
        return
    line = layout.row(align=True)
    line.alignment = 'RIGHT'
    _draw_buttons(line.row(align=True), context, context.region.width < 165 * context.preferences.system.ui_scale)


def _draw_buttons(row, context, narrow):
    prefs = settings(context)
    token = _token(context)
    icon = {'INVISIBLE': 'MOUSE_MMB_DRAG', 'OFF': 'CANCEL', 'STANDARD': 'GIZMO'}[prefs.mode]
    row.ui_units_x = _button_width(narrow)
    for action, image, text, pressed in (
            ('MODE', icon, '', prefs.mode == 'STANDARD'),
            ('SPEED', 'TIME' if narrow else 'NONE', '' if narrow else f'{prefs.speed:g}×', prefs.speed != 1.0),
            ('CURVE', 'IPO_EXPO' if prefs.accelerate else 'IPO_LINEAR', '', prefs.accelerate)):
        button = row.row(align=True)
        button.ui_units_x = 2.4 if text else 1.0
        button.enabled = action == 'MODE' or prefs.mode != 'OFF'
        button.context_string_set('axismeld_control_action', action)
        button.context_string_set('axismeld_control_source', token)
        op = button.operator('ui.axismeld_channel_controls', text=text, icon=image,
                             translate=False, depress=pressed, emboss=pressed)
        op.source, op.action = token, action


def _axis(obj, path, index):
    # Location values live in parent space. Scale is local. Each Euler axis is rotated
    # only by the axes after it in the chosen order (the corresponding gimbal axis).
    basis = Vector((0.0, 0.0, 0.0))
    basis[index] = 1.0
    if path == 'scale':
        return (obj.matrix_world.to_3x3() @ basis).normalized()
    if path == 'rotation_euler':
        angles = obj.rotation_euler
        order = angles.order
        for axis in order[order.index('XYZ'[index]) + 1:]:
            basis = Matrix.Rotation(angles['XYZ'.index(axis)], 3, axis) @ basis
    if obj.parent:
        basis = (obj.parent.matrix_world @ obj.matrix_parent_inverse).to_3x3() @ basis
    return basis


def _project(context, obj, field):
    path, index = field
    rv = context.region_data
    region = context.region
    origin = obj.matrix_world.translation
    axis = _axis(obj, path, index)
    if axis.length_squared < 1.0e-14:
        return None
    # Analytic derivative of the perspective divide at the origin. This also works
    # for very small objects and avoids sampling a distant point behind the eye.
    p = rv.perspective_matrix @ origin.to_4d()
    if p.w <= 1.0e-6:
        return None
    d = rv.perspective_matrix @ Vector((*axis, 0.0))
    pixels = Vector(((d.x - p.x * d.w / p.w) * region.width,
                     (d.y - p.y * d.w / p.w) * region.height)) / (2.0 * p.w)
    center = Vector((region.x + region.width * (1.0 + p.x / p.w) * 0.5,
                     region.y + region.height * (1.0 + p.y / p.w) * 0.5))
    return axis, pixels, center


class AxisDrag:
    def __init__(self, context, field, projection, start):
        axis, pixels, self.center = projection
        self.previous = Vector(start)
        self.mode = field[0]
        if self.mode == 'rotation_euler':
            facing = (context.region_data.view_matrix.to_3x3() @ axis).z
            self.sign = -1 if facing < 0 else 1
        elif self.mode == 'location':
            self.direction = pixels / max(pixels.length_squared, 1.0e-9)
        else:
            self.direction = pixels.normalized() / (100.0 * context.preferences.system.ui_scale)

    def advance(self, point):
        current = Vector(point)
        previous, self.previous = self.previous, current
        if self.mode != 'rotation_euler':
            return self.direction.dot(current - previous)
        start, end = previous - self.center, current - self.center
        if min(start.length_squared, end.length_squared) < 9.0:
            return 0.0
        # channel_scrub uses ten degrees per unit. Use the signed short arc so
        # crossing the angle wrap does not introduce a full revolution.
        return self.sign * math.atan2(start.cross(end), start.dot(end)) / math.radians(10.0)


def _selected(context):
    from . import space_axismeld_dock as dock
    view = context.space_data
    if (context.mode != 'OBJECT' or not _VIEWS or not view or view.type != 'VIEW_3D' or
            settings(context).mode != 'STANDARD' or not context.region_data or
            not view.show_gizmo or not view.show_gizmo_context):
        return '', ()
    token = dock._scrub_source(context)
    if not token:
        return '', ()
    obj = context.active_object
    if obj.constraints or (obj.parent and obj.parent_type != 'OBJECT'):
        return '', ()
    mask = dock._channel_selection[token][0]
    fields = channel_actions.fields(obj, mask)
    if any(path not in _TYPES for path, _ in fields):
        return '', ()
    return f'{token}:{mask}', fields


def _visible_projection(context, field):
    view, obj = context.space_data, context.active_object
    path, index = field
    if (getattr(obj, channel_actions.lock_field(path, index)[0])[index] or
            getattr(view, 'show_gizmo_object_' + {
                'location': 'translate', 'rotation_euler': 'rotate', 'scale': 'scale'}[path])):
        return None
    projection = _project(context, obj, field)
    if projection and (path == 'rotation_euler' or projection[1].length_squared > 1.0e-8):
        return projection
    return None


def begin(context, slot, source, point):
    token, selected = _selected(context)
    if not token or token != source or not 0 <= slot < 9:
        return None
    field = _TYPES[slot // 3], slot % 3
    if field not in selected:
        return None
    projection = _visible_projection(context, field)
    if projection:
        return field, AxisDrag(context, field, projection, point)
    return None


class AXISMELD_GGT_channel_axes(GizmoGroup):
    bl_idname = 'AXISMELD_GGT_channel_axes'
    bl_label = 'Channel Box Manipulators'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'WINDOW'
    bl_options = {'3D', 'PERSISTENT'}

    @classmethod
    def poll(cls, context):
        return preview.current(context) is not None or bool(_VIEWS and _selected(context)[1])

    def setup(self, context):
        self.preview = self.gizmos.new(preview.AXISMELD_GT_channel_preview.bl_idname)
        self.preview.hide_select = True
        self.preview.use_draw_modal = True
        self.preview.use_draw_scale = False
        self.preview.color = (0.24, 0.82, 1.0)
        self.preview.alpha = 0.9
        self.handles = {}
        for slot in range(9):
            path, i = _TYPES[slot // 3], slot % 3
            gz = self.gizmos.new('GIZMO_GT_dial_3d' if path == 'rotation_euler' else 'GIZMO_GT_arrow_3d')
            props = gz.target_set_operator('anim.axismeld_channel_scrub')
            props.axis_slot = slot
            if path == 'scale':
                gz.draw_style = 'BOX'
            gz.scale_basis = {'location': 1.0, 'scale': 0.68, 'rotation_euler': 0.88}[path]
            gz.line_width = 2.0
            gz.alpha = 0.9
            gz.alpha_highlight = 1.0
            gz.color_highlight = (1.0, 0.82, 0.12)
            gz.use_draw_modal = True
            gz.hide = True
            self.handles[path, i] = (gz, props)

    def draw_prepare(self, context):
        self.preview.hide = preview.current(context) is None
        token, selected = _selected(context)
        theme = context.preferences.themes[0].user_interface
        for field, (gz, props) in self.handles.items():
            projection = _visible_projection(context, field) if field in selected else None
            gz.hide = projection is None
            if not projection:
                continue
            axis = projection[0]
            frame = axis.to_track_quat('Z', 'Y').to_matrix().to_4x4()
            frame.translation = context.active_object.matrix_world.translation
            gz.matrix_basis = frame
            gz.color = getattr(theme, 'axis_' + 'xyz'[field[1]])
            if props.axis_source != token:
                props.axis_source = token


# Blender's bl_ui class loop expects is_registered, which GizmoGroup doesn't expose.
# Keep the group lifetime inside that of its target operator, including Reload Scripts.
def register_props():
    bpy.utils.register_class(preview.AXISMELD_GT_channel_preview)
    bpy.utils.register_class(AXISMELD_GGT_channel_axes)


def unregister_props():
    if 'bl_rna' in AXISMELD_GGT_channel_axes.__dict__:
        bpy.utils.unregister_class(AXISMELD_GGT_channel_axes)
    if 'bl_rna' in preview.AXISMELD_GT_channel_preview.__dict__:
        bpy.utils.unregister_class(preview.AXISMELD_GT_channel_preview)
    reset()


classes = (UI_OT_axismeld_channel_controls, UI_OT_axismeld_channel_preset,
           UI_OT_axismeld_channel_names, VIEW3D_MT_axismeld_channel_names)
