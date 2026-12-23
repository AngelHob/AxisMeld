# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Save the isolated faces, not the live selection, and recall in only one viewport."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
HELPER = 'axismeld_panel_isolate_window.py'
KIND = 'FACE_BOOKMARK'


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf8')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--helpers', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('recall', 'reopen'), default='recall')
    parser.add_argument('--baseline', action='store_true', help='Only diagnose older operators without kind')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32' or (args.baseline and args.case != 'recall'):
        parser.error('Requires Windows, assertions and a separate baseline run')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    helper = (args.helpers / HELPER).resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    stages = ['baseline'] if args.baseline else ['recall'] if args.case == 'recall' else ['save', 'reopen']
    report = dict(binary=digest(exe), script=digest(SCRIPT), helper=digest(helper),
                  diagnostic=args.baseline, stages={}, passed=False)
    for stage in stages:
        work = root / stage
        work.mkdir()
        env = isolated_environment(work)
        if args.baseline:
            env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '0'
        else:
            env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        log = work / 'events.log'
        cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
               '--python', str(SCRIPT), '--', str(helper), stage, 'baseline' if args.baseline else 'filtered']
        status = report['stages'][stage] = run_private(cmd, env, log, timeout=180)
        text = log.read_bytes()
        path = work / 'states.jsonl'
        status['steps'] = [json.loads(line)['stage'] for line in path.read_text('utf8').splitlines()] if path.exists() else []
        dump(root / 'result.json', report)
        sys.stdout.buffer.write(text[-2400:])
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
        assert (f'FACE_RECALL_OK {stage}'.encode() in text and b'Traceback' not in text
                and text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text), log
        if stage == 'baseline':
            assert (work / 'operators.json').is_file()
        else:
            assert status['steps'] and all((work / (s + '.png')).is_file() for s in status['steps'])
        if stage == 'save':
            report['blend'] = digest(root / 'source.blend')
        if stage == 'reopen':
            assert digest(root / 'source.blend') == report['blend']
    report['passed'] = True
    dump(root / 'result.json', report)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy

C = bpy.context
helper_path, STAGE, mode = sys.argv[-3:]
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
BLEND = ROOT.parent / 'source.blend'
assert STAGE == ROOT.name and STAGE in ('baseline', 'save', 'reopen', 'recall')
assert mode == ('baseline' if STAGE == 'baseline' else 'filtered')
assert STAGE == 'baseline' or os.environ.get('AXISMELD_TEST_ISOLATE_COMPONENTS') == '1'
sys.path.insert(0, str(Path(helper_path).parent))
import axismeld_panel_isolate_window as panel

assert Path(panel.__file__).resolve() == Path(helper_path)
assert not bpy.app.timers.is_registered(panel.tick), 'Use the import-safe M42 fixture'
if STAGE != 'baseline':
    from axismeld import face_bookmarks as fb, component_sets, view_isolation
    assert fb.available()
if STAGE == 'reopen':
    assert bpy.ops.wm.open_mainfile(filepath=str(BLEND), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Panel', 'Control'}


def layers():
    obj = C.scene.objects['Panel']
    assert not view_isolation.bookmarks(C.scene) and not getattr(obj, component_sets.DIRECTORY)
    return getattr(obj, fb.DIRECTORY)


def bookmark(label, face, token=None):
    actual, = fb.rows(C)
    assert actual[1:] == (label, 'FACE') and (token is None or actual[0] == token), actual
    assert fb.members(C, actual[0]) == {C.edit_object: {'FACE': (face,)}}
    assert layers().startswith('AMFB1:')
    return actual[0]


def unchanged(snapshot):
    # Directory edits may change the dirty flag and add/remove private physical layers.
    stable = dict(snapshot['stable'])
    stable.pop('dirty')
    stable['objects'] = [(*row[:-1], [k for k in row[-1] if not k.startswith('.axm_')])
                         for row in stable['objects']]
    return dict(snapshot, stable=stable)


def suite():
    yield from panel.settle(12)
    operations = bpy.ops.view3d
    save, recall = operations.axismeld_isolation_bookmark, operations.axismeld_isolation_recall
    capabilities = {}
    for op in (save, recall):
        rna = op.get_rna_type()
        kind = rna.properties.get('kind')
        capabilities[rna.identifier] = [item.identifier for item in kind.enum_items] if kind else []
    dump(ROOT / 'operators.json', capabilities)
    if STAGE == 'baseline':
        assert len(capabilities) == 2 and all(KIND not in kinds for kinds in capabilities.values())
        return
    assert all(KIND in kinds for kinds in capabilities.values()), capabilities
    win = next(w for w in C.window_manager.windows if not w.parent)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(10)
    assert C.window_manager.keyconfigs.active.name == preset
    yield from panel.split(win)
    areas = panel.views(win)
    left, right = areas

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    def edit():
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        C.tool_settings.mesh_select_mode = (False, False, True)
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}

    with context():
        if STAGE == 'reopen':
            edit()
        else:
            panel.seed()
    for area in areas:
        with context(area):
            panel.configure(area)
    yield from panel.settle(16)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.4, 0))[0] - panel.project(area, (-3.4, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.84 * r.width, 1.55 * r.height)
        area.tag_redraw()
    yield from panel.settle(12)
    projection = panel.layout(areas)
    dump(ROOT / 'layout.json', projection)

    def view_state():
        result = []
        for area in areas:
            space = area.spaces.active
            visible = sorted(o.name for o in C.scene.objects if o.visible_get(view_layer=C.view_layer, viewport=space))
            result.append((bool(space.local_view), visible))
        return result

    with context():
        previous = panel.state()
        raw = layers()

    def check(stage, local, selected, *, action='stable'):
        nonlocal previous, raw
        with C.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (stage + '.png'))) == {'FINISHED'}
        with context():
            state, text = panel.state(), layers()
        views = view_state()
        complete = (False, ['Control', 'Panel'])
        expected = [(True, ['Panel']) if local else complete, complete]
        if action == 'edit':
            errors = [] if unchanged(previous) == unchanged(state) and raw != text else ['edit mismatch']
        else:
            errors = panel.differences(previous, state, selected, 'click' if action == 'pick' else None)
            if text != raw:
                errors.append('directory')
        if views != expected or panel.layout(areas) != projection:
            errors.append('viewport')
        points = sorted(i for f in selected for i in state['stable']['faces'][f])
        edges = [i for i, pair in enumerate(state['stable']['edges']) if all(v in points for v in pair)]
        if state['selection'] != dict(FACE=selected, POINT=points, EDGE=edges) or state['stable']['hidden']:
            errors.append('selection or hidden')
        with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(dict(stage=stage, views=views, raw=text, expected=selected,
                                  errors=errors, **state)), file=stream)
        print(stage, views, state['selection']['FACE'], errors, flush=True)
        assert not errors, (stage, errors)
        previous, raw = state, text

    def gesture(area, site, *, toggle=False):
        bounds = panel.region(area)
        x, y = projection['points'][site]

        def event(key, value, **mods):
            win.event_simulate(type=key, value=value, x=bounds.x + x, y=bounds.y + y, **mods)
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)
        if toggle:
            event('LEFT_CTRL', 'PRESS', ctrl=True)
            event('ONE', 'PRESS', ctrl=True)
            event('ONE', 'RELEASE', ctrl=True)
            event('LEFT_CTRL', 'RELEASE')
        else:
            event('LEFTMOUSE', 'PRESS')
            yield from panel.settle(2)
            event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(14)

    def toggle(label, local):
        yield from gesture(left, 'empty', toggle=True)
        check(label, local, previous['selection']['FACE'])

    def pick(label, area, site, faces, *, local=True):
        yield from gesture(area, site)
        check(label, local, faces, action='pick')

    def apply(label, op, **kwargs):
        with context():
            status = op('EXEC_DEFAULT', kind=KIND, **kwargs)
        print(label, status, flush=True)
        assert status == {'FINISHED'}, (label, status)
        yield from panel.settle(12)
        check(label, True, previous['selection']['FACE'], action='edit' if 'action' in kwargs else 'stable')

    def reject(label, **options):
        with context():
            before, views = layers(), view_state()
            state = panel.state() if C.mode == 'EDIT_MESH' else None
            if recall.poll():
                result = recall('EXEC_DEFAULT', **options)
                assert result == {'CANCELLED'}, (label, result)
            assert (before, views) == (layers(), view_state())
            if state is not None:
                assert panel.state() == state
        print('REJECTED', label, flush=True)

    if STAGE == 'reopen':
        proof = json.loads((ROOT.parent / 'save/proof.json').read_text('utf8'))
        with context():
            assert layers() == proof['raw']
            token = bookmark('Rear', 0, proof['token'])
        check('reopened', False, [2])
    else:
        check('start', False, [0])
        yield from toggle('isolate-rear', True)
        yield from pick('right-select-side', right, 'side', [2])
        yield from apply('create', save, action='CREATE', name='Rear')
        with context():
            token = bookmark('Rear', 0)
        yield from toggle('exit', False)
        if STAGE == 'save':
            dump(ROOT / 'proof.json', dict(raw=raw, token=token))
            with context():
                assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
                assert not BLEND.exists() and bpy.ops.wm.save_as_mainfile(filepath=str(BLEND)) == {'FINISHED'}
            return
        reject('legacy-object-role', token=token)
        yield from apply('recall', recall, token=token)
        yield from pick('left-after-recall', left, 'overlap', [0])
        yield from pick('right-after-recall', right, 'overlap', [1])
        yield from apply('rename', save, action='RENAME', token=token, name='Back')
        with context():
            bookmark('Back', 0, token)
        yield from toggle('before-empty', False)

    yield from pick('empty', right, 'empty', [], local=False)
    yield from apply('recall-empty', recall, token=token)
    yield from pick('left-rear', left, 'overlap', [0])
    if STAGE == 'reopen':
        yield from pick('right-front', right, 'overlap', [1])
    yield from toggle('off', False)
    if STAGE == 'reopen':
        return
    yield from pick('side', left, 'side', [2], local=False)
    yield from toggle('isolate-side', True)
    yield from pick('right-select-front', right, 'overlap', [1])
    yield from apply('update', save, action='UPDATE', token=token)
    with context():
        revised = bookmark('Back', 2)
        assert revised != token
    yield from toggle('off-side', False)
    reject('old-token', token=token, kind=KIND)
    yield from apply('recall-side', recall, token=revised)
    yield from pick('left-empty', left, 'overlap', [])
    yield from pick('left-side', left, 'side', [2])
    yield from toggle('before-guards', False)

    with context():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    reject('object-mode', token=revised, kind=KIND)
    with context():
        alias = bpy.data.objects.new('Alias', C.active_object.data)
        C.scene.collection.objects.link(alias)
        C.view_layer.update()
        edit()
        assert C.edit_object.data.users == 2 and not getattr(alias, fb.DIRECTORY)
    reject('shared', token=revised, kind=KIND)
    with context():
        assert not getattr(alias, fb.DIRECTORY)
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        bpy.data.objects.remove(alias, do_unlink=True)
        edit()
        previous = panel.state()
        assert layers() == raw
        assert save('EXEC_DEFAULT', kind=KIND, action='DELETE', token=revised) == {'FINISHED'}
    yield from panel.settle(12)
    check('delete', False, [2], action='edit')
    with context():
        assert not layers() and not fb.rows(C)
    reject('deleted-token', token=revised, kind=KIND)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('FACE_RECALL_OK', STAGE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.0)
