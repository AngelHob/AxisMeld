# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Empty direct collection memberships. The layer UI owns confirmation and Undo."""

from collections import Counter, defaultdict, namedtuple
from hashlib import blake2b

import bpy

from .quick_transform import _t


Plan = namedtuple('Plan', 'links objects roots scenes stamp')


def _editable(item):
    return (item.is_editable and not item.library and not item.override_library and
            not item.is_evaluated and not item.is_runtime_data and not item.is_missing)


def _ordinary(collection):
    return (_editable(collection) and not collection.importer and
            not collection.asset_data and not collection.is_embedded_data)


def _links(collection):
    # CollectionObject RNA and objects are parallel views of the same gobject list.
    return tuple((obj, link.sort_index, link.parented_sort_index, link.light_linking.link_state)
                 for obj, link in zip(collection.objects, collection.collection_objects, strict=True))


def _stale(context):
    return ValueError(_t(context, "Layer memberships changed. Reopen the menu",
                         "显示层归属已变化，请重新打开菜单"))


def _read(context, collections):
    if context.mode != 'OBJECT' or not _editable(context.scene):
        raise ValueError(_t(context, "Use Object Mode in an editable local scene",
                            "请在可编辑的本地场景中使用物体模式"))
    digest = blake2b(digest_size=24)

    def record(*values):
        digest.update(repr(values).encode('utf-8', 'surrogatepass'))
        digest.update(b'\0')

    record(context.window.as_pointer(), context.scene.session_uid, context.view_layer.as_pointer())
    targets = set(collections)
    sources = {}
    counts = Counter()
    for layer in sorted(targets, key=lambda item: item.session_uid):
        if not isinstance(layer, bpy.types.Collection) or not _ordinary(layer):
            raise ValueError(_t(context, "Choose editable local scene collections",
                                "请选择可编辑的本地普通场景集合"))
        links = _links(layer)
        record('layer', layer.session_uid, layer.name, len(links))
        if links:
            sources[layer] = links
        for obj, order, parent_order, light in links:
            if (not _editable(obj) or obj.mode != 'OBJECT' or obj.instance_collection):
                raise ValueError(_t(context, "Direct members must be local objects outside edit modes and not collection instances",
                                    "直属成员须为物体模式的本地物体，且不能是集合实例"))
            counts[obj] += 1
            record(obj.session_uid, obj.name, obj.users, order, parent_order, light)

    # Cache the DAG edges and direct intersections, never each object's users_collection.
    children = {}
    parents = defaultdict(set)
    rigid = set()
    retained = {}
    roots = {}
    additions = Counter()
    affected = 0
    current = False
    for scene in bpy.data.scenes:
        if scene.rigidbody_world:
            rigid.update((scene.rigidbody_world.collection, scene.rigidbody_world.constraints))
        root = scene.collection
        pending = [root]
        tree = set()
        while pending:
            node = pending.pop()
            if node in tree:
                continue
            tree.add(node)
            if node not in children:
                children[node] = tuple(node.children)
                for child in children[node]:
                    parents[child].add(node)
            pending.extend(children[node])
        if scene == context.scene:
            current = True
            if not targets.issubset(tree):
                raise _stale(context)
        changed = tree.intersection(sources)
        if not changed:
            continue
        if not _editable(scene) or not _editable(root) or root.importer:
            raise ValueError(_t(context, "An affected scene is read-only",
                                "受影响的场景中包含只读场景"))
        affected += 1
        record('scene', scene.session_uid, scene.name, sorted(c.session_uid for c in changed))
        missing = {link[0] for layer in changed for link in sources[layer]}
        for other in sorted(tree.difference(targets), key=lambda item: item.session_uid):
            if other not in retained:
                retained[other] = tuple(obj for obj in other.objects if obj in counts)
            keep = retained[other]
            if keep:
                record('keep', other.session_uid, tuple(obj.session_uid for obj in keep))
                missing.difference_update(keep)
        if missing:
            roots[root] = tuple(sorted(missing, key=lambda obj: obj.session_uid))
            additions.update(missing)
            record('root', tuple(obj.session_uid for obj in roots[root]))
    if not current:
        raise _stale(context)

    # Count distinct parent IDs, not paths. A shared scene subtree is counted only once.
    visited = set()
    pending = list(sources)
    while pending:
        node = pending.pop()
        if node in visited or node.is_embedded_data:
            continue
        visited.add(node)
        owners = parents[node]
        if (not _ordinary(node) or node in rigid or
                node.users - int(node.use_fake_user) != len(owners)):
            raise ValueError(_t(context, "An affected collection or ancestor has protected or external uses",
                                "受影响的集合或上级集合受保护或有场景层级外的引用"))
        pending.extend(owners)
    if rigid.intersection(roots):
        raise ValueError(_t(context, "A scene root is used for rigid bodies", "场景根集合用于刚体系统"))
    users = {obj: obj.users for obj in counts}
    expected = {obj: users[obj] + additions[obj] - count for obj, count in counts.items()}
    if any(total <= int(obj.use_fake_user) for obj, total in expected.items()):
        raise _stale(context)
    result = Plan(sum(counts.values()), len(counts), sum(additions.values()), affected,
                  digest.hexdigest())
    return result, sources, roots, users, expected


def _prepare(context, collections):
    try:
        return _read(context, collections)
    except (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, OverflowError) as error:
        raise _stale(context) from error


def plan(context, collections):
    """Return counts and a confirmation token without retaining any RNA references."""
    return _prepare(context, collections)[0]


def _restore(layer, links):
    # Unlinks ran tail first, so linking the missing suffix restores the list order.
    present = set(layer.objects)
    for obj, *_ in links:
        if obj not in present:
            layer.objects.link(obj)
    for link, (_, order, parent_order, light) in zip(layer.collection_objects, links, strict=True):
        if link.sort_index != order:
            link.sort_index = order
        if link.parented_sort_index != parent_order:
            link.parented_sort_index = parent_order
        if link.light_linking.link_state != light:
            link.light_linking.link_state = light
    return _links(layer) == links


def _rollback(touched, added, users):
    complete = True
    for layer, links in reversed(touched):
        try:
            if not _restore(layer, links):
                complete = False
        except Exception:
            complete = False
    # Never remove the safety links if a source could not be restored.
    if not complete:
        return False
    for root, objects in reversed(added):
        try:
            present = set(root.objects)
            for obj in reversed(objects):
                if obj in present:
                    root.objects.unlink(obj)
            if not set(root.objects).isdisjoint(objects):
                complete = False
        except Exception:
            complete = False
    return complete and all(obj.users == count for obj, count in users.items())


def apply(context, collections, stamp):
    """Replan, then preserve scene links before removing even the first direct member."""
    now, sources, roots, users, expected = _prepare(context, collections)
    if now.stamp != stamp:
        raise _stale(context)
    if not now.links:
        return False
    touched = []
    added = []
    try:
        for root, objects in roots.items():
            added.append((root, objects))
            for obj in objects:
                root.objects.link(obj)
            if not set(root.objects).issuperset(objects):
                raise RuntimeError("Scene root links missing")
        for layer, links in sources.items():
            touched.append((layer, links))
            for obj, *_ in reversed(links):
                layer.objects.unlink(obj)
            if layer.objects:
                raise RuntimeError("Direct links remain")
        if any(obj.users != count for obj, count in expected.items()):
            raise RuntimeError("Unexpected object user count")
    except Exception as error:
        try:
            restored = _rollback(touched, added, users)
        except Exception:
            restored = False
        if not restored:
            failure = ValueError(_t(context, "Could not restore all memberships. Undo this operation",
                                    "未能恢复全部集合归属，请撤销本次操作"))
            failure.rollback_incomplete = True
            raise failure from error
        raise ValueError(_t(context, "Could not empty layers. Memberships were restored",
                            "无法清空显示层，已恢复集合归属")) from error
    return True
