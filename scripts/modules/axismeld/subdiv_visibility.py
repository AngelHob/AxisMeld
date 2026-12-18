# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Current-layer visibility for explicitly registered subdivision preview objects."""

import bpy
from bpy.app.handlers import persistent

from . import smooth_display, smooth_proxy
from .construction_visibility import _LayerVisibility, _reachable, _snapshot, _supported, _text


_hidden = {}


def _key(scene, layer):
    return scene.session_uid, layer.as_pointer(), layer.name


@persistent
def _clear(_):
    _hidden.clear()


@persistent
def _forget_visible(scene, depsgraph):
    if not _hidden:
        return
    layer = scene.view_layers.get(depsgraph.view_layer.name)
    if not layer:
        return
    key = _key(scene, layer)
    saved = _hidden.get(key)
    if not saved:
        return
    for uid, (name, _) in tuple(saved.items()):
        obj = layer.objects.get(name)
        if obj is None or obj.session_uid != uid or not obj.hide_get(view_layer=layer):
            saved.pop(uid, None)
    if not saved:
        _hidden.pop(key, None)


def hidden_wire(context, record, current):
    # Only accept our explicit False -> True transition on the wire itself.
    if not current or record[-1] or not current[-1] or current[:-1] != record[:-1]:
        return False
    saved = _hidden.get(_key(context.scene, context.view_layer), {})
    return saved.get(record[3]) == (record[1], ('WIRE', record))


def _allowed(context, show):
    if not _supported(context):
        return False
    if show:
        return True
    if context.space_data.region_quadviews:
        return False
    return not any(area.type == 'VIEW_3D' and area != context.area
                   for window in context.window_manager.windows
                   if window.scene == context.scene and window.view_layer == context.view_layer
                   for area in window.screen.areas)


def _identity(context, obj):
    uid = obj.session_uid
    if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.hide_viewport or
            not smooth_proxy._local(obj) or not smooth_proxy._local(obj.data) or obj.data.users != 1):
        return None
    record = smooth_proxy._pairs.get(uid)
    if record and uid == record[3] and smooth_proxy._pair(context, obj):
        return 'WIRE', record
    if uid in smooth_display._owned and len(obj.modifiers) == 1 and not obj.animation_data:
        mod = obj.modifiers[0]
        if mod.type == 'SUBSURF' and mod.show_viewport and not mod.show_render and mod.levels > 0:
            signature = smooth_display._signature(obj, mod)
            if signature == smooth_display._owned[uid] or signature in smooth_display._issued.get(uid, ()):
                return 'SMOOTH', signature
    return None


def _batch(context, show):
    layer = context.view_layer
    key = _key(context.scene, layer)
    saved = _hidden.get(key, {})
    found = {}
    for obj in layer.objects:
        uid = obj.session_uid
        if show:
            if uid not in saved:
                continue
        elif uid not in smooth_display._owned and uid not in smooth_proxy._pairs:
            continue
        if obj.hide_get(view_layer=layer) != show:
            continue
        identity = _identity(context, obj)
        if not identity:
            continue
        if show:
            if saved[uid] != (obj.name, identity):
                continue
        elif not obj.visible_get(view_layer=layer, viewport=context.space_data):
            continue
        found[obj] = (obj.name, identity)
    targets = _reachable(layer, found) if show else list(found)
    return key, targets, {obj.session_uid: found[obj] for obj in targets}


class AXISMELD_OT_subdiv_visibility(_LayerVisibility, bpy.types.Operator):
    bl_idname = 'axismeld.subdiv_visibility'
    bl_label = 'Subdivision Preview Objects in Current View Layer'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def register(cls):
        for handlers, fn in ((bpy.app.handlers.load_pre, _clear),
                             (bpy.app.handlers.depsgraph_update_post, _forget_visible)):
            if fn not in handlers:
                handlers.append(fn)

    @classmethod
    def unregister(cls):
        _hidden.clear()
        for handlers, fn in ((bpy.app.handlers.load_pre, _clear),
                             (bpy.app.handlers.depsgraph_update_post, _forget_visible)):
            if fn in handlers:
                handlers.remove(fn)

    def invoke(self, context, _event):
        if not _allowed(context, self.show):
            return {'CANCELLED'}
        key, targets, identities = _batch(context, self.show)
        if not targets:
            self.report({'INFO'}, _text(context, 'No matching preview objects. Use the Outliner for other objects.',
                                        '没有匹配的预览物体。其它物体请从大纲视图恢复。'))
            return {'CANCELLED'}
        self._source = _snapshot(context, targets)
        self._bindings = key, self.show, identities
        title = (_text(context, 'Show Subdivision Preview Objects', '显示细分预览物体') if self.show else
                 _text(context, 'Hide Subdivision Preview Objects', '隐藏细分预览物体'))
        return context.window_manager.invoke_props_dialog(self, width=520, title=title)

    def draw(self, context):
        self._draw_list(context, _text(
            context, 'Restores listed objects in all views of this layer', '在当前视层的所有视图中恢复名单内的物体')
            if self.show else _text(context, 'Hides entire objects in this layer, including previewed originals',
                                    '在当前视层隐藏整个物体，包括启用细分预览的原件'))

    def execute(self, context):
        if not _allowed(context, self.show):
            return {'CANCELLED'}
        key, targets, identities = _batch(context, self.show)
        if (not targets or getattr(self, '_source', None) != _snapshot(context, targets) or
                getattr(self, '_bindings', None) != (key, self.show, identities)):
            self.report({'WARNING'}, _text(context, 'Preview objects changed. Reopen the menu.',
                                           '预览物体已变化，请重新打开菜单。'))
            return {'CANCELLED'}
        result = self._apply(context, targets, _text(
            context, 'Preview visibility changed unexpectedly', '预览物体可见性发生意外变化'))
        if 'FINISHED' in result:
            saved = _hidden.setdefault(key, {})
            if self.show:
                for uid in identities:
                    saved.pop(uid, None)
            else:
                saved.update(identities)
            if not saved:
                _hidden.pop(key, None)
        return result


COMMAND_POLLS = {
    'display.hide_subdiv_previews': lambda context: _allowed(context, False),
    'display.show_subdiv_previews': lambda context: _allowed(context, True),
}
