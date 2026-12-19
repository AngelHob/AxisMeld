# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Synchronous Generate entries for whole Grease Pencil strokes in one drawing."""

_SIMPLIFY = 'curve_utilities.simplify_stroke_path_curves'
_REVERSE = 'flip_tube_direction'
_SEPARATE = 'curve_utilities.transfer_all_strokes_to_new_object'
_ACTIONS = {
    _SIMPLIFY: ('stroke_simplify', {'mode': 'FIXED', 'steps': 1}),
    _REVERSE: ('stroke_switch_direction', {}),
    _SEPARATE: ('separate', {'mode': 'SELECTED'}),
}
SUPPORTED = frozenset(_ACTIONS)
classes = ()
_ERRORS = (AttributeError, IndexError, ReferenceError, RuntimeError, TypeError, ValueError)


def _require(ok, en, zh):
    if not ok:
        import bpy
        raise ValueError(zh if bpy.app.translations.locale.startswith('zh') else en)


def _scope(ctx, suffix, cache):
    from .context_view import camera_hidden
    from .set_management import writable

    obj = ctx.active_object
    view = ctx.space_data
    _require(ctx.mode == 'EDIT_GREASE_PENCIL' and getattr(view, 'type', '') == 'VIEW_3D' and
             getattr(ctx.region, 'type', '') == 'WINDOW' and obj and obj.type == 'GREASEPENCIL' and
             ctx.tool_settings.gpencil_selectmode_edit == 'STROKE',
             'Use Stroke selection in Grease Pencil Edit Mode', '请在蜡笔编辑模式使用笔画选择')
    data = obj.data
    _require(not ctx.window_manager.is_interface_locked and not ctx.screen.is_animation_playing and
             not ctx.tool_settings.use_grease_pencil_multi_frame_editing and
             ctx.preferences.edit.use_global_undo and ctx.preferences.edit.undo_steps > 0,
             'Stop playback, disable multi-frame editing and enable undo',
             '请停止播放、关闭多帧编辑并启用撤销')
    _require(all(writable(item) for item in (ctx.scene, obj, data)) and
             data.users - int(data.use_fake_user) == 1 and tuple(ctx.objects_in_mode) == (obj,) and
             not obj.hide_select and obj.visible_get(view_layer=ctx.view_layer, viewport=view) and
             not camera_hidden(ctx, obj),
             'Edit one visible local Grease Pencil object with single-user data',
             '请编辑一个本地可见、数据独享的蜡笔物体')
    layer = data.layers.active
    _require(layer and not data.layer_groups and
             not layer.hide and not layer.lock and not layer.lock_frame and layer.opacity > 0 and
             not layer.viewlayer_render and not (layer.use_masks and layer.mask_layers) and
             all(item == layer or item.lock or item.hide for item in data.layers),
             'Use one visible editable layer without groups, masks or frame locks',
             '请只保留一个可编辑的可见层，勿使用层组、遮罩或帧锁定')
    frame = layer.current_frame()
    drawing = frame.drawing if frame else None
    _require(drawing and drawing.user_count == 1 and frame.frame_number == ctx.scene.frame_current,
             'Go to a single-user drawing keyframe', '请转到未共享图画的关键帧')
    if suffix == _SEPARATE:
        collection = ctx.collection
        _require(len(data.layers) == 1 and len(layer.frames) == 1 and
                 not layer.parent and not layer.mask_layers and not obj.parent and
                 not obj.constraints and not obj.modifiers and not obj.shader_effects and
                 not obj.animation_data and not data.animation_data and not obj.is_instancer and
                 not view.local_view and not view.use_local_collections and
                 collection and writable(collection) and not collection.hide_select and
                 ctx.view_layer.active_layer_collection.visible_get() and
                 tuple(obj.users_collection) == (collection,) and tuple(obj.users_scene) == (ctx.scene,) and
                 all(slot.link == 'DATA' for slot in obj.material_slots),
                 'Separate requires one static layer and frame in the active local collection',
                 '分离仅支持当前本地集合内的单层单帧静态蜡笔物体')

    # The three menu rows share one current-drawing scan. Never retain RNA across snapshots.
    key = 'generate.strokes'
    if cache is not None and key in cache:
        result = cache[key]
    else:
        try:
            result = _selection(drawing, obj.material_slots)
        except ValueError as exc:
            result = str(exc)
        if cache is not None:
            cache[key] = result
    if isinstance(result, str):
        raise ValueError(result)
    _require(suffix != _SIMPLIFY or result,
             'Simplify needs open polylines with intermediate points',
             '简化仅支持开放折线，至少有一条含中间点')


def _selection(drawing, slots):
    # Separate reads selected points, even on locked materials. Require whole editable strokes.
    from array import array
    selection = drawing.attributes.get('.selection')
    _require(selection is None or (selection.domain == 'CURVE' and selection.data_type == 'BOOLEAN'),
             'Reselect whole strokes in Stroke mode', '请在笔画模式重新选择完整笔画')
    n = len(drawing.curve_offsets) - 1
    _require(n > 0, 'Select strokes with editable points', '请选择含可编辑点的笔画')
    selected = None
    if selection is not None:
        selected = bytearray(n)
        selection.data.foreach_get('value', memoryview(selected).cast('?'))
        _require(any(selected), 'Select whole strokes', '请选择完整的笔画')

    def values(name, dtype, code, default):
        a = drawing.attributes.get(name)
        if a is None:
            return array(code, [default]) * n
        _require(a.domain == 'CURVE' and a.data_type == dtype,
                 'Unexpected stroke attribute domain', '笔画属性类型或作用域不匹配')
        buf = array(code, [0]) * n
        a.data.foreach_get('value', memoryview(buf).cast('?') if dtype == 'BOOLEAN' else buf)
        return buf

    offsets = array('i', [0]) * (n + 1)
    drawing.curve_offsets.foreach_get('value', offsets)
    materials = values('material_index', 'INT', 'i', 0)
    hidden = values('hide_stroke', 'BOOLEAN', 'b', 0)
    cyclic = values('cyclic', 'BOOLEAN', 'b', 0)
    types = values('curve_type', 'INT8', 'b', 0)
    checked = set()
    open_paths, removable = True, False
    for i in range(n):
        if selected is not None and not selected[i]:
            continue
        slot = materials[i]
        _require(not hidden[i], 'Deselect hidden strokes', '请取消选择隐藏笔画')
        if slot not in checked:
            mat = slots[slot].material if 0 <= slot < len(slots) else None
            style = mat.grease_pencil if mat else None
            _require((not slots and slot == 0) or
                     (style and not style.hide and not style.lock and style.show_stroke and style.color[3] > 0),
                     'Deselect strokes with locked or unavailable materials', '请取消选择材质锁定或不可用的笔画')
            checked.add(slot)
        count = offsets[i + 1] - offsets[i]
        _require(count >= 2, 'Select paths with at least two points', '请选择至少含两点的笔画')
        open_paths &= types[i] == 1 and not cyclic[i]
        removable |= count > 2
    return open_paths and removable


def available(context, suffix, *, cache=None):
    import bpy

    if suffix not in SUPPORTED:
        return False, 'Unsupported Grease Pencil command'
    try:
        _scope(context, suffix, cache)
        if getattr(bpy.ops.grease_pencil, _ACTIONS[suffix][0]).poll():
            return True, ''
    except ValueError as exc:
        return False, str(exc)
    except _ERRORS:
        pass
    return False, ('当前无法编辑蜡笔笔画' if bpy.app.translations.locale.startswith('zh')
                   else 'Grease Pencil editing is unavailable here')


def run(context, suffix, *, cache=None):
    import bpy

    if not available(context, suffix, cache=cache)[0]:
        return {'CANCELLED'}
    name, properties = _ACTIONS[suffix]
    return getattr(bpy.ops.grease_pencil, name)('EXEC_DEFAULT', True, **properties)
