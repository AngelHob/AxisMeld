# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Display precision for existing, session-owned mesh previews."""

import bpy
from bpy.props import IntProperty

from . import smooth_display as preview
from .modeling_mesh import PREVIEW_STEPS, SUBDIV_SMOOTHNESS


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
    members = preview._members(context)
    if members and all(mod for _, mod in members):
        level = SUBDIV_SMOOTHNESS[key][0]
        return 'radio', all(_current(mod) == level for _, mod in members)
    return None


def _plan(context, *, level=None, step=0):
    if preview._busy(context) or (step and getattr(context.region, 'type', '') != 'WINDOW'):
        return ()
    render = context.scene.render
    changes = []
    for obj, mod in preview._members(context):
        if not mod:
            return ()
        current = _current(mod)
        target = min(3, max(0, current + step)) if step else level
        if target == current:
            continue
        if target and render.use_simplify and render.simplify_subdivision < target:
            return ()
        changes.append((obj, mod, target))
    if context.mode == 'OBJECT' and not _fits(changes, edit=False):
        return ()
    return tuple(changes)


def _fits(changes, *, edit):
    return preview._fits_batch(((obj, level) for obj, _, level in changes if level), edit=edit)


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
    step: IntProperty(min=-1, max=1, default=0, options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        changes = _plan(context, level=self.level, step=self.step)
        if not changes:
            return {'CANCELLED'}
        if not preview._one_scene(context, ((obj, mod) for obj, mod, _ in changes)):
            self.report({'WARNING'}, 'Use a preview in a single scene')
            return {'CANCELLED'}
        if context.mode == 'EDIT_MESH' and not _fits(changes, edit=True):
            self.report({'WARNING'}, 'Selection exceeds the viewport subdivision preview limit or has no faces')
            return {'CANCELLED'}
        touched = []
        try:
            for obj, mod, target in changes:
                prior = preview._issued.get(obj.session_uid)
                touched.append((obj, mod, mod.levels, mod.show_viewport, mod.show_on_cage,
                                set(prior) if prior is not None else None))
                _set_level(obj, mod, target)
        except (AttributeError, RuntimeError, ReferenceError, ValueError, TypeError, KeyError, MemoryError):
            restored = True
            for obj, mod, level, show, cage, issued in reversed(touched):
                try:
                    mod.levels, mod.show_viewport, mod.show_on_cage = level, show, cage
                    if issued is None:
                        preview._issued.pop(obj.session_uid, None)
                    else:
                        preview._issued[obj.session_uid] = issued
                    restored &= (mod.levels, mod.show_viewport, mod.show_on_cage) == (level, show, cage)
                except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
                    restored = False
            if not restored:
                self.report({'ERROR'}, 'Incomplete rollback. Undo this operation.')
                return {'FINISHED'}
            self.report({'WARNING'}, 'Could not change the viewport subdivision preview')
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {
    key: (lambda context, level=level: bool(_plan(context, level=level)))
    for key, (level, _label, _rtc) in SUBDIV_SMOOTHNESS.items()
}
COMMAND_POLLS.update({
    key: (lambda context, step=step: bool(_plan(context, step=step)))
    for key, (step, _label, _rtc, _shortcut) in PREVIEW_STEPS.items()
})
