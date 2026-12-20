# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate: transfer the active Grease Pencil material slot, never brush history."""

from array import array

from .generate_strokes import _ERRORS, _require, _scope

GET = 'get_settings_from_selected_stroke'
APPLY = 'apply_settings_to_selected_strokes'
SUPPORTED = frozenset({GET, APPLY})
classes = ()


def _indices(drawing):
    n = len(drawing.curve_offsets) - 1

    def values(name):
        attr = drawing.attributes.get(name)
        if attr is None:
            return None
        _require(attr.domain == 'CURVE' and attr.data_type == 'INT',
                 'Unexpected stroke attribute domain', '笔画属性类型或作用域不匹配')
        data = array('i', [0]) * n
        attr.data.foreach_get('value', data)
        return data

    # _scope has already checked selection domain, slot bounds, locks and hidden strokes.
    attr = drawing.attributes.get('.selection')
    selected = bytearray(n)
    if attr is not None:
        attr.data.foreach_get('value', memoryview(selected).cast('?'))
    materials = values('material_index')
    fills = values('fill_id')
    chosen = []
    inside, outside = set(), set()
    for i in range(n):
        take = attr is None or selected[i]
        if take:
            chosen.append((i, materials[i] if materials is not None else 0))
        if fills is not None and fills[i]:
            (inside if take else outside).add(fills[i])
    return tuple(chosen), inside.isdisjoint(outside)


def _source(context, suffix, cache):
    from .hotbox_generate import _view

    _require(suffix in SUPPORTED and _view(context),
             'Stop playback and use the original Maya viewport', '请停止播放并使用原 Maya 视区')
    _scope(context, suffix, cache)
    obj = context.active_object
    slots = obj.material_slots
    _require(len(slots) > 0, 'Use a Grease Pencil material slot', '请使用蜡笔材质槽')
    layer = obj.data.layers.active
    frame = layer.current_frame()
    drawing = frame.drawing
    tag = ('generate.materials', drawing.as_pointer())
    if tag not in cache:
        cache[tag] = _indices(drawing)
    chosen, whole_fills = cache[tag]
    active = obj.active_material_index
    if suffix == GET:
        _require(len(chosen) == 1, 'Select exactly one stroke', '请只选择一条笔画')
        _require(not obj.is_property_readonly('active_material_index'),
                 'The active material slot is read-only', '活动材质槽为只读')
        _require(chosen[0][1] != active, 'This material slot is already active', '该材质槽已激活')
    else:
        mat = slots[active].material if 0 <= active < len(slots) else None
        style = mat.grease_pencil if mat else None
        _require(style and not style.hide and not style.lock and style.show_stroke and style.color[3] > 0,
                 'Choose a visible unlocked Grease Pencil stroke material', '请选择可见且未锁定的蜡笔笔画材质')
        # Native selection expands to every contour of each selected non-zero fill ID.
        _require(whole_fills, 'Select all strokes of each affected fill', '请选全每个相关填充的笔画')
        _require(any(index != active for _, index in chosen),
                 'Selected strokes already use this slot', '所选笔画已使用该材质槽')

    indices = {index for _, index in chosen}
    if 0 <= active < len(slots):
        indices.add(active)
    identities = tuple((i, slots[i].material.session_uid if slots[i].material else 0)
                       for i in sorted(indices))
    return (suffix, obj.session_uid, obj.data.session_uid, layer.as_pointer(),
            frame.frame_number, drawing.as_pointer(), active, identities, chosen)


def _operator(suffix):
    import bpy
    gp = bpy.ops.grease_pencil
    return gp.set_active_material if suffix == GET else gp.stroke_material_set


def available(context, command, *, cache=None):
    try:
        suffix = command.removeprefix('generate.')
        _source(context, suffix, {} if cache is None else cache)
        if _operator(suffix).poll():
            return True, ''
    except ValueError as exc:
        return False, str(exc)
    except _ERRORS:
        pass
    return False, 'Grease Pencil editing is unavailable here'


def target(context, command, *, cache=None):
    try:
        return _source(context, command.removeprefix('generate.'), {} if cache is None else cache)
    except _ERRORS:
        return None


def run(context, command, *, cache=None):
    # Do not reuse the menu's selection cache or address a stroke by an earlier index.
    if not available(context, command)[0]:
        return {'CANCELLED'}
    suffix = command.removeprefix('generate.')
    kwargs = {} if suffix == GET else {'material': ''}
    try:
        return _operator(suffix)('EXEC_DEFAULT', True, **kwargs)
    except _ERRORS:
        return {'CANCELLED'}
