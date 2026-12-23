# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Factory UI, 1600x950, --enable-event-simulate. Exercise the native Common page."""

import os
from pathlib import Path
import sys
import traceback

import bpy
from bl_ui import space_axismeld_dock as dock, space_axismeld_workspaces as ws

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_r4_channel_cases import _changed, _channel_field_point, _divider, _panel_image

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT)).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
ART.mkdir(parents=True, exist_ok=True)
LOG = ART / 'common-interaction.log'
COMMON = 'AXISMELD_CHANNEL'


def log(*args):
    print(*args, flush=True)
    with LOG.open('a', encoding='utf8') as stream:
        print(*args, file=stream)


def wait(count=6):
    for _ in range(count):
        yield


def selection_scope(ctx, win, obj, view, props, body, image):
    # One view sees both selected objects, the other only sees the active mesh.
    def region(area):
        return next(r for r in area.regions if r.type == 'WINDOW')

    def in_area(area):
        return ctx.temp_override(window=win, area=area, region=region(area))

    def names(objects):
        return sorted(o.name for o in objects)

    def reset(token, targets):
        return bpy.ops.ui.axismeld_channel_action('EXEC_DEFAULT', False, token=token,
                                                operation='RESET', mask=1, targets=targets)

    def values():
        return obj.location.x, peer.location.x

    def type_seven(before, after):
        x, y = _channel_field_point(body, before, after, ctx.preferences.system.ui_scale, 'Translate X')
        point = dict(x=x, y=y)
        log('X_FIELD', point, 'from_top', body.y + body.height - y)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **point)
        yield from wait(4)
        for kind in ('LEFTMOUSE', 'SEVEN', 'RET'):
            win.event_simulate(type=kind, value='PRESS', **point, **({'unicode': '7'} if kind == 'SEVEN' else {}))
            yield from wait(2)
            win.event_simulate(type=kind, value='RELEASE', **point)
            yield from wait(2)
        yield from wait()

    win.workspace['axismeld_layout_locked'] = 0
    peer = obj.copy()
    win.view_layer.active_layer_collection.collection.objects.link(peer)
    obj.location.x, peer.location.x = 1, 4
    yield from wait()
    with in_area(view):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
    yield from wait(16)
    left, right = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D' and
                          not a.axismeld_outliner_tool_active), key=lambda a: a.x)
    all_names = sorted([obj.name, peer.name])
    peer.select_set(True)
    yield from wait()
    with in_area(props):
        assert dock.channel_host.source_area(ctx) == right
        assert names(ctx.selected_editable_objects) == all_names
        token, previous = dock._channel_token(ctx), dock._channel_targets(ctx)
    peer.select_set(False)
    with in_area(right):
        assert bpy.ops.view3d.localview(frame_selected=True) == {'FINISHED'}
    yield from wait()
    with in_area(left):
        peer.select_set(True)
        assert names(ctx.selected_editable_objects) == all_names
    yield from wait()
    with in_area(right):
        assert names(ctx.selected_editable_objects) == [obj.name]
    with in_area(props):
        selected = names(ctx.selected_objects)
        editable = names(ctx.selected_editable_objects)
        assert token and dock._channel_token(ctx) == token
        stale = reset(token, previous)
        after_stale = values()
        obj.location.x, peer.location.x = 1, 4
        fresh = reset(token, dock._channel_targets(ctx))
        after_reset = values()
    yield from wait()
    before = image('reset')
    obj.location.x, peer.location.x = 1, 4
    yield from wait()
    unaffected = tuple(obj.location[1:]), tuple(peer.location)
    yield from type_seven(before, image('input'))
    assert (tuple(obj.location[1:]), tuple(peer.location)) == unaffected
    log('SCOPE', selected, editable, 'stale', stale, after_stale, 'reset', fresh, after_reset, 'input', values())
    assert selected == editable == [obj.name]
    assert stale == {'CANCELLED'} and after_stale == (1, 4)
    assert fresh == {'FINISHED'} and after_reset == (0, 4)
    assert values() == (7, 4)
    win.view_layer.objects.active = peer
    yield from wait()
    with in_area(props):
        assert not dock._channel_token(ctx)
        assert ctx.active_object is None and ctx.object is None
    assert win.view_layer.objects.active == peer
    win.view_layer.objects.active = obj
    props.spaces.active.context = 'OBJECT'
    yield from wait()
    with in_area(props):
        assert names(ctx.selected_editable_objects) == all_names
    props.spaces.active.context = COMMON
    with in_area(right):
        assert bpy.ops.view3d.localview(frame_selected=False) == {'FINISHED'}
    yield from wait()
    peer.select_set(True)
    with in_area(props):
        assert names(ctx.selected_editable_objects) == all_names
        assert reset(dock._channel_token(ctx), dock._channel_targets(ctx)) == {'FINISHED'}
        assert values() == (0, 0)
    log('RESTORED', all_names, values())
    # Removing the adjacent viewport must not redirect writes to the other split.
    right.type = 'TEXT_EDITOR'
    yield from wait()
    with in_area(props):
        assert props.spaces.active.context == COMMON and not dock.channel_host.source_area(ctx)
        assert not ctx.selected_objects and not ctx.selected_editable_objects
        assert ctx.active_object is None and ctx.object is None and not dock._channel_token(ctx)
    assert win.view_layer.objects.active == obj
    right.type = 'VIEW_3D'
    yield from wait()
    with in_area(props):
        assert ctx.active_object == ctx.object == obj
        assert names(ctx.selected_editable_objects) == all_names
    log('REBOUND', all_names)


def suite(draws):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    ctx = bpy.context
    win = ctx.window
    prefs = ctx.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = prefs.view.show_tooltips = False
    prefs.view.language = 'en_US'
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(12)
    assert ctx.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(22)
    assert win.workspace.get('axismeld_maya_layout')
    view, = [a for a in win.screen.areas if a.type == 'VIEW_3D' and not a.axismeld_outliner_tool_active]
    props, = [a for a in win.screen.areas if a.type == 'PROPERTIES']
    body = next(r for r in props.regions if r.type == 'WINDOW')
    viewport = next(r for r in view.regions if r.type == 'WINDOW')
    space = props.spaces.active
    scale = prefs.system.ui_scale
    log('GEOMETRY', win.width, win.height, body.x, body.y, body.width, body.height, scale, space.context)
    assert body.width > 175 * scale and body.height > 400 * scale
    assert space.context == COMMON and not view.spaces.active.show_region_ui
    obj = win.view_layer.objects.active
    assert obj and obj.type == 'MESH' and obj.select_get() and not obj.modifiers and not obj.animation_data

    def override():
        return ctx.temp_override(window=win, area=props, region=body)

    def grab(name):
        with override():
            assert bpy.ops.screen.screenshot('EXEC_DEFAULT', False, filepath=str(ART / (name + '.png'))) == {'FINISHED'}

    def image(name):
        return _panel_image(dict(root=ART, win=win, grab=grab), body, 'common-' + name)

    if os.environ.get('AXISMELD_COMMON_CASE') == 'selection':
        yield from selection_scope(ctx, win, obj, view, props, body, image)
        return
    original = obj.matrix_world.copy(), win.view_layer.active_layer_collection.collection

    def snapshot(name, expected=COMMON):
        assert space.context == expected and not view.spaces.active.show_region_ui
        with ctx.temp_override(window=win, area=view, region=viewport):
            screen = ws._capture_screen(ctx, win)
        page, = [a['spaces'][0] for a in screen['areas'] if a['spaces'][0]['type'] == 'PROPERTIES']
        assert page['common_page'] == (expected == COMMON), page
        splits = page.get('common_layer_split', 2600), page.get('common_modifier_split', 5300)
        assert 0 < splits[0] < splits[1] < 10000, page
        pixels = image(name)
        log('SPLITS', name, expected, splits)
        if expected == COMMON:
            # Find the real dotted handles in two disjoint bands around the serialized heights.
            for ratio in splits:
                y = round(ratio * body.height / 10000)
                observed = y - 9 + _divider(pixels[y - 9:y + 10])
                assert abs(observed - y) <= 2, (name, observed, y)
        return splits, pixels

    def send(kind, point, value='PRESS'):
        x, y = point
        win.event_simulate(type=kind, value=value, x=body.x + x, y=body.y + y)

    def move(point):
        send('MOUSEMOVE', point, 'NOTHING')
        yield from wait(4)

    def settle():
        yield from move((-25, body.height // 2))
        yield from wait(6)

    def drag(start, dy, cancel=False):
        x = body.width // 2
        end = start + dy
        log('DRAG', x, start, end, cancel)
        yield from move((x, start))
        send('LEFTMOUSE', (x, start))
        yield from wait(2)
        yield from move((x, start + dy // 2))
        yield from move((x, end))
        if cancel:
            send('ESC', (x, end))
            send('ESC', (x, end), 'RELEASE')
            yield from wait(3)
        send('LEFTMOUSE', (x, end), 'RELEASE')
        yield from settle()

    def heights(splits):
        return tuple(round(v * body.height / 10000) for v in splits)

    yield from settle()
    assert draws == set(PARTS), draws
    initial, _ = snapshot('initial')
    assert initial == (2600, 5300)
    lower, upper = heights(initial)
    delta = round(36 * scale)
    yield from drag(lower, -delta)
    first, _ = snapshot('lower')
    assert first[1] == initial[1] and abs(heights(first)[0] - (lower - delta)) <= 2
    yield from drag(upper, delta)
    saved, _ = snapshot('upper')
    assert saved[0] == first[0] and abs(heights(saved)[1] - (upper + delta)) <= 2
    lower, upper = heights(saved)
    yield from drag(upper, -delta, cancel=True)
    unchanged, empty = snapshot('cancel')
    assert unchanged == saved

    # Use the real Add Modifier operator from Common. An expanded native stack must scroll.
    for kind in ('BEVEL', 'SOLIDIFY', 'TRIANGULATE', 'SMOOTH'):
        count = len(obj.modifiers)
        with override():
            assert bpy.ops.object.modifier_add(type=kind) == {'FINISHED'}
        yield from wait(10)
        mod = obj.modifiers[-1]
        log('ADD', kind, mod.type, mod.show_expanded, len(obj.modifiers))
        assert len(obj.modifiers) == count + 1 and mod.type == kind and mod.show_expanded
        assert space.context == COMMON
    same, expanded = snapshot('expanded')
    assert same == saved
    middle = slice(lower + 10, upper - round(45 * scale))
    keep = slice(8, body.width - 18)
    assert _changed(empty[middle, keep], expanded[middle, keep]) > 150
    # Prove the expander controls live native panels, even when their names also appear above.
    for mod in obj.modifiers:
        mod.show_expanded = False
    props.tag_redraw()
    yield from wait(12)
    same, collapsed = snapshot('collapsed')
    assert same == saved and _changed(expanded[middle, keep], collapsed[middle, keep]) > 150
    for mod in obj.modifiers:
        mod.show_expanded = True
    props.tag_redraw()
    yield from wait(12)
    same, before = snapshot('reopened')
    assert same == saved and _changed(collapsed[middle, keep], before[middle, keep]) > 150
    point = body.width // 3, (lower + upper) // 2
    yield from move(point)
    send('WHEELDOWNMOUSE', point)
    yield from wait()
    yield from settle()
    same, after = snapshot('scroll')
    changes = [_changed(before[rows, keep], after[rows, keep])
               for rows in (slice(upper + 10, -8), middle, slice(8, lower - 10))]
    log('WHEEL', point, changes)
    assert same == saved and changes[0] < 8 and changes[1] > 80 and changes[2] < 8, changes

    def animation():
        with override():
            return dock._attribute_view(ctx) in dock._anim_views

    assert not animation()
    for x, target, label in ((86, True, 'animation'), (30, False, 'display')):
        # Same English Display / Anim buttons as the sidebar, relative to the lower grip.
        point = round(x * scale), lower - round(22 * scale)
        yield from move(point)
        send('LEFTMOUSE', point)
        yield from wait(2)
        send('LEFTMOUSE', point, 'RELEASE')
        yield from settle()
        same, pixels = snapshot(label)
        log('LAYER', point, label, animation())
        assert same == saved and animation() == target and not obj.animation_data
        assert _changed(after[8:lower - 8, keep], pixels[8:lower - 8, keep]) > 80
        assert _changed(after[middle, keep], pixels[middle, keep]) < 8
        after = pixels

    for page in ('OBJECT', 'MODIFIER', COMMON):
        with override():
            space.context = page
        yield from wait()
        draws.clear()
        props.tag_redraw()
        yield from wait(12)
        same, pixels = snapshot('return-' + page, page)
        assert draws == (set(PARTS) if page == COMMON else set()), (page, draws)
        assert same == saved and len(obj.modifiers) == 4
        if page != COMMON:
            assert _changed(after[10:-10, keep], pixels[10:-10, keep]) > 500
    assert not animation() and win.view_layer.objects.active == obj
    assert (obj.matrix_world.copy(), win.view_layer.active_layer_collection.collection) == original


PARTS = ('channel_bar', 'channels', 'modifier_bar', 'modifiers', 'layer_bar', 'layers')
drawn = set()
hooks = []


def watch(part):
    def observe(self, context):
        drawn.add(part)
    panel = getattr(bpy.types, 'PROPERTIES_PT_axismeld_' + part)
    panel.append(observe)
    hooks.append((panel, observe))


for part in PARTS:
    watch(part)
steps = suite(drawn)


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        for panel, observe in hooks:
            panel.remove(observe)
        print('AXISMELD_COMMON_INTERACTION_PASS', flush=True)
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        with LOG.open('a', encoding='utf8') as stream:
            traceback.print_exc(file=stream)
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
