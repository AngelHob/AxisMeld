# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Visibility of explicitly issued, session-only parameter point empties."""

from collections import OrderedDict

import bpy
from bpy.app.handlers import persistent

from .construction_visibility import _LayerVisibility, _reachable, _snapshot, _supported, _text


_issued = OrderedDict()
_hidden = {}


def register_points(context, created):
    """Called only after the whole LOCATORS batch is linked and visible."""
    scene = context.scene.session_uid
    receipts = {obj.session_uid: (scene, obj.as_pointer()) for obj in created}
    _issued.update(receipts)
    while len(_issued) > 4096:
        uid, _ = _issued.popitem(last=False)
        _hidden.pop(uid, None)


@persistent
def _clear(_):
    _issued.clear()
    _hidden.clear()


def _layer_key(scene, layer):
    return scene.session_uid, layer.as_pointer(), layer.name


@persistent
def _forget_visible(scene, depsgraph):
    if not _hidden:
        return
    layer = scene.view_layers.get(depsgraph.view_layer.name)
    if not layer:
        return
    key = _layer_key(scene, layer)
    for uid, (owner, name) in tuple(_hidden.items()):
        if key != owner:
            continue
        obj = layer.objects.get(name)
        if not obj or obj.session_uid != uid or not obj.hide_get(view_layer=layer):
            _hidden.pop(uid, None)


_handlers = (
    (bpy.app.handlers.load_pre, _clear),
    (bpy.app.handlers.undo_pre, _clear),
    (bpy.app.handlers.redo_pre, _clear),
    (bpy.app.handlers.depsgraph_update_post, _forget_visible),
)


def _allowed(context, show):
    if not _supported(context, controls=True):
        return False
    view = context.space_data
    if not view.overlay.show_overlays or not view.overlay.show_extras:
        return False
    if show:
        return True
    return (not view.region_quadviews and
            not any(area.type == 'VIEW_3D' and area != context.area
                    for window in context.window_manager.windows
                    if window.scene == context.scene and window.view_layer == context.view_layer
                    for area in window.screen.areas))


def _batch(context, show):
    layer = context.view_layer
    key = _layer_key(context.scene, layer)
    targets = []
    if not _issued or (show and not _hidden):
        return targets
    for obj in layer.objects:
        uid = obj.session_uid
        if _issued.get(uid) != (key[0], obj.as_pointer()):
            continue
        if (obj.type != 'EMPTY' or obj.mode != 'OBJECT' or obj.data or obj.library or
                obj.override_library or not obj.is_editable or obj.instance_type != 'NONE' or
                obj.instance_collection or obj.empty_display_type != 'PLAIN_AXES' or
                obj.animation_data or obj.parent or obj.constraints or not obj.hide_render or
                obj.hide_viewport or obj.hide_get(view_layer=layer) != show):
            continue
        if show:
            if _hidden.get(uid) != (key, obj.name):
                continue
        elif uid in _hidden or not obj.visible_get(view_layer=layer, viewport=context.space_data):
            continue
        targets.append(obj)
    return _reachable(layer, targets) if show else targets


class VIEW3D_OT_axismeld_position_markers(_LayerVisibility, bpy.types.Operator):
    bl_idname = 'view3d.axismeld_position_markers'
    bl_label = 'Parameter Point Markers'
    bl_options = {'INTERNAL', 'UNDO'}
    _controls = True

    @classmethod
    def register(cls):
        for handlers, callback in _handlers:
            if callback not in handlers:
                handlers.append(callback)

    @classmethod
    def unregister(cls):
        _clear(None)
        for handlers, callback in _handlers:
            if callback in handlers:
                handlers.remove(callback)

    def invoke(self, context, _event):
        if not _allowed(context, self.show):
            return {'CANCELLED'}
        targets = _batch(context, self.show)
        if not targets:
            self.report({'INFO'}, _text(
                context, 'No eligible parameter markers. After undo or reopening, use the Outliner.',
                '没有符合条件的参数点标记。撤销或重开后请使用大纲视图。'))
            return {'CANCELLED'}
        self._source = _snapshot(context, targets)
        self._restore = self.show
        title = (_text(context, 'Restore Parameter Point Markers', '恢复参数点定位标记') if self.show else
                 _text(context, 'Hide Parameter Point Markers', '隐藏参数点定位标记'))
        return context.window_manager.invoke_props_dialog(self, width=520, title=title)

    def draw(self, context):
        self._draw_list(context, _text(
            context, 'Only listed parameter points in this view layer', '只处理当前视层名单中的参数点'))
        self.layout.label(text=_text(context, 'After undo or reopening, use the Outliner.',
                                     '撤销或重开后请使用大纲视图。'), translate=False)

    def execute(self, context):
        if not _allowed(context, self.show) or getattr(self, '_restore', None) != self.show:
            return {'CANCELLED'}
        targets = _batch(context, self.show)
        if not targets or self._source != _snapshot(context, targets):
            self.report({'WARNING'}, _text(context, 'Marker list changed. Reopen the menu.',
                                           '标记名单已变化，请重新打开菜单。'))
            return {'CANCELLED'}
        key = _layer_key(context.scene, context.view_layer)
        receipts = {obj.session_uid: (key, obj.name) for obj in targets}
        result = self._apply(context, targets, _text(
            context, 'Marker visibility changed unexpectedly', '标记可见性发生意外变化'))
        if 'FINISHED' in result:
            if self.show:
                for uid in receipts:
                    _hidden.pop(uid, None)
            else:
                _hidden.update(receipts)
        return result


COMMAND_POLLS = {
    'display.hide_position_markers': lambda context: _allowed(context, False),
    'display.show_position_markers': lambda context: _allowed(context, True),
}
