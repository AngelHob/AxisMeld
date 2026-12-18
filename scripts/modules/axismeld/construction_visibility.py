# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Layer-local visibility for explicitly designated construction guides."""

from bpy.props import BoolProperty, IntProperty
from bpy.types import Operator


GUIDE = '_axismeld_construction_plane_v1'
_PAGE = 8


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _supported(context):
    view = context.space_data
    return bool(context.window and context.area and context.area.type == 'VIEW_3D' and
                context.scene and context.scene.is_editable and context.mode == 'OBJECT' and
                view and view.type == 'VIEW_3D' and view.show_object_viewport_mesh and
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

    if show and targets:
        # A hidden Base cannot pass visible_get. Check for a visible collection
        # path without transiently showing the object or any parent collection.
        wanted = set(targets)
        reachable = set()
        pending = [layer.layer_collection]
        while pending:
            branch = pending.pop()
            if branch.exclude or not branch.visible_get():
                continue
            reachable.update(obj for obj in branch.collection.objects if obj in wanted)
            pending.extend(branch.children)
        targets = [obj for obj in targets if obj in reachable]
    return targets


def _snapshot(context, targets):
    layer = context.view_layer
    rows = tuple(sorted((obj.name, obj.session_uid, obj.data.session_uid) for obj in targets))
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.space_data.as_pointer(), context.scene.session_uid, layer.as_pointer(), layer.name, rows)


class AXISMELD_OT_m3_construction_visibility(Operator):
    bl_idname = 'axismeld.m3_construction_visibility'
    bl_label = 'Construction Planes'
    bl_options = {'INTERNAL', 'UNDO'}

    show: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(min=1, default=1, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _supported(context)

    def invoke(self, context, _event):
        if not self.show:
            return self.execute(context)
        targets = _targets(context, True)
        if not targets:
            self.report({'INFO'}, _text(context, 'No hidden construction planes to show',
                                        '没有可恢复的已隐藏构建平面'))
            return {'CANCELLED'}
        self._source = _snapshot(context, targets)
        return context.window_manager.invoke_props_dialog(
            self, width=520, title=_text(context, 'Show Construction Planes', '显示构建平面'),
            confirm_text=_text(context, 'Show All Listed', '显示名单中的全部对象'))

    def draw(self, context):
        layout = self.layout
        rows = self._source[-1]
        layout.label(text=_text(context, 'Includes manually hidden planes in this view layer',
                                '包括本视层内此前手动隐藏的构建平面'), icon='INFO', translate=False)
        layout.label(text=f'{self._source[-2]}  ({len(rows)})', translate=False)
        pages = (len(rows) + _PAGE - 1) // _PAGE
        if pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页码') + f' (1–{pages})', translate=False)
        start = (min(pages, self.page) - 1) * _PAGE
        for name, _, _ in rows[start:start + _PAGE]:
            layout.label(text=name, icon='MESH_PLANE', translate=False)

    def check(self, context):
        pages = (len(self._source[-1]) + _PAGE - 1) // _PAGE
        if self.page > pages:
            self.page = pages
            return True
        return False

    def execute(self, context):
        if not _supported(context):
            return {'CANCELLED'}
        targets = _targets(context, self.show)
        if self.show and getattr(self, '_source', None) != _snapshot(context, targets):
            self.report({'WARNING'}, _text(context, 'Construction plane list changed. Reopen the menu.',
                                           '构建平面名单已变化，请重新打开菜单。'))
            return {'CANCELLED'}
        if not targets:
            self.report({'INFO'}, _text(context, 'No visible construction planes to hide',
                                        '没有可隐藏的可见构建平面'))
            return {'CANCELLED'}

        layer = context.view_layer
        before = [(obj, obj.select_get(view_layer=layer)) for obj in targets]
        try:
            for obj in targets:
                obj.hide_set(not self.show, view_layer=layer)
            layer.update()
            if any(obj.hide_get(view_layer=layer) == self.show or
                   (self.show and not obj.visible_get(view_layer=layer, viewport=context.space_data))
                   for obj in targets):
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
