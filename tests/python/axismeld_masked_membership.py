# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Distinguish a stale copy authorization from a native Local View membership change."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
WEST = (0, 1, 7, 8)
STAGES = ('initial', 'hidden', 'unhidden', 'added', 'removed', 'later')
SITES = [(x, y) for y in (-.5, .5, 2.5, 3.5) for x in range(-3, 4)]


def stages(case):
    return STAGES if case == 'separate' else tuple(stage for stage in STAGES if stage != 'added')


def shape(values):
    bits = [1 if v > .12 else 0 if v < .06 else -1 for v in values]
    for label, count in [('empty', 0), ('west', 2), ('full', 7)]:
        if bits == ([1] * count + [0] * (7-count)) * 2:
            return label
    return 'unexpected'


def matches(row, baseline):
    stage = row['stage']
    target = {'initial': 'west', 'hidden': 'empty', 'unhidden': 'west',
              'added': 'full',
              'removed': 'west' if baseline else 'empty', 'later': 'west' if baseline else 'empty'}
    return (row['shapes'] == ['west', target[stage], 'full', 'empty' if stage == 'hidden' else 'full']
            and 'unexpected' not in row['shapes']
            and row['localBit'] == row['nativeVisible'] == (stage == 'added')
            and row['hidden'] == (stage == 'hidden'))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    parser.add_argument('--case', choices=('separate', 'direct', 'same-tick'), default='separate')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    modules = [helper, fixtures / 'axismeld_isolate_loop_events.py', fixtures / 'axismeld_duplicate_scope.py']
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    result = dict(case=args.case, baseline=args.baseline, reproduced=False, binary=digest(exe), script=digest(SCRIPT),
                  helpers={p.name: digest(p) for p in modules}, passed=False)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), str(int(args.baseline)), args.case, 'filtered']
    try:
        env = isolated_environment(root)
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        result.update(run_private(cmd, env, log, timeout=180))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2600:])
        trace = root / 'diagnostics.jsonl'
        records = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['observed'] = {r['stage']: r['shapes'] for r in records if 'shapes' in r}
        rows = [r for r in records if 'shapes' in r]
        ok = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and b'MASKED_MEMBERSHIP_DONE' in data and b'Traceback' not in data
              and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit')
              and [r['stage'] for r in rows] == list(stages(args.case))
              and all(matches(r, args.baseline) for r in rows)
              and all((root / (f + '.png')).stat().st_size for f in stages(args.case))
              and result['helpers'] == {p.name: digest(p) for p in modules}
              and result['script'] == digest(SCRIPT) and result['binary'] == digest(exe))
        result['reproduced' if args.baseline else 'passed'] = ok
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not ok:
        raise SystemExit(1)


def note(stage, **values):
    with (ROOT / 'diagnostics.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **values)), file=stream)
    print('MEMBERSHIP', stage, values, flush=True)


def context(win, area):
    return C.temp_override(window=win, area=area, region=panel.region(area))


def source_state():
    state = panel.state()
    for key in ('objects', 'dirty'):
        del state['stable'][key]
    state['matrix'] = list(map(tuple, C.edit_object.matrix_world))
    return state


def suite():
    yield from panel.settle(14)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    C.preferences.edit.use_global_undo = True
    yield from panel.settle()
    assert C.window_manager.keyconfigs.active.name == preset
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
            C.space_data.region_3d.view_location = (0., 1.5, 0)
            C.space_data.shading.show_backface_culling = False
    yield from panel.settle(14)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.5, 0))[0] - panel.project(area, (-3.5, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.73 * r.width, 1.04 * r.height)
        area.tag_redraw()
    yield from panel.settle(12)
    for area in areas:
        assert panel.project(area, (1, 0))[0] - panel.project(area, (0, 0))[0] >= 48
    with context(win, left):
        assert C.space_data.axismeld_restore_faces(WEST)
    yield from panel.settle(14)
    xy = scope.point(left, (-2., -.5))
    for button, value, wait in (('MOUSEMOVE', 'NOTHING', 5), ('LEFTMOUSE', 'PRESS', 2), ('LEFTMOUSE', 'RELEASE', 10)):
        win.event_simulate(type=button, value=value, x=xy[0], y=xy[1])
        yield from panel.settle(wait)
    x, y = scope.point(left, (0, 1.5))
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from panel.settle(10)
    with context(win, left):
        source = source_state()
        session = C.space_data.axismeld_isolate_session
        assert session and source['selection']['FACE'] == [1] and len(C.scene.objects) == 1
    for key, value in (('LEFT_CTRL', 'PRESS'), ('D', 'PRESS'), ('D', 'RELEASE'), ('LEFT_CTRL', 'RELEASE')):
        win.event_simulate(type=key, value=value, ctrl=(key, value) != ('LEFT_CTRL', 'RELEASE'), x=x, y=y)
    yield from panel.settle(16)
    with context(win, left):
        assert source_state() == source
        copy, = (o for o in C.scene.objects if o != C.edit_object)
        assert copy.data != C.edit_object.data and copy.matrix_world == C.edit_object.matrix_world
        assert copy.mode == 'OBJECT' and not copy.select_get() and not win.modal_operators
        matrix = copy.matrix_world.copy()
        matrix.translation.y += 3.
        copy.matrix_world = matrix
        C.view_layer.update()
        copy_state = scope.copy_state(copy)
        assert copy_state['independent'] and copy_state['faces'] == source['stable']['faces']
    probes = [[scope.point(a, p) for p in [(0, 1.5), *SITES]] for a in areas]
    rows = []
    for stage in stages(CASE):
        with context(win, left):
            if stage in ('hidden', 'unhidden'):
                copy.hide_set(stage == 'hidden')
            if stage == 'removed' and CASE == 'same-tick':
                # The setter updates Base immediately. Object.local_view_get reads cached
                # object bits, so querying it before evaluation cannot prove the add.
                assert not copy.visible_get(viewport=C.space_data)
                copy.local_view_set(C.space_data, True)
                assert copy.visible_get(viewport=C.space_data)
            if stage in ('added', 'removed'):
                copy.local_view_set(C.space_data, stage == 'added')
                if CASE == 'same-tick':
                    assert not copy.visible_get(viewport=C.space_data)
            C.view_layer.update()
        for _ in range(4):
            for a in areas:
                a.tag_redraw()
            yield from panel.settle(5)
        with context(win, left):
            view = C.space_data
            evaluated = copy.evaluated_get(C.view_layer.depsgraph)
            row = dict(stage=stage, uid=copy.session_uid, evaluated=evaluated.as_pointer(),
                       localBit=evaluated.local_view_get(view), nativeVisible=copy.visible_get(viewport=view),
                       hidden=copy.hide_get(), session=view.axismeld_isolate_session,
                       faces=list(view.axismeld_isolate_faces() or ()))
            note('capture', values=row)
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (stage + '.png'))) == {'FINISHED'}
            assert source_state() == source and scope.copy_state(copy) == copy_state
            assert session == row['session'] and row['faces'] == list(WEST)
            assert not right.spaces.active.local_view
        rows.append(row)
    for row in rows:
        left_values, right_values = scope.contrast(ROOT / (row['stage'] + '.png'), probes)
        row['pixels'] = [left_values[:14], left_values[14:], right_values[:14], right_values[14:]]
        row['shapes'] = list(map(shape, row['pixels']))
        note(**row)
    assert all(matches(r, BASELINE) for r in rows), [(r['stage'], r['shapes']) for r in rows]


def tick():
    try:
        delay = next(steps)
        return delay if delay is not None else .035
    except StopIteration:
        print('MASKED_MEMBERSHIP_DONE', BASELINE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        note('exception', error=traceback.format_exc())
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bpy
    import numpy as np

    helper, flag, CASE, mode = sys.argv[-4:]
    BASELINE = bool(int(flag))
    sys.path.insert(0, str(Path(helper).parent))
    import axismeld_panel_isolate_window as panel
    import axismeld_duplicate_scope as scope
    import axismeld_isolate_loop_events as grid

    assert mode == 'filtered' and CASE in {'separate', 'direct', 'same-tick'}
    assert all(Path(m.__file__).resolve().parent == Path(helper).parent for m in (panel, scope, grid))
    assert not bpy.app.timers.is_registered(panel.tick)
    ROOT, C = panel.ROOT, bpy.context
    grid.C, grid.bpy, scope.panel = C, bpy, panel
    scope.C, scope.bpy, scope.np = C, bpy, np
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
