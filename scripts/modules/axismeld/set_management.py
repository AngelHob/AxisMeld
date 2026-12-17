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


def _unset(owner, key, current):
    """An unset can expose a nonempty default. Do not undo a different explicit value."""
    is_set = getattr(owner, 'is_property_set', None)
    if is_set is not None:
        return not is_set(key)
    return key not in getattr(owner, '__dict__', {}) and getattr(type(owner), key, None) == current


def _restore(fields, writes, pending, error):
    failed = False
    changed = set()
    for step in reversed(writes):
        address, old, value = step
        if address in changed:
            continue
        owner, key, _ = fields[address]
        try:
            current = getattr(owner, key)
            if current == old:
                continue
            if current == value or (step is pending and not value and _unset(owner, key, current)):
                _write(owner, key, old)
            else:
                # An unrelated value may happen to match an even earlier step.
                changed.add(address)
        except Exception:
            # A setter can raise after restoring, too. Check final state independently.
            failed = True

    for owner, key, old in fields.values():
        try:
            if getattr(owner, key) == old:
                continue
        except Exception:
            pass
        error.rollback_incomplete = True
        error.add_note('Set rollback incomplete / 集合字段未能全部恢复')
        return
    if failed:
        error.add_note('Set rollback raised but original values were verified / 集合恢复时出现异常，原值已核对')


def replace(changes):
    """Apply prevalidated RNA strings, including repeated changes to the same field."""
    fields, expected, plan = {}, {}, []
    for owner, key, value in changes:
        # Different RNA wrappers may point at the same ID.
        pointer = getattr(owner, 'as_pointer', None)
        address = (pointer() if pointer else id(owner), key)
        if address not in fields:
            old = getattr(owner, key)
            fields[address] = owner, key, old
            expected[address] = old
        plan.append((address, value))

    writes = []
    pending = None
    try:
        for address, value in plan:
            owner, key, _ = fields[address]
            old = expected[address]
            if getattr(owner, key) != old:
                raise RuntimeError('Set field changed during update / 集合字段在更新期间已改变')
            if old == value:
                continue
            pending = address, old, value
            writes.append(pending)
            _write(owner, key, value)
            if getattr(owner, key) != value:
                raise RuntimeError('Set field write rejected / 集合字段写入未生效')
            expected[address] = value
            pending = None

        # A later callback can invalidate an earlier successful write.
        for address, (owner, key, _) in fields.items():
            if getattr(owner, key) != expected[address]:
                raise RuntimeError('Set field changed during update / 集合字段在更新期间已改变')
    except Exception as error:
        _restore(fields, writes, pending, error)
        raise


def publish(changes, *, staged):
    """Only release staged layers on failure if all referring fields are unchanged.

    The caller owns the cleanup list (per-mesh dict or layer-name set). Clearing
    that list retains both generations without touching the mesh or retrying RNA.
    """
    originals = None
    try:
        changes = list(changes)
        originals = [(owner, key, getattr(owner, key)) for owner, key, _ in changes]
        replace(changes)
    except Exception:
        # A caller wrapping replace may raise even after a successful commit.
        try:
            restored = originals is not None and all(getattr(owner, key) == old for owner, key, old in originals)
        except Exception:
            restored = False
        if not restored:
            staged.clear()
        raise
