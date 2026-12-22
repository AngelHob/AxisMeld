# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only checks before CAD curve edits and joins that can consume objects."""

_EDIT_BUFFER = {'cad_rebuild_curve', 'cad_smooth_curve', 'cad_split_curves', 'cad_extend_curve'}
_JOIN = {'cad_join_curves', 'cad_join'}
_COMMANDS = _EDIT_BUFFER | _JOIN | {'cad_unjoin_curves'}
_LINK_PARTS = {'cad_unjoin_curves', 'cad_rebuild_curve', 'cad_split_curves'}


def _local(item):
    return item is not None and item.is_editable and not item.library and not item.override_library


def _hidden(data):
    # The kernel may recreate all later splines, even if only the first is selected.
    for spline in data.splines:
        if spline.hide:
            return True
        points = spline.bezier_points if spline.type == 'BEZIER' else spline.points
        if points:
            flags = bytearray(len(points))
            points.foreach_get('hide', flags)
            if 1 in flags:
                return True
    return False


def _contains(objects, obj):
    match = objects.get(obj.name)
    # A linked object can have the same name as a local one.
    return match == obj or (match is not None and any(o == obj for o in objects))


def _unsafe(context, obj):
    data = obj.data
    if not _local(obj) or not _local(data):
        return 'Use local editable objects without library overrides', '请使用本地可编辑且无库重写的对象'
    if data.users - int(data.use_fake_user) > 1:
        return 'Make the object data single-user first', '请先将对象数据设为单用户'
    if data.shape_keys:
        return 'Use an object without shape keys', '请使用没有形态键的对象'
    # Avoid users_scene / users_collection, which copy the entire object list
    # for every scene / collection and every selected curve during shelf redraw.
    if any(scene != context.scene and _contains(scene.objects, obj)
           for scene in context.blend_data.scenes):
        return 'Use objects belonging only to this scene', '请使用仅属于当前场景的对象'
    if obj.hide_select or not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data):
        return 'Show the objects and enable selection first', '请先显示对象并允许选择'
    if obj.type == 'CURVE' and _hidden(data):
        return 'Reveal hidden splines and control points first', '请先显示隐藏的样条和控制点'
    return None


def reason(context, key, cache=None):
    """Share checks within one draw only. Pass no cache for execution."""
    if key not in _COMMANDS:
        return ''
    edit = context.mode == 'EDIT_CURVE' and key in _EDIT_BUFFER
    objects = context.objects_in_mode if edit else context.selected_objects
    # The surface Join operator falls back to Join Curves only without a CAD body.
    targets = [o for o in objects if o.type == 'MESH' and 'nproto_brep' in o] if key == 'cad_join' else []
    if not targets:
        targets = [o for o in objects if o.type == 'CURVE']
    if not targets:
        return ''  # Selection requirements belong to the command catalog.

    view = context.preferences.view
    chinese = view.use_translate_interface and view.language.startswith('zh')

    def hint(en, zh):
        return zh if chinese else en

    if not _local(context.scene):
        return hint('Use an editable local scene', '请使用可编辑的本地场景')
    join = key in _JOIN
    if join and not _local(context.collection):
        return hint('Choose a local editable destination collection', '请选择可编辑的本地目标集合')
    writes_collections = join or (not edit and key in _LINK_PARTS)
    checks = cache if cache is not None else {}
    for obj in targets:
        if obj.type == 'CURVE' and not obj.data.splines:
            if join:
                # Join removes every input, including those contributing no splines.
                return hint('Deselect empty curve objects before joining', '连接前请取消选择空曲线对象')
            continue
        token = ('cad_input_guard', obj.session_uid, context.mode, context.space_data.as_pointer())
        if token not in checks:
            checks[token] = _unsafe(context, obj)
        if checks[token]:
            return hint(*checks[token])
        if writes_collections:
            if 'cad_readonly_collections' not in checks:
                checks['cad_readonly_collections'] = tuple(c for c in context.blend_data.collections
                                                           if not _local(c))
            if any(_contains(c.objects, obj) for c in checks['cad_readonly_collections']):
                return hint('Use objects in editable local collections', '请使用位于可编辑本地集合中的对象')
    return ''
