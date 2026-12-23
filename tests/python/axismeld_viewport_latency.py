# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Factory startup, disposable window, --enable-event-simulate. CPU draw milestones only."""
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
import traceback

import bpy
import gpu


OUTPUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS'])
ROUNDS = int(os.environ.get('AM_LATENCY_ROUNDS', '6'))
assert 2 <= ROUNDS <= 30
SPACE_HOLD = .025
PROFILE = os.environ.get('AM_LATENCY_PROFILE') == '1'
TOOLS = {'W': 'builtin.move', 'E': 'builtin.rotate', 'R': 'builtin.scale', 'Q': 'builtin.select_box'}
samples = []
pending = None
handle = None
profiles = {}


def geometry(ctx):
    return (ctx.mode, ctx.scene.frame_current, ctx.active_object.session_uid,
            tuple(sorted(o.session_uid for o in ctx.selected_objects)),
            tuple((o.session_uid, tuple(map(tuple, o.matrix_world)), o.data.session_uid if o.data else 0,
                   tuple(tuple(v.co) for v in o.data.vertices) if o.type == 'MESH' else (),
                   tuple(tuple(e.vertices) for e in o.data.edges) if o.type == 'MESH' else (),
                   tuple(tuple(f.vertices) for f in o.data.polygons) if o.type == 'MESH' else ())
                  for o in ctx.scene.objects))


def tool(win):
    return win.workspace.tools.from_space_view3d_mode('OBJECT').idname


def panes(area):
    return [r for r in area.regions if r.type == 'WINDOW' and r.width > 1 and r.height > 1]


def post_pixel():
    p = pending
    if p is None:
        return
    ctx = bpy.context
    if not ctx.area or ctx.area.as_pointer() != p['area'] or ctx.window.as_pointer() != p['window']:
        return
    if ctx.region.type != 'WINDOW' or (p['expected'] and tool(ctx.window) != p['expected']):
        return
    regions = panes(ctx.area)
    if len(regions) == p['count']:
        ids = frozenset(r.as_pointer() for r in regions)
        if ids != p['ids']:
            p['ids'] = ids
            p['times'].clear()
        p['times'].setdefault(ctx.region.as_pointer(), perf_counter())


def summarize():
    summary = {}
    for name in dict.fromkeys(row['case'] for row in samples):
        group = [r for r in samples if r['case'] == name]
        summary[name] = {}
        for key in ('press_to_release_ms', 'all_draw_ms', 'next_tick_ms', 'press_to_draw_ms', 'press_to_tick_ms'):
            values = [r[key] for r in group]
            summary[name][key] = dict(first=values[0], repeat_median=round(median(values[1:]), 3),
                                      repeat_max=max(values[1:]), maximum=max(values))
    return summary


def suite():
    global pending, handle
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    # As in viewport_input, prepare the factory selection before entering Maya layout.
    # No Add Cube operation or redo panel may be pending on the first space press.
    ensure_factory_objects()
    ctx = bpy.context
    win = ctx.window
    ctx.preferences.view.show_tooltips = False
    ctx.preferences.view.language = 'en_US'
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    for _ in range(12):
        yield .025
    modern = 'axismeld_maya_layout' in dir(bpy.ops.workspace)
    layout = bpy.ops.workspace.axismeld_maya_layout if modern else getattr(bpy.ops, 'axismeld').maya_layout
    assert layout() == {'FINISHED'}
    for _ in range(26):
        yield .025
    config = ctx.window_manager.keyconfigs.active
    assert config.name == 'AxisMeld_Maya_2026'
    assert config.preferences.hotbox_tap_quad and abs(config.preferences.hotbox_tap_seconds-.4) < 1e-6
    assert any(k.active and k.type == 'SPACE' and k.value == 'PRESS' and
               getattr(k.properties, 'command', '') == 'hotbox.open'
               for k in config.keymaps['AxisMeld Hotbox'].keymap_items)
    assert win.workspace.get('axismeld_maya_layout')
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region)
    assert len(panes(area)) == 1
    assert tool(win) == 'builtin.select_box', tool(win)
    with ctx.temp_override(window=win, area=area, region=panes(area)[0]):
        assert bpy.ops.view3d.axismeld_hotbox.poll() and bpy.ops.view3d.axismeld_view.poll()
        initial = geometry(ctx)
        assert ctx.mode == 'OBJECT' and ctx.active_object.type == 'MESH'
    handle = bpy.types.SpaceView3D.draw_handler_add(post_pixel, (), 'WINDOW', 'POST_PIXEL')
    if PROFILE:
        import cProfile
        for key in ('enter', 'exit', *TOOLS):
            profiles[key] = cProfile.Profile()

    def run(case, iteration):
        global pending
        space = case not in TOOLS
        key = 'SPACE' if space else case
        regions = panes(area)
        assert len(regions) == (4 if case == 'exit' else 1)
        if not space:
            assert tool(win) != TOOLS[case]
        # Use the upper-right perspective pane, away from dividers and gizmos.
        origin = max(regions, key=lambda r: (r.y, r.x))
        x, y = origin.x + origin.width // 2, origin.y + origin.height // 2
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        for _ in range(4):
            yield .009
        p = dict(area=area.as_pointer(), window=win.as_pointer(), expected=TOOLS.get(case),
                 count=4 if case == 'enter' else 1, ids=frozenset(), times={})
        assert not win.modal_operators, list(win.modal_operators)
        if PROFILE:
            profiles[case].enable()
        press = perf_counter()
        win.event_simulate(type=key, value='PRESS', x=x, y=y)
        if space:
            yield SPACE_HOLD
            during = [op.bl_idname for op in win.modal_operators]
        pending = p
        release = perf_counter()
        win.event_simulate(type=key, value='RELEASE', x=x, y=y)
        start = release if space else press
        if space:
            p.update(hold_ms=round((release-press)*1000, 3), during=during,
                     threshold_ms=round(config.preferences.hotbox_tap_seconds*1000))
            assert during == ['VIEW3D_OT_axismeld_hotbox'], (case, iteration, p, win.screen.is_animation_playing)
            assert release-press < config.preferences.hotbox_tap_seconds, (case, iteration, p)
        while True:
            yield .008
            now = perf_counter()
            if len(p['times']) == p['count']:
                break
            if now - start > 5:
                raise AssertionError((case, iteration, p, tool(win), len(panes(area)),
                                      [op.bl_idname for op in win.modal_operators]))
        pending = None
        if PROFILE:
            profiles[case].disable()
        current = panes(area)
        assert {r.as_pointer() for r in current} == set(p['times']) == p['ids']
        assert len(area.spaces.active.region_quadviews) == (4 if case == 'enter' else 0)
        assert not win.modal_operators and not win.screen.is_animation_playing
        if not space:
            assert tool(win) == TOOLS[case]
        with ctx.temp_override(window=win, area=area, region=current[0]):
            assert geometry(ctx) == initial
        times = sorted(round(1000 * (t - start), 3) for t in p['times'].values())
        row = dict(case=case, iteration=iteration, tool=tool(win), panes=len(current),
                   requested_hold_ms=SPACE_HOLD * 1000 if space else 0,
                   press_to_draw_ms=round(1000 * (max(p['times'].values()) - press), 3),
                   press_to_tick_ms=round(1000 * (now - press), 3),
                   press_to_release_ms=round(1000 * (release - press), 3),
                   pane_draw_ms=times, all_draw_ms=times[-1], next_tick_ms=round(1000 * (now - start), 3))
        samples.append(row)
        print('LATENCY', row, flush=True)

    for n in range(ROUNDS):
        for case in ('enter', 'exit'):
            yield from run(case, n)
    for n in range(ROUNDS):
        for case in TOOLS:
            yield from run(case, n)
    if PROFILE:
        import pstats
        for case, profile in profiles.items():
            profile.dump_stats(str(OUTPUT / (case + '.prof')))
            with (OUTPUT / (case + '.txt')).open('w', encoding='utf8') as stream:
                pstats.Stats(profile, stream=stream).sort_stats('cumulative').print_stats(60)
    summary = summarize()
    data = dict(rounds=ROUNDS, requested_space_hold_ms=SPACE_HOLD * 1000, profiled=PROFILE, backend=gpu.platform.backend_type_get(),
                renderer=gpu.platform.renderer_get(), size=[win.width, win.height], scale=ctx.preferences.system.ui_scale,
                version=bpy.app.version_string, build=bpy.app.build_hash.decode(), samples=samples, summary=summary,
                note=('CPU POST_PIXEL from Space release or tool press enqueue. press_to_release_ms includes '
                      'timer scheduling and busy time. press_to_draw_ms covers the full interaction. '
                      'Next timer is an approximate upper bound, not GPU presentation.'))
    (OUTPUT / 'latency.json').write_text(json.dumps(data, indent=2), encoding='utf8')
    print('AXISMELD_VIEWPORT_LATENCY_PASS', {k: v['all_draw_ms'] for k, v in summary.items()}, flush=True)


# Suppress the first-launch popup before WM draws its first frame.
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
