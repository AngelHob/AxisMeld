# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Actual multi-window undo and same-tick X-Ray duplication in isolated Maya views."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
WEST = (0, 1, 7, 8)
EAST = (1, 2, 3, 8, 9, 10)


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=('windows', 'xray'), required=True)
    parser.add_argument('--baseline', action='store_true', help='Require the specific failure signature')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    exe = args.blender.resolve(strict=True)
    output = args.output.resolve()
    assert not output.is_relative_to(exe.parent)
    output.mkdir(parents=True, exist_ok=False)
    modes = ['windows'] if args.case == 'windows' else ['now', 'redraw']
    report = dict(case=args.case, baseline=args.baseline, passed=False, candidate_passed=False,
                  baseline_reproduced=False, runs=[], binary=digest(exe), script=digest(SCRIPT),
                  fixtures={name: digest(fixtures / ('axismeld_'+name+'.py')) for name in
                            ('panel_isolate_window', 'isolate_loop_events', 'duplicate_scope')})
    try:
        for mode in modes:
            root = output / mode
            root.mkdir()
            env = isolated_environment(root)
            env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
            env['AXISMELD_TEST_OLD_XRAY'] = str(int(args.baseline and args.case == 'xray'))
            cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
                   '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
                   '--python', str(SCRIPT), '--', str(helper), mode, 'filtered']
            status = dict(mode=mode, completed=False)
            report['runs'].append(status)
            log = root / 'events.log'
            try:
                status.update(run_private(cmd, env, log, timeout=180))
                data = log.read_bytes()
                sys.stdout.buffer.write(data[-2400:])
                records = [json.loads(line) for line in (root / 'states.jsonl').read_text('utf8').splitlines()]
                stages = ['before', 'after', 'undo', 'redo'] if mode == 'windows' else ['before', 'after']
                status['summary'] = records[-1]
                status['completed'] = (status['foreground'] == status['returncode'] == 0 and status['samples'] > 0
                    and [r['stage'] for r in records] == stages + ['summary']
                    and all(r['mode'] == mode for r in records)
                    and all((root / f'{stage}-{side}.png').stat().st_size > 0
                            for stage in stages for side in ('AB' if mode == 'windows' else 'A'))
                    and ('DUPLICATE_EXTRA_OK '+mode).encode() in data and b'Traceback' not in data
                    and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
            finally:
                (root/'result.json').write_text(json.dumps(status, indent=2), encoding='utf8')
            if not status['completed']:
                raise SystemExit(1)
        rows = [r['summary'] for r in report['runs']]
        if args.case == 'windows':
            match = rows[0]['lost'] == (['undo-A', 'redo-A'] if args.baseline else [])
        else:
            match = ([r['included'] for r in rows] == ([False, True] if args.baseline else [False, False])
                     and all(not r['lost'] for r in rows))
        ok = match and not any(r['failures'] for r in rows)
        report.update(passed=ok, candidate_passed=ok and not args.baseline,
                      baseline_reproduced=ok and args.baseline)
    finally:
        (output/'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    if not report['passed']:
        raise SystemExit(1)


def record(stage, **kwargs):
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(dict(stage=stage, mode=MODE, **kwargs)), file=f)
    print(stage, kwargs.get('case'), kwargs.get('ok'), flush=True)


def suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    C.preferences.edit.use_global_undo = True
    yield from panel.settle()
    assert C.window_manager.keyconfigs.active.name == preset
    windows = [win]
    if MODE == 'windows':
        with C.temp_override(window=win):
            assert bpy.ops.wm.window_new_main('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from panel.settle(22)
        other, = (w for w in C.window_manager.windows if w != win)
        assert not other.parent and not win.parent and other.screen != win.screen
        assert other.scene == win.scene and other.view_layer == win.view_layer
        other.workspace['axismeld_maya_layout'] = 1
        windows.append(other)
    areas = []
    for w in windows:
        area, = panel.views(w)
        areas.append(area)

    def context(i=0):
        return C.temp_override(window=windows[i], area=areas[i], region=panel.region(areas[i]))

    with context():
        m91.setup()
        C.tool_settings.mesh_select_mode = (False, False, True)
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    for i, area in enumerate(areas):
        with context(i):
            panel.configure(area)
            C.space_data.overlay.show_text = True
    yield from panel.settle(14)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.5, 0))[0] - panel.project(area, (-3.5, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.79*r.width, 1.55*r.height)
        area.tag_redraw()
    yield from panel.settle(12)

    class TEST_OT_extra(bpy.types.Operator):
        bl_idname = 'axismeld.test_duplicate_extra'
        bl_label = 'Prepare distinct window masks'
        bl_options = {'UNDO', 'INTERNAL'}

        def execute(self, context):
            faces = WEST if context.window == win else EAST
            return {'FINISHED'} if context.space_data.axismeld_restore_faces(faces) else {'CANCELLED'}

    bpy.utils.register_class(TEST_OT_extra)
    try:
        for i in range(len(areas)):
            with context(i):
                assert bpy.ops.axismeld.test_duplicate_extra('EXEC_DEFAULT', True) == {'FINISHED'}
    finally:
        bpy.utils.unregister_class(TEST_OT_extra)
    yield from panel.settle(14)

    def event(i, key, value, **mods):
        windows[i].event_simulate(type=key, value=value, x=xy[0], y=xy[1], **mods)

    xy = base.point(areas[0], (-2., -.5))
    event(0, 'MOUSEMOVE', 'NOTHING')
    yield from panel.settle(5)
    event(0, 'LEFTMOUSE', 'PRESS')
    yield from panel.settle(2)
    event(0, 'LEFTMOUSE', 'RELEASE')
    yield from panel.settle(10)
    xy = base.point(areas[0], (0, -1.45))
    event(0, 'MOUSEMOVE', 'NOTHING')
    yield from panel.settle(8)

    failures, lost, routes, captures = [], [], [], {}

    def read(stage):
        views = []
        for i, area in enumerate(areas):
            tag = stage+'-'+'AB'[i]
            with context(i):
                C.view_layer.update()
                v, layer = C.space_data, C.view_layer
                assert C.window == windows[i] and layer == win.view_layer and C.scene == win.scene
                mask = tuple(v.axismeld_isolate_faces() or ())
                counts = tuple(v.axismeld_isolate_counts() or ())
                members = sorted(o.name for o in layer.objects if o.evaluated_get(layer.depsgraph).local_view_get(v))
                visible = sorted(o.name for o in layer.objects if o.visible_get(view_layer=layer, viewport=v))
                views.append(dict(window=C.window.as_pointer(), screen=C.screen.session_uid, mask=mask,
                                  counts=counts, members=members, visible=visible, local=bool(v.local_view),
                                  session=v.axismeld_isolate_session, xray=v.shading.show_xray))
                assert bpy.ops.screen.screenshot(filepath=str(ROOT/(tag+'.png'))) == {'FINISHED'}
                expected = (WEST, EAST)[i]
                if not v.local_view or 'Panel' not in members or members != visible:
                    failures.append(tag+'-membership')
                xray = stage != 'before' and MODE != 'windows'
                if not xray or not OLD_XRAY:
                    if members != ['Panel'] or v.shading.show_xray != xray:
                        failures.append(tag+'-visible')
                    if not mask and not counts:
                        lost.append(tag)
                    elif mask != expected or counts != (len(expected), 14, 0, 0, 0):
                        failures.append(tag+'-scope')
                    sites = [(0, -1.45)] + [(j%7-3.2, j//7-.63) for j in range(14)]
                    captures[tag] = ([base.point(area, p) for p in sites], mask)
                elif not v.shading.show_xray or mask or counts:
                    failures.append(tag+'-xray')
        with context():
            source = panel.state()
            source['stable'].pop('objects')
            source['stable'].pop('dirty')
            source['matrix'] = [tuple(row) for row in C.edit_object.matrix_world]
            source['tool'] = C.workspace.tools.from_space_view3d_mode(C.mode, create=False).idname
            copies = [base.copy_state(o) for o in C.scene.objects if o != C.edit_object]
        record(stage, source=source, copies=copies, views=views)
        return source, copies, views

    before, initial, _ = read('before')
    assert not initial and before['selection']['FACE'] == [1] and not failures and not lost
    draws = []
    if MODE == 'windows':
        original = modeling_adapter.run

        def traced(ctx, command, **kwargs):
            result = original(ctx, command, **kwargs)
            routes.append((command, ctx.window == win and ctx.area == areas[0], sorted(result)))
            return result

        modeling_adapter.run = traced
        try:
            event(0, 'LEFT_CTRL', 'PRESS', ctrl=True)
            event(0, 'D', 'PRESS', ctrl=True)
            event(0, 'D', 'RELEASE', ctrl=True)
            event(0, 'LEFT_CTRL', 'RELEASE')
            yield from panel.settle(16)
        finally:
            modeling_adapter.run = original
        if routes != [('edit.duplicate', True, ['FINISHED'])]:
            failures.append('route')
    else:
        def post():
            if C.window == win and C.area == areas[0] and C.space_data.shading.show_xray:
                draws.append(True)

        handler = bpy.types.SpaceView3D.draw_handler_add(post, (), 'WINDOW', 'POST_PIXEL')
        try:
            with context():
                C.space_data.shading.show_xray = True
                areas[0].tag_redraw()
            if MODE == 'redraw':
                yield from panel.settle(18)
            with context():
                count = len(draws)
                assert bool(count) == (MODE == 'redraw')
                status = bpy.ops.object.axismeld_duplicate_from_edit('EXEC_DEFAULT', True)
                routes.append(dict(draws_before=count, status=sorted(status)))
                assert status == {'FINISHED'}
            yield from panel.settle(16)
        finally:
            bpy.types.SpaceView3D.draw_handler_remove(handler, 'WINDOW')
        if not draws:
            failures.append('missing-xray-draw')
    after, copies, views = read('after')
    stable = before['stable']
    expected = dict(independent=True, mode='OBJECT', selected=False, matrix=before['matrix'],
                    vertices=stable['vertices'], edges=[sorted(e) for e in stable['edges']],
                    faces=stable['faces'], attrs=stable['attrs'])
    if len(copies) != 1 or not all(copies[0][k] == val for k, val in expected.items()):
        failures.append('copy')
    if after != before:
        failures.append('source')
    included = bool(copies and copies[0]['name'] in views[0]['members'])
    if MODE == 'windows':
        for stage, wanted in [('undo', []), ('redo', copies)]:
            xy = base.point(areas[1], (0, -1.45))
            event(1, 'MOUSEMOVE', 'NOTHING')
            yield from panel.settle(6)
            seen = []

            def callback(*_args):
                seen.append(C.window == windows[1])

            hooks = getattr(bpy.app.handlers, stage+'_pre')
            hooks.append(callback)
            try:
                shift = stage == 'redo'
                if shift:
                    event(1, 'LEFT_SHIFT', 'PRESS', shift=True)
                event(1, 'Z', 'PRESS', shift=shift)
                event(1, 'Z', 'RELEASE', shift=shift)
                if shift:
                    event(1, 'LEFT_SHIFT', 'RELEASE')
                yield from panel.settle(18)
            finally:
                hooks.remove(callback)
            routes.append((stage, seen))
            actual = read(stage)
            if seen != [True] or actual[:2] != (before, wanted):
                failures.append(stage+'-state')
    pixels = {}
    for tag, (samples, mask) in captures.items():
        values, = base.contrast(ROOT/(tag+'.png'), [samples])
        pixels[tag] = values
        for i, value in enumerate(values):
            if not (value > .12 if not mask or i in mask else value < .06):
                failures.append(f'{tag}-pixels-{i}')
    record('summary', failures=failures, lost=lost, routes=routes, included=included, pixels=pixels)


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('DUPLICATE_EXTRA_OK', MODE, flush=True)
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
    import numpy as np
    from axismeld import modeling_adapter
    import bpy

    helper, MODE, flag = sys.argv[-3:]
    OLD_XRAY = os.environ['AXISMELD_TEST_OLD_XRAY'] == '1'
    assert flag == 'filtered' and MODE in ('windows', 'now', 'redraw')
    directory = str(Path(helper).parent)
    sys.path.insert(0, directory)
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_loop_events as m91
    import axismeld_duplicate_scope as base

    assert all(Path(m.__file__).resolve().parent == Path(directory) for m in (panel, m91, base))
    assert not bpy.app.timers.is_registered(panel.tick)
    ROOT, C = panel.ROOT, bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    # M91 normally populates these globals only when launched as the main script.
    m91.C, m91.bpy = C, bpy
    base.C, base.panel, base.bpy, base.np = C, panel, bpy, np
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
