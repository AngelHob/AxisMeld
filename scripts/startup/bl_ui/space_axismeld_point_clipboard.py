# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A session clipboard for explicit local coordinate cells, independent of object channels."""

from itertools import count
from typing import NamedTuple

import bpy
from bpy.props import IntProperty, StringProperty

from axismeld import channel_point_values as cells
from . import space_axismeld_channel_points as points
from .space_axismeld_channel_host import source_view
from .space_axismeld_layout import _t


class _Copy(NamedTuple):
    stamp: str
    scene: int
    units: tuple
    axes: tuple
    values: tuple


_copy = None
_counter = count(1)
_SKIP = {'HIDDEN', 'SKIP_SAVE'}


def reset():
    global _copy
    _copy = None


def _page(context):
    owner = points._owner(context)
    page = points._get(owner) if owner else None
    if (not page or not page.rows or not page.revision or page.revision != points._revision(context)
            or context.window_manager.is_interface_locked or context.screen.is_animation_playing):
        return None
    return page


def _mask(context, page, slot):
    allowed = cells.visible(page.rows, points._flat(context))
    if page.mask & ~allowed:
        return 0
    if slot == -1:
        return page.mask
    if not 0 <= slot < 3 * len(page.rows) or not allowed & (1 << slot):
        return 0
    return page.mask if page.mask & (1 << slot) else (1 << slot)


def _axes(page, mask):
    return tuple(bits for i in range(len(page.rows)) if (bits := (mask >> (3 * i)) & 7))


def _can_paste(context, page, mask):
    return (_copy is not None and _copy.scene == context.scene.session_uid and
            _copy.units == cells.unit_key(context) and
            (len(_copy.values) == 1 or _axes(page, mask) == _copy.axes))


def _target(context, props):
    page = _page(context)
    if (not page or page.token != props.source or not props.mask or
            _mask(context, page, props.slot) != props.mask or
            repr(cells.unit_key(context)) != props.units):
        raise points._changed(context)
    return page


class UI_OT_axismeld_copy_point_values(bpy.types.Operator):
    bl_idname = 'ui.axismeld_copy_point_values'
    bl_label = 'Copy Coordinate Values'
    bl_options = {'INTERNAL'}

    source: StringProperty(options=_SKIP)
    slot: IntProperty(default=-1, min=-1, max=17, options=_SKIP)
    mask: IntProperty(min=0, max=(1 << 18) - 1, options=_SKIP)
    units: StringProperty(options=_SKIP)

    def execute(self, context):
        global _copy
        try:
            page = _target(context, self)
            values = []
            backend = points._backend(context)
            with source_view(context) as area:
                if not area:
                    raise points._changed(context)
                for i, (key, _, xyz) in enumerate(page.rows):
                    axes = (self.mask >> (i * 3)) & 7
                    if axes:
                        if tuple(backend.read(context, key)) != xyz:
                            raise points._changed(context)
                        values.extend(v for j, v in enumerate(xyz) if axes & (1 << j))
            _copy = _Copy(str(next(_counter)), context.scene.session_uid, cells.unit_key(context),
                          _axes(page, self.mask), tuple(values))
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        except (AttributeError, IndexError, ReferenceError, RuntimeError, TypeError):
            self.report({'WARNING'}, str(points._changed(context)))
            return {'CANCELLED'}
        return {'FINISHED'}


class UI_OT_axismeld_paste_point_values(bpy.types.Operator):
    bl_idname = 'ui.axismeld_paste_point_values'
    bl_label = 'Paste Coordinate Values'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options=_SKIP)
    slot: IntProperty(default=-1, min=-1, max=17, options=_SKIP)
    mask: IntProperty(min=0, max=(1 << 18) - 1, options=_SKIP)
    units: StringProperty(options=_SKIP)
    stamp: StringProperty(options=_SKIP)

    @classmethod
    def description(cls, context, props):
        return _t(context, 'Match points by row and axis. One copied value fills every target cell',
                  '多格按点的先后顺序和同名轴粘贴，单个值会填入所有目标格')

    def execute(self, context):
        try:
            page = _target(context, self)
            if not _can_paste(context, page, self.mask) or self.stamp != _copy.stamp:
                return {'CANCELLED'}
            values = iter(_copy.values * self.mask.bit_count() if len(_copy.values) == 1 else _copy.values)
            edits = []
            for i, (key, _, xyz) in enumerate(page.rows):
                axes = (self.mask >> (3 * i)) & 7
                if axes:
                    updated = tuple(next(values) if axes & (1 << j) else v for j, v in enumerate(xyz))
                    edits.append((key, updated))
            return points.commit(context, page, edits, self)
        except ValueError as error:
            self.report({'WARNING'}, str(error))
        except (AttributeError, IndexError, ReferenceError, RuntimeError, TypeError):
            self.report({'WARNING'}, str(points._changed(context)))
        return {'CANCELLED'}


def draw(layout, context, button=None):
    page = _page(context)
    if not page:
        return
    slot = -1
    if button is not None:
        if (button.bl_rna.identifier != 'VIEW3D_OT_axismeld_point_coordinates' or
                button.source != page.token or not 0 <= button.index < len(page.rows) or
                not 0 <= button.axis < 3):
            return
        slot = button.index * 3 + button.axis
    mask = _mask(context, page, slot)
    if not mask:
        return
    layout.separator()
    for paste, op_type, en, zh, icon in (
            (False, UI_OT_axismeld_copy_point_values, 'Copy Coordinate Values', '复制坐标值', 'COPYDOWN'),
            (True, UI_OT_axismeld_paste_point_values, 'Paste Coordinate Values', '粘贴坐标值', 'PASTEDOWN')):
        row = layout.row()
        row.operator_context = 'EXEC_DEFAULT'
        row.enabled = not paste or _can_paste(context, page, mask)
        label = _t(context, en, zh) + f'  ({mask.bit_count()})'
        op = row.operator(op_type.bl_idname, text=label, translate=False, icon=icon)
        op.source, op.slot, op.mask = page.token, slot, mask
        op.units = repr(cells.unit_key(context))
        if paste and _copy is not None:
            op.stamp = _copy.stamp


classes = (UI_OT_axismeld_copy_point_values, UI_OT_axismeld_paste_point_values)
