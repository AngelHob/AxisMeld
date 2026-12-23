# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Layer-local object visibility without editing object data or constraints."""
from functools import partial

import bpy
from bpy.props import EnumProperty

from .construction_visibility import _LayerVisibility, _PAGE, _reachable, _snapshot, _text
from .context_view import camera_hidden
from .selection_by_type_ui import _matches
from .visibility_family_entries import FAMILIES


_ZH = {'TEXTURE_CONTROL': '纹理坐标空物体',
       'FLUID_DOMAIN': '流体域', 'CLOTH': '布料物体', 'HAIR': '毛发曲线物体',
       'STROKES': '蜡笔物体', 'IK_TARGET': 'IK 目标物体',
       'RIGID_CONSTRAINT': '刚体约束物体', 'PARTICLE_EMITTER': '粒子发射物体',
       'COLLISION': '碰撞网格', 'ATTACHED_HAIR': '附着曲面的毛发曲线',
       'KINEMATICS': '骨架与 IK 目标物体', 'SPHERE_CAST': '球形投射控制物体',
       'SKIN_RIG': '蒙皮骨架物体', 'BONE_CONTROL': '骨骼控制空物体'}
_RELATIONS = frozenset({'IK_TARGET', 'KINEMATICS', 'SPHERE_CAST', 'SKIN_RIG', 'BONE_CONTROL', 'TEXTURE_CONTROL'})
_KINDS = {'HAIR': 'CURVES', 'ATTACHED_HAIR': 'CURVES', 'STROKES': 'GREASEPENCIL', 'CLOTH': 'MESH', 'FLUID_DOMAIN': 'MESH',
          'COLLISION': 'MESH', 'TEXTURE_CONTROL': 'EMPTY',
          'SKIN_RIG': 'ARMATURE', 'BONE_CONTROL': 'EMPTY'}
_DIRECT_ROLES = frozenset({'RIGID_CONSTRAINT', 'PARTICLE_EMITTER'})
_SUFFIX = {'GREASEPENCIL': 'grease_pencil', 'SURFACE': 'surf'}


def _type_visible(view, kind):
    # Same suffixes as VIEW3D_PT_object_type_visibility. Skip unknown types.
    return getattr(view, 'show_object_viewport_' + _SUFFIX.get(kind, kind.lower()), False)


def _isolated(view):
    return view.local_view or view.use_local_collections or getattr(view, 'axismeld_isolate_session', 0)


def _allowed(family, context):
    view = context.space_data
    if (context.mode != 'OBJECT' or not context.window or not context.area or
            context.area.type != 'VIEW_3D' or not context.scene or not context.scene.is_editable or
            not context.view_layer or not view or view.type != 'VIEW_3D' or _isolated(view)):
        return False
    # Mixed families have no single type switch. Resolve actual targets only on invocation.
    if family not in FAMILIES or (family not in _KINDS and family not in _RELATIONS and
                                  family not in _DIRECT_ROLES):
        return False
    if family in _KINDS and not _type_visible(view, _KINDS[family]):
        return False
    # Base visibility is common to all windows displaying this view layer.
    return not any(_isolated(area.spaces.active)
                   for window in context.window_manager.windows
                   if window.scene == context.scene and window.view_layer == context.view_layer
                   for area in window.screen.areas if area.type == 'VIEW_3D')


def _targets(context, family, show):
    layer = context.view_layer
    controllers = None
    if family in _RELATIONS:
        from .display_targets import target_objects
        controllers = target_objects(layer, family)
        if not controllers:
            return []
    targets = []
    for obj in layer.objects:
        if controllers is not None:
            if obj not in controllers or not _type_visible(context.space_data, obj.type):
                continue
        elif family in _DIRECT_ROLES:
            if not _type_visible(context.space_data, obj.type):
                continue
        elif obj.type != _KINDS[family]:
            continue
        if (obj.mode != 'OBJECT' or not obj.is_editable or
                obj.library or obj.override_library or obj.hide_viewport or
                obj.hide_get(view_layer=layer) != show or
                (controllers is None and (obj.type == 'MESH' or family == 'ATTACHED_HAIR' or family in _DIRECT_ROLES) and
                 not _matches(obj, family)) or
                ((family in _DIRECT_ROLES or family == 'ATTACHED_HAIR') and camera_hidden(context, obj))):
            continue
        if show or obj.visible_get(view_layer=layer, viewport=context.space_data):
            targets.append(obj)
    return _reachable(layer, targets) if show else targets


class VIEW3D_OT_axismeld_visibility_family(_LayerVisibility, bpy.types.Operator):
    bl_idname = 'view3d.axismeld_visibility_family'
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
classes = (VIEW3D_OT_axismeld_visibility_family,)
