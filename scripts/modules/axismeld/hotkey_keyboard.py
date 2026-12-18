# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""An interactive view of Blender's existing keymaps. This module never changes a binding."""

from collections import Counter

import bpy
from bpy.props import StringProperty

from .commands import PRESET_NAME
from .translations import iface, tip


_MODS = ('ctrl', 'shift', 'alt')
_DIGITS = ('ONE', 'TWO', 'THREE', 'FOUR', 'FIVE', 'SIX', 'SEVEN', 'EIGHT', 'NINE', 'ZERO')
_VIEW_MAPS = frozenset({
    'Window', 'Screen', 'Screen Editing', 'Object Non-modal', 'Object Mode', 'Mesh', 'Curve',
    'Armature', 'Pose', 'Lattice', 'Metaball', 'Paint Curve', 'Sculpt', 'Vertex Paint', 'Weight Paint',
    'Image Paint', '3D View', '3D View Generic', 'Frames', 'Animation',
})
_MAIN = (
    ('ESC', *('F' + str(i) for i in range(1, 13)), 'DEL'),
    ('ACCENT_GRAVE', *_DIGITS, 'MINUS', 'EQUAL', 'BACK_SPACE'),
    ('TAB', *'QWERTYUIOP', 'LEFT_BRACKET', 'RIGHT_BRACKET', 'BACK_SLASH'),
    (*'ASDFGHJKL', 'SEMI_COLON', 'QUOTE', 'RET'),
    (*'ZXCVBNM', 'COMMA', 'PERIOD', 'SLASH', 'SPACE'),
    ('LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE',
     'LEFT_ARROW', 'UP_ARROW', 'DOWN_ARROW', 'RIGHT_ARROW'),
)
_EXTRA = (
    ('INSERT', 'HOME', 'PAGE_UP', 'END', 'PAGE_DOWN', 'PAUSE'),
    ('NUMPAD_7', 'NUMPAD_8', 'NUMPAD_9', 'NUMPAD_SLASH', 'NUMPAD_ASTERIX'),
    ('NUMPAD_4', 'NUMPAD_5', 'NUMPAD_6', 'NUMPAD_MINUS', 'NUMPAD_PLUS'),
    ('NUMPAD_1', 'NUMPAD_2', 'NUMPAD_3', 'NUMPAD_0', 'NUMPAD_PERIOD', 'NUMPAD_ENTER'),
)
_EVENTS = frozenset(event for row in (*_MAIN, *_EXTRA) for event in row)
_LABELS = {
    **{event: str((i + 1) % 10) for i, event in enumerate(_DIGITS)},
    **{'NUMPAD_' + str(i): 'N' + str(i) for i in range(10)},
    'ACCENT_GRAVE': '`', 'MINUS': '-', 'EQUAL': '=', 'LEFT_BRACKET': '[', 'RIGHT_BRACKET': ']',
    'BACK_SLASH': '\\', 'SLASH': '/', 'SEMI_COLON': ';', 'QUOTE': "'", 'COMMA': ',', 'PERIOD': '.',
    'ESC': 'Esc', 'DEL': 'Del', 'BACK_SPACE': '⌫', 'TAB': 'Tab', 'RET': '↵', 'SPACE': 'Space',
    'LEFT_ARROW': '←', 'RIGHT_ARROW': '→', 'UP_ARROW': '↑', 'DOWN_ARROW': '↓',
    'LEFTMOUSE': 'LMB', 'MIDDLEMOUSE': 'MMB', 'RIGHTMOUSE': 'RMB',
    'WHEELUPMOUSE': 'Wheel ↑', 'WHEELDOWNMOUSE': 'Wheel ↓',
    'INSERT': 'Ins', 'HOME': 'Home', 'END': 'End', 'PAGE_UP': 'PgUp', 'PAGE_DOWN': 'PgDn',
    'PAUSE': 'Pause', 'NUMPAD_PERIOD': 'N.', 'NUMPAD_ENTER': 'N↵', 'NUMPAD_PLUS': 'N+',
    'NUMPAD_MINUS': 'N-', 'NUMPAD_SLASH': 'N/', 'NUMPAD_ASTERIX': 'N*',
}


def _active(context):
    active = context.window_manager.keyconfigs.active
    return active.preferences if active and active.name == PRESET_NAME else None


def _modifiers(prefs):
    return tuple(int(getattr(prefs, 'hotkey_' + key)) for key in _MODS)


def _query(event, modifiers):
    keys = [name.title() for name, value in zip(_MODS, modifiers) if value]
    return '=' + '+'.join([*keys, event])


def selected(space):
    """Only take ownership of exact, canonical keyboard queries."""
    if space.filter_type == 'KEY':
        parts = space.filter_text.strip()
        if parts.startswith('='):
            event = parts.rsplit('+', 1)[-1].lstrip('=').upper()
            if event in _EVENTS:
                flags = frozenset(parts[1:].lower().split('+')[:-1])
                modifiers = tuple(int(key in flags) for key in _MODS)
                if _query(event, modifiers).casefold() == parts.casefold():
                    return event, modifiers
    return None, None


def map_visible(km, scope):
    return scope != 'VIEW' or (not km.is_modal and (km.space_type == 'VIEW_3D' or km.name in _VIEW_MAPS))


def item_visible(kmi, scope):
    return scope != 'AXIS' or kmi.idname.startswith('axismeld.') or '.axismeld_' in kmi.idname


def item_matches(item, scope, modifiers):
    ctrl, shift, alt = modifiers
    return (item_visible(item, scope) and item.ctrl == ctrl and item.shift == shift and item.alt == alt and
            item.oskey == 0 and item.hyper == 0 and not item.any and item.key_modifier == 'NONE')


def _entries(display_keymaps, scope, modifiers, *, only=None):
    for km, _kc in display_keymaps:
        active = km.active()
        if not map_visible(active, scope):
            continue
        for item in active.keymap_items:
            event = item.type
            if (event == only if only else event in _EVENTS) and item_matches(item, scope, modifiers):
                yield active, item


class AXISMELD_OT_hotkey_lookup(bpy.types.Operator):
    bl_idname = 'axismeld.hotkey_lookup'
    bl_label = 'Find Key Bindings'
    bl_options = {'INTERNAL'}

    event: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return getattr(context.space_data, 'type', '') == 'PREFERENCES' and _active(context) is not None

    @classmethod
    def description(cls, context, properties):
        event = properties.event
        if event not in _EVENTS:
            return tip('Change the keyboard filter without changing any shortcuts')
        from bl_keymap_utils.io import keyconfig_merge
        from rna_keymap_ui import _keymap_item_name
        prefs = _active(context)
        if not prefs:
            return ''
        kc = context.window_manager.keyconfigs.user
        modifiers = selected(context.space_data)[1] or _modifiers(prefs)
        lines = [_query(event, modifiers)[1:]]
        for km, kmi in _entries(keyconfig_merge(kc, kc), prefs.hotkey_scope, modifiers, only=event):
            if len(lines) >= 8:
                lines.append('…')
                break
            name = _keymap_item_name(kmi) or kmi.propvalue or kmi.idname
            value = bpy.types.KeyMapItem.bl_rna.properties['value'].enum_items.get(kmi.value)
            phase = iface(value.name, 'WindowManager') if value else kmi.value
            off = '' if kmi.active else ' · ' + tip('Disabled')
            lines.append(iface(km.name, 'WindowManager') + '  /  ' + iface(name) + '  ·  ' + phase + off)
        if len(lines) == 1:
            lines.append(tip('No exact binding in this scope. Prefix and wildcard shortcuts may still apply.'))
        return '\n'.join(lines)

    def execute(self, context):
        prefs, space = _active(context), context.space_data
        current, held = selected(space)
        event = self.event
        if event not in _EVENTS and event not in _MODS and event != 'clear':
            return {'CANCELLED'}
        if held:
            for mod, value in zip(_MODS, held):
                setattr(prefs, 'hotkey_' + mod, bool(value))
        if event in _MODS:
            field = 'hotkey_' + event
            setattr(prefs, field, not getattr(prefs, field))
            if current:
                space.filter_text = _query(current, _modifiers(prefs))
        elif event == 'clear' or event == current:
            if current:
                space.filter_text = ''
            if event == 'clear':
                for mod in _MODS:
                    setattr(prefs, 'hotkey_' + mod, False)
        else:
            space.filter_type = 'KEY'
            space.filter_text = _query(event, _modifiers(prefs))
        context.area.tag_redraw()
        return {'FINISHED'}


def draw(context, layout, display_keymaps):
    prefs = _active(context)
    if prefs is None:
        return 'ALL'
    top = layout.row(align=True)
    opened = prefs.hotkey_keyboard
    top.prop(prefs, 'hotkey_keyboard', text='Visual Keyboard', emboss=False,
             icon='DISCLOSURE_TRI_DOWN' if opened else 'DISCLOSURE_TRI_RIGHT')
    if not opened:
        return 'ALL'
    narrow = context.region.width / max(0.5, context.preferences.system.ui_scale) < 560
    scope = prefs.hotkey_scope
    if narrow:
        top = layout.row(align=True)
    top.prop(prefs, 'hotkey_scope', expand=True)
    current, held = selected(context.space_data)
    modifiers = held or _modifiers(prefs)
    totals, active = Counter(), Counter()
    for _km, item in _entries(display_keymaps, scope, modifiers):
        totals[item.type] += 1
        if item.active:
            active[item.type] += 1
    keyboard = layout.box()
    bar = keyboard.row(align=True)
    for name, pressed in zip(_MODS, modifiers):
        bar.operator('axismeld.hotkey_lookup', text=name.title(), translate=False,
                     depress=bool(pressed)).event = name
    bar.separator()
    bar.prop(prefs, 'hotkey_extra', text='Numpad', toggle=True)
    bar.operator('axismeld.hotkey_lookup', text='', icon='LOOP_BACK').event = 'clear'
    info = keyboard.row(align=True)
    if current:
        info.label(text=_query(current, modifiers)[1:] + '   ' + str(active[current]) + ' / ' +
                   str(totals[current]) + '  ' + iface('active / total'), translate=False, icon='KEYINGSET')
    else:
        info.label(text='Highlighted keys have active exact bindings', icon='INFO')
    for keys in (*_MAIN, *(_EXTRA if prefs.hotkey_extra else ())):
        size = (len(keys) + 1) // 2 if narrow and len(keys) > 8 else len(keys)
        for start in range(0, len(keys), size):
            row = keyboard.row(align=True)
            row.scale_y = 1.1
            for event in keys[start:start + size]:
                label = _LABELS.get(event, event)
                if event == current:
                    label = '[' + label + ']'
                row.operator('axismeld.hotkey_lookup', text=label, translate=False,
                             depress=bool(active[event])).event = event
    return scope if current else 'ALL'


classes = (AXISMELD_OT_hotkey_lookup,)
