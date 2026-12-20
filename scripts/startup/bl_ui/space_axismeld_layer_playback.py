# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session-only playback display controls for collection rows."""

from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator

from .space_axismeld_layout import _t, is_maya_panel


_HIDDEN = {'HIDDEN', 'SKIP_SAVE'}
_METHODS = ('axismeld_playback_hidden', 'axismeld_set_playback_hidden', 'axismeld_clear_playback_hidden')


def _supported(context):
    return bool(context.area and context.area.type == 'VIEW_3D' and is_maya_panel(context) and
                context.space_data == context.area.spaces.active and
                context.window.scene == context.scene and context.window.view_layer == context.view_layer and
                all(callable(getattr(context.window_manager, name, None)) for name in _METHODS))


def _origin(context):
    from .space_axismeld_layer_edit import _source
    return repr((_source(context), context.workspace.session_uid))


class AXISMELD_OT_layer_playback(Operator):
    bl_idname = 'axismeld.layer_playback'
    bl_label = 'Layer Playback Display'
    bl_options = {'INTERNAL'}

    source: StringProperty(options=_HIDDEN)
    token: StringProperty(options=_HIDDEN)
    title: StringProperty(options=_HIDDEN)
    hidden: BoolProperty(options=_HIDDEN)
    reset: BoolProperty(options=_HIDDEN)

    @classmethod
    def poll(cls, context):
        return _supported(context) and not context.window_manager.is_interface_locked

    @classmethod
    def description(cls, context, properties):
        if properties.reset:
            return _t(context,
                      'Restore all P switches in this scene for this session. Keep normal visibility and rendering',
                      '恢复本次会话中当前场景的全部 P 开关，保留常规可见性和渲染设置')
        action = (_t(context, 'Allow during playback', '允许播放时显示') if properties.hidden else
                  _t(context, 'Hide during playback', '播放时隐藏'))
        return action + _t(context,
                           '. Shared in this scene for this session. Object Mode in Maya Wireframe or Solid views only. '
                           'Hidden parents block this path. Other visible collection paths still show the object',
                           '。本次会话内同场景共享，仅在物体模式的 Maya 线框或实体视区播放时生效。'
                           '父层关闭会挡住此路径，物体仍可通过其他可见集合显示')

    def execute(self, context):
        from .space_axismeld_layer_bar import _row

        if self.source != _origin(context):
            return {'CANCELLED'}
        wm, scene = context.window_manager, context.scene
        if self.reset:
            if self.token or self.title:
                return {'CANCELLED'}
            changed = wm.axismeld_clear_playback_hidden(scene)
        else:
            _, layer = _row(context, self.token)
            if (not layer or layer.name != self.title or
                    wm.axismeld_playback_hidden(scene, layer.collection) != self.hidden):
                return {'CANCELLED'}
            changed = wm.axismeld_set_playback_hidden(scene, layer.collection, not self.hidden)
        return {'FINISHED'} if changed else {'CANCELLED'}


def draw_button(row, context, layer):
    from .space_axismeld_layer_bar import _identity

    if not _supported(context):
        return
    hidden = context.window_manager.axismeld_playback_hidden(context.scene, layer.collection)
    button = row.row(align=True)
    button.ui_units_x = 1.1
    button.operator_context = 'EXEC_DEFAULT'
    op = button.operator('axismeld.layer_playback', text='–' if hidden else 'P',
                         translate=False, depress=not hidden)
    op.source, op.token, op.title = _origin(context), _identity(layer), layer.name
    op.hidden, op.reset = hidden, False


def draw_reset(layout, context):
    if not _supported(context):
        return
    row = layout.row()
    row.operator_context = 'EXEC_DEFAULT'
    op = row.operator('axismeld.layer_playback', icon='LOOP_BACK', translate=False,
                      text=_t(context, 'Restore All P Switches (Playback)', '恢复全部 P（播放显示）'))
    op.source, op.reset = _origin(context), True


classes = (AXISMELD_OT_layer_playback,)
