# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Channel Box input disclosure in the R3 private window."""
import bpy
import numpy as np
from bl_ui import space_axismeld_dock as dock
from axismeld_r4_channel_cases import _divider, _panel_image


def _inputs(api):
    ctx, win = bpy.context, api['win']
    area, _ = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    assert side.active_panel_category == 'Channel Box' and side.width > 160
    layer = win.view_layer
    with api['view']():
        previous = tuple(ctx.selected_objects)
        active = ctx.active_object
        assert ctx.mode == 'OBJECT'
        assert bpy.ops.mesh.primitive_cube_add(enter_editmode=False) == {'FINISHED'}
        obj = ctx.active_object
        data = obj.data
        other = bpy.data.objects.new('Other inputs', data)
        ctx.collection.objects.link(other)
        layer.update()
        key = dock._attribute_view(ctx)
    name = 'Input bevel ' + 'Long ' * 7
    other.modifiers.new(name, 'BEVEL')
    old = dock._input_rows.get(key)

    def tabs():
        return [(s.as_pointer(), s.context, s.use_pin_id, s.pin_id, s.search_filter)
                for a in win.screen.areas if a.type == 'PROPERTIES' for s in (a.spaces.active,)]

    def settle():
        api['put']('MOUSEMOVE', 'NOTHING')
        area.tag_redraw()
        yield from api['wait'](7)

    def image(tag):
        return _panel_image(api, side, 'inputs-' + tag)

    def inserted_row(before, after, top):
        # Transform Drivers shifts down when the stack appears or expands. Image
        # rows run bottom-up, so isolate the topmost changed icon/text band.
        y0 = _divider(before) + 8
        assert _divider(after) + 8 == y0
        diff = np.abs(after[y0:top, 10:-65] - before[y0:top, 10:-65]).max(axis=2)
        pixels = np.where((diff > .08).sum(axis=1) >= 6)[0]
        assert len(pixels) >= 3, (y0, top, pixels)
        band = pixels[pixels > pixels[-1] - round(16 * ctx.preferences.system.ui_scale)]
        assert len(band) >= 3, (y0, top, pixels)
        return side.x + 44, side.y + y0 + int((band[0] + band[-1]) // 2)

    try:
        yield from settle()
        start = image('empty')
        pins = tabs()
        mod = obj.modifiers.new(name, 'BEVEL')
        mod.offset_type = 'PERCENT'
        second = obj.modifiers.new('Other', 'SMOOTH')
        obj.modifiers.active = second
        assert dock._input_fields(mod) == ('width_pct', 'segments')
        yield from settle()
        closed = image('closed')
        header = inserted_row(start, closed, side.height - 48)
        yield from api['tap']('LEFTMOUSE', header)
        yield from settle()
        stack = image('stack')
        row = inserted_row(closed, stack, header[1] - side.y - round(10 * ctx.preferences.system.ui_scale))
        with ctx.temp_override(window=win, area=area, region=side):
            token = dock._input_token(ctx, obj, 0, mod)
        yield from api['tap']('LEFTMOUSE', row)
        yield from settle()
        assert dock._input_rows.get(key) == token, (header, row, dock._input_rows.get(key))
        details = image('expanded')
        assert _divider(details) == _divider(start)
        assert np.count_nonzero(np.abs(details - stack) > .06) > 180
        assert obj.modifiers.active == second and mod.show_viewport and mod.show_render
        assert layer.objects.active == obj and tabs() == pins
        yield from api['tap']('LEFTMOUSE', row)
        yield from settle()
        assert key not in dock._input_rows
        yield from api['tap']('LEFTMOUSE', header)
        with ctx.temp_override(window=win, area=area, region=side):
            def stale():
                assert bpy.ops.ui.axismeld_channel_input(index=0, token=token) == {'CANCELLED'}
                assert key not in dock._input_rows
            obj.select_set(False)
            other.select_set(True)
            layer.objects.active = other
            stale()
            other.select_set(False)
            obj.select_set(True)
            layer.objects.active = obj
            replacement = obj.modifiers.new('Replacement', 'BEVEL')
            obj.modifiers.remove(mod)
            obj.modifiers.move(1, 0)
            replacement.name = name
            stale()
    finally:
        dock._input_rows.pop(key, None)
        if old is not None:
            dock._input_rows[key] = old
        for item in (other, obj):
            bpy.data.objects.remove(item, do_unlink=True)
        if not data.users:
            bpy.data.meshes.remove(data)
        for item in previous:
            item.select_set(True)
        layer.objects.active = active


def cases():
    return [('channel_inputs', _inputs)]
