# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check live Knife duplicates, topology-tracked memberships and a divergent undo branch."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
LABELS = dict(POINT='Corners', EDGE='Rim', FACE='Panel')
STAGES = [branch + '-' + action for branch in ('panel', 'triangle')
          for action in ('anchor', 'preview', 'copy', 'commit', 'undo', 'redo', 'rewind')
          if branch == 'panel' or action != 'rewind']


def hashes(files):
    values = {}
    for path in files:
        with path.open('rb') as stream:
            values[path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return values


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    files = [exe, SCRIPT, fixtures / 'axismeld_knife_duplicate_handoff.py',
             fixtures / 'axismeld_panel_isolate_window.py']
    result = dict(passed=False, hashes=hashes(files))
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), 'filtered']
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=120))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2200:])
        trace = root / 'members.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['recalled'] = [d for d in LABELS if ('RECALLED ' + d + ' ').encode() in data]
        result['stages'] = [r['stage'] for r in rows]
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and result['stages'] == STAGES and result['hashes'] == hashes(files)
                            and result['recalled'] == list(LABELS)
                            and b'KNIFE_MEMBERS_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def expected(branch, cut=False):
    if branch == 'triangle':
        return dict(POINT=[4], EDGE=[(4, 5)], FACE=[live.FRAME[1]])
    return dict(POINT=[0, 1, 2, 3], EDGE=[(0, 7), (3, 7)] if cut else [(0, 3)],
                FACE=list(live.CUT[:2]) if cut else [live.FRAME[0]])


def key(elem, domain):
    def point(v):
        x, y, z = v.co
        hit, = [i for i, (u, w) in enumerate(live.MESH + live.HITS)
                if (x-u)**2 + (y-w)**2 + z*z < .025**2]
        return hit

    if domain == 'POINT':
        return point(elem)
    indices = tuple(map(point, elem.verts))
    return tuple(sorted(indices)) if domain == 'EDGE' else live.cycle(indices)


def elements(bm, domain):
    return dict(POINT=bm.verts, EDGE=bm.edges, FACE=bm.faces)[domain]


def select(domain, wanted):
    C.tool_settings.mesh_select_mode = tuple(d == domain for d in LABELS)
    assert bpy.ops.mesh.select_all('EXEC_DEFAULT', False, action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    bm.select_history.clear()
    for elem in elements(bm, domain):
        if key(elem, domain) in wanted:
            elem.select_set(True)
            if domain == 'FACE':
                bm.faces.active = elem
                bm.select_history.add(elem)
    bm.select_flush_mode()
    assert sorted(key(e, domain) for e in elements(bm, domain) if e.select) == wanted
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False)


def command(action, label, token=''):
    status = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', True, source=menubar_runtime.source_token(C),
                                            action=action, name=label, token=token)
    assert status == {'FINISHED'}, (action, label, status)


def prepare_groups(branch):
    old = {domain: token for token, _, domain in groups.rows(C)}
    assert len(old) == (3 if branch == 'triangle' else 0)
    for domain, label in LABELS.items():
        select(domain, expected(branch)[domain])
        command('UPDATE' if old else 'CREATE', label, old.get(domain, ''))
    select('FACE', [live.FRAME[0]])
    assert not bpy.ops.ed.redo.poll()
    assert bpy.ops.ed.undo_push(message='Knife groups ' + branch) == {'FINISHED'}


def inspect_object(obj, out):
    editing = obj.mode == 'EDIT'
    bm = bmesh.from_edit_mesh(obj.data) if editing else bmesh.new()
    try:
        if not editing:
            bm.from_mesh(obj.data)
        records = groups._read(obj)
        assert len(records) == 3
        for token, label, slot, size, record in records:
            d = record['domain']
            assert LABELS[d] == label and (slot, size) == (0, 1)
            out[d] = dict(token=token, copy=record.get('copy'))
            if editing:
                parts = groups.members(C, token)
                assert set(parts) == {obj}
                found = parts[obj]
            else:
                found = groups._resolve(bm, token, record, mesh=obj.data)
            assert set(found) == {d}
            seq = elements(bm, d)
            seq.ensure_lookup_table()
            out[d]['members'] = sorted(key(seq[i], d) for i in found[d])
        return records
    finally:
        if not editing:
            bm.free()


def inspect(branch, action, name, *, copied=False, cut=False, modal=False):
    stage = branch + '-' + action
    row = live.record(stage)
    live.validate(row, name, cut=cut, copies=int(copied), live=modal)
    data = dict(stage=stage, owners={}, directories={}, expected=expected(branch, cut))
    try:
        source = C.edit_object
        rows = groups.rows(C)
        assert len(rows) == 3
        originals = inspect_object(source, data['owners'].setdefault(name, {}))
        assert set(rows) == {(t, n, r['domain']) for t, n, _, _, r in originals}
        assert all('copy' not in r for *_, r in originals)
        if copied:
            other, = [o for o in C.scene.objects if o.type == 'MESH' and o != source]
            records = inspect_object(other, data['owners'].setdefault(other.name, {}))
            assert len({r.pop('copy') for *_, r in records}) == 3 and records == originals
        for objname, info in data['owners'].items():
            obj = C.scene.objects[objname]
            data['directories'][objname] = getattr(obj, groups.DIRECTORY)
            assert {d: item['members'] for d, item in info.items()} == expected(branch, cut and obj == source)
            assert live.snapshot(obj) == row['meshes'][objname]
        return data['directories'], row['meshes'], data['owners']
    except BaseException as exc:
        data['error'] = repr(exc)
        raise
    finally:
        with (panel.ROOT / 'members.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(data), file=stream)


def recall_both():
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    for obj in C.scene.objects:
        obj.select_set(obj.type == 'MESH')
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    owners = set(C.objects_in_mode)
    rows = groups.rows(C)
    assert len(owners) == 2 and len(rows) == 3
    for token, label, domain in rows:
        command('SELECT', label, token)
        assert set(groups.members(C, token)) == owners
        for obj in owners:
            bm = bmesh.from_edit_mesh(obj.data)
            actual = sorted(key(e, domain) for e in elements(bm, domain) if e.select)
            assert actual == expected('triangle')[domain], (obj.name, label, actual)
        print('RECALLED', domain, label, flush=True)


def suite():
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    name = live.prepare(C.area, cut_face=True)
    yield from panel.settle(10)

    def send(key, value='PRESS', **kwargs):
        C.window.event_simulate(type=key, value=value, x=x, y=y, **kwargs)

    def move(xy):
        nonlocal x, y
        r = C.region
        u, v = panel.project(C.area, xy)
        assert 20 < u < r.width - 20 and 20 < v < r.height - 20
        x, y = r.x + u, r.y + v
        send('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)

    def shortcut(key, shift=False):
        print('INPUT', key, shift, x, y, flush=True)
        send('LEFT_CTRL', ctrl=True)
        if shift:
            send('LEFT_SHIFT', ctrl=True, shift=True)
        send(key, ctrl=True, shift=shift)
        send(key, 'RELEASE', ctrl=True, shift=shift)
        if shift:
            send('LEFT_SHIFT', 'RELEASE', ctrl=True)
        send('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(10)

    def click(xy):
        yield from move(xy)
        send('LEFTMOUSE')
        yield from panel.settle(2)
        send('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(4)
        assert [op.bl_idname for op in C.window.modal_operators] == [live.KNIFE]

    x = y = 0
    previous = set()
    for branch in ('panel', 'triangle'):
        prepare_groups(branch)
        yield from panel.settle()
        start = inspect(branch, 'anchor', name)
        yield from move(live.HITS[0])
        yield from shortcut('X', shift=True)
        for xy in live.HITS:
            yield from click(xy)
        yield from move((0, -2))
        assert inspect(branch, 'preview', name, modal=True) == start
        yield from shortcut('D')
        copy = inspect(branch, 'copy', name, copied=True, modal=True)
        assert copy[0][name] == start[0][name] and copy[1][name] == start[1][name]
        identities = {item[field] for info in copy[2].values() for item in info.values()
                      for field in ('token', 'copy') if item[field]}
        assert len(identities) == 6 and not previous.intersection(identities)
        previous = identities
        send('Q', unicode='q')
        send('Q', 'RELEASE')
        yield from panel.settle(12)
        final = inspect(branch, 'commit', name, copied=True, cut=True)
        assert final[0] == copy[0]
        assert all(final[1][k] == v for k, v in copy[1].items() if k != name)
        assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / (branch + '.png'))) == {'FINISHED'}
        yield from shortcut('Z')
        assert inspect(branch, 'undo', name) == start
        yield from shortcut('Y')
        assert inspect(branch, 'redo', name, copied=True, cut=True) == final
        if branch == 'panel':
            yield from shortcut('Z')
            assert inspect(branch, 'rewind', name) == start and bpy.ops.ed.redo.poll()
    recall_both()


def tick():
    try:
        win, = C.window_manager.windows
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('KNIFE_MEMBERS_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bpy
    import bmesh

    fixtures, mode = sys.argv[-2:]
    sys.path.insert(0, fixtures)
    import axismeld_panel_isolate_window as panel
    import axismeld_knife_duplicate_handoff as live
    from axismeld import component_sets as groups, menubar_runtime
    assert Path(live.__file__).resolve() == Path(fixtures) / 'axismeld_knife_duplicate_handoff.py'
    assert Path(panel.__file__).resolve() == Path(fixtures) / 'axismeld_panel_isolate_window.py'
    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = live.CONTINUE_CUT = False
    live.CLEAR_AFTER = True
    live.CUT_FACE = True
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
