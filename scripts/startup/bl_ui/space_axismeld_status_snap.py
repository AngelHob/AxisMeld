# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Viewport overrides share the temporary X/C/V targets and leave Scene.tool_settings intact."""

import bpy
from bpy.props import StringProperty
from bpy.types import Menu, Operator

from axismeld import menubar_runtime, tool_snap
from axismeld.commands import PRESET_NAME


NATIVE = 'snap_native'
_TARGETS = {
    'GRID': ('view_grid', 'Snap to Grid', '吸附到栅格', 'SNAP_GRID', 'X'),
    'CURVE': ('view_curve', 'Snap to Curves', '吸附到曲线', 'CURVE_BEZCURVE', 'C'),
    'VERTEX': ('view_vertex', 'Snap to Points', '吸附到点', 'SNAP_VERTEX', 'V'),
    'CENTER': ('view_center', 'Projected Center (Move)', '投影中心（移动）', 'SNAP_VOLUME', ''),
}
BUTTONS = tuple(item[:3] for item in _TARGETS.values()) + (
    ('view_live', 'Make Live', '激活参考曲面'),
)
_hidden = {'HIDDEN', 'SKIP_SAVE'}


def current(context, source):
    from .space_axismeld_layout import is_maya_panel
    if (not source or not is_maya_panel(context) or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME):
        return None
    view = source.area.spaces.active
    return getattr(view, 'axismeld_snap_target', None)


def _capture(context, source, target):
    return repr((menubar_runtime.source_token(context), context.workspace.session_uid,
                 source.area.spaces.active.as_pointer(), target))


def _caption(context, key):
    from .space_axismeld_layout import _t
    _, en, zh, _, letter = _TARGETS[key]
    return _t(context, en, zh) + (' · ' + letter if letter else '')


def _can_center(context, active):
    # Keep the active pin clearable after switching modes.
    return active == 'CENTER' or (context.mode in {'OBJECT', 'EDIT_MESH'} and
                                  tool_snap.center_supported(bpy.types.SpaceView3D))


class VIEW3D_OT_axismeld_status_snap(Operator):
    bl_idname = 'view3d.axismeld_status_snap'
    bl_label = 'Viewport Snapping'
    bl_options = {'INTERNAL'}
    target: StringProperty(options=_hidden)
    stamp: StringProperty(options=_hidden)

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        if properties.target not in _TARGETS:
            return ''
        if properties.target == 'CENTER':
            return _caption(context, 'CENTER') + '\n' + _t(
                context, tool_snap.CENTER_HINT,
                '仅在物体模式或网格编辑下普通移动时，吸附到鼠标射线上最近网格的前后表面中点。'
                '单层无厚度不命中。按住 X/C/V 临时覆盖，优先于 J 和激活参考曲面，再次单击解除。') + '\n' + _t(
                    context, 'Ordinary move only. Excludes Shift duplicate/extrude, pivots and placement.',
                    '仅普通移动。Shift 复制或挤出、轴心和创建放点不使用投影中心。')
        hint = _t(context,
                  'This view only. Click again to clear. Held snap keys take priority.\n'
                  'Object and mesh edits: move, rotate, scale and supported Shift handle drags to duplicate or extrude.\n'
                  'Also used for pivot placement and EP points. Arcs project onto their drawing plane.',
                  '仅当前视图，再次单击解除。按住临时吸附键优先。\n'
                  '适用于物体和网格编辑的普通移动、旋转、缩放，以及可用的 Shift 拖动手柄复制或挤出。\n'
                  '也用于轴心定位和 EP 曲线放点。圆弧将命中点投回绘制平面。')
        if properties.target in {'GRID', 'VERTEX'}:
            hint += '\n' + _t(context, 'Default Multi-Cut: free point placement, not loop insertion.',
                               '默认多切割可用于自由放点，不用于插入循环边。')
        return _caption(context, properties.target) + '\n' + hint

    def execute(self, context):
        from .space_axismeld_shelf import _redraw
        source = menubar_runtime.resolve_source(context)
        active = current(context, source)
        if (active is None or self.target not in _TARGETS or not self.stamp or
                (self.target == 'CENTER' and not _can_center(context, active)) or
                self.stamp != _capture(context, source, active)):
            return {'CANCELLED'}
        view = source.area.spaces.active
        view.axismeld_snap_target = 'OFF' if active == self.target else self.target
        source.area.tag_redraw()
        _redraw(context)
        return {'FINISHED'}


def _button(layout, context, key, active, stamp, *, text=False):
    _, _, _, icon, _ = _TARGETS[key]
    label = _caption(context, key)
    cell = layout.row(align=True)
    if key == 'CENTER':
        cell.enabled = _can_center(context, active)
    cell.context_string_set('axismeld_help', label)
    op = cell.operator('view3d.axismeld_status_snap', text=label if text else '', translate=False,
                       icon=icon, depress=active == key)
    op.stamp, op.target = stamp, key


def _live_button(row, context, source):
    from .space_axismeld_layout import _status_live_rows, _t
    item = next((record for record in _status_live_rows(context, source) if record[1][0] <= 0), None)
    cell = row.row(align=True)
    cell.enabled = item is not None
    clear = bool(item and item[1][0] == 0)
    label = (_t(context, 'Clear Live Surface', '取消激活参考曲面') if clear else
             _t(context, 'Make Active Mesh Live', '激活当前网格作为参考曲面'))
    if item:
        label += ' · ' + item[2]
    cell.context_string_set('axismeld_help', label)
    op = cell.operator('view3d.axismeld_status_live', text='', icon='MOD_SHRINKWRAP', depress=clear)
    if item:
        op.identity = item[0]


def draw_strip(layout, context, source, active, hidden):
    row = layout.row(align=True)
    row.context_string_set('axismeld_status_live', '1')
    stamp = _capture(context, source, active)
    for key, item in _TARGETS.items():
        # A hidden pin still needs a way out, including after workspace restoration.
        if item[0] not in hidden or key == active:
            _button(row, context, key, active, stamp)
    if 'view_live' not in hidden:
        _live_button(row, context, source)
    row.menu('AXISMELD_MT_snap_targets', text='', icon='DOWNARROW_HLT')


def draw_active(layout, context, source, active):
    if active in _TARGETS:
        _button(layout, context, active, active, _capture(context, source, active))


def highlighted(context, source, active):
    # The same startup scripts may be loaded by a previous build during an upgrade.
    read_held = getattr(context.window, 'axismeld_held_snap_target', None)
    held = read_held(source.area) if read_held else 'OFF'
    return active if held == 'OFF' else held


def draw_header(layout, context):
    from .space_axismeld_layout import is_maya_panel
    if not is_maya_panel(context):
        return
    source = menubar_runtime.resolve_source(context)
    active = current(context, source)
    if active is None or source.area != context.area:
        return
    stamp = _capture(context, source, active)
    shown = highlighted(context, source, active)
    row = layout.row(align=True)
    for key in ('GRID', 'CURVE', 'VERTEX'):
        _button(row, context, key, shown, stamp)


def draw_choices(layout, context, *, compact=False):
    from .space_axismeld_layout import _t
    source = menubar_runtime.resolve_source(context)
    active = current(context, source)
    if active is None:
        return
    stamp = _capture(context, source, active)
    layout.label(text=_t(context, 'Snap in This View', '当前视图吸附'), translate=False)
    buttons = layout.row(align=True) if compact else layout
    shown = highlighted(context, source, active)
    for key in _TARGETS:
        _button(buttons, context, key, shown, stamp, text=not compact)
    layout.separator()


def draw_mode(layout, context, hidden):
    from .space_axismeld_layout import _t
    layout.operator('wm.axismeld_status_button', text=_t(context, 'Blender Snap Buttons', 'Blender 吸附按钮'),
                    translate=False, icon='CHECKBOX_DEHLT' if NATIVE in hidden else 'CHECKBOX_HLT').key = NATIVE


class AXISMELD_MT_snap_targets(Menu):
    bl_label = 'Snapping'

    def draw(self, context):
        from .space_axismeld_layout import _status_hidden, _status_live_menu, _t
        layout = self.layout
        settings = context.tool_settings
        layout.prop(settings, 'use_snap', text=_t(context, 'Shared Snapping', '共享吸附'), translate=False)
        layout.prop_menu_enum(settings, 'snap_elements', text=_t(context, 'Blender Snap Targets', 'Blender 吸附目标'),
                              translate=False)
        draw_mode(layout, context, _status_hidden(context.workspace))
        _status_live_menu(layout, context)


classes = (VIEW3D_OT_axismeld_status_snap, AXISMELD_MT_snap_targets)
