# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Release the actual last W/E/R companion row and observe Blender's native Tool sidebar."""
import os
from pathlib import Path
import sys
import traceback

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_image_fixture import menu_background_mask, observed_menu_rectangles

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT))
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.view.show_tooltips = False
TOOLS = {'W': 'builtin.move', 'E': 'builtin.rotate', 'R': 'builtin.scale'}


class AXISMELD_PT_sidebar_transient(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Temporary'
    bl_label = 'Sidebar test'

    def draw(self, context):
        self.layout.label(text='Temporary panel')


def settle(count=6):
    for _ in range(count):
        yield


def suite():
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    from axismeld import hotbox_runtime
    win = bpy.context.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from settle()
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    scale = bpy.context.preferences.system.ui_scale
    pos = [0, 0]
    draws = []
    theme = bpy.context.preferences.themes[0].user_interface
    for colors in (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item):
        colors.inner = colors.inner_sel = (.8, .04, .65, 1)

    def region(a, kind='WINDOW'):
        return next(r for r in a.regions if r.type == kind)

    def override(a):
        return bpy.context.temp_override(window=win, area=a, region=region(a))

    def event(kind, value='PRESS', point=None, **mods):
        if point is not None:
            pos[:] = point
        win.event_simulate(type=kind, value=value, x=round(pos[0]), y=round(pos[1]), **mods)

    def modals():
        return [op.bl_idname for op in win.modal_operators]

    def tool(context):
        return context.workspace.tools.from_space_view3d_mode(context.mode).idname

    def panel_draw(self, context):
        if context.region.type == 'UI':
            draws.append((context.area.as_pointer(), tool(context)))

    def sidebar(a):
        if not a.spaces.active.show_region_ui:
            return None
        ui = region(a, 'UI')
        assert ui.width > 1, ('Expected a visible sidebar', ui.width)
        return ui.active_panel_category

    def manual(a, category, *, reveal=False):
        with override(a):
            a.spaces.active.show_region_ui = category is not None
        # Blender builds the category enum during the first visible draw.
        yield from settle(14)
        if category is not None and not reveal:
            region(a, 'UI').active_panel_category = category
            a.tag_redraw()
            yield from settle()
        assert sidebar(a) == category, ('Sidebar setup', category, sidebar(a))

    def state(a):
        space = a.spaces.active
        return (bpy.context.mode, bpy.context.active_object.name,
                tuple(sorted(o.name for o in bpy.context.selected_objects)),
                tuple((o.name, tuple(tuple(row) for row in o.matrix_world)) for o in bpy.context.scene.objects),
                tuple((s.type, s.use) for s in bpy.context.scene.transform_orientation_slots),
                space.show_region_toolbar, space.show_region_tool_header, hotbox_runtime.recent.items())

    def shot(a, name):
        path = ART / (name + '.png')
        with override(a):
            bpy.ops.screen.screenshot(filepath=str(path))
        return path

    def options_point(a, key, name):
        image = bpy.data.images.load(str(shot(a, name + '-menu')), check_existing=False)
        try:
            width, height = image.size
            pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
        finally:
            bpy.data.images.remove(image)
        columns = observed_menu_rectangles(menu_background_mask(pixels), 60 * scale, 100 * scale)
        assert len(columns) == 1, (name, 'Expected one companion', columns)
        x0, y0, x1, y1 = columns[0]
        # Three 4.5 px dividers and the authored number of 18 px rows. Target the
        # last row relative to its rendered bottom, independent of ring translation.
        expected = {'W': 10, 'E': 12, 'R': 11}[key] * 18 + 3 * 4.5
        assert abs((y1-y0)/scale - expected) <= 4, (name, columns, expected)
        return ((x0+x1)/2, y0 + 9*scale)

    def choose(a, name, key, expected, *, direct=False, cancel=False, mapped=False, change=False,
               pane=0, tabs_width=None, hold_ticks=10):
        r = [r for r in a.regions if r.type == 'WINDOW'][pane]
        origin = (r.x + r.width * .4, r.y + r.height * .6)
        initial = sidebar(a)
        before = state(a)
        event('MOUSEMOVE', 'NOTHING', origin)
        yield from settle()
        mods = {'ctrl': True, 'shift': True} if direct else {}
        button = 'RIGHTMOUSE' if direct else 'LEFTMOUSE'
        trigger = 'SPACE' if mapped else key
        expected_tool = tool(bpy.context) if mapped else TOOLS[key]
        if direct:
            event('LEFT_CTRL', ctrl=True)
            event('LEFT_SHIFT', **mods)
        else:
            event(trigger)
            yield from settle(hold_ticks)
            assert modals() == ['VIEW3D_OT_axismeld_hotbox'], (name, 'Lost held key before LMB', modals())
        event(button, **mods)
        yield from settle()
        assert modals() == ['VIEW3D_OT_axismeld_hotbox'], (name, modals())
        assert tool(bpy.context) == expected_tool, (name, tool(bpy.context))
        point = options_point(a, key, name)
        event('MOUSEMOVE', 'NOTHING', point, **mods)
        yield from settle()
        assert sidebar(a) == initial and state(a) == before, (name, 'Changed before mouse release')
        if cancel:
            event('ESC')
            event('ESC', 'RELEASE')
            yield from settle()
        if change:
            expected_tool = 'builtin.select_box'
            with override(a):
                assert bpy.ops.wm.tool_set_by_id(name=expected_tool) == {'FINISHED'}
        draws.clear()
        event(button, 'RELEASE', **mods)
        yield from settle(14)
        actual = sidebar(a)
        print('SIDEBAR', name, point, initial, '->', actual, tool(bpy.context), modals(), flush=True)
        if actual != expected or actual == 'Tool' or tabs_width is not None:
            shot(a, name + '-result')
        assert actual == expected, (name, 'Expected', expected, 'got', actual)
        if actual == 'Tool' and tabs_width is None:
            # The panel callback also runs during layout at tabs-only width.
            width = region(a, 'UI').width
            assert width > 100*scale, (name, 'Tool content is still collapsed', width)
            assert (a.as_pointer(), expected_tool) in draws, (name, 'Active Tool panel never drew', draws)
        if not (cancel or mapped or change):
            assert 'VIEW3D_OT_axismeld_hotbox' not in modals(), (name, 'Retained old bounds')
        if direct:
            event('LEFT_SHIFT', 'RELEASE', ctrl=True)
            event('LEFT_CTRL', 'RELEASE')
        else:
            event(trigger, 'RELEASE')
        yield from settle()
        assert not modals() and sidebar(a) == expected, (name, 'Release leaked', modals(), sidebar(a))
        if tabs_width is not None:
            assert region(a, 'UI').width == tabs_width, (name, 'Did not restore tabs-only width')
        assert tool(bpy.context) == expected_tool and state(a) == before, (name, 'Unexpected side effects')

    def collapsed_roundtrip(name, key, category):
        assert sidebar(area) == category and tool(bpy.context) == TOOLS[key]
        ui = region(area, 'UI')
        full = ui.width
        # The factory English tab strip starts with Item, Tool, View. Clicking
        # the already active tab collapses the content without hiding the strip.
        tab = (ui.x + ui.width - 12*scale, ui.y + ui.height - {'Tool': 69, 'View': 114}[category]*scale)
        event('MOUSEMOVE', 'NOTHING', tab)
        yield from settle()
        event('LEFTMOUSE')
        yield from settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from settle(14)
        narrow = ui.width
        assert sidebar(area) == category and 1 < narrow < full/2, (name, 'Tab click', full, narrow)
        shot(area, name + '-tabs')
        yield from choose(area, name + '-open', key, 'Tool')
        expanded = ui.width
        assert expanded > narrow*2, (name, 'Expected full Tool panel', narrow, expanded)
        yield from choose(area, name + '-restore', key, category, tabs_width=narrow)
        print('PASS native tab collapse', name, category, full, narrow, expanded, ui.width, flush=True)

    bpy.types.VIEW3D_PT_active_tool.append(panel_draw)
    assert sidebar(area) is None, 'Factory sidebar must start hidden'
    with override(area):
        # Bracket a known scene change. A sidebar transaction must not add an
        # Undo step between the two W gestures and this change.
        original = bpy.context.active_object.location.x
        bpy.ops.ed.undo_push(message='Before sidebar fixture')
        bpy.context.active_object.location.x = original + 1
        bpy.ops.ed.undo_push(message='Sidebar fixture')
    yield from settle()
    yield from choose(area, '01-move-cold', 'W', 'Tool')
    yield from choose(area, '02-move-close', 'W', None)
    with override(area):
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from settle()
    assert bpy.context.active_object.location.x == original, 'Sidebar changed the native Undo stack'
    print('PASS cold sidebar open, close, Undo', flush=True)

    # Select Box and Move lay out different settings in the native Tool tab.
    # Keep W held beyond the animation and its timer removal before posting.
    event('Q')
    yield from settle()
    event('Q', 'RELEASE')
    yield from settle()
    assert not modals() and tool(bpy.context) == 'builtin.select_box'
    yield from manual(area, 'Tool')
    yield from choose(area, '02b-tool-animation', 'W', None, hold_ticks=20)
    print('PASS held W survives the Box Select to Move panel animation', flush=True)

    yield from manual(area, 'View')
    yield from manual(area, None)
    yield from choose(area, '03-rotate-hidden', 'E', 'Tool')
    yield from choose(area, '04-rotate-close', 'E', None)
    yield from manual(area, 'View', reveal=True)
    yield from choose(area, '05-scale-cancel', 'R', 'View', cancel=True)
    yield from collapsed_roundtrip('05b-view', 'R', 'View')
    yield from manual(area, 'Tool')
    yield from collapsed_roundtrip('05c-tool', 'R', 'Tool')
    yield from manual(area, 'View')
    yield from choose(area, '06-scale-view', 'R', 'Tool')
    yield from choose(area, '07-scale-restore', 'R', 'View', direct=True)
    print('PASS hidden View restored on manual reopen, Esc, Scale and current-tool RMB', flush=True)

    yield from manual(area, 'Tool')
    yield from choose(area, '08-already-tool', 'W', None)
    yield from manual(area, 'View')
    yield from choose(area, '09-view', 'W', 'Tool', direct=True)
    # The user's collapse supersedes a pending return to View.
    yield from collapsed_roundtrip('09a-user-collapse', 'W', 'Tool')
    yield from manual(area, 'Item')
    yield from manual(area, 'Tool')
    yield from choose(area, '09b-manual-tool', 'W', None)
    yield from manual(area, 'Item')
    yield from choose(area, '10-manual-item', 'E', 'Tool')
    yield from choose(area, '11-restore-item', 'R', 'Item')
    yield from choose(area, '12-before-manual-hide', 'R', 'Tool')
    yield from manual(area, None)
    yield from choose(area, '13-after-manual-hide', 'R', 'Tool')
    yield from choose(area, '14-respect-manual-hide', 'R', None)
    print('PASS existing Tool closes, user tab and visibility changes take priority', flush=True)

    # A command that was enabled when the root appeared may no longer be valid
    # when its mouse button is released. The center mapping also must not switch tools.
    yield from choose(area, '15-tool-changed', 'W', None, change=True)
    with override(area):
        hotbox_runtime.reload_settings(bpy.context, session={'schema_version': 1, 'settings': {
            'style': 'center', 'rows': [], 'center_buttons': {'LEFTMOUSE': 'tools.move'}}})
    assert hotbox_runtime.current_settings()['center_buttons']['LEFTMOUSE'] == 'tools.move'
    yield from choose(area, '16-mismatched-center', 'W', None, mapped=True)
    print('PASS changed tool at release and mismatched center mapping', flush=True)

    view = bpy.context.preferences.view
    view.language = 'zh_HANS'
    view.use_translate_interface = True
    yield from settle(12)
    assert bpy.app.translations.locale == 'zh_HANS'
    yield from manual(area, 'View')
    yield from choose(area, '17-zh-rotate', 'E', 'Tool')
    yield from choose(area, '18-zh-restore', 'E', 'View', direct=True)
    view.language = 'en_US'
    yield from settle(12)
    print('PASS Chinese labels use the same Tool and View category identifiers', flush=True)

    # Removing an add-on while its tab is temporarily covered should leave the
    # last valid Blender tab (View) available, without re-entering Tool.
    bpy.utils.register_class(AXISMELD_PT_sidebar_transient)
    try:
        area.tag_redraw()
        yield from settle()
        yield from manual(area, 'Temporary')
        yield from choose(area, '18b-temporary', 'E', 'Tool')
    finally:
        bpy.utils.unregister_class(AXISMELD_PT_sidebar_transient)
    area.tag_redraw()
    yield from settle()
    yield from choose(area, '18c-removed-tab', 'E', 'View')
    print('PASS removed extension tab falls back to the last valid tab', flush=True)

    # A quad area has four WINDOW regions and a single UI region.
    with override(area):
        assert bpy.ops.screen.region_quadview() == {'FINISHED'}
    yield from settle(12)
    assert sum(r.type == 'WINDOW' for r in area.regions) == 4
    yield from choose(area, '19-quad-first', 'W', 'Tool')
    yield from choose(area, '20-quad-last', 'W', 'View', pane=3)
    with override(area):
        assert bpy.ops.screen.region_quadview() == {'FINISHED'}
    yield from settle(12)
    print('PASS four viewports share one sidebar', flush=True)

    with override(area):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
    yield from settle(12)
    left, right = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)
    yield from manual(left, 'View')
    yield from manual(right, 'Item')
    yield from choose(left, '21-left', 'W', 'Tool')
    assert sidebar(right) == 'Item'
    yield from choose(right, '22-right', 'W', 'Tool')
    assert sidebar(left) == 'Tool'
    yield from choose(left, '23-left-restore', 'W', 'View')
    assert sidebar(right) == 'Tool'
    yield from choose(right, '24-right-restore', 'W', 'Item')
    assert sidebar(left) == 'View'
    print('PASS two 3D areas restore independent prior tabs', flush=True)
    bpy.types.VIEW3D_PT_active_tool.remove(panel_draw)
    print('AXISMELD_TOOL_SIDEBAR_EVENTS_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
