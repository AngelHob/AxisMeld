# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session-only playback display controls for collection rows."""

from hashlib import sha256

from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy.types import Menu, Operator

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


_ACTIONS = {
    'SHOW': ('Show Selected Layers During Playback', '播放时显示所选层', 'HIDE_OFF'),
    'HIDE': ('Hide Selected Layers During Playback', '播放时隐藏所选层', 'HIDE_ON'),
    'ONLY': ('Show Only Selected Layers During Playback', '播放时仅显示所选层', 'SOLO_ON'),
}
_ERRORS = (RuntimeError, TypeError, ReferenceError, ValueError, AttributeError)


def _selection(context, state):
    return sha256(repr((_origin(context), state.row, state.revision,
                        sorted(state.selected))).encode()).hexdigest()


def _plans(context, state):
    from .space_axismeld_layer_bar import _identity

    if not state.selected:
        return {}
    # Occurrence tokens preserve the selected path. P itself belongs to a Collection.
    wm, scene = context.window_manager, context.scene
    rows, collections, hidden = {}, {}, {}
    selected, branches = set(), set()
    pending = [(context.view_layer.layer_collection, '')]
    while pending:
        parent, parent_token = pending.pop()
        for layer in parent.children:
            collection = layer.collection
            if layer.exclude or collection.hide_viewport:
                continue
            token = _identity(layer)
            uid = collection.session_uid
            rows[token] = parent_token, uid, layer.name
            if uid not in collections:
                collections[uid] = collection
                hidden[uid] = wm.axismeld_playback_hidden(scene, collection)
            if token in state.selected:
                selected.add(token)
            if token in selected or parent_token in branches:
                branches.add(token)
            if layer.children:
                pending.append((layer, token))
    if selected != state.selected:
        return {}

    # Children always follow their parents in rows, even with several occurrences of the same ID.
    needed = selected.copy()
    for token in reversed(rows):
        if token in needed:
            needed.add(rows[token][0])
    keep = branches | needed
    blocked = {uid for token, (parent, uid, _) in rows.items() if parent in keep and token not in keep}
    # Required paths win over a competing link. Don't rewrite descendants behind a closed branch.
    desired = {
        'SHOW': {rows[token][1]: False for token in needed if token},
        'HIDE': {rows[token][1]: True for token in selected},
        'ONLY': {uid: True for uid in blocked} | {rows[token][1]: False for token in keep if token},
    }
    source = _selection(context, state)
    plans = {}
    for action, targets in desired.items():
        changes = [(collection, hidden[uid], targets[uid]) for uid, collection in collections.items()
                   if uid in targets and hidden[uid] != targets[uid]]
        if changes:
            snapshot = tuple((token, parent, uid, name, hidden[uid], targets[uid])
                             for token, (parent, uid, name) in rows.items() if uid in targets)
            stamp = sha256(repr((source, action, snapshot)).encode()).hexdigest()
            plans[action] = stamp, changes
    return plans


def _apply(context, changes):
    wm, scene = context.window_manager, context.scene
    read = wm.axismeld_playback_hidden
    write = wm.axismeld_set_playback_hidden
    attempted = []
    try:
        for collection, old, new in changes:
            attempted.append((collection, old))
            if not write(scene, collection, new) or read(scene, collection) != new:
                raise RuntimeError
        return
    except _ERRORS:
        restored = True
        for collection, old in reversed(attempted):
            try:
                if read(scene, collection) != old:
                    write(scene, collection, old)
                if read(scene, collection) != old:
                    restored = False
            except _ERRORS:
                restored = False
        if not restored:
            raise ValueError(_t(context, 'Some playback switches could not be restored. Review the P column',
                                '部分播放开关未能恢复，请查看 P 列')) from None
        raise ValueError(_t(context, 'Playback switches unchanged', '未更改播放开关')) from None


class AXISMELD_OT_layer_playback_batch(Operator):
    bl_idname = 'axismeld.layer_playback_batch'
    bl_label = 'Layer Playback Display'
    bl_options = {'INTERNAL'}

    action: EnumProperty(items=[(key, item[0], '') for key, item in _ACTIONS.items()], options=_HIDDEN)
    source: StringProperty(options=_HIDDEN)

    @classmethod
    def poll(cls, context):
        return _supported(context) and not context.window_manager.is_interface_locked

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'ONLY':
            detail = _t(context, 'Enable selected branches, children and parents. Objects directly in the root '
                        'or parents and objects on other visible paths can remain visible.',
                        '开启所选分支、子层和父路径。根或父层的直属物体及其他可见路径中的物体仍可显示。')
        elif properties.action == 'SHOW':
            detail = _t(context, 'Enable selected layers and their parent paths. Keep other child switches.',
                        '开启所选层及必要的父路径，保留其他子层开关。')
        else:
            detail = _t(context, 'Disable selected layers only. Other visible paths can still show their objects.',
                        '只关闭所选层。其他可见路径仍可显示其中的物体。')
        return detail + _t(context, ' P is shared across collection links in this scene for this session. '
                           'Only affects Maya Wireframe and Solid playback in Object Mode. Keeps eyes and rendering',
                           'P 在本次会话的当前场景按集合同步，仅影响物体模式 Maya 线框和实体视区播放，保留眼睛和渲染')

    def execute(self, context):
        from .space_axismeld_layer_bar import _display
        plan = _plans(context, _display(context)).get(self.action)
        if not plan or self.source != plan[0]:
            self.report({'WARNING'}, _t(context, 'Layers changed. Reopen the menu', '层已变化，请重新打开菜单'))
            return {'CANCELLED'}
        try:
            _apply(context, plan[1])
        except ValueError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class VIEW3D_MT_axismeld_layer_playback(Menu):
    bl_label = 'Layer Playback Display'

    def draw(self, context):
        from .space_axismeld_layer_bar import _display
        state = _display(context)
        if not _supported(context) or _selection(context, state) != getattr(context, 'axismeld_p_origin', ''):
            return
        layout = self.layout
        plans = _plans(context, state)
        layout.operator_context = 'EXEC_DEFAULT'
        for key, (en, zh, icon) in _ACTIONS.items():
            row = layout.row()
            row.enabled = key in plans
            op = row.operator('axismeld.layer_playback_batch', text=_t(context, en, zh),
                              translate=False, icon=icon)
            op.action, op.source = key, plans[key][0] if key in plans else ''
        layout.separator()
        draw_reset(layout, context)


def draw_menu(layout, context, state):
    if _supported(context):
        row = layout.row()
        row.context_string_set('axismeld_p_origin', _selection(context, state))
        row.menu('VIEW3D_MT_axismeld_layer_playback', text=_t(context, 'Playback Display (P)', '播放显示 (P)'),
                 translate=False)


classes = (AXISMELD_OT_layer_playback, AXISMELD_OT_layer_playback_batch, VIEW3D_MT_axismeld_layer_playback)
