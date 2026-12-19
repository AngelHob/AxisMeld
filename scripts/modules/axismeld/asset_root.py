# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create a transform asset and a reusable, uninstanced collection in one group operation."""

from dataclasses import dataclass
from types import SimpleNamespace

import bpy

from . import group_options as group
from . import menubar_runtime


@dataclass(frozen=True)
class Capture:
    names: tuple
    source: tuple
    stamp: tuple
    members: tuple


class RollbackError(ValueError):
    """The caller must finish the undoable operator so the user can undo."""


_INVALID = ('请选择当前场景中完整可选的本地静态层级，顶级物体不能有父级',
            'Select complete, selectable local static hierarchies rooted at world in this scene')
_FAILED = ('未能创建资产，已恢复原层级', 'Could not create assets. The hierarchy was restored.')
_UNDO = ('资产创建未能完整回滚，请立即撤销', 'Incomplete asset rollback. Undo immediately.')


def allowed(context):
    # Whole-file descendant and scene checks are deferred until invocation.
    try:
        return bool(context.window and not context.window_manager.is_interface_locked and
                    group.allowed(context) and any(obj.parent is None for obj in context.selected_objects))
    except (AttributeError, RuntimeError, ReferenceError, TypeError):
        return False


def _read(context):
    try:
        source = menubar_runtime.source_token(context)
        if not source or not allowed(context):
            raise ValueError
        result = group._snapshot(context, False)
        if not result:
            raise ValueError
        stamp, selected, parents = result
        if any(obj.parent is not None and obj.parent not in selected for obj in selected):
            raise ValueError
        # Include hidden, excluded and out-of-scene children in the completeness check.
        if any(obj not in selected and obj.parent in selected for obj in bpy.data.objects):
            raise ValueError
        members = []
        for obj in selected:
            data = obj.data
            if (obj.rigid_body_constraint or obj.instance_collection or
                    (data and (data.library or data.override_library or not data.is_editable))):
                raise ValueError
            members.append((obj.session_uid, data.session_uid if data else 0, obj.asset_data is not None))
        scope = (source, context.workspace.session_uid, context.space_data.as_pointer())
        captured = Capture(tuple(sorted(obj.name for obj in selected)), scope, stamp, tuple(sorted(members)))
        return captured, selected, parents
    except (ValueError, AttributeError, RuntimeError, ReferenceError, TypeError) as exc:
        raise ValueError(*_INVALID) from exc


def capture(context):
    return _read(context)[0]


def _mark(block, description, author):
    block.asset_mark()
    meta = block.asset_data
    if meta is None or not block.use_fake_user:
        raise RuntimeError
    meta.description = description
    meta.author = author
    if meta.description != description or meta.author != author:
        raise RuntimeError


def create(context, captured, name: str, description: str, author: str, centered: bool) -> str:
    current, selected, parents = _read(context)
    if current != captured:
        raise ValueError('来源视图、选择或层级已改变，请重新确认',
                         'The source view, selection or hierarchy changed. Confirm again.')
    try:
        if (type(centered) is not bool or
                any(type(s) is not str or '\0' in s for s in (name, description, author)) or
                not name or name.strip() != name or not name.isprintable() or
                len(name.encode('utf-8')) > 255 or
                any(block.name == name for blocks in (bpy.data.objects, bpy.data.collections) for block in blocks)):
            raise ValueError
    except ValueError as exc:
        raise ValueError('请输入物体与集合均未占用的有效资产名称',
                         'Use a valid asset name unused by objects and collections') from exc

    world = {obj: obj.matrix_world.copy() for obj in selected}
    incomplete = False

    def report(level, _message):
        nonlocal incomplete
        if 'ERROR' in level:
            incomplete = True

    def finish(root):
        nonlocal incomplete
        if (root.name != name or root.parent or context.active_object != root or
                any(not group._close(obj.matrix_world, matrix) for obj, matrix in world.items())):
            raise RuntimeError
        collection = bpy.data.collections.new(name)
        try:
            if collection.name != name:
                raise RuntimeError
            offset = root.matrix_world.translation
            collection.instance_offset = offset
            collection.objects.link(root)
            for obj in sorted(selected, key=lambda item: item.session_uid):
                collection.objects.link(obj)
            if (tuple(collection.instance_offset) != tuple(offset) or
                    set(collection.objects) != selected | {root}):
                raise RuntimeError
            _mark(root, description, author)
            _mark(collection, description, author)
        except Exception:
            # Only remove our new collection. The outer transaction owns the new Empty.
            try:
                bpy.data.collections.remove(collection, do_unlink=True)
            except Exception:
                incomplete = True
            raise

    request = SimpleNamespace(ungroup=False, world=True, group_name=name,
                              pivot='CENTER' if centered else 'ORIGIN', report=report)
    try:
        result = group._apply(context, request, selected, parents, on_group_created=finish)
    except Exception as exc:
        raise RollbackError(*_UNDO) from exc
    if incomplete:
        raise RollbackError(*_UNDO)
    if result != {'FINISHED'}:
        try:
            if capture(context) != captured:
                raise RuntimeError
        except Exception as exc:
            raise RollbackError(*_UNDO) from exc
        raise ValueError(*_FAILED)
    return name
