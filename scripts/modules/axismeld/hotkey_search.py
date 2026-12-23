# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Additional name-search results for Maya commands with no binding rows."""

from functools import cache, lru_cache

from . import hotkey_keyboard as keys, hotkey_new
from .commands import COMMANDS
from .translations import ZH_HANS, iface


_MAX_ROWS = 6
_MAX_LOOKUPS = 16


@cache
def _candidates():
    return tuple(key for key in COMMANDS if hotkey_new.targets(key))


def _rank(command, query):
    if query == command.id.casefold():
        return 0
    names = [command.label, keys.binding_title(command), ZH_HANS.get(command.label, '')]
    names.extend(keys._maya_aliases().get(command.id, ()))
    for caption, context, zh in keys._menu_captions().get(command.id, ()):
        names.extend((caption, zh, ZH_HANS.get(caption, ''), iface(caption, context)))
    folded = tuple(name.casefold() for name in names if name)
    if query in folded:
        return 1
    if command.id.casefold().startswith(query) or any(name.startswith(query) for name in folded):
        return 2
    return 3


@lru_cache(maxsize=16)
def _matches(query, language, translate, personal_names):
    # The extra cache keys invalidate translated and user-named search results.
    matches = (COMMANDS[key] for key in _candidates() if keys.command_matches(COMMANDS[key], query))
    return tuple(cmd.id for cmd in sorted(matches, key=lambda cmd: (_rank(cmd, query), cmd.id)))


def draw(context, layout, query, bound):
    """Draw links only. No keymap item is created by searching or navigating."""
    query = query.strip().casefold()
    user = context.window_manager.keyconfigs.user
    if not query or not user or not keys._active(context):
        return False
    view = context.preferences.view
    personal = tuple(keys.binding_title(COMMANDS[key]) for key in _candidates()
                     if key.startswith('hotbox.personal_'))
    matches = _matches(query, view.language, view.use_translate_interface, personal)
    if not matches:
        return False

    candidates = [key for key in matches if key not in bound]
    visible = []
    more = len(candidates) > _MAX_LOOKUPS
    for key in candidates[:_MAX_LOOKUPS]:
        if not hotkey_new.maps(context, key):
            continue
        if len(visible) == _MAX_ROWS:
            more = True
            break
        visible.append(key)
    if not visible:
        return False

    col = layout.column(align=True)
    col.label(text=iface('Commands without bindings'), icon='KEYINGSET', translate=False)
    for key in visible:
        row = col.split(factor=0.52, align=True)
        row.operator('wm.axismeld_hotkey_related', text=keys.binding_title(COMMANDS[key]),
                     icon='LINKED', translate=False).command = key
        row.label(text=key, translate=False)
    if more:
        col.label(text=iface('Narrow the search by name or command ID'), icon='INFO', translate=False)
    return True
