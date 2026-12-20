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


class VIEW3D_PT_r5_stack(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Channel Box'
    bl_label = 'R5 Stack'
    bl_options = {'HIDE_HEADER'}
    source = 0
    drawn = []
    empty_draws = 0

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.session_uid == cls.source

    def draw(self, context):
        VIEW3D_PT_r5_stack.drawn.clear()
        self.layout.template_modifiers()
        if not context.active_object.modifiers:
            VIEW3D_PT_r5_stack.empty_draws += 1


class MOD_PT_Bevel(bpy.types.Panel):
    # template_modifiers resolves MOD_PT_<type> in the *current region*.
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Channel Box'
    bl_label = 'R5 Instance'
    bl_options = {'INSTANCED'}

    def draw(self, context):
        self.layout.label(text=self.custom_data.name)


class VIEW3D_PT_r5_stack_child(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Channel Box'
    bl_parent_id = 'MOD_PT_Bevel'
    bl_label = 'R5 Instance Child'

    def draw(self, context):
        modifier = self.custom_data
        VIEW3D_PT_r5_stack.drawn.append(modifier.as_pointer())
        row = self.layout.split(factor=.4)
        row.prop(context.window_manager, 'r5_stack_color', text='')
        row.prop(modifier, 'show_render', text=modifier.name, toggle=True)


def _instances(api):
    import sys
    from axismeld_r4_channel_cases import _changed

    win, put, wait = api['win'], api['put'], api['wait']
    area = api['loc']()[0]
    side = next(r for r in area.regions if r.type == 'UI')
    space = area.spaces.active
    layer = win.view_layer
    active = layer.objects.active
    before = space.show_region_ui, side.active_panel_category
    host = VIEW3D_PT_r5_stack
    types = (WM_OT_r5_pin_hit, VIEW3D_PT_r5_pin, VIEW3D_PT_r5_child,
             MOD_PT_Bevel, VIEW3D_PT_r5_stack_child, host)
    colors = {'r5_pin_color': (1, 0, 1), 'r5_stack_color': (0, 1, 1)}
    # RNA registration replaces an existing definition before it reports some errors.
    # Preflight the entire fixture in the private, factory-startup R3 process.
    assert '--factory-startup' in sys.argv and '--enable-event-simulate' in sys.argv
    assert len(bpy.context.window_manager.windows) == 1 and bpy.context.mode == 'OBJECT'
    for cls in types:
        name = cls.__name__
        base = bpy.types.Panel if issubclass(cls, bpy.types.Panel) else bpy.types.Operator
        assert not hasattr(bpy.types, name) and base.bl_rna_get_subclass_py(name) is None, name
    for name in colors:
        assert not hasattr(bpy.types.WindowManager, name), name

    registered, props = [], []
    obj = mesh = None

    def settle():
        put('MOUSEMOVE', 'NOTHING')
        area.tag_redraw()
        yield from wait(8)

    def shot(tag):
        assert side.active_panel_category == 'Channel Box'
        assert host.drawn == [m.as_pointer() for m in obj.modifiers], (tag, host.drawn)
        return _panel_image(api, side, 'r5-stack-' + tag)

    def unchanged(img):
        assert _divider(img) == y
        keep = np.s_[6:y - 7, 7:side.width - 39]
        assert _changed(initial[keep], img[keep]) < 8

    def end(tag):
        p = side.x + side.width // 3, side.y + y + 55
        put('MOUSEMOVE', 'NOTHING', p)
        yield from wait(3)
        for _ in range(30):
            put('WHEELDOWNMOUSE', pt=p)
            yield from wait(1)
        yield from settle()
        img = shot(tag)
        unchanged(img)
        red, green, blue = img.transpose(2, 0, 1)
        if tag == 'end':
            assert _changed(initial[y + 8:-38], img[y + 8:-38]) > 80
            magenta = (red > .65) & (green < .2) & (blue > .65)
            pin = np.flatnonzero(magenta.sum(axis=1) > 18)
            assert len(pin) >= 5 and pin[0] > y, pin
        cyan = (red < .2) & (green > .65) & (blue > .65)
        lines = np.flatnonzero(cyan.sum(axis=1) > 18)
        groups = np.split(lines, np.flatnonzero(np.diff(lines) > 1) + 1)
        assert len(groups) == len(obj.modifiers) and all(len(g) >= 5 for g in groups), lines
        assert lines[0] > y
        return [int(np.median(g)) for g in reversed(groups)]

    try:
        mesh = bpy.data.meshes.new('R5 Stack')
        obj = bpy.data.objects.new('R5 Stack', mesh)
        win.scene.collection.objects.link(obj)
        obj.select_set(True, view_layer=layer)
        layer.objects.active = obj
        host.source = obj.session_uid
        for name, color in colors.items():
            setattr(bpy.types.WindowManager, name, bpy.props.FloatVectorProperty(
                size=3, subtype='COLOR', default=color, options={'SKIP_SAVE'}))
            props.append(name)
        for cls in types:
            bpy.utils.register_class(cls)
            registered.append(cls)
        space.show_region_ui = True
        yield from settle()
        side.active_panel_category = 'R5 Pin'
        yield from settle()
        assert side.active_panel_category == 'R5 Pin' and side.width > 160
        top = (side.x + side.width // 3,
               side.y + side.height - round(13 * bpy.context.preferences.system.ui_scale))
        yield from api['tap']('LEFTMOUSE', pt=top, shift=True)
        for name in ('First', 'Second'):
            obj.modifiers.new(name, 'BEVEL')
        side.active_panel_category = 'Channel Box'
        yield from settle()
        initial = shot('start')
        y = _divider(initial)
        positions = yield from end('end')
        for i, line in enumerate(positions):
            flags = [m.show_render for m in obj.modifiers]
            flags[i] = not flags[i]
            yield from api['tap']('LEFTMOUSE', pt=(side.x + int(side.width * .61), side.y + line))
            assert [m.show_render for m in obj.modifiers] == flags, i
            yield from settle()
            unchanged(shot('hit-' + str(i)))
        api['log']('R5_INSTANCE_HITS', positions)
        obj.modifiers.new('Third', 'BEVEL')
        yield from settle()
        yield from end('added')
        obj.modifiers.remove(obj.modifiers['Second'])
        yield from settle()
        yield from end('removed')
        api['log']('R5_INSTANCE_REBUILT', [m.name for m in obj.modifiers])
    finally:
        if obj:
            obj.modifiers.clear()
            if host in registered:
                side.active_panel_category = 'Channel Box'
                host.empty_draws = 0
                yield from settle()
                assert host.empty_draws and not host.drawn, 'Stack did not clear on redraw'
            host.source = 0
            layer.objects.active = active
            bpy.data.objects.remove(obj, do_unlink=True)
        if mesh:
            bpy.data.meshes.remove(mesh)
        if before[1]:
            side.active_panel_category = before[1]
        space.show_region_ui = before[0]
        for cls in reversed(registered):
            assert getattr(bpy.types, cls.__name__, None) is cls
            bpy.utils.unregister_class(cls)
        for name in props:
            delattr(bpy.types.WindowManager, name)
        yield from settle()


class VIEW3D_PT_r5_magenta(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'R5 Order'
    bl_label = 'Magenta'

    def draw(self, context):
        row = self.layout.split(factor=.4)
        row.prop(context.window_manager, 'r5_magenta_color', text='')
        row.prop(context.window_manager, 'r5_magenta_hit', text='Magenta', toggle=True)


class VIEW3D_PT_r5_cyan(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'R5 Order'
    bl_label = 'Cyan'

    def draw(self, context):
        row = self.layout.split(factor=.4)
        row.prop(context.window_manager, 'r5_cyan_color', text='')
        row.prop(context.window_manager, 'r5_cyan_hit', text='Cyan', toggle=True)


def _pin_reorder(api):
    """Drag ordinary pinned roots by their grips. No instanced list callback is involved."""
    import sys
    from axismeld_r4_channel_cases import _changed

    assert '--factory-startup' in sys.argv and '--enable-event-simulate' in sys.argv
    wm = bpy.context.window_manager
    assert len(wm.windows) == 1
    area = api['loc']()[0]
    side = next(r for r in area.regions if r.type == 'UI')
    space = area.spaces.active
    before = space.show_region_ui, side.active_panel_category
    put, wait, tap = api['put'], api['wait'], api['tap']
    scale = bpy.context.preferences.system.ui_scale
    types = VIEW3D_PT_r5_magenta, VIEW3D_PT_r5_cyan
    colors = {'magenta': (1, 0, 1), 'cyan': (0, 1, 1)}
    registered, props = [], []
    for cls in types:
        name = cls.__name__
        assert not hasattr(bpy.types, name) and bpy.types.Panel.bl_rna_get_subclass_py(name) is None, name
    for key in colors:
        for suffix in ('color', 'hit'):
            assert not hasattr(bpy.types.WindowManager, f'r5_{key}_{suffix}')

    def settle():
        put('MOUSEMOVE', 'NOTHING')
        area.tag_redraw()
        yield from wait(8)

    def markers(img, tag, floor):
        r, g, b = img.transpose(2, 0, 1)
        result = {}
        for key, mask in (('magenta', (r > .65) & (g < .2) & (b > .65)),
                          ('cyan', (r < .2) & (g > .65) & (b > .65))):
            rows = np.flatnonzero(mask.sum(axis=1) > 18)
            assert 5 <= len(rows) < 48 and rows[0] > floor and np.all(np.diff(rows) == 1), (tag, key, rows)
            result[key] = int(np.median(rows))
        api['log']('R5_PIN_ROWS', tag, result)
        return result

    def shot(tag):
        assert side.active_panel_category == 'Channel Box'
        return _panel_image(api, side, 'r5-order-' + tag)

    def check(tag):
        img = shot(tag)
        assert _divider(img) == divider, tag
        keep = np.s_[6:divider - 7, 7:side.width - 39]
        changed = _changed(initial[keep], img[keep])
        assert changed < 8, (tag, changed)
        return markers(img, tag, divider)

    def hits(rows):
        return {key: getattr(wm, f'r5_{key}_hit') for key in rows}

    try:
        for key, color in colors.items():
            for suffix, prop in (
                    ('color', bpy.props.FloatVectorProperty(
                        size=3, subtype='COLOR', default=color, options={'SKIP_SAVE'})),
                    ('hit', bpy.props.BoolProperty(options={'SKIP_SAVE'}))):
                name = f'r5_{key}_{suffix}'
                setattr(bpy.types.WindowManager, name, prop)
                props.append(name)
        for cls in types:
            bpy.utils.register_class(cls)
            registered.append(cls)
        space.show_region_ui = True
        yield from settle()
        side.active_panel_category = 'R5 Order'
        yield from settle()
        assert side.active_panel_category == 'R5 Order' and side.width > 160
        source = markers(_panel_image(api, side, 'r5-order-source'), 'source', 0)
        # Equal one-row panels. Calibrate the header center from the first visible root.
        header = side.height - round(13 * scale) - max(source.values())
        assert 0 < header < abs(source['magenta'] - source['cyan'])
        for line in sorted(source.values(), reverse=True):
            yield from tap('LEFTMOUSE', pt=(side.x + side.width // 3, side.y + line + header), shift=True)
        side.active_panel_category = 'Channel Box'
        yield from settle()
        divider = _divider(shot('attached'))
        assert divider > 20
        point = side.x + side.width // 3, side.y + divider + 55
        put('MOUSEMOVE', 'NOTHING', point)
        yield from wait(3)
        for _ in range(30):
            put('WHEELDOWNMOUSE', pt=point)
            yield from wait(1)
        yield from settle()
        initial = shot('before')
        assert _divider(initial) == divider
        rows = markers(initial, 'before', divider)
        lower, upper = sorted(rows, key=rows.get)
        assert rows[upper] - rows[lower] > header
        # The right edge includes the vertical category tabs, panel margin and half grip.
        x = side.x + side.width - round(47 * scale)
        start = side.y + rows[lower] + header
        end = min(side.y + side.height - round(45 * scale), side.y + rows[upper] + header + round(70 * scale))
        assert end > side.y + rows[upper] + header
        api['log']('R5_PIN_DRAG', lower, x, start, end, divider)
        put('MOUSEMOVE', 'NOTHING', (x, start))
        yield from wait(3)
        put('LEFTMOUSE', pt=(x, start))
        yield from wait(2)
        for i in range(1, 9):
            put('MOUSEMOVE', 'NOTHING', (x, start + (end - start) * i // 8))
            yield from wait(2)
        # Native drag temporarily uses the single-column layout. Check the restored
        # divider and lower pane once the drop animation has finished.
        api['grab']('r5-order-drag')
        put('LEFTMOUSE', 'RELEASE', (x, end))
        yield from wait(20)
        yield from settle()
        moved = check('after')
        assert moved[lower] > moved[upper] + header, (rows, moved)
        assert hits(moved) == dict.fromkeys(colors, False)
        for key in (lower, upper):
            expected = hits(moved)
            expected[key] = True
            yield from tap('LEFTMOUSE', pt=(side.x + int(side.width * .61), side.y + moved[key]))
            yield from settle()
            assert hits(moved) == expected, (key, hits(moved))
            assert check('hit-' + key) == moved
            api['log']('R5_PIN_HIT', key, hits(moved))
    finally:
        if before[1]:
            side.active_panel_category = before[1]
        space.show_region_ui = before[0]
        for cls in reversed(registered):
            assert getattr(bpy.types, cls.__name__, None) is cls
            bpy.utils.unregister_class(cls)
        for name in props:
            delattr(bpy.types.WindowManager, name)
        yield from settle()


def cases():
    return [('channel_pinned', _pinned), ('channel_instances', _instances),
            ('channel_pin_reorder', _pin_reorder)]
