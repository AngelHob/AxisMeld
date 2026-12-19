# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private R3 window driver case for the Channel Box / Layer Editor split."""
import bpy
import numpy as np

from axismeld_r4_channel_cases import _divider


def _grip(path, win, area, region):
    # ChannelStack has no RNA split property. Locate the actual dotted grip in window pixels.
    with bpy.context.temp_override(window=win, area=area, region=region):
        assert bpy.ops.screen.screenshot('EXEC_DEFAULT', False, filepath=str(path)) == {'FINISHED'}
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        w, h = image.size
        assert (w, h) == (win.width, win.height), (path, w, h, win.width, win.height)
        buf = np.empty(4 * w * h, dtype=np.float32)
        image.pixels.foreach_get(buf)
        crop = buf.reshape(h, w, 4)[region.y:region.y + region.height, region.x:region.x + region.width, :3]
        return region.y + _divider(crop)
    finally:
        bpy.data.images.remove(image)


def _observe(api, dock, name, win, area):
    region = dock.sidebar(area)
    drawn = set()
    hooks = []

    def observer(key):
        def record(self, context):
            if context.window == win and context.area == area and context.region == region:
                drawn.add(key)
        return record

    parts = ('channel_bar', 'channels', 'layer_bar', 'layers')
    try:
        for key in parts:
            panel = getattr(bpy.types, 'VIEW3D_PT_axismeld_' + key)
            hook = observer(key)
            panel.append(hook)
            hooks.append((panel, hook))
        area.tag_redraw()
        yield from api['wait'](7)
        assert drawn == set(parts), (name, drawn)
        y = _grip(api['root'] / ('channel-' + name + '.png'), win, area, region)
        api['log']('CHANNEL_SPLIT', name, sorted(drawn), region.width, region.height, y - region.y)
        return y
    finally:
        for panel, hook in hooks:
            panel.remove(hook)


def _floating(api):
    import axismeld_docking_events as dock
    from bl_ui import space_axismeld_dock as pages
    if bpy.app.timers.is_registered(dock.tick):
        bpy.app.timers.unregister(dock.tick)

    win = api['win']
    windows = bpy.context.window_manager.windows
    assert len(windows) == 1
    view, _ = api['loc']()
    with api['view']():
        ok, reason = pages.menu_panel(bpy.context, 'CHANNEL', show=True)
        assert ok, reason
    yield from api['wait'](10)
    yield from dock.event(win, dock.center(view))
    width = dock.sidebar(view).width
    assert width > 40 and dock.sidebar(view).active_panel_category == 'Channel Box'
    before = dock.layout(win)
    yield from dock.pointer(win, dock.category(view, 'Channel Box'), (win.width + 200, win.height // 2))
    yield from api['wait'](12)
    assert view.axismeld_channel_detached and not view.spaces.active.show_region_ui
    child, = (w for w in windows if w != win)
    assert child.parent == win and child.workspace == win.workspace and child.scene == win.scene
    tab, = child.screen.areas
    assert {r.type for r in tab.regions if r.width > 2 and r.height > 2} == {'UI'}
    region = dock.sidebar(tab)
    y = yield from _observe(api, dock, 'floating', child, tab)
    x = region.x + region.width // 2
    delta = min(52, region.height // 9)
    assert delta >= 20
    start, end = (x, y), (x, y + delta)
    yield from dock.event(child, start)
    yield from dock.event(child, start, 'LEFTMOUSE', 'PRESS')
    yield from dock.event(child, end)
    yield from dock.event(child, end, 'LEFTMOUSE', 'RELEASE')
    moved = yield from _observe(api, dock, 'resized', child, tab)
    assert abs(moved - y - delta) <= 2, (y, moved, delta)

    target = (win.x - child.x + view.x + view.width - 34,
              win.y - child.y + view.y + view.height // 2)
    yield from dock.pointer(child, dock.strip(tab, 10), target)
    yield from api['wait'](14)
    assert len(windows) == 1 and windows[0] == win and dock.layout(win) == before
    assert view.spaces.active.show_region_ui and not view.axismeld_channel_detached
    assert dock.sidebar(view).active_panel_category == 'Channel Box'
    assert abs(dock.sidebar(view).width - width) < 4
    # Split state belongs to the region. Returning need not copy the child's fraction.
    yield from _observe(api, dock, 'returned', win, view)


def cases():
    return [('channel_floating', _floating)]
