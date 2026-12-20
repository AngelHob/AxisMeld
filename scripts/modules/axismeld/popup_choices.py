# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Dynamic EnumProperty choices for dialogs and search buttons, never stored in the scene."""
from uuid import uuid4
from weakref import WeakValueDictionary


class _Choices(dict):
    """Keep every item string alive until Blender releases the popup."""


_requests = WeakValueDictionary()


def bind(operator, **choices):
    # bpy_props passes OperatorProperties, which cannot see Python attributes of
    # the operator. Only pass a short token through RNA, never object pointers.
    values = _Choices((name, tuple(items)) for name, items in choices.items())
    operator._popup_choices = values
    operator.choice_request = uuid4().hex
    _requests[operator.choice_request] = values


def items(name):
    def resolve(properties, _context):
        choices = _requests.get(properties.choice_request)
        return choices.get(name, ()) if choices else ()
    return resolve


# WM_enum_search_invoke creates a new operator from the button's RNA properties.
# Keep only strings and plain snapshots, never the invoking operator or scene IDs.
_searches = {}


def clear_searches(_unused=None):
    _searches.clear()


def _scope(context):
    return (context.workspace.session_uid, context.screen.session_uid,
            context.scene.session_uid, context.view_layer.as_pointer())


def search(operator, context, state, **choices):
    """Let the native search UI own the popup. Replace cancelled requests per window."""
    field, = choices
    bind(operator, **choices)
    window = context.window.as_pointer()
    _searches.pop(window, None)
    if len(_searches) >= 8:
        del _searches[next(iter(_searches))]
    _searches[window] = (operator.choice_request, operator.bl_idname, _scope(context),
                         field, operator._popup_choices, state)
    try:
        context.window_manager.invoke_search_popup(operator)
    except Exception:
        _searches.pop(window, None)
        raise
    return {'INTERFACE'}


def take_search(operator, context):
    """Resolve the selection once, while its dynamic enum strings are still alive."""
    if not context.window:
        return None
    window = context.window.as_pointer()
    request = _searches.get(window)
    if not request or request[:2] != (operator.choice_request, operator.bl_idname):
        return None
    _, _, scope, field, choices, state = _searches.pop(window)
    if scope != _scope(context) or not operator.properties.is_property_set(field):
        return None
    selected = getattr(operator, field)
    if not any(row[0] == selected for row in choices[field]):
        return None
    return state, selected
