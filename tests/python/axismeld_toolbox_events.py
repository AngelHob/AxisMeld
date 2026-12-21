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
        assert bpy.ops.axismeld.maya_layout() == {'FINISHED'}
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

    def check_tool(right='Channel Box'):
        assert outline.type == 'VIEW_3D' and not outline.axismeld_active_view_region
        assert area.axismeld_active_view_region == view and dock._current(area) == right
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
            assert win.axismeld_toolbox_visible
            assert not any(r.type == 'TOOLS' and r.width > 1 and r.height > 1 for r in area.regions)
            source = layout._source(context)
            assert source.area == area and source.region == view
            _, rows, current, stamp = layout._mode_tools(source)
            assert stamp and current == active()
            # Twelve fixed buttons including the recall slot. At 1x the four
            # section gaps use int(6 * 1.3) scaled by 1.55, the small gaps half that.
            offset = 22 + 12 * 31 + 4 * 11
            buttons = {}
            for row in rows:
                if not row:
                    offset += 5
                    continue
                item, group = row
                assert item.idname not in buttons and item.idname not in layout._toolbox_fixed
                buttons[item.idname] = ((tools.x + tools.width // 2, tools.y + tools.height - offset),
                                        tuple(t.idname for t in group if t))
                offset += 31
            print('MODE BUTTONS', context.mode, buttons, flush=True)
            return buttons

        buttons = mode_rows()
        assert buttons['builtin.annotate'][1] == ('builtin.annotate', 'builtin.annotate_line',
                                                  'builtin.annotate_polygon', 'builtin.annotate_eraser')
        assert buttons['builtin.primitive_cube_add'][1] == (
            'builtin.primitive_cube_add', 'builtin.primitive_cone_add', 'builtin.primitive_cylinder_add',
            'builtin.primitive_quad_sphere_add', 'builtin.primitive_uv_sphere_add', 'builtin.primitive_ico_sphere_add')
        assert buttons['builtin.breakdowner'][1] == ('builtin.breakdowner', 'builtin.push', 'builtin.relax')
        assert 'builtin.bevel' not in buttons
        shot('mode-object')
        for name in ('builtin.annotate', 'builtin.measure'):
            yield from click(buttons[name][0])
            assert active() == recent() == name and context.mode == 'OBJECT'

        # Observe actual menu draws, without changing any button or invoking a tool directly.
        drawn = []

        def observe(self, ctx):
            button = ctx.button_operator
            drawn.append((button.toolbox_id, button.toolbox_source))

        menu = layout.AXISMELD_MT_toolbox_group
        menu.append(observe)
        try:
            for name in ('builtin.annotate', 'builtin.primitive_cube_add', 'builtin.breakdowner'):
                point = buttons[name][0]
                stamp = layout._mode_tools(layout._source(context))[3]
                drawn.clear()
                post(point, 0x0200)
                yield from settle(3)
                post(point, 0x0201)
                yield from settle(32)
                shot('hold-' + name)
                assert drawn and set(drawn) == {(name, stamp)}, (name, drawn)
                assert active() == 'builtin.measure'
                post(point, 0x0202)
                yield from settle(8)
                assert active() == 'builtin.measure'
                # Repeat and slide into the second row of the side popup.
                post(point, 0x0201)
                yield from settle(18)
                sub = point[0] + 80, point[1] - 12
                post(sub, 0x0200)
                yield from settle(4)
                post(sub, 0x0202)
                yield from settle(8)
                chosen = buttons[name][1][1]
                assert active() == recent() == chosen, (name, active(), recent(), chosen)
                assert mode_rows()[chosen][0] == point
                yield from click(buttons['builtin.measure'][0])
                assert active() == 'builtin.measure'
        finally:
            menu.remove(observe)

        with override():
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        yield from settle(12)
        assert context.mode == 'EDIT_MESH'
        edit = mode_rows()
        assert 'builtin.breakdowner' not in edit
        yield from click(edit['builtin.bevel'][0])
        assert active() == recent() == 'builtin.bevel'
        shot('mode-edit')
        last = list(edit)[-1]
        assert edit[last][0][1] < tools.y
        x, y = edit['builtin.bevel'][0]
        start = tools.view2d.region_to_view(0, 0)
        for _ in range(20):
            win.event_simulate(type='WHEELDOWNMOUSE', value='PRESS', x=x, y=y)
            yield
        yield from settle(10)
        end = tools.view2d.region_to_view(0, 0)
        print('TOOLBOX SCROLL', start, end, last, flush=True)
        shot('mode-scroll')
        assert end[1] < start[1]
        yield from click((x, tools.y + 24))
        assert active() == last, (active(), last)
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
    assert dock._current(area) == 'Channel Box' and properties.spaces.active.as_pointer() == original_properties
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
    # The empty recent slot is inert. Button activation requires a release inside it.
    yield from click(6.35, 2)
    assert active() == 'builtin.select_box' and dock._current(area) == 'Channel Box'
    point = position(3)
    post(point, 0x0200)
    post(point, 0x0201)
    yield from settle(2)
    assert active() == 'builtin.select_box'
    post(position(4), 0x0200)
    post(position(4), 0x0202)
    yield from settle()
    assert active() == 'builtin.select_box' and dock._current(area) == 'Channel Box'
    yield from click(3)
    assert active() == 'builtin.move'
    assert dock._current(area) == 'Channel Box'
    yield from click(4, 2)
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
    yield from click(5, 2)
    check_tool()
    yield from options()
    assert dock._current(area) == 'Channel Box' and not recent()
    assert dock._show(win, area, 'Attribute Editor')
    yield from settle()
    width = dock._sidebar(area).width
    for row, key in enumerate(('select_box', 'select_lasso', 'select_circle', 'move', 'rotate', 'scale')):
        yield from click(row, 2)
        assert active() == 'builtin.' + key and not recent()
        check_tool('Attribute Editor')
        if row < 3:
            yield from activate('builtin.move')
        yield from options()
        assert dock._current(area) == 'Attribute Editor' and dock._sidebar(area).width == width
    assert geometry() == initial
    print('PASS six primary tools, idempotent settings, previous page and width', flush=True)

    area.spaces.active.show_region_ui = False
    yield from settle()
    yield from click(3, 2)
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
    yield from click(6.35)
    assert active() == 'builtin.measure' and dock._current(area) == 'Channel Box'
    yield from activate('builtin.cursor')
    yield from click(3)
    assert recent() == 'builtin.cursor'
    with override():
        for invalid in ('builtin.measure', 'object.delete', 'builtin.invalid'):
            assert bpy.ops.axismeld.shelf_action('EXEC_DEFAULT', False, recent=invalid) == {'CANCELLED'}
        assert active() == 'builtin.move' and geometry() == initial
    yield from click(6.35, 2)
    assert active() == 'builtin.cursor'
    check_tool()
    yield from activate('builtin.scale')
    yield from options()
    assert dock._current(area) == 'Channel Box'
    assert geometry() == initial
    print('PASS hidden sidebar, recent tool recall, replacement and settings', flush=True)

    with override():
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    yield from settle()
    assert recent() is None
    yield from activate('builtin.knife')
    assert recent() == 'builtin.knife'
    yield from click(0)
    yield from click(6.35)
    assert active() == 'builtin.knife' and not win.modal_operators
    shot('04-edit')
    with override():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    yield from settle()
    assert recent() == 'builtin.cursor' and geometry() == initial
    print('PASS mode isolation and no geometry replay', flush=True)
    yield from click(4, 2, batched=True)
    assert active() == 'builtin.rotate'
    check_tool()
    yield from options()
    assert dock._current(area) == 'Channel Box'
    # Fast double-clicks on the original Transform button remain ordinary activations.
    yield from click(7.35, 2)
    assert active() == 'builtin.transform' and recent() == 'builtin.cursor'
    assert dock._current(area) == 'Channel Box' and geometry() == initial
    win.workspace = original
    yield from settle(12)
    assert not layout.is_maya(context)
    assert bpy.ops.axismeld.shelf_action('EXEC_DEFAULT', False, recent='builtin.cursor') == {'CANCELLED'}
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
