# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Real mouse loop selection across a one-column gap and an unfiltered control viewport."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
POINTS = [(x - 3.5, y - 1, 0.) for y in range(3) for x in range(8)]
FACES = [(a, a+1, a+9, a+8) for a in range(16) if a % 8 != 7]
MASK = tuple(i for i in range(14) if i % 7 != 3)
OUTSIDE = (19, 20)
CASES = [(kind, view, side, 'empty') for kind in ('loop', 'ring', 'face')
         for view, side in (('right', 'west'), ('left', 'west'), ('left', 'east'))]
CASES += [('ring', 'left', 'west', 'toggle'), ('ring', 'left', 'east', 'replace')]


def key(case):
    return '-'.join(case)


def seed(kind, side):
    x = 1 if side == 'west' else 6
    if kind == 'loop':
        a = 9 if side == 'west' else 13
        return a, a+1
    return x, x+8


def expected(case, baseline):
    kind, view, side, previous = case
    lo, hi = (0, 7) if baseline or view == 'right' else ((0, 3) if side == 'west' else (4, 7))
    faces = []
    if kind == 'loop':
        edges = [(x+8, x+9) for x in range(lo, hi)]
    elif kind == 'ring':
        edges = [(x, x+8) for x in range(lo, hi+1)]
    else:
        faces = list(range(lo, hi))
        edges = [tuple(sorted(pair)) for i in faces for pair in zip(FACES[i], FACES[i][1:]+FACES[i][:1])]
    if previous == 'toggle':
        edges.append(OUTSIDE)
    return dict(POINT=sorted({p for edge in edges for p in edge}), EDGE=sorted(set(edges)), FACE=faces)


def geometry(state):
    ids = state['selection']
    return dict(POINT=ids['POINT'], EDGE=sorted(tuple(sorted(state['stable']['edges'][i])) for i in ids['EDGE']),
                FACE=ids['FACE'])


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true', help='Require the original full-width leak')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    mode = 'baseline' if args.baseline else 'candidate'
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), mode, 'filtered']
    result = dict(mode=mode, passed=False, candidate_passed=False, baseline_reproduced=False,
                  binary=digest(exe), script=digest(SCRIPT), helper=digest(helper))
    log = root / 'events.log'
    try:
        result.update(run_private(cmd, env, log, timeout=180))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2500:])
        records = [json.loads(line) for line in (root / 'states.jsonl').read_text('utf8').splitlines()]
        seen = [r for r in records if r['stage'] == 'click']
        result.update(cases=[r['case'] for r in seen], failures=[r['case'] for r in seen if not r['ok']])
        ok = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
              and result['cases'] == list(map(key, CASES)) and not result['failures']
              and all(r['mode'] == mode for r in records)
              and all((root / (r['case']+'.png')).stat().st_size > 0 for r in seen)
              and ('LOOP_EVENTS_OK ' + mode).encode() in data and b'Traceback' not in data
              and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
        result.update(passed=ok, candidate_passed=ok and not args.baseline,
                      baseline_reproduced=ok and args.baseline)
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def record(stage, **kwargs):
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(dict(stage=stage, mode=MODE, **kwargs)), file=f)
    print(stage, kwargs.get('case'), kwargs.get('ok'), flush=True)


def setup():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    data = bpy.data.meshes.new('Panel')
    data.from_pydata(POINTS, [], FACES)
    data.update()
    for domain in ('POINT', 'EDGE', 'FACE'):
        attr = data.attributes.new('Artist'+domain, 'INT', domain)
        for i, item in enumerate(attr.data):
            item.value = i+100
    data.attributes.active = attr
    obj = bpy.data.objects.new('Panel', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    C.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (False, True, False)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}


def reset(case):
    kind, _, _, previous = case
    C.tool_settings.mesh_select_mode = (False, kind != 'face', kind == 'face')
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    mesh = C.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    bm.faces.active = None
    bm.select_history.clear()
    if previous != 'empty':
        bm.verts.ensure_lookup_table()
        edge = bm.edges.get(tuple(bm.verts[i] for i in OUTSIDE))
        edge.select_set(True)
        bm.select_history.add(edge)
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)


def stable(state):
    return {k: v for k, v in state['stable'].items() if k not in {'dirty', 'domains'}}


def suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    km = C.window_manager.keyconfigs.user.keymaps['Mesh']
    bindings = [(k.idname, k.type, k.value, bool(k.alt), bool(k.ctrl), bool(k.shift),
                 bool(k.properties.toggle)) for k in km.keymap_items
                if k.active and k.idname in ('mesh.loop_select', 'mesh.edgering_select')]
    record('bindings', config=C.window_manager.keyconfigs.active.name, bindings=bindings,
           version=bpy.app.version_string, build=bpy.app.build_hash.decode(errors='replace'))
    for ring, shift in ((False, False), (True, False), (True, True)):
        op = 'mesh.edgering_select' if ring else 'mesh.loop_select'
        assert (op, 'LEFTMOUSE', 'CLICK', True, ring, shift, shift) in bindings, bindings
    yield from panel.split(win)
    left, right = areas = panel.views(win)

    def context(area):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context(left):
        setup()
    for area in areas:
        with context(area):
            panel.configure(area)
    yield from panel.settle(12)
    with context(left):
        assert C.space_data.axismeld_restore_faces(MASK)
    yield from panel.settle(14)
    for area in areas:
        region = panel.region(area)
        span = panel.project(area, (3.5, 0))[0] - panel.project(area, (-3.5, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.81 * region.width, 1.6 * region.height)
        area.tag_redraw()
    yield from panel.settle(14)
    layout = panel.layout(areas)

    def scopes():
        result = []
        for area in areas:
            with context(area):
                v = C.space_data
                result.append((bool(v.local_view), v.axismeld_isolate_session, tuple(v.axismeld_isolate_faces() or ())))
        return result

    scope = scopes()
    with context(left):
        initial = panel.state()
    record('fixture', layout=layout, scopes=scope, initial=initial)
    assert scope[0][1] and scope == [(True, scope[0][1], MASK), (False, 0, ())]
    assert not initial['stable']['hidden'] and initial['stable']['vertices'] == POINTS
    assert list(map(tuple, initial['stable']['faces'])) == FACES
    failures = []
    for case in CASES:
        kind, view, side, previous = case
        area = left if view == 'left' else right
        with context(area):
            reset(case)
        yield from panel.settle(9)
        with context(area):
            before = panel.state()
        assert scopes() == scope and stable(before) == stable(initial)
        prior = dict(POINT=[], EDGE=[], FACE=[]) if previous == 'empty' else dict(POINT=list(OUTSIDE), EDGE=[OUTSIDE], FACE=[])
        assert geometry(before) == prior and before['stable']['domains'] == (False, kind != 'face', kind == 'face')
        edge = seed(kind, side)
        xy = tuple(sum(POINTS[i][axis] for i in edge) / 2 for axis in range(2))
        region = panel.region(area)
        u, v = panel.project(area, xy)
        assert 25 < u < region.width-25 and 25 < v < region.height-25
        x, y = region.x+u, region.y+v
        record('before', case=key(case), state=before, seed=edge, xy=xy, pixel=(x, y))

        def event(button, value, **mods):
            win.event_simulate(type=button, value=value, x=x, y=y, **mods)

        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(5)
        mods = {}
        for mod in ('ctrl', 'shift', 'alt'):
            if mod == 'ctrl' and kind != 'ring' or mod == 'shift' and previous != 'toggle':
                continue
            mods[mod] = True
            event('LEFT_'+mod.upper(), 'PRESS', **mods)
        event('LEFTMOUSE', 'PRESS', **mods)
        yield from panel.settle(2)
        event('LEFTMOUSE', 'RELEASE', **mods)
        for mod in reversed(tuple(mods)):
            del mods[mod]
            event('LEFT_'+mod.upper(), 'RELEASE', **mods)
        yield from panel.settle(12)
        with context(area):
            after = panel.state()
        current = scopes()
        last = C.window_manager.operators[-1]
        props = last.properties
        index = getattr(props, 'edge_index', -1)
        hit = tuple(sorted(before['stable']['edges'][index])) if 0 <= index < len(before['stable']['edges']) else ()
        target = 'MESH_OT_edgering_select' if kind == 'ring' else 'MESH_OT_loop_select'
        actual = geometry(after)
        want = expected(case, MODE == 'baseline')
        operator = dict(id=last.bl_idname, edge_index=index, hit=hit, toggle=getattr(props, 'toggle', None))
        ok = (current == scope and stable(after) == stable(initial) and before['stable']['domains'] == after['stable']['domains']
              and operator['id'] == target and hit == edge and operator['toggle'] == (previous == 'toggle')
              and actual == want and len(win.modal_operators) == 0)
        record('click', case=key(case), operator=operator, scopes=current, state=after, actual=actual,
               expected=want, bounded=expected(case, False), outside_retained=OUTSIDE in actual['EDGE'], ok=ok)
        with context(area):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (key(case)+'.png'))) == {'FINISHED'}
        if not ok:
            failures.append(key(case))
    assert not failures, failures


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('LOOP_EVENTS_OK', MODE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bmesh
    import bpy

    helper, MODE, flag = sys.argv[-3:]
    assert MODE in ('baseline', 'candidate') and flag == 'filtered'
    sys.path.insert(0, str(Path(helper).parent))
    import axismeld_panel_isolate_window as panel

    ROOT, C = panel.ROOT, bpy.context
    assert Path(panel.__file__).resolve() == Path(helper) and not bpy.app.timers.is_registered(panel.tick)
    assert not C.preferences.filepaths.use_scripts_auto_execute
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
