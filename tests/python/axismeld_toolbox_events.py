# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Win32 toolbox replay. Use run_private without --enable-event-simulate (it suppresses double-clicks)."""
import ctypes as C
from ctypes import wintypes as W
import os
from pathlib import Path
import sys
import traceback

def run():
    import argparse
    import hashlib
    import json
    import tempfile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    cases = parser.add_mutually_exclusive_group()
    cases.add_argument('--shelf-only', action='store_true')
    cases.add_argument('--mode-tools', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('The desktop replay requires Windows')
    script = Path(__file__).resolve()
    sys.path[:0] = [str(script.parent), str(Path.cwd() / 'tests' / 'python')]
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    log = output / 'events.log'
    with tempfile.TemporaryDirectory(prefix='toolbox-', dir=output) as temp:
        env = isolated_environment(temp)
        env['AXISMELD_TEST_ARTIFACTS'] = str(output)
        env.pop('AXISMELD_TEST_MODE_TOOLS', None)
        env.pop('AXISMELD_TEST_SHELF_ONLY', None)
        if args.mode_tools:
            env['AXISMELD_TEST_MODE_TOOLS'] = '1'
        if args.shelf_only:
            env['AXISMELD_TEST_SHELF_ONLY'] = '1'
        command = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
                   *(['--enable-event-simulate'] if args.mode_tools else []),
                   '--window-border', '--window-geometry', '80', '80', '1640', '960',
                   '--python-exit-code', '1', '--python', str(script)]
        result = run_private(command, env, log)
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    text = log.read_text(encoding='utf-8', errors='replace')
    print(text, flush=True)
    result['passed'] = not result['returncode'] and 'AXISMELD_TOOLBOX_PASS' in text and 'Traceback' not in text
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    run()
    raise SystemExit(0)


import bpy
from bl_ui import space_axismeld_dock as dock, space_axismeld_layout as layout

user = C.WinDLL('user32', use_last_error=True)
tid = C.WinDLL('kernel32').GetCurrentThreadId()
user.GetThreadDesktop.restype = W.HANDLE
user.GetUserObjectInformationW.argtypes = (W.HANDLE, W.INT, W.LPVOID, W.DWORD, W.LPVOID)
user.GetWindowThreadProcessId.argtypes = (W.HWND, C.POINTER(W.DWORD))
user.GetClassNameW.argtypes = (W.HWND, W.LPWSTR, W.INT)
user.IsWindowVisible.argtypes = (W.HWND,)
user.PostMessageW.argtypes = (W.HWND, W.UINT, W.WPARAM, W.LPARAM)
name = C.create_unicode_buffer(128)
assert user.GetUserObjectInformationW(user.GetThreadDesktop(tid), 2, name, C.sizeof(name), None)
assert name.value == os.environ['AXISMELD_TEST_DESKTOP'] and name.value != 'Default'
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(root)
assert not bpy.app.background and not bpy.data.filepath
output = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
prefs = bpy.context.preferences
prefs.use_preferences_save = False
prefs.view.show_splash = False
prefs.view.show_tooltips = False


def owned(hwnd):
    pid = W.DWORD()
    return user.GetWindowThreadProcessId(hwnd, C.byref(pid)) == tid and pid.value == os.getpid()


def application_window():
    handles = []

    @C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def visit(hwnd, _data):
        label = C.create_unicode_buffer(64)
        if (owned(hwnd) and user.IsWindowVisible(hwnd) and
                user.GetClassNameW(hwnd, label, len(label)) and label.value == 'GHOST_WindowClass'):
            handles.append(hwnd)
        return True

    assert user.EnumThreadWindows(tid, visit, 0)
    handle, = handles
    return handle


def settle(count=6):
    for _ in range(count):
        yield


def suite():
    context = bpy.context
    win = context.window
    original = win.workspace
    prefs.view.language = 'en_US'
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from settle(10)
    with context.temp_override(window=win):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from settle(20)
    assert layout.is_maya(context) and win.workspace != original
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region)
    view = area.axismeld_active_view_region
    properties, = (a for a in win.screen.areas if a.type == 'PROPERTIES')
    nav, = (r for r in properties.regions if r.type == 'NAVIGATION_BAR')
    assert nav.alignment == 'RIGHT' and nav.width > 1
    assert not properties.spaces.active.show_properties_tool
    assert not area.spaces.active.show_region_ui and dock._current(area) is None
    original_properties = properties.spaces.active.as_pointer()
    outline, = (a for a in win.screen.areas if a.type == 'OUTLINER')
    original_outline = outline.spaces.active.as_pointer()
    assert area.axismeld_outliner_tool
    outline.spaces.active.filter_text = 'Cube'

    def channel_visible():
        # Common owns the Channel Box in the default layout. The N sidebar
        # remains independent and may show the Attribute Editor at the same time.
        with context.temp_override(window=win, area=area, region=view):
            return (dock.channel_host.channel_area(context) == properties and
                    dock._current(properties) == dock._CHANNEL and
                    properties.spaces.active.as_pointer() == original_properties)

    def check_tool(sidebar=None):
        assert channel_visible()
        assert outline.type == 'VIEW_3D' and not outline.axismeld_active_view_region
        assert area.axismeld_active_view_region == view and dock._current(area) == sidebar
        assert properties.spaces.active.as_pointer() == original_properties
        assert not properties.spaces.active.show_properties_tool and nav.alignment == 'RIGHT'
        assert [s.as_pointer() for s in outline.spaces if s.type == 'OUTLINER'] == [original_outline]
        panel, = (r for r in outline.regions if r.type == 'UI' and r.width > 1 and r.height > 1)
        with context.temp_override(window=win, area=outline, region=panel):
            assert outline.axismeld_tool_source() == area
            assert layout._source(context).area == area

    def check_outline():
        assert outline.type == 'OUTLINER' and outline.spaces.active.as_pointer() == original_outline
        assert outline.spaces.active.filter_text == 'Cube'

    assert win.axismeld_toolbox_visible
    tools, = (r for a in win.global_areas if a.type == 'TOPBAR' for r in a.regions if r.type == 'TOOLS')
    assert tools.width > 1 and tools.height > 1
    assert not any(r.type == 'TOOLS' and r.width > 1 and r.height > 1 for r in area.regions)
    scale = prefs.system.ui_scale
    hwnd = application_window()
    # The disposable desktop is never brought to the foreground. Notify GHOST locally so
    # inactive-window clicks do not obtain coordinates from the interactive cursor.
    assert user.PostMessageW(hwnd, 0x0006, 1, 0)
    yield from settle(6)

    def override():
        return context.temp_override(window=win, area=area, region=view)

    def active():
        return win.workspace.tools.from_space_view3d_mode(context.mode).idname

    def recent():
        item = layout._recent_item(layout._source(context))
        return item.idname if item else None

    def shot(tag):
        with context.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(output / (tag + '.png'))) == {'FINISHED'}

    def post(point, message):
        x, y = point
        assert owned(hwnd) and 0 <= x < win.width and 0 <= y < win.height
        # A posted WM_LBUTTONDOWN cannot hold the OS mouse button down on a private
        # desktop. Feed held gestures through Blender's own event queue instead.
        if os.environ.get('AXISMELD_TEST_MODE_TOOLS'):
            win.event_simulate(type='MOUSEMOVE' if message == 0x0200 else 'LEFTMOUSE',
                               value={0x0200: 'NOTHING', 0x0201: 'PRESS', 0x0202: 'RELEASE'}[message],
                               x=x, y=y)
            return
        value = x | ((win.height - y - 1) << 16)
        assert user.PostMessageW(hwnd, message, int(message == 0x0201), value)

    def position(index):
        return tools.x + tools.width // 2, tools.y + tools.height - round((22 + 31 * index) * scale)

    def click(index, count=1, *, batched=False):
        point = index if isinstance(index, tuple) else position(index)
        post(point, 0x0200)
        yield from settle(3)
        for click_index in range(count):
            if click_index and not batched:
                yield from settle(2)
            post(point, 0x0200)
            post(point, 0x0201)
            post(point, 0x0202)
        yield from settle(9)
        print('CLICK', point, count, active(), recent(), dock._current(area), flush=True)

    print('START', active(), recent(), dock._current(area), scale, tools.x, tools.y, tools.width, tools.height,
          flush=True)
    if os.environ.get('AXISMELD_TEST_MODE_TOOLS'):
        assert context.mode == 'OBJECT' and scale == 1
        initial = tuple(bpy.data.objects), len(context.active_object.data.vertices)

        def mode_rows():
            import json
            from axismeld import hotbox_runtime, toolbox_tools
            assert win.axismeld_toolbox_visible
            assert not any(r.type == 'TOOLS' and r.width > 1 and r.height > 1 for r in area.regions)
            with override():
                doc = json.loads(hotbox_runtime.snapshot(context))
                pane = next(n for n in doc['menus'] if n['id'] == 'pane')
                if view.width < 900 * scale:
                    entries = next(n for n in pane['children'] if n['id'] == 'pane.panels')['children'][0]
                else:
                    entries = pane['children'][-1]
                assert entries['id'] == 'mode_tools', [n['id'] for n in pane['children']]
                expected = [name for name, _ in layout._toolbox_catalog(context) if name not in layout._toolbox_fixed]
                choices = [(toolbox_tools.resolve_mode_tool(context, n['command'])[1], n['command'])
                           for n in entries['children'][1:]]
                assert [name for name, command in choices] == expected
                print('MODE TOOLS', context.mode, expected, flush=True)
                return dict(choices)

        def activate_from_menu(name):
            command = mode_rows()[name]
            with override():
                assert bpy.ops.wm.axismeld_hotbox_dispatch('EXEC_DEFAULT', False, command=command) == {'FINISHED'}
            yield from settle(8)
            assert active() == recent() == name, (active(), recent(), name)
            return command

        center = view.x + view.width // 2, view.y + view.height // 2

        def event(kind, value='PRESS', point=center, **kw):
            win.event_simulate(type=kind, value=value, x=point[0], y=point[1], **kw)

        def tap(kind):
            event(kind)
            event(kind, 'RELEASE')

        if os.environ.get('AM_HOTBOX_MODES'):
            import numpy as np
            sys.path.insert(0, str(Path(__file__).parent))
            from axismeld_hotbox_image_fixture import menu_background_mask, observed_menu_rectangles

            def rectangles(label, min_w, min_h):
                shot(label)
                image = bpy.data.images.load(str(output / (label + '.png')), check_existing=False)
                try:
                    w, h = image.size
                    pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(h, w, 4)
                    return observed_menu_rectangles(menu_background_mask(pixels), min_w, min_h)
                finally:
                    bpy.data.images.remove(image)

            theme = prefs.themes[0].user_interface
            for colors in (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item):
                colors.inner = (.8, .04, .65, 1)
                colors.inner_sel = (.8, .04, .65, 1)
            for domain in ('OBJECT', 'EDIT_MESH'):
                if domain == 'EDIT_MESH':
                    with override():
                        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
                    yield from settle(10)
                event('MOUSEMOVE', 'NOTHING')
                tap('W')
                yield from settle(6)
                assert active() == 'builtin.move'
                tools_in_order = list(mode_rows())
                event('SPACE')
                yield from settle(24)
                # Narrow layouts wrap the modeling titles above the center.
                # The Pane row always follows Common in this factory layout.
                rows = {}
                for box in rectangles(domain + '-root', 20, 25):
                    middle = (box[1] + box[3]) // 2
                    if center[1] < middle < center[1] + 260 and box[3] - box[1] <= 35:
                        rows.setdefault(middle, []).append(box)
                bands = sorted((y for y, row in rows.items() if len(row) >= 3), reverse=True)
                assert len(bands) >= 2, rows
                boxes = rows[bands[1]]
                print('PANE ROW', boxes, flush=True)
                narrow = view.width < 900 * scale
                # Scene geometry under translucent Show/Renderer titles can split their masks.
                # The rightmost title is Panels or Mode Tools, checked by the selected tool below.
                assert boxes and boxes[-1][0] > center[0] + 120, boxes
                x, y, right, top = boxes[-1]
                title = (x + right) // 2, (y + top) // 2
                event('MOUSEMOVE', 'NOTHING', title)
                yield from settle(3)
                event('LEFTMOUSE', point=title)
                yield from settle(6)
                columns = rectangles(domain + '-choices', 130, 80)
                print('MODE COLUMNS', columns, flush=True)
                assert columns
                x, y, right, top = columns[0]
                if narrow:
                    # Mode Tools is the first entry in Panels on small viewports.
                    event('MOUSEMOVE', 'NOTHING', ((x + right) // 2, top - 12))
                    yield from settle(16)
                    nested = rectangles(domain + '-nested', 130, 80)
                    print('MODE SUBMENU', nested, flush=True)
                    # Edit Mesh overflows into a second column and repositions Panels.
                    # In both tested modes the first tool column is taller than Panels.
                    first, = [b for b in nested if b[3] - b[1] > top - y]
                    x, y, right, top = first
                # First row is Search. Select the first registered non-fixed tool.
                target = (x + right) // 2, top - 36
                event('MOUSEMOVE', 'NOTHING', target)
                yield from settle(5)
                event('LEFTMOUSE', 'RELEASE', target)
                yield from settle(4)
                event('SPACE', 'RELEASE', target)
                yield from settle(8)
                assert active() == tools_in_order[0], (active(), tools_in_order)
                assert not win.modal_operators and context.mode == domain
                assert initial == (tuple(bpy.data.objects), len(context.active_object.data.vertices))
            print('AXISMELD_TOOLBOX_PASS', flush=True)
            return

        def sequence():
            original_delay = prefs.inputs.mouse_double_click_time
            try:
                prefs.inputs.mouse_double_click_time = 900
                event('MOUSEMOVE', 'NOTHING')
                tap('W')
                yield from settle(3)
                assert active() == 'builtin.move'
                for key in ('box', 'lasso', 'circle', 'box'):
                    event('MOUSEMOVE', 'NOTHING', (center[0] + 2, center[1]))
                    event('Q')
                    event('Q', repeat=True)
                    event('Q', 'RELEASE')
                    yield from settle(2)
                    print('Q SEQUENCE', context.mode, key, active(), flush=True)
                    assert active() == 'builtin.select_' + key and not win.modal_operators
                tap('LEFTMOUSE')
                tap('Q')
                yield from settle(3)
                assert active() == 'builtin.select_box'
                tap('Q')
                yield from settle(3)
                assert active() == 'builtin.select_lasso'
                yield from settle(40)
                tap('Q')
                yield from settle(3)
                assert active() == 'builtin.select_box'
                tap('W')
                event('Q')
                yield from settle(3)
                event('LEFTMOUSE')
                yield from settle(4)
                assert any(op.bl_idname == 'VIEW3D_OT_axismeld_hotbox' for op in win.modal_operators)
                event('LEFTMOUSE', 'RELEASE')
                event('Q', 'RELEASE')
                tap('Q')
                yield from settle(4)
                assert active() == 'builtin.select_box' and not win.modal_operators
            finally:
                prefs.inputs.mouse_double_click_time = original_delay

        yield from sequence()
        # Observe both native menus drawing the three registered choices.
        rows_drawn = []
        draw_button = layout._mode_button

        def trace(column, item, *args, **kwargs):
            if kwargs.get('menu'):
                rows_drawn.append(item.idname)
            return draw_button(column, item, *args, **kwargs)

        layout._mode_button = trace
        try:
            point = position(0)
            expected = ['builtin.select_box', 'builtin.select_lasso', 'builtin.select_circle']
            for kind in ('LEFTMOUSE', 'RIGHTMOUSE'):
                rows_drawn.clear()
                event('MOUSEMOVE', 'NOTHING', point)
                yield from settle(3)
                event(kind, point=point)
                if kind == 'RIGHTMOUSE':
                    event(kind, 'RELEASE', point)
                yield from settle(30)
                shot('select-' + kind)
                assert rows_drawn[:3] == expected, rows_drawn
                if kind == 'LEFTMOUSE':
                    sub = point[0] + 80, point[1] - 12
                    event('MOUSEMOVE', 'NOTHING', sub)
                    yield from settle(4)
                    event(kind, 'RELEASE', sub)
                else:
                    event('ESC', point=point)
                    event('ESC', 'RELEASE', point)
                yield from settle(8)
                assert active() == 'builtin.select_lasso', active()
        finally:
            layout._mode_button = draw_button
        yield from click(0)
        assert active() == 'builtin.select_lasso'
        shot('select-lasso')
        buttons = mode_rows()
        assert 'builtin.annotate' in buttons and 'builtin.primitive_cube_add' in buttons
        assert 'builtin.bevel' not in buttons
        shot('mode-object')
        for name in ('builtin.annotate', 'builtin.measure'):
            yield from activate_from_menu(name)
        # A position formerly occupied by a mode-specific tool must have no action.
        yield from click(11)
        assert active() == 'builtin.measure'
        event('MOUSEMOVE', 'NOTHING')
        tap('Q')
        yield from settle(4)
        tap('Y')
        yield from settle(5)
        assert active() == 'builtin.measure', active()
        with override():
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        yield from settle(12)
        assert context.mode == 'EDIT_MESH'
        yield from sequence()
        edit = mode_rows()
        assert 'builtin.breakdowner' not in edit
        assert {'builtin.axismeld_connect', 'builtin.rip_region', 'builtin.measure', 'builtin.bevel'} <= edit.keys()
        with override():
            assert bpy.ops.wm.axismeld_hotbox_dispatch(
                'EXEC_DEFAULT', False, command=buttons['builtin.annotate']) == {'CANCELLED'}
        yield from activate_from_menu('builtin.bevel')
        shot('mode-edit')
        yield from click(11)
        assert active() == 'builtin.bevel'
        with override():
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        yield from settle(12)
        assert context.mode == 'OBJECT' and active() == recent() == 'builtin.measure'
        assert initial == (tuple(bpy.data.objects), len(context.active_object.data.vertices))
        assert not win.modal_operators
        print('AXISMELD_TOOLBOX_PASS', flush=True)
        return

    shot('00-default-properties')
    assert dock._show(win, area, 'Channel Box')
    yield from settle(15)
    assert channel_visible() and dock._current(area) is None
    if os.environ.get('AXISMELD_TEST_SHELF_ONLY'):
        # Real Win32 press timing is required for KM_DBL_CLICK. Restrict this
        # fixture to the factory one-row Poly Modeling shelf at UI scale 1.
        from bl_ui import space_axismeld_shelf as shelf
        from axismeld import shelf_config
        tab = shelf.active(context)
        assert scale == 1 and tab == 'Poly Modeling'
        keys = [shelf_config.action(item) for item in shelf.pages()[tab]]
        assert keys[14] == 'bevel' and keys[16] == 'knife'
        before = (len(bpy.data.objects), len(context.active_object.data.vertices))
        bevel = (474, win.height - 97)
        knife = (542, win.height - 97)
        yield from click(bevel, 2)
        shot('shelf-settings')
        assert context.mode == 'EDIT_MESH' and active() == 'builtin.bevel'
        check_tool()
        with override():
            assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
        yield from settle()
        yield from click(knife, 2, batched=True)
        assert active() == 'builtin.knife'
        check_tool()
        assert before == (len(bpy.data.objects), len(context.active_object.data.vertices))
        assert context.active_object.data.total_vert_sel == before[1]
        print('AXISMELD_TOOLBOX_PASS', flush=True)
        return

    shot('01-initial')
    # Transform immediately follows Scale, even with an empty recent record.
    assert active() == 'builtin.select_box' and channel_visible() and dock._current(area) is None
    point = position(1)
    post(point, 0x0200)
    post(point, 0x0201)
    yield from settle(2)
    assert active() == 'builtin.select_box'
    post(position(2), 0x0200)
    post(position(2), 0x0202)
    yield from settle()
    assert active() == 'builtin.select_box' and channel_visible() and dock._current(area) is None
    yield from click(1)
    assert active() == 'builtin.move'
    assert channel_visible() and dock._current(area) is None
    yield from click(2, 2)
    shot('02-double')
    assert active() == 'builtin.rotate'
    check_tool()
    # The options command routes through the existing W/E/R hotbox operation.
    def options():
        with override():
            assert bpy.ops.view3d.axismeld_view(action='TOOL_SETTINGS') == {'FINISHED'}
        yield from settle()
        check_outline()

    def activate(idname):
        with override():
            assert bpy.ops.wm.tool_set_by_id(name=idname, cycle=False) == {'FINISHED'}
        yield from settle()
        assert active() == idname

    def geometry():
        cube = context.active_object
        return (cube.name, tuple(context.selected_objects), tuple(tuple(row) for row in cube.matrix_world),
                len(context.scene.objects), tuple(tuple(v.co) for v in cube.data.vertices),
                len(cube.data.edges), len(cube.data.polygons))

    initial = geometry()
    yield from click(3, 2)
    check_tool()
    yield from options()
    assert channel_visible() and dock._current(area) is None and not recent()
    assert dock._show(win, area, 'Attribute Editor')
    yield from settle()
    width = dock._sidebar(area).width
    for key in ('select_box', 'select_lasso', 'select_circle', 'move', 'rotate', 'scale'):
        row = {'move': 1, 'rotate': 2, 'scale': 3}.get(key, 0)
        if not row:
            yield from activate('builtin.' + key)
        yield from click(row, 2)
        assert active() == 'builtin.' + key and not recent()
        check_tool('Attribute Editor')
        if not row:
            yield from activate('builtin.move')
        yield from options()
        assert dock._current(area) == 'Attribute Editor' and dock._sidebar(area).width == width
    assert geometry() == initial
    print('PASS six primary tools, idempotent settings, previous page and width', flush=True)

    area.spaces.active.show_region_ui = False
    yield from settle()
    yield from click(1, 2)
    check_tool(None)
    yield from options()
    assert not area.spaces.active.show_region_ui
    assert dock._show(win, area, 'Channel Box')
    yield from settle()
    yield from activate('builtin.measure')
    assert recent() == 'builtin.measure', recent()
    yield from click(0)
    shot('03-recent')
    assert active() == 'builtin.select_box' and recent() == 'builtin.measure'
    yield from click(4.35)
    assert active() == 'builtin.transform' and channel_visible() and dock._current(area) is None
    yield from activate('builtin.cursor')
    yield from click(1)
    assert recent() == 'builtin.cursor'
    with override():
        for invalid in ('builtin.measure', 'object.delete', 'builtin.invalid'):
            assert bpy.ops.wm.axismeld_shelf_action('EXEC_DEFAULT', False, recent=invalid) == {'CANCELLED'}
        assert active() == 'builtin.move' and geometry() == initial
    with override():
        assert bpy.ops.wm.axismeld_shelf_action('EXEC_DEFAULT', False, recent='builtin.cursor') == {'FINISHED'}
    yield from settle()
    assert active() == 'builtin.cursor'
    assert channel_visible() and dock._current(area) is None
    assert geometry() == initial
    print('PASS hidden sidebar, recent tool recall, replacement and settings', flush=True)

    with override():
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    yield from settle()
    assert recent() is None
    yield from activate('builtin.knife')
    assert recent() == 'builtin.knife'
    yield from click(0)
    with override():
        assert bpy.ops.wm.axismeld_shelf_action('EXEC_DEFAULT', False, recent='builtin.knife') == {'FINISHED'}
    yield from settle()
    assert active() == 'builtin.knife' and not win.modal_operators
    shot('04-edit')
    with override():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    yield from settle()
    assert recent() == 'builtin.cursor' and geometry() == initial
    print('PASS mode isolation and no geometry replay', flush=True)
    yield from click(2, 2, batched=True)
    assert active() == 'builtin.rotate'
    check_tool()
    yield from options()
    assert channel_visible() and dock._current(area) is None
    # Fast double-clicks on the original Transform button remain ordinary activations.
    yield from click(4.35, 2)
    assert active() == 'builtin.transform' and recent() == 'builtin.cursor'
    assert channel_visible() and dock._current(area) is None and geometry() == initial
    win.workspace = original
    yield from settle(12)
    assert not layout.is_maya(context)
    assert bpy.ops.wm.axismeld_shelf_action('EXEC_DEFAULT', False, recent='builtin.cursor') == {'CANCELLED'}
    print('PASS same-frame double-click, fixed Transform and native workspace', flush=True)
    print('AXISMELD_TOOLBOX_PASS', flush=True)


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


bpy.app.timers.register(tick, first_interval=1.0)
