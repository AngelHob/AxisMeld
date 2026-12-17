# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check one real Maya Multi-Cut against a filtered foreground plate on a private desktop."""
import argparse
from collections import Counter
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
# (xmin, xmax, half height, Z). Corner order follows M42.
PLATES = ((-3.15, -1.05, .8, 0.), (-2.75, -1.45, 1.05, .65), (.45, 1.95, .83, 0.))
X, Y = -1.84, .23
STROKES = {'normal': ((X, -.8), (X, .8)), 'through': ((-3.15, Y), (-1.05, Y))}


def ring(loop):
    return min(loop[i:] + loop[:i] for i in range(len(loop)))


def expected(case, control):
    loops = []
    for i, (lo, hi, h, z) in enumerate(PLATES):
        a, b, c, d = (lo, -h, z), (hi, -h, z), (hi, h, z), (lo, h, z)
        if not case or i > int(control):
            loops.append((a, b, c, d))
        elif case == 'normal':
            p, q = (X, -h, z), (X, h, z)
            loops.extend(((a, p, q, d), (p, b, c, q)))
        else:
            p, q = (lo, Y, z), (hi, Y, z)
            loops.extend(((a, b, q, p), (p, q, c, d)))
    points = {v for loop in loops for v in loop}
    edges = {tuple(sorted(pair)) for loop in loops for pair in zip(loop, loop[1:] + loop[:1])}
    return dict(points=sorted(points), edges=sorted(edges), faces=sorted(map(ring, loops)))


def difference(state, case, control, tolerance):
    grid = expected(case, control)
    mesh = state['stable']
    axis = 0 if case == 'normal' else 1
    target = (X, Y)[axis]
    points = []
    for co in mesh['vertices']:
        value = [round(x, 5) for x in co]
        if case and abs(value[axis] - target) <= tolerance:
            value[axis] = target
        points.append(tuple(value))
    actual = dict(points=points, edges=[tuple(sorted((points[i], points[j]))) for i, j in mesh['edges']],
                  faces=[ring(tuple(points[i] for i in loop)) for loop in mesh['faces']])
    diff = {}
    for kind in actual:
        a, b = Counter(actual[kind]), Counter(grid[kind])
        if a != b:
            diff[kind] = dict(extra=list((a - b).elements()), missing=list((b - a).elements()))
    if mesh['hidden']:
        diff['hidden'] = mesh['hidden']
    return diff


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--helpers', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=STROKES, required=True)
    parser.add_argument('--control', action='store_true', help='Unfiltered through-cut calibration')
    args = parser.parse_args()
    if args.control and args.case != 'through':
        parser.error('--control requires --case through')
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (args.helpers / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), args.case, str(int(args.control)), 'filtered']
    result = dict(binary=digest(exe), helper=digest(helper), script=digest(SCRIPT), case=args.case,
                  control=args.control, passed=False)
    try:
        result.update(run_private(cmd, env, log, timeout=120))
        text = log.read_bytes()
        result['passed'] = bool(result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
                                and b'KNIFE_ISOLATE_OK' in text and b'Traceback' not in text
                                and b'Not freed memory blocks' not in text and text.rstrip().endswith(b'Blender quit'))
        sys.stdout.buffer.write(text[-2300:])
    finally:
        trace = root / 'states.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['stages'] = [row['stage'] for row in rows]
        result['passed'] &= result['stages'][-1:] == ['geometry']
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
    raise SystemExit


def record(stage, **data):
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **data)), file=stream)
    print(stage, data.get('diff', ''), flush=True)


def suite():
    yield from panel.settle(12)
    win = next(w for w in C.window_manager.windows if not w.parent)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(10)
    assert C.window_manager.keyconfigs.active.name == preset
    yield from panel.split(win)
    left, right = areas = panel.views(win)

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context():
        panel.seed()
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        for v in bm.verts:
            if v.co.z > .5:
                v.co.x = -2.75 if v.co.x < -1 else -1.45
        bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=True, destructive=False)
        del bm
        assert bpy.ops.ed.undo_push(message='Before isolated knife') == {'FINISHED'}
    for area in areas:
        with context(area):
            panel.configure(area)
    yield from panel.settle(16)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.4, 0))[0] - panel.project(area, (-3.4, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.84*r.width, 1.55*r.height)
        area.tag_redraw()
    yield from panel.settle(14)
    layout = panel.layout(areas)
    width = panel.project(left, (1, 0))[0] - panel.project(left, (0, 0))[0]
    assert width > 40
    with context():
        original = panel.state()
    record('fixture', layout=layout, original=original, case=CASE, control=CONTROL, pixels_per_unit=width,
           version=bpy.app.version_string, build=bpy.app.build_hash.decode('ascii', errors='replace'))
    assert original['selection']['FACE'] == [0] and not difference(original, None, False, 0)
    region = panel.region(left)
    pointer = [0, 0]

    def event(key, value='PRESS', **kw):
        win.event_simulate(type=key, value=value, x=pointer[0], y=pointer[1], **kw)

    def move(x, y):
        u, v = panel.project(left, (x, y))
        assert 20 < u < region.width - 20 and 20 < v < region.height - 20
        pointer[:] = region.x + u, region.y + v
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(5)

    def tap(key, ctrl=False, shift=False):
        record('key-' + key, pointer=pointer, ctrl=ctrl, shift=shift)
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        kw = {} if ctrl else dict(unicode=key.lower())
        event(key, ctrl=ctrl, shift=shift, **kw)
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(9)

    def tool(stage, expected, modal):
        current = win.workspace.tools.from_space_view3d_mode('EDIT_MESH')
        owners = [op.bl_idname for op in win.modal_operators]
        record(stage, tool=current.idname, owners=owners, pointer=pointer)
        assert current.idname == 'builtin.' + expected and owners == (['MESH_OT_knife_tool'] if modal else []), stage
        return current

    def capture(label):
        with context():
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (label + '.png'))) == {'FINISHED'}

    def scope(label):
        observed = []
        for area in areas:
            with context(area):
                view = C.space_data
                observed.append((bool(view.local_view), tuple(view.axismeld_isolate_faces() or ())))
        with context():
            state = panel.state()
        record(label, views=observed, mesh=state)
        assert observed == ([(False, ())] * 2 if CONTROL else [(True, (0,)), (False, ())]), label
        assert original == state, label + ' mutated edit mesh'

    yield from move(-1.9, .1)
    if not CONTROL:
        yield from tap('ONE', ctrl=True)
    yield from panel.settle(10)
    capture('ready')
    scope('scope')
    yield from tap('X', ctrl=True, shift=True)
    current = tool('activated', 'knife', False)
    props = current.operator_properties('mesh.knife_tool')
    record('defaults', occlude=props.use_occlude_geometry, selected_only=props.only_selected)
    assert props.use_occlude_geometry and not props.only_selected
    for i, point in enumerate(STROKES[CASE]):
        yield from move(*point)
        capture(f'hover-{i}')
        record(f'click-{i}', world=point, pixel=pointer)
        event('LEFTMOUSE')
        yield from panel.settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(5)
        tool(f'modal-{i}', 'knife', True)
        if i == 0 and CASE == 'through':
            km = C.window_manager.keyconfigs.user.keymaps['Knife Tool Modal Map']
            bindings = [k.propvalue for k in km.keymap_items if k.active and k.type == 'C'
                        and k.value in {'PRESS', 'ANY'} and not (k.ctrl or k.alt or k.shift or k.oskey)]
            record('modal-C', bindings=bindings)
            assert bindings == ['CUT_THROUGH_TOGGLE'], bindings
            yield from tap('C')
            tool('through', 'knife', True)
    yield from move(-1.92, .47)
    capture('preview')
    scope('preview')
    yield from tap('Q')
    yield from panel.settle(10)
    capture('committed')
    tool('handoff', 'select_box', False)
    with context():
        state = panel.state()
    tolerance = 1.6 / width
    diff = difference(state, CASE, CONTROL, tolerance)
    record('geometry', mesh=state, tolerance=tolerance, diff=diff)
    assert not diff, 'Wrong split geometry, inspect states.jsonl and committed.png'


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('KNIFE_ISOLATE_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__':
    import bmesh
    import bpy

    helper, CASE, flag, mode = sys.argv[-4:]
    CONTROL = bool(int(flag))
    sys.path.insert(0, str(Path(helper).parent))
    import axismeld_panel_isolate_window as panel

    C, ROOT = bpy.context, panel.ROOT
    assert Path(panel.__file__).resolve() == Path(helper) and not bpy.app.timers.is_registered(panel.tick)
    assert mode == 'filtered' and not C.preferences.filepaths.use_scripts_auto_execute
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
