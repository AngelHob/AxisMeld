# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Restore floating editors on a disposable Windows desktop, without a project file."""
import argparse
import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import sys
import traceback


def main():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if os.name != 'nt':
        raise SystemExit('Windows is required for this suite')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cmd = [str(args.blender.resolve(strict=True)), '--offline-mode', '--factory-startup',
           '--disable-autoexec', '--window-border', '--window-geometry', '80', '80', '1350', '860',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'run.log'
    status = run_private(cmd, isolated_environment(root), log)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    print(status)
    if status['returncode'] or b'AXISMELD_WORKSPACE_WINDOWS_PASS' not in data or b'Traceback' in data:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    main()
    raise SystemExit(0)


import bpy

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
ctx = bpy.context
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False
GRAPH = ('{"width":1000,"height":900,"areas":[{"x":0,"y":0,"w":1000,"h":900,'
         '"spaces":[{"type":"GRAPH_EDITOR","rank":2},{"type":"OUTLINER","rank":1}]}]}')
NARROW = ('{"width":1000,"height":900,"areas":['
          '{"x":0,"y":0,"w":3,"h":900,"spaces":[{"type":"OUTLINER"}]},'
          '{"x":3,"y":0,"w":997,"h":900,"spaces":[{"type":"GRAPH_EDITOR"}]}]}')


def monitors():
    """Return client work areas in Blender's lower-left desktop coordinates."""
    user = C.WinDLL('user32')
    desktop_height = user.GetSystemMetrics(79)
    screens = []

    class MonitorInfo(C.Structure):
        _fields_ = [('cb', W.DWORD), ('screen', W.RECT), ('work', W.RECT), ('flags', W.DWORD)]

    user.GetMonitorInfoW.argtypes = (W.HANDLE, C.POINTER(MonitorInfo))

    @C.WINFUNCTYPE(W.BOOL, W.HANDLE, W.HDC, C.POINTER(W.RECT), W.LPARAM)
    def visit(handle, _dc, _bounds, _data):
        info = MonitorInfo()
        info.cb = C.sizeof(info)
        if not user.GetMonitorInfoW(handle, C.byref(info)):
            return False
        r = info.work
        screens.append((r.left, desktop_height - r.bottom, r.right, desktop_height - r.top))
        return True

    assert user.EnumDisplayMonitors(None, None, visit, 0) and screens
    print('WORK_AREAS', screens, flush=True)
    if len(screens) == 1:
        print('Single display only. Secondary display case not tested.', flush=True)
    return screens


def settle(n=8):
    for _ in range(n):
        yield


def bounds(win):
    return win.x, win.y, win.width, win.height


def snapshot():
    return {w.as_pointer(): (bounds(w), w.workspace, w.screen, w.scene, w.view_layer,
                             [(a.type, bounds(a)) for a in w.screen.areas])
            for w in ctx.window_manager.windows}


def restore(parent, geometry, layout=None):
    before = snapshot()
    area = next(a for a in parent.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x, y, width, height = geometry
    with ctx.temp_override(window=parent, area=area, region=region):
        result = bpy.ops.wm.axismeld_layout_window(
            'EXEC_DEFAULT', False, x=x, y=y, width=width, height=height,
            **({} if layout is None else {'layout': layout}))
        assert result == {'FINISHED'}, result
        assert (ctx.window, ctx.area, ctx.region) == (parent, area, region)
    child, = (w for w in ctx.window_manager.windows if w.as_pointer() not in before)
    yield from settle()
    current = snapshot()
    assert all(current[key] == value for key, value in before.items()), (before, current)
    assert child.parent == parent and child.workspace == parent.workspace
    assert child.scene == parent.scene and child.view_layer == parent.view_layer
    assert child.screen != parent.screen and not child.screen.is_temporary
    panel, = child.screen.areas
    assert panel.type == ('GRAPH_EDITOR' if layout == GRAPH else 'VIEW_3D'), panel.type
    if layout == GRAPH:
        # The active editor is the second tab, despite being first in the serialized list.
        for index, kind in ((1, 'OUTLINER'), (2, 'GRAPH_EDITOR')):
            with ctx.temp_override(window=child, area=panel):
                assert bpy.ops.screen.axismeld_dock(action='SELECT', index=index) == {'FINISHED'}
            yield from settle(3)
            assert panel.type == kind
    with ctx.temp_override(window=child):
        assert not bpy.ops.wm.axismeld_layout_window.poll()
    print('RESTORED', panel.type, geometry, bounds(child), flush=True)
    return child


def close(child):
    assert child.parent
    with ctx.temp_override(window=child):
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle()


def move(child, geometry, exact=True):
    """Ensure moving a child keeps the other windows and all editor data in place."""
    before = snapshot()
    old = before.pop(child.as_pointer())
    x, y, width, height = geometry
    active_window = C.WinDLL('user32').GetActiveWindow
    active_window.restype = W.HWND
    focused = active_window()
    with ctx.temp_override(window=child):
        op = bpy.ops.wm.axismeld_layout_position
        assert op.poll()
        assert op(x=x, y=y, width=-1, height=height) == {'CANCELLED'}
        assert op('EXEC_DEFAULT', False, x=x, y=y, width=width, height=height) == {'FINISHED'}
    yield from settle()
    assert active_window() == focused
    after = snapshot()
    current = after.pop(child.as_pointer())
    assert before == after
    assert current[1:5] == old[1:5] and current[5][0][0] == old[5][0][0]
    if exact:
        assert bounds(child) == geometry, (bounds(child), geometry)
    print('MOVED', geometry, bounds(child), flush=True)


def reattach(parent):
    """Round-trip the actual screen, not a reconstruction of the same editor types."""
    source = parent.workspace
    other = bpy.data.workspaces['Layout']
    request = (300, 160, 512, 365)
    args = dict(x=300, y=160, width=512, height=365)
    op = bpy.ops.wm.axismeld_layout_window

    def reject(name):
        before = snapshot()
        with ctx.temp_override(window=parent):
            assert op('EXEC_DEFAULT', False, screen_name=name, **args) == {'CANCELLED'}, name
        assert snapshot() == before

    reject(parent.screen.name)
    reject(other.screens[0].name)
    reject('Missing screen')
    child = yield from restore(parent, request)
    panel, = child.screen.areas
    with ctx.temp_override(window=child, area=panel):
        panel.type = 'IMAGE_EDITOR'
    yield from settle()
    image = bpy.data.images.new('Pinned local image', width=16, height=16)
    panel.spaces.active.image = image
    panel.spaces.active.use_image_pin = True
    with ctx.temp_override(window=child, area=panel):
        panel.type = 'TEXT_EDITOR'
    yield from settle()
    text = bpy.data.texts.new('Local text')
    text.write('# Local editor only')
    panel.spaces.active.text = text
    stored = child.screen
    name = stored.name
    screen_ids = {s.as_pointer() for s in bpy.data.screens}
    space_ids = [s.as_pointer() for s in panel.spaces]
    for iteration in range(3):
        reject(name)  # It is still in use.
        parent.workspace = other
        yield from settle(12)
        assert child.workspace == other and child.screen != stored
        yield from close(child)
        reject(name)  # Unused now, but in the wrong workspace.
        parent.workspace = source
        yield from settle(12)
        assert parent.workspace == source
        if iteration == 0:
            # Even the real name of an idle screen in this workspace must be ignored in JSON.
            payload = json.dumps(dict(json.loads(GRAPH), screen_name=name))
            with ctx.temp_override(window=parent):
                assert op('EXEC_DEFAULT', False, layout=payload, **args) == {'FINISHED'}
            yield from settle()
            fresh, = (w for w in ctx.window_manager.windows if w.parent)
            assert fresh.screen != stored and fresh.screen.areas[0].type == 'GRAPH_EDITOR'
            yield from close(fresh)
        with ctx.temp_override(window=parent):
            assert op('EXEC_DEFAULT', False, screen_name=name, layout=GRAPH, **args) == {'FINISHED'}
        yield from settle()
        child, = (w for w in ctx.window_manager.windows if w.parent)
        assert child.screen == stored and child.workspace == source and bounds(child) == request
        panel, = child.screen.areas
        assert [s.as_pointer() for s in panel.spaces] == space_ids
        assert panel.type == 'TEXT_EDITOR' and panel.spaces.active.text == text
        editor, = (s for s in panel.spaces if s.type == 'IMAGE_EDITOR')
        assert editor.use_image_pin and editor.image == image
        assert {s.as_pointer() for s in bpy.data.screens} == screen_ids
        print('REATTACHED', iteration + 1, name, len(screen_ids), flush=True)
    yield from close(child)
    reject(name)  # An explicitly closed single-editor screen is no longer available.


def suite():
    screens = monitors()
    keymap = bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig')
    assert keymap and bpy.utils.keyconfig_set(keymap)
    yield from settle()
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from settle(15)
    parent, = ctx.window_manager.windows
    assert not bpy.ops.wm.axismeld_layout_position.poll()
    original = snapshot()
    original_screens = {s.as_pointer() for s in bpy.data.screens}
    with ctx.temp_override(window=parent):
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield from settle()
    prefs, = (w for w in ctx.window_manager.windows if w.screen.is_temporary)
    with ctx.temp_override(window=prefs):
        assert not bpy.ops.wm.axismeld_layout_position.poll()
        assert not bpy.ops.wm.axismeld_layout_window.poll()
    yield from close(prefs)
    for bad in ({'x': -32769}, {'y': 32768}, {'width': 0}, {'height': 149},
                {'width': 65536}, {'layout': '{"areas":[]}'}):
        args = dict(x=100, y=150, width=600, height=400)
        args.update(bad)
        assert bpy.ops.wm.axismeld_layout_window('EXEC_DEFAULT', False, **args) == {'CANCELLED'}, bad
        assert snapshot() == original
    print('INVALID_REJECTED', flush=True)
    for left, bottom, right, top in screens:
        # Odd client sizes catch rounding and off-by-one mistakes in the center conversion.
        request = (left + (right - left - 421) // 2, bottom + (top - bottom - 323) // 2, 421, 323)
        child = yield from restore(parent, request, GRAPH)
        assert bounds(child) == request
        stored = bounds(child)
        yield from close(child)
        child = yield from restore(parent, stored)
        assert bounds(child) == stored
        yield from close(child)
    # The saved split validates but cannot fit at this size. Keep a usable single view.
    child = yield from restore(parent, request, NARROW)
    yield from close(child)
    # Simulate saved rectangles belonging to missing displays without changing the desktop.
    a = yield from restore(parent, (-30000, -28000, 641, 427))
    b = yield from restore(parent, (25000, 24000, 13000, 9000), GRAPH)
    for child in (a, b):
        x, y, width, height = bounds(child)
        assert width > 0 and height > 0
        assert any(l <= x and y >= bottom and x + width <= r and y + height < top
                   for l, bottom, r, top in screens), (bounds(child), screens)
    for left, bottom, right, top in screens:
        request = (left + (right - left - 503) // 2, bottom + (top - bottom - 377) // 2, 503, 377)
        yield from move(a, request)
    yield from move(b, (-28000, 24000, 11000, 8500), exact=False)
    x, y, width, height = bounds(b)
    assert any(l <= x and bottom <= y and x + width <= r and y + height < top
               for l, bottom, r, top in screens), (bounds(b), screens)
    yield from close(a)
    yield from close(b)
    yield from reattach(parent)
    assert snapshot() == original
    assert original_screens == {s.as_pointer() for s in bpy.data.screens}
    print('AXISMELD_WORKSPACE_WINDOWS_PASS', flush=True)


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


bpy.app.timers.register(tick, first_interval=.7)
