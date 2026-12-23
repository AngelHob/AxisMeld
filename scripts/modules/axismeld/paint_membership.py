# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Choose one existing modifier mask, without interpreting zero as removal from a set."""

from collections import Counter

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import deformer_paint as masks, paint_reduce_weights as paint, popup_choices
from .cleanup_selection import _text
from .deformer_paint_entries import TARGETS
from .translations import iface


_TYPES = frozenset(kind for _, _, types in TARGETS.values() for kind in types)
_STACK = 'Use a mesh without shape keys and a stack of 1 to 32 supported deform modifiers'
_UNIQUE = 'Assign an unlocked group used by only one supported modifier and check paint settings'


def _choices(context, options):
    obj = masks._mesh(context)
    if (obj.data.shape_keys or not 1 <= len(obj.modifiers) <= 32 or
            any(mod.type not in _TYPES for mod in obj.modifiers)):
        raise ValueError(_STACK)
    if options and not paint._panel(context, False):
        raise ValueError('Tool Settings unavailable in this view')

    # Count disabled modifiers too. Their stored masks would also change on a later stroke.
    counts = Counter(mod.vertex_group for mod in obj.modifiers)
    choices = {}
    for index, mod in enumerate(obj.modifiers):
        if not mod.vertex_group or counts[mod.vertex_group] != 1 or not mod.show_viewport:
            continue
        try:
            owner, binding = masks._binding(context, obj, _TYPES, mod)
            group = masks._checked_group(context, obj, owner, False)
        except ValueError:
            continue
        choices[str(index)] = (mod.name, group.name, getattr(mod, 'invert_vertex_group', False),
                               binding, paint._group_id(group))
    if not choices:
        raise ValueError(_UNIQUE)
    return obj, choices


def available(context, options=False):
    try:
        _choices(context, options)
    except ValueError as exc:
        return False, str(exc)
    except paint._ERRORS:
        return False, masks._MESH
    return True, ''


def _plan(context, options):
    obj, choices = _choices(context, options)
    if obj.users_scene != (context.scene,) or not bpy.ops.paint.weight_paint_toggle.poll():
        raise ValueError(masks._GEOMETRY)
    topology = masks._topology(obj.data)
    if topology is None:
        raise ValueError(masks._GEOMETRY)
    stack = tuple((mod.persistent_uid, mod.as_pointer(), mod.type, mod.name,
                   mod.vertex_group, mod.show_viewport) for mod in obj.modifiers)
    return (obj.name, obj.session_uid, obj.data.session_uid, context.scene.session_uid,
            context.workspace.session_uid, context.view_layer.as_pointer(), topology, stack,
            choices, paint._group_id(obj.vertex_groups.active), options)


class OBJECT_OT_axismeld_paint_membership(bpy.types.Operator):
    bl_idname = 'object.axismeld_paint_membership'
    bl_label = 'Paint Modifier Mask Weights'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})
    choice_request: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    target: EnumProperty(items=popup_choices.items('target'), options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._plan = _plan(context, self.show_options)
        except paint._ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else masks._MESH))
            return {'CANCELLED'}
        choices = self._plan[-3]
        items = [('NONE', _text(context, 'Choose a modifier…', '请选择修改器…'), '')]
        items.extend((key, f"{int(key) + 1}. {row[0]}  /  {row[1]}", row[1])
                     for key, row in choices.items())
        popup_choices.bind(self, target=items)
        self.target = next(iter(choices)) if len(choices) == 1 else 'NONE'
        return context.window_manager.invoke_props_dialog(
            self, width=490, title=_text(context, self.bl_label, '绘制修改器遮罩权重'),
            confirm_text=_text(context, 'Enter Weight Paint', '进入权重绘制'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._plan[0], icon='MESH_DATA', translate=False)
        layout.prop(self, 'target', text=_text(context, 'Modifier / Group', '修改器 / 顶点组'), translate=False)
        entry = self._plan[-3].get(self.target)
        if entry:
            layout.label(text=entry[1], icon='GROUP_VERTEX', translate=False)
            if entry[2]:
                layout.label(text=_text(context, 'This modifier inverts the painted weights.',
                                         '此修改器反向使用绘制的权重。'), icon='INFO', translate=False)
        layout.label(text=_text(context, 'Paint influence weights. Zero does not remove membership.',
                                 '绘制影响权重。权重为零不表示移出集合。'), translate=False)
        layout.label(text=_text(context, 'Brush strokes affect all uses of this group.',
                                 '笔触会影响其他使用该组的功能。'), translate=False)
        if self.show_options:
            layout.label(text=_text(context, 'Tool Settings will also open.', '同时打开工具设置。'),
                         translate=False)

    def execute(self, context):
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if source and hasattr(self, '_plan'):
            choice = self._plan[-3].get(self.target)
            if not choice:
                self.report({'WARNING'}, _text(context, 'Choose a modifier first', '请先选择修改器'))
                return {'CANCELLED'}
            try:
                with menubar_runtime._override(source):
                    current = _plan(bpy.context, self.show_options)
                    if current == self._plan:
                        return paint._enter(bpy.context, self, (choice[-1], *current[-2:]))
            except paint._ERRORS:
                pass
        self.report({'WARNING'}, _text(context, 'View, deformer or paint settings changed',
                                       '来源视图、变形器或绘制设置已改变'))
        return {'CANCELLED'}


COMMAND_POLLS = {
    'deform.paint_membership': lambda context: available(context)[0],
    'deform.paint_membership.options': lambda context: available(context, True)[0],
}
classes = (OBJECT_OT_axismeld_paint_membership,)
