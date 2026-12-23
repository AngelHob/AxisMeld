# SPDX-FileCopyrightText: 2010-2023 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

__all__ = (
    "draw_entry",
    "draw_km",
    "draw_kmi",
    "draw_filtered",
    "draw_hierarchy",
    "draw_keymaps",
)


import bpy
from bpy.app.translations import (
    contexts as i18n_contexts,
    pgettext_iface as iface_,
    pgettext_rpt as rpt_,
)


def _is_operator_available(idname):
    module, _, operator = idname.partition(".")

    # Check if the module and operator exist.
    return (
        module and
        operator and
        getattr(getattr(bpy.ops, module, None), operator, None) is not None
    )


def _keymap_item_name(kmi):
    # In Maya layouts the two native pie shortcuts are behind time navigation.
    # Keep their editable keymap rows discoverable by the same names as the View menu.
    if kmi.idname == "wm.call_menu_pie":
        from axismeld.commands import PRESET_NAME
        if getattr(bpy.context.window_manager.keyconfigs.active, "name", "") == PRESET_NAME:
            from axismeld.viewport_time import PIES
            menu = getattr(kmi.properties, "name", "")
            for name, label, _icon in PIES.values():
                if name == menu:
                    return label
    # Shared AxisMeld operators carry the actual action in their properties.
    if kmi.idname in {"wm.axismeld_command", "wm.axismeld_menu_set", "ui.axismeld_swap_attribute_channel",
                      "pose.axismeld_select_all_bones", "pose.axismeld_bone_command", "view3d.axismeld_panel_display"}:
        from axismeld.commands import COMMANDS
        from axismeld.keymap import command_operator

        try:
            command = COMMANDS.get(kmi.properties.command)
        except (AttributeError, ReferenceError):
            command = None
        keymap = {'pose.axismeld_select_all_bones': 'Armature', 'pose.axismeld_bone_command': 'Pose'}.get(kmi.idname)
        if command is not None and command_operator(command.id, keymap) == kmi.idname:
            if command.id.startswith("hotbox.personal_"):
                from axismeld.hotkey_keyboard import binding_title
                return binding_title(command)
            return command.label
    return kmi.name


def _indented_layout(layout, level):
    indentpx = 16
    if level == 0:
        level = 0.0001   # Tweak so that a percentage of 0 won't split by half
    indent = level * indentpx / bpy.context.region.width

    split = layout.split(factor=indent)
    col = split.column()
    col = split.column()
    return col


def draw_entry(display_keymaps, entry, col, level=0):
    idname, spaceid, regionid, children = entry

    for km, kc in display_keymaps:
        if km.name == idname and km.space_type == spaceid and km.region_type == regionid:
            draw_km(display_keymaps, kc, km, children, col, level)

    '''
    km = kc.keymaps.find(idname, space_type=spaceid, region_type=regionid)
    if not km:
        kc = defkc
        km = kc.keymaps.find(idname, space_type=spaceid, region_type=regionid)

    if km:
        draw_km(kc, km, children, col, level)
    '''


def draw_km(display_keymaps, kc, km, children, layout, level):
    km = km.active()

    layout.context_pointer_set("keymap", km)

    subcol = _indented_layout(layout, level)
    row = subcol.row(align=True)
    row.prop(km, "show_expanded_children", text="", emboss=False)
    row.label(text=km.name, text_ctxt=i18n_contexts.id_windowmanager)

    if km.is_user_modified or km.is_modal:
        subrow = row.row()
        subrow.alignment = 'RIGHT'

        if km.is_user_modified:
            subrow.operator("preferences.keymap_restore", text="Restore")
            # Add margin to space the button from the scroll-bar.
            subrow.separator()
        if km.is_modal:
            subrow.label(text="", icon='LINKED')
        del subrow

    if km.show_expanded_children:
        col = layout.column()
        if children:
            # Put the Parent key map's entries in a 'global' sub-category
            # equal in hierarchy to the other children categories
            subcol = _indented_layout(col, level + 1)
            subrow = subcol.row(align=True)
            subrow.prop(km, "show_expanded_items", text="", emboss=False)
            subrow.label(
                text=iface_("{:s} (Global)").format(iface_(km.name, i18n_contexts.id_windowmanager)),
                translate=False,
            )
        else:
            km.show_expanded_items = True

        # Key Map items
        if km.show_expanded_items:
            kmi_level = level + 2 if children else level + 1
            for kmi in km.keymap_items:
                draw_kmi(display_keymaps, kc, km, kmi, col, kmi_level)

            # "Add New" at end of keymap item list
            subcol = _indented_layout(col, kmi_level)
            subcol = subcol.split(factor=0.2).column()
            subcol.operator(
                "preferences.keyitem_add",
                text="Add New",
                text_ctxt=i18n_contexts.id_windowmanager,
                icon='ADD',
            )
            col.separator()

        # Child key maps
        if children:
            for entry in children:
                draw_entry(display_keymaps, entry, col, level + 1)

        col.separator()


def draw_kmi(display_keymaps, kc, km, kmi, layout, level, *, related=None):
    map_type = kmi.map_type
    is_op_available = _is_operator_available(kmi.idname)

    col = _indented_layout(layout, level)

    if kmi.show_expanded:
        col = col.column(align=True)
        box = col.box()
    else:
        box = col.column()

    split = box.split()

    # header bar
    row = split.row(align=True)
    row.prop(kmi, "show_expanded", text="", emboss=False)
    row.prop(kmi, "active", text="", emboss=False)

    if km.is_modal:
        row.separator()
        row.alert = not kmi.propvalue
        row.prop(kmi, "propvalue", text="")
    else:
        if is_op_available:
            row.label(text=_keymap_item_name(kmi))
        # The default item when adding a new item is "none"
        # so consider this unassigned along with an empty string.
        elif kmi.idname in {"none", ""}:
            row.alert = True
            row.label(text="(Unassigned)")
        else:
            row.alert = True
            row.label(text=rpt_("{:s} (unavailable)").format(kmi.idname), icon='STATUS_WARNING', translate=False)

    if related is not None:
        from axismeld.hotkey_keyboard import draw_related_item
        draw_related_item(row, related, km, kmi)

    row = split.row()
    row.prop(kmi, "map_type", text="")
    if map_type == 'KEYBOARD':
        row.prop(kmi, "type", text="", full_event=True)
    elif map_type == 'MOUSE':
        row.prop(kmi, "type", text="", full_event=True)
    elif map_type == 'NDOF':
        row.prop(kmi, "type", text="", full_event=True)
    elif map_type == 'TWEAK':
        subrow = row.row()
        subrow.prop(kmi, "type", text="")
        subrow.prop(kmi, "value", text="")
    elif map_type == 'TIMER':
        row.prop(kmi, "type", text="")
    else:
        row.label()

    if (not kmi.is_user_defined) and kmi.is_user_modified:
        row.operator("preferences.keyitem_restore", text="", icon='BACK').item_id = kmi.id
    else:
        row.operator(
            "preferences.keyitem_remove",
            text="",
            # Abusing the tracking icon, but it works pretty well here.
            icon=('TRACKING_CLEAR_BACKWARDS' if kmi.is_user_defined else 'X')
        ).item_id = kmi.id

    # Add margin to space the buttons from the scroll-bar.
    row.separator(factor=0.25 if kmi.show_expanded else 1.0)

    # Expanded, additional event settings
    if kmi.show_expanded:
        from _bpy import _wm_capabilities
        capabilities = _wm_capabilities()

        box = col.box()

        split = box.split(factor=box.property_split_factor)
        sub = split.row()

        if km.is_modal:
            sub.alert = not kmi.propvalue
            sub.prop(kmi, "propvalue", text="")
        else:
            subrow = sub.row()
            subrow.alert = not is_op_available
            subrow.prop(kmi, "idname", text="", placeholder="Operator")

        if map_type not in {'TEXTINPUT', 'TIMER'}:
            from sys import platform

            sub = split.column()
            subrow = sub.row(align=True)

            if map_type == 'KEYBOARD':
                subrow.prop(kmi, "type", text="", event=True)
                subrow.prop(kmi, "value", text="")
                subrow_repeat = subrow.row(align=True)
                subrow_repeat.active = kmi.value in {'ANY', 'PRESS'}
                subrow_repeat.prop(kmi, "repeat", text="Repeat")
            elif map_type in {'MOUSE', 'NDOF'}:
                subrow.prop(kmi, "type", text="")
                subrow.prop(kmi, "value", text="")

            if map_type in {'KEYBOARD', 'MOUSE'} and kmi.value == 'CLICK_DRAG':
                subrow = sub.row()
                subrow.prop(kmi, "direction")

            subrow = sub.row()
            subrow.scale_x = 0.75
            subrow.prop(kmi, "any", toggle=True)

            # Match text in `WM_key_event_string`.
            match platform:
                case "darwin":
                    oskey_label = "Cmd"
                case "win32":
                    oskey_label = "Win"
                case _:
                    oskey_label = "OS"

            # Use `*_ui` properties as integers aren't practical.
            subrow.prop(kmi, "shift_ui", toggle=True)
            subrow.prop(kmi, "ctrl_ui", toggle=True)
            subrow.prop(kmi, "alt_ui", toggle=True)
            subrow.prop(kmi, "oskey_ui", text=oskey_label, toggle=True)

            # On systems that don't support Hyper, only show if it's enabled.
            # Otherwise the user may have a key binding that doesn't work and can't be changed.
            if capabilities['KEYBOARD_HYPER_KEY'] or kmi.hyper == 1:
                subrow.prop(kmi, "hyper_ui", text="Hyper", toggle=True)

            subrow.prop(kmi, "key_modifier", text="", event=True)

        # Operator properties
        box.template_keymap_item_properties(kmi)

        # Modal key maps attached to this operator
        if not km.is_modal:
            kmm = kc.keymaps.find_modal(kmi.idname)
            if kmm:
                draw_km(display_keymaps, kc, kmm, None, layout, level + 1)
                layout.context_pointer_set("keymap", km)


_EVENT_TYPES = set()
_EVENT_TYPE_MAP = {}
_EVENT_TYPE_MAP_EXTRA = {}
_EVENT_TYPE_MAP_I18N = {}

_MODIFIER_ALIASES = {}
_VALUE_ALIASES = {}

_search_tables_language_init = None


def _init_search_tables():
    # Build all search lookup tables once from bl_rna enums + translations.
    global _search_tables_language_init

    current_language = bpy.context.preferences.view.language
    if _search_tables_language_init == current_language:
        return

    _search_tables_language_init = current_language

    _EVENT_TYPES.clear()
    _EVENT_TYPE_MAP.clear()
    _EVENT_TYPE_MAP_EXTRA.clear()
    _EVENT_TYPE_MAP_I18N.clear()
    _MODIFIER_ALIASES.clear()
    _VALUE_ALIASES.clear()

    from sys import platform

    # Event type tables.
    enum = bpy.types.Event.bl_rna.properties["type"].enum_items
    _EVENT_TYPES.update(enum.keys())
    _EVENT_TYPE_MAP.update({
        item.name.replace(" ", "_").upper(): key
        for key, item in enum.items()
    })

    # Translated event type names (only entries that differ from English).
    # Match context used by WM_key_event_string.
    for key, item in enum.items():
        translated = iface_(item.name, i18n_contexts.ui_events_keymaps)
        if translated != item.name:
            _EVENT_TYPE_MAP_I18N[translated.replace(" ", "_").upper()] = key

    del enum

    _EVENT_TYPE_MAP_EXTRA.update({
        "`": 'ACCENT_GRAVE',
        "*": 'NUMPAD_ASTERIX',
        "/": 'NUMPAD_SLASH',
        '+': 'NUMPAD_PLUS',
        "-": 'NUMPAD_MINUS',
        ".": 'NUMPAD_PERIOD',
        "'": 'QUOTE',
        "RMB": 'RIGHTMOUSE',
        "LMB": 'LEFTMOUSE',
        "MMB": 'MIDDLEMOUSE',
    })
    _EVENT_TYPE_MAP_EXTRA.update({
        "{:d}".format(i): "NUMPAD_{:d}".format(i) for i in range(10)
    })

    #  Modifier {alias: kmi_attribute}
    _MODIFIER_ALIASES.update({
        "ctrl": "ctrl",
        "alt": "alt",
        "shift": "shift",
        "oskey": "oskey",
        "hyper": "hyper",
        "any": "any",

        # macOS specific modifiers names
        "control": "ctrl",
        "option": "alt",
        "cmd": "oskey",
        "command": "oskey",
    })

    match platform:
        case "darwin":
            pass  # "cmd" already mapped above
        case "win32":
            _MODIFIER_ALIASES["win"] = "oskey"
        case _:
            _MODIFIER_ALIASES["os"] = "oskey"

    # Translated modifier labels (e.g. "Maj" -> "shift" in French).
    # Match contexts used by WM_key_event_string.
    for english_label, attr, ctx in (
        ("Shift", "shift", i18n_contexts.id_windowmanager),
        ("Ctrl", "ctrl", None),
        ("Alt", "alt", None),
        ("Cmd", "oskey", None),
        ("Win", "oskey", None),
        ("OS", "oskey", None),
        ("Hyper", "hyper", None),
        ("Any", "any", None),
    ):
        translated = iface_(english_label, ctx).lower()
        if translated not in _MODIFIER_ALIASES:
            _MODIFIER_ALIASES[translated] = attr

    # Event value {alias: enum_identifier}
    _VALUE_ALIASES.update({
        "dbl": "DOUBLE_CLICK",
        "double": "DOUBLE_CLICK",
        "doubleclick": "DOUBLE_CLICK",
        "double_click": "DOUBLE_CLICK",
        "press": "PRESS",
        "release": "RELEASE",
        "click": "CLICK",
        "drag": "CLICK_DRAG",
        "clickdrag": "CLICK_DRAG",
        "click_drag": "CLICK_DRAG",
    })

    # Translated event value names from bl_rna.
    value_prop = bpy.types.Event.bl_rna.properties["value"]
    value_enum = value_prop.enum_items
    for key, item in value_enum.items():
        english_norm = item.name.replace(" ", "").replace("-", "").lower()
        if english_norm not in _VALUE_ALIASES:
            _VALUE_ALIASES[english_norm] = key
        translated = iface_(item.name, value_prop.translation_context)
        if translated != item.name:
            translated_norm = translated.replace(" ", "").replace("-", "").lower()
            if translated_norm not in _VALUE_ALIASES:
                _VALUE_ALIASES[translated_norm] = key
    del value_prop, value_enum


def _axismeld_chord(text):
    # Accept the same spelling as the AxisMeld keymap conflict messages.
    # Consume only modifier prefixes, so Ctrl++ still has a literal plus key.
    modifiers = ("ctrl", "shift", "alt", "oskey", "hyper")
    held = set()
    while "+" in text:
        head, _, tail = text.partition("+")
        modifier = _MODIFIER_ALIASES.get(head.strip())
        if modifier not in modifiers:
            break
        if modifier in held:
            return None
        held.add(modifier)
        text = tail.strip()
    if not held or not text:
        return None

    key = "_".join(text.upper().split())
    event = key if key in _EVENT_TYPES else (
        _EVENT_TYPE_MAP.get(key) or _EVENT_TYPE_MAP_I18N.get(key) or _EVENT_TYPE_MAP_EXTRA.get(key)
    )
    if not event or event == 'NONE':
        return None

    # Compare the primary event only. Tri-state wildcard modifiers are not exact matches.
    tests = {attr: {int(attr in held)} for attr in modifiers}
    tests.update(type={event}, key_modifier={'NONE'}, any={False})
    return tests


def draw_filtered(display_keymaps, filter_type, filter_text, layout, *, axismeld=False, visual=None,
                  related=None, edited=False, new_rows=False, bound=None):
    if edited:
        from axismeld.hotkey_keyboard import edited_item

    if related:
        from axismeld.hotkey_keyboard import related_match
        visual = None

        def filter_func(kmi):
            return related_match(related, km, kmi)
    elif edited and not filter_text and visual is None:
        def filter_func(kmi):
            return True
    elif visual is not None:
        from axismeld.hotkey_keyboard import item_matches, map_visible
        scope, event, modifiers = visual

        def filter_func(kmi):
            return kmi.type == event and item_matches(kmi, scope, modifiers)
    elif filter_type == 'NAME':
        if axismeld:
            from axismeld.hotkey_keyboard import matches_command

        def filter_func(kmi):
            if filter_text in kmi.idname.lower() or filter_text in kmi.name.lower():
                return True
            name = _keymap_item_name(kmi)
            return (filter_text in name.lower() or filter_text in iface_(name).lower() or
                    (axismeld and matches_command(km, kmi, filter_text)))
    else:
        _init_search_tables()

        # KeyMapItem like dict, use for comparing against
        # attr: {states, ...}
        chord = _axismeld_chord(filter_text) if axismeld and "+" in filter_text else None
        kmi_test_dict = chord or {}
        filter_text_split = [] if chord else filter_text.split()
        # Special handling of 'type' using a list if sets,
        # keymap items must match against all.
        kmi_test_type = []

        # altname: attr
        remaining = []
        for token in filter_text_split:
            attr = _MODIFIER_ALIASES.get(token)
            if attr is not None:
                kmi_test_dict[attr] = {True}
            else:
                remaining.append(token)
        filter_text_split = remaining

        # Recognize event value prefixes (e.g. "dbl-a", "press a").
        normalized_tokens = []
        for token in filter_text_split:
            prefix, sep, rest = token.partition("-")

            if sep:
                # "dbl-a", "drag-left" -> check prefix as event value.
                val = _VALUE_ALIASES.get(prefix)
                if val is not None:
                    kmi_test_dict.setdefault("value", set()).add(val)
                    if rest:
                        normalized_tokens.append(rest)
                    continue

            # Try the whole token as an event value (e.g. "press", "release").
            val = _VALUE_ALIASES.get(token)
            if val is not None:
                kmi_test_dict.setdefault("value", set()).add(val)
                continue

            # Not a value -> keep as an event type token.
            normalized_tokens.append(token)

        filter_text_split = normalized_tokens

        # what's left should be the event type
        def kmi_type_set_from_string(kmi_type):
            kmi_type = kmi_type.upper()
            kmi_type_set = set()

            if kmi_type in _EVENT_TYPES:
                kmi_type_set.add(kmi_type)

            if not kmi_type_set or len(kmi_type) > 1:
                # replacement table
                for event_type_map in (_EVENT_TYPE_MAP, _EVENT_TYPE_MAP_I18N, _EVENT_TYPE_MAP_EXTRA):
                    kmi_type_test = event_type_map.get(kmi_type)
                    if kmi_type_test is not None:
                        kmi_type_set.add(kmi_type_test)
                    else:
                        # print("Unknown Type:", kmi_type)

                        # Partial match
                        for k, v in event_type_map.items():
                            if (kmi_type in k) or (kmi_type in v):
                                kmi_type_set.add(v)
            return kmi_type_set

        for kmi_type in filter_text_split:
            kmi_type_set = kmi_type_set_from_string(kmi_type)

            if not kmi_type_set:
                return False

            kmi_test_type.append(kmi_type_set)
        # tiny optimization, sort sets so the smallest is first
        # improve chances of failing early
        kmi_test_type.sort(key=lambda kmi_type_set: len(kmi_type_set))

        # main filter func, runs many times
        def filter_func(kmi):
            for kk, ki in kmi_test_dict.items():
                val = getattr(kmi, kk)
                if val not in ki:
                    return False

            # special handling of 'type'
            for ki in kmi_test_type:
                val = kmi.type
                if val == 'NONE' or val not in ki:
                    # exception for 'type'
                    # also inspect 'key_modifier' as a fallback
                    val = kmi.key_modifier
                    if not (val == 'NONE' or val not in ki):
                        continue
                    return False

            return True

    found = False
    for km, kc in display_keymaps:
        km = km.active()
        if visual is not None and not map_visible(km, scope):
            continue
        layout.context_pointer_set("keymap", km)

        filtered_items = [kmi for kmi in km.keymap_items
                          if (not edited or edited_item(kmi)) and filter_func(kmi)]

        if filtered_items:
            found = True
            col = layout.column()

            row = col.row(align=True)
            row.label(
                text=km.name,
                icon='DOT',
                text_ctxt=i18n_contexts.id_windowmanager,
            )
            if km.is_user_modified:
                subrow = row.row()
                subrow.alignment = 'RIGHT'
                subrow.operator("preferences.keymap_restore",
                                text="Restore Entire Keymap" if related or edited else "Restore")
                # Add margin to space the button from the scroll-bar.
                subrow.separator()

            if bound is not None and not km.is_modal:
                from axismeld.hotkey_keyboard import binding_command
                bound.update(cmd.id for kmi in filtered_items if (cmd := binding_command(km, kmi)))
            for kmi in filtered_items:
                draw_kmi(display_keymaps, kc, km, kmi, col, 1, related=related)
    if related and not found and not new_rows:
        layout.label(text="No matching bindings remain", icon='INFO')
    elif edited and not found:
        layout.label(text="No edited bindings match this filter", icon='INFO')
    return True


def draw_hierarchy(display_keymaps, layout):
    from bl_keymap_utils import keymap_hierarchy
    for entry in keymap_hierarchy.generate():
        draw_entry(display_keymaps, entry, layout)


def draw_keymaps(context, layout):
    from bl_keymap_utils.io import keyconfig_merge
    from axismeld.commands import PRESET_NAME

    wm = context.window_manager
    kc_user = wm.keyconfigs.user
    kc_active = wm.keyconfigs.active
    spref = context.space_data

    # row.prop_search(wm.keyconfigs, "active", wm, "keyconfigs", text="Key Config")
    text = bpy.path.display_name(kc_active.name, has_ext=False)
    if not text:
        text = "Blender (default)"

    split = layout.split(factor=0.6)

    row = split.row()

    rowsub = row.row(align=True)

    rowsub.menu("USERPREF_MT_keyconfigs", text=text)
    rowsub.operator("wm.keyconfig_preset_add", text="", icon='ADD')
    rowsub.operator("wm.keyconfig_preset_remove", text="", icon='REMOVE')

    rowsub = split.row(align=True)
    rowsub.operator("preferences.keyconfig_import", text="Import...", icon='IMPORT')
    rowsub.operator("preferences.keyconfig_export", text="Export...", icon='EXPORT')

    row = layout.row()
    col = layout.column()

    # layout.context_pointer_set("keyconfig", wm.keyconfigs.active)
    # row.operator("preferences.keyconfig_remove", text="", icon='X')
    rowsub = row.split(factor=row.property_split_factor, align=True)
    # postpone drawing into rowsub, so we can set alert!

    layout.separator()
    display_keymaps = keyconfig_merge(kc_user, kc_user)
    axismeld = kc_active.name == PRESET_NAME
    visual = None
    related = None
    if axismeld:
        from axismeld import hotkey_keyboard
        scope = hotkey_keyboard.draw(context, col, display_keymaps)
        related = hotkey_keyboard.draw_related_header(context, layout)
        current, held = hotkey_keyboard.selected(spref)
        if current:
            visual = (scope, current, held)
    else:
        from axismeld.hotkey_keyboard import clear_related
        clear_related(context)
    filter_type = spref.filter_type
    filter_text = spref.filter_text.strip()
    maya_prefs = kc_active.preferences if axismeld else None
    edited = bool(maya_prefs and maya_prefs.hotkey_modified and not related)
    if filter_text or related or edited:
        filter_text = filter_text.lower()
        new_rows = False
        if axismeld and related and len(related) == 1:
            from axismeld import hotkey_assign
            new_rows = hotkey_assign.draw_missing(context, layout, related[0])
        extra = axismeld and not (related or visual or edited) and filter_type == 'NAME' and filter_text
        bound = set() if extra else None
        ok = draw_filtered(display_keymaps, filter_type, filter_text, layout, axismeld=axismeld,
                           visual=visual, related=related, edited=edited, new_rows=new_rows, bound=bound)
        if extra:
            from axismeld import hotkey_search
            ok = hotkey_search.draw(context, layout, filter_text, bound) or ok
    else:
        draw_hierarchy(display_keymaps, layout)
        ok = True

    # go back and fill in rowsub
    rowsubsub = rowsub.row(align=True)
    rowsubsub.prop(spref, "filter_type", expand=True)
    rowsubsub = rowsub.row(align=True)
    if not ok:
        rowsubsub.alert = True
    search_placeholder = ""
    if spref.filter_type == 'NAME':
        search_placeholder = iface_("Search by Name")
        if axismeld:
            search_placeholder += " (MoveTool / transform.move)"
    elif spref.filter_type == 'KEY':
        search_placeholder = iface_("Search by Key-Binding")
        if axismeld:
            search_placeholder += " (Ctrl+D)"
    rowsubsub.prop(spref, "filter_text", text="", icon='VIEWZOOM', placeholder=search_placeholder)

    if maya_prefs and not related:
        rowsub.prop(maya_prefs, "hotkey_modified", toggle=True)

    if not filter_text and not related and not edited:
        # When the keyconfig defines its own preferences.
        kc_prefs = kc_active.preferences
        if kc_prefs is not None:
            box = col.box()
            row = box.row(align=True)

            pref = context.preferences
            keymappref = pref.keymap
            show_ui_keyconfig = keymappref.show_ui_keyconfig
            row.prop(
                keymappref,
                "show_ui_keyconfig",
                text="",
                icon='DISCLOSURE_TRI_DOWN' if show_ui_keyconfig else 'DISCLOSURE_TRI_RIGHT',
                emboss=False,
            )
            row.label(text="Preferences")

            if show_ui_keyconfig:
                # Defined by user preset, may contain mistakes out of our control.
                try:
                    kc_prefs.draw(box)
                except Exception:
                    import traceback
                    traceback.print_exc()
            del box
        del kc_prefs
