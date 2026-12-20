# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One Attribute Editor menu row shared by wide and narrow sidebars."""

import bpy

from . import space_axismeld_attribute_extra as extra
from . import space_axismeld_attribute_filter as filters
from . import space_axismeld_attribute_focus as focus
from . import space_axismeld_attribute_objects as objects
from . import space_axismeld_attribute_pin as pins
from .space_axismeld_layout import _t


class VIEW3D_MT_axismeld_attribute_objects(bpy.types.Menu):
    bl_label = 'Selected'

    def draw(self, context):
        objects.draw(self.layout, context)


class VIEW3D_MT_axismeld_attribute_focus(bpy.types.Menu):
    bl_label = 'Focus'

    def draw(self, context):
        focus.draw(self.layout, context)


class VIEW3D_MT_axismeld_attribute_extra(bpy.types.Menu):
    bl_label = 'Attributes'

    def draw(self, context):
        extra.draw_menu(self.layout, context)


class VIEW3D_MT_axismeld_attribute_bar(bpy.types.Menu):
    bl_label = 'Attribute Editor'

    def draw(self, context):
        _entries(self.layout, context)


def _entries(layout, context):
    if context.mode == 'OBJECT':
        layout.menu('VIEW3D_MT_axismeld_attribute_objects', text=_t(context, 'Selected', '所选'), translate=False)
        layout.menu('VIEW3D_MT_axismeld_attribute_focus', text=_t(context, 'Focus', '焦点'), translate=False)
        pin = pins.current(context)
        cell = layout.row()
        cell.enabled = not (focus.preview(context) or (pin and pin.active))
        cell.menu('VIEW3D_MT_axismeld_attribute_extra', text=_t(context, 'Attributes', '属性'), translate=False)
    layout.menu('AXISMELD_MT_attribute_filter', text=_t(context, 'Show', '显示'),
                icon='FILTER' if filters.flags(context) else 'NONE', translate=False)


def draw(layout, context, width):
    narrow = width < _t(context, 304, 224)
    bar = layout.row(align=True)
    if context.mode != 'OBJECT':
        filters.draw(bar, context)
    elif narrow:
        bar.menu('VIEW3D_MT_axismeld_attribute_bar', text=_t(context, 'Menus', '菜单'),
                 icon='FILTER' if filters.flags(context) else 'DOWNARROW_HLT', translate=False)
    else:
        _entries(bar, context)
    if focus.preview(context):
        focus.draw_follow(layout.row(align=True), context)


classes = (
    *focus.classes,
    *objects.classes,
    *filters.classes,
    *extra.classes,
    VIEW3D_MT_axismeld_attribute_objects,
    VIEW3D_MT_axismeld_attribute_focus,
    VIEW3D_MT_axismeld_attribute_extra,
    VIEW3D_MT_axismeld_attribute_bar,
)


@bpy.app.handlers.persistent
def _discard_popups(_unused):
    objects.clear()


def clear():
    objects.clear()
    focus.clear()
    filters.clear()
    extra.clear()


def register():
    for handlers in (bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre):
        if _discard_popups not in handlers:
            handlers.append(_discard_popups)


def unregister():
    for handlers in (bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre):
        if _discard_popups in handlers:
            handlers.remove(_discard_popups)
