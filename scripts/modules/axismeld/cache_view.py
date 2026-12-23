# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirm a viewport-only modifier switch on selected meshes."""

import bpy
from bpy.props import BoolProperty, IntProperty

from . import context_history as history, context_view, menubar_runtime
from .context_history import _text


_TYPES = {'MESH_CACHE': 'Mesh Cache', 'MESH_SEQUENCE_CACHE': 'Mesh Sequence Cache'}
_PAGE = 8
_EMPTY = 'Select a visible mesh with a cache modifier to change'
_UNSAFE = 'Use local editable mesh objects without animated cache visibility or NLA tracks'


def _animated(obj, modifiers):
    data = obj.animation_data
    if not data:
        return False
    if data.nla_tracks or data.use_tweak_mode:
        return True
    paths = {m.path_from_id('show_viewport') for m in modifiers}
    if any(fc.data_path in paths for fc in data.drivers):
        return True
    if data.action and data.action_slot:
        for layer in data.action.layers:
            for strip in layer.strips:
                if strip.type != 'KEYFRAME':
                    return True
                bag = strip.channelbag(data.action_slot)
                if bag and any(fc.data_path in paths for fc in bag.fcurves):
                    return True
    return False


def _scope(context, enable):
    if (context.mode != 'OBJECT' or context.area.type != 'VIEW_3D' or context.region.type != 'WINDOW' or
            not context.scene.is_editable or context.screen.is_animation_playing or
            context.window_manager.is_interface_locked or not context.preferences.edit.use_global_undo or
            not context.preferences.edit.undo_steps):
        raise ValueError('Stop playback and use Object Mode in an editable scene with Undo enabled')
    selected = tuple(sorted(context.selected_objects, key=lambda obj: obj.session_uid))
    changes = []
    for obj in selected:
        if obj.type != 'MESH':
            continue
        mods = tuple(m for m in obj.modifiers if m.type in _TYPES and m.show_viewport != enable)
        if not mods:
            continue
        if (obj.mode != 'OBJECT' or obj.is_evaluated or not obj.is_editable or obj.library or
                obj.override_library or obj.hide_select or obj.data.is_editmode or
                context_view.camera_hidden(context, obj) or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                any(m.is_property_readonly('show_viewport') for m in mods) or _animated(obj, mods)):
            raise ValueError(_UNSAFE)
        changes.append((obj, mods))
    if not changes:
        raise ValueError(_EMPTY)
    return selected, changes


def available(context, enable):
    try:
        _scope(context, enable)
    except ValueError as error:
        return False, str(error)
    except history._ERRORS:
        return False, _UNSAFE
    return True, ''


def _binding(mod):
    if mod.type == 'MESH_CACHE':
        return mod.cache_format, mod.filepath
    cache = mod.cache_file
    return (cache.session_uid if cache else 0, cache.filepath if cache else '', mod.object_path)


def _plan(context, enable):
    selected, changes = _scope(context, enable)
    selectable = context_view.selectable(context)
    rows, targets = [], []
    for obj, mods in changes:
        if obj not in selectable or tuple(obj.users_scene) != (context.scene,):
            raise ValueError(_UNSAFE)
        owner = history._identity(obj)
        for mod in mods:
            rows.append((owner, mod.type, mod.name, mod.persistent_uid, mod.as_pointer(),
                         mod.show_viewport, mod.show_render, _binding(mod)))
            targets.append(mod)
    return (context.workspace.session_uid, enable, tuple(o.session_uid for o in selected), tuple(rows)), targets


class OBJECT_OT_axismeld_cache_view(bpy.types.Operator):
    bl_idname = 'object.axismeld_cache_view'
    bl_label = 'Mesh Cache Modifiers in Viewports'
    bl_options = {'UNDO', 'INTERNAL'}

    enable: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._before, _ = _plan(context, self.enable)
        except history._ERRORS:
            self.report({'WARNING'}, _text(context, 'Use selectable cache owners in one scene',
                                          '请选择仅属于当前场景且可选的缓存物体'))
            return {'CANCELLED'}
        title = (_text(context, 'Enable Mesh Cache Modifiers', '启用网格缓存修改器') if self.enable else
                 _text(context, 'Disable Mesh Cache Modifiers', '禁用网格缓存修改器'))
        return context.window_manager.invoke_props_dialog(self, width=470, title=title, translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=_text(context, 'All viewports and instances. Render switches stay unchanged.',
                                '影响所有视窗和实例，渲染开关不变。'), translate=False)
        if self.enable:
            layout.label(text=_text(context, 'Includes manually disabled modifiers. May read cache files.',
                                    '包含手动禁用的修改器，可能读取缓存文件。'), icon='INFO', translate=False)
        rows = self._before[-1]
        pages = (len(rows) + _PAGE - 1) // _PAGE
        layout.label(text=_text(context, 'Modifiers to change', '将更改的修改器') + f' · {len(rows)}',
                     translate=False)
        if pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页码') + f' / {pages}', translate=False)
        start = (min(pages, self.page) - 1) * _PAGE
        for owner, kind, name, *_ in rows[start:start + _PAGE]:
            layout.label(text=f'{owner[0][2]}  ·  {name}  ({_TYPES[kind]})', translate=False)

    def check(self, context):
        self.page = min(self.page, (len(self._before[-1]) + _PAGE - 1) // _PAGE)
        return True

    def execute(self, context):
        try:
            source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
            if source:
                with menubar_runtime._override(source):
                    current, targets = _plan(bpy.context, self.enable)
                    if current == self._before:
                        # All listed switches are still opposite to the requested state.
                        return history._bulk_apply(self, bpy.context, targets, self.enable)
        except history._ERRORS:
            pass
        self.report({'WARNING'}, _text(context, 'Cache targets changed or unavailable. Reopen the menu.',
                                      '缓存目标已变化或不可用，请重新打开菜单。'))
        return {'CANCELLED'}


classes = (OBJECT_OT_axismeld_cache_view,)
