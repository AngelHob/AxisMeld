# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Dynamic EnumProperty choices owned by the invoking operator, not the scene."""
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
