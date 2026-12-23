# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""View-local exclusions for related Attribute Editor tabs."""

import bpy
from bpy.props import StringProperty

from . import space_axismeld_attribute_tabs as tabs
from .space_axismeld_layout import _t, is_maya_panel


_excluded = {}
_EMPTY = frozenset()
_MAX_VIEWS = 128


def clear():
    _excluded.clear()


def _view(context):
    if (context.screen and context.area and context.area.type == 'VIEW_3D' and
            context.space_data and context.space_data == context.area.spaces.active):
        return context.screen.session_uid, context.area.as_pointer(), context.space_data.as_pointer()
    return None


def flags(context):
    """Immutable, safe to include in a tab revision even without an active object."""
    return _excluded.get(_view(context), _EMPTY)


def _store(context, values):
    key = _view(context)
    if key is None:
        return
    live = {(screen.session_uid, area.as_pointer(), space.as_pointer())
            for screen in bpy.data.screens for area in screen.areas
            for space in area.spaces if space.type == 'VIEW_3D'}
    for stale in _excluded.keys() - live:
        del _excluded[stale]
    _excluded.pop(key, None)
    if values and key in live:
        if len(_excluded) >= _MAX_VIEWS:
            del _excluded[next(iter(_excluded))]
        _excluded[key] = frozenset(values)
    context.area.tag_redraw()


def _kind(page, node):
    if page.startswith(('MOD:', 'CON:')):
        return page[:4] + node.type
    return None


def apply(context, obj, input_dict):
    """Filter the ordered related tabs only. Raw lookup remains available to pins."""
    hidden = flags(context)
    if not hidden or not obj:
        return input_dict
    return {page: node for page, node in input_dict.items() if _kind(page, node) not in hidden}


def reveal(context, obj, page):
    """Called only after validating and activating an explicit Channel Box jump."""
    if not obj or obj != context.active_object or not is_maya_panel(context):
        return False
    node = tabs.inputs(obj).get(page)
    if node is None:
        return False
    kind = _kind(page, node)
    hidden = flags(context)
    if kind in hidden:
        _store(context, hidden - {kind})
    return True


def _source(context):
    from . import space_axismeld_dock as dock

    key = _view(context)
    if (not key or not is_maya_panel(context) or dock._current(context.area) != dock._ATTRIBUTE or
            context.scene != context.window.scene or context.view_layer != context.window.view_layer or
            context.active_object != context.view_layer.objects.active):
        return None
    obj = context.active_object if dock._target(context) is not None else None
    counts = {}
    if obj:
        for page, node in tabs.inputs(obj).items():
            kind = _kind(page, node)
            if kind:
                counts[kind] = counts.get(kind, 0) + 1
    hidden = flags(context)
    token = str(hash((key, context.window.as_pointer(), context.workspace.session_uid,
                      context.scene.session_uid, context.view_layer.as_pointer(), context.mode,
                      dock._attribute_token(context) if obj else None,
                      tabs.signature(context, obj) if obj else None, hidden)))
    return token, counts, hidden


class UI_OT_axismeld_attribute_filter(bpy.types.Operator):
    bl_idname = 'ui.axismeld_attribute_filter'
    bl_label = 'Filter Attribute Tabs by Node Type'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        source = _source(context)
        if not source or self.token != source[0]:
            self.report({'WARNING'}, _t(context, 'Attribute tabs changed. Reopen the menu.',
                                       '属性页签已变化，请重新打开菜单。'))
            return {'CANCELLED'}
        _, counts, hidden = source
        if self.action == 'CLEAR' and hidden:
            result = _EMPTY
        elif self.action == 'INVERT' and counts:
            result = hidden.symmetric_difference(counts)
        elif self.action in counts or self.action in hidden:
            result = hidden ^ {self.action}
        else:
            return {'CANCELLED'}
        _store(context, result)
        return {'FINISHED'}


def _label(kind):
    prefix, identifier = kind.split(':', 1)
    owner = bpy.types.Modifier if prefix == 'MOD' else bpy.types.Constraint
    prop = owner.bl_rna.properties['type']
    item = prop.enum_items.get(identifier)
    if not item:
        return identifier
    return bpy.app.translations.pgettext_iface(item.name, prop.translation_context)


class AXISMELD_MT_attribute_filter(bpy.types.Menu):
    bl_idname = 'AXISMELD_MT_attribute_filter'
    bl_label = 'Exclude by Node Type'

    def draw(self, context):
        layout = self.layout
        source = _source(context)
        if not source:
            return
        token, counts, hidden = source
        layout.operator_context = 'EXEC_DEFAULT'

        def entry(action, text, icon, enabled=True):
            row = layout.row()
            row.enabled = enabled
            op = row.operator('ui.axismeld_attribute_filter', text=text, icon=icon, translate=False)
            op.token, op.action = token, action

        entry('INVERT', _t(context, 'Invert Types on This Object', '反转此物体的类型筛选'),
              'ARROW_LEFTRIGHT', bool(counts))
        entry('CLEAR', _t(context, 'Clear All Exclusions', '清空全部排除项'), 'X', bool(hidden))
        if not counts and not hidden:
            layout.label(text=_t(context, 'No related tabs', '没有相关页签'), translate=False)
            return

        for prefix, title in (('MOD:', _t(context, 'Modifiers', '修改器')),
                              ('CON:', _t(context, 'Constraints', '约束'))):
            kinds = [kind for kind in counts if kind.startswith(prefix)]
            kinds.extend(sorted(kind for kind in hidden if kind.startswith(prefix) and kind not in counts))
            if not kinds:
                continue
            layout.separator()
            layout.label(text=title, translate=False)
            for kind in kinds:
                entry(kind, f"{_label(kind)} ({counts.get(kind, 0)})",
                      'CHECKBOX_HLT' if kind in hidden else 'CHECKBOX_DEHLT')


def draw(layout, context):
    layout.menu(AXISMELD_MT_attribute_filter.bl_idname, translate=False,
                text=_t(context, 'Exclude by Node Type', '按节点类型排除'))


classes = (UI_OT_axismeld_attribute_filter, AXISMELD_MT_attribute_filter)
