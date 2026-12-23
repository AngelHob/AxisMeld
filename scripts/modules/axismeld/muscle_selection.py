# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Follow actual Surface Deform targets on managed mesh copies in the current viewport."""

import bpy
from bpy.props import StringProperty

from . import context_view, muscle_bind, namespace_io
from .custom_axis import text

DRIVERS = 'deform.select_muscle_drivers'
SKINS = 'deform.select_muscle_skins'
COMMANDS = frozenset({DRIVERS, SKINS})
_PICK = 'Select one or more visible muscle proxy surfaces'
_SKIN = 'Select one or more bound muscle skin copies'
_ERRORS = (AttributeError, IndexError, KeyError, ReferenceError, RuntimeError, ValueError, TypeError)


def _sources(context, command):
    if (command not in COMMANDS or context.mode != 'OBJECT' or context.area.type != 'VIEW_3D' or
            context.region.type != 'WINDOW' or context.window_manager.is_interface_locked or
            context.screen.is_animation_playing):
        return ()
    predicate = muscle_bind.driver if command == DRIVERS else muscle_bind.is_proxy
    excluded = context_view.pick_filter(context)
    return tuple(obj for obj in context.selected_objects
                 if obj.type == 'MESH' and not obj.hide_select and not (excluded and excluded(obj)) and
                 predicate(obj))


def available(context, command):
    try:
        if _sources(context, command):
            return True, ''
    except _ERRORS:
        pass
    return False, _SKIN if command == DRIVERS else _PICK


def _targets(context, command, snapshot):
    sources = {obj for obj in _sources(context, command) if obj.session_uid in snapshot.pickable}
    if not sources:
        return set()
    if command == DRIVERS:
        results = {muscle_bind.driver(obj) for obj in sources}
    else:
        results = {obj for obj in context.view_layer.objects
                   if obj.type == 'MESH' and obj.session_uid in snapshot.pickable and
                   muscle_bind.is_skin(obj) and muscle_bind.driver(obj) in sources}
    return {obj.session_uid for obj in results if obj and obj.session_uid in snapshot.pickable}


class OBJECT_OT_axismeld_muscle_selection(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_selection'
    bl_label = 'Select Linked Muscle Proxies'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        if not available(context, self.command)[0]:
            return {'CANCELLED'}
        try:
            snapshot = namespace_io.capture(context)
            targets = _targets(context, self.command, snapshot)
            if targets and namespace_io.select(context, snapshot, targets):
                return {'FINISHED'}
            self.report({'INFO'}, text(context, 'No visible connected objects. Selection unchanged.',
                                      '没有可选的关联物体，保留当前选择。'))
        except namespace_io.RollbackError:
            self.report({'WARNING'}, text(context, 'Selection recovery incomplete. Undo this operation.',
                                          '选择恢复不完整，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'The selection or binding changed. Reopen the menu.',
                                          '选择或绑定关系已改变，请重新打开菜单。'))
        return {'CANCELLED'}


COMMAND_POLLS = {key: (lambda context, k=key: available(context, k)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_selection,)
