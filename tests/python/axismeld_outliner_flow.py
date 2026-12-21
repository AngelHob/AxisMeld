# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check Maya Outliner display presets against a real, isolated Blender window."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    program = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cmd = [str(program), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-border', '--window-geometry', '70', '70', '1440', '900',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    result = run_private(cmd, isolated_environment(root), log, timeout=120)
    data = log.read_bytes()
    result['passed'] = (not result['returncode'] and not result['foreground'] and
                        b'AXISMELD_OUTLINER_FLOW_PASS' in data and b'Traceback' not in data and
                        all((root / (lang + '.png')).is_file() for lang in ('en_US', 'zh_HANS')))
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from bl_ui import space_outliner as ui

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve() == ROOT / 'user/config'
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False


def state():
    return (C.view_layer.objects.active.name,
            sorted((o.name, o.select_get(), o.hide_get(), o.parent.name if o.parent else None,
                    tuple(c.name for c in o.users_collection), tuple(s.name for s in o.material_slots),
                    tuple(tuple(row) for row in o.matrix_world)) for o in C.scene.objects))


def common_rows(window):
    from bl_ui import space_axismeld_dock as dock, space_axismeld_layer_bar as bar
    from bl_ui.space_axismeld_layer_edit import _button_origin

    area = next(a for a in window.screen.areas if a.type == 'PROPERTIES')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    root = window.scene.collection
    cube, light = (window.scene.objects[key] for key in ('Cube', 'Light'))
    original = root.children['Collection']
    extra = bpy.data.collections.new('Details')
    excluded = bpy.data.collections.new('Excluded')
    root.children.link(extra)
    root.children.link(excluded)
    original.children.link(extra)
    other = bpy.data.scenes.new('Other')
    for owner in (root, extra, excluded, other.collection):
        owner.objects.link(cube)
    layer = window.view_layer
    layer.layer_collection.children[excluded.name].exclude = True
    extra.hide_viewport = True
    layer.update()
    yield
    assert list(dock._direct_collections(root, cube)) == [root, original, extra, excluded]
    assert list(dock._direct_collections(other.collection, light)) == []
    extra.hide_viewport = False
    root.objects.unlink(cube)
    layer.update()
    yield
    assert list(dock._direct_collections(root, cube)) == [original, extra, excluded]
    with C.temp_override(window=window, area=area, region=region):
        item = layer.layer_collection.children[extra.name]
        origin = _button_origin(C, item)
        token = bar._identity(item)
        color = bpy.ops.axismeld.layer_color
        assert color(token=token, origin=origin, tag='COLOR_04') == {'FINISHED'}
        assert extra.color_tag == 'COLOR_04'
        assert color(token=token, origin=origin, tag='COLOR_04') == {'CANCELLED'}
        extra.name = 'New Details'
        assert color(token=token, origin=origin, tag='NONE') == {'CANCELLED'}
        assert extra.color_tag == 'COLOR_04'
        assert color(token=token, origin=_button_origin(C, item), tag='NONE') == {'FINISHED'}
        assert extra.color_tag == 'NONE'
        light.select_set(True)
        cube.select_set(False)
        layer.objects.active = light
        for extend in (True, False):
            result = bpy.ops.axismeld.layer_members(
                'INVOKE_DEFAULT', token=str(extra.session_uid), row_request=bar._request(C, item),
                extend_selection=extend)
            assert result == {'FINISHED'} and cube.select_get() and light.select_get() == extend
        assert list(dock._direct_collections(root, cube)) == [original, extra, excluded]
    print('OUTLINER_CASE direct links, color, stale popup and selection', flush=True)
    yield from common_order(window, area, region, extra)


def common_order(window, area, region, extra):
    """Catch a drag handle on the first row stealing clicks from the next."""
    from bl_ui import space_axismeld_layer_bar as bar

    scale = C.preferences.system.ui_scale
    parent = window.view_layer.layer_collection
    # Fresh Maya layout, lower 26% dedicated to Display / Anim.
    first = region.y + round(.26 * region.height - 83 * scale)
    second = first - round(32 * scale)
    grip = region.x + region.width - round(23 * scale)
    camera = region.x + round(41 * scale)

    def order():
        with C.temp_override(window=window, area=area, region=region):
            rows = bar._display(C).ordered(parent, enumerate(parent.children))
            return [item.collection for _, item in rows]

    def send(x, y, key='MOUSEMOVE', value='NOTHING'):
        window.event_simulate(type=key, value=value, x=x, y=y)
        yield
        yield

    yield
    yield
    start = order()
    assert start[1] == extra
    for hidden in (True, False):
        yield from send(camera, second)
        yield from send(camera, second, 'LEFTMOUSE', 'PRESS')
        yield from send(camera, second, 'LEFTMOUSE', 'RELEASE')
        assert extra.hide_render == hidden and not start[0].hide_render and order() == start
    for button, source, target in (('LEFTMOUSE', second, first + 4), ('MIDDLEMOUSE', first, second - 4)):
        yield from send(grip, source)
        yield from send(grip, source, button, 'PRESS')
        yield from send(grip, target)
        yield from send(grip, target, button, 'RELEASE')
        expected = [start[1], start[0], *start[2:]] if button == 'LEFTMOUSE' else start
        assert order() == expected and [child.collection for child in parent.children] == start
    print('OUTLINER_CASE second-row camera and sibling grips', flush=True)


def suite():
    window = C.window_manager.windows[0]
    assert window.workspace.get('axismeld_maya_layout')
    area = next(a for a in window.screen.areas if a.type == 'OUTLINER')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    space = area.spaces.active
    op = bpy.ops.outliner.axismeld_display
    assert space.use_filter_object and space.use_filter_children
    assert not space.use_filter_collection and not space.use_filter_object_content

    def override():
        return C.temp_override(window=window, area=area, region=region)

    def event(key, value):
        window.event_simulate(type=key, value=value, x=region.x + region.width // 2, y=region.y + region.height // 2)

    space.display_mode = 'SCENES'
    with override():
        assert not op.poll()
    space.display_mode = 'VIEW_LAYER'
    space.use_sync_select = False
    space.filter_text = 'Cube'
    space.filter_state = 'VISIBLE'
    space.filter_invert = True
    space.use_filter_object_camera = False
    space.use_filter_object_data = False
    space.use_filter_object_materials = True
    space.use_filter_children = False
    space.use_filter_object = False
    before = state()
    with override():
        assert op.poll()
        assert op(preset='HIERARCHY') == {'FINISHED'}
        assert space.use_filter_object and space.use_filter_children
        assert not space.use_filter_collection and not space.use_filter_object_content
        assert space.filter_state == 'VISIBLE' and space.filter_invert
        assert op(preset='SELECTED') == {'FINISHED'}
        assert space.filter_state == 'SELECTED' and not space.filter_invert
        assert not space.use_filter_collection
    yield
    with override():
        assert op(preset='COLLECTIONS') == {'FINISHED'}
        assert space.use_filter_collection and space.use_filter_object_content
        assert space.filter_state == 'SELECTED'
        assert op(preset='ALL') == {'FINISHED'}
        assert space.filter_state == 'ALL' and not space.filter_invert
        assert not space.use_filter_object_data and space.use_filter_object_materials
        assert not space.use_sync_select and not space.use_filter_object_camera and space.filter_text == 'Cube'
    assert state() == before
    space.filter_text = ''
    space.use_sync_select = True
    event('MOUSEMOVE', 'NOTHING')
    yield
    yield
    with override():
        assert bpy.ops.outliner.show_active() == {'FINISHED'}
    print('OUTLINER_CASE presets and show_active', flush=True)

    drawn = []
    original = ui._draw_tree_presets

    def record(layout, context, presets):
        original(layout, context, presets)
        if presets == ('HIERARCHY', 'COLLECTIONS'):
            drawn.append(context.preferences.view.language)

    ui._draw_tree_presets = record
    try:
        for lang in ('en_US', 'zh_HANS'):
            C.preferences.view.language = lang
            C.preferences.view.use_translate_interface = True
            yield
            with override():
                assert bpy.ops.wm.call_menu(name='OUTLINER_MT_axismeld_display') in ({'INTERFACE'}, {'FINISHED'})
            yield
            yield
            assert lang in drawn, drawn
            with C.temp_override(window=window):
                assert bpy.ops.screen.screenshot(filepath=str(ROOT / (lang + '.png'))) == {'FINISHED'}
            event('ESC', 'PRESS')
            event('ESC', 'RELEASE')
            yield
            yield
            print('OUTLINER_CASE menu', lang, flush=True)
    finally:
        ui._draw_tree_presets = original
    assert state() == before
    yield from common_rows(window)


steps = suite()


def tick():
    try:
        next(steps)
        return .1
    except StopIteration:
        print('AXISMELD_OUTLINER_FLOW_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.8)
