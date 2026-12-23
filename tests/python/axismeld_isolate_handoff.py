# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise face bookmark history in two real Maya viewport regions on a private desktop."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
GROUPS = {'A': (0, 2), 'B': (1, 2)}
X, Y = 'Control', 'Panel'
WHOLE = 'Whole Panel'


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--helpers', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('panes', 'objects'), required=True)
    parser.add_argument('--observe', action='store_true')
    args = parser.parse_args()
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
           '--python', str(SCRIPT), '--', str(helper), args.case, 'filtered']
    result = run_private(cmd, env, log, timeout=180)
    text = log.read_bytes()
    trace = root / 'states.jsonl'
    rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
    failures = {r['stage']: r['errors'] for r in rows if r['errors']}
    stages = [r['stage'] for r in rows]
    completed = bool(result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
                     and b'HANDOFF_DONE' in text and b'Traceback' not in text and text.rstrip().endswith(b'Blender quit')
                     and b'Not freed memory blocks' not in text and stages[-1:] == ['restored']
                     and len(stages) == (36 if args.case == 'panes' else 9))
    result.update(binary=digest(exe), helper=digest(helper), script=digest(SCRIPT), case=args.case,
                  stages=stages, failures=failures, completed=completed, observe=args.observe,
                  passed=completed and not failures and not args.observe)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(text[-2300:])
    if not completed or (failures and not args.observe):
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
from axismeld import face_bookmarks as fb, face_isolation as faces, view_isolation as objects
from bl_ui.space_axismeld_view import _isolation_source, _isolation_panel

helper, CASE, mode = sys.argv[-3:]
sys.path.insert(0, str(Path(helper).parent))
import axismeld_panel_isolate_window as panel

assert Path(panel.__file__).resolve() == Path(helper) and not bpy.app.timers.is_registered(panel.tick)
assert mode == 'filtered' and fb.available() and not bpy.context.preferences.filepaths.use_scripts_auto_execute
C, ROOT = bpy.context, panel.ROOT


def directories():
    return (getattr(C.scene, objects.BOOKMARKS),
            sorted((o.name, getattr(o, objects.TAGS), getattr(o, fb.DIRECTORY)) for o in C.scene.objects))


def select(name):
    for ob in C.view_layer.objects:
        ob.select_set(ob.name == name)
    C.view_layer.objects.active = C.view_layer.objects[name]


def ctrl_one(win, area):
    r = panel.region(area)
    x, y = r.x + r.width // 2, r.y + r.height // 2
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from panel.settle(4)
    for key, value, ctrl in (('LEFT_CTRL', 'PRESS', True), ('ONE', 'PRESS', True),
                             ('ONE', 'RELEASE', True), ('LEFT_CTRL', 'RELEASE', False)):
        win.event_simulate(type=key, value=value, x=x, y=y, ctrl=ctrl)


def suite():
    yield from panel.settle(12)
    win = next(w for w in C.window_manager.windows if not w.parent)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(10)
    assert C.window_manager.keyconfigs.active.name == preset
    yield from panel.split(win)
    left, right = panel.views(win)

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context():
        panel.seed()
        tokens = {k: fb.edit(C, 'CREATE', name=k, visible_faces=v) for k, v in GROUPS.items()}
        assert len(set(tokens.values())) == 2
        for k, token in tokens.items():
            assert fb.members(C, token) == {C.edit_object: {'FACE': GROUPS[k]}}
    for area in (left, right):
        with context(area):
            panel.configure(area)
    yield from panel.settle(15)
    with context():
        assert faces.supported(C)
        if CASE == 'objects':
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            tokens['Y'] = objects.edit(bpy.data, C.scene, 'CREATE', name=WHOLE, members=[C.scene.objects[Y]])
            select(X)
        original = directories()

    def recall(area, key):
        with context(area):
            token = tokens[key]
            name = WHOLE if key == 'Y' else key
            source = _isolation_source(_isolation_panel(C), token, name)
            assert source and source != 'INVALID'
            kw = dict(toggle=True, source=source, token=token)
            if key == 'Y':
                _, proofs = objects.menu_state(C, objects.bookmarks(C.scene))
                kw['proof'] = proofs[token]
            else:
                kw['kind'] = 'FACE_BOOKMARK'
            return sorted(bpy.ops.view3d.axismeld_isolation_recall('EXEC_DEFAULT', **kw))

    def check(stage, lhs, scope, marks, *, rhs=None, status=None, selected=Y):
        # A None mark means do not even read the left Python check list during right-pane churn.
        yield from panel.settle(10)
        errors, views = [], {}
        if status is not None and status != ['FINISHED']:
            errors.append('operator')
        for side, area, member, mask, keys in (
                ('left', left, lhs, scope, marks),
                ('right', right, Y if rhs else None, GROUPS[rhs] if rhs else (), rhs or '')):
            with context(area):
                view = C.space_data
                local = view.local_view is not None
                graph = C.view_layer.depsgraph
                bits = sorted(o.name for o in C.scene.objects if local and o.evaluated_get(graph).local_view_get(view))
                visible = sorted(o.name for o in C.scene.objects if o.visible_get(view_layer=C.view_layer, viewport=view))
                actual = tuple(view.axismeld_isolate_faces() or ())
                checked = None
                if keys is not None:
                    checked = sorted(faces.checks(C) if C.mode == 'EDIT_MESH' else objects.checked(C))
                    if checked != sorted(tokens[k] for k in keys):
                        errors.append(side + '-checks')
                views[side] = dict(local=local, session=view.axismeld_isolate_session, bits=bits,
                                   visible=visible, faces=actual, checked=checked)
                if local != bool(member) or bits != ([member] if member else []):
                    errors.append(side + '-local')
                if visible != ([member] if member else sorted((X, Y))):
                    errors.append(side + '-visible')
                if actual != mask:
                    errors.append(side + '-faces')
        with context():
            chosen = sorted(o.name for o in C.scene.objects if o.select_get())
            editing = CASE == 'panes' or stage.startswith('edit-')
            if C.mode != ('EDIT_MESH' if editing else 'OBJECT'):
                errors.append('mode')
            if chosen != [selected] or not C.active_object or C.active_object.name != selected:
                errors.append('selection')
            if original != directories():
                errors.append('directories')
            if editing and C.mode == 'EDIT_MESH' and panel.state() != before:
                errors.append('edit-state')
            record = dict(stage=stage, mode=C.mode, selected=chosen, status=status, errors=errors,
                          views=views, tokens=tokens, expected=dict(left=lhs, scope=scope, marks=marks, right=rhs))
            with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
                print(json.dumps(record), file=stream)
            print(stage, views, errors, flush=True)

    if CASE == 'panes':
        with context():
            before = panel.state()
            assert before['selection']['FACE'] == [0]
        yield from ctrl_one(win, left)
        yield from check('manual', Y, (0,), '')
        yield from check('left-A', Y, GROUPS['A'], 'A', status=recall(left, 'A'))
        for i in range(1, 17):
            yield from check(f'right-{i}-B', Y, GROUPS['A'], None, rhs='B', status=recall(right, 'B'))
            yield from ctrl_one(win, right)
            yield from check(f'right-{i}-exit', Y, GROUPS['A'], None)
        yield from check('still-A', Y, GROUPS['A'], 'A')
        yield from check('restored', Y, (0,), '', status=recall(left, 'A'))
    else:
        with context():
            assert bpy.ops.view3d.localview(frame_selected=False, allow_empty=True) == {'FINISHED'}
        yield from check('manual-X', X, (), '', selected=X)
        yield from check('whole-Y', Y, (), 'Y', selected=X, status=recall(left, 'Y'))
        with context():
            select(Y)
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        yield from panel.settle(12)
        with context():
            assert faces.supported(C) and C.edit_object.name == Y
            before = panel.state()
        yield from check('edit-Y', Y, (), '')
        for label, key, mask, marks in (('A', 'A', GROUPS['A'], 'A'), ('AB', 'B', (0, 1, 2), 'AB'),
                                        ('B', 'A', GROUPS['B'], 'B'), ('whole', 'B', (), '')):
            yield from check('edit-' + label, Y, mask, marks, status=recall(left, key))
        with context():
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        yield from check('still-Y', Y, (), 'Y')
        yield from check('restored', X, (), '', status=recall(left, 'Y'))


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('HANDOFF_DONE', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
