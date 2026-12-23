# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise tab-local native editor histories in a disposable AxisMeld UI session."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import traceback


def main():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    width, height = os.environ.get('AXISMELD_TEST_WINDOW_SIZE', '1920x1017').split('x')
    startup = None
    if os.name == 'nt':
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
    result = subprocess.run(
        [str(args.blender.resolve()), '--offline-mode', '--disable-autoexec', '--factory-startup',
         '--window-border', '--window-geometry', '20', '20', width, height,
         '--enable-event-simulate', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())],
        env=isolated_environment(root), startupinfo=startup, capture_output=True, timeout=180)
    log = result.stdout + result.stderr
    (root / 'run.log').write_bytes(log)
    sys.stdout.buffer.write(log)
    if result.returncode or b'AXISMELD_DOCK_HISTORY_PASS' not in log or b'Traceback' in log:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    main()
    raise SystemExit(0)


import bpy
from bl_ui import space_axismeld_dock as panels

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
C = bpy.context
assert not bpy.app.background and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)


def settle(count=5):
    for _ in range(count):
        yield


def dock(win, area, action, index=0, allowed=True):
    with C.temp_override(window=win, area=area):
        result = bpy.ops.screen.axismeld_dock(action=action, index=index)
    assert result == ({'FINISHED'} if allowed else {'CANCELLED'}), (action, index, result)
    yield from settle()


def change(win, area, editor):
    with C.temp_override(window=win, area=area):
        result = bpy.ops.screen.axismeld_change_panel(editor=editor, token=panels._panel_token(C, area))
    assert result == {'FINISHED'}, (editor, result)
    yield from settle()
    assert area.ui_type == editor, (editor, area.ui_type)


def drag(win, area, offset, xy):
    scale = C.preferences.system.ui_scale
    x, y = area.x + round(offset * scale), area.y + area.height - round(9 * scale)
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from settle(2)
    win.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=y)
    yield from settle(2)
    assert any(op.bl_idname == 'SCREEN_OT_axismeld_dock' for op in win.modal_operators)
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=xy[0], y=xy[1])
    yield from settle(3)
    win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=xy[0], y=xy[1])
    yield from settle(12)


def lenses(area):
    return sorted(s.lens for s in area.spaces if s.type == 'VIEW_3D')


def expect_view(area, lens):
    actual = getattr(area.spaces.active, 'lens', None)
    assert area.type == 'VIEW_3D' and actual == lens, (lens, actual, area.ui_type, lenses(area))


def pin(area, name):
    image = bpy.data.images.new(name, width=16, height=16)
    image.use_fake_user = True
    area.spaces.active.image = image
    area.spaces.active.use_image_pin = True


def expect_uv(area, name):
    assert area.ui_type == 'UV', (name, area.ui_type)
    assert area.spaces.active.image == bpy.data.images[name], (name, area.spaces.active.image)


def reopen(name):
    assert bpy.ops.wm.open_mainfile(filepath=str(ROOT / name), load_ui=True, use_scripts=False) == {'FINISHED'}
    yield from settle(14)
    area, = (a for a in C.window.screen.areas if a.type == 'IMAGE_EDITOR')
    return C.window, area


def restore(win, area):
    # Selecting the sibling first must not make its active 3D view the return destination.
    yield from dock(win, area, 'SELECT', 1)
    expect_view(area, 35)
    yield from dock(win, area, 'SELECT', 2)
    yield from change(win, area, 'VIEW_3D')
    expect_view(area, 77)
    yield from dock(win, area, 'SELECT', 2)
    expect_view(area, 77)
    yield from dock(win, area, 'SELECT', 1)
    expect_view(area, 35)


def subtype(win, area):
    yield from dock(win, area, 'SELECT', 1)
    yield from change(win, area, 'IMAGE_EDITOR')
    first = area.spaces.active.as_pointer()
    yield from dock(win, area, 'SELECT', 2)
    expect_uv(area, 'Second')
    assert area.spaces.active.as_pointer() != first
    yield from dock(win, area, 'SELECT', 1)
    assert area.ui_type == 'IMAGE_EDITOR' and area.spaces.active.as_pointer() == first
    # The native editor selector must respect the very same page boundary.
    with C.temp_override(window=win, area=area):
        area.type = 'VIEW_3D'
    yield from settle()
    expect_view(area, 35)


def reorder(win, area):
    yield from dock(win, area, 'SELECT', 1)
    yield from change(win, area, 'UV')
    pin(area, 'First')
    yield from dock(win, area, 'SELECT', 2)
    expect_uv(area, 'Second')
    scale = C.preferences.system.ui_scale
    yield from drag(win, area, 38, (area.x + round(125 * scale), area.y + area.height - round(9 * scale)))
    expect_uv(area, 'First')
    path = ROOT / 'reordered.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), relative_remap=False) == {'FINISHED'}
    win, area = yield from reopen(path.name)
    yield from dock(win, area, 'SELECT', 3, allowed=False)
    for index, name, lens in ((1, 'Second', 77), (2, 'First', 35)):
        yield from dock(win, area, 'SELECT', index)
        expect_uv(area, name)
        yield from change(win, area, 'VIEW_3D')
        expect_view(area, lens)


def duplicate(win, area):
    yield from dock(win, area, 'DUPLICATE', 2)
    assert lenses(area) == [35, 77, 77], lenses(area)
    yield from change(win, area, 'VIEW_3D')
    expect_view(area, 77)
    area.spaces.active.lens = 52
    yield from dock(win, area, 'SELECT', 2)
    expect_uv(area, 'Second')
    yield from dock(win, area, 'CLOSE', 3)
    assert lenses(area) == [35, 77] and len(area.spaces) == 3, lenses(area)
    yield from change(win, area, 'VIEW_3D')
    expect_view(area, 77)
    yield from dock(win, area, 'CLOSE')
    expect_view(area, 35)
    assert len(area.spaces) == 1


def no_borrow(win, area):
    # This Outliner has never been a viewport. Both the active 35 mm view and
    # the hidden 77 mm view belong to other tabs.
    outliner, = (a for a in win.screen.areas if a.type == 'OUTLINER')
    yield from drag(win, outliner, 10, (area.x + area.width // 2, area.y + area.height // 2))
    assert area.type == 'OUTLINER' and lenses(area) == [35, 77]
    with C.temp_override(window=win, area=area):
        result = bpy.ops.screen.axismeld_change_panel(editor='VIEW_3D', token=panels._panel_token(C, area))
    assert result == {'CANCELLED'} and area.type == 'OUTLINER', (result, area.ui_type)
    assert not area.axismeld_has_view3d_history and not panels._has_view(area)
    yield from dock(win, area, 'SELECT', 2)
    assert area.axismeld_has_view3d_history and panels._has_view(area)
    yield from change(win, area, 'VIEW_3D')
    expect_view(area, 77)
    assert not area.axismeld_has_view3d_history


def temporary_render(win, area):
    # The temporary Image Editor for Render Result must not overwrite the
    # sibling UV editor that happens to have the same space type.
    yield from dock(win, area, 'SELECT', 1)
    C.preferences.view.render_display_type = 'SCREEN'
    with C.temp_override(window=win, area=area):
        assert bpy.ops.render.view_show('INVOKE_DEFAULT') == {'FINISHED'}
    yield from settle(10)
    assert win.screen.show_fullscreen
    render, = (a for a in win.screen.areas if a.type == 'IMAGE_EDITOR')
    assert render.spaces.active.image.type == 'RENDER_RESULT'
    with C.temp_override(window=win, area=render):
        assert bpy.ops.render.view_cancel() == {'FINISHED'}
    yield from settle(10)
    assert not win.screen.show_fullscreen
    view, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
    expect_view(view, 35)
    yield from dock(win, view, 'SELECT', 2)
    expect_uv(view, 'Second')
    yield from change(win, view, 'VIEW_3D')
    expect_view(view, 77)


def move_group(win, area):
    # Carry both pages at once, with the second page active. Moving the heads
    # first and appending all hidden spaces afterwards would mix histories.
    yield from dock(win, area, 'SELECT', 1)
    yield from change(win, area, 'TEXT_EDITOR')
    yield from dock(win, area, 'SELECT', 2)
    target, = (a for a in win.screen.areas if a.type == 'OUTLINER')
    yield from drag(win, area, 10, (target.x + target.width // 2, target.y + target.height // 2))
    expect_uv(target, 'Second')
    yield from dock(win, target, 'SELECT', 2)
    assert target.ui_type == 'TEXT_EDITOR'
    yield from change(win, target, 'VIEW_3D')
    expect_view(target, 35)
    yield from dock(win, target, 'SELECT', 3)
    expect_uv(target, 'Second')
    yield from change(win, target, 'VIEW_3D')
    expect_view(target, 77)


def detach(win, area):
    windows = C.window_manager.windows
    # Keep the left drop target exposed even when a single monitor clamps
    # the new window's right edge to the desktop.
    with C.temp_override(window=win, area=area):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
    yield from settle(10)
    area, sibling = sorted((a for a in win.screen.areas if a.type == 'IMAGE_EDITOR'), key=lambda a: a.x)
    yield from drag(win, area, 140, (win.width + 180, win.height // 2))
    child, = (w for w in windows if w != win)
    floating, = child.screen.areas
    assert lenses(floating) == [77] and lenses(area) == [35], (lenses(floating), lenses(area))
    expect_uv(floating, 'Second')
    yield from change(child, floating, 'VIEW_3D')
    expect_view(floating, 77)
    yield from change(child, floating, 'UV')
    expect_uv(floating, 'Second')
    # Convert the drop point into coordinates of the source window.
    point = (area.x + area.width // 4 + win.x - child.x, area.y + area.height // 2 + win.y - child.y)
    yield from drag(child, floating, 10, point)
    assert len(windows) == 1 and lenses(area) == [35, 77]
    expect_uv(area, 'Second')
    yield from restore(win, area)
    expect_uv(sibling, 'Second')
    assert lenses(sibling) == [35, 77]


def suite():
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = False
    C.preferences.view.show_tooltips = False
    C.preferences.view.language = 'en_US'
    cfg = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
               if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(cfg))
    yield from settle(10)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from settle(16)
    win = C.window
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
    area.spaces.active.lens = 35
    yield from dock(win, area, 'DUPLICATE')
    area.spaces.active.lens = 77
    yield from change(win, area, 'UV')
    pin(area, 'Second')
    path = ROOT / 'fixture.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), relative_remap=False) == {'FINISHED'}

    failures = []
    for case in (restore, subtype, reorder, duplicate, no_borrow, temporary_render, move_group, detach):
        win, area = yield from reopen(path.name)
        expect_uv(area, 'Second')
        print('HISTORY', case.__name__, flush=True)
        try:
            yield from case(win, area)
        except AssertionError:
            traceback.print_exc()
            failures.append(case.__name__)
    assert not failures, failures
    print('AXISMELD_DOCK_HISTORY_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.7, persistent=True)
