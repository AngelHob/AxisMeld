# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Change direct links of a standalone collection asset. The caller owns undo."""

from dataclasses import dataclass

import bpy

from . import namespace_io


class RollbackError(ValueError):
    """Finish the outer operator with an error report to keep Undo available."""


@dataclass(frozen=True)
class Plan:
    names: tuple
    remove: bool
    hierarchy: bool
    source: namespace_io.Snapshot
    asset: tuple
    links: tuple
    parents: tuple
    changes: tuple


_ASSET = ('请选择未放入场景、无子集合、无外部引用的本地独立集合资产',
          'Choose a local collection asset outside the scene with no children or external users')
_MEMBER = ('请选择当前视图中可选、可编辑且仅属于本场景的本地物体',
           'Select visible, selectable local editable objects exclusive to this scene')
_STALE = ('来源视图、选区或资产成员已变化，请重新确认',
          'The source view, selection or asset members changed. Confirm again.')
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, OverflowError)


def _asset(collection):
    if (not isinstance(collection, bpy.types.Collection) or collection.is_evaluated or
            collection.is_embedded_data or collection.library or collection.override_library or
            not collection.is_editable or collection.asset_data is None or
            not collection.use_fake_user or collection.users != 1 or collection.children or
            bpy.data.user_map(subset=(collection,))[collection]):
        raise ValueError(*_ASSET)
    return collection.session_uid, collection.name, collection.asset_data.as_pointer()


def _links(collection):
    # Both RNA collections iterate the same Collection.gobject list.
    return tuple((obj.session_uid, link.sort_index, link.parented_sort_index, link.light_linking.link_state)
                 for obj, link in zip(collection.objects, collection.collection_objects, strict=True))


def _candidates(source, objects, hierarchy):
    ids = {uid for uid, _, _, _, selected in source.rows if selected}
    eligible = {uid for uid, _, _, writable, _ in source.rows if writable} & source.pickable
    if not ids or not ids <= eligible:
        raise ValueError(*_MEMBER)
    if hierarchy:
        children = {}
        for uid, obj in objects.items():
            if obj.parent:
                children.setdefault(obj.parent.session_uid, []).append(uid)
        queue = list(ids)
        while queue:
            for child in children.get(queue.pop(), ()):
                if child not in eligible:
                    raise ValueError('层级含隐藏、不可选、不可编辑或其它场景的子物体',
                                     'A descendant is hidden, unselectable, read-only or in another scene')
                if child not in ids:
                    ids.add(child)
                    queue.append(child)
    return ids


def _read(context, collection, remove, hierarchy):
    if type(remove) is not bool or type(hierarchy) is not bool:
        raise ValueError(*_STALE)
    try:
        asset = _asset(collection)
        source = namespace_io.capture(context)
        objects = {obj.session_uid: obj for obj in bpy.data.objects}
        wanted = _candidates(source, objects, hierarchy)
        links = _links(collection)
        members = {entry[0] for entry in links}
        change = wanted & members if remove else wanted - members
        affected = members | change
        parents = []
        for uid in sorted(affected | wanted):
            obj = objects[uid]
            if uid in affected:
                if obj.type == 'EMPTY' and obj.asset_data is not None:
                    raise ValueError('不支持含资产空物体的变换层级',
                                     'Collections with an asset Empty require intact transform hierarchies')
                if obj.instance_collection:
                    raise ValueError('不支持嵌套集合实例', 'Nested collection instances are not supported')
            parents.append((uid, obj.parent.session_uid if obj.parent else 0))
        if remove and change:
            # A lock receipt needs its original collection member to restore the axes.
            from . import asset_locks
            if any(r.obj and r.obj.session_uid in change for r in asset_locks._read(collection)):
                raise ValueError('请先还原该成员的资产变换锁', 'Restore asset transform locks before removing members')
            if change == members:
                raise ValueError('资产集合至少要保留一个成员', 'Keep at least one member in the asset')
            # Eligible objects also have a real link in the current scene.
            if any(objects[uid].users - int(objects[uid].use_fake_user) < 2 for uid in change):
                raise ValueError('不能移除物体最后一个真实用户', 'Cannot remove the last real user of an object')
        changes = tuple((uid, objects[uid].users) for uid in sorted(change))
        names = tuple(objects[uid].name for uid, _ in changes)
        return Plan(names, remove, hierarchy, source, asset, links, tuple(parents), changes), objects
    except _ERRORS as exc:
        raise ValueError(*_STALE) from exc


def capture(context, collection, remove: bool, hierarchy: bool) -> Plan:
    return _read(context, collection, remove, hierarchy)[0]


def _restore(collection, plan, objects):
    present = {obj.session_uid for obj in collection.objects}
    changes = dict(plan.changes)
    if plan.remove:
        restored = {}
        for uid, order, child_order, light in plan.links:
            if uid in changes and uid not in present:
                collection.objects.link(objects[uid])
                restored[uid] = order, child_order, light
        for obj, link in zip(collection.objects, collection.collection_objects, strict=True):
            uid = obj.session_uid
            if uid in restored:
                order, child_order, light = restored[uid]
                if link.sort_index != order:
                    link.sort_index = order
                if link.parented_sort_index != child_order:
                    link.parented_sort_index = child_order
                if link.light_linking.link_state != light:
                    link.light_linking.link_state = light
    else:
        for uid in changes.keys() & present:
            collection.objects.unlink(objects[uid])


def apply(context, collection, plan) -> int:
    if not isinstance(plan, Plan):
        raise ValueError(*_STALE)
    now, objects = _read(context, collection, plan.remove, plan.hierarchy)
    if now != plan:
        raise ValueError(*_STALE)
    if not plan.changes:
        return 0

    changed = dict(plan.changes)
    keep = tuple(entry for entry in plan.links if entry[0] not in changed)
    expected = tuple(row[0] for row in keep) + (() if plan.remove else tuple(changed))
    edit = collection.objects.unlink if plan.remove else collection.objects.link
    try:
        for uid in changed:
            edit(objects[uid])
        links = _links(collection)
        delta = -1 if plan.remove else 1
        if (tuple(row[0] for row in links) != expected or links[:len(keep)] != keep or
                any(objects[uid].users != count + delta for uid, count in plan.changes) or
                _asset(collection) != plan.asset or namespace_io.capture(context) != plan.source):
            raise RuntimeError
    except Exception as exc:
        try:
            _restore(collection, plan, objects)
            if capture(context, collection, plan.remove, plan.hierarchy) != plan:
                raise RuntimeError
        except Exception as rollback:
            raise RollbackError('集合成员或顺序未完全恢复，请立即撤销',
                                'Asset members or order were not fully restored. Undo immediately.') from rollback
        raise ValueError('无法更改资产成员，已恢复', 'Could not change asset members. Changes reverted.') from exc
    return len(changed)
