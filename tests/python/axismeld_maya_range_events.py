# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the two timeline grips by real header hit testing in a factory window."""
import os
from pathlib import Path
import sys
import traceback

import bpy


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT))
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath


def settle(count=4):
    for _ in range(count):
        yield


def suite():
    ctx = bpy.context
    win = ctx.window
    ctx.preferences.use_preferences_save = False
    ctx.preferences.view.show_splash = False
    ctx.preferences.view.language = 'zh_HANS'
    ctx.preferences.view.use_translate_interface = True

    def header():
        area, = [a for a in win.screen.areas if a.ui_type == 'TIMELINE']
        return next(r for r in area.regions if r.type == 'HEADER')

    def state():
        scene = ctx.scene
        return scene.use_preview_range, scene.frame_preview_start, scene.frame_preview_end

    def grips(name, *, expect=True):
        # Locate the grips from rendered pixels, without calling any production geometry helper.
        path = ART / (name + '.png')
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            image.colorspace_settings.name = 'Non-Color'
            head = header()
            y = head.y + head.height // 2
            start = (y * image.size[0] + head.x) * 4
            line = image.pixels[start:start + head.width * 4]
            color = (76, 145, 214) if state()[0] else (120, 138, 156)
            spans = []
            for i in range(0, len(line), 4):
                if all(abs(255 * line[i + j] - c) < 3 for j, c in enumerate(color)):
                    x = head.x + i // 4
                    if not spans or x != spans[-1][-1] + 1:
                        spans.append([])
                    spans[-1].append(x)
            hits = [s[len(s) // 2] for s in spans if len(s) >= 5]
            print('grips', name, hits, state(), flush=True)
            assert len(hits) == (2 if expect else 0), (name, hits)
            if expect:
                return hits[0], (hits[0] + hits[1]) // 2, hits[1]
        finally:
            bpy.data.images.remove(image)

    def drag(x, dx, *, cancel=None, bounce=False):
        head = header()
        y = head.y + head.height // 2

        def event(kind, action, at):
            win.event_simulate(type=kind, value=action, x=at, y=y)

        before = state()
        event('MOUSEMOVE', 'NOTHING', x)
        yield from settle(2)
        event('LEFTMOUSE', 'PRESS', x)
        yield from settle(2)
        for step in (dx // 2, dx):
            event('MOUSEMOVE', 'NOTHING', x + step)
            yield from settle(2)
        if cancel or bounce:
            assert state() != before, (x, dx, state())
            if cancel:
                if cancel == 'WINDOW_DEACTIVATE':
                    event(cancel, 'NOTHING', x + dx)
                else:
                    event(cancel, 'PRESS', x + dx)
                    event(cancel, 'RELEASE', x + dx)
            else:
                dx = 0
                event('MOUSEMOVE', 'NOTHING', x)
            yield from settle(2)
        event('LEFTMOUSE', 'RELEASE', x + dx)
        yield from settle()
        if cancel or bounce:
            assert state() == before, (cancel, x, dx, before, state())
        assert all(op.bl_idname != 'ACTION_OT_axismeld_preview_range' for op in win.modal_operators)
        print('drag', x, dx, cancel, before, state(), flush=True)

    yield from settle()
    native_name = win.workspace.name
    path = next(Path(d) / 'AxisMeld_Maya_2026.py' for d in bpy.utils.preset_paths('keyconfig')
                if (Path(d) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(path))
    yield from settle()
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from settle(12)
    assert bpy.ops.workspace.axismeld_layout_lock() == {'FINISHED'}
    assert win.workspace.get('axismeld_layout_locked') == 1
    scene = ctx.scene
    scene.frame_start, scene.frame_end = 10, 250
    scene.frame_set(61)
    scene.use_preview_range = True
    scene.frame_preview_start, scene.frame_preview_end = 27, 143
    scene.use_preview_range = False
    before = state()
    yield from settle()
    left, middle, right = grips('off')
    step = max(1, (right - left) // 10)
    assert bpy.ops.ed.undo_push(message='Before range drag') == {'FINISHED'}
    yield from drag(left, 0)
    assert state() == before
    yield from drag(left, step, cancel='ESC')
    yield from drag(left, step, bounce=True)
    yield from drag(left, step)
    assert state()[0] and 10 < state()[1] < 250 and state()[2] == 250
    first = state()
    yield from drag(right, -step)
    assert state()[1] == first[1] and first[1] < state()[2] < 250
    assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from settle(6)
    assert state() == first, (state(), first)
    assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from settle(6)
    assert state() == before, (state(), before)
    print('PASS one undo per changed range, hidden preview values restored', flush=True)

    ctx.scene.use_preview_range = True
    ctx.scene.show_subframe = True
    yield from settle()
    left, middle, right = grips('subframe')
    # Unlocked headers can tear off. Slider grips and the center must still own the drag.
    assert bpy.ops.workspace.axismeld_layout_lock() == {'FINISHED'}
    assert not win.workspace.get('axismeld_layout_locked')
    yield from settle()
    for x, delta in ((left, step), (middle, step), (right, -step)):
        yield from drag(x, delta, cancel='ESC')
    assert len(ctx.window_manager.windows) == 1
    assert bpy.ops.workspace.axismeld_layout_lock() == {'FINISHED'}
    assert win.workspace.get('axismeld_layout_locked') == 1
    print('PASS timeline range grips with unlocked editor docking', flush=True)
    yield from drag(middle, step, cancel='RIGHTMOUSE')
    yield from drag(middle, step, cancel='WINDOW_DEACTIVATE')
    yield from drag(middle, step)
    a, b = state()[1:]
    assert a > 27 and b - a == 143 - 27, state()
    _, at, _ = grips('translated')
    yield from drag(at, win.width - at - 5)
    assert state() == (True, 134, 250), state()
    _, at, _ = grips('right-limit')
    yield from drag(at, 5 - at)
    assert state() == (True, 10, 126), state()
    left, _, _ = grips('left-limit')
    yield from drag(left, win.width - left - 5)
    assert state() == (True, 126, 126), state()
    _, at, _ = grips('single')
    yield from drag(at, step)
    assert state()[1] == state()[2] > 126
    assert (ctx.scene.frame_start, ctx.scene.frame_end, ctx.scene.frame_current) == (10, 250, 61)
    print('PASS grips, whole range, both limits, single frame, locked layout and cancellation', flush=True)

    saved = state()
    blend = ROOT / 'maya-range.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend)) == {'FINISHED'}
    win.workspace = bpy.data.workspaces[native_name]
    yield from settle(8)
    grips('native', expect=False)
    assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=True, use_scripts=False) == {'FINISHED'}
    yield from settle(12)
    win = bpy.context.window
    assert state() == saved
    assert win.workspace.get('axismeld_layout_locked') == 1
    _, _, right = grips('reopened')
    yield from drag(right, step)
    assert state()[2] > state()[1] == saved[1]
    # Force a horizontally scrolled header at a larger scale. Its buttons must move
    # together with the actual hit targets. Redraw alone must never modify RNA.
    ctx.scene.frame_preview_start, ctx.scene.frame_preview_end = -20, 280
    ctx.preferences.view.ui_scale = max(1.0, min(2.5, win.width / 870))
    yield from settle(12)
    assert state() == (True, -20, 280)
    left, _, right = grips('out-of-scene')
    yield from drag(left, -3)
    yield from drag(right, 3)
    assert state() == (True, -20, 280)
    yield from drag(left, 3)
    assert -20 < state()[1] <= 250 and state()[2] == 280
    ctx.scene.frame_preview_start, ctx.scene.frame_preview_end = 45, 165
    yield from settle()
    left, middle, right = grips('scaled')
    y = header().y + header().height // 2
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=middle, y=y)
    yield from settle(2)
    win.event_simulate(type='WHEELDOWNMOUSE', value='PRESS', x=middle, y=y)
    yield from settle(8)
    new_left, new_middle, new_right = grips('scrolled')
    assert new_left < left and new_right < right and state() == (True, 45, 165)
    yield from drag(new_middle, 3)
    assert state()[1] > 45 and state()[2] - state()[1] == 120
    print('PASS scaled and scrolled header hit testing', ctx.preferences.system.ui_scale, flush=True)
    for scale in (1.5, 2.0, 1.0):
        ctx.preferences.view.ui_scale = scale
        yield from settle(9)
        timeline = next(a for a in win.screen.areas if a.type == 'DOPESHEET_EDITOR')
        ruler = next(r for r in timeline.regions if r.type == 'WINDOW')
        print('DPI_RULER', scale, timeline.height, ruler.height, flush=True)
        assert ruler.height >= 14 * scale, (scale, timeline.height, ruler.height)
    print('AXISMELD_RANGE_PASS', win.width, win.height, flush=True)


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


bpy.app.timers.register(tick, first_interval=.7, persistent=True)
