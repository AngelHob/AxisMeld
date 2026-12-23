# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session-local UV shortcuts. Never keep object IDs, menu indices or materials."""
import bpy
from bpy.props import IntProperty, StringProperty

from axismeld.workflows import uv
from . import display, in_editor, translate as t


def eligible(action):
    if action in uv.EDITOR_ACTIONS:
        return True
    return (action in uv.TOOLKIT_ACTIONS and not action.startswith('mat_')
            and action not in {'shelf', 'active_mesh', 'active_set', 'activate_sets', 'copy_to_set',
                               'show_link', 'show_texture', 'link_texture', 'unlink_texture'})


def items(context):
    return display.state(context).get('shelf_items', ())


def update(context, action, value, operation='TOGGLE'):
    if not eligible(action):
        return {'CANCELLED'}
    display.observe(context)
    settings = display.state(context)
    entries = settings.setdefault('shelf_items', [])
    item = (action, value)
    if operation == 'TOGGLE':
        if item in entries:
            entries.remove(item)
        else:
            entries.append(item)
        settings['shelf'] = True
    elif item in entries:
        index = entries.index(item)
        if operation == 'DIVIDER':
            if entries[index + 1:index + 2] == [None]:
                del entries[index + 1]
            else:
                entries.insert(index + 1, None)
        elif operation == 'LEFT' and index:
            entries.insert(index - 1, entries.pop(index))
        elif operation == 'RIGHT' and index + 1 < len(entries):
            entries.insert(index + 1, entries.pop(index))
        else:
            return {'CANCELLED'}
    else:
        return {'CANCELLED'}
    while entries and entries[0] is None:
        del entries[0]
    context.area.tag_redraw()
    return {'FINISHED'}


class UV_OT_axismeld_uv_shelf(bpy.types.Operator):
    bl_idname = 'uv.axismeld_uv_shelf'
    bl_label = 'Custom Shelf'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL'}

    action: StringProperty(options={'SKIP_SAVE'})
    value: IntProperty(options={'SKIP_SAVE'})
    operation: StringProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return in_editor(context)

    def execute(self, context):
        return update(context, self.action, self.value, self.operation)


def context_menu(layout, context, props):
    if not eligible(props.action):
        return
    entries = items(context)
    key = props.action, props.value
    pinned = key in entries

    def item(op, icon, en, zh):
        control = layout.operator(UV_OT_axismeld_uv_shelf.bl_idname, text=t(context, en, zh),
                                  translate=False, icon=icon)
        control.action, control.value, control.operation = *key, op

    layout.separator()
    if not pinned:
        item('TOGGLE', 'ADD', 'Add to Custom Shelf', '添加到自定义工具架')
        return
    item('TOGGLE', 'REMOVE', 'Remove from Custom Shelf', '从自定义工具架移除')
    index = entries.index(key)
    if index:
        item('LEFT', 'TRIA_LEFT', 'Move Left', '向左移动')
    if index + 1 < len(entries):
        item('RIGHT', 'TRIA_RIGHT', 'Move Right', '向右移动')
    if entries[index + 1:index + 2] == [None]:
        item('DIVIDER', 'REMOVE', 'Remove Divider', '移除分隔线')
    else:
        item('DIVIDER', 'ADD', 'Add Divider', '添加分隔线')


def draw(layout, context, *, menu=False):
    from .buttons import button
    if not display.state(context).get('shelf'):
        return
    entries = items(context)
    if not menu:
        layout.separator()
        layout.menu('IMAGE_MT_axismeld_uv_shelf_items', text='', icon='BOOKMARKS')
        if not entries:
            layout.label(text=t(context, 'Ctrl Shift Click to add', 'Ctrl Shift 点击添加'), translate=False)
            return
    # Every item stays accessible in the overflow menu inside a narrow area.
    available = context.area.width / context.preferences.system.ui_scale
    room = max(0, int((available - (895 if available >= 980 else 245)) / 24))
    for entry in entries if menu else entries[:room]:
        if entry is None:
            layout.separator(factor=.55)
        else:
            action, value = entry
            button(layout, context, action, text=None if menu else '', value=value)
    if menu:
        layout.separator()
        layout.label(text=t(context, 'Ctrl Shift Click to add or remove', 'Ctrl Shift 点击添加或移除'), translate=False)
        button(layout, context, 'shelf', text=t(context, 'Hide Shelf', '隐藏工具架'))
