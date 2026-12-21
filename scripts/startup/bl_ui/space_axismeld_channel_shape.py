# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Small, native data fields below the Channel Box shape title."""

from .space_axismeld_channel_host import source_view
from .space_axismeld_layout import _t


_TYPES = {'CAMERA', 'LIGHT', 'CURVE', 'FONT', 'SURFACE', 'META'}


def available(context, obj):
    return bool(obj and obj.type in _TYPES and obj.data and
                obj == context.active_object and obj == context.view_layer.objects.active and
                obj.select_get(view_layer=context.view_layer) and
                (obj.type != 'LIGHT' or context.engine in {'BLENDER_EEVEE', 'CYCLES'}))


def _fields(context, obj):
    data = obj.data
    if obj.type == 'CAMERA':
        # angle is derived and cannot be keyed, even when the AE uses FOV.
        if data.type == 'PERSP':
            yield 'lens', 'Lens (mm)', '焦距 (mm)'
        elif data.type == 'ORTHO':
            yield 'ortho_scale', 'Ortho Scale', '正交比例'
        yield 'clip_start', 'Clip Start', '近裁剪'
        yield 'clip_end', 'Clip End', '远裁剪'
    elif obj.type == 'LIGHT':
        portal = (data.type == 'AREA' and context.engine == 'CYCLES' and
                  getattr(getattr(data, 'cycles', None), 'is_portal', False))
        if data.type == 'SUN':
            yield 'energy', 'Strength', '强度'
            yield 'angle', 'Angle', '角度'
        elif not portal:
            yield 'energy', 'Power', '功率'
        if data.type in {'POINT', 'SPOT'}:
            yield 'shadow_soft_size', 'Radius', '半径'
            if data.type == 'SPOT':
                yield 'spot_size', 'Angle', '锥角'
                yield 'spot_blend', 'Blend', '混合'
        elif data.type == 'AREA':
            if data.shape in {'RECTANGLE', 'ELLIPSE'}:
                yield 'size', 'Size X', '尺寸 X'
                yield 'size_y', 'Size Y', '尺寸 Y'
            else:
                yield 'size', 'Size', '尺寸'
    elif obj.type in {'CURVE', 'FONT'}:
        if obj.type == 'FONT':
            yield 'size', 'Size', '字号'
            yield 'space_character', 'Spacing', '字距'
        else:
            yield 'offset', 'Offset', '偏移'
        if data.bevel_mode != 'OBJECT':
            yield 'extrude', 'Extrude', '挤出'
            yield 'bevel_depth', 'Bevel Depth', '倒角深度'
    elif obj.type == 'SURFACE':
        yield 'resolution_u', 'Preview U', '预览 U'
        yield 'resolution_v', 'Preview V', '预览 V'
    elif obj.type == 'META':
        yield 'threshold', 'Threshold', '阈值'
        yield 'resolution', 'View Size', '视口尺寸'


def single_selected(context, obj):
    with source_view(context) as area:
        return bool(area and context.active_object == obj and tuple(context.selected_objects) == (obj,))


def _editable(context, obj):
    # Metaball updates also copy settings to other members of the family.
    return (obj.type not in {'META', 'SURFACE'} and context.mode == 'OBJECT' and obj.mode == 'OBJECT' and
            context.screen and not context.screen.is_animation_playing and
            not context.window_manager.is_interface_locked and obj.data.users == 1 and
            all(item.is_editable and not item.library and not item.override_library and not item.is_evaluated
                for item in (obj, obj.data)) and single_selected(context, obj) and
            not getattr(obj.data.animation_data, 'use_tweak_mode', False))


def draw(layout, context, obj):
    if not available(context, obj):
        return
    data = obj.data
    editable = _editable(context, obj)
    if not editable:
        if data.users - int(data.use_fake_user) > 1:
            label = _t(context, 'Shared · Read only', '共享数据 · 只读')
        elif obj.type == 'META':
            label = _t(context, 'Family · Read only', '同族设置 · 只读')
        else:
            label = _t(context, 'Read only', '只读')
        layout.label(text=label, icon='LOCKED', translate=False)

    drivers = getattr(data.animation_data, 'drivers', None)
    col = layout.column(align=True)
    for name, en, zh in _fields(context, obj):
        prop = data.bl_rna.properties.get(name)
        if not prop or prop.type not in {'FLOAT', 'INT'} or prop.is_array:
            continue
        row = col.row(align=True)
        row.use_property_split = False
        row.use_property_decorate = False
        row.context_string_set('axismeld_pinned_attribute', '1')
        row.enabled = bool(editable and prop.is_animatable and not data.is_property_readonly(name) and
                           (drivers is None or drivers.find(name, index=0) is None))
        row.prop(data, name, text=_t(context, en, zh), translate=False)
        if prop.is_animatable:
            row.prop_decorator(data, name)
