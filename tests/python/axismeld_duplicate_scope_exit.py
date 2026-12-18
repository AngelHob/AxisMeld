# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Undo one whole-object duplicate after exiting just one of two isolated views."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
STAGES = ('anchor', 'isolated', 'copy', 'changed', 'undo', 'redo')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=('exit', 'remove'), default='exit')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    result = dict(case=args.case, binary=digest(exe), script=digest(SCRIPT),
                  helper=digest(helper), passed=False)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), args.case, 'filtered']
    try:
        env = isolated_environment(root)
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        result.update(run_private(cmd, env, log, timeout=180))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2600:])
        trace = root / 'states.jsonl'
        records = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['stages'] = [r['stage'] for r in records]
        result['issues'] = [r['stage'] for r in records if r.get('issues')]
        ok = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and b'SCOPE_EXIT_DONE' in data and b'Traceback' not in data
              and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit')
              and result['stages'] == list(STAGES) and not result['issues']
              and all((root / (s + '.png')).stat().st_size > 0 for s in STAGES)
              and result['helper'] == digest(helper) and result['script'] == digest(SCRIPT)
              and result['binary'] == digest(exe))
        result['passed'] = ok
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not ok:
        raise SystemExit(1)


def note(stage, **values):
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **values)), file=stream)
    print('SCOPE', stage, values.get('issues', []), flush=True)


def setup_selection(index):
    mesh = C.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    faces = list(bm.faces)
    for f in faces:
        f.select_set(False)
    face = faces[index]
    face.select_set(True)
    bm.faces.active = face
    bm.select_history.clear()
    bm.select_history.add(face)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, destructive=False)


def validate(case, stage, views, names):
    issues = []
    copy = stage in {'copy', 'changed', 'redo'}
    if len(names) != 2 + copy or not {'Panel', 'Control'}.issubset(names):
        issues.append('objects')
    for i, v in enumerate(views):
        if i == 0 and case == 'remove' and stage in {'changed', 'undo', 'redo'}:
            if stage == 'changed':
                if not v['local'] or v['visible'] or v['members']:
                    issues.append('remove-not-applied')
            elif v['mask'] or v['counts']:
                issues.append('removed-mask-restored')
            continue
        full = stage == 'anchor' or (i == 0 and stage in {'changed', 'undo', 'redo'})
        if full:
            if v['local'] or v['mask'] or v['counts'] or v['session'] or v['visible'] != names:
                issues.append('unexpected-local-' + str(i))
        elif (not v['local'] or not v['session'] or v['mask'] != [i]
              or v['counts'] != [1, 3, 0, 0, i] or v['members'] != ['Panel'] or v['visible'] != ['Panel']):
            issues.append('scope-' + str(i))
    return issues


def suite():
    yield from panel.settle(12)
    win, = C.window_manager.windows
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    C.preferences.edit.use_global_undo = True
    yield from panel.settle(10)
    assert C.window_manager.keyconfigs.active.name == preset
    yield from panel.split(win)
    areas = panel.views(win)
    left, right = areas

    def ctx(area):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with ctx(left):
        panel.seed()
    for area in areas:
        with ctx(area):
            panel.configure(area)
    yield from panel.settle(12)
    with ctx(left):
        assert bpy.ops.ed.undo_push(message='Before both local views') == {'FINISHED'}
        original = panel.state()
        original['stable'].pop('objects')
        original['stable'].pop('dirty')
        assert original['selection']['FACE'] == [0]
    failures = []

    def tap(area, key):
        r = panel.region(area)
        x, y = r.x + r.width // 2, r.y + r.height // 3

        def event(kind, value, ctrl):
            win.event_simulate(type=kind, value=value, x=x, y=y, ctrl=ctrl)

        print('INPUT', area.x, key, flush=True)
        event('MOUSEMOVE', 'NOTHING', False)
        yield from panel.settle(5)
        event('LEFT_CTRL', 'PRESS', True)
        event(key, 'PRESS', True)
        event(key, 'RELEASE', True)
        event('LEFT_CTRL', 'RELEASE', False)
        yield from panel.settle(15)

    def read(stage, expected_index=None):
        views = []
        for area in areas:
            with ctx(area):
                C.view_layer.update()
                layer, v = C.view_layer, C.space_data
                local = bool(v.local_view)
                members = sorted(o.name for o in layer.objects
                                 if local and o.evaluated_get(layer.depsgraph).local_view_get(v))
                visible = sorted(o.name for o in layer.objects if o.visible_get(view_layer=layer, viewport=v))
                views.append(dict(area=area.as_pointer(), view=v.as_pointer(), local=local,
                                  session=v.axismeld_isolate_session, mask=list(v.axismeld_isolate_faces() or ()),
                                  counts=list(v.axismeld_isolate_counts() or ()), members=members, visible=visible))
        with ctx(right):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (stage + '.png'))) == {'FINISHED'}
            names = sorted(C.scene.objects.keys())
            stack = C.window_manager.undo_stack
            history = [(s.type, s.name, s.is_substep) for s in stack.steps]
            index = stack.active_index
            source = panel.state()
            source['stable'].pop('objects')
            source['stable'].pop('dirty')
            issues = validate(CASE, stage, views, names)
            if expected_index is not None and expected_index != index:
                issues.append('wrong-step')
            if source != original:
                issues.append('source')
            note(stage, views=views, names=names, history=history, index=index, source=source, issues=issues)
            if issues:
                failures.append((stage, issues))
            return index

    anchor = read('anchor')
    yield from tap(left, 'ONE')
    with ctx(right):
        setup_selection(1)
    yield from panel.settle(6)
    yield from tap(right, 'ONE')
    with ctx(left):
        setup_selection(0)
    yield from panel.settle(8)
    read('isolated', anchor)
    assert not failures, failures
    yield from tap(left, 'D')
    duplicate = read('copy')
    assert duplicate > anchor and not failures, failures
    if CASE == 'exit':
        yield from tap(left, 'ONE')
    else:
        with ctx(left):
            C.edit_object.local_view_set(C.space_data, False)
            C.view_layer.update()
        yield from panel.settle(10)
    read('changed', duplicate)
    assert not failures, failures
    yield from tap(right, 'Z')
    read('undo', anchor)
    yield from tap(left, 'Y')
    read('redo', duplicate)
    assert not failures, failures


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('SCOPE_EXIT_DONE', CASE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        note('exception', error=traceback.format_exc())
        traceback.print_exc()
        try:
            with C.temp_override(window=next(w for w in C.window_manager.windows if not w.parent)):
                bpy.ops.screen.screenshot(filepath=str(ROOT / 'failure.png'))
        except Exception:
            traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bmesh
    import bpy

    helper, CASE, mode = sys.argv[-3:]
    sys.path.insert(0, str(Path(helper).parent))
    import axismeld_panel_isolate_window as panel

    assert Path(panel.__file__).resolve() == Path(helper) and not bpy.app.timers.is_registered(panel.tick)
    C, ROOT = bpy.context, panel.ROOT
    assert mode == 'filtered'
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
