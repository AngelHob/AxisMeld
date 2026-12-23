# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only inspection of stored numeric attributes on the captured active mesh."""

import math

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import popup_choices
from .context_attributes import _target


DISTRIBUTION = 'context.attribute_distribution'
VALUES = 'context.attribute_values'
COMMANDS = frozenset({DISTRIBUTION, VALUES})
_DOMAINS = {'POINT': 'vertices', 'EDGE': 'edges', 'FACE': 'polygons', 'CORNER': 'loops'}
_FIELDS = {'BOOLEAN': '1', 'INT': '1', 'FLOAT': '1', 'FLOAT_VECTOR': 'XYZ',
           'FLOAT_COLOR': 'RGBA', 'BYTE_COLOR': 'RGBA'}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _source(context):
    obj = _target(context)
    if (not obj or obj.type != 'MESH' or obj.hide_select or obj.data.is_editmode or
            not hasattr(obj.data, 'axismeld_attribute_samples')):
        return None
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.space_data.as_pointer(), context.scene.session_uid, context.view_layer.as_pointer(),
            obj.session_uid, obj.data.session_uid)


def _layers(mesh):
    for attr in mesh.attributes:
        kind, domain = attr.data_type, attr.domain
        if (kind not in _FIELDS or domain not in _DOMAINS or
                (domain == 'CORNER' and kind not in {'FLOAT_COLOR', 'BYTE_COLOR'}) or
                attr.is_internal or attr.is_required or attr.name.startswith('.')):
            continue
        count = len(getattr(mesh, _DOMAINS[domain]))
        if count:
            yield attr.name, domain, kind, count


def available(context, command, *, cache=None):
    try:
        if command in COMMANDS and _source(context):
            if next(_layers(context.active_object.data), None):
                return True, ''
            return False, 'No supported public numeric mesh attributes'
    except _ERRORS:
        pass
    return False, 'Right-click the selected active mesh in Object Mode'


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.ui.axismeld_inspect_attribute('INVOKE_DEFAULT', False, histogram=command == DISTRIBUTION)


def _number(value):
    return str(value) if isinstance(value, int) else format(value, '.9g')


def _distribution(layout, context, values, total):
    from bl_ui.space_axismeld_layout import _t

    finite = [v for v in values if math.isfinite(v)]
    summary = _t(context, 'Samples', '样本') + f'  {len(values)} / {total}'
    if len(finite) != len(values):
        summary += _t(context, '    Non-finite ', '    非有限值 ') + str(len(values) - len(finite))
    layout.label(text=summary, translate=False)
    if not finite:
        return
    low, high = min(finite), max(finite)
    layout.label(text=_t(context, 'Sample range', '样本范围') + f'  {_number(low)} – {_number(high)}',
                 translate=False)
    bins = [0] * (1 if low == high else 8)
    for value in finite:
        index = 0 if low == high else min(7, int(8 * (value - low) / (high - low)))
        bins[index] += 1
    for i, count in enumerate(bins):
        lower = low + (high - low) * i / len(bins)
        upper = low + (high - low) * (i + 1) / len(bins)
        end = ']' if i == len(bins) - 1 else ')'
        row = layout.row(align=True)
        row.label(text=f'[{_number(lower)}, {_number(upper)}{end}', translate=False)
        row.progress(factor=count / len(finite), text=str(count), translate=False)


class UI_OT_axismeld_inspect_attribute(bpy.types.Operator):
    bl_idname = 'ui.axismeld_inspect_attribute'
    bl_label = 'Inspect Mesh Attribute'
    bl_options = {'INTERNAL'}

    histogram: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    layer: EnumProperty(items=popup_choices.items('layer'), options={'SKIP_SAVE'})
    component: EnumProperty(items=(('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', ''), ('W', 'W', '')),
                            options={'SKIP_SAVE'})
    start: IntProperty(min=0, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        from bl_ui.space_axismeld_layout import _t

        self._owner = _source(context)
        if not self._owner:
            return {'CANCELLED'}
        self._layers = tuple(_layers(context.active_object.data))
        if not self._layers:
            return {'CANCELLED'}
        self._choices = tuple((str(i), name, f'{domain} · {kind}', i)
                              for i, (name, domain, kind, _) in enumerate(self._layers))
        popup_choices.bind(self, layer=self._choices)
        self.layer = '0'
        title = (_t(context, 'Attribute Sample Distribution', '属性抽样分布') if self.histogram else
                 _t(context, 'Browse Attribute Values', '查看属性值'))
        return context.window_manager.invoke_props_dialog(
            self, width=490, title=title, confirm_text=_t(context, 'Close', '关闭'), translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t

        layout = self.layout
        try:
            if self._owner == _source(context):
                obj = context.active_object
                if self._layers == tuple(_layers(obj.data)):
                    self._draw_values(context, obj)
                    return
        except _ERRORS:
            pass
        layout.label(text=_t(context, 'Object or attributes changed. Reopen the menu',
                             '物体或属性已变化，请重新打开菜单'), icon='INFO', translate=False)

    def _draw_values(self, context, obj):
        from bl_ui.space_axismeld_layout import _t

        layout = self.layout
        layout.label(text=obj.name + _t(context, ' · Original mesh · Read only', ' · 原始网格 · 只读'),
                     icon='MESH_DATA', translate=False)
        layout.prop(self, 'layer', text=_t(context, 'Attribute', '属性'), translate=False)
        name, domain, kind, total = self._layers[int(self.layer)]
        fields = _FIELDS[kind]
        width = len(fields)
        detail = f'{domain} · {kind} · {total}'
        if width > 1:
            detail += ' · ' + fields
        if kind == 'BYTE_COLOR':
            detail += _t(context, ' (raw 0–255)', '（原始字节 0–255）')
        elif kind == 'FLOAT_COLOR':
            detail += _t(context, ' (linear)', '（线性）')
        layout.label(text=detail, translate=False)
        if self.histogram:
            start, count = -1, min(total, 128)
        else:
            layout.prop(self, 'start', text=_t(context, 'First index (0-based)', '起始编号（从 0 开始）'),
                        translate=False)
            start = self.start
            if start >= total:
                layout.label(text=_t(context, 'Last index ', '最大编号 ') + str(total - 1), translate=False)
                return
            count = min(total - start, 8)
        integers, floats = obj.data.axismeld_attribute_samples(name, start=start, count=count)
        values = integers or floats
        if not values or len(values) != width * count:
            layout.label(text=_t(context, 'Samples unavailable', '无法读取样本'), translate=False)
            return
        if self.histogram:
            component = 'XYZW'.index(self.component)
            if width > 1:
                row = layout.row(align=True)
                for key, label in zip('XYZW', fields):
                    row.prop_enum(self, 'component', key, text=label, translate=False)
                if component >= width:
                    layout.label(text=_t(context, 'Choose a component', '请选择分量'), translate=False)
                    return
            else:
                component = 0
            _distribution(layout, context, values[component::width], total)
        else:
            for i in range(count):
                sample = values[i * width:(i + 1) * width]
                text = '   '.join(map(_number, sample))
                layout.label(text=f'[{start + i}]    {text}', translate=False)

    def execute(self, context):
        return {'FINISHED'}


classes = (UI_OT_axismeld_inspect_attribute,)
