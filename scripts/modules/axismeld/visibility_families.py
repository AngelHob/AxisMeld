# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Layer-local object visibility without editing simulation or hair settings."""
from functools import partial

import bpy
from bpy.props import EnumProperty

from .construction_visibility import _LayerVisibility, _PAGE, _reachable, _snapshot, _text
from .selection_by_type_ui import _matches
from .visibility_family_entries import FAMILIES


_ZH = {'FLUID_DOMAIN': '流体域', 'CLOTH': '布料物体', 'HAIR': '毛发曲线物体'}


def _isolated(view):
    return view.local_view or view.use_local_collections or getattr(view, 'axismeld_isolate_session', 0)


def _allowed(family, context):
    view = context.space_data
    if (context.mode != 'OBJECT' or not context.window or not context.area or
            context.area.type != 'VIEW_3D' or not context.scene or not context.scene.is_editable or
            not context.view_layer or not view or view.type != 'VIEW_3D' or _isolated(view)):
        return False
    if not (view.show_object_viewport_curves if family == 'HAIR' else view.show_object_viewport_mesh):
        return False
    # Base visibility is common to all windows displaying this view layer.
    return not any(_isolated(area.spaces.active)
                   for window in context.window_manager.windows
                   if window.scene == context.scene and window.view_layer == context.view_layer
                   for area in window.screen.areas if area.type == 'VIEW_3D')


def _targets(context, family, show):
    layer = context.view_layer
    kind = 'CURVES' if family == 'HAIR' else 'MESH'
    targets = []
    for obj in layer.objects:
        if (obj.type != kind or obj.mode != 'OBJECT' or not obj.is_editable or
                obj.library or obj.override_library or obj.hide_viewport or
                (kind == 'MESH' and not _matches(obj, family)) or
                obj.hide_get(view_layer=layer) != show):
            continue
        if show or obj.visible_get(view_layer=layer, viewport=context.space_data):
            targets.append(obj)
    return _reachable(layer, targets) if show else targets


class AXISMELD_OT_visibility_family(_LayerVisibility, bpy.types.Operator):
    bl_idname = 'axismeld.visibility_family'
    bl_label = 'Object Visibility in Current View Layer'
    bl_options = {'INTERNAL', 'UNDO'}

    family: EnumProperty(items=tuple((key, row[1], '') for key, row in FAMILIES.items()),
                         options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and getattr(context.area, 'type', '') == 'VIEW_3D'

    def invoke(self, context, _event):
        if not self.show:
            return self.execute(context)
        if not _allowed(self.family, context):
            return {'CANCELLED'}
        targets = _targets(context, self.family, True)
        if not targets:
            self.report({'INFO'}, _text(context, 'No matching hidden objects to show', '没有可显示的同类隐藏物体'))
            return {'CANCELLED'}
        self._source = _snapshot(context, targets)
        self._family = self.family
        return context.window_manager.invoke_props_dialog(
            self, width=520, title=_text(context, 'Show ' + FAMILIES[self.family][1], '显示' + _ZH[self.family]),
            confirm_text=_text(context, 'Show All Listed', '显示名单中的全部对象'), translate=False)

    def draw(self, context):
        layout = self.layout
        rows = self._source[-1]
        layout.label(text=_text(context, 'Includes manually hidden objects in this view layer',
                                '包括本视层中手动隐藏的同类物体'), translate=False, icon='INFO')
        layout.label(text=f'{self._source[-2]}  ({len(rows)})', translate=False)
        pages = (len(rows) + _PAGE - 1) // _PAGE
        if pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页码') + f' (1–{pages})', translate=False)
        start = (min(pages, self.page) - 1) * _PAGE
        for name, _, _ in rows[start:start + _PAGE]:
            layout.label(text=name, icon='OBJECT_DATA', translate=False)

    def execute(self, context):
        if not _allowed(self.family, context):
            return {'CANCELLED'}
        targets = _targets(context, self.family, self.show)
        if self.show or hasattr(self, '_source'):
            if (not self.show or self.family != getattr(self, '_family', None) or
                    self._source != _snapshot(context, targets)):
                self.report({'WARNING'}, _text(context, 'Object list changed. Reopen the menu.',
                                              '物体名单已变化，请重新打开菜单。'))
                return {'CANCELLED'}
        if not targets:
            self.report({'INFO'}, _text(context, 'No matching visible objects to hide', '没有可隐藏的同类可见物体'))
            return {'CANCELLED'}
        return self._apply(context, targets, _text(
            context, 'Object visibility changed unexpectedly', '物体可见性发生意外变化'))


COMMAND_POLLS = {
    'display.' + verb + '_' + row[0]: partial(_allowed, family)
    for family, row in FAMILIES.items() for verb in ('hide', 'show')
}
classes = (AXISMELD_OT_visibility_family,)
