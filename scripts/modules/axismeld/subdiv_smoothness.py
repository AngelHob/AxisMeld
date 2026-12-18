# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Display precision for existing, session-owned single-mesh previews."""

import bpy
from bpy.props import IntProperty

from . import smooth_display as preview
from .modeling_mesh import SUBDIV_SMOOTHNESS


def _target(context):
    target = preview._target(context)
    if target and target[1] is not None:
        return target
    return None


def _current(mod):
    return mod.levels if mod.show_viewport else 0


def state(context, key):
    if key not in SUBDIV_SMOOTHNESS:
        return None
    target = _target(context)
    return ('radio', _current(target[1]) == SUBDIV_SMOOTHNESS[key][0]) if target else None


def _allowed(context, target, level):
    if not target:
        return False
    obj, mod = target
    if not level:
        return mod.show_viewport
    render = context.scene.render
    return (_current(mod) != level and
            (not render.use_simplify or render.simplify_subdivision >= level) and
            (context.mode == 'EDIT_MESH' or preview._fits(obj.data, level)))


def _set_level(obj, mod, level):
    if not level:
        preview._switch(obj, mod, 'BASE')
        return
    old_level, old_visible = mod.levels, mod.show_viewport
    expected = preview._signature(obj, mod, level=level)
    try:
        mod.levels = level
        mod.show_viewport = True
        if not mod.show_viewport or preview._signature(obj, mod) != expected:
            raise ValueError
        # Remember only exact states reached by this command. Undo and redo
        # restore the modifier in Blender, not this session-local registry.
        if expected != preview._owned[obj.session_uid]:
            preview._issued.setdefault(obj.session_uid, set()).add(expected)
    except Exception:
        mod.show_viewport = old_visible
        mod.levels = old_level
        raise


class AXISMELD_OT_subdiv_smoothness(bpy.types.Operator):
    bl_idname = 'axismeld.subdiv_smoothness'
    bl_label = 'Subdivision Preview Level'
    bl_options = {'INTERNAL', 'UNDO'}

    level: IntProperty(min=0, max=3, default=2, options={'SKIP_SAVE'})

    def execute(self, context):
        target = _target(context)
        if not _allowed(context, target, self.level):
            return {'CANCELLED'}
        obj, mod = target
        if tuple(obj.users_scene) != (context.scene,):
            self.report({'WARNING'}, 'Use a preview in a single scene')
            return {'CANCELLED'}
        if self.level and context.mode == 'EDIT_MESH' and not preview._fits_edit(obj.data, self.level):
            self.report({'WARNING'}, 'Fine preview requires faces and at most 62,500 mesh corners'
                        if self.level == 3 else 'Preview requires faces and at most 250,000 mesh corners')
            return {'CANCELLED'}
        try:
            _set_level(obj, mod, self.level)
        except (AttributeError, RuntimeError, ReferenceError, ValueError, TypeError, KeyError):
            self.report({'WARNING'}, 'Could not change the viewport subdivision preview')
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {
    key: (lambda context, level=level: _allowed(context, _target(context), level))
    for key, (level, _label, _rtc) in SUBDIV_SMOOTHNESS.items()
}
