# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""On-demand local vertex rows. The enclosing Channel Box operator owns the source and Undo."""

from hashlib import blake2b
import math

from .context_view import camera_hidden
from .quick_transform import _single, _t


def _changed(context):
    return ValueError(_t(context, 'Vertex or selection changed. Reopen the vertex list',
                         '顶点或选择已变化，请重新打开顶点列表'))


def _source(context):
    import bmesh

    obj, view = context.edit_object, context.space_data
    if (context.mode != 'EDIT_MESH' or getattr(view, 'type', None) != 'VIEW_3D' or
            not obj or obj.type != 'MESH' or obj != context.active_object or
            obj != context.view_layer.objects.active or not obj.data.is_editmode or
            not view.show_object_viewport_mesh or camera_hidden(context, obj) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        raise ValueError(_t(context, 'Edit a visible active mesh in the 3D Viewport',
                            '请在三维视图中编辑可见的活动网格'))
    try:
        bm = bmesh.from_edit_mesh(obj.data)
    except (ReferenceError, RuntimeError, ValueError, TypeError):
        raise _changed(context) from None
    return obj, bm


def _editable(context, obj):
    view, mesh, settings = context.space_data, obj.data, context.tool_settings
    if view.local_view is not None or getattr(view, 'axismeld_isolate_session', 0):
        raise ValueError(_t(context, 'Leave isolation or Local View to edit vertex coordinates',
                            '请退出独立显示或局部视图后再编辑顶点坐标'))
    if (context.screen.is_animation_playing or context.window_manager.is_interface_locked or
            obj.hide_select or mesh.users != 1 or mesh.shape_keys or
            any(not item.is_editable or item.library or item.override_library or item.is_evaluated
                for item in (context.scene, obj, mesh))):
        raise ValueError(_t(context, 'Stop playback and edit a local, unshared mesh without shape keys',
                            '请暂停播放，并使用可编辑、无形态键的独享本地网格'))
    if (mesh.use_mirror_x or mesh.use_mirror_y or mesh.use_mirror_z or
            any(mod.show_viewport and (mod.show_in_editmode and mod.show_on_cage or
                                       mod.type == 'MIRROR' and mod.use_clip and any(mod.use_axis))
                for mod in obj.modifiers)):
        raise ValueError(_t(context, 'Use handles for symmetry, Mirror clipping or a modified edit cage',
                            '对称、镜像裁切或修改器编辑笼启用时请使用手柄'))
    if settings.use_proportional_edit or settings.use_mesh_automerge:
        raise ValueError(_t(context, 'Turn off Proportional Editing and Auto Merge for numeric input',
                            '数值输入需要关闭比例编辑与自动合并'))
    if getattr(view, 'axismeld_preserve_uv', False) or settings.use_transform_correct_face_attributes:
        raise ValueError(_t(context, 'Use handles with Preserve UVs or Correct Face Attributes',
                            '保留 UV 或校正面属性时请使用手柄'))
    if getattr(view, 'axismeld_move_edge_slide', False) or getattr(view, 'axismeld_move_surface_slide', False):
        raise ValueError(_t(context, 'Turn off edge and surface slide to edit vertex coordinates',
                            '输入顶点坐标前请关闭边滑移和曲面滑移'))


def _stamp(context, obj, bm):
    mesh, view = obj.data, context.space_data
    return (context.scene.session_uid, obj.session_uid, mesh.session_uid, hash(bm),
            len(bm.verts), len(bm.edges), len(bm.faces), mesh.total_vert_sel,
            mesh.total_edge_sel, mesh.total_face_sel, tuple(context.tool_settings.mesh_select_mode),
            view.local_view is not None, getattr(view, 'axismeld_isolate_session', 0))


def _key(stamp, index, vert, xyz):
    # Element hashes track the native BMesh identities. Expose only a short session digest.
    data = repr((stamp, index, hash(vert), xyz)).encode('ascii')
    return f'{index}.' + blake2b(data, digest_size=16).hexdigest()


def _visible_faces(context, bm):
    view = context.space_data
    if view.local_view is None and not getattr(view, 'axismeld_isolate_session', 0):
        return None
    counts = view.axismeld_isolate_counts()
    if not counts:
        return None  # Whole-object local view.
    faces = view.axismeld_isolate_faces() or ()
    if len(faces) != counts[0] or len(bm.faces) != counts[1]:
        raise _changed(context)
    bm.faces.ensure_lookup_table()
    visible = set()
    for index in faces:
        if not 0 <= index < len(bm.faces):
            raise _changed(context)
        face = bm.faces[index]
        if not face.hide:
            visible.add(face)
    return visible


def page(context, start, limit):
    """Return a bounded snapshot, skipping selected visible rows, not raw vertex indices."""
    if type(start) is not int or type(limit) is not int or start < 0 or limit < 1:
        raise ValueError(_t(context, 'Invalid vertex page range', '顶点分页范围无效'))
    obj, bm = _source(context)
    if start >= obj.data.total_vert_sel:
        return (), False
    stamp = _stamp(context, obj, bm)
    visible = _visible_faces(context, bm)
    rows = []
    for index, vert in enumerate(bm.verts):
        if not vert.select or vert.hide:
            continue
        if visible is not None and not any(face in visible for face in vert.link_faces):
            continue
        if start:
            start -= 1
            continue
        if len(rows) == limit:
            return tuple(rows), True
        xyz = tuple(vert.co)
        if not all(map(math.isfinite, xyz)):
            raise ValueError(_t(context, 'A selected vertex has invalid coordinates', '选中顶点包含无效坐标'))
        rows.append((_key(stamp, index, vert, xyz), f'[{index}]', xyz))
    return tuple(rows), False


def _batch_source(context):
    obj, bm = _source(context)
    _editable(context, obj)
    bm.verts.ensure_lookup_table()
    return obj, bm, _stamp(context, obj, bm)


def _resolve(context, key, bm, stamp):
    if not isinstance(key, str) or len(key) > 43 or not key.isascii():
        raise _changed(context)
    number, _, digest = key.partition('.')
    if len(digest) != 32 or not number.isdigit() or int(number) >= len(bm.verts):
        raise _changed(context)
    index = int(number)
    vert = bm.verts[index]
    xyz = tuple(vert.co)
    if (not vert.select or vert.hide or not all(map(math.isfinite, xyz)) or
            key != _key(stamp, index, vert, xyz)):
        raise _changed(context)
    if any(edge.hide for edge in vert.link_edges) or any(face.hide for face in vert.link_faces):
        raise ValueError(_t(context, 'Reveal hidden edges and faces touching this vertex first',
                            '请先显示与此顶点相连的隐藏边和面'))
    return vert, xyz


def read(context, key):
    """Resolve one writable row immediately before opening the coordinate dialog."""
    _, bm, stamp = _batch_source(context)
    return _resolve(context, key, bm, stamp)[1]


def _coordinates(context, xyz):
    try:
        values = tuple(xyz)
        if len(values) != 3 or any(type(v) not in (float, int) for v in values):
            raise TypeError
        return tuple(_single(context, value) for value in values)
    except (TypeError, OverflowError):
        raise ValueError(_t(context, 'Enter three finite coordinates', '请输入三个有效坐标值')) from None


def apply(context, key, xyz):
    """Write just the addressed vertex, at Blender storage precision."""
    apply_many(context, ((key, xyz),))


def apply_many(context, changes):
    """Resolve a page together, then write only changed vertices. The caller owns Undo."""
    from itertools import islice
    from .quick_components import _update

    try:
        rows = tuple(islice(changes, 7))
    except TypeError:
        raise _changed(context) from None
    if not rows:
        return False
    if len(rows) > 6:
        raise _changed(context)
    inputs = {}
    for row in rows:
        try:
            key, xyz = row
        except (TypeError, ValueError):
            raise _changed(context) from None
        if not isinstance(key, str) or key in inputs:
            raise _changed(context)
        inputs[key] = _coordinates(context, xyz)

    obj, bm, stamp = _batch_source(context)
    writes = []
    for key, values in inputs.items():
        vert, previous = _resolve(context, key, bm, stamp)
        if previous != values:
            writes.append((vert, previous, values))
    if not writes:
        return False

    attempted = []
    try:
        for vert, previous, values in writes:
            attempted.append((vert, previous))
            vert.co = values
        _update(obj, bm)
    except Exception as error:
        restored = True
        for vert, previous in reversed(attempted):
            try:
                vert.co = previous
            except Exception:
                restored = False
        try:
            _update(obj, bm)
        except Exception:
            restored = False
        if not restored:
            failure = ValueError(_t(context, 'Vertex refresh failed. Check the mesh before continuing',
                                    '顶点刷新失败，请先检查网格'))
            failure.rollback_incomplete = True
            raise failure from error
        raise ValueError(_t(context, 'Could not update the vertex', '无法更新顶点坐标')) from error
    return True
