# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Selective hiding on a single NURBS edit patch, separate from viewport display."""

from array import array

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty

from .surface_border import _patch

_batches = {}


@persistent
def _forget(_unused):
    _batches.clear()


def _hooks():
    handlers = bpy.app.handlers
    return handlers.load_pre, handlers.undo_pre, handlers.redo_pre


def _target(context):
    patch = _patch(context, allow_closed=True, allow_hidden=True)
    if (patch and patch[4] * patch[5] <= 16384 and context.edit_object.data.users == 1 and
            not getattr(context.region_data, 'use_clip_planes', False)):
        return patch
    return None


def _snapshot(context):
    patch = _target(context)
    if not patch:
        return None
    spline = context.edit_object.data.splines[0]
    hidden = bytes(p.hide for p in spline.points)
    # Editing the visible part of the patch must not discard the previous hide set.
    coords = array('f')
    for p in spline.points:
        if p.hide:
            coords.extend(p.co)
            coords.append(p.weight)
    return patch, spline.hide, hidden, coords.tobytes()


def _batch(snapshot):
    record = _batches.get(snapshot[0][1])
    return record[1] if record and record[0] == snapshot else None


class VIEW3D_OT_axismeld_m3_surface_cv_visibility(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_m3_surface_cv_visibility'
    bl_label = 'Surface Control Point Visibility'
    bl_options = {'INTERNAL', 'UNDO'}

    show: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def register(cls):
        for hooks in _hooks():
            if _forget not in hooks:
                hooks.append(_forget)

    @classmethod
    def unregister(cls):
        _batches.clear()
        for hooks in _hooks():
            if _forget in hooks:
                hooks.remove(_forget)

    @classmethod
    def poll(cls, context):
        return _target(context) is not None

    def invoke(self, context, _event):
        current = _snapshot(context)
        if not current:
            return {'CANCELLED'}
        if not self.show or _batch(current) is not None or not any(current[2]):
            return self.execute(context)
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        self._original = current
        return context.window_manager.invoke_props_dialog(
            self, width=440, title='Reveal All Hidden Surface CVs?', confirm_text='Reveal All')

    def draw(self, _context):
        self.layout.label(text='No matching selective hide record.', icon='INFO')
        self.layout.label(text='Reveal all hidden CVs on this edited surface, including manually hidden CVs.')

    def execute(self, context):
        if hasattr(self, '_source'):
            from . import menubar_runtime
            source = menubar_runtime._from_token(context, self._source, True)
            if not source or not self.show:
                return {'CANCELLED'}
            with menubar_runtime._override(source):
                current = _snapshot(bpy.context)
                if current != self._original or _batch(current) is not None:
                    self.report({'WARNING'}, 'Surface visibility changed. Reopen Restore Surface CVs.')
                    return {'CANCELLED'}
                return self._reveal(bpy.context, current, None)

        current = _snapshot(context)
        if not current:
            return {'CANCELLED'}
        before = _batch(current)
        if self.show:
            if before is None:
                if any(current[2]):
                    self.report({'WARNING'}, 'Use Restore Surface CVs to confirm revealing all hidden controls')
                return {'CANCELLED'}
            return self._reveal(context, current, before)

        if before is not None:
            self.report({'INFO'}, 'Restore the previous selective hide first')
            return {'CANCELLED'}
        points = context.edit_object.data.splines[0].points
        if current[1] or not any(p.select and not p.hide for p in points):
            self.report({'WARNING'}, 'Select a visible surface control point')
            return {'CANCELLED'}
        if not any(not p.hide and not p.select for p in points):
            return {'CANCELLED'}
        expected = bytes(p.hide or not p.select for p in points)
        result = bpy.ops.curve.hide('EXEC_DEFAULT', False, unselected=True)
        if result == {'FINISHED'}:
            uid = current[0][1]
            _batches.pop(uid, None)
            after = _snapshot(context)
            if after and after[0] == current[0] and not after[1] and after[2] == expected:
                if len(_batches) >= 8:
                    _batches.pop(next(iter(_batches)))
                _batches[uid] = after, current[2]
            else:
                self.report({'WARNING'}, 'Selective hide could not be tracked. Reveal All needs confirmation.')
        return result

    def _reveal(self, context, current, before):
        points = context.edit_object.data.splines[0].points
        if not any(current[2]):
            return {'CANCELLED'}
        if before is None or not any(before):
            # Native Reveal changes the selection of every previously hidden control.
            if any(p.hide and p.select for p in points):
                self.report({'WARNING'}, 'Hidden CVs contain selection flags. Reveal cancelled.')
                return {'CANCELLED'}
            result = bpy.ops.curve.reveal('EXEC_DEFAULT', False, select=False)
        else:
            # Never unhide even temporarily the controls hidden before this command.
            added = [p for p, old in zip(points, before) if p.hide and not old]
            if not added or any(p.select or p.is_property_readonly('hide') for p in added):
                return {'CANCELLED'}
            for p in added:
                p.hide = False
            result = {'FINISHED'}
        if result == {'FINISHED'}:
            _batches.pop(current[0][1], None)
        return result


classes = (VIEW3D_OT_axismeld_m3_surface_cv_visibility,)
