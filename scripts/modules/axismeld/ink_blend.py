# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-shot numeric blending of loaded GP Draw assets into a local brush."""

from math import isclose, isfinite

import bpy
from bpy.props import EnumProperty, FloatProperty, StringProperty

from . import generate_draw, menubar_runtime
from .custom_axis import text


_KEY = 'preset_blending'
_OPTIONS = _KEY + '.options'
SUPPORTED = frozenset((_KEY, _OPTIONS))
_ERRORS = generate_draw._ERRORS + (LookupError, ArithmeticError)
_DRAW = 'Activate a Grease Pencil Draw brush asset'
_PAIR = 'Load another Grease Pencil Draw asset using the same size unit first'


def _identity(item):
    return (item.session_uid, item.name, item.library.session_uid if item.library else 0,
            item.library.name if item.library else '') if item else ()


def _record(context, brush):
    if (not brush or not brush.asset_data or brush.is_missing or brush.is_evaluated or
            brush.override_library or not brush.use_paint_grease_pencil or
            brush.gpencil_brush_type != 'DRAW' or not brush.gpencil_settings):
        return None
    gp = brush.gpencil_settings
    unified = context.tool_settings.gpencil_paint.unified_paint_settings
    size = unified if brush.use_unified_size else brush
    opacity = unified if brush.use_unified_strength else brush
    unit = size.use_locked_size
    values = (size.unprojected_size if unit == 'SCENE' else size.size,
              gp.active_smooth_factor, gp.pen_smooth_factor, gp.pen_smooth_steps, opacity.strength)
    if (unit not in {'VIEW', 'SCENE'} or not all(map(isfinite, values)) or values[0] <= 0 or
            not 0 <= values[1] <= 1 or not 0 <= values[2] <= 2 or
            not 0 <= values[3] <= 100 or not 0 <= values[4] <= 10):
        return None
    return (_identity(brush), unit, values, brush.use_unified_size, brush.use_unified_strength,
            brush.has_unsaved_changes, _identity(gp.material), _identity(brush.texture),
            _identity(brush.mask_texture), brush.size, brush.unprojected_size)


def _sources(ctx):
    from .hotbox_generate import _view

    if (not _view(ctx) or not generate_draw.available(ctx, 'template_brush_settings')[0] or
            not generate_draw._drawing(ctx)):
        raise ValueError(_DRAW)
    active = generate_draw._brush(ctx)
    origin = _record(ctx, active)
    if not origin or not isfinite(active.unprojected_size) or active.size < 1:
        raise ValueError(_DRAW)
    return origin


def _choices(ctx, origin):
    for brush in bpy.data.brushes:
        if brush.session_uid != origin[0][0]:
            row = _record(ctx, brush)
            if row and row[1] == origin[1]:
                yield row


def available(context, suffix, *, cache=None):
    if suffix.removeprefix('generate.') not in SUPPORTED:
        return False, _DRAW
    try:
        origin = _sources(context)
        if next(_choices(context, origin), None) is None:
            return False, _PAIR
        return True, ''
    except _ERRORS:
        return False, _DRAW


def target(context, suffix, *, cache=None):
    from .hotbox_generate import _target

    try:
        key = suffix.removeprefix('generate.')
        if key in SUPPORTED:
            return (key, menubar_runtime.source_token(context), _target(context), _sources(context))
    except _ERRORS:
        pass
    return None


def _mix(a, b, shape, strength):
    if a[1] != b[1] or not all(0 <= w <= 1 for w in (shape, strength)):
        raise ValueError
    result = []
    for i, (x, y) in enumerate(zip(a[2], b[2])):
        value = x + (y - x) * (strength if i == 4 else shape)
        if i == 3 or (i == 0 and a[1] == 'VIEW'):
            value = int(value + 0.5)
        result.append(value)
    return tuple(result)


def _used():
    return {b.name for b in bpy.data.brushes if not b.library}


def _default_name():
    names = _used()
    for number in range(1, len(names) + 2):
        candidate = f'Ink Blend {number}'
        if candidate not in names:
            return candidate


def _valid(name):
    return (name and name == name.strip() and len(name.encode('utf-8')) <= 63 and
            not any(ord(c) < 32 or c in '/\\' for c in name) and name not in _used())


def _create(ctx, name, a, values):
    if not _valid(name):
        raise ValueError
    source = generate_draw._brush(ctx)
    brush = source.copy()
    if not brush or brush == source:
        raise ValueError
    try:
        if (brush.library or brush.override_library or not brush.is_editable or
                not brush.gpencil_settings or brush.gpencil_settings == source.gpencil_settings):
            raise ValueError
        brush.name = name
        brush.use_unified_size = False
        brush.use_unified_strength = False
        brush.use_locked_size = a[1]
        if a[1] == 'SCENE':
            brush.unprojected_size = values[0]
        else:
            brush.size = values[0]
        gp = brush.gpencil_settings
        gp.active_smooth_factor, gp.pen_smooth_factor, gp.pen_smooth_steps = values[1:4]
        brush.strength = values[4]
        if not brush.asset_data:
            brush.asset_mark()
        brush.use_fake_user = True
        output = _record(ctx, brush)
        if (not output or brush.name != name or not brush.use_fake_user or
                output[1] != a[1] or output[3] or output[4] or
                not all(isclose(x, y, rel_tol=1e-5, abs_tol=1e-7) for x, y in zip(output[2], values))):
            raise ValueError
    except Exception:
        bpy.data.brushes.remove(brush, do_unlink=True)
        raise


def _items(self, _context):
    # Keep string references on the operator while the enum popup is in use.
    return getattr(self, '_items_cache', ())


class GREASE_PENCIL_OT_axismeld_ink_blend(bpy.types.Operator):
    bl_idname = 'grease_pencil.axismeld_ink_blend'
    bl_label = 'Blend Grease Pencil Brush Copy'
    # ID_BR is excluded from memfile undo. Never promise an undo step for this operation.
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    other: EnumProperty(items=_items, options={'SKIP_SAVE'})
    name: StringProperty(options={'SKIP_SAVE'})
    shape: FloatProperty(min=0, max=1, default=0.5, subtype='FACTOR', options={'SKIP_SAVE'})
    strength: FloatProperty(min=0, max=1, default=0.5, subtype='FACTOR', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._stamp = target(context, self.command)
        if not self._stamp or not self._stamp[1] or context.window.modal_operators:
            return {'CANCELLED'}
        try:
            rows = sorted(_choices(context, self._stamp[-1]), key=lambda r: (r[0][1].casefold(), r[0][0]))
            if not rows:
                return {'CANCELLED'}
            self._rows = {str(r[0][0]): r for r in rows}
            local = text(context, 'Current File', '当前文件')
            self._items_cache = tuple((key, f'{r[0][1]} · {r[0][3] or local} · {key}', '', i)
                                      for i, (key, r) in enumerate(self._rows.items()))
            self.other = self._items_cache[0][0]
            self.name = _default_name()
            self.shape = self.strength = 0.5
            return context.window_manager.invoke_props_dialog(
                self, width=510, cancel_default=True, title=text(context, self.bl_label, '混合蜡笔笔刷副本'),
                confirm_text=text(context, 'Create Local Asset', '创建本地资产'), translate=False)
        except _ERRORS:
            return {'CANCELLED'}

    def _result(self):
        a, b = self._stamp[-1], self._rows[self.other]
        weights = (self.shape, self.strength) if self._stamp[0] == _OPTIONS else (0.5, 0.5)
        return a, b, _mix(a, b, *weights)

    def draw(self, context):
        ui = self.layout
        a, b, values = self._result()
        ui.label(text='A · ' + a[0][1], icon='BRUSH_DATA', translate=False)
        ui.prop(self, 'other', text='B', translate=False)
        if self._stamp[0] == _OPTIONS:
            ui.prop(self, 'shape', text=text(context, 'Size and Smoothing from B', 'B 的尺寸和平滑权重'),
                    slider=True, translate=False)
            ui.prop(self, 'strength', text=text(context, 'Strength from B', 'B 的强度权重'),
                    slider=True, translate=False)
        else:
            ui.label(text='50% A + 50% B', translate=False)
        size = (('Diameter (px)', '直径（像素）') if a[1] == 'VIEW' else ('Diameter (BU)', '直径（Blender 单位）'))
        fields = (size, ('Active Smooth', '绘制平滑'), ('Smooth', '笔后平滑'),
                  ('Iterations', '迭代次数'), ('Strength', '强度'))
        table = ui.box().column(align=True)
        for cells in [('', 'A', 'B', text(context, 'Result', '结果'))] + [
                (text(context, *label), f'{x:.5g}', f'{y:.5g}', f'{z:.5g}')
                for label, x, y, z in zip(fields, a[2], b[2], values)]:
            row = table.row(align=True)
            for cell in cells:
                row.label(text=cell, translate=False)
        ui.label(text=text(context, 'Copy uses its own size and strength. Other settings come from A.',
                           '副本独立使用尺寸与强度，其余设置沿用 A。'), translate=False)
        ui.prop(self, 'name', text=text(context, 'New Asset', '新资产'), translate=False)
        if not _valid(self.name):
            ui.label(text=text(context, 'Use a unique local name up to 63 UTF-8 bytes without slashes.',
                               '请使用未占用的本地名称，限 63 个 UTF-8 字节，不含斜杠。'), icon='ERROR', translate=False)
        ui.label(text=text(context, 'Find by name in Asset Browser > Current File. Save the blend to keep it.',
                           '在资产浏览器 → 当前文件中按名称查找。保存工程后保留。'), translate=False)
        ui.label(text=text(context, 'No automatic switch or external save. Cannot undo with Ctrl+Z.',
                           '不自动切换，不写外部库。无法通过 Ctrl+Z 撤销。'), icon='ERROR', translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        source = menubar_runtime._from_token(context, stamp[1], True) if stamp else None
        if not source or self.command != stamp[0]:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                a, b, result = self._result()
                if (target(ctx, self.command) != stamp or
                        next((r for r in _choices(ctx, a) if r[0][0] == b[0][0]), None) != b):
                    raise ValueError
                _create(ctx, self.name, a, result)
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'Brush, name or source changed, or copy failed.',
                                          '笔刷、名称或来源已变化，或副本创建失败。'))
            return {'CANCELLED'}
        self.report({'INFO'}, text(context, 'Asset Browser > Current File · ', '资产浏览器 → 当前文件 · ') + self.name)
        return {'FINISHED'}


def run(context, suffix, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    stamp = target(context, suffix)
    if not stamp:
        return {'CANCELLED'}

    def open_dialog(ctx, _token):
        if target(ctx, suffix) != stamp:
            return {'CANCELLED'}
        return bpy.ops.grease_pencil.axismeld_ink_blend('INVOKE_DEFAULT', False, command=stamp[0])

    return _after_hotbox_release(context, open_dialog, defer=True)


classes = (GREASE_PENCIL_OT_axismeld_ink_blend,)
