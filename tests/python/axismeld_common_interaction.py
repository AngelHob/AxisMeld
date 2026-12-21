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
from axismeld_r4_channel_cases import _changed, _divider, _panel_image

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


def suite(draws):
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
        assert bpy.ops.axismeld.maya_layout() == {'FINISHED'}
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
    original = obj.matrix_world.copy(), win.view_layer.active_layer_collection.collection

    def override():
        return ctx.temp_override(window=win, area=props, region=body)

    def grab(name):
        with override():
            assert bpy.ops.screen.screenshot('EXEC_DEFAULT', False, filepath=str(ART / (name + '.png'))) == {'FINISHED'}

    def image(name):
        return _panel_image(dict(root=ART, win=win, grab=grab), body, 'common-' + name)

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
