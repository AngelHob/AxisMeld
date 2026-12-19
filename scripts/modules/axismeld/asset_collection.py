# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""An uninstantiated, native collection asset. The caller owns confirmation and undo."""

from dataclasses import dataclass
from math import fsum, isfinite

import bpy


class RollbackError(ValueError):
    """Finish the calling operator with an error report to retain the undo step."""


@dataclass(frozen=True)
class Snapshot:
    source: tuple
    members: tuple
    names: tuple[str, ...]
    origins: tuple[tuple[float, float, float], ...]


_SELECTION = ('请在物体模式选择本地可编辑物体', 'Select local editable objects in Object Mode')
_STALE = ('视图、选择或物体已变化，请重新打开', 'The view, selection or objects changed. Reopen the dialog.')
_INVALID = ('请输入有效的集合名称和资产信息', 'Enter a valid collection name and asset metadata')
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, OverflowError)


def _selected(context):
    from bl_ui.space_axismeld_dock import is_maya

    win, area, region = context.window, context.area, context.region
    if (not win or not area or area.type != 'VIEW_3D' or not region or region.type != 'WINDOW' or
            area.spaces.active != context.space_data or not is_maya(context) or
            win.scene != context.scene or win.view_layer != context.view_layer or
            context.mode != 'OBJECT' or context.window_manager.is_interface_locked):
        return ()
    objects = context.selected_objects
    if any(obj.mode != 'OBJECT' or obj.library or obj.override_library or
           not obj.is_editable or obj.is_evaluated for obj in objects):
        return ()
    return objects


def allowed(context) -> bool:
    try:
        return bool(_selected(context))
    except _ERRORS:
        return False


def _uid(item):
    return item.session_uid if item is not None else None


def _read(context):
    try:
        selected = _selected(context)
        if not selected:
            raise ValueError(*_SELECTION)
        scene, layer, view = context.scene, context.view_layer, context.space_data
        by_id = {}
        for obj in selected:
            if (by_id.setdefault(obj.session_uid, obj) != obj or
                    not obj.select_get(view_layer=layer) or
                    not obj.visible_get(view_layer=layer, viewport=view)):
                raise ValueError(*_STALE)
        # No traversal of children or expansion of collection instances.
        if sum(obj.session_uid in by_id for obj in scene.objects) != len(by_id):
            raise ValueError(*_STALE)
        objects = tuple(by_id[uid] for uid in sorted(by_id))
        local = view.local_view
        source = (context.window.as_pointer(), _uid(context.workspace), _uid(context.screen),
                  context.area.as_pointer(), context.region.as_pointer(), view.as_pointer(),
                  local.as_pointer() if local else 0, _uid(scene), layer.as_pointer(),
                  _uid(layer.objects.active))
        members = tuple((_uid(obj), _uid(obj.data), _uid(obj.parent), _uid(obj.instance_collection))
                        for obj in objects)
        origins = tuple(tuple(obj.matrix_world.translation) for obj in objects)
        if any(not isfinite(value) for point in origins for value in point):
            raise ValueError('物体世界原点无效', 'Invalid world-space object origin')
        return Snapshot(source, members, tuple(obj.name for obj in objects), origins), objects
    except _ERRORS as exc:
        raise ValueError(*_STALE) from exc


def capture(context) -> Snapshot:
    return _read(context)[0]


def create(context, captured, name: str, description: str, author: str, centered: bool) -> str:
    now, objects = _read(context)
    if not isinstance(captured, Snapshot) or now != captured:
        raise ValueError(*_STALE)
    if (type(centered) is not bool or
            not all(isinstance(text, str) for text in (name, description, author)) or
            not name or name != name.strip() or not name.isprintable() or
            not author.isprintable() or not description.replace('\n', '').isprintable()):
        raise ValueError(*_INVALID)
    limit = bpy.types.Collection.bl_rna.properties['name'].length_max - 1
    if len(name.encode('utf-8')) > limit:
        raise ValueError(f'集合名称超过 {limit} 个 UTF-8 字节',
                         f'Collection name exceeds {limit} UTF-8 bytes')
    collections = bpy.data.collections
    if any(item.name == name for item in collections):
        raise ValueError('集合名称已被占用', 'Collection name is already in use')
    offset = tuple(fsum(coords) / len(objects) for coords in zip(*now.origins)) if centered else None
    asset = None
    try:
        asset = collections.new(name)
        if asset.name != name:
            raise RuntimeError
        for obj in objects:
            asset.objects.link(obj)
        if len(asset.objects) != len(objects):
            raise RuntimeError
        if centered:
            asset.instance_offset = offset
        asset.asset_mark()
        metadata = asset.asset_data
        if metadata is None or not asset.use_fake_user:
            raise RuntimeError
        metadata.description = description
        metadata.author = author
        if metadata.author != author or metadata.description != description:
            raise RuntimeError
        return asset.name
    except Exception as exc:
        if asset is not None:
            try:
                # Refuse to remove any new external users. Only this ID was created here.
                if asset.asset_data is not None:
                    asset.asset_clear()
                collections.remove(asset, do_unlink=False)
            except Exception as rollback:
                raise RollbackError('未能清理新建的资产集合，请立即撤销',
                                    'Could not remove the new asset collection. Undo immediately.') from rollback
        raise ValueError('无法创建资产集合，未保留新集合',
                         'Could not create the asset collection. No new collection was kept.') from exc
