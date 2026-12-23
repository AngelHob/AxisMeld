# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the dedicated workspace with real Ctrl+A and W/E/R sidebar gestures."""
import os
from pathlib import Path
import sys
import traceback

import bpy
import numpy as np
from axismeld import property_navigation
from bl_ui import space_axismeld_dock as dock

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_image_fixture import menu_background_mask, observed_menu_rectangles

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
OUTPUT = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT / 'screenshots')).resolve()
OUTPUT.mkdir(parents=True, exist_ok=True)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.view.show_tooltips = False


def settle(count=6):
    for _ in range(count):
        yield


def panels(win, event, resume):
    from bl_ui import space_axismeld_layout as general, space_axismeld_menubar as bar
    context = bpy.context
    scale = context.preferences.system.ui_scale
    workspace = win.workspace
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')

    def switch(key, token=None, target=None):
        target = target or area
        with context.temp_override(window=win, area=target):
            return bpy.ops.screen.axismeld_change_panel(
                editor=key, token=token if token is not None else dock._panel_token(context, target))

    def state():
        space = area.spaces.active
        view = space.region_3d
        return (space.as_pointer(), tuple(view.view_location), tuple(view.view_rotation), view.view_distance,
                space.shading.type, space.overlay.show_floor, dock._current(area), dock._sidebar(area).width)

    def layout():
        return tuple((a.as_pointer(), a.x, a.y, a.width, a.height, None if a == area else a.ui_type)
                     for a in win.screen.areas)

    def popup(name, index, shot):
        header = next(r for r in area.regions if r.type == 'HEADER')
        position = (area.x + area.width // 3, area.y + area.height - round(scale * 145))
        event('MOUSEMOVE', 'NOTHING', position)
        yield from settle(4)
        with context.temp_override(window=win, area=area, region=header):
            assert 'INTERFACE' in bpy.ops.wm.call_menu(name=name)
        yield from settle(2)
        path = ['HOME'] + ['DOWN_ARROW'] * index if index >= 0 else ['END'] + ['UP_ARROW'] * -index
        for key in path:
            event(key)
            event(key, 'RELEASE')
            yield from settle(2)
        with context.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(OUTPUT / (shot + '.png'))) == {'FINISHED'}
        event('RET')
        event('RET', 'RELEASE')
        yield from settle(10)

    area.spaces.active.region_3d.view_distance = 12.75
    area.spaces.active.overlay.show_floor = False
    yield from settle()
    previous, geometry = state(), layout()
    if resume != 'uv':
        assert switch('TOPBAR') == switch('UV', token='expired') == {'CANCELLED'}
        assert bpy.ops.workspace.axismeld_layout_lock() == {'FINISHED'}
        assert switch('UV') == {'CANCELLED'}
        assert bpy.ops.workspace.axismeld_layout_lock() == {'FINISHED'}
        for other in win.screen.areas:
            if other != area:
                assert not dock._has_view(other)
                assert switch('VIEW_3D', target=other) == {'CANCELLED'}
        assert layout() == geometry and state() == previous

        # Keyboard selection in the real header menus. Restore from the Window
        # menu while there is no active 3D region to fall back to.
        yield from popup('VIEW3D_MT_axismeld_panel_group_1', 0, '10-modeling-panels')
        assert area.ui_type == 'UV' and len(context.window_manager.windows) == 1
        yield from popup(bar._MENU_NAMES['common.windows'], 0, '11-window-return')
        assert area.type == 'VIEW_3D' and state() == previous

    keys = [key for _, _, rows in general._GROUPS for key, *_ in rows]
    assert len(keys) == len(set(keys)) == 24
    assert 'VIEW_3D' in keys
    subtypes = {'GRAPH_EDITOR': 'FCURVES', 'DOPESHEET_EDITOR': 'DOPESHEET', 'FILE_BROWSER': 'FILES'}
    if resume == 'uv':
        keys = keys[:keys.index('UV') + 1]
    for key in reversed(keys):
        if key == 'VIEW_3D':
            continue
        token = dock._panel_token(context, area)
        if key == 'OUTLINER':
            # Outliner navigation must select the existing tab, never replace this view.
            outline, = (a for a in win.screen.areas if a.type == 'OUTLINER')
            identity = outline.spaces.active.as_pointer()
            assert switch(key) == {'FINISHED'}
            yield from settle(4)
            assert area.type == 'VIEW_3D' and layout() == geometry and state() == previous
            assert outline.type == 'OUTLINER' and outline.spaces.active.as_pointer() == identity
            print('PANEL_RETURN', key, flush=True)
            continue
        assert switch(key) == {'FINISHED'}, key
        yield from settle(4)
        assert area.ui_type == subtypes.get(key, key), (key, area.ui_type)
        assert dock._has_view(area) and layout() == geometry and win.workspace == workspace
        assert switch('VIEW_3D', token=token) == {'CANCELLED'}
        if key == 'UV':
            header = next(r for r in area.regions if r.type == 'HEADER')
            # The UV Editor prepends its Chinese menus and two toggles before SCREEN_BACK.
            with context.temp_override(window=win):
                path = str(OUTPUT / '11-uv-header.png')
                assert bpy.ops.screen.screenshot(filepath=path) == {'FINISHED'}
            point = (header.x + round(521 * scale), header.y + header.height // 2)
            event('MOUSEMOVE', 'NOTHING', point)
            yield from settle(3)
            event('LEFTMOUSE')
            yield from settle(2)
            event('LEFTMOUSE', 'RELEASE')
        else:
            assert switch('VIEW_3D') == {'FINISHED'}, key
        yield from settle(5)
        assert area.type == 'VIEW_3D', (key, area.ui_type)
        assert state() == previous, (key, state(), previous)
        assert layout() == geometry and len(context.window_manager.windows) == 1
        print('PANEL_RETURN', key, flush=True)
    if resume != 'uv':
        print('PASS 23 panel editors, native subtypes, header, Window menu, lock and stale token', flush=True)
    # Restore missing rows before opening the Layouts submenu.
    area.spaces.active.show_region_tool_header = False
    yield from settle()
    assert not area.spaces.active.show_region_tool_header
    yield from popup('VIEW3D_MT_axismeld_panels', 0, '12-restore-rows')
    assert area.spaces.active.show_region_header and area.spaces.active.show_region_tool_header
    assert state() == previous
    for count in (4, 0):
        yield from popup('VIEW3D_MT_axismeld_panel_layouts', 0, '12-panel-quad-' + str(count))
        assert len(area.spaces.active.region_quadviews) == count
    # End moves to Panel Editor. Three floating-window entries, the editor
    # groups and three footer commands follow Focus Panel in a main window.
    focus = -(6 + len(general._GROUPS))
    for index, command in ((focus - 1, 'maximize_panel'), (focus, 'focus_panel')):
        yield from popup('VIEW3D_MT_axismeld_panels', index, '13-' + command)
        assert win.screen.show_fullscreen
        area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with context.temp_override(window=win, area=area, region=region):
            assert bpy.ops.view3d.axismeld_panel_display(command='view.' + command) == {'FINISHED'}
        yield from settle(10)
        assert not win.screen.show_fullscreen and win.workspace == workspace
        area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
        assert layout() == geometry
    print('PASS panel menu quad view, maximize and focus', flush=True)


def reopen_panels():
    """An inactive viewport keeps native, custom and Maya sidebar choices."""
    context = bpy.context
    area, = (a for a in context.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with context.temp_override(area=area, region=region):
        assert bpy.ops.screen.area_split(direction='HORIZONTAL', factor=.5) == {'FINISHED'}
    yield from settle(10)

    class VIEW3D_PT_axismeld_test_extension(bpy.types.Panel):
        bl_space_type = 'VIEW_3D'
        bl_region_type = 'UI'
        bl_category = 'Test Extension'
        bl_label = 'Test Panel'

        def draw(self, _context):
            self.layout.label(text='Test Extension')

    def ordered():
        return sorted((a for a in context.screen.areas if a.type == 'VIEW_3D' or dock._has_view(a)),
                      key=lambda a: -a.y)

    def change(area, key):
        with context.temp_override(area=area):
            assert bpy.ops.screen.axismeld_change_panel(editor=key, token=dock._panel_token(context, area)) == {'FINISHED'}

    bpy.utils.register_class(VIEW3D_PT_axismeld_test_extension)
    try:
        yield from settle()
        assert [dock._current(a) for a in ordered()] == ['Channel Box', 'Channel Box']
        for index, pages in enumerate((('Channel Box', 'Modeling Toolkit'), ('Test Extension', 'View'))):
            for area, page, distance in zip(ordered(), pages, (23.5, 12.5)):
                area.spaces.active.region_3d.view_distance = distance
                dock._sidebar(area).active_panel_category = page
                area.tag_redraw()
            yield from settle()
            assert tuple(dock._current(a) for a in ordered()) == pages
            for area, editor in zip(ordered(), ('UV', 'GRAPH_EDITOR')):
                change(area, editor)
            yield from settle()
            path = str(ROOT / f'panels-{index}.blend')
            assert bpy.ops.wm.save_as_mainfile(filepath=path) == {'FINISHED'}
            yield from settle()
            assert bpy.ops.wm.open_mainfile(filepath=path, load_ui=True, use_scripts=False) == {'FINISHED'}
            yield from settle(15)
            top, bottom = ordered()
            assert (top.ui_type, bottom.ui_type) == ('UV', 'FCURVES')
            change(bottom, 'VIEW_3D')
            yield from settle()
            assert top.ui_type == 'UV' and bottom.type == 'VIEW_3D'
            change(top, 'VIEW_3D')
            yield from settle(10)
            restored = tuple(dock._current(a) for a in ordered())
            print('PANEL_REOPEN', pages, restored, flush=True)
            assert restored == pages
            assert tuple(a.spaces.active.region_3d.view_distance for a in ordered()) == (23.5, 12.5)
    finally:
        bpy.utils.unregister_class(VIEW3D_PT_axismeld_test_extension)


def suite():
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    win = bpy.context.window
    original = win.workspace
    wm = bpy.context.window_manager
    prefs = bpy.context.preferences
    prefs.view.language = 'en_US'
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from settle(10)
    assert not dock.is_maya(bpy.context)
    with bpy.context.temp_override(window=win):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from settle(18)
    assert win.workspace != original and win.workspace.get('axismeld_maya_layout')
    props, = (a for a in win.screen.areas if a.type == 'PROPERTIES')
    nav, = (r for r in props.regions if r.type == 'NAVIGATION_BAR')
    assert nav.alignment == 'RIGHT' and nav.width > 1 and not props.spaces.active.show_properties_tool
    original_props = props.spaces.active.as_pointer()
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region)
    region = area.axismeld_active_view_region
    assert not area.spaces.active.show_region_ui and props.x >= area.x + area.width - 2
    headers, = ([r for r in a.regions if r.type == 'HEADER'] for a in win.global_areas
                if a.type == 'TOPBAR' and sum(r.type == 'HEADER' for r in a.regions) >= 4)
    status = headers[3]
    sidebar = next(r for r in area.regions if r.type == 'UI')
    outline, = (a for a in win.screen.areas if a.type == 'OUTLINER')
    assert area.axismeld_outliner_tool
    initial_tab = outline.spaces.active.as_pointer()
    old_filter = outline.spaces.active.filter_text
    outline.spaces.active.filter_text = 'Cube'
    tool_space, = (s.as_pointer() for s in outline.spaces if s.type == 'VIEW_3D')
    yield from settle(16)
    pos = [0, 0]

    def override():
        return bpy.context.temp_override(window=win, area=area, region=region)

    def event(key, value='PRESS', point=None, **mods):
        if point is not None:
            pos[:] = map(round, point)
        win.event_simulate(type=key, value=value, x=pos[0], y=pos[1], **mods)

    def center():
        return (region.x + region.width // 3, region.y + region.height // 2)

    def check(page):
        print('DOCK', page, dock._current(area), sidebar.width, flush=True)
        assert props.type == 'PROPERTIES' and props.spaces.active.as_pointer() == original_props
        assert dock._current(area) == page, (page, sidebar.active_panel_category)
        assert not win.modal_operators, [op.bl_idname for op in win.modal_operators]

    def check_left(tool):
        assert area.axismeld_active_view_region == region
        if tool:
            assert outline.type == 'VIEW_3D' and outline.spaces.active.as_pointer() == tool_space
            assert not outline.axismeld_active_view_region
            panel, = (r for r in outline.regions if r.type == 'UI' and r.width > 40 and r.height > 1)
            with bpy.context.temp_override(window=win, area=outline, region=panel):
                assert outline.axismeld_tool_source() == area
        else:
            assert outline.type == 'OUTLINER' and outline.spaces.active.as_pointer() == initial_tab
            assert outline.spaces.active.filter_text == 'Cube'

    def button_position(page):
        scale = prefs.system.ui_scale
        if page in ('Channel Box', 'Modeling Toolkit'):
            # Properties uses 1.4-unit buttons above its native tab list.
            offset = 18 if page == 'Channel Box' else 46
            return nav.x + nav.width // 2, nav.y + nav.height - round(offset * scale)
        offset = 18 if page == 'Tool' else 38
        return status.x + status.width - round(offset * scale), status.y + status.height // 2

    def shot(name, expected_button=None):
        path = OUTPUT / (name + '.png')
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        if expected_button is not None:
            # Check the actual navigation and status buttons as well as the sidebar state.
            # A stale highlight can survive Ctrl+A until another mouse move.
            image = bpy.data.images.load(str(path), check_existing=False)
            try:
                width, height = image.size
                pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
            finally:
                bpy.data.images.remove(image)
            scale = prefs.system.ui_scale
            active = []
            for page in ('Channel Box', 'Tool', 'Attribute Editor', 'Modeling Toolkit'):
                x, y = button_position(page)
                assert 0 < x < width and 0 < y < height
                radius = round(8 * scale)
                patch = pixels[y - radius:y + radius, x - radius:x + radius]
                blue = patch[:, :, 2] - np.maximum(patch[:, :, 0], patch[:, :, 1])
                if np.count_nonzero(blue > .07) > blue.size // 5:
                    active.append(page)
            assert active == [expected_button], (name, active)
        return path

    def choose(page):
        # Exercise real click handling and captured-source lookup on both regions.
        pos = button_position(page)
        event('MOUSEMOVE', 'NOTHING', pos)
        yield from settle(3)
        event('LEFTMOUSE')
        yield from settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from settle(14)

    def swap():
        event('MOUSEMOVE', 'NOTHING', center())
        yield from settle()
        event('LEFT_CTRL', ctrl=True)
        event('A', ctrl=True)
        event('A', 'RELEASE', ctrl=True)
        event('LEFT_CTRL', 'RELEASE')
        yield from settle(10)

    def options(key, tag):
        scale = prefs.system.ui_scale
        event('MOUSEMOVE', 'NOTHING', center())
        yield from settle()
        event(key)
        yield from settle()
        event('LEFTMOUSE')
        yield from settle()
        image = bpy.data.images.load(str(shot(tag + '-hotbox')), check_existing=False)
        try:
            width, height = image.size
            pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
        finally:
            bpy.data.images.remove(image)
        boxes = observed_menu_rectangles(menu_background_mask(pixels), 60 * scale, 100 * scale)
        assert len(boxes) == 1, boxes
        x0, y0, x1, y1 = boxes[0]
        assert abs((y1-y0)/scale - ({'W': 10, 'E': 12, 'R': 11}[key] * 18 + 13.5)) <= 4
        event('MOUSEMOVE', 'NOTHING', ((x0+x1)/2, y0 + 9*scale))
        yield from settle()
        event('LEFTMOUSE', 'RELEASE')
        yield from settle(4)
        event(key, 'RELEASE')
        yield from settle(14)

    check(None)
    shot('00-default-properties')
    assert dock._show(win, area, 'Channel Box')
    yield from settle(15)
    check('Channel Box')
    regular_width = sidebar.width
    assert regular_width > 40
    resume = os.environ.get('AXISMELD_INPUT_START', 'full')
    assert resume in {'full', 'options', 'uv'}
    if resume == 'uv':
        prefs.view.language = 'zh_HANS'
        with override():
            assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
        yield from settle(10)
    else:
        if resume == 'full':
            shot('01-channels', 'Channel Box')
            with override():
                assert property_navigation.panel_available(bpy.context, 'ATTRIBUTE')[0]
            yield from swap()
            check('Attribute Editor')
            assert abs(sidebar.width - 481 * prefs.system.ui_scale) <= 3, sidebar.width
            shot('02-attributes', 'Attribute Editor')
            yield from swap()
            check('Channel Box')
            assert sidebar.width == regular_width
            yield from choose('Channel Box')
            check(None)
            yield from choose('Modeling Toolkit')
            check('Modeling Toolkit')
            shot('03-modeling', 'Modeling Toolkit')
            for page in ('View', 'Item'):
                sidebar.active_panel_category = page
                area.tag_redraw()
                yield from settle()
                check(page)
            check_left(False)
            yield from choose('Tool')
            check_left(True)
            check('Item')
            assert sidebar.width == regular_width
            with override():
                assert bpy.ops.screen.axismeld_focus_outliner('EXEC_DEFAULT', False) == {'FINISHED'}
            yield from settle(10)
            check_left(False)
            check('Item')
            yield from choose('Attribute Editor')
            check('Attribute Editor')
        else:
            yield from choose('Attribute Editor')
        before = sidebar.width
        # Blender only exposes the resize handle alongside visible panel content.
        edge = (sidebar.x, sidebar.y + sidebar.height - round(68 * prefs.system.ui_scale))
        event('MOUSEMOVE', 'NOTHING', edge)
        yield from settle(3)
        event('LEFTMOUSE')
        yield from settle(2)
        event('MOUSEMOVE', 'NOTHING', (edge[0] - 60, edge[1]))
        yield from settle()
        event('LEFTMOUSE', 'RELEASE')
        yield from settle(10)
        print('DOCK_WIDTH', before, sidebar.width, flush=True)
        assert sidebar.width >= before + 30
        custom_width = sidebar.width
        if resume == 'full':
            with override():
                assert bpy.ops.screen.axismeld_properties_window('EXEC_DEFAULT', False) == {'FINISHED'}
            yield from settle(12)
            child, = (w for w in wm.windows if w != win)
            assert child.screen.areas[0].type == 'PROPERTIES'
            with bpy.context.temp_override(window=child):
                assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
            yield from settle(12)
            check('Attribute Editor')
            prefs.view.language = 'zh_HANS'
            yield from settle(10)
            shot('04-attributes-zh', 'Attribute Editor')
            yield from swap()
            check('Channel Box')
            assert sidebar.width == regular_width
            shot('05-channels-zh', 'Channel Box')
        else:
            prefs.view.language = 'zh_HANS'
            yield from settle(10)
            yield from choose('Channel Box')
        saved_colors = []
        for colors in (prefs.themes[0].user_interface.wcol_menu,
                       prefs.themes[0].user_interface.wcol_menu_back,
                       prefs.themes[0].user_interface.wcol_menu_item):
            saved_colors.append((colors, tuple(colors.inner), tuple(colors.inner_sel)))
            colors.inner = colors.inner_sel = (.8, .04, .65, 1)
        for key, page in (('W', 'Channel Box'), ('E', 'Attribute Editor'), ('R', 'Modeling Toolkit')):
            if dock._current(area) != page:
                yield from choose(page)
            check(page)
            expected_width = custom_width if page == 'Attribute Editor' else regular_width
            assert sidebar.width == expected_width
            check_left(False)
            yield from options(key, key + '-open')
            check_left(True)
            check(page)
            assert sidebar.width == expected_width
            yield from options(key, key + '-restore')
            check_left(False)
            check(page)
            assert sidebar.width == expected_width
        for colors, inner, selected in saved_colors:
            colors.inner = inner
            colors.inner_sel = selected
        if resume == 'full':
            print('PASS Ctrl+A, native pages, independent Properties and W/E/R returns', flush=True)
        else:
            print('PASS W/E/R returns', flush=True)
        with override():
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        yield from settle()
        shot('06-modeling-edit')
        yield from choose('Channel Box')
        check('Channel Box')
        yield from swap()
        check('Attribute Editor')
        with override():
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            assert bpy.ops.object.armature_add(enter_editmode=True) == {'FINISHED'}
        yield from settle()
        yield from swap()
        check('Channel Box')
        shot('07-armature')
        with override():
            assert bpy.ops.object.mode_set(mode='POSE') == {'FINISHED'}
        yield from settle()
        shot('08-pose')
        yield from swap()
        check('Attribute Editor')
        with override():
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
        yield from settle()
        yield from swap()
        check('Channel Box')
        shot('09-empty')
        print('PASS edit mesh, armature, pose and empty selection', flush=True)
    outline.spaces.active.filter_text = old_filter
    yield from panels(win, event, resume)
    original_name = original.name
    yield from reopen_panels()
    win = bpy.context.window
    original = bpy.data.workspaces[original_name]
    win.workspace = original
    yield from settle(12)
    assert not dock.is_maya(bpy.context) and win.workspace == original
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    with bpy.context.temp_override(window=win, area=area):
        token = dock._panel_token(bpy.context, area)
        assert bpy.ops.screen.axismeld_change_panel(editor='UV', token=token) == {'CANCELLED'}
    print('AXISMELD_DOCK_PASS' if resume == 'full' else 'AXISMELD_DOCK_PARTIAL', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1, persistent=True)
