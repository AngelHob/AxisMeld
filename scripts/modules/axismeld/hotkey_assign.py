# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Preview a single existing keymap row on the visual keyboard in Preferences."""

from collections import Counter
from dataclasses import dataclass

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import hotkey_keyboard as keys
from . import hotkey_new, hotkey_occupancy, hotkey_row
from .profiles import KEY_TYPES
from .translations import iface, tip


# A Preferences editor owns a short-lived proposal. No cached keymap/RNA objects.
@dataclass
class Proposal:
    source: tuple
    token: tuple
    command: str
    original: str
    modifiers: tuple
    key: str = ''
    occupied: tuple = ()
    error: str = ''
    extra: bool = False
    creating: bool = False

    @property
    def backend(self):
        return hotkey_new if self.creating else hotkey_row

    def choose(self, context, key, modifiers):
        self.error = ''
        self.key, self.modifiers = key, tuple(bool(v) for v in modifiers)
        self.occupied = ()
        if not key:
            return
        if key not in KEY_TYPES or key not in keys._EVENTS or key.endswith('MOUSE'):
            self.error = 'Use the native row to assign this type of input'
            self.key = ''
            return
        self.extra |= any(key in row for row in keys._EXTRA)
        try:
            pair = self.backend.resolve(context, self.token)
            if not pair:
                self.error = _STALE
                return
            self.occupied = hotkey_occupancy.conflicts(context, *pair, self.command, key, self.modifiers)
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
            self.error = 'Cannot check this shortcut. Use the native keymap row.'


_proposals = {}
_STALE = 'This binding changed. Select the row again.'


def discard(space):
    _proposals.pop(space.as_pointer(), None)


def current(context):
    if not _proposals or getattr(context.space_data, 'type', '') != 'PREFERENCES':
        return None
    editor = context.space_data.as_pointer()
    draft = _proposals.get(editor)
    if draft and (context.preferences.active_section != 'KEYMAP' or
                  draft.source != keys._source(context.window, context.area, keys._active(context)) or
                  keys._route(context) != (draft.command,)):
        discard(context.space_data)
        return None
    return draft


def _target(context, owner, item_id, snapshot, command):
    user = context.window_manager.keyconfigs.user
    for base in user.keymaps if user else ():
        if base.name != owner or base.is_modal:
            continue
        km = base.active()
        item = km.keymap_items.from_id(item_id)
        if item:
            token = hotkey_row.stamp(km, item, command)
            if token is not None and repr(token) == snapshot:
                return token, item
    return None


class AXISMELD_OT_hotkey_pick(bpy.types.Operator):
    bl_idname = 'axismeld.hotkey_pick'
    bl_label = 'Choose Shortcut'
    bl_description = 'Preview a shortcut for this row on the visual keyboard. Only Apply changes the binding.'
    bl_options = {'INTERNAL'}

    owner: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    creating: BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})
    item_id: IntProperty(options={'SKIP_SAVE', 'HIDDEN'})
    snapshot: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return keys.AXISMELD_OT_hotkey_lookup.poll(context) and context.preferences.active_section == 'KEYMAP'

    def execute(self, context):
        path = keys._route(context)
        if len(path) != 1 or not self.snapshot:
            return {'CANCELLED'}
        if self.creating:
            token = hotkey_new.stamp(context, path[0], self.owner)
            target = (token, None) if token and repr(token) == self.snapshot else None
        else:
            target = _target(context, self.owner, self.item_id, self.snapshot, path[0])
        if not target:
            self.report({'WARNING'}, iface(_STALE))
            return {'CANCELLED'}
        token, item = target
        source = keys._source(context.window, context.area, keys._active(context))
        draft = Proposal(source, token, path[0],
                         item.to_string() if item and item.active else iface('Unassigned'),
                         tuple(bool(getattr(item, mod, False)) for mod in keys._MODS),
                         creating=self.creating)
        editor = context.space_data.as_pointer()
        if len(_proposals) >= 8 and editor not in _proposals:
            _proposals.pop(next(iter(_proposals)))
        _proposals[editor] = draft
        context.area.tag_redraw()
        return {'FINISHED'}


class AXISMELD_OT_hotkey_candidate(bpy.types.Operator):
    bl_idname = 'axismeld.hotkey_candidate'
    bl_label = 'Preview Shortcut'
    bl_options = {'INTERNAL'}

    event: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        if properties.event == 'apply':
            return tip('Assign and enable this row only. Other shortcuts stay unchanged.')
        if properties.event == 'cancel':
            return tip('Discard this proposed shortcut')
        return tip('Preview a shortcut without changing the current binding')

    def execute(self, context):
        draft = current(context)
        if not draft:
            return {'CANCELLED'}
        event = self.event
        if event == 'cancel':
            discard(context.space_data)
        elif event == 'apply':
            if not draft.key or draft.error:
                return {'CANCELLED'}
            if draft.occupied or _unchanged(draft):
                return {'CANCELLED'}
            if draft.backend.apply(context, draft.token, draft.key, draft.modifiers):
                discard(context.space_data)
                self.report({'INFO'}, iface('Shortcut assigned') + '  ' + keys._query(draft.key, draft.modifiers)[1:])
            else:
                draft.choose(context, draft.key, draft.modifiers)
                if not draft.occupied:
                    draft.error = _STALE
        elif event == 'extra':
            draft.extra = not draft.extra
        elif event in keys._MODS:
            mods = tuple(not v if m == event else v for m, v in zip(keys._MODS, draft.modifiers))
            draft.choose(context, draft.key, mods)
        elif event in keys._EVENTS:
            draft.choose(context, '' if draft.key == event else event, draft.modifiers)
        else:
            return {'CANCELLED'}
        context.area.tag_redraw()
        return {'FINISHED'}


def button(row, path, km, item):
    if len(path) == 1 and (token := hotkey_row.stamp(km, item, path[0])) is not None:
        op = row.operator('axismeld.hotkey_pick', text='', icon='KEY_EMPTY1')
        op.owner, op.item_id, op.snapshot = km.name, item.id, repr(token)


def draw_missing(context, layout, command):
    """Mode buttons are proposals. Opening the list must not create even a disabled row."""
    if current(context):
        return True
    names = [(name, token) for name in hotkey_new.targets(command)
             if (token := hotkey_new.stamp(context, command, name))]
    grid = None
    for name, token in names:
        if grid is None:
            group = layout.column(align=True)
            group.label(text='Add Shortcut by Mode')
            width = context.region.width / max(0.5, context.preferences.system.ui_scale)
            grid = group.grid_flow(columns=min(len(names), max(1, min(3, int(width // 200)))),
                                   even_columns=True, align=True, row_major=True)
        op = grid.operator('axismeld.hotkey_pick', text=iface(name, 'WindowManager'),
                           icon='ADD', translate=False)
        op.owner, op.snapshot, op.creating = name, repr(token), True
    return grid is not None


def _unchanged(draft):
    return not draft.creating and draft.token[-1] == (draft.key, *draft.modifiers, True)


def draw(context, layout, display_keymaps):
    draft = current(context)
    if not draft:
        return False

    narrow = context.region.width / max(0.5, context.preferences.system.ui_scale) < 560
    box = layout.box()
    head = box.row(align=True)
    head.label(text=iface('Choose Shortcut') + '  ·  ' + iface(draft.token[1], 'WindowManager'),
               icon='KEYINGSET', translate=False)
    actions = box.row(align=True) if narrow else head
    pair = draft.backend.resolve(context, draft.token)
    if not pair:
        actions.operator('axismeld.hotkey_candidate', text='Cancel').event = 'cancel'
        box.label(text=iface(_STALE), icon='INFO', translate=False)
        return True

    from .commands import COMMANDS
    title = keys.binding_title(COMMANDS[draft.command])
    proposed = keys._query(draft.key, draft.modifiers)[1:] if draft.key else '…'
    box.label(text=f'{title}    {draft.original}   →   {proposed}', translate=False)

    listening = any(op.bl_idname == 'AXISMELD_OT_hotkey_listen' and
                    op.properties.owner == str(context.space_data.as_pointer())
                    for op in context.window.modal_operators)
    apply_row = actions.row(align=True)
    apply_row.enabled = bool(draft.key and not (draft.error or draft.occupied or _unchanged(draft) or listening))
    apply_row.operator('axismeld.hotkey_candidate', text='Apply', icon='CHECKMARK').event = 'apply'
    actions.operator('axismeld.hotkey_candidate', text='Cancel').event = 'cancel'

    bar = box.row(align=True)
    for name, pressed in zip(keys._MODS, draft.modifiers):
        bar.operator('axismeld.hotkey_candidate', text=name.title(), translate=False,
                     depress=pressed).event = name
    bar.separator()
    bar.operator('axismeld.hotkey_candidate', text='Numpad', depress=draft.extra).event = 'extra'
    listen = bar.row(align=True)
    listen.operator_context = 'INVOKE_REGION_WIN'
    listen.operator('axismeld.hotkey_listen', text='Record Key', icon='KEY_EMPTY1', depress=listening)

    if listening:
        box.label(text='Press a shortcut (Esc or click to cancel)', icon='INFO')
    elif draft.error:
        box.label(text=iface(draft.error), icon='ERROR', translate=False)
    elif draft.occupied:
        note = box.column(align=True)
        note.alert = True
        note.label(text=iface('Shortcut in use') + '  ·  ' + str(len(draft.occupied)),
                   translate=False, icon='ERROR')
        for name, command in draft.occupied[:3]:
            note.label(text=iface(name, 'WindowManager') + '  /  ' + iface(command), translate=False)
        if len(draft.occupied) > 3:
            note.label(text='+' + str(len(draft.occupied) - 3), translate=False)
    elif draft.key:
        label = ('Apply adds one shortcut in this mode' if draft.creating else
                 'Already assigned to this row' if _unchanged(draft) else
                 'Apply changes this row only')
        box.label(text=label, icon='INFO')
    else:
        box.label(text='Choose a key or record a shortcut. Highlighted keys have bindings.', icon='INFO')

    counts = Counter(item.type for _km, item in keys._entries(display_keymaps, 'VIEW', draft.modifiers)
                     if item.active)
    keys.draw_keys(box, narrow=narrow, extra=draft.extra, current=draft.key, active=counts, assigning=True)
    return True


classes = (AXISMELD_OT_hotkey_pick, AXISMELD_OT_hotkey_candidate)
