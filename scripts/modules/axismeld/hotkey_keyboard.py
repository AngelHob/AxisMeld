# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Browse existing keymaps. Only the explicit single-row Apply action changes a binding."""

from collections import Counter
from functools import cache

import bpy
from bpy.props import StringProperty

from .commands import PRESET_NAME
from .translations import iface, tip


_MODS = ('ctrl', 'shift', 'alt')
_DIGITS = ('ONE', 'TWO', 'THREE', 'FOUR', 'FIVE', 'SIX', 'SEVEN', 'EIGHT', 'NINE', 'ZERO')
_VIEW_MAPS = frozenset({
    'Window', 'Screen', 'Screen Editing', 'Object Non-modal', 'Object Mode', 'Mesh', 'Curve',
    'Armature', 'Particle', 'Pose', 'Lattice', 'Metaball', 'Paint Curve', 'Sculpt', 'Vertex Paint', 'Weight Paint',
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


def binding_command(km, item):
    """Resolve this live item, including native held gestures. Never infer from the key."""
    if km.is_modal or not (item.idname.startswith('axismeld.') or '.axismeld_' in item.idname):
        return None
    from .commands import COMMANDS
    from .keymap import command_operator, gesture_command

    if (gesture := gesture_command(item)) is not None:
        return COMMANDS.get(gesture)
    if item.idname not in {'wm.axismeld_command', 'wm.axismeld_menu_set', 'ui.axismeld_swap_attribute_channel',
                           'pose.axismeld_select_all_bones', 'pose.axismeld_bone_command', 'view3d.axismeld_panel_display',
                           'pose.axismeld_bone_invert', 'object.axismeld_object_mesh_entry',
                           'view3d.axismeld_mask_return', 'view3d.axismeld_control_clear', 'view3d.axismeld_control_select'}:
        return None
    try:
        command = COMMANDS.get(item.properties.command)
    except (AttributeError, ReferenceError, TypeError):
        return None
    return command if command and command_operator(command.id, km.name) == item.idname else None


@cache
def _maya_aliases():
    """Index static identities only. Do not retain keymaps, items or translated UI state."""
    from .maya_menu_catalog import CORE_BINDINGS, PREFERRED_BINDINGS, UNAVAILABLE_BINDINGS
    from .modeling_registry import SPECS

    candidates = {}
    for spec in SPECS.values():
        for name in spec.maya:
            if name:
                candidates.setdefault(name, set()).add(spec.id)
    mapping = {name: next(iter(ids)) for name, ids in candidates.items() if len(ids) == 1}
    mapping.update((name, binding[0]) for name, binding in CORE_BINDINGS.items())
    mapping.update(PREFERRED_BINDINGS)
    from .interaction_keys import ALIASES
    mapping.update(ALIASES)
    aliases = {}
    for name, key in mapping.items():
        if key and name not in UNAVAILABLE_BINDINGS:
            aliases.setdefault(key, []).append(name.casefold())
    return aliases


@cache
def _menu_captions():
    """Keep aliases per resolved command, including rows without a Maya runtime command."""
    from .hotbox_catalog import default_catalog
    from .maya_menu_catalog import MAYA_ROW_IDS
    from .translations_maya import MENU_CONTEXT, MENU_LABELS, WORKSPACE_CONTEXT, WORKSPACE_LABELS

    captions = {}
    pending = list(default_catalog())
    while pending:
        row = pending.pop()
        if row['kind'] != 'command':
            pending.extend(row['children'])
            continue
        # Children of a command are separate option buttons, not aliases of that command.
        if row['id'] not in MAYA_ROW_IDS or not row['enabled'] or not row['command']:
            continue
        label = row['label']
        context = (WORKSPACE_CONTEXT if label in WORKSPACE_LABELS else
                   MENU_CONTEXT if label in MENU_LABELS else 'Operator')
        zh = WORKSPACE_LABELS.get(label) or MENU_LABELS.get(label, '')
        captions.setdefault(row['command'], set()).add((label, context, zh))
    return captions


def binding_title(command):
    """Keep the slot recognisable when users give two menus the same name."""
    title = iface(command.label, 'Operator')
    if command.id.startswith('hotbox.personal_'):
        from . import hotbox_runtime, interaction_keys
        if root := interaction_keys.PERSONAL.get(command.id):
            return title + ' · ' + hotbox_runtime.marking_name(root)
    return title


def matches_command(km, item, query):
    command = binding_command(km, item)
    return command is not None and command_matches(command, query)


def command_matches(command, query):
    """Search the same captions and identifiers before and after assigning a key."""
    from .translations import ZH_HANS

    query = query.casefold()
    label = command.label
    return (query in command.id.casefold() or query in label.casefold() or
            query in ZH_HANS.get(label, '').casefold() or query in binding_title(command).casefold() or
            any(query in name for name in _maya_aliases().get(command.id, ())) or
            any(query in caption.casefold() or query in zh.casefold() or
                query in ZH_HANS.get(caption, '').casefold() or query in iface(caption, context).casefold()
                for caption, context, zh in _menu_captions().get(command.id, ()) if caption != label or zh))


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


def edited_item(item):
    return item.is_user_defined or item.is_user_modified


def _entries(display_keymaps, scope, modifiers, *, only=None, edited=False):
    for km, _kc in display_keymaps:
        active = km.active()
        if not map_visible(active, scope):
            continue
        for item in active.keymap_items:
            event = item.type
            if ((event == only if only else event in _EVENTS) and item_matches(item, scope, modifiers)
                    and (not edited or edited_item(item))):
                yield active, item


class WM_OT_axismeld_hotkey_lookup(bpy.types.Operator):
    bl_idname = 'wm.axismeld_hotkey_lookup'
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
        edited = prefs.hotkey_modified and not _route(context)
        for km, kmi in _entries(keyconfig_merge(kc, kc), prefs.hotkey_scope, modifiers, only=event, edited=edited):
            if len(lines) >= 8:
                lines.append('…')
                break
            command = binding_command(km, kmi)
            name = _keymap_item_name(kmi) or kmi.propvalue or kmi.idname
            identity = '  [' + command.id + ']' if command else ''
            value = bpy.types.KeyMapItem.bl_rna.properties['value'].enum_items.get(kmi.value)
            phase = iface(value.name, 'WindowManager') if value else kmi.value
            off = '' if kmi.active else ' · ' + tip('Disabled')
            lines.append(iface(km.name, 'WindowManager') + '  /  ' + iface(name) + '  ·  ' + phase + off + identity)
        if len(lines) == 1:
            lines.append(tip('No edited binding matches this key in this scope.') if edited else
                         tip('No exact binding in this scope. Prefix and wildcard shortcuts may still apply.'))
        return '\n'.join(lines)

    def execute(self, context):
        prefs, space = _active(context), context.space_data
        current, held = selected(space)
        event = self.event
        if event not in _EVENTS and event not in _MODS and event != 'clear':
            return {'CANCELLED'}
        clear_related(context)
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


def _listen_source(context):
    if (not context.window or not context.area or not context.region or
            context.region.type != 'WINDOW' or context.area.type != 'PREFERENCES' or
            context.preferences.active_section != 'KEYMAP'):
        return None
    prefs = _active(context)
    from . import hotkey_assign
    draft = hotkey_assign.current(context)
    if not prefs or not (prefs.hotkey_keyboard or draft):
        return None
    return (_source(context.window, context.area, prefs), context.space_data.as_pointer(),
            context.region.as_pointer(), _modifiers(prefs), prefs.hotkey_extra,
            id(draft) if draft else 0)


class WM_OT_axismeld_hotkey_listen(bpy.types.Operator):
    bl_idname = 'wm.axismeld_hotkey_listen'
    bl_label = 'Find by Pressing a Shortcut'
    bl_description = 'Look up one exact shortcut in the current filter without changing any bindings'
    bl_options = {'INTERNAL', 'BLOCKING'}

    owner: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return _listen_source(context) is not None and not context.window.modal_operators

    def invoke(self, context, event):
        self._origin = _listen_source(context)
        if not self._origin:
            return {'CANCELLED'}
        self.owner = str(context.space_data.as_pointer())
        self._key = None
        context.window_manager.modal_handler_add(self)
        context.area.tag_redraw()
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        kind = event.type
        if (kind == 'WINDOW_DEACTIVATE' or self._origin != _listen_source(context) or
                not (0 <= event.mouse_x < context.window.width and
                     0 <= event.mouse_y < context.window.height)):
            if context.area:
                context.area.tag_redraw()
            return {'CANCELLED', 'PASS_THROUGH'}
        if kind.startswith('TIMER'):
            return {'PASS_THROUGH'}
        if kind in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            return {'RUNNING_MODAL'}
        if not (event.oskey or event.hyper):
            if kind in {'LEFT_CTRL', 'RIGHT_CTRL', 'LEFT_SHIFT', 'RIGHT_SHIFT', 'LEFT_ALT', 'RIGHT_ALT'}:
                return {'RUNNING_MODAL'}
            if kind in _EVENTS and kind != 'ESC' and not kind.endswith('MOUSE'):
                if self._key is None and event.value == 'PRESS' and not event.is_repeat:
                    self._key = kind
                    self._held = (event.ctrl, event.shift, event.alt)
                    return {'RUNNING_MODAL'}
                if kind == self._key:
                    # Consume auto-repeat and release. A modifier can come up before the main key.
                    if event.value != 'RELEASE':
                        return {'RUNNING_MODAL'}
                    if self._origin[-1]:
                        from . import hotkey_assign
                        draft = hotkey_assign.current(context)
                        if not draft or id(draft) != self._origin[-1]:
                            return {'CANCELLED'}
                        draft.choose(context, kind, self._held)
                        context.area.tag_redraw()
                        return {'FINISHED'}
                    space = context.space_data
                    clear_related(context)
                    space.filter_type = 'KEY'
                    space.filter_text = _query(kind, self._held)
                    if any(kind in row for row in _EXTRA):
                        _active(context).hotkey_extra = True
                    context.area.tag_redraw()
                    return {'FINISHED'}
        context.area.tag_redraw()
        return {'CANCELLED'}

    def cancel(self, context):
        if context.area:
            context.area.tag_redraw()


def draw(context, layout, display_keymaps):
    prefs = _active(context)
    if prefs is None:
        return 'ALL'
    from . import hotkey_assign
    if hotkey_assign.draw(context, layout, display_keymaps):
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
    edited = prefs.hotkey_modified and not _route(context)
    for _km, item in _entries(display_keymaps, scope, modifiers, edited=edited):
        totals[item.type] += 1
        if item.active:
            active[item.type] += 1
    keyboard = layout.box()
    bar = keyboard.row(align=True)
    for name, pressed in zip(_MODS, modifiers):
        bar.operator('wm.axismeld_hotkey_lookup', text=name.title(), translate=False,
                     depress=bool(pressed)).event = name
    bar.separator()
    bar.prop(prefs, 'hotkey_extra', text='Numpad', toggle=True)
    bar.operator('wm.axismeld_hotkey_lookup', text='', icon='LOOP_BACK').event = 'clear'
    listening = any(op.bl_idname == 'WM_OT_axismeld_hotkey_listen' and
                    op.properties.owner == str(context.space_data.as_pointer())
                    for op in context.window.modal_operators)
    listen = bar.row(align=True)
    listen.operator_context = 'INVOKE_REGION_WIN'
    listen.operator('wm.axismeld_hotkey_listen', text='', icon='KEY_EMPTY1', depress=listening)
    info = keyboard.row(align=True)
    if listening:
        info.label(text='Press a shortcut (Esc or click to cancel)', icon='INFO')
    elif current:
        info.label(text=_query(current, modifiers)[1:] + '   ' + str(active[current]) + ' / ' +
                   str(totals[current]) + '  ' + iface('active / total'), translate=False, icon='KEYINGSET')
        from . import hotkey_inspector, hotkey_probe
        hotkey_inspector.button(context, keyboard if narrow else info)
        hotkey_probe.draw_result(context, keyboard)
    else:
        info.label(text='Highlighted keys have active exact bindings', icon='INFO')
    draw_keys(keyboard, narrow=narrow, extra=prefs.hotkey_extra, current=current, active=active)
    return scope if current else 'ALL'


_SHORT_LABELS = {
    'SPACE': 'Spc', 'WHEELUPMOUSE': 'Wh↑', 'WHEELDOWNMOUSE': 'Wh↓',
    'PAGE_UP': 'Pg↑', 'PAGE_DOWN': 'Pg↓', 'PAUSE': 'Pau',
}


def draw_keys(keyboard, *, narrow, extra, current, active, assigning=False):
    """Brackets mark the current key independently of the active binding count."""
    if assigning:
        from . import profiles

    operator = 'wm.axismeld_hotkey_candidate' if assigning else 'wm.axismeld_hotkey_lookup'
    for keys in (*_MAIN, *(_EXTRA if extra else ())):
        size = (len(keys) + 1) // 2 if narrow and len(keys) > 8 else len(keys)
        for start in range(0, len(keys), size):
            row = keyboard.row(align=True)
            row.scale_y = 1.1
            for event in keys[start:start + size]:
                label = _LABELS.get(event, event)
                if narrow:
                    label = _SHORT_LABELS.get(event, label)
                if event == current:
                    label = '[' + label + ']'
                if assigning and (event == 'ESC' or event.endswith('MOUSE') or event not in profiles.KEY_TYPES):
                    cell = row.row(align=True)
                    cell.enabled = False
                    cell.label(text=label, translate=False)
                    continue
                row.operator(operator, text=label, translate=False, depress=bool(active[event])).event = event


# Per Preferences editor, store two query strings or a live conflict identity.
# The native filter buffer is only 64 bytes. Never put a command ID or history into it.
_routes = {}


def _source(window, area, prefs):
    if not prefs:
        return None
    space = area.spaces.active
    return (window.as_pointer(), area.as_pointer(), prefs.as_pointer(),
            space.filter_type, space.filter_text, prefs.hotkey_scope, prefs.hotkey_keyboard,
            prefs.hotkey_modified)


def _route(context):
    key = context.space_data.as_pointer()
    source, path = _routes.get(key, (None, ()))
    if source is not None and source != _source(context.window, context.area, _active(context)):
        _routes.pop(key, None)
        return ()
    return path


def _exact_key(item):
    if (item.map_type not in {'KEYBOARD', 'MOUSE'} or item.type == 'NONE' or
            item.any or item.key_modifier != 'NONE'):
        return ''
    mods = (*_MODS, 'oskey', 'hyper')
    if any(getattr(item, mod) not in {0, 1} for mod in mods):
        return ''
    return '+'.join([*(mod.title() for mod in mods if getattr(item, mod)), item.type])


def related_match(path, km, item):
    if path[0] is None:
        if len(path) == 3:
            from .hotkey_diagnostics import matches
            return matches(path[2], km, item)
        from .keymap import conflict_row
        return conflict_row(km, item) in path[1]
    if len(path) == 2:
        return _exact_key(item) == path[1]
    command = binding_command(km, item)
    return command is not None and command.id == path[0]


def _navigate(window, area, prefs, path):
    from . import hotkey_assign
    hotkey_assign.discard(area.spaces.active)
    key = area.spaces.active.as_pointer()
    _routes.pop(key, None)
    if path:
        if len(_routes) >= 8:
            _routes.pop(next(iter(_routes)))
        _routes[key] = (_source(window, area, prefs), path)
    area.tag_redraw()


def has_binding(context, command):
    """Only offer real editable rows, including disabled user bindings."""
    from .commands import COMMANDS
    if not command or command not in COMMANDS or not _active(context):
        return False
    user = context.window_manager.keyconfigs.user
    path = (command,)
    maps = (base.active() for base in user.keymaps) if user else ()
    return any(related_match(path, km, item) for km in maps if not km.is_modal for item in km.keymap_items)


def can_open_bindings(context, command):
    from . import hotkey_new
    return bool(command and _active(context) and
                (has_binding(context, command) or hotkey_new.maps(context, command)))


def open_bindings(context, command):
    """Navigate without changing the user's filter or writing any binding."""
    if not can_open_bindings(context, command) or not bpy.ops.screen.userpref_show.poll():
        return {'CANCELLED'}
    origin = context.window
    wm = context.window_manager
    separate = context.preferences.view.preferences_display_type == 'WINDOW'
    result = bpy.ops.screen.userpref_show('EXEC_DEFAULT', False, section='KEYMAP')
    if 'FINISHED' not in result:
        return result
    # WM_window_open reuses the first single-area temporary Preferences window.
    # Maximized editors instead replace the originating window's screen.
    for window in (wm.windows if separate else (origin,)):
        screen = window.screen
        if not screen or (separate and not screen.is_temporary):
            continue
        areas = [area for area in screen.areas if area.type == 'PREFERENCES']
        if len(areas) == 1 and (not separate or len(screen.areas) == 1):
            _navigate(window, areas[0], _active(context), (command,))
            break
    return result


class WM_OT_axismeld_hotkey_related(bpy.types.Operator):
    bl_idname = 'wm.axismeld_hotkey_related'
    bl_label = 'Related Bindings'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    chord: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    conflict: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return WM_OT_axismeld_hotkey_lookup.poll(context)

    @classmethod
    def description(cls, context, properties):
        if properties.conflict:
            return tip('Show only bindings involved in this potential conflict. No shortcuts are changed.')
        if properties.chord:
            return tip('Show this exact key in all keymaps. Different contexts may not conflict.')
        if properties.command:
            return tip('Show all bindings for this command, including disabled entries. Edit each row separately.')
        return tip('Return to the previous binding list without undoing edits')

    def execute(self, context):
        from .commands import COMMANDS

        path = _route(context)
        if self.conflict:
            if path or self.chord or self.command or context.space_data.filter_text.strip():
                return {'CANCELLED'}
            path = (None, self.conflict)
        elif path and path[0] is None:
            if self.chord or self.command:
                return {'CANCELLED'}
            path = ()
        elif not path and not context.space_data.filter_text.strip() and not _active(context).hotkey_modified:
            return {'CANCELLED'}
        elif self.chord:
            if len(path) != 1 or self.command != path[0]:
                return {'CANCELLED'}
            path = (*path, self.chord)
        elif self.command:
            if path or self.command not in COMMANDS:
                return {'CANCELLED'}
            path = (self.command,)
        else:
            path = path[:-1]
        _navigate(context.window, context.area, _active(context), path)
        return {'FINISHED'}


def clear_related(context):
    from . import hotkey_assign, hotkey_probe
    hotkey_probe.reset()
    hotkey_assign.discard(context.space_data)
    _routes.pop(context.space_data.as_pointer(), None)


def draw_related_header(context, layout):
    path = _route(context)
    if path:
        row = layout.row(align=True)
        row.operator('wm.axismeld_hotkey_related', text='Back', icon='BACK')
        if path[0] is None:
            if isinstance(path[1], tuple):
                from .custom_axis import text
                row.label(text=text(context, 'Diagnose Key · Native row', '按键诊断 · 原生行'), translate=False)
                return None, (), path[1]
            from .keymap import live_conflicts
            locations = {}
            reports = live_conflicts(context.window_manager.keyconfigs, locations=locations)
            report = next((entry for entry in reports if repr(entry) == path[1]), None)
            if report:
                row.label(text=iface('Potential conflict') + '  ·  ' + report[0], translate=False)
                layout.label(text='Changes apply to one row at a time', icon='INFO')
            else:
                row.label(text='This conflict is no longer reported', icon='INFO')
            return None, locations.get(report, ())
        if len(path) == 1:
            from .commands import COMMANDS
            command = COMMANDS.get(path[0])
            title = binding_title(command) if command else path[0]
            row.label(text=iface('Same command') + '  ·  ' + title, translate=False)
            layout.label(text='Changes apply to one row at a time', icon='INFO')
        else:
            row.label(text=iface('Same key') + '  ·  ' + path[1], translate=False)
            layout.label(text='All keymaps. Different contexts may not conflict.', icon='INFO')
    return path


def draw_related_item(row, path, km, item):
    if not path:
        command = binding_command(km, item)
        if command:
            row.operator('wm.axismeld_hotkey_related', text='', icon='LINKED').command = command.id
        return
    phase = bpy.types.KeyMapItem.bl_rna.properties['value'].enum_items.get(item.value)
    row.label(text=iface(phase.name, 'WindowManager') if phase else item.value, translate=False)
    if len(path) == 1:
        from . import hotkey_assign
        hotkey_assign.button(row, path, km, item)
    if len(path) == 1 and (chord := _exact_key(item)):
        op = row.operator('wm.axismeld_hotkey_related', text='', icon='VIEWZOOM')
        op.command = path[0]
        op.chord = chord


classes = (WM_OT_axismeld_hotkey_lookup, WM_OT_axismeld_hotkey_related, WM_OT_axismeld_hotkey_listen)
