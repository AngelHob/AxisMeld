# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Distinguish a missing, masked and fully visible translated Ctrl+D copy in two real viewports."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
WEST = (0, 1, 7, 8)
# For every footprint, 14 face interiors and both sides of five candidate boundaries.
SITES = [(i % 7 - 3.20, i // 7 - .63) for i in range(14)]
SITES += [(x + dx, -.35) for x in (-3.5, -1.5, 3.5) for dx in (-.15, .15)]
SITES += [(-2.35, y + dy) for y in (-1, 1) for dy in (-.15, .15)]


def expected(shape):
    right = {'full': 3.5, 'west': -1.5, 'empty': -3.5}[shape]
    return [-3.5 < x < right and -1 < y < 1 for x, y in SITES]


def judge(values, shape):
    return [i for i, (v, inside) in enumerate(zip(values, expected(shape), strict=True))
            if not (v > .12 if inside else v < .06)]


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=('moved', 'save'), default='moved')
    parser.add_argument('--baseline', action='store_true', help='Require only the isolated copy to be absent')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows with assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private, isolated_environment
    from axismeld_duplicate_scope import digest

    root = args.output.resolve()
    exe = args.blender.resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    project = root / 'save/masked.blend'
    result = dict(case=args.case, baseline=args.baseline, passed=False, candidate_passed=False,
                  baseline_reproduced=False, binary=digest(exe), script=digest(SCRIPT), runs={})
    try:
        for step in (('save', 'reopen') if args.case == 'save' else ('moved',)):
            folder = root / step
            folder.mkdir()
            env = isolated_environment(folder)
            env.update(AXISMELD_TEST_ISOLATE_COMPONENTS='1', AXISMELD_COPY_BASELINE=str(int(args.baseline)))
            cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
                   '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
                   '--python', str(SCRIPT), '--', str(fixtures), step, 'filtered']
            log = folder / 'events.log'
            status = result['runs'][step] = run_private(cmd, env, log, timeout=180)
            text = log.read_bytes()
            sys.stdout.buffer.write(text[-1600:])
            if step == 'save' and project.exists():
                result['project'] = digest(project)
            if step == 'reopen':
                assert digest(project) == result['project']
            assert not status['returncode'] and not status['foreground'] and status['samples']
            assert b'Traceback' not in text and b'BLI_assert failed' not in text and text.rstrip().endswith(b'Blender quit')
            assert ('MASKED_COPY_OK ' + step).encode() in text
            records = [json.loads(line) for line in (folder / 'states.jsonl').read_text('utf8').splitlines()]
            names = ['reopened'] if step == 'reopen' else ['ordinary', 'isolated', 'separated']
            if step == 'moved':
                names.append('exited')
            assert [r['stage'] for r in records] == names
            assert all((folder / (stage + '.png')).stat().st_size for stage in names)
            status['failures'] = {r['stage']: r['failures'] for r in records if r['failures']}
        ok = all(not run['failures'] for run in result['runs'].values())
        result.update(passed=ok, candidate_passed=ok and not args.baseline,
                      baseline_reproduced=ok and args.baseline)
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def context(win, area):
    return C.temp_override(window=win, area=area, region=panel.region(area))


def source_state():
    state = panel.state()
    for key in ('objects', 'dirty'):
        del state['stable'][key]
    state['matrix'] = list(map(tuple, C.edit_object.matrix_world))
    return state


def capture(win, areas, stage, calls=()):
    for area in areas:
        area.tag_redraw()
    yield from panel.settle(24)
    path = ROOT / (stage + '.png')
    with context(win, areas[0]):
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        source = source_state()
        copies = [base.copy_state(o) for o in C.scene.objects if o != C.edit_object]
    samples, views = [], []
    for area in areas:
        with context(win, area):
            v = C.space_data
            assert v.shading.type == 'SOLID' and not v.shading.show_xray
            views.append(dict(local=bool(v.local_view), mask=tuple(v.axismeld_isolate_faces() or ()),
                              session=v.axismeld_isolate_session,
                              visible=sorted(o.name for o in C.scene.objects if o.visible_get(viewport=v))))
            for dy in (0, 3):
                coords = [(.45, 1.5)] + [(x, y + dy) for x, y in SITES]
                samples.append([base.point(area, xy) for xy in coords])
    pixels = base.contrast(path, samples)
    isolated = stage in ('isolated', 'separated')
    moved = stage in ('separated', 'exited', 'reopened')
    targets = ['west' if isolated else 'full', 'empty', 'full', 'full' if moved else 'empty']
    if stage == 'separated' and not BASELINE:
        targets[1] = 'west'
    if stage == 'exited':
        targets[1] = 'full'
    failures = {}
    for index, name in enumerate(('left-source', 'left-copy', 'right-source', 'right-copy')):
        bad = judge(pixels[index], targets[index])
        if bad:
            failures[name] = bad
    if (views[0]['local'] != (isolated or stage == 'reopened') or
            views[0]['mask'] != (WEST if isolated else ()) or views[1]['local'] or views[1]['mask']):
        failures['scope'] = views
    if stage == 'reopened' and views[0]['visible'] != ['Panel']:
        failures['saved-local-members'] = views[0]['visible']
    base.record(stage, views=views, source=source, copies=copies, sites=samples, targets=targets,
                pixels=pixels, failures=failures, calls=calls)
    print('MASKED_COPY', stage, targets, failures, flush=True)
    return source, copies


def check_copy(source, copy):
    stable = source['stable']
    assert copy['independent'] and not copy['selected'] and copy['mode'] == 'OBJECT'
    assert copy['vertices'] == stable['vertices'] and copy['faces'] == stable['faces']
    assert copy['edges'] == [sorted(e) for e in stable['edges']] and copy['attrs'] == stable['attrs']
    assert copy['matrix'] == [(1., 0., 0., 0.), (0., 1., 0., 3.), (0., 0., 1., 0.), (0., 0., 0., 1.)]


def suite():
    yield from panel.settle(14)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    C.preferences.edit.use_global_undo = True
    yield from panel.settle()
    assert C.window_manager.keyconfigs.active.name == preset
    project = ROOT.parent / 'save/masked.blend'
    if STEP == 'reopen':
        assert bpy.ops.wm.open_mainfile(filepath=str(project), load_ui=True, use_scripts=False) == {'FINISHED'}
        yield from panel.settle(20)
        win, = C.window_manager.windows
        source, (copy,) = yield from capture(win, panel.views(win), 'reopened')
        check_copy(source, copy)
        saved = json.loads((project.parent / 'states.jsonl').read_text('utf8').splitlines()[-1])
        assert saved['stage'] == 'separated' and saved['copies'] == json.loads(json.dumps([copy]))
        for key in ('vertices', 'edges', 'faces', 'attrs', 'hidden'):
            assert saved['source']['stable'][key] == json.loads(json.dumps(source['stable'][key]))
        assert saved['source']['matrix'] == list(map(list, source['matrix']))
        return

    win, = C.window_manager.windows
    win.workspace['axismeld_maya_layout'] = 1
    yield from panel.split(win)
    left, right = areas = panel.views(win)
    with context(win, left):
        grid.setup()
        C.tool_settings.mesh_select_mode = (False, False, True)
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    for area in areas:
        with context(win, area):
            panel.configure(area)
            C.space_data.region_3d.view_location = (0, 1.5, 0)
    yield from panel.settle(14)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.5, 0))[0] - panel.project(area, (-3.5, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.79 * r.width, 1.03 * r.height)
        area.tag_redraw()
    yield from panel.settle(12)
    for area in areas:
        assert panel.project(area, (1, 0))[0] - panel.project(area, (0, 0))[0] >= 48
    yield from capture(win, areas, 'ordinary')
    with context(win, left):
        assert C.space_data.axismeld_restore_faces(WEST)
    yield from panel.settle(14)
    xy = base.point(left, (-2., -.5))
    for button, value, wait in (('MOUSEMOVE', 'NOTHING', 5), ('LEFTMOUSE', 'PRESS', 2), ('LEFTMOUSE', 'RELEASE', 10)):
        win.event_simulate(type=button, value=value, x=xy[0], y=xy[1])
        yield from panel.settle(wait)
    x, y = base.point(left, (0, 1.5))
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    before, initial = yield from capture(win, areas, 'isolated')
    assert not initial and before['selection']['FACE'] == [1]
    original = modeling_adapter.run
    calls = []

    def trace(ctx, command, **kwargs):
        item = dict(command=command, left=ctx.area == left)
        calls.append(item)
        result = original(ctx, command, **kwargs)
        item['result'] = sorted(result)
        return result

    modeling_adapter.run = trace
    try:
        for key, value in (('LEFT_CTRL', 'PRESS'), ('D', 'PRESS'), ('D', 'RELEASE'), ('LEFT_CTRL', 'RELEASE')):
            win.event_simulate(type=key, value=value, ctrl=not (key == 'LEFT_CTRL' and value == 'RELEASE'), x=x, y=y)
        yield from panel.settle(16)
    finally:
        modeling_adapter.run = original
    assert calls == [dict(command='edit.duplicate', left=True, result=['FINISHED'])], calls
    with context(win, left):
        assert source_state() == before
        duplicate, = (o for o in C.scene.objects if o != C.edit_object)
        transform = duplicate.matrix_world.copy()
        assert transform == C.edit_object.matrix_world
        transform.translation.y += 3
        duplicate.matrix_world = transform
        C.view_layer.update()
    source, (copy,) = yield from capture(win, areas, 'separated', calls)
    assert source == before
    check_copy(source, copy)
    if STEP == 'save':
        with context(win, left):
            assert not project.exists()
            assert bpy.ops.wm.save_as_mainfile(filepath=str(project), relative_remap=False) == {'FINISHED'}
        return
    with context(win, left):
        assert bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False, allow_empty=True) == {'FINISHED'}
    source, copies = yield from capture(win, areas, 'exited')
    assert source == before and copies == [copy]


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('MASKED_COPY_OK', STEP, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import numpy as np
    from axismeld import modeling_adapter

    directory, STEP, flag = sys.argv[-3:]
    assert flag == 'filtered' and STEP in ('moved', 'save', 'reopen')
    sys.path.insert(0, directory)
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_loop_events as grid
    import axismeld_duplicate_scope as base

    assert all(Path(m.__file__).resolve().parent == Path(directory) for m in (panel, grid, base))
    ROOT, C = panel.ROOT, bpy.context
    assert ROOT.name == STEP and not C.preferences.filepaths.use_scripts_auto_execute
    BASELINE = os.environ['AXISMELD_COPY_BASELINE'] == '1'
    grid.C, grid.bpy = C, bpy
    base.C, base.panel, base.bpy, base.np = C, panel, bpy, np
    base.ROOT, base.MODE = ROOT, STEP
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0, persistent=True)
