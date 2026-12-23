# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A local, editable view of the captured object's modifier stack or its direct users."""
import bpy
from bpy.props import BoolProperty, CollectionProperty, IntProperty, StringProperty

from . import context_history as history, context_view, menubar_runtime as runtime
from .context_history import _text


def _entries(context, outgoing):
    if not outgoing:
        active = context.active_object
        if len(active.modifiers) > history._STACK_LIMIT:
            raise OverflowError
        grouped = {mod.as_pointer(): (active, mod, []) for mod in active.modifiers}
        for entry in history._section(context, False, include_modifier=True):
            if entry is None:
                raise OverflowError
            _, _, proof, _, mod = entry
            grouped[mod.as_pointer()][2].append(proof)
        return tuple(grouped.values())
    # A single modifier can reference the target in several slots.
    groups = {}
    for entry in history._section(context, True, include_modifier=True):
        if entry is None:
            raise OverflowError
        _, _, proof, owner, mod = entry
        groups.setdefault(mod.as_pointer(), (owner, mod, []))[2].append(proof)
    return tuple(groups.values())


def _capture(context, command):
    if command not in history.TABLES or not history.available(context, command)[0]:
        return None, ()
    source = runtime.source_token(context)
    if not source:
        return None, ()
    entries = _entries(context, history.TABLES[command])
    selected = tuple(sorted(history._identity(obj) for obj in context.selected_objects))
    eligible = context_view.selectable(context)
    if context.active_object not in eligible:
        return None, ()
    state, modifiers = [], []
    for owner, mod, refs in entries:
        writable = (owner in eligible and owner.mode == 'OBJECT' and not owner.hide_select and
                    owner.visible_get(view_layer=context.view_layer, viewport=context.space_data) and
                    owner.is_editable and not owner.library and not owner.override_library and
                    not owner.animation_data and not mod.is_property_readonly('show_viewport'))
        state.append((history._identity(owner), mod.persistent_uid, mod.as_pointer(), mod.type,
                      mod.name, tuple(refs), writable, mod.show_viewport, mod.show_render))
        modifiers.append(mod)
    key = (source, context.workspace.session_uid, command, history._identity(context.active_object),
           selected, tuple(state))
    return key, modifiers


class AXISMELD_PG_history_item(bpy.types.PropertyGroup):
    name: StringProperty()
    enabled: BoolProperty(name='Show in Viewport')
    original: BoolProperty()
    render: BoolProperty()
    writable: BoolProperty()


class AXISMELD_UL_history_items(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        change = 'DOT' if item.enabled != item.original else 'BLANK1'
        row.label(text=item.name, icon=change if item.writable else 'LOCKED', translate=False)
        cell = row.row(align=True)
        cell.enabled = item.writable
        cell.prop(item, 'enabled', text='', icon='RESTRICT_VIEW_OFF' if item.enabled else 'RESTRICT_VIEW_ON',
                  emboss=False)
        row.label(text='', icon='RESTRICT_RENDER_OFF' if item.render else 'RESTRICT_RENDER_ON')


class OBJECT_OT_axismeld_modifier_table(bpy.types.Operator):
    bl_idname = 'object.axismeld_modifier_table'
    bl_label = 'Modifier States'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    modifier_rows: CollectionProperty(type=AXISMELD_PG_history_item, options={'SKIP_SAVE'})
    index: IntProperty(default=0, options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        try:
            self._key, mods = _capture(context, self.command)
        except OverflowError:
            self.report({'WARNING'}, _text(context, 'Too many objects or modifiers to list safely',
                                          '对象或修改器超出完整列表上限'))
            return {'CANCELLED'}
        except history._ERRORS:
            return {'CANCELLED'}
        if not self._key or not mods:
            self.report({'INFO'}, _text(context, 'No matching modifiers', '没有匹配的修改器'))
            return {'CANCELLED'}
        outgoing = history.TABLES[self.command]
        kind = (_text(context, 'All Direct Modifier Users', '所有直接引用的修改器') if outgoing else
                _text(context, 'Full Modifier Stack', '完整修改器栈'))
        self.modifier_rows.clear()
        for index, (record, mod) in enumerate(zip(self._key[-1], mods), 1):
            row = self.modifier_rows.add()
            owner = mod.id_data.name_full
            row.name = f'{index}  ·  {owner}  /  {mod.name}' if outgoing else f'{index}  ·  {mod.name}'
            row.writable, row.original, row.render = record[-3:]
            row.enabled = row.original
        return context.window_manager.invoke_props_dialog(
            self, width=520, title=kind + ' · ' + context.active_object.name_full,
            confirm_text=_text(context, 'Apply', '应用'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=_text(context, 'Toggle viewport visibility · Render is read-only',
                                '点显示器切换视窗可见性 · 渲染状态只读'), translate=False)
        layout.template_list('AXISMELD_UL_history_items', self.command.replace('.', '_'),
                             self, 'modifier_rows', self, 'index', rows=min(len(self.modifier_rows), 10), maxrows=15)
        changed = sum(row.enabled != row.original for row in self.modifier_rows)
        layout.label(text=_text(context, f'{changed} changes including filtered rows · {len(self.modifier_rows)} total',
                                 f'含筛选隐藏行在内，共修改 {changed} 项 · 总计 {len(self.modifier_rows)} 项'),
                     translate=False)

    def check(self, context):
        return True

    def execute(self, context):
        key = getattr(self, '_key', None)
        if not key or self.command != key[2] or len(self.modifier_rows) != len(key[-1]):
            return {'CANCELLED'}
        try:
            source = runtime._from_token(context, key[0], True)
            if source:
                with runtime._override(source):
                    current, mods = _capture(bpy.context, self.command)
                    if current == key:
                        changes = []
                        for record, item, mod in zip(key[-1], self.modifier_rows, mods):
                            if record[-2] != item.enabled:
                                if not record[-3]:
                                    return {'CANCELLED'}
                                changes.append(mod)
                        if not changes:
                            return {'CANCELLED'}
                        # Every differing boolean is flipped once by the shared rollback path.
                        return history._apply_changes(self, bpy.context, changes, select=False)
        except (history._ERRORS + (OverflowError,)):
            pass
        self.report({'WARNING'}, _text(context, 'Modifier state changed. Reopen the list.',
                                      '修改器状态已变化，请重新打开列表。'))
        return {'CANCELLED'}


classes = (AXISMELD_PG_history_item, AXISMELD_UL_history_items, OBJECT_OT_axismeld_modifier_table)
