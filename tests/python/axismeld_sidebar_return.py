# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
import json
import os
from pathlib import Path
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def launch():
    import argparse
    import hashlib
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--across-displays', action='store_true', help='Only exercise narrow dual-screen return')
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('A private Windows desktop is required')
    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    with binary.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    env = isolated_environment(output)
    env['LOCALAPPDATA'] = str(output / 'local')
    if args.across_displays:
        env.update(AXISMELD_CROSS_RETURN='1', AXISMELD_TEST_ARTIFACTS=str(output))
    command = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--window-border', '--window-geometry', '30', '30', '1480', '900',
               '--enable-event-simulate', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = output / 'events.log'
    result = run_private(command, env, log)
    text = log.read_text(encoding='utf8', errors='replace')
    print(text, flush=True)
    result.update(binarySha256=digest, cases=[line for line in text.splitlines() if line.startswith('RETURN_OK ')])
    result['passed'] = (not result['returncode'] and not result['foreground'] and
                        len(result['cases']) == (2 if args.across_displays else 8) and 'AXISMELD_SIDEBAR_RETURN_PASS' in text and
                        'Traceback' not in text and 'BLI_assert failed' not in text)
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy

root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
prefs = bpy.context.preferences
prefs.use_preferences_save = False
prefs.view.show_splash = False
prefs.view.show_tooltips = False
import axismeld_docking_events as dock
bpy.app.timers.unregister(dock.tick)


def check_return(win, view, before, page, panel, width):
    windows = bpy.context.window_manager.windows
    assert len(windows) == 1 and dock.layout(win) == before, (len(windows), dock.layout(win), before)
    assert view.spaces.active.show_region_ui and dock.sidebar(view).active_panel_category == page
    assert abs(dock.sidebar(view).width - width) < 4, (width, dock.sidebar(view).width)
    drawn = []

    def record(self, context):
        drawn.append(context.area.as_pointer())

    panel.append(record)
    try:
        view.tag_redraw()
        yield from dock.settle()
        assert view.as_pointer() in drawn
    finally:
        panel.remove(record)


def exercise():
    prefs.view.use_translate_interface = True
    win = bpy.context.window
    yield from dock.preset('AxisMeld_Maya_2026')
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from dock.settle(14)
    view = dock.area_of(win, 'VIEW_3D')
    out = dock.area_of(win, 'OUTLINER')
    windows = bpy.context.window_manager.windows
    for language in ('en_US', 'zh_HANS'):
        prefs.view.language = language
        yield from dock.settle()
        for page, panel, floating in (
                ('Channel Box', bpy.types.VIEW3D_PT_axismeld_channels, True),
                ('Attribute Editor', bpy.types.VIEW3D_PT_axismeld_attributes, False)):
            if dock.sidebar(view).active_panel_category != page:
                yield from dock.pointer(win, dock.category(view, page))
            yield from dock.event(win, dock.center(view))
            yield from dock.settle(8)
            region = dock.sidebar(view)
            width = region.width
            before = dock.layout(win)
            assert region.active_panel_category == page
            point = (view.x + view.width - 34, view.y + view.height // 2)
            target = (win.width + 200, win.height // 2) if floating else dock.center(out)
            yield from dock.pointer(win, dock.category(view, page), target)
            assert not view.spaces.active.show_region_ui
            if floating:
                source, = (w for w in windows if w != win)
                tab, = source.screen.areas
                point = (point[0] + win.x - source.x, point[1] + win.y - source.y)
                start = dock.strip(tab, 10)
            else:
                source, tab = win, out
                view.spaces.active.show_region_ui = True
                yield from dock.settle(10)
                start = dock.strip(tab, 10)
            yield from dock.verify_panel(tab, panel)
            yield from dock.pointer(source, start, point, 'ESC')
            assert len(windows) == 1 + int(floating)
            assert view.spaces.active.show_region_ui != floating
            yield from dock.settle(8)
            # A page in a multi-tab editor moves alone. Its sibling must survive.
            if not floating:
                start = dock.strip(tab, 145)
            yield from dock.pointer(source, start, point)
            yield from dock.settle(12)
            yield from check_return(win, view, before, page, panel, width)
            print('RETURN_OK', language, page, width, flush=True)

            # Merge the category with its own view. Switch back to the first tab and
            # return the inactive second tab directly, without an intermediate window.
            yield from dock.event(win, dock.center(view))
            yield from dock.settle(8)
            yield from dock.pointer(win, dock.category(view, page), dock.center(view))
            yield from dock.verify_panel(view, panel)
            yield from dock.pointer(win, dock.strip(view, 37))
            yield from dock.settle(8)
            assert not view.spaces.active.show_region_ui
            if not floating:
                view.spaces.active.show_region_ui = True
                yield from dock.settle(10)
            point = (view.x + view.width - 34, view.y + view.height // 2)
            start = dock.strip(view, 127)
            yield from dock.pointer(win, start, point, 'ESC')
            assert view.spaces.active.show_region_ui != floating and len(windows) == 1
            yield from dock.settle(8)
            yield from dock.pointer(win, start, point)
            yield from dock.settle(12)
            yield from check_return(win, view, before, page, panel, width)
            print('RETURN_OK', language, page, width, 'same group', flush=True)
    print('AXISMELD_SIDEBAR_RETURN_PASS', flush=True)


def across_displays():
    import gpu
    import axismeld_monitor_events as monitors
    bpy.app.timers.unregister(monitors.tick)
    screens = monitors.work_areas()
    print('CROSS_DISPLAYS', screens, gpu.platform.backend_type_get(), flush=True)
    assert len(screens) >= 2, 'Two actual displays are required'
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    win = bpy.context.window
    yield from dock.preset('AxisMeld_Maya_2026')
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from dock.settle(14)
    main, = monitors.handles()
    monitors.match_client(win, main)
    main_rect = monitors.bounds(main)
    user = monitors.user
    user.GetDpiForWindow.argtypes = (monitors.W.HWND,)
    user.MonitorFromWindow.argtypes = (monitors.W.HWND, monitors.W.DWORD)
    user.MonitorFromWindow.restype = monitors.W.HANDLE
    primary = user.MonitorFromWindow(main, 0)
    assert primary and user.GetDpiForWindow(main)
    view = dock.area_of(win, 'VIEW_3D')
    windows = bpy.context.window_manager.windows
    scale = prefs.system.ui_scale
    assert len(windows) == 1
    for page, panel in (('Channel Box', bpy.types.VIEW3D_PT_axismeld_channels),
                        ('Attribute Editor', bpy.types.VIEW3D_PT_axismeld_attributes)):
        if dock.sidebar(view).active_panel_category != page:
            yield from dock.pointer(win, dock.category(view, page))
        yield from dock.settle()
        region = dock.sidebar(view)
        assert region.active_panel_category == page
        old_width = region.width
        edge = (region.x, region.y + region.height - round(68 * scale))
        dest = (edge[0] + round(48 * scale), edge[1])
        yield from dock.event(win, edge)
        yield from dock.event(win, edge, 'LEFTMOUSE', 'PRESS')
        yield from dock.event(win, dest)
        yield from dock.event(win, dest, 'LEFTMOUSE', 'RELEASE')
        yield from dock.settle(10)
        width = region.width
        print('NARROW', page, old_width, width, flush=True)
        assert 100 * scale < width <= old_width - 24 * scale, (page, old_width, width)
        before = dock.layout(win)
        target = screens[1]
        # Send pointer events in the source client's bottom-left coordinate space.
        drop = (target[0] + 210 - win.x,
                user.GetSystemMetrics(79) - (target[1] + target[3]) // 2 - win.y)
        yield from dock.pointer(win, dock.category(view, page), drop)
        yield from dock.settle(12)
        child, = (w for w in windows if w != win)
        handle, = (h for h in monitors.handles() if h != main)
        assert child.parent == win and user.GetWindow(handle, 4) == main
        monitors.match_client(child, handle)
        second = user.MonitorFromWindow(handle, 0)
        print('DETACHED', page, monitors.bounds(handle), 'dpi', user.GetDpiForWindow(main),
              user.GetDpiForWindow(handle), 'scale', scale, flush=True)
        assert second and second != primary and user.GetDpiForWindow(handle)
        assert not view.spaces.active.show_region_ui
        tab, = child.screen.areas
        yield from dock.verify_panel(tab, panel)
        start = dock.strip(tab, 16)
        back = (win.x + view.x + view.width - 34 - child.x,
                win.y + view.y + view.height // 2 - child.y)
        yield from dock.pointer(child, start, back, 'ESC')
        yield from dock.settle(8)
        assert len(windows) == 2 and user.MonitorFromWindow(handle, 0) == second
        assert not view.spaces.active.show_region_ui and dock.layout(win) == before
        yield from dock.pointer(child, start, back)
        yield from dock.settle(16)
        yield from check_return(win, view, before, page, panel, width)
        assert monitors.handles() == [main] and monitors.bounds(main) == main_rect
        print('RETURN_OK', 'cross-display', page, width, flush=True)
    print('AXISMELD_SIDEBAR_RETURN_PASS', flush=True)


steps = across_displays() if os.environ.get('AXISMELD_CROSS_RETURN') == '1' else exercise()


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


bpy.app.timers.register(tick, first_interval=.6)
