# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object namespace transactions. The calling operator owns confirmation and undo."""

from dataclasses import dataclass

import bpy


@dataclass(frozen=True)
class Snapshot:
    rows: tuple
    pickable: frozenset
    limit: int
    active: int
    scope: tuple
    selected_all: frozenset


class RollbackError(ValueError):
    """Report the error and finish the outer operator to retain its undo step."""


_STALE = ('来源视图、物体或选择已变化，请重新打开', 'The source view, objects or selection changed. Reopen the dialog.')
_INVALID = ('名称冲突、超长或物体不可改名', 'Conflicting or invalid name, or an object cannot be renamed')
_INCOMPLETE = ('未能完整恢复，请立即撤销', 'Could not restore all changes. Undo immediately.')


def _selection(layer):
    return frozenset(obj.session_uid for obj in layer.objects if obj.select_get(view_layer=layer))


def _read(context):
    from bl_ui import space_axismeld_dock as dock

    try:
        win, area, region = context.window, context.area, context.region
        scene, layer, space = context.scene, context.view_layer, context.space_data
        if (not win or not area or area.type != 'VIEW_3D' or not region or region.type != 'WINDOW' or
                context.mode != 'OBJECT' or context.window_manager.is_interface_locked or
                win.scene != scene or win.view_layer != layer or win.screen != context.screen or
                area.spaces.active != space or not dock.is_maya(context)):
            raise RuntimeError
        local = space.local_view
        scope = (win.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
                 area.as_pointer(), region.as_pointer(), space.as_pointer(),
                 local.as_pointer() if local else 0, scene.session_uid, layer.as_pointer())
        here = {obj.session_uid for obj in scene.objects}
        elsewhere = {obj.session_uid for other in bpy.data.scenes if other != scene for obj in other.objects}
        objects = {obj.session_uid: obj for obj in bpy.data.objects}
        selected = _selection(layer)
        # BASE_SELECTABLE includes local view, collection locks and viewport type filters.
        pickable = frozenset(obj.session_uid for obj in context.selectable_objects
                             if obj.mode == 'OBJECT' and obj.session_uid in here)
        rows = []
        for uid in sorted(objects):
            obj = objects[uid]
            writable = (uid in here and uid not in elsewhere and obj.mode == 'OBJECT' and
                        obj.library is None and obj.override_library is None and obj.is_editable and
                        not obj.is_property_readonly('name'))
            rows.append((uid, obj.name, uid in here, writable, uid in selected and uid in pickable))
        active = layer.objects.active
        limit = bpy.types.Object.bl_rna.properties['name'].length_max - 1
        return Snapshot(tuple(rows), pickable, limit, active.session_uid if active else 0,
                        scope, selected), objects
    except (RuntimeError, ReferenceError, TypeError, AttributeError, KeyError, ValueError) as exc:
        raise ValueError(*_STALE) from exc


def capture(context):
    return _read(context)[0]


def _current(context, snapshot):
    now, objects = _read(context)
    if now != snapshot:
        raise ValueError(*_STALE)
    return objects


def _temporary_names(ids, reserved):
    result = {}
    number = 0
    for uid in ids:
        while True:
            number += 1
            name = f'__AxisMeld_NS_{number:x}'
            if name not in reserved:
                result[uid] = name
                reserved.add(name)
                break
    return result


def _write_names(objects, names):
    for uid, name in names.items():
        obj = objects[uid]
        obj.name = name
        if obj.name != name:
            raise RuntimeError


def _restore_names(objects, temporary, original):
    # A setter may have changed its ID even when it raised. Recover the whole batch.
    for names in (temporary, original):
        for uid, name in names.items():
            try:
                if objects[uid].name != original[uid]:
                    objects[uid].name = name
            except Exception:
                continue
    try:
        return all(objects[uid].name == name for uid, name in original.items())
    except Exception:
        return False


def apply_names(context, snapshot, changes):
    """Apply an exact simultaneous rename plan, including cycles. Return renamed count."""
    objects = _current(context, snapshot)
    editable = {uid: name for uid, name, _, writable, _ in snapshot.rows if writable}
    original, final = {}, {}
    try:
        for uid, old, new in changes:
            if (type(uid) is not int or uid in original or uid not in editable or editable[uid] != old or
                    type(new) is not str or not new.strip() or '\0' in new or
                    len(new.encode('utf-8')) > snapshot.limit):
                raise ValueError
            original[uid] = old
            final[uid] = new
    except (TypeError, ValueError) as exc:
        raise ValueError(*_INVALID) from exc
    for uid in tuple(original):
        if final[uid] == original[uid]:
            del original[uid], final[uid]
    if not final:
        return 0
    targets = set(final.values())
    if (len(targets) != len(final) or
            any(uid not in final and name in targets for uid, name, *_ in snapshot.rows)):
        raise ValueError(*_INVALID)

    reserved = targets.union(name for _, name, *_ in snapshot.rows)
    # Namespace plans never reuse an occupied name. Avoid renaming each object twice.
    temporary = _temporary_names(final, reserved) if targets.intersection(original.values()) else {}
    try:
        if temporary:
            _write_names(objects, temporary)
        _write_names(objects, final)
        if any(objects[uid].name != name for uid, name in final.items()):
            raise RuntimeError
    except Exception as exc:
        rollback = _temporary_names(final, reserved)
        if not _restore_names(objects, rollback, original):
            raise RollbackError(*_INCOMPLETE) from exc
        raise ValueError('无法准确改名，已恢复原名', 'Exact rename failed. Original names restored.') from exc
    return len(final)


def _selection_matches(layer, selected, active):
    try:
        return layer.objects.active == active and _selection(layer) == selected
    except Exception:
        return False


def select(context, snapshot, uids):
    """Replace only selectable members of the source view and return the matched count."""
    objects = _current(context, snapshot)
    try:
        members = tuple(uids)
        if any(type(uid) is not int or uid not in objects for uid in members):
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise ValueError(*_STALE) from exc
    targets = snapshot.pickable.intersection(members)
    if not targets:
        return 0

    layer = context.view_layer
    before = snapshot.selected_all
    after = (before - snapshot.pickable) | targets
    old_active = layer.objects.active
    active = objects[snapshot.active if snapshot.active in targets else min(targets)]
    changed = before ^ after
    try:
        for uid in changed:
            objects[uid].select_set(uid in after, view_layer=layer)
        if active != old_active:
            layer.objects.active = active
        if not _selection_matches(layer, after, active):
            raise RuntimeError
    except Exception as exc:
        for uid in changed:
            try:
                objects[uid].select_set(uid in before, view_layer=layer)
            except Exception:
                continue
        try:
            if layer.objects.active != old_active:
                layer.objects.active = old_active
        except Exception:
            pass
        if not _selection_matches(layer, before, old_active):
            raise RollbackError(*_INCOMPLETE) from exc
        raise ValueError('无法选中成员，已恢复选择', 'Cannot select members. Selection restored.') from exc
    return len(targets)
