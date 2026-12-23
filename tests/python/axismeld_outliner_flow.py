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
    parser.add_argument('--native-double-click', action='store_true',
                        help='Check Windows mouse dispatch in a separate private desktop')
    args = parser.parse_args()
    program = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    event_mode = '--debug-events' if args.native_double_click else '--enable-event-simulate'
    cmd = [str(program), '--offline-mode', '--disable-autoexec', event_mode,
           '--window-border', '--window-geometry', '70', '70', '1440', '900',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    if args.native_double_click:
        cmd += ['--', '--native-double-click']
    log = root / 'events.log'
    result = run_private(cmd, isolated_environment(root), log, timeout=120)
    data = log.read_bytes()
    if args.native_double_click:
        checked = (b'LEFTMOUSE' in data and b'DOUBLE_CLICK' in data and
                   b'OUTLINER_CASE native double-click opened rename' in data and (root / 'rename.png').is_file())
    else:
        checked = all((root / (lang + '.png')).is_file() for lang in ('en_US', 'zh_HANS'))
    result['passed'] = (not result['returncode'] and not result['foreground'] and result['samples'] > 0 and
                        b'AXISMELD_OUTLINER_FLOW_PASS' in data and b'Traceback' not in data and checked)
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


def common_delete_key(window):
    from bl_ui import space_axismeld_layer_bar as bar, space_axismeld_layer_membership as membership

    props = next(a for a in window.screen.areas if a.type == 'PROPERTIES')
    region = next(r for r in props.regions if r.type == 'WINDOW')
    scale = C.preferences.system.ui_scale
    x = region.x + round(126 * scale)
    y = region.y + round(.26 * region.height - 83 * scale)

    def send(button, shift=False):
        window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from range(2)
        for value in ('PRESS', 'RELEASE'):
            window.event_simulate(type=button, value=value, x=x, y=y, shift=shift)
            yield
        yield from range(3)

    seen = []
    operator = membership.OUTLINER_OT_axismeld_review_layers
    original = operator.draw

    def draw(self, context):
        seen.append((self.action, tuple(item.name for item in self.layers)))
        original(self, context)

    before = state()
    operator.draw = draw
    try:
        yield from send('DEL')
        assert not seen
        yield from send('LEFTMOUSE')
        with C.temp_override(window=window, area=props, region=region):
            selected = bar._identity(window.view_layer.layer_collection.children['Collection'])
            assert bar._display(C).selected == {selected}
        yield from send('DEL', shift=True)
        assert not seen
        # A temporary add-on owns the same key only inside this isolated test.
        maps = C.window_manager.keyconfigs
        addon = maps.addon.keymaps.new(name='Property Editor', space_type='PROPERTIES')
        binding = addon.keymap_items.new('screen.frame_offset', 'DEL', 'PRESS', head=True)
        binding.properties.delta = 3
        frame = window.scene.frame_current
        try:
            maps.update()
            yield from range(3)
            yield from send('DEL')
            assert not seen and window.scene.frame_current == frame + 3
        finally:
            addon.keymap_items.remove(binding)
            maps.update()
            window.scene.frame_set(frame)
        yield from range(3)
        yield from send('DEL')
        assert seen and set(seen) == {('DELETE', ('Collection',))}, seen
        yield from send('ESC')
        assert state() == before
    finally:
        operator.draw = original
    print('OUTLINER_CASE Delete requires hover and selection, opens review, Escape retains objects', flush=True)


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
        color = bpy.ops.outliner.axismeld_layer_color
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
            result = bpy.ops.outliner.axismeld_layer_members(
                'INVOKE_DEFAULT', token=str(extra.session_uid), row_request=bar._request(C, item),
                extend_selection=extend)
            assert result == {'FINISHED'} and cube.select_get() and light.select_get() == extend
        assert list(dock._direct_collections(root, cube)) == [original, extra, excluded]
    print('OUTLINER_CASE direct links, color, stale popup and selection', flush=True)
    yield from common_order(window, area, region, extra)
    yield from common_delete(window, area, region)


def common_delete(window, area, region):
    from bl_ui import space_axismeld_layer_membership as membership, space_axismeld_layer_bar as bar
    from types import SimpleNamespace

    def override():
        return C.temp_override(window=window, area=area, region=region)

    def key(code):
        for value in ('PRESS', 'RELEASE'):
            window.event_simulate(type=code, value=value, x=region.x + 35, y=region.y + 60)
            yield
        yield from range(4)

    root = window.scene.collection
    layer = window.view_layer
    # The original Collection has a child. Its child also occurs under the root.
    # Another collection is shared between two scenes, with one path per view.
    shared = bpy.data.collections.new('Shared across scenes')
    other = bpy.data.scenes['Other'].collection
    root.children.link(shared)
    other.children.link(shared)
    layer.update()
    yield from range(3)
    with override():
        assert area.type == 'PROPERTIES' and membership._allowed(C)
        for protected in ('Collection', 'New Details', shared.name):
            item = layer.layer_collection.children[protected]
            token = bar._identity(item)
            op = SimpleNamespace(action='DELETE', token=token, request=bar._request(C, item),
                                 source=membership._source(C, 'DELETE', token))
            try:
                membership._plan(C, op)
            except ValueError as error:
                assert protected in str(error), error
            else:
                raise AssertionError(protected)
    for populated in (False, True):
        collection = bpy.data.collections.new('Delete Test')
        root.children.link(collection)
        if populated:
            member = bpy.data.objects.new('Preserved', None)
            collection.objects.link(member)
        layer.update()
        yield from range(3)
        with override():
            item = layer.layer_collection.children[collection.name]
            state = bar._display(C, write=True)
            state.row = bar._identity(item)
            token = '' if populated else state.row
            kwargs = dict(action='DELETE', token=token, request=bar._request(C, item) if token else '',
                          source=membership._source(C, 'DELETE', token))
            review = bpy.ops.outliner.axismeld_review_layers
            assert review('INVOKE_DEFAULT', **kwargs) == {'RUNNING_MODAL'}
        yield from range(3)
        if populated:
            collection.name = 'Changed after review'
            collection.objects.link(window.scene.objects['Cube'])
            yield from key('RET')
            assert collection.name in root.children and member.name in collection.objects
            collection.objects.unlink(window.scene.objects['Cube'])
            with override():
                assert review('INVOKE_DEFAULT', **kwargs) == {'RUNNING_MODAL'}
            yield from range(3)
        name = collection.name
        yield from key('RET')
        assert name not in bpy.data.collections and name not in root.children
        if populated:
            assert member.name in root.objects and member.users_collection == (root,)
    assert shared.name in root.children and shared.name in other.children
    print('OUTLINER_CASE Common deletion, protected paths, stale confirmation and retained objects', flush=True)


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
    # An intermediate preview must move with the mouse, with no model commit on Escape.
    yield from send(grip, first)
    yield from send(grip, first, 'LEFTMOUSE', 'PRESS')
    for label, distance in (('near', 11), ('far', 23)):
        yield from send(grip, first - round(distance * scale))
        assert order() == start
        with C.temp_override(window=window):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / ('drag-' + label + '.png'))) == {'FINISHED'}
    yield from send(grip, second, 'ESC', 'PRESS')
    yield from send(grip, second, 'ESC', 'RELEASE')
    yield from send(grip, second, 'LEFTMOUSE', 'RELEASE')
    assert order() == start and [child.collection for child in parent.children] == start
    with C.temp_override(window=window):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / 'drag-cancel.png')) == {'FINISHED'}
    # Release over a different control in the target card, never a grip/name.
    for button, source, target in (('LEFTMOUSE', first, second - 3), ('MIDDLEMOUSE', second, first + 3)):
        # No preceding hover on the grip. A queued press can arrive while
        # the previous camera button still owns the highlight.
        yield from send(camera, source)
        yield from send(grip, source, button, 'PRESS')
        yield from send(camera, target)
        if button == 'LEFTMOUSE':
            with C.temp_override(window=window):
                bpy.ops.screen.screenshot(filepath=str(ROOT / 'common-drop.png'))
        yield from send(camera, target, button, 'RELEASE')
        expected = [start[1], start[0], *start[2:]] if button == 'LEFTMOUSE' else start
        assert order() == expected and [child.collection for child in parent.children] == start
        assert not start[0].hide_render and not extra.hide_render
    print('OUTLINER_CASE second-row camera, sibling grips and full-row targets', flush=True)
    yield from local_visibility(window, area, region, start, second, send)


def local_visibility(window, props, region, order, second, send):
    """An eye in Properties belongs to just the adjoining 3D view and occurrence."""
    from bl_ui import space_axismeld_channel_host as host, space_axismeld_layer_bar as bar

    def source(view):
        body = next(r for r in view.regions if r.type == 'WINDOW')
        return C.temp_override(window=window, area=view, region=body)

    window.workspace['axismeld_layout_locked'] = 0
    main, = (a for a in window.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region)
    with source(main):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
    yield from range(6)
    left, right = sorted((a for a in window.screen.areas if a.type == 'VIEW_3D' and
                          a.axismeld_active_view_region), key=lambda a: a.x)
    with C.temp_override(window=window, area=props, region=region):
        assert host.source_area(C) == right
    with source(right):
        right.spaces.active.use_local_collections = True
    yield from range(6)
    root = window.view_layer.layer_collection
    first, target = (root.children[c.name] for c in order[:2])
    shared = first.children[target.name]
    layers = (first, target, shared)

    def visibility(view):
        with source(view):
            return tuple(layer.visible_get() for layer in layers)

    baseline = (True, True, True)
    assert visibility(left) == visibility(right) == baseline
    eye = region.x + round(21 * C.preferences.system.ui_scale)
    for visible in (False, True):
        yield from send(eye, second)
        yield from send(eye, second, 'LEFTMOUSE', 'PRESS')
        yield from send(eye, second, 'LEFTMOUSE', 'RELEASE')
        yield from range(3)
        global_state = tuple(layer.hide_viewport for layer in layers)
        print('LOCAL_EYE', visible, visibility(left), visibility(right), global_state, flush=True)
        assert not any(global_state) and visibility(left) == baseline
        assert visibility(right) == (True, visible, True)
        if not visible:
            # The same object is still selectable through a different, visible path.
            # This hidden row must not select it or change the active object.
            cube, light = (window.scene.objects[key] for key in ('Cube', 'Light'))
            cube.select_set(False)
            light.select_set(True)
            window.view_layer.objects.active = light
            with C.temp_override(window=window, area=props, region=region):
                result = bpy.ops.outliner.axismeld_layer_members(
                    'INVOKE_DEFAULT', token=str(target.collection.session_uid), row_request=bar._request(C, target))
                assert result == {'CANCELLED'} and not cube.select_get() and light.select_get()
                assert window.view_layer.objects.active == light
    with C.temp_override(window=window, area=props, region=region):
        action = dict(action='LOCAL_EYE', token=bar._identity(target))
        stamp = repr(bar._source(C))
        assert bpy.ops.outliner.axismeld_layer_row(source='stale', **action) == {'CANCELLED'}
    with source(right):
        right.spaces.active.use_local_collections = False
    yield from range(4)
    with C.temp_override(window=window, area=props, region=region):
        assert bpy.ops.outliner.axismeld_layer_row(source=stamp, **action) == {'CANCELLED'}
    assert visibility(left) == visibility(right) == baseline
    for hidden in (True, False):
        yield from send(eye, second)
        yield from send(eye, second, 'LEFTMOUSE', 'PRESS')
        yield from send(eye, second, 'LEFTMOUSE', 'RELEASE')
        global_state = tuple(layer.hide_viewport for layer in layers)
        print('GLOBAL_EYE', hidden, visibility(left), visibility(right), global_state, flush=True)
        if global_state != (False, hidden, False):
            with C.temp_override(window=window):
                bpy.ops.screen.screenshot(filepath=str(ROOT / 'unexpected-eye.png'))
        assert global_state == (False, hidden, False)
    print('OUTLINER_CASE local visibility and shared paths', flush=True)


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
    from bl_ui import space_axismeld_channel_points as points, space_axismeld_channel_controls as controls
    calls = []
    labels = set()
    draw, label = points.draw, controls.row_label

    def draw_points(layout, context):
        if context.area.type == 'PROPERTIES' and context.mode == 'EDIT_MESH':
            calls.append('vertex data')
        draw(layout, context)

    def title(mode, name, axis, compact):
        result = label(mode, name, axis, compact)
        if C.area.type == 'PROPERTIES':
            labels.add(result)
        return result

    view = next(a for a in window.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region)
    points.draw, controls.row_label = draw_points, title
    try:
        with C.temp_override(window=window, area=view, region=view.axismeld_active_view_region):
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        yield from range(5)
        with C.temp_override(window=window):
            bpy.ops.screen.screenshot(filepath=str(ROOT / 'common-vertices.png'))
        with C.temp_override(window=window, area=view, region=view.axismeld_active_view_region):
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        yield from range(4)
        assert not calls and {(f'{name} {axis}', True)
                              for name in ('Translate', 'Rotate', 'Scale') for axis in 'XYZ'} <= labels
    finally:
        points.draw, controls.row_label = draw, label
    print('OUTLINER_CASE full transform labels and no mesh data foldout', flush=True)
    yield from common_delete_key(window)
    yield from common_rows(window)


if sys.argv[-1] == '--native-double-click':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_outliner_double_click import double_click
    steps = double_click(C, ROOT)
else:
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
