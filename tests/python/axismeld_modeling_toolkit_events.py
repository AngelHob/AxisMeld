# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the Maya right toolkit with a private viewport, real buttons and native events."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    from axismeld_monitor_runner import isolated_environment, run_private
    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--buttons-only', action='store_true')
    parser.add_argument('--measure-only', action='store_true', help='Capture geometry without accepting clicks')
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    exe, script = args.blender.resolve(strict=True), Path(__file__).resolve()
    env = isolated_environment(root)
    if args.buttons_only:
        env['AXISMELD_BUTTONS_ONLY'] = '1'
    if args.measure_only:
        env['AXISMELD_TOOLKIT_MEASURE'] = '1'
    command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--enable-event-simulate', '--window-border', '--window-geometry', '20', '20',
               '1920', '1017', '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    info = run_private(command, env, log, timeout=85)
    text = log.read_text('utf8', errors='replace')
    print(text[-1250:])
    assert info['returncode'] == info['foreground'] == 0 and info['samples'] > 0
    marker = 'TOOLKIT_CAPTURED' if args.measure_only else 'TOOLKIT_OK'
    assert text.rstrip().endswith('Blender quit') and marker in text.splitlines()
    assert 'Traceback' not in text and 'BLI_assert' not in text


assert __debug__
sys.path.insert(0, str(Path(__file__).resolve().parent))
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import hotbox_runtime as runtime, menubar_runtime as menu
from bl_ui import space_axismeld_dock as dock

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
ctx = bpy.context


def wait(n=7):
    for _ in range(n):
        yield


def find_toggle(items):
    for node in items:
        if node.get('command') == 'display.modeling_toolkit':
            return node
        result = find_toggle(node.get('children', ()))
        if result:
            return result


def test():
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    prefs = ctx.preferences
    prefs.view.show_tooltips = False
    prefs.view.language = 'en_US'
    win, = ctx.window_manager.windows
    preset = next(Path(p)/'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p)/'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(12)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(26)
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    ui = dock._sidebar(area)
    assert not area.axismeld_toolkit_detached
    left = area.spaces.active.show_region_toolbar
    page = 'display.show_modeling_toolkit'

    def view():
        return ctx.temp_override(window=win, area=area, region=region)

    def check(shown):
        assert not dock._pending and (dock._current(area) == dock._MODELING) == shown, dock._current(area)
        assert area.spaces.active.show_region_toolbar == left
        with view():
            row = find_toggle(json.loads(runtime.snapshot(ctx))['menus'])
            assert row and row['enabled'], row
            assert menu.state(ctx, 'command', row['command']) == ('checkbox', shown)
            assert row['label'] == ('Hide' if shown else 'Show') + ' Modeling Toolkit', row

    def shot(name):
        print('TOOLKIT', name, ui.x, ui.y, ui.width, ui.height, win.width, win.height, flush=True)
        with view():
            assert bpy.ops.screen.screenshot(filepath=str(ROOT/(name+'.png'))) == {'FINISHED'}

    def click(x, y):
        for key, value in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')):
            win.event_simulate(type=key, value=value, x=x, y=y)
            yield from wait(4)
        yield from wait(7)

    check(False)
    with view():
        token = menu.source_token(ctx)
        assert menu.run(ctx, 'command', page, token) == {'FINISHED'}
    yield from wait(15)
    check(True)
    shot('object')
    scale = prefs.system.ui_scale
    if os.environ.get('AM_PICK_MASK'):
        from bl_ui import space_axismeld_layout as layout
        assert 'pick_mask' not in layout._STATUS_KEYS and 'selection_lock' in layout._STATUS_KEYS
        assert not hasattr(bpy.types, 'AXISMELD_OT_reset_pick_mask')
        space = area.spaces.active
        fields = ('axismeld_pick_root', 'axismeld_pick_asset', 'axismeld_pick_image_empties',
                  'axismeld_pick_spring_empties', 'axismeld_pick_selection_handles')
        before = tuple(getattr(space, key) for key in fields)
        x, y = region.x + region.width // 2, region.y + region.height // 2
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from wait()
        for op, name in ((bpy.ops.wm.call_panel, 'VIEW3D_PT_object_type_visibility'),
                         (bpy.ops.wm.call_menu, 'AXISMELD_MT_pick_mask')):
            with view():
                result = op('INVOKE_DEFAULT', name=name)
                assert 'CANCELLED' not in result, result
            yield from wait(10)
            shot(name)
            for value in ('PRESS', 'RELEASE'):
                win.event_simulate(type='ESC', value=value, x=x, y=y)
            yield from wait()
            assert tuple(getattr(space, key) for key in fields) == before
            assert not win.modal_operators
        check(True)
    if 'AXISMELD_BUTTONS_ONLY' not in os.environ:
        with view():
            assert menu.run(ctx, 'command', page, token) == {'FINISHED'}
        yield from wait()
        assert dock._current(area) == dock._MODELING
        with view():
            assert runtime.dispatch(ctx, 'display.modeling_toolkit') == {'FINISHED'}
        yield from wait(18)
        check(False)
        props = next((a for a in win.screen.areas if a.type == 'PROPERTIES' and
                      dock._properties_view(ctx, a) == area), None)
        if props:
            nav = next(r for r in props.regions if r.type == 'NAVIGATION_BAR')
            assert nav.alignment == 'RIGHT'
            # The paired Maya layout moves this button from the status line to
            # the end of the Properties navigation strip (factory 1x, Cube).
            yield from click(nav.x + nav.width // 2, win.height - 623)
        else:
            yield from click(round(win.width-78*scale), round(win.height-39*scale))
        yield from wait(15)
        check(True)

    # The sidebar no longer duplicates the selection row. Exercise the same
    # three registered shortcuts in the actual viewport and verify each result.
    for key, expected in (('F9', (True, False, False)), ('F10', (False, True, False)),
                          ('F11', (False, False, True))):
        x, y = region.x + region.width // 2, region.y + region.height // 2
        for kind, value in (('MOUSEMOVE', 'NOTHING'), (key, 'PRESS'), (key, 'RELEASE')):
            win.event_simulate(type=kind, value=value, x=x, y=y)
        yield from wait(8)
        assert ctx.mode == 'EDIT_MESH' and tuple(ctx.tool_settings.mesh_select_mode) == expected, (
            key, ctx.mode, tuple(ctx.tool_settings.mesh_select_mode))
        check(True)
        shot('edit-' + key)
    if os.environ.get('AM_MODELING_016'):
        for tool in ('smooth', 'straight', 'circle', 'select'):
            with view():
                assert bpy.ops.wm.axismeld_modeling_options(action=tool) == {'FINISHED'}
            yield from wait(8)
            assert ctx.window_manager.axismeld_modeling.active == tool
            shot('tool-' + tool)
        with view():
            assert bpy.ops.wm.axismeld_modeling_options(action='select') == {'FINISHED'}
        yield from wait()
    header = next(r for r in area.regions if r.type == 'HEADER' and r.width > 1 and r.height > 1)
    if os.environ.get('AXISMELD_TOOLKIT_MEASURE'):
        # Isolated calibration. Do not emit a passing click result here.
        geometry = {name: [r.x, r.y, r.width, r.height]
                    for name, r in [('sidebar', ui), ('header', header), ('viewport', region)]}
        geometry.update(scale=scale, window=[win.width, win.height])
        (ROOT / 'toolkit-geometry.json').write_text(json.dumps(geometry, indent=2), 'utf8')
        print('TOOLKIT_CAPTURED', flush=True)
        return
    # Measured in the factory 1x window. The axes immediately precede auto merge.
    assert scale == 1 and ui.width == 275, (scale, ui.width)
    points = [(header.x + header.width - dx, header.y + header.height // 2) for dx in (642, 625, 607)]
    def axes():
        obj = ctx.active_object
        return obj.use_mesh_mirror_x, obj.use_mesh_mirror_y, obj.use_mesh_mirror_z

    before = axes()
    auto_merge = ctx.tool_settings.use_mesh_automerge
    for index, point in enumerate(points):
        yield from click(*point)
        assert axes() == tuple(not v if i == index else v for i, v in enumerate(before)), (index, axes())
        yield from click(*point)
        assert axes() == before
        assert ctx.tool_settings.use_mesh_automerge == auto_merge
    merge = (header.x + header.width - 583, header.y + header.height // 2)
    yield from click(*merge)
    assert ctx.tool_settings.use_mesh_automerge != auto_merge and axes() == before
    yield from click(*merge)
    assert ctx.tool_settings.use_mesh_automerge == auto_merge and axes() == before
    from axismeld_menu_palette_events import find, pixels
    screen = pixels(ROOT / 'edit-F11.png')[:, :, :3].min(axis=2)
    knife = ui.x + 66, ui.y + ui.height - 312
    gear_x, components_y = ui.x + 229, ui.y + ui.height - 171
    mesh = ctx.active_object.data
    shape = (len(mesh.vertices), len(mesh.edges), len(mesh.polygons))
    yield from click(gear_x, components_y)
    shot('component-settings')
    popup = pixels(ROOT / 'component-settings.png')[:, :, :3].min(axis=2)
    # A closed popup would otherwise match the same labels on the sidebar.
    popup[abs(popup - screen) < .03] = 0
    items = popup[:, max(0, ui.x - round(300 * scale)):]
    for label in ('Extrude…', 'Bevel…', 'Add Divisions…', 'Bridge…'):
        find(items, label)
    for action in ('PRESS', 'RELEASE'):
        win.event_simulate(type='ESC', value=action, x=gear_x, y=components_y)
        yield from wait(4)
    assert axes() == before and ctx.mode == 'EDIT_MESH'
    assert (len(mesh.vertices), len(mesh.edges), len(mesh.polygons)) == shape
    yield from click(*knife)
    tool = ctx.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
    assert tool and tool.idname == 'builtin.knife', tool.idname if tool else None
    assert area.spaces.active.show_region_toolbar == left
    shot('knife')
    print('TOOLKIT_OK', flush=True)


bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
steps = test()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1)
