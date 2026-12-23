# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-shot control-net selections with explicit replacement of the last extension."""

from array import array

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty

from .surface_border import _patch

_last = None


@persistent
def _forget(_unused):
    global _last
    _last = None


def _hooks():
    handlers = bpy.app.handlers
    return handlers.load_pre, handlers.undo_pre, handlers.redo_pre


def _target(context):
    patch = _patch(context, allow_closed=True)
    if (patch and patch[4] * patch[5] <= 16384 and
            not getattr(context.region_data, 'use_clip_planes', False)):
        return patch
    return None


def _snapshot(context):
    patch = _target(context)
    if not patch:
        return None
    points = context.edit_object.data.splines[0].points
    coords = array('f')
    bits = bytearray()
    for point in points:
        coords.extend(point.co)
        coords.append(point.weight)
        bits.append(int(point.select) | (int(point.hide) << 1))
    return patch, coords.tobytes(), bytes(bits)


class VIEW3D_OT_axismeld_m3_surface_hull(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_m3_surface_hull'
    bl_label = 'Surface Hull (CV Row/Column)'
    bl_description = 'Extend the active NURBS control point along one control row or column'
    bl_options = {'INTERNAL', 'UNDO'}

    axis: EnumProperty(name='Direction', items=(
        ('U', 'U Row', 'Same V index'),
        ('V', 'V Column', 'Same U index'),
    ), default='U', options={'SKIP_SAVE'})
    extend: BoolProperty(name='Keep Previous Hull', default=False, options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        for hooks in _hooks():
            if _forget not in hooks:
                hooks.append(_forget)

    @classmethod
    def unregister(cls):
        _forget(None)
        for hooks in _hooks():
            if _forget in hooks:
                hooks.remove(_forget)

    @classmethod
    def poll(cls, context):
        return _target(context) is not None and bpy.ops.curve.axismeld_surface_hull.poll()

    def invoke(self, context, _event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        self._original = _snapshot(context)
        if not self._source or not self._original:
            return {'CANCELLED'}
        if 1 not in self._original[2]:
            self.report({'WARNING'}, 'Select a visible surface control point')
            return {'CANCELLED'}
        self._prior = (_last if _last and _last[:2] == (self._source, self._original) else None)
        if self._prior:
            self.axis = 'V' if self._prior[2] == 'U' else 'U'
        return context.window_manager.invoke_props_dialog(self, width=320)

    def draw(self, _context):
        layout = self.layout
        layout.prop(self, 'axis', expand=True)
        if self._prior and self._prior[2] != self.axis:
            layout.prop(self, 'extend')
            if not self.extend:
                layout.label(text='Previous additions to replace: %d' % self._prior[3].count('1'))
        else:
            layout.label(text='Existing selection will be kept')

    def execute(self, context):
        from . import menubar_runtime
        if not hasattr(self, '_source'):
            # Direct execution always adds. Only a confirmed dialog can remove previous additions.
            return bpy.ops.curve.axismeld_surface_hull(
                'EXEC_DEFAULT', False, along_v=self.axis == 'V', previous='')
        source = menubar_runtime._from_token(context, self._source, True)
        if source is None:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            return self._apply(bpy.context)

    def _apply(self, context):
        global _last
        if _snapshot(context) != self._original or (self._prior and self._prior is not _last):
            self.report({'WARNING'}, 'The surface or selection changed. Reopen Surface Hull.')
            return {'CANCELLED'}
        previous = ''
        if self._prior and self._prior[2] != self.axis and not self.extend:
            previous = self._prior[3]
        result = bpy.ops.curve.axismeld_surface_hull(
            'EXEC_DEFAULT', False, along_v=self.axis == 'V', previous=previous)
        if result == {'FINISHED'}:
            _last = None
            after = _snapshot(context)
            if after and after[:2] == self._original[:2]:
                added = ''.join('1' if a == 0 and b == 1 else '0'
                                for a, b in zip(self._original[2], after[2]))
                if '1' in added:
                    _last = self._source, after, self.axis, added
        return result


classes = (VIEW3D_OT_axismeld_m3_surface_hull,)
