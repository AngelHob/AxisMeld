# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Deleting a visible vertex also removes a concealed dangling wire."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--window-helper', type=Path)
    parser.add_argument('--baseline', action='store_true', help='Require the unconfirmed loss of a dangling wire')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    window = (args.window_helper or SCRIPT.with_name('axismeld_delete_impact_window.py')).resolve(strict=True)
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    mode = 'baseline' if args.baseline else 'candidate'
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(window), str(helper), mode, 'filtered']
    result = dict(mode=mode, passed=False, candidate_passed=False, baseline_reproduced=False,
                  window=digest(window), binary=digest(exe), script=digest(SCRIPT), helper=digest(helper),
                  grid=digest(fixtures / 'axismeld_isolate_loop_events.py'))
    log = root / 'events.log'
    try:
        result.update(run_private(cmd, env, log, timeout=180))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2500:])
        records = [json.loads(line) for line in (root / 'states.jsonl').read_text('utf8').splitlines()]
        seen = [r for r in records if r['stage'] == 'checked']
        result.update(cases=[r['case'] for r in seen], failures=[r['case'] for r in seen if not r['ok']])
        ok = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
              and result['cases'] == ['wire'] and not result['failures']
              and all(r['mode'] == mode for r in records)
              and all((root / (r['case']+'.png')).stat().st_size > 0 for r in seen)
              and ('DELETE_WIRE_OK ' + mode).encode() in data and b'Traceback' not in data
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



def add_wire():
    data = C.edit_object.data
    bm = bmesh.from_edit_mesh(data)
    anchor = list(bm.verts)[0]
    tip = bm.verts.new((-4.5, -1.7, 0))
    wire = bm.edges.new((anchor, tip))
    tip[bm.verts.layers.int['ArtistPOINT']] = 199
    wire[bm.edges.layers.int['ArtistEDGE']] = 199
    assert wire.is_wire and len(anchor.link_faces) == 1 and not tip.link_faces
    bm.normal_update()
    bmesh.update_edit_mesh(data, destructive=True)


def suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    C.preferences.edit.use_global_undo = True
    yield from panel.settle()
    yield from panel.split(win)
    left, right = panel.views(win)

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context():
        m91.setup()
        add_wire()
    for area in (left, right):
        with context(area):
            panel.configure(area)
            C.space_data.overlay.show_text = True
    yield from panel.settle(12)
    with context():
        assert C.space_data.axismeld_restore_faces(base.WEST)
    yield from panel.settle(12)
    with context(right):
        assert not C.space_data.local_view
        C.tool_settings.mesh_select_mode = (True, False, False)
        base.select((0,))
    r = panel.region(left)
    xy = dict(x=r.x+r.width//2, y=r.y+r.height//2)
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from panel.settle(10)
    with context():
        assert bpy.ops.ed.undo_push(message='Before wire loss') == {'FINISHED'}
        before = base.snapshot()
        assert before['selection'] == dict(POINT=[0], EDGE=[], FACE=[])
        attrs = before['stable']['attrs']
        assert attrs['EDGE'].count(199) == attrs['POINT'].count(199) == 1
        assert bpy.ops.screen.screenshot(filepath=str(ROOT/'before.png')) == {'FINISHED'}
        status = bpy.ops.mesh.axismeld_m3_delete_components('INVOKE_DEFAULT', True)
        record('invoke', status=sorted(status), before=before)
    yield from panel.settle(12)
    with context():
        assert bpy.ops.screen.screenshot(filepath=str(ROOT/'wire.png')) == {'FINISHED'}
        record('pending', state=panel.state())
        if MODE == 'candidate':
            assert status == {'RUNNING_MODAL'} and base.snapshot() == before
        else:
            assert status == {'FINISHED'}
    if MODE == 'candidate':
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type='RET', value=value, **xy)
            yield from panel.settle(3)
        yield from panel.settle(10)
    with context():
        after = panel.state()
        record('after', state=after)
        kept = after['stable']['attrs']
        assert sorted(kept['FACE']) == list(range(101, 114))
        assert sorted(kept['POINT']) == [*range(101, 124), 199]
        remaining = [tag for tag, edge in zip(attrs['EDGE'], before['stable']['edges']) if 0 not in edge]
        assert 199 not in remaining and sorted(kept['EDGE']) == sorted(remaining)
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from panel.settle(14)
    with context():
        restored = panel.state()['stable']
        ok = all(restored[k] == before['stable'][k] for k in ('vertices', 'edges', 'faces', 'attrs', 'hidden'))
        record('checked', case='wire', ok=ok, restored=restored)
        assert ok


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('DELETE_WIRE_OK', MODE, flush=True)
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
    import importlib.util
    import bmesh
    import bpy

    window, helper, MODE, flag = sys.argv[-4:]
    assert flag == 'filtered' and MODE in ('baseline', 'candidate')
    directory = str(Path(helper).parent)
    sys.path.insert(0, directory)
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_loop_events as m91

    assert all(Path(m.__file__).resolve().parent == Path(directory) for m in (panel, m91))
    assert not bpy.app.timers.is_registered(panel.tick)
    ROOT, C = panel.ROOT, bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    # M91 normally populates these globals only when launched as the main script.
    m91.C, m91.bpy = C, bpy
    spec = importlib.util.spec_from_file_location('window_fixture', window)
    base = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    base.C, base.bmesh, base.panel = C, bmesh, panel
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
