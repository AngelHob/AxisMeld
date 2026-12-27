# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated --enable-event-simulate. AXISMELD_019_CONNECT_CASES selects comma-separated groups."""

import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

import bmesh
import bpy

from axismeld import connect_options as options, menubar_runtime as menu, modeling_adapter as adapter

C = bpy.context
OK = {'FINISHED'}
COMMAND = 'mesh.connect_path'
STRIP = dict(cuts=2, slide=.375, pinch=1.)
CASES = ('vertex', 'strip', 'stale', 'invalid', 'reset')


def note(stage, **values):
    with (OUT / 'events.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(group=group, stage=stage, **values)), file=stream)


def saved():
    return options._vertex.values, options._strip.values


def seed(domain, *, cross=False, invalid=False):
    if C.mode == 'EDIT_MESH':
        assert bpy.ops.object.mode_set(mode='OBJECT') == OK
    bpy.ops.object.select_all(action='DESELECT')
    me = bpy.data.meshes.new('Connect')
    me.from_pydata([(x, y, 0.) for y in range(2) for x in range(3)], [], [(0, 1, 4, 3), (1, 2, 5, 4)])
    me.update()
    obj = bpy.data.objects.new('Connect_' + domain, me)
    C.collection.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == OK
    C.tool_settings.mesh_select_mode = tuple(domain == name for name in ('VERT', 'EDGE', 'FACE'))
    assert bpy.ops.mesh.select_all(action='DESELECT') == OK
    bm = bmesh.from_edit_mesh(me)
    bm.verts.ensure_lookup_table()
    if domain == 'VERT':
        for i in (0, 1 if invalid else 5 if cross else 4):
            bm.verts[i].select_set(True)
            bm.select_history.add(bm.verts[i])
    elif domain == 'EDGE':
        pairs = [(0, 3), (0, 1)] if invalid else [(0, 3), (1, 4), (2, 5)]
        for a, b in pairs:
            bm.edges.get((bm.verts[a], bm.verts[b])).select_set(True)
    else:
        for face in bm.faces:
            face.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(me, destructive=False)
    assert options._snapshot(C)
    assert bpy.ops.ed.undo_push(message='019 connect fixture') == OK
    return state()


def state():
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    ids = {v: i for i, v in enumerate(bm.verts)}
    return dict(mode=tuple(C.tool_settings.mesh_select_mode),
                points=tuple((tuple(v.co), v.select) for v in bm.verts),
                edges=sorted((tuple(sorted(ids[v] for v in e.verts)), e.select) for e in bm.edges),
                faces=sorted((tuple(ids[v] for v in f.verts), f.select) for f in bm.faces),
                order=tuple(ids[v] for v in bm.select_history if v in ids))


def check_strip(data, ys):
    assert len(data['faces']) == 2 * (len(ys) + 1)
    assert len(data['edges']) == 7 + 5 * len(ys)
    assert all(len(ring) == 4 for ring, _ in data['faces'])
    if data['mode'][2]:
        assert all(selected for _, selected in data['faces'])
    else:
        assert sum(selected for _, selected in data['edges']) == 2 * len(ys)
    actual = sorted(tuple(round(a, 5) for a in p) for p, _ in data['points'])
    assert actual == [(x, y, 0.) for x in range(3) for y in (0., *ys, 1.)], actual


def command(key=COMMAND):
    return menu.run(C, 'command', key, menu.source_token(C))


def dialog(operation='SAVE', *, key='RET', via_menu=False, stale=None, **values):
    with view():
        note('open', operation=operation, key=key, via_menu=via_menu, stale=stale, params=values)
        before, previous = state(), saved()
        xy = dict(x=C.region.x+C.region.width//2, y=C.region.y+C.region.height//2)
        C.window.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from wait(3)
    with view():
        result = (command(COMMAND + '.options') if via_menu else
                  bpy.ops.mesh.axismeld_connect_options('INVOKE_DEFAULT', True, operation=operation, **values))
        assert result == {'RUNNING_MODAL'}, result
    yield from wait()
    with view():
        assert state() == before and saved() == previous
        if stale == 'session':
            options._vertex.remember(method='PAIRS')
        elif stale == 'history':
            bm = bmesh.from_edit_mesh(C.edit_object.data)
            verts = list(bm.select_history)
            assert len(verts) == 2
            bm.select_history.clear()
            for v in reversed(verts):
                bm.select_history.add(v)
            del bm, verts, v
        elif stale == 'geometry':
            bm = bmesh.from_edit_mesh(C.edit_object.data)
            next(iter(bm.verts)).co.z += .125
            bmesh.update_edit_mesh(C.edit_object.data, destructive=False)
            del bm
        expect, previous = state(), saved()
        for action in ('PRESS', 'RELEASE'):
            C.window.event_simulate(type=key, value=action, **xy)
    yield from wait(10)
    with view():
        note('closed', saved=saved(), edges=len(state()['edges']))
        if key == 'ESC' or stale:
            assert saved() == previous and state() == expect
        if operation != 'APPLY':
            assert state() == expect


def history(before, after):
    expected = saved()
    for name, target in (('undo', before), ('redo', after)):
        with view():
            note(name)
            assert getattr(bpy.ops.ed, name)() == OK
        yield from wait(8)
        with view():
            actual = state()
            assert actual == target, (name, [k for k in target if actual[k] != target[k]])
            assert saved() == expected


def run():
    with view():
        options._vertex.reset()
        options._strip.reset()
    if group == 'vertex':
        with view():
            before = seed('VERT')
            assert adapter.resolve(C, COMMAND).operator == 'mesh.vert_connect_path'
        yield from dialog(method='PAIRS')
        with view():
            assert saved() == ({'method': 'PAIRS'}, None)
            assert adapter.resolve(C, COMMAND).operator == 'mesh.vert_connect'
            assert command() == OK
            after = state()
            assert (len(after['edges']), len(after['faces'])) == (8, 3)
            assert (0, 4) in [pair for pair, _ in after['edges']]
        yield from history(before, after)
        with view():
            before = seed('VERT', cross=True)
            assert not adapter.available(C, COMMAND)[0]
            assert adapter.available(C, COMMAND + '.options')[0]
        yield from dialog('APPLY', method='PATH')
        with view():
            assert saved() == ({'method': 'PATH'}, None)
            assert adapter.resolve(C, COMMAND).operator == 'mesh.vert_connect_path'
            after = state()
            assert (len(after['points']), len(after['edges']), len(after['faces'])) == (7, 10, 4), after
        yield from history(before, after)
    elif group == 'strip':
        with view():
            before = seed('EDGE')
            assert options.saved_call(C) is None
        yield from dialog(**STRIP)
        with view():
            assert saved() == (None, STRIP)
            assert dict(adapter.resolve(C, COMMAND).kwargs) == STRIP
        yield from dialog('APPLY', via_menu=True)
        with view():
            after = state()
            check_strip(after, (.3125, .4375))
        yield from history(before, after)
        with view():
            before = seed('FACE')
            assert dict(adapter.resolve(C, 'mesh.connect_components').kwargs) == STRIP
            assert command() == OK
            after = state()
            check_strip(after, (.3125, .4375))
        yield from history(before, after)
        with view():
            before = seed('EDGE')
        yield from dialog('APPLY', cuts=1, slide=.25, pinch=2.)
        with view():
            assert saved() == (None, dict(cuts=1, slide=.25, pinch=0.))
            after = state()
            check_strip(after, (.25,))
        yield from history(before, after)
    elif group == 'stale':
        with view():
            seed('VERT')
            assert bpy.ops.mesh.axismeld_connect_options('EXEC_DEFAULT', True) == {'CANCELLED'}
        yield from dialog('APPLY', method='PAIRS', key='ESC')
        for change in ('history', 'geometry', 'session'):
            yield from dialog('APPLY', stale=change, method='PATH')
        with view():
            assert saved() == ({'method': 'PAIRS'}, None)
    elif group == 'invalid':
        with view():
            seed('VERT')
        yield from dialog(method='PATH')
        with view():
            before = seed('VERT', cross=True)
        yield from dialog('APPLY', method='PAIRS')
        with view():
            assert state() == before and saved() == ({'method': 'PATH'}, None)
            seed('EDGE')
        yield from dialog(**STRIP)
        with view():
            before = seed('EDGE', invalid=True)
        yield from dialog('APPLY', cuts=3)
        with view():
            assert state() == before and saved() == ({'method': 'PATH'}, STRIP)
    elif group == 'reset':
        with view():
            initial = seed('VERT')
            bm = bmesh.from_edit_mesh(C.edit_object.data)
            next(iter(bm.verts)).co.x += .125
            bmesh.update_edit_mesh(C.edit_object.data, destructive=False)
            del bm
            assert bpy.ops.ed.undo_push(message='Before non-editing connect options') == OK
            marker = state()
            assert marker != initial
        yield from dialog(method='PATH')
        yield from dialog('RESET')
        with view():
            assert state() == marker and saved() == (None, None)
        # No intermediate settings-only step should intercept either direction.
        yield from history(initial, marker)
        yield from dialog(method='PAIRS')
        with view():
            seed('FACE')
        yield from dialog(**STRIP)
        with view():
            before = seed('VERT')
        yield from dialog('RESET')
        with view():
            assert saved() == (None, STRIP)
            assert adapter.resolve(C, COMMAND).operator == 'mesh.vert_connect_path'
            assert adapter.resolve(C, 'mesh.connect_pairs').operator == 'mesh.vert_connect'
            assert options.saved_call(C) is None
            assert state() == before
            before = seed('EDGE')
        yield from dialog('RESET')
        with view():
            assert saved() == (None, None)
            assert dict(adapter.resolve(C, COMMAND).kwargs) == {'cuts': 1}
            assert command() == OK
            after = state()
            check_strip(after, (.5,))
        yield from history(before, after)


def save():
    report['remaining'] = [g for g in report['selected'] if g not in report['completed']]
    (OUT / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')


def suite():
    global group
    print('CONNECT019_OUTPUT', OUT, flush=True)
    assert '--enable-event-simulate' in sys.argv
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not C.window_manager.windows[0].workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == OK
        yield from wait(24)
    for group in report['selected']:
        note('start')
        yield from run()
        note('pass')
        report['completed'].append(group)
        save()
    report['passed'] = True
    save()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        print('AXISMELD_019_CONNECT_PASS', flush=True)
        bpy.ops.wm.quit_blender()
    except Exception:
        report.update(failed=group, error=traceback.format_exc())
        note('failure', error=report['error'])
        save()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_015_keys import ART, view, wait
    OUT = Path(tempfile.mkdtemp(prefix='connect019-', dir=ART))
    selected = os.environ.get('AXISMELD_019_CONNECT_CASES', ','.join(CASES)).split(',')
    assert selected and set(selected) <= set(CASES) and len(set(selected)) == len(selected)
    group = 'startup'
    report = dict(selected=selected, completed=[], passed=False)
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.)
