# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure per-pane HUD changes in one native quad view on a private desktop."""
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    import argparse
    from hashlib import file_digest

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    tests = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(tests))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    def sha(path):
        with path.open('rb') as stream:
            return file_digest(stream, 'sha256').hexdigest()

    exe, script = args.blender.resolve(strict=True), Path(__file__).resolve()
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    mode = 'baseline' if args.baseline else 'candidate'
    env.update(AXM_LENS_MODE=mode, AXM_LENS_FIXTURES=str(tests))
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-border', '--window-geometry', '20', '20', '1680', '980',
           '--python-exit-code', '1', '--python', str(script)]
    receipt = dict(binary=sha(exe), script=sha(script), mode=mode, passed=False, reproduced=False)
    log = root/'events.log'
    try:
        receipt.update(run_private(cmd, env, log, timeout=120))
        data = log.read_text('utf8', errors='replace')
        print(data[-1600:])
        assert receipt['returncode'] == receipt['foreground'] == 0 and receipt['samples'] > 0
        assert 'HUD_QUAD_OK '+mode in data.splitlines() and data.rstrip().endswith('Blender quit')
        assert 'Traceback' not in data and 'BLI_assert' not in data
        rows = [json.loads(s) for s in (root/'states.jsonl').read_bytes().splitlines()]
        assert [r['stage'] for r in rows] == ['lens35', 'lens85', 'value', 'shared', 'hidden', 'single']
        assert receipt['binary'] == sha(exe) and receipt['script'] == sha(script)
        receipt['reproduced' if args.baseline else 'passed'] = True
    finally:
        (root/'result.json').write_text(json.dumps(receipt, indent=2), encoding='utf8')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
import numpy as np
import runpy
from axismeld import menubar_runtime as bar

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
MODE = os.environ['AXM_LENS_MODE']
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.online_access and not bpy.data.filepath and not bpy.app.background


def suite():
    ctx = bpy.context
    win, = ctx.window_manager.windows
    prefs = ctx.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = prefs.view.show_tooltips = False
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    fixtures = Path(os.environ['AXM_LENS_FIXTURES'])
    dock = runpy.run_path(str(fixtures/'axismeld_docking_events.py'))
    bpy.app.timers.unregister(dock['tick'])
    images = runpy.run_path(str(fixtures/'axismeld_bar_controls_events.py'))
    bpy.app.timers.unregister(images['tick'])
    yield from dock['preset']('AxisMeld_Maya_2026')
    area = dock['area_of'](win, 'VIEW_3D')
    view = area.spaces.active
    view.show_region_toolbar = view.show_region_ui = False
    view.overlay.show_stats = view.overlay.show_performance = False
    view.overlay.show_overlays = view.overlay.show_text = True
    view.region_3d.view_perspective = 'PERSP'
    assert not view.axismeld_hud_readouts and not view.region_quadviews
    view.lens = 35
    lens, timecode = 'display.hud_focal_length', 'display.hud_scene_timecode'

    def panes():
        regions = sorted((r for r in area.regions if r.type == 'WINDOW'), key=lambda r: (r.x, r.y))
        assert len(regions) in (1, 4)
        labels = ('single',) if len(regions) == 1 else ('BL', 'TL', 'BR', 'TR')
        return dict(zip(labels, regions))

    def context():
        regions = panes()
        return ctx.temp_override(window=win, area=area, region=regions.get('TR', regions.get('single')))

    def toggle(key):
        with context():
            token = bar.source_token(ctx)
            before = bar.state(ctx, 'command', key, token)
            assert bar.available(ctx, 'command', key, token)[0], key
            assert bpy.ops.wm.axismeld_menubar_execute('EXEC_DEFAULT', True, kind='command',
                                                    key=key, token=token) == {'FINISHED'}
            assert bar.state(ctx, 'command', key, token) == ('checkbox', not before[1])

    def capture(name):
        area.tag_redraw()
        yield from dock['settle'](12)
        pixels = images['shot'](name, pixels=True)
        result = {}
        for label, region in panes().items():
            x, y = region.x, win.height - region.y - region.height
            assert region.width > 330 and region.height > 180
            result[label] = pixels[y:y+170, x:x+320].copy()
        return result

    def check(stage, first, second, expected):
        count = {k: int(np.count_nonzero(np.max(abs(first[k]-second[k]), axis=2) > 12)) for k in first}
        row = dict(stage=stage, pixels=count, flags=view.axismeld_hud_readouts, lens=view.lens,
                   panes={k: [r.x, r.y, r.width, r.height, r.data.view_perspective] for k, r in panes().items()})
        print('HUD_QUAD', row, flush=True)
        with (ROOT/'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(row), file=stream)
        assert all(n >= 35 if k in expected else n <= 5 for k, n in count.items()), (stage, count, expected)

    yield from dock['settle'](10)
    toggle(lens)
    with context():
        assert bpy.ops.screen.region_quadview() == {'FINISHED'}
    yield from dock['settle'](18)
    assert [r.data.view_perspective for r in panes().values()] == ['ORTHO']*3 + ['PERSP']
    assert view.axismeld_hud_readouts == 2
    baseline = MODE == 'baseline'
    deltas = []
    for value in (35, 85):
        view.lens = value
        yield from dock['settle'](12)
        toggle(lens)
        off = yield from capture(f'off-{value}')
        toggle(lens)
        on = yield from capture(f'on-{value}')
        check('lens'+str(value), off, on, {'TL' if baseline else 'TR'})
        deltas.append({k: on[k]-off[k] for k in on})
    check('value', *deltas, set() if baseline else {'TR'})
    toggle(timecode)
    both = yield from capture('both')
    check('shared', on, both, {'TL'})
    view.overlay.show_text = False
    hidden = yield from capture('hidden')
    toggle(lens)
    hidden_off = yield from capture('hidden-off')
    check('hidden', hidden, hidden_off, set())
    view.overlay.show_text = True
    toggle(timecode)
    toggle(lens)
    with context():
        assert bpy.ops.screen.region_quadview() == {'FINISHED'}
    single = yield from capture('single')
    assert list(panes()) == ['single'] and view.axismeld_hud_readouts == 2 and view.lens == 85
    toggle(lens)
    restored = yield from capture('restored')
    check('single', single, restored, {'single'})
    assert not view.axismeld_hud_readouts
    print('HUD_QUAD_OK', MODE, flush=True)


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


steps = suite()
bpy.app.timers.register(tick, first_interval=.8)
