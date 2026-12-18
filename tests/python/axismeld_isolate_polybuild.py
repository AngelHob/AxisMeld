# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check native Poly Build Shift-click against an excluded face and a visible control."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
POINTS = [(cx+x, y, 0.) for cx in (-1.5, 1.5) for x, y in
          ((-1., -1.), (1., -1.), (1., 1.), (-1., 1.))]
FACES = [(0, 1, 2, 3), (4, 5, 6, 7)]


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true', help='Require actual deletion of excluded face B')
    parser.add_argument('--xray', action='store_true')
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
           '--python', str(SCRIPT), '--', str(helper), mode, str(int(args.xray)), 'filtered']
    result = dict(mode=mode, xray=args.xray, passed=False, candidate_passed=False, baseline_reproduced=False,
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
              and result['cases'] == (['outside'] if args.baseline else ['outside', 'inside']) and not result['failures']
              and all(r['mode'] == mode for r in records)
              and all((root / (r['case']+'.png')).stat().st_size > 0 for r in seen)
              and ('POLYBUILD_OK ' + mode).encode() in data and b'Traceback' not in data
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
    C.tool_settings.mesh_select_mode = (True, False, False)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}


def suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    yield from panel.split(win)
    area, _ = panel.views(win)

    def context():
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context():
        setup()
        panel.configure(area)
        v = C.space_data
        v.show_gizmo = v.show_gizmo_tool = True
        v.shading.show_xray = XRAY
        assert bpy.ops.wm.tool_set_by_id(name='builtin.poly_build', cycle=False) == {'FINISHED'}
    yield from panel.settle(12)
    with context():
        assert C.space_data.axismeld_restore_faces((0,))
    yield from panel.settle(15)

    def scope():
        v = C.space_data
        return (bool(v.local_view), v.axismeld_isolate_session, tuple(v.axismeld_isolate_faces() or ()))

    with context():
        initial = panel.state()
        original = scope()
        record('fixture', state=initial, scope=original, xray=XRAY)
        assert original[1] and original == (True, original[1], (0,))
        assert list(map(tuple, initial['stable']['faces'])) == FACES and not initial['stable']['hidden']

    for case, cx in [('outside', 1.5), ('inside', -1.5)]:
        with context():
            assert scope() == original
            assert C.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.poly_build'
            assert C.space_data.show_gizmo and C.space_data.show_gizmo_tool
            assert C.space_data.shading.show_xray == XRAY
            reg = panel.region(area)
            u, v = panel.project(area, (cx, 0))
            assert 45 < u < reg.width-45 and 45 < v < reg.height-45
            assert min(sum((a-b)**2 for a, b in zip(panel.project(area, p[:2]), (u, v)))
                       for p in POINTS) > 45**2
            x, y = reg.x+u, reg.y+v

        def event(button, value, shift=True, dx=0):
            win.event_simulate(type=button, value=value, x=x+dx, y=y, shift=shift)

        event('MOUSEMOVE', 'NOTHING', False, -6)
        yield from panel.settle(5)
        event('LEFT_SHIFT', 'PRESS')
        event('MOUSEMOVE', 'NOTHING', dx=-3)
        yield from panel.settle(3)
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(6)
        with context():
            assert scope() == original and panel.state() == initial
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (case+'.png'))) == {'FINISHED'}
            record('hover', case=case, pixel=(x, y), scope=scope())
        event('LEFTMOUSE', 'PRESS')
        yield from panel.settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(2)
        event('LEFT_SHIFT', 'RELEASE', False)
        yield from panel.settle(12)
        with context():
            after = panel.state()
            current = scope()
            last = C.window_manager.operators[-1].bl_idname if C.window_manager.operators else ''
        if case == 'outside' and MODE == 'candidate':
            ok = current == original and after == initial
        else:
            state = after['stable']
            survivor = 0 if case == 'outside' else 1
            ok = (last == 'MESH_OT_polybuild_delete_at_cursor'
                  and state['attrs']['FACE'] == [100+survivor]
                  and len(state['edges']) == 4 and len(state['faces']) == 1
                  and sorted(state['vertices']) == sorted(POINTS[survivor*4:survivor*4+4]))
        record('click', case=case, scope=current, state=after, operator=last, ok=ok)
        assert ok, case
        if MODE == 'baseline':
            break


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('POLYBUILD_OK', MODE, flush=True)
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

    helper, MODE, xray, flag = sys.argv[-4:]
    XRAY = bool(int(xray))
    assert MODE in ('baseline', 'candidate') and flag == 'filtered'
    sys.path.insert(0, str(Path(helper).parent))
    import axismeld_panel_isolate_window as panel

    ROOT, C = panel.ROOT, bpy.context
    assert Path(panel.__file__).resolve() == Path(helper) and not bpy.app.timers.is_registered(panel.tick)
    assert not C.preferences.filepaths.use_scripts_auto_execute
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
