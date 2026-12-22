# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only layer deletion plans. Only the native outliner operator may modify data."""

from collections import namedtuple
from hashlib import blake2b

import bpy

from .layer_empty import _editable, _links, _ordinary
from .quick_transform import _t


Plan = namedtuple('Plan', 'stamp objects skipped names targets')
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, OverflowError)


def _stale(context):
    return ValueError(_t(context, 'Layers or memberships changed. Reopen the menu',
                         '显示层或成员已变化，请重新打开菜单'))


def _region(context):
    from bl_ui.space_axismeld_layout import is_maya_panel

    area, scene, window = context.area, context.scene, context.window
    if (not area or area.type != 'VIEW_3D' or not is_maya_panel(context) or
            area.spaces.active != context.space_data or window.scene != scene or
            window.view_layer != context.view_layer or not _editable(scene) or
            context.mode != 'OBJECT' or context.screen.is_animation_playing or
            context.window_manager.is_interface_locked or context.space_data.local_view or
            context.space_data.use_local_collections):
        raise ValueError(_t(context, 'Use Object Mode in a local scene outside playback and local views',
                            '请停止播放，退出局部视图和局部集合，在本地场景中使用物体模式'))
    regions = [region for region in area.regions if region.type == 'UI']
    if len(regions) != 1:
        raise _stale(context)
    return regions[0]


def _rows(view_layer):
    # Keep only one occurrence for lookup. A second occurrence disqualifies the path.
    pending = [view_layer.layer_collection]
    rows = {}
    while pending:
        parent = pending.pop()
        for child in parent.children:
            layer = child.collection
            if layer in rows:
                rows[layer] = None
                continue
            rows[layer] = (parent.collection, child)
            if child.children:
                pending.append(child)
    return rows


def _paths(context, targets, rows):
    scene = context.scene
    root = scene.collection
    required = set()
    for item in targets:
        while item != root and item not in required and rows.get(item):
            required.add(item)
            item = rows[item][0]
    references = bpy.data.user_map(subset=required) if required else {}
    world = scene.rigidbody_world
    rigid = {world.collection, world.constraints} if world else set()
    allowed = {root: _editable(root) and not root.importer and not root.exporters and root not in rigid}
    # Parents precede their children. The scene holds direct weak references to LayerCollections.
    # The native preflight also distinguishes other references within the same owner ID.
    for item, entry in rows.items():
        if item not in required or not entry:
            continue
        parent, row = entry
        allowed[item] = (allowed.get(parent, False) and not row.exclude and not item.hide_viewport and
                         _ordinary(item) and item.users == 1 and not item.use_fake_user and
                         not item.use_extra_user and not item.exporters and item not in rigid and
                         not getattr(item, 'animation_data', None) and
                         references[item].issubset({parent, scene}))
    return allowed


def _read(context, collections, empty_only):
    region = _region(context)
    scene, view_layer = context.scene, context.view_layer
    root = scene.collection
    targets = tuple(dict.fromkeys(collections))
    if (type(empty_only) is not bool or view_layer.layer_collection.collection != root or
            any(not isinstance(c, bpy.types.Collection) or c == root for c in targets)):
        raise _stale(context)
    digest = blake2b(digest_size=24)

    def record(*values):
        digest.update(repr(values).encode('utf8', 'surrogatepass'))
        digest.update(b'\0')

    record(context.window.as_pointer(), context.screen.session_uid, context.workspace.session_uid,
           context.area.as_pointer(), context.space_data.as_pointer(), region.as_pointer(),
           scene.session_uid, view_layer.as_pointer(), view_layer.active_layer_collection.as_pointer(),
           empty_only)
    rows = _rows(view_layer)
    allowed = _paths(context, targets, rows)
    playback = getattr(context.window_manager, 'axismeld_playback_hidden', None)
    recorded = set()
    names, pairs = [], []
    members = set()
    destinations = {}
    for item in targets:
        record('requested', item.session_uid, item.name)
        if not allowed.get(item) or item.children or (empty_only and item.objects):
            if empty_only:
                continue
            if item.children:
                reason = _t(context, 'Contains child collections', '包含子集合')
            elif not rows.get(item) or item.users > 1:
                reason = _t(context, 'Shared or referenced by another data-block', '集合被共享或被其它数据块引用')
            elif not _editable(item):
                reason = _t(context, 'Linked, overridden or read-only collection', '链接、库覆盖或只读集合')
            else:
                reason = _t(context, 'Protected collection or ancestor (check references, assets and visibility)',
                            '集合或上级受保护，请检查引用、资产及可见性')
            raise ValueError(f'{item.name} — {reason}')
        parent = rows[item][0]
        names.append(item.name)
        pairs.append(f'{item.session_uid}:{0 if parent == root else parent.session_uid}')
        node = item
        while node != root and node not in recorded:
            recorded.add(node)
            ancestor, row = rows[node]
            record('layer', node.session_uid, node.name, 0 if ancestor == root else ancestor.session_uid,
                   row.as_pointer(), row.hide_viewport, row.holdout, row.indirect_only, node.hide_select,
                   node.hide_render, node.color_tag, node.get('_axismeld_layer_template') is True,
                   playback(scene, node) if playback else None)
            node = ancestor
        for obj, order, parent_order, light in _links(item):
            if (not obj or obj.mode != 'OBJECT' or not _editable(obj) or obj.instance_collection or
                    obj.users <= int(obj.use_fake_user)):
                raise ValueError(_t(context, 'Direct members must be local objects outside edit modes and not collection instances',
                                    '直属成员须为物体模式的本地物体，且不能是集合实例'))
            members.add(obj)
            destinations.setdefault(parent, set()).add(obj)
            record('member', obj.session_uid, obj.name, obj.users, order, parent_order, light)

    for parent, affected in destinations.items():
        record('already linked', 0 if parent == root else parent.session_uid,
               tuple(obj.session_uid for obj in parent.objects if obj in affected))
    return Plan(digest.hexdigest(), len(members), len(targets) - len(names), tuple(names), ','.join(pairs))


def plan(context, collections, empty_only):
    """Return scalar confirmation details without retaining any scene references."""
    try:
        return _read(context, collections, empty_only)
    except _ERRORS as error:
        raise _stale(context) from error


def apply(context, collections, empty_only, stamp):
    """Re-plan immediately before one native execution. The calling UI owns Undo."""
    current = plan(context, collections, empty_only)
    if current.stamp != stamp:
        raise _stale(context)
    if not current.targets:
        return False
    try:
        with context.temp_override(region=_region(context)):
            operator = bpy.ops.outliner.axismeld_delete_layers
            if not operator.poll():
                raise _stale(context)
            return operator('EXEC_DEFAULT', False, scene_uid=str(context.scene.session_uid),
                            targets=current.targets, empty_only=empty_only) == {'FINISHED'}
    except _ERRORS as error:
        raise ValueError(_t(context, 'Could not delete layers. Review protected references and reopen the menu',
                            '无法删除显示层，请查看受保护的引用后重新打开菜单')) from error
