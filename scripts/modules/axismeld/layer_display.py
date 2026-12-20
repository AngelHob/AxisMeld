# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Collection-wide display types. The caller owns row identity, confirmation and Undo."""

from .quick_transform import _t


_TEMPLATE = '_axismeld_layer_template'
_MISSING = object()


def mode(collection):
    if not collection.hide_select:
        return 'NORMAL'
    return 'TEMPLATE' if collection.get(_TEMPLATE) is True else 'REFERENCE'


def writable(collection):
    if (not collection or collection.is_embedded_data or collection.is_evaluated or
            collection.is_runtime_data or not collection.is_editable or collection.library or
            collection.override_library or collection.importer or
            collection.is_property_readonly('hide_select')):
        return False
    marker = collection.get(_TEMPLATE, _MISSING)
    if marker is not _MISSING and type(marker) is not bool:
        return False
    # Collection currently has no AnimData. Fail closed if the host exposes animation.
    animation = getattr(collection, 'animation_data', None)
    return not (animation and (animation.action or animation.drivers or animation.nla_tracks))


def stamp(collection):
    """Keep this constant-cost even when called for every visible occurrence."""
    marker = collection.get(_TEMPLATE, _MISSING)
    return (collection.session_uid, collection.name, collection.users, collection.hide_select,
            marker is not _MISSING, marker is True, writable(collection))


def _state(collection):
    return collection.hide_select, collection.get(_TEMPLATE, _MISSING)


def _marker(collection, value):
    current = collection.get(_TEMPLATE, _MISSING)
    if current is value:
        return
    if current is not _MISSING and type(current) is not bool:
        raise ValueError("Invalid template marker")
    if value is _MISSING:
        del collection[_TEMPLATE]
    else:
        collection[_TEMPLATE] = value
    # Reference <-> Template does not trigger the native hide_select update.
    collection.update_tag()


def _prepare(context, collections, desired):
    scene = context.scene
    if (context.mode != 'OBJECT' or not scene or not scene.is_editable or
            scene.library or scene.override_library):
        raise ValueError(_t(context, "Use Object Mode in an editable local scene",
                            "请在可编辑的本地场景中使用物体模式"))

    targets = tuple(dict.fromkeys(collections))
    if not targets:
        return ()
    members = set(scene.collection.children_recursive)
    changes = []
    for collection in targets:
        if collection not in members or not writable(collection):
            raise ValueError(_t(context, "Choose editable local collections without animation or marker conflicts",
                                "请选择可编辑且无动画或标记冲突的本地集合"))
        previous = _state(collection)
        if previous != desired:
            changes.append((collection, previous))

    # Only inspect direct links, once per collection, even for overlapping selections.
    pending = [collection for collection, _ in changes]
    visited = set()
    while pending:
        current = pending.pop()
        if current in visited:
            continue
        visited.add(current)
        if any(obj.mode != 'OBJECT' for obj in current.objects):
            raise ValueError(_t(context, "Return all affected objects to Object Mode first",
                                "请先将受影响的物体全部切回物体模式"))
        pending.extend(current.children)
    return changes


def apply(context, collections, mode):
    """Apply one explicit type to each distinct collection, without changing selection ourselves."""
    if mode not in ('NORMAL', 'TEMPLATE', 'REFERENCE'):
        raise ValueError(_t(context, "Unknown display layer type", "未知的显示层类型"))
    lock = mode != 'NORMAL'
    marker = True if mode == 'TEMPLATE' else _MISSING
    try:
        changes = _prepare(context, collections, (lock, marker))
    except (AttributeError, ReferenceError, RuntimeError, TypeError) as error:
        raise ValueError(_t(context, "Display layers changed. Reopen the menu",
                            "显示层已变化，请重新打开菜单")) from error
    if not changes:
        return False

    attempted = []
    locked = False
    try:
        # Do the custom-property writes before any lock can affect Blender selection.
        for collection, previous in changes:
            attempted.append((collection, previous))
            _marker(collection, marker)
        for collection, (old_lock, _) in changes:
            if old_lock != lock:
                collection.hide_select = lock
                locked |= lock
            if collection.hide_select != lock or collection.get(_TEMPLATE, _MISSING) is not marker:
                raise RuntimeError("Collection type was not applied")
    except Exception as error:
        # A newly locked path may have deselected objects in any scene. Unlocking cannot
        # undo that side effect, so preserve the caller's Undo step even if both fields match.
        incomplete = locked
        for collection, (old_lock, old_marker) in reversed(attempted):
            try:
                if collection.hide_select != old_lock:
                    incomplete |= collection.hide_select
                    collection.hide_select = old_lock
            except Exception:
                incomplete = True
            try:
                _marker(collection, old_marker)
                if (collection.hide_select != old_lock or
                        collection.get(_TEMPLATE, _MISSING) is not old_marker):
                    incomplete = True
            except Exception:
                incomplete = True
        if incomplete:
            failure = ValueError(_t(context, "Layer or selection changes may remain. Undo this operation",
                                    "显示层或选择可能未完全恢复，请撤销本次操作"))
            failure.rollback_incomplete = True
            raise failure from error
        raise ValueError(_t(context, "Could not change the display layer type",
                            "无法更改显示层类型")) from error
    return True
