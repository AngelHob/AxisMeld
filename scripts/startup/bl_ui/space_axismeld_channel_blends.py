# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compact object shape inputs. No active key or selection changes."""

from itertools import islice

from .space_axismeld_channel_shape import single_selected
from .space_axismeld_layout import _t


_SIZE = 12


def _editable(context, obj, keys):
    return (context.mode == 'OBJECT' and obj.mode == 'OBJECT' and not obj.show_only_shape_key and
            not context.screen.is_animation_playing and not context.window_manager.is_interface_locked and
            obj.data.users == 1 and keys.users <= 1 and
            all(item.is_editable and not item.library and not item.override_library and not item.is_evaluated
                for item in (obj, obj.data, keys)) and single_selected(context, obj))


def _field(layout, target, prop, label, editable, *, muted=False):
    row = layout.row(align=True)
    row.use_property_split = False
    row.use_property_decorate = False
    row.enabled = editable and not muted and not target.is_property_readonly(prop)
    # Keep native animation indicators, but do not drag-edit neighboring values.
    row.context_string_set('axismeld_pinned_attribute', '1')
    if muted:
        row.label(text='', icon='HIDE_ON')
    row.prop(target, prop, text=label, translate=False, slider=prop == 'value')
    row.prop_decorator(target, prop)


def draw(layout, context, obj):
    if (not obj or obj != context.active_object or obj != context.view_layer.objects.active or
            obj.type not in {'MESH', 'CURVE', 'SURFACE', 'LATTICE'}):
        return
    keys = getattr(obj.data, 'shape_keys', None)
    if keys is None or not obj.select_get(view_layer=context.view_layer):
        return

    header, body = layout.panel('AXISMELD_PT_channel_blends', default_closed=True)
    header.label(text=_t(context, 'Inputs · Blend Shapes', '输入 · 形态键'),
                 icon='SHAPEKEY_DATA', translate=False)
    if body is None:
        return
    editable = _editable(context, obj, keys)
    if not editable:
        body.label(text=_t(context, 'Read only', '只读'), translate=False, icon='LOCKED')
    if not keys.use_relative:
        _field(body, keys, 'eval_time', _t(context, 'Evaluation Time', '求值时间'), editable)
        return

    basis = keys.reference_key
    targets = (item for item in keys.key_blocks if item != basis)
    first = next(targets, None)
    if first is None:
        body.label(text=_t(context, 'Basis only', '仅有基形'), translate=False)
        return

    # As for the modifier stack, access only expanded chunks and one more item.
    offset = 0
    while first is not None:
        col = body.column(align=True)
        for item in (first, *islice(targets, _SIZE - 1)):
            _field(col, item, 'value', item.name, editable, muted=item.mute)
        first = next(targets, None)
        if first is None:
            break
        offset += _SIZE
        header, body = layout.panel(f'AXISMELD_PT_channel_blends_{offset}', default_closed=True)
        header.label(text=_t(context, f'Blend Shapes from {offset + 1}', f'形态键（从第 {offset + 1} 项起）'),
                     translate=False, icon='SHAPEKEY_DATA')
        if body is None:
            break
