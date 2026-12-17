# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared record operations for selection sets and local view bookmarks."""
import re
import uuid


_token = re.compile('[0-9a-f]{32}').fullmatch


class SetError(ValueError):
    """Selection set validation failed."""


def route(mode):
    """Choose a selection provider without changing Blender mode."""
    return {'OBJECT': 'OBJECT', 'EDIT_MESH': 'COMPONENT', 'POSE': 'POSE'}.get(mode)


def member_key(obj, domain):
    """Ephemeral UI address. Never persist this in a project or use a label as identity."""
    return f'{obj.session_uid}/{domain}'


def combine(previous, selected, action):
    """Ordered union or difference. A domain may vanish within a larger set."""
    members = dict.fromkeys(previous)
    if action == 'ADD':
        for item in selected:
            members.setdefault(item)
    elif action == 'REMOVE':
        for item in selected:
            members.pop(item, None)
    else:
        raise SetError('DATA')
    return tuple(members)


def validate_name(value, *, error=SetError):
    if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > 80:
        raise error('NAME')
    return value.strip()


def unique_name(records, value, *, exclude=None, error=SetError):
    name = validate_name(value, error=error)
    if any(record is not exclude and record[1] == name for record in records):
        raise error('DUPLICATE')
    return name


def valid_token(value):
    return isinstance(value, str) and _token(value) is not None


def new_token():
    return uuid.uuid4().hex


def find(records, token, *, error=SetError):
    for record in records:
        if record[0] == token:
            return record
    raise error('MISSING')


def writable(owner):
    return owner.is_editable and owner.library is None and owner.override_library is None


def _write(owner, key, value):
    if value:
        setattr(owner, key, value)
    else:
        owner.property_unset(key)


def replace(changes):
    """Apply prevalidated RNA string changes, undoing completed writes on failure."""
    done = []
    try:
        for owner, key, value in changes:
            old = getattr(owner, key)
            if old == value:
                continue
            _write(owner, key, value)
            done.append((owner, key, old))
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError):
        for owner, key, old in reversed(done):
            _write(owner, key, old)
        raise
