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
    parser.add_argument('--shelf-only', action='store_true')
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
        if args.shelf_only:
            env['AXISMELD_TEST_SHELF_ONLY'] = '1'
        command = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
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
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
    view = next(r for r in area.regions if r.type == 'WINDOW')
    tools, = (r for a in win.screen.areas if a.type == 'OUTLINER' for r in a.regions if r.type == 'TOOLS')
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
        assert dock._current(area) == 'Tool'
        with override():
            assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
        yield from settle()
        yield from click(knife, 2, batched=True)
        assert active() == 'builtin.knife' and dock._current(area) == 'Tool'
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
    assert dock._current(area) == 'Tool'
    # The options command routes through the existing W/E/R hotbox operation.
    def options():
        with override():
            assert bpy.ops.view3d.axismeld_view(action='TOOL_SETTINGS') == {'FINISHED'}
        yield from settle()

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
    assert dock._current(area) == 'Tool'
    yield from options()
    assert dock._current(area) == 'Channel Box' and not recent()
    assert dock._show(win, area, 'Attribute Editor')
    yield from settle()
    width = dock._sidebar(area).width
    for row, key in enumerate(('select_box', 'select_lasso', 'select_circle', 'move', 'rotate', 'scale')):
        yield from click(row, 2)
        assert active() == 'builtin.' + key and dock._current(area) == 'Tool' and not recent()
        if row < 3:
            yield from activate('builtin.move')
        yield from options()
        assert dock._current(area) == 'Attribute Editor' and dock._sidebar(area).width == width
    assert geometry() == initial
    print('PASS six primary tools, idempotent settings, previous page and width', flush=True)

    area.spaces.active.show_region_ui = False
    yield from settle()
    yield from click(3, 2)
    assert dock._current(area) == 'Tool'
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
    assert active() == 'builtin.cursor' and dock._current(area) == 'Tool'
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
    assert active() == 'builtin.rotate' and dock._current(area) == 'Tool'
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
