# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure native self-snapping against two overlapping plates in two real viewport regions."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
MODES = dict(face='FACE', vertex='VERTEX', midpoint='EDGE_MIDPOINT')
RECTS = ((-2.2, -.85, .6, 0.), (-2.8, -.25, 1.15, .65), (.45, 1.95, .83, .32))
POINTS = [(x, y, z) for a, b, h, z in RECTS for x, y in ((a, -h), (b, -h), (b, h), (a, h))]
SOURCE = 8


def plan(case):
    if case in ('all', 'face'):
        for area, depth in (('left', 0.), ('right', .65), ('left', 0.)):
            yield 'face', area, (-1.72, .17, depth)
        yield 'face', 'left', (-.53, -.35, .32)
        yield 'face', 'right', (-.53, -.35, .65)
    for mode in ('vertex', 'midpoint'):
        if case in ('all', mode):
            for area, index, depth in (('left', 0, 0.), ('right', 1, .65), ('left', 1, .32)):
                a, b, h, _ = RECTS[index]
                yield mode, area, (b if mode == 'vertex' else (a + b) / 2, h, depth)


def compare(mode, expected, actual, scale):
    # Free motion and face projection include cursor rounding. Discrete snaps do not.
    tolerance = 2 / scale if expected[2] == .32 or mode == 'face' else .0001
    return [axis for axis, a, b in zip('xyz', expected, actual)
            if not abs(a - b) <= (.0001 if axis == 'z' else tolerance)]


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--helpers', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('all', *MODES), default='all')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (args.helpers / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), args.case, 'filtered']
    result = dict(binary=digest(exe), helper=digest(helper), script=digest(SCRIPT), case=args.case, passed=False)
    try:
        result.update(run_private(cmd, env, log, timeout=180))
        text = log.read_bytes()
        trace = root / 'states.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        trials = [row for row in rows if row['stage'] == 'preview']
        failures = {row['name']: row['errors'] for row in trials if row['errors']}
        passed = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
                  and b'SNAP_DONE' in text and b'Traceback' not in text and text.rstrip().endswith(b'Blender quit')
                  and b'Not freed memory blocks' not in text and not failures and len(trials) == len(list(plan(args.case)))
                  and all((root / (row['name'] + '.png')).is_file() for row in trials))
        result.update(passed=passed, failures=failures, trials=trials)
        sys.stdout.buffer.write(text[-2600:])
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
    raise SystemExit


def log(stage, **data):
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **data)), file=stream)
    print(stage, data, flush=True)


def prepare():
    panel.seed()
    mesh = C.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    assert len(bm.verts) == len(POINTS)
    for v, co in zip(bm.verts, POINTS):
        v.co = co
    bm.normal_update()
    list(bm.faces)[2].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=False)
    assert panel.state()['selection']['FACE'] == [0, 2]


def select_source():
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, False, False)
    mesh = C.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    point = list(bm.verts)[SOURCE]
    point.select_set(True)
    bm.select_history.clear()
    bm.select_history.add(point)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    tools = C.tool_settings
    tools.use_mesh_automerge = tools.use_proportional_edit = tools.use_snap_align_rotation = False
    tools.use_snap_self = tools.use_snap_edit = tools.use_snap_translate = tools.use_snap = True
    tools.use_snap_nonedit = False
    tools.snap_target = 'CENTER'
    assert not C.edit_object.matrix_world.is_negative
    assert all((C.edit_object.matrix_world @ v.co - v.co).length < 1e-6 for v in bm.verts)


def suite():
    yield from panel.settle(12)
    win = next(w for w in C.window_manager.windows if not w.parent)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(10)
    wm = C.window_manager
    assert wm.keyconfigs.active.name == preset
    yield from panel.split(win)
    areas = panel.views(win)
    views = dict(zip(('left', 'right'), areas))

    def context(side='left'):
        area = views[side]
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context():
        prepare()
    for side, area in views.items():
        with context(side):
            panel.configure(area)
    yield from panel.settle(14)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.4, 0))[0] - panel.project(area, (-3.4, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.84*r.width, 1.55*r.height)
        area.tag_redraw()
    yield from panel.settle(14)
    layout = panel.layout(areas)
    scale = panel.project(areas[0], (1, 0))[0] - panel.project(areas[0], (0, 0))[0]
    assert scale > 40
    position = [0, 0]

    def event(kind, value='PRESS', **kw):
        win.event_simulate(type=kind, value=value, x=position[0], y=position[1], **kw)

    def move(side, point):
        area = views[side]
        region = panel.region(area)
        x, y = panel.project(area, point[:2])
        assert 20 < x < region.width - 20 and 20 < y < region.height - 20
        position[:] = region.x + x, region.y + y
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(7)

    def scopes():
        pair = []
        for side in views:
            with context(side):
                v = C.space_data
                pair.append((bool(v.local_view), tuple(v.axismeld_isolate_faces() or ())))
        assert pair == [(True, (0, 2)), (False, ())], pair
        return pair

    yield from move('left', POINTS[SOURCE])
    event('LEFT_CTRL', ctrl=True)
    event('ONE', ctrl=True)
    event('ONE', 'RELEASE', ctrl=True)
    event('LEFT_CTRL', 'RELEASE')
    yield from panel.settle(14)
    log('isolated', layout=layout, scopes=scopes(), pixels_per_unit=scale)
    with context():
        select_source()
    yield from panel.settle(10)
    with context():
        before = panel.state()
        assert before['selection'] == dict(POINT=[SOURCE], EDGE=[], FACE=[]) and not before['stable']['hidden']
    log('source', state=before, scopes=scopes())

    # As in axismeld_temporary_snap_events, bypass only gizmo picking, never the native snap operator.
    km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    trigger = km.keymap_items.new('transform.translate', 'F20', 'PRESS')
    try:
        wm.keyconfigs.update()
        for i, (mode, side, target) in enumerate(plan(CASE)):
            name = f'{i:02d}-{mode}-{side}'
            with context(side):
                C.tool_settings.snap_elements = {MODES[mode]}
                assert C.tool_settings.snap_elements == {MODES[mode]}
            yield from move(side, POINTS[SOURCE])
            event('F20')
            event('F20', 'RELEASE')
            yield from panel.settle(6)
            owners = [op.bl_idname for op in win.modal_operators]
            log('start', name=name, owners=owners, pixel=position)
            assert owners == ['TRANSFORM_OT_translate']
            yield from move(side, target)
            # A second event after the snap throttle ensures this is not a stale start-position preview.
            event('MOUSEMOVE', 'NOTHING')
            yield from panel.settle(8)
            with context(side):
                current = panel.state()
                assert bpy.ops.screen.screenshot(filepath=str(ROOT / (name + '.png'))) == {'FINISHED'}
            xyz = current['stable']['vertices'][SOURCE]
            errors = compare(mode, target, xyz, scale)
            current['stable']['vertices'][SOURCE] = before['stable']['vertices'][SOURCE]
            if current != before:
                errors.append('other-mesh-state')
            owners = [op.bl_idname for op in win.modal_operators]
            log('preview', name=name, target=target, actual=xyz, errors=errors, pixel=position,
                owners=owners, scopes=scopes(), pixels_per_unit=scale)
            assert owners == ['TRANSFORM_OT_translate']
            event('ESC')
            event('ESC', 'RELEASE')
            yield from panel.settle(8)
            assert not win.modal_operators
            with context(side):
                assert panel.state() == before, name + ' did not restore the original mesh'
            log('cancelled', name=name, scopes=scopes())
    finally:
        km.keymap_items.remove(trigger)


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('SNAP_DONE', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__':
    import bpy
    import bmesh

    helper, CASE, mode = sys.argv[-3:]
    sys.path.insert(0, str(Path(helper).parent))
    import axismeld_panel_isolate_window as panel

    C, ROOT = bpy.context, panel.ROOT
    assert Path(panel.__file__).resolve() == Path(helper) and not bpy.app.timers.is_registered(panel.tick)
    assert mode == 'filtered' and not C.preferences.filepaths.use_scripts_auto_execute
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
