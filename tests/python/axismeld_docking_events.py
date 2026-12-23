# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Drive editor tabs in an isolated Maya workspace, including drag cancellation and file I/O."""
import os
from pathlib import Path
import sys
import traceback

import bpy


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
FILE = ROOT / 'docking.blend'
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath and not FILE.exists()


def settle(count=5):
    for _ in range(count):
        yield


def preset(name):
    path = next(Path(p) / (name + '.py') for p in bpy.utils.preset_paths('keyconfig')
                if (Path(p) / (name + '.py')).exists())
    assert bpy.utils.keyconfig_set(str(path))
    yield from settle(10)
    assert bpy.context.window_manager.keyconfigs.active.name == name


def center(area):
    return area.x + area.width // 2, area.y + area.height // 2


def strip(area, offset=38, side='TOP'):
    scale = bpy.context.preferences.system.ui_scale
    offset, inset = round(offset * scale), round(9 * scale)
    if side == 'TOP':
        return area.x + offset, area.y + area.height - inset
    x = area.x + inset if side == 'LEFT' else area.x + area.width - inset
    return x, area.y + area.height - offset


def dock(win, area, action, index=0, xy=(0, 0), allowed=True):
    print('DOCK', action, area.type, index, xy, allowed, flush=True)
    with bpy.context.temp_override(window=win, area=area):
        result = bpy.ops.screen.axismeld_dock(action=action, index=index, x=xy[0], y=xy[1])
    assert result == ({'FINISHED'} if allowed else {'CANCELLED'}), (action, result)
    yield from settle()


def layout(win):
    return sorted((a.x, a.y, a.width, a.height, a.type, tuple(s.as_pointer() for s in a.spaces))
                  for a in win.screen.areas)


def event(win, xy, button='MOUSEMOVE', value='NOTHING'):
    win.event_simulate(type=button, value=value, x=xy[0], y=xy[1])
    yield from settle(2)


def pointer(win, start, target=None, cancel=None):
    source = win.as_pointer()

    def dragging():
        return any(op.bl_idname == 'SCREEN_OT_axismeld_dock'
                   for w in bpy.context.window_manager.windows if w.as_pointer() == source for op in w.modal_operators)

    before = layout(win)
    print('POINTER', start, target, cancel, before, flush=True)
    yield from event(win, (start[0] - 2, start[1] + 2))
    yield from event(win, start)
    yield from event(win, start, 'LEFTMOUSE', 'PRESS')
    assert dragging() and layout(win) == before
    if target:
        yield from event(win, target)
        assert dragging() and layout(win) == before
    if cancel:
        yield from event(win, target, cancel, 'PRESS')
        yield from event(win, target, cancel, 'RELEASE')
        assert not dragging() and layout(win) == before
    yield from event(win, target or start, 'LEFTMOUSE', 'RELEASE')
    yield from settle()
    assert not dragging()
    if cancel:
        assert layout(win) == before


def area_of(win, kind):
    return next(a for a in win.screen.areas if a.type == kind)


def sidebar(view):
    return next(r for r in view.regions if r.type == 'UI')


def category(view, page):
    # Anchor to the sidebar, not the window. Translated vertical labels have different lengths.
    region = sidebar(view)
    scale = bpy.context.preferences.system.ui_scale
    chinese = bpy.context.preferences.view.language.startswith('zh')
    # The combined Channel Box / Layer Editor tab is followed by Item, then Attribute Editor.
    distance = {'Channel Box': 72, 'Attribute Editor': 190 if chinese else 253}[page]
    return region.x + region.width - round(12 * scale), region.y + region.height - round(distance * scale)


def verify_panel(area, panel):
    # A detached category has no category switcher, so RNA can report UNSUPPORTED.
    # Observe the actual panel's draw callback instead of trusting its container's VIEW_3D type.
    drawn = set()

    def record(self, context):
        drawn.add(context.area.as_pointer())

    panel.append(record)
    try:
        area.tag_redraw()
        yield from settle()
        visible = {r.type for r in area.regions if r.width > 2 and r.height > 2}
        assert visible == {'UI'} and area.as_pointer() in drawn, (panel.__name__, visible, drawn)
    finally:
        panel.remove(record)


def categories(win):
    channel, attributes = 'Channel Box', 'Attribute Editor'
    view, out = area_of(win, 'VIEW_3D'), area_of(win, 'OUTLINER')
    prefs = bpy.context.preferences
    prefs.view.use_translate_interface = True
    yield from settle()
    width = sidebar(view).width
    assert sidebar(view).active_panel_category == channel
    for language in ('en_US', 'zh_HANS'):
        prefs.view.language = language
        yield from settle()
        print('SIDEBAR', language, sidebar(view).width, sidebar(view).height, flush=True)
        yield from pointer(win, category(view, channel), center(out), 'ESC')
        assert sidebar(view).width == width and sidebar(view).active_panel_category == channel
        yield from pointer(win, category(view, channel))
        assert sidebar(view).width < 40 * prefs.system.ui_scale
        yield from pointer(win, category(view, channel))
        assert sidebar(view).width == width
        yield from pointer(win, category(view, attributes))
        assert sidebar(view).active_panel_category == attributes and sidebar(view).width > width
        yield from pointer(win, category(view, channel))
        assert sidebar(view).active_panel_category == channel and sidebar(view).width == width

    # Leave the just-clicked category before starting a new drag at the same label.
    yield from event(win, center(view))
    yield from settle(8)
    yield from pointer(win, category(view, channel), (win.width + 200, win.height // 2))
    windows = bpy.context.window_manager.windows
    assert len(windows) == 2
    child = next(w for w in windows if w != win)
    page = area_of(child, 'VIEW_3D')
    yield from verify_panel(page, bpy.types.VIEW3D_PT_axismeld_channels)
    yield from dock(child, page, 'CLOSE')
    assert len(windows) == 1
    view.spaces.active.show_region_ui = True
    yield from settle(10)
    yield from pointer(win, category(view, attributes))
    assert sidebar(view).active_panel_category == attributes
    yield from pointer(win, category(view, attributes), center(out))
    assert out.type == 'VIEW_3D' and not view.spaces.active.show_region_ui
    yield from verify_panel(out, bpy.types.VIEW3D_PT_axismeld_attributes)

    path = ROOT / 'docking-categories.blend'
    assert not path.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), relative_remap=False) == {'FINISHED'}
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True, use_scripts=False) == {'FINISHED'}
    yield from settle(14)
    win = bpy.context.window
    page, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and len(a.spaces) == 2)
    yield from verify_panel(page, bpy.types.VIEW3D_PT_axismeld_attributes)
    yield from dock(win, page, 'SELECT', 1)
    assert page.type == 'OUTLINER'
    yield from dock(win, page, 'SELECT', 2)
    yield from verify_panel(page, bpy.types.VIEW3D_PT_axismeld_attributes)
    yield from dock(win, page, 'CLOSE')
    assert page.type == 'OUTLINER'
    view = area_of(win, 'VIEW_3D')
    view.spaces.active.show_region_ui = True
    bpy.context.preferences.view.language = 'en_US'
    yield from settle(10)


def suite():
    prefs = bpy.context.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = False
    prefs.view.show_tooltips = False
    prefs.view.language = 'en_US'
    win = bpy.context.window
    maya = 'AxisMeld_Maya_2026'
    yield from preset(maya)
    yield from dock(win, area_of(win, 'VIEW_3D'), 'DUPLICATE', allowed=False)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from settle(16)
    assert win.workspace.get('axismeld_maya_layout') == 1
    yield from categories(win)
    win = bpy.context.window
    view, out = area_of(win, 'VIEW_3D'), area_of(win, 'OUTLINER')
    timeline = area_of(win, 'DOPESHEET_EDITOR')
    assert any(r.type == 'WINDOW' and r.height > 8 for r in timeline.regions)
    assert any(r.type == 'HEADER' and r.height > 8 for r in timeline.regions)
    initial = layout(win)
    yield from preset('Blender')
    yield from dock(win, view, 'DUPLICATE', allowed=False)
    yield from preset(maya)
    assert layout(win) == initial

    # The neighboring view grows into the collapsed column and returns on click.
    for side in ('LEFT', 'RIGHT'):
        yield from dock(win, out, 'ALIGN_' + side)
        width = view.width
        yield from pointer(win, strip(out, side=side))
        assert view.width > width and out.width < 80 * prefs.system.ui_scale, layout(win)
        yield from pointer(win, strip(out, side=side))
        assert layout(win) == initial
    yield from dock(win, out, 'ALIGN_TOP')
    yield from dock(win, timeline, 'TOGGLE')
    assert timeline.height < 50 * prefs.system.ui_scale
    yield from dock(win, timeline, 'TOGGLE')
    assert layout(win) == initial

    # Two identical space types must remain independent across switches and reordering.
    view.spaces.active.lens = 35
    yield from dock(win, view, 'DUPLICATE')
    assert len(view.spaces) == 2
    view.spaces.active.lens = 77
    yield from pointer(win, strip(view))
    assert view.spaces.active.lens == 35
    yield from pointer(win, strip(view), strip(view, 140))
    yield from dock(win, view, 'SELECT', 1)
    assert view.spaces.active.lens == 77
    yield from dock(win, view, 'SELECT', 2)
    assert view.spaces.active.lens == 35
    with bpy.context.temp_override(window=win, area=view):
        assert bpy.ops.workspace.axismeld_layout_lock() == {'FINISHED'}
    yield from settle()
    locked = layout(win)
    for action in ('FLOAT', 'MERGE', 'DUPLICATE', 'CLOSE', 'ALIGN_LEFT', 'TOGGLE'):
        yield from dock(win, out, action, xy=center(view), allowed=False)
    yield from pointer(win, strip(out), center(view))
    assert layout(win) == locked
    yield from pointer(win, strip(view))
    assert view.spaces.active.lens == 77
    with bpy.context.temp_override(window=win, area=view):
        assert bpy.ops.workspace.axismeld_layout_lock() == {'FINISHED'}
    yield from settle()
    yield from dock(win, view, 'CLOSE', 1)
    assert view.spaces.active.lens == 35 and len(view.spaces) == 1

    # The grip moves the whole group. The title moves only one tab.
    yield from dock(win, out, 'DUPLICATE')
    for key in ('ESC', 'RIGHTMOUSE'):
        yield from pointer(win, strip(out, 10), center(view), key)
    yield from pointer(win, strip(out, 10), center(view))
    assert len(win.screen.areas) == 2 and view.type == 'OUTLINER'
    assert [s.type for s in view.spaces].count('OUTLINER') == 2
    yield from dock(win, view, 'CLOSE', 3)
    yield from dock(win, view, 'SELECT', 1)
    assert view.type == 'VIEW_3D' and view.spaces.active.lens == 35

    for use_pointer in (False, True):
        for side in ('LEFT', 'RIGHT', 'TOP', 'BOTTOM'):
            if use_pointer:
                x, y = center(view)
                edge = {'LEFT': (view.x + 30, y), 'RIGHT': (view.x + view.width - 30, y),
                        'TOP': (x, view.y + view.height - 40), 'BOTTOM': (x, view.y + 30)}
                yield from pointer(win, strip(view, 140), edge[side])
            else:
                yield from dock(win, view, side, 2, center(view))
            assert len(win.screen.areas) == 3, (side, layout(win))
            out = area_of(win, 'OUTLINER')
            assert {'LEFT': out.x + out.width <= view.x, 'RIGHT': view.x + view.width <= out.x,
                    'TOP': view.y + view.height <= out.y, 'BOTTOM': out.y + out.height <= view.y}[side], layout(win)
            if use_pointer:
                yield from pointer(win, strip(out), center(view))
            else:
                yield from dock(win, out, 'MERGE', xy=center(view))
            assert len(win.screen.areas) == 2 and view.type == 'OUTLINER'
            yield from dock(win, view, 'SELECT', 1)
            assert view.type == 'VIEW_3D'

    # Send a tab to a real child window and bring it back using source-window coordinates.
    yield from dock(win, view, 'LEFT', 2, center(view))
    out = area_of(win, 'OUTLINER')
    windows = bpy.context.window_manager.windows
    yield from dock(win, out, 'DUPLICATE')
    yield from pointer(win, strip(out, 115), (win.width + 180, win.height // 2))
    assert len(windows) == 2 and len(out.spaces) == 1
    child = next(w for w in windows if w != win)
    yield from dock(child, area_of(child, 'OUTLINER'), 'CLOSE')
    assert len(windows) == 1
    yield from dock(win, out, 'DUPLICATE')
    yield from dock(win, out, 'FLOAT', 2, center(out))
    assert len(windows) == 2
    child = next(w for w in windows if w != win)
    assert child.workspace == win.workspace and len(child.screen.areas) == 1
    floating = area_of(child, 'OUTLINER')
    x, y = center(view)
    yield from pointer(child, strip(floating), (x + win.x - child.x, y + win.y - child.y))
    assert len(windows) == 1 and view.type == 'OUTLINER', layout(win)
    yield from dock(win, view, 'SELECT', 1)
    yield from dock(win, view, 'DUPLICATE')
    view.spaces.active.lens = 77
    yield from dock(win, view, 'ALIGN_RIGHT')
    assert bpy.ops.wm.save_as_mainfile(filepath=str(FILE), relative_remap=False) == {'FINISHED'}
    assert bpy.ops.wm.open_mainfile(filepath=str(FILE), load_ui=True, use_scripts=False) == {'FINISHED'}
    yield from settle(14)
    win = bpy.context.window
    view = area_of(win, 'VIEW_3D')
    assert view.spaces.active.lens == 77
    yield from pointer(win, strip(view, side='RIGHT'))
    assert view.spaces.active.lens == 35
    yield from dock(win, view, 'SELECT', 3)
    assert view.type == 'OUTLINER'
    yield from dock(win, view, 'SELECT', 2)
    assert view.spaces.active.lens == 77
    import runpy
    safety = runpy.run_path(str(Path(__file__).with_name('axismeld_dock_safety_events.py')))
    yield from safety['exercise'](ROOT, settle, area_of, center, strip, event, pointer, dock, layout)
    print('AXISMELD_DOCKING_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.7, persistent=True)
