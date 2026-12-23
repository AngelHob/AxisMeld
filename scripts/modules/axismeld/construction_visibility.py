# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Layer-local visibility for explicit guides, modifier controls and bound mesh targets."""

from bpy.props import BoolProperty, EnumProperty, IntProperty
from bpy.types import Operator


GUIDE = '_axismeld_construction_plane_v1'
_PAGE = 8


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _supported(context, controls=False):
    view = context.space_data
    return bool(context.window and context.area and context.area.type == 'VIEW_3D' and
                context.scene and context.scene.is_editable and context.mode == 'OBJECT' and
                view and view.type == 'VIEW_3D' and
                (view.show_object_viewport_empty if controls else view.show_object_viewport_mesh) and
                not view.local_view and not view.use_local_collections)


def _targets(context, show):
    layer = context.view_layer
    view = context.space_data
    targets = []
    for obj in layer.objects:
        if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.get(GUIDE) is not True or
                obj.library or obj.override_library or not obj.is_editable or obj.hide_viewport or
                obj.hide_get(view_layer=layer) != show):
            continue
        if show or obj.visible_get(view_layer=layer, viewport=view):
            targets.append(obj)

    return _reachable(layer, targets) if show and targets else targets


def _control_targets(context, show, group):
    layer = context.view_layer
    view = context.space_data
    targets = set()
    for owner in layer.objects:
        for mod in owner.modifiers:
            if mod.type == 'HOOK' and group in {'ALL', 'HOOK'} and not mod.subtarget:
                obj = mod.object
            elif mod.type == 'SIMPLE_DEFORM' and group in {'ALL', 'NONLINEAR'}:
                obj = mod.origin
            elif mod.type == 'WAVE' and group in {'ALL', 'NONLINEAR'}:
                obj = mod.start_position_object
            else:
                continue
            if (not obj or obj.type != 'EMPTY' or obj.data or obj.empty_display_type == 'IMAGE' or
                    obj.instance_type != 'NONE' or obj.instance_collection or obj.mode != 'OBJECT' or
                    obj.library or obj.override_library or not obj.is_editable or obj.hide_viewport or
                    obj.hide_get(view_layer=layer) != show):
                continue
            if show or obj.visible_get(view_layer=layer, viewport=view):
                targets.add(obj)
    return _reachable(layer, targets) if show and targets else targets


def _reachable(layer, targets):
    if targets:
        # A hidden Base cannot pass visible_get. Check for a visible collection
        # path without transiently showing the object or any parent collection.
        wanted = set(targets)
        reachable = set()
        # layer_collection_sync sets the visible runtime bit on children only.
        # A fresh scene's master can report False even with visible direct members.
        root = layer.layer_collection
        pending = [root]
        while pending:
            branch = pending.pop()
            if branch.exclude or (branch != root and not branch.visible_get()):
                continue
            reachable.update(obj for obj in branch.collection.objects if obj in wanted)
            pending.extend(branch.children)
        targets = [obj for obj in targets if obj in reachable]
    return targets


def _snapshot(context, targets):
    layer = context.view_layer
    rows = tuple(sorted((obj.name, obj.session_uid, obj.data.session_uid if obj.data else 0) for obj in targets))
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.space_data.as_pointer(), context.scene.session_uid, layer.as_pointer(), layer.name, rows)


class _LayerVisibility:
    _controls = False
    show: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(min=1, default=1, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _supported(context, cls._controls)

    def _batch(self, context):
        if self._controls:
            return _control_targets(context, self.show, self.group)
        return _targets(context, self.show)

    def invoke(self, context, _event):
        if not self.show:
            return self.execute(context)
        targets = self._batch(context)
        if not targets:
            if self._controls:
                self.report({'INFO'}, _text(context, 'No hidden control empties to show', '没有可显示的控制空物体'))
                return {'CANCELLED'}
            self.report({'INFO'}, _text(context, 'No hidden construction planes to show',
                                        '没有可恢复的已隐藏构建平面'))
            return {'CANCELLED'}
        self._source = _snapshot(context, targets)
        title = (_text(context, 'Show Control Empties', '显示控制空物体') if self._controls else
                 _text(context, 'Show Construction Planes', '显示构建平面'))
        return context.window_manager.invoke_props_dialog(
            self, width=520, title=title,
            confirm_text=_text(context, 'Show All Listed', '显示名单中的全部对象'))

    def draw(self, context):
        note = (_text(context, 'Includes manually hidden control empties in this view layer',
                      '包括本视层内此前手动隐藏的控制空物体') if self._controls else
                _text(context, 'Includes manually hidden planes in this view layer',
                      '包括本视层内此前手动隐藏的构建平面'))
        self._draw_list(context, note)

    def _draw_list(self, context, note):
        layout = self.layout
        rows = self._source[-1]
        layout.label(text=note, icon='INFO', translate=False)
        layout.label(text=f'{self._source[-2]}  ({len(rows)})', translate=False)
        pages = (len(rows) + _PAGE - 1) // _PAGE
        if pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页码') + f' (1–{pages})', translate=False)
        start = (min(pages, self.page) - 1) * _PAGE
        for name, _, _ in rows[start:start + _PAGE]:
            layout.label(text=name, icon='EMPTY_DATA' if self._controls else 'MESH_PLANE', translate=False)

    def check(self, context):
        pages = (len(self._source[-1]) + _PAGE - 1) // _PAGE
        if self.page > pages:
            self.page = pages
            return True
        return False

    def execute(self, context):
        if not _supported(context, self._controls):
            return {'CANCELLED'}
        targets = self._batch(context)
        if self.show and getattr(self, '_source', None) != _snapshot(context, targets):
            if self._controls:
                self.report({'WARNING'}, _text(context, 'Controls changed. Reopen the menu.',
                                               '控制空物体名单已变化，请重新打开菜单。'))
                return {'CANCELLED'}
            self.report({'WARNING'}, _text(context, 'Construction plane list changed. Reopen the menu.',
                                           '构建平面名单已变化，请重新打开菜单。'))
            return {'CANCELLED'}
        if not targets:
            if self._controls:
                self.report({'INFO'}, _text(context, 'No visible control empties to hide', '没有可隐藏的控制空物体'))
                return {'CANCELLED'}
            self.report({'INFO'}, _text(context, 'No visible construction planes to hide',
                                        '没有可隐藏的可见构建平面'))
            return {'CANCELLED'}

        return self._apply(context, targets)

    def _apply(self, context, targets, error_message=None):
        layer = context.view_layer
        before = [(obj, obj.select_get(view_layer=layer)) for obj in targets]
        try:
            for obj in targets:
                obj.hide_set(not self.show, view_layer=layer)
            layer.update()
            if any(obj.hide_get(view_layer=layer) == self.show or
                   (self.show and not obj.visible_get(view_layer=layer, viewport=context.space_data))
                   for obj in targets):
                if error_message:
                    raise RuntimeError(error_message)
                if self._controls:
                    raise RuntimeError(_text(context, 'Control visibility changed unexpectedly',
                                             '控制空物体可见性发生意外变化'))
                raise RuntimeError(_text(context, 'Construction plane visibility changed unexpectedly',
                                         '构建平面可见性发生意外变化'))
        except RuntimeError as error:
            for obj in targets:
                obj.hide_set(self.show, view_layer=layer)
            layer.update()
            for obj, selected in before:
                if selected != obj.select_get(view_layer=layer):
                    obj.select_set(selected, view_layer=layer)
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class VIEW3D_OT_axismeld_m3_construction_visibility(_LayerVisibility, Operator):
    bl_idname = 'view3d.axismeld_m3_construction_visibility'
    bl_label = 'Construction Planes'
    bl_options = {'INTERNAL', 'UNDO'}


class VIEW3D_OT_axismeld_m3_control_visibility(_LayerVisibility, Operator):
    bl_idname = 'view3d.axismeld_m3_control_visibility'
    bl_label = 'Deformer Control Empties'
    bl_options = {'INTERNAL', 'UNDO'}
    _controls = True
    group: EnumProperty(items=(('ALL', 'Hook and Nonlinear', ''), ('HOOK', 'Hook', ''),
                               ('NONLINEAR', 'Simple Deform and Wave', '')),
                        options={'HIDDEN', 'SKIP_SAVE'})


# No RNA references survive the dialog. Layer receipts are deliberately
# session-only and never grant permission to show anything without confirmation.
_hidden_targets = {}


def _local_mesh(obj):
    return (obj and obj.type == 'MESH' and obj.mode == 'OBJECT' and obj.instance_type == 'NONE' and
            obj.is_editable and not obj.library and not obj.override_library and
            obj.data and not obj.data.library and not obj.data.override_library)


def _bound_batch(context, show):
    layer = context.view_layer
    key = (context.scene.session_uid, layer.as_pointer(), layer.name)
    saved = _hidden_targets.get(key, {})
    meshes = {obj for obj in layer.objects if _local_mesh(obj)}
    bindings = {}
    for owner in meshes:
        for mod in owner.modifiers:
            if mod.type not in {'MESH_DEFORM', 'SURFACE_DEFORM'} or not mod.is_bound:
                continue
            obj = mod.object if mod.type == 'MESH_DEFORM' else mod.target
            if obj == owner or obj not in meshes:
                continue
            bindings.setdefault(obj, []).append(
                (owner.session_uid, owner.data.session_uid, mod.type, mod.persistent_uid))

    candidates = {}
    for obj, links in bindings.items():
        if obj.hide_viewport or obj.hide_get(view_layer=layer) != show:
            continue
        identity = (obj.data.session_uid, tuple(sorted(links)))
        if show:
            if saved.get(obj.session_uid) != identity:
                continue
        elif not obj.visible_get(view_layer=layer, viewport=context.space_data):
            continue
        candidates[obj] = identity
    targets = _reachable(layer, candidates) if show else list(candidates)
    return key, targets, {obj.session_uid: candidates[obj] for obj in targets}


class VIEW3D_OT_axismeld_m3_wrap_visibility(_LayerVisibility, Operator):
    bl_idname = 'view3d.axismeld_m3_wrap_visibility'
    bl_label = 'Bound Mesh Deform Cages and Surface Deform Targets'
    bl_options = {'INTERNAL', 'UNDO'}

    def invoke(self, context, _event):
        key, targets, identities = _bound_batch(context, self.show)
        if not targets:
            message = (_text(context, 'No eligible targets hidden by this command. Use the Outliner to restore others.',
                             '没有可恢复的本命令隐藏目标。其他物体可在大纲中逐个显示。') if self.show else
                       _text(context, 'No visible bound mesh targets to hide', '没有可隐藏的已绑定网格目标'))
            self.report({'INFO'}, message)
            return {'CANCELLED'}
        self._source = _snapshot(context, targets)
        self._bindings = (key, self.show, identities)
        return context.window_manager.invoke_props_dialog(
            self, width=540,
            title=_text(context, 'Bound Mesh Deform Cages and Surface Deform Targets', '已绑定的网格变形笼与表面变形目标'),
            confirm_text=(_text(context, 'Restore Listed', '恢复名单中的目标') if self.show else
                          _text(context, 'Hide Listed', '隐藏名单中的目标')))

    def draw(self, context):
        note = (_text(context, 'Check for targets manually hidden again since this command ran.',
                      '请核对名单，目标可能曾被再次手动隐藏。') if self.show else
                _text(context, 'Hides each entire target mesh in this view layer, even if used elsewhere.',
                      '本视层会隐藏整个目标网格，包括兼有其他用途的物体。'))
        self._draw_list(context, note)

    def execute(self, context):
        if not _supported(context):
            return {'CANCELLED'}
        key, targets, identities = _bound_batch(context, self.show)
        if (not targets or getattr(self, '_source', None) != _snapshot(context, targets) or
                getattr(self, '_bindings', None) != (key, self.show, identities)):
            self.report({'WARNING'}, _text(context, 'Deform targets changed. Reopen the menu.',
                                           '变形目标发生变化，请重新打开菜单。'))
            return {'CANCELLED'}
        remaining = _hidden_targets.get(key, {}).copy()
        if self.show:
            for uid in identities:
                remaining.pop(uid, None)
        else:
            remaining.update(identities)
        result = self._apply(context, targets, _text(
            context, 'Deform target visibility changed unexpectedly', '变形目标可见性发生意外变化'))
        if 'FINISHED' in result:
            _hidden_targets.pop(key, None)
            if remaining:
                _hidden_targets[key] = remaining
                if len(_hidden_targets) > 32:
                    _hidden_targets.pop(next(iter(_hidden_targets)))
        return result
