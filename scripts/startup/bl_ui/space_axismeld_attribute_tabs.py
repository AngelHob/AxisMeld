# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A single row of node tabs. Navigation never makes a modifier active."""

import bpy
from bpy.props import StringProperty
from axismeld import popup_choices
from .space_axismeld_layout import _t, is_maya_panel

_PREFIX = 'MOD:'
_CONSTRAINT = 'CON:'
_INTERNAL = {'COLLISION', 'SURFACE'}


def key(modifier):
    return f'{_PREFIX}{modifier.persistent_uid}:{modifier.as_pointer()}'


def _constraint_key(item):
    return f'{_CONSTRAINT}{item.type}:{item.as_pointer()}'


def inputs(obj):
    nodes = {key(modifier): modifier for modifier in obj.modifiers if modifier.type not in _INTERNAL}
    if obj.mode == 'OBJECT':
        nodes.update((_constraint_key(con), con) for con in obj.constraints if con.type not in {'IK', 'SPLINE_IK'})
    return nodes


def constraint(obj, page):
    return inputs(obj).get(page) if page.startswith(_CONSTRAINT) else None


def resolve(obj, page):
    return inputs(obj).get(page) if page.startswith(_PREFIX) else None


def signature(context, obj):
    from . import space_axismeld_attribute_filter as filters
    # Role buttons and input buttons share a token. Reject an old popup, including after reorder.
    inputs = tuple((mod.persistent_uid, mod.as_pointer(), mod.type, mod.name) for mod in obj.modifiers)
    constraints = tuple((con.as_pointer(), con.type, con.name) for con in obj.constraints)
    return str(hash((context.scene.session_uid, context.workspace.session_uid, context.view_layer.name,
                     obj.data.session_uid if obj.data else None,
                     obj.active_material.session_uid if obj.active_material else None, inputs, constraints,
                     filters.flags(context))))


def label_icon(context, page, modifiers=None):
    from .space_axismeld_dock import _ATTRIBUTE_LABELS
    from .properties_data_modifier import ModifierAddMenu

    obj = context.active_object
    if page in _ATTRIBUTE_LABELS:
        en, zh, icon = _ATTRIBUTE_LABELS[page]
        if icon is None:
            icon = bpy.types.Object.bl_rna.properties['type'].enum_items[obj.type].icon
        return _t(context, en, zh), icon
    mod = (modifiers if modifiers is not None else inputs(obj)).get(page)
    if mod is None:
        return '', 'NONE'
    if page.startswith(_CONSTRAINT):
        items = bpy.types.Constraint.bl_rna.properties['type'].enum_items
        icon = items[mod.type].icon if mod.type in items else 'CONSTRAINT'
        return mod.name, icon if icon and icon != 'NONE' else 'CONSTRAINT'
    return mod.name, ModifierAddMenu.MODIFIER_TYPES_TO_ICONS.get(mod.type, 'MODIFIER')


def _button(layout, page, token, current, revision, label='', icon='NONE', step=0, *, focused=True):
    op = layout.operator('ui.axismeld_attribute_tab', text=label, translate=False, icon=icon,
                         depress=focused and not step and current == page)
    op.page, op.token, op.step, op.current, op.revision = page, token, step, current, revision


def draw(layout, context, pages, current, token, width, *, focused=True):
    if not pages or (focused and len(pages) < 2):
        return
    row = layout.row(align=True)
    row.context_string_set('axismeld_attribute_current_page', current)
    row.context_string_set('axismeld_attribute_strip', '1')
    row.operator_context = 'EXEC_DEFAULT'
    modifiers = inputs(context.active_object)
    revision = signature(context, context.active_object)
    width = max(50, width - 36)
    minimum = 84 if modifiers else 62
    arrows = width < minimum * len(pages)
    available = width - (42 if arrows else 0)
    count = min(len(pages), max(1, int(available / minimum)))
    at = pages.index(current)
    first = min(len(pages) - count, max(0, at - (count - 1) // 2))

    if arrows:
        _button(row, current, token, current, revision, icon='TRIA_LEFT', step=-1)
    slots = row.grid_flow(columns=count, even_columns=True, align=True)
    for page in pages[first:first + count]:
        text, icon = label_icon(context, page, modifiers)
        if available / count < 52:
            text = ''
        elif available / count < 86:
            icon = 'NONE'
        _button(slots, page, token, current, revision, text, icon, focused=focused)
    if arrows:
        _button(row, current, token, current, revision, icon='TRIA_RIGHT', step=1)


_searches = {}


def reset():
    _searches.clear()


class UI_OT_axismeld_find_attribute_tab(bpy.types.Operator):
    bl_idname = 'ui.axismeld_find_attribute_tab'
    bl_label = 'Find Attribute Tab'
    bl_options = {'INTERNAL'}
    bl_property = 'choice'

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    current: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    revision: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice: bpy.props.EnumProperty(items=popup_choices.items('choice'), options={'SKIP_SAVE'},
                                   translation_context='AXISMELD_ATTRIBUTE_NAME')

    def _live(self, context):
        from . import space_axismeld_dock as dock
        if (not context.area or context.area.type != 'VIEW_3D' or not is_maya_panel(context) or
                dock._current(context.area) != dock._ATTRIBUTE or dock._target(context) is None or
                self.token != dock._attribute_token(context) or
                self.revision != signature(context, context.active_object)):
            return ()
        pages = dock._attribute_pages(context)
        return pages if dock._attribute_page(context, pages) == self.current else ()

    def invoke(self, context, event):
        pages = self._live(context)
        if not pages:
            return {'CANCELLED'}
        mods = inputs(context.active_object)
        items = []
        for i, page in enumerate(pages):
            name, icon = label_icon(context, page, mods)
            items.append((page, name, '', icon, i))
        popup_choices.bind(self, choice=items)
        window = context.window.as_pointer()
        _searches.pop(window, None)
        if len(_searches) >= 4:
            del _searches[next(iter(_searches))]
        _searches[window] = self.choice_request, self._popup_choices
        context.window_manager.invoke_search_popup(self)
        return {'INTERFACE'}

    def execute(self, context):
        from . import space_axismeld_dock as dock
        window = context.window.as_pointer()
        held = _searches.get(window)
        if not held or held[0] != self.choice_request:
            return {'CANCELLED'}
        del _searches[window]
        if not self.properties.is_property_set('choice') or self.choice not in self._live(context):
            return {'CANCELLED'}
        dock._remember_attribute_page(context, context.active_object, self.choice)
        context.area.tag_redraw()
        return {'FINISHED'}


classes = (UI_OT_axismeld_find_attribute_tab,)


def draw_list(layout, context, pages, current, token):
    """A right click also reaches tabs that could not fit in this window."""
    modifiers = inputs(context.active_object)
    revision = signature(context, context.active_object)
    layout.operator_context = 'EXEC_DEFAULT'
    layout.label(text=_t(context, 'Attribute Editor Tabs', '属性编辑器页签'), translate=False)
    if len(pages) > 12:
        row = layout.row()
        row.operator_context = 'INVOKE_DEFAULT'
        op = row.operator('ui.axismeld_find_attribute_tab', icon='VIEWZOOM', translate=False,
                          text=_t(context, 'Find All Tabs…', '搜索全部页签…'))
        op.token, op.current, op.revision = token, current, revision
        index = pages.index(current)
        window = min(len(pages) - 7, max(0, index - 3))
        nearby = pages[window:window + 7]
        pages = [key for key in pages if key not in modifiers or key in nearby]
    col = layout.column(align=True)
    for page in pages:
        label, icon = label_icon(context, page, modifiers)
        _button(col, page, token, current, revision, label, 'CHECKMARK' if current == page else icon)


def draw_input(layout, context, obj, modifier, *, pinned=False):
    from . import space_axismeld_modifier_fields as controls

    col = layout.column(align=True)
    col.use_property_split = False
    col.use_property_decorate = False
    if (context.mode != 'OBJECT' or obj.library or obj.override_library or not obj.is_editable or
            (not pinned and tuple(context.selected_objects) != (obj,))):
        col.label(text=_t(context, 'Read only', '只读'), icon='LOCKED', translate=False)
        col = col.column(align=True)
        col.enabled = False
    col.prop(modifier, 'name', text='', icon='MODIFIER')
    row = col.row(align=True)
    row.prop(modifier, 'show_viewport', text=_t(context, 'Viewport', '视区'), translate=False, toggle=True)
    row.prop(modifier, 'show_render', text=_t(context, 'Render', '渲染'), translate=False, toggle=True)
    col.separator()
    if not controls.draw(col, context, obj, modifier, pinned=pinned):
        layout.label(text=_t(context, 'More in Properties', '更多设置见属性'),
                     translate=False, icon='INFO')
