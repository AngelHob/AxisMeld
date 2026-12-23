# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the sidebar Attribute Editor on an isolated Windows desktop."""
import argparse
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
    if sys.platform != 'win32':
        raise SystemExit('Windows is required for this suite')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cmd = [str(args.blender.resolve(strict=True)), '--offline-mode', '--factory-startup',
           '--disable-autoexec', '--enable-event-simulate', '--window-border',
           '--window-geometry', '80', '80', '1440', '900',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'run.log'
    status = run_private(cmd, isolated_environment(root), log)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    print(status)
    if (status['returncode'] or b'AXISMELD_PROPERTY_TABS_PASS' not in data or
            b'Traceback' in data or b'property not found' in data):
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    main()
    raise SystemExit(0)


import bpy
from bl_ui import space_axismeld_dock as dock

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
ctx = bpy.context
prefs = ctx.preferences
prefs.use_preferences_save = False
prefs.view.show_splash = False
prefs.view.show_tooltips = False
prefs.view.language = 'en_US'
prefs.view.use_translate_interface = True


def settle(count=6):
    for _ in range(count):
        yield


def view(win):
    return next(a for a in win.screen.areas if a.type == 'VIEW_3D')


def override(win, region='UI'):
    area = view(win)
    return ctx.temp_override(window=win, area=area, region=next(r for r in area.regions if r.type == region))


def shot(win, name):
    with override(win):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (name + '.png'))) == {'FINISHED'}


def check(win, expected, *roles):
    with override(win):
        assert dock._current(ctx.area) == 'Attribute Editor'
        pages = dock._attribute_pages(ctx)
        selected = dock._attribute_page(ctx, pages)
        print('PAGES', pages, selected, flush=True)
        assert (pages, selected) == (roles, expected)


def swap(win):
    with override(win, 'WINDOW'):
        r = ctx.region
        pt = {'x': r.x + r.width // 2, 'y': r.y + r.height // 2}
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', **pt)
    yield from settle(3)
    win.event_simulate(type='LEFT_CTRL', value='PRESS', ctrl=True, **pt)
    win.event_simulate(type='A', value='PRESS', ctrl=True, **pt)
    win.event_simulate(type='A', value='RELEASE', ctrl=True, **pt)
    win.event_simulate(type='LEFT_CTRL', value='RELEASE', **pt)
    yield from settle(9)


def click(win, index):
    with override(win):
        r = ctx.region
        scale = prefs.system.ui_scale
        x = r.x + round((r.width - 30 * scale) * (index + 0.5) / len(dock._attribute_pages(ctx)))
        y = r.y + r.height - round(42 * scale)
        print('CLICK', x, y, r.x, r.y, r.width, r.height, scale, flush=True)
    for event, value in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')):
        win.event_simulate(type=event, value=value, x=x, y=y)
        yield from settle(3)


def choose(win, page):
    with override(win):
        token = dock._attribute_token(ctx)
        assert bpy.ops.ui.axismeld_attribute_tab(page=page, token=token) == {'FINISHED'}
    yield from settle()


def activate(win, obj):
    with override(win, 'WINDOW'):
        if ctx.selected_objects:
            assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
        if obj is not None:
            obj.select_set(True)
            ctx.view_layer.objects.active = obj
    yield from settle()


def scene_state(win):
    with override(win):
        obj = ctx.active_object
        return (obj.session_uid, obj.name, obj.data.name, obj.active_material, obj.active_material_index,
                tuple(tuple(row) for row in obj.matrix_world), tuple(o.name for o in ctx.selected_objects),
                len(bpy.data.materials))


def capture(win):
    with override(win):
        assert bpy.ops.workspace.axismeld_capture('EXEC_DEFAULT', False) == {'FINISHED'}
        data = json.loads(ctx.window_manager.axismeld_layout_buffer)
        ctx.window_manager.axismeld_layout_buffer = ''
    page, = (s for a in data['areas'] for s in a['spaces'] if s['type'] == 'VIEW_3D')
    print('WIDTHS', page['sidebar'], page['sidebar_width'], page['attribute_width'], flush=True)
    return data, page


def restore(win, data):
    original = win.workspace
    with override(win):
        assert bpy.ops.workspace.axismeld_layout('EXEC_DEFAULT', False, name='Properties',
                                                 layout=json.dumps(data)) == {'FINISHED'}
    yield from settle(16)
    assert win.workspace != original and dock._current(view(win)) == 'Attribute Editor'


def widths(win):
    # A manually resized page may be captured before the user has ever left it.
    area = view(win)
    sidebar = dock._sidebar(area)
    scale = prefs.system.ui_scale
    initial = sidebar.width
    assert abs(initial - 481 * scale) <= 3
    x, y = sidebar.x, sidebar.y + sidebar.height - round(68 * scale)
    for event, value, delta in (('MOUSEMOVE', 'NOTHING', 0), ('LEFTMOUSE', 'PRESS', 0),
                                ('MOUSEMOVE', 'NOTHING', 55), ('LEFTMOUSE', 'RELEASE', 55)):
        win.event_simulate(type=event, value=value, x=x - delta, y=y)
        yield from settle(4)
    yield from settle()
    manual = sidebar.width
    assert manual >= initial + 30, (initial, manual)
    data, page = capture(win)
    assert abs(page['attribute_width'] * scale - manual) <= 3
    regular = page['sidebar_width']
    assert regular == 281
    yield from restore(win, data)
    assert abs(dock._sidebar(view(win)).width - manual) <= 3
    yield from swap(win)
    assert dock._current(view(win)) == 'Channel Box'
    assert abs(dock._sidebar(view(win)).width - regular * scale) <= 3
    _, inactive = capture(win)
    assert inactive['attribute_width'] == page['attribute_width']
    # The narrow-screen limit affects display only. Do not lose the preferred width.
    page['attribute_width'] = 1450
    yield from restore(win, data)
    assert dock._sidebar(view(win)).width <= view(win).width * .55 + 3
    _, limited = capture(win)
    assert limited['attribute_width'] == 1450 and limited['sidebar_width'] == regular
    # A compact sidebar must keep all three actions with distinct icons.
    page['attribute_width'] = 190
    yield from restore(win, data)
    shot(win, '13-compact')
    yield from click(win, 2)
    check(win, 'MATERIAL', 'OBJECT', 'SHAPE', 'MATERIAL')
    shot(win, '14-compact-material')


def suite():
    win = ctx.window
    preset = bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig')
    assert preset and bpy.utils.keyconfig_set(preset)
    yield from settle(8)
    assert not dock.is_maya(ctx)
    with ctx.temp_override(window=win):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from settle(16)
    assert dock._current(view(win)) == 'Channel Box'
    yield from swap(win)
    roles = ('OBJECT', 'SHAPE', 'MATERIAL')
    check(win, 'OBJECT', *roles)
    # The first layout must reflect the full width without an extra redraw from the test.
    shot(win, '01-object')
    before = scene_state(win)
    yield from click(win, 1)
    check(win, 'SHAPE', *roles)
    shot(win, '02-shape')
    prefs.view.language = 'zh_HANS'
    yield from settle(10)
    yield from click(win, 2)
    check(win, 'MATERIAL', *roles)
    shot(win, '03-material')
    assert scene_state(win) == before

    with override(win):
        cube = ctx.active_object
        stale = dock._attribute_token(ctx)
        assert bpy.ops.ui.axismeld_attribute_tab(page='BONE', token=stale) == {'CANCELLED'}
        assert bpy.ops.screen.axismeld_open_editor(editor='VIEW_3D') == {'FINISHED'}
    yield from settle(12)
    other, = [w for w in ctx.window_manager.windows if w != win]
    with override(other, 'WINDOW'):
        assert dock.switch_panel(ctx, 'ATTRIBUTE')
    yield from settle(12)
    with override(other):
        assert bpy.ops.ui.axismeld_attribute_tab(page='OBJECT', token=stale) == {'CANCELLED'}
    yield from choose(other, 'SHAPE')
    check(other, 'SHAPE', *roles)
    check(win, 'MATERIAL', *roles)
    assert scene_state(win) == before
    with ctx.temp_override(window=other):
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle(10)

    camera = next(o for o in win.scene.objects if o.type == 'CAMERA')
    light = next(o for o in win.scene.objects if o.type == 'LIGHT')
    yield from activate(win, camera)
    check(win, 'DATA', 'OBJECT', 'DATA')
    with override(win):
        assert bpy.ops.ui.axismeld_attribute_tab(page='OBJECT', token=stale) == {'CANCELLED'}
    shot(win, '04-camera')
    camera.data.type = 'ORTHO'
    yield from settle()
    shot(win, '05-ortho')
    yield from activate(win, light)
    check(win, 'DATA', 'OBJECT', 'DATA')
    shot(win, '06-light')
    yield from activate(win, None)
    check(win, None)
    shot(win, '07-no-selection')
    with override(win):
        assert bpy.ops.screen.axismeld_properties_window('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle(12)
    window, = [w for w in ctx.window_manager.windows if w != win]
    assert window.screen.areas[0].type == 'PROPERTIES'
    with ctx.temp_override(window=window):
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle(10)
    check(win, None)
    yield from activate(win, cube)
    assert scene_state(win) == before

    with override(win, 'WINDOW'):
        assert bpy.ops.object.empty_add() == {'FINISHED'}
    yield from settle()
    check(win, 'OBJECT', 'OBJECT')
    shot(win, '08-empty')
    with override(win, 'WINDOW'):
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        fresh = ctx.active_object
        fresh.name = 'Object 通道盒'
        fresh.data.name = 'Shape 属性'
        assert not fresh.material_slots
    yield from settle()
    before = scene_state(win)
    yield from choose(win, 'MATERIAL')
    check(win, 'MATERIAL', *roles)
    shot(win, '09-material-new')
    assert scene_state(win) == before
    fresh.data.materials.append(bpy.data.materials.new('材质 A'))
    fresh.data.materials.append(bpy.data.materials.new('材质 B'))
    yield from settle()
    shot(win, '10-slots')
    with override(win, 'WINDOW'):
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    yield from settle()
    yield from choose(win, 'SHAPE')
    check(win, 'SHAPE', *roles)
    with override(win, 'WINDOW'):
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    for add in (bpy.ops.curve.primitive_bezier_curve_add, bpy.ops.surface.primitive_nurbs_surface_surface_add,
                bpy.ops.object.text_add):
        with override(win, 'WINDOW'):
            assert add() == {'FINISHED'}
        yield from settle()
        yield from choose(win, 'SHAPE')
        check(win, 'SHAPE', *roles)
    with override(win, 'WINDOW'):
        assert bpy.ops.object.armature_add(enter_editmode=True) == {'FINISHED'}
    yield from settle()
    check(win, 'BONE', 'OBJECT', 'DATA', 'BONE')
    shot(win, '11-edit-bone')
    yield from choose(win, 'DATA')
    check(win, 'DATA', 'OBJECT', 'DATA', 'BONE')
    with override(win, 'WINDOW'):
        assert bpy.ops.object.mode_set(mode='POSE') == {'FINISHED'}
    yield from settle()
    check(win, 'BONE', 'OBJECT', 'DATA', 'BONE')
    shot(win, '12-pose')
    with override(win, 'WINDOW'):
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    yield from settle()
    check(win, 'OBJECT', 'OBJECT', 'DATA')
    yield from activate(win, cube)
    yield from widths(win)
    yield from swap(win)
    assert dock._current(view(win)) == 'Channel Box'

    print('AXISMELD_PROPERTY_TABS_PASS', flush=True)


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
