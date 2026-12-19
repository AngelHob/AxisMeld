# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private R3 driver. Pin an actual third-party sidebar root with a child button."""

import bpy
import numpy as np
from axismeld_r4_channel_cases import _divider, _panel_image


class WM_OT_r5_pin_hit(bpy.types.Operator):
    bl_idname = 'wm.r5_pin_hit'
    bl_label = 'R5 Click'
    hits = 0

    def execute(self, context):
        WM_OT_r5_pin_hit.hits += 1
        return {'FINISHED'}


class VIEW3D_PT_r5_pin(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'R5 Pin'
    bl_label = 'R5 Pin'

    def draw(self, context):
        for _ in range(23):
            self.layout.label(text='Pinned content')


class VIEW3D_PT_r5_child(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'R5 Pin'
    bl_parent_id = 'VIEW3D_PT_r5_pin'
    bl_label = 'R5 Child'

    def draw(self, context):
        row = self.layout.split(factor=.4)
        row.prop(context.window_manager, 'r5_pin_color', text='')
        row.operator('wm.r5_pin_hit')


def _pinned(api):
    win, put, wait = api['win'], api['put'], api['wait']
    area = api['loc']()[0]
    side = next(r for r in area.regions if r.type == 'UI')
    space = area.spaces.active
    before = space.show_region_ui, side.active_panel_category
    registered = []
    WM_OT_r5_pin_hit.hits = 0
    bpy.types.WindowManager.r5_pin_color = bpy.props.FloatVectorProperty(
        size=3, subtype='COLOR', default=(1, 0, 1), options={'SKIP_SAVE'})

    def settle():
        put('MOUSEMOVE', 'NOTHING')
        yield from wait(8)

    def shot(tag):
        assert side.active_panel_category == 'Channel Box'
        return _panel_image(api, side, 'r5-pin-' + tag)

    try:
        for cls in (WM_OT_r5_pin_hit, VIEW3D_PT_r5_pin, VIEW3D_PT_r5_child):
            bpy.utils.register_class(cls)
            registered.append(cls)
        space.show_region_ui = True
        yield from settle()
        side.active_panel_category = 'R5 Pin'
        yield from settle()
        assert side.active_panel_category == 'R5 Pin' and side.width > 160
        api['grab']('r5-pin-source')
        scale = bpy.context.preferences.system.ui_scale
        top = side.x + side.width // 3, side.y + side.height - round(13 * scale)
        yield from api['tap']('LEFTMOUSE', pt=top, shift=True)
        side.active_panel_category = 'Channel Box'
        yield from settle()
        y = _divider(shot('attached'))
        p = side.x + side.width // 3, side.y + y + 55
        put('MOUSEMOVE', 'NOTHING', p)
        yield from wait(3)
        for _ in range(30):
            put('WHEELDOWNMOUSE', pt=p)
            yield from wait(1)
        yield from settle()
        img = shot('end')
        assert _divider(img) == y
        # The magenta test swatch is unique. Click its adjacent operator only after
        # confirming the child is visible and clipped entirely to the upper pane.
        rows = ((img[:, :, 0] > .65) & (img[:, :, 1] < .2) & (img[:, :, 2] > .65)).sum(axis=1)
        lines = np.flatnonzero(rows > 18)
        assert len(lines) >= 5 and lines[0] > y and lines[-1] - lines[0] < 48, lines
        target = side.x + int(side.width * .61), side.y + int(np.median(lines))
        yield from api['tap']('LEFTMOUSE', pt=target)
        assert WM_OT_r5_pin_hit.hits == 1
        # At the divider there is no numeric button to intercept Ctrl+Wheel.
        p = side.x + side.width // 2, side.y + y
        put('MOUSEMOVE', 'NOTHING', p)
        yield from wait(3)
        for key in ('WHEELDOWNMOUSE', 'WHEELUPMOUSE'):
            put(key, pt=p, ctrl=True)
            yield from wait(6)
            if side.active_panel_category != 'Channel Box':
                break
        assert side.active_panel_category != 'Channel Box'
        side.active_panel_category = 'Channel Box'
        yield from settle()
        assert _divider(shot('returned')) == y
        with bpy.context.temp_override(window=win, area=area, region=side):
            assert bpy.ops.ui.region_start_filter() == {'FINISHED'}
        yield from wait(5)
        yield from api['tap']('RET', pt=top)
        with bpy.context.temp_override(window=win, area=area, region=side):
            side.search_filter = 'R5 Click'
        yield from wait(6)
        api['grab']('r5-pin-search')
        with bpy.context.temp_override(window=win, area=area, region=side):
            assert bpy.ops.ui.region_clear_filter() == {'FINISHED'}
        yield from settle()
        assert not side.search_filter and _divider(shot('clear')) == y
        assert WM_OT_r5_pin_hit.hits == 1
    finally:
        with bpy.context.temp_override(window=win, area=area, region=side):
            if bpy.ops.ui.region_clear_filter.poll():
                bpy.ops.ui.region_clear_filter()
        if before[1]:
            side.active_panel_category = before[1]
        space.show_region_ui = before[0]
        for cls in reversed(registered):
            bpy.utils.unregister_class(cls)
        del bpy.types.WindowManager.r5_pin_color
        yield from settle()


def cases():
    return [('channel_pinned', _pinned)]
