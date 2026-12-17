# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Whole-object duplication from Mesh Edit Mode, with native undo in a private desktop."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

CASES = ('point', 'edge', 'face', 'multi', 'reject')


def launch():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blender', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    p.add_argument('--case', choices=(*CASES, 'all'), default='all')
    p.add_argument('--shortcut', action='store_true', help='Drive positive cases with real Ctrl+D events')
    args = p.parse_args()
    if sys.platform != 'win32' or (args.shortcut and args.case == 'reject'):
        p.error('Requires Windows. Rejection checks only apply to the explicit operator.')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    program = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(program.parent)
    root.mkdir(parents=True)
    env = isolated_environment(root)
    env['AXM_EDIT_CASE'] = args.case
    env['AXM_EDIT_SHORTCUT'] = str(int(args.shortcut))
    script = Path(__file__).resolve()
    cmd = [str(program), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1440', '900', '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    result = run_private(cmd, env, log, timeout=150)
    text = log.read_bytes()
    with program.open('rb') as stream:
        binary = hashlib.file_digest(stream, 'sha256').hexdigest()
    cases = CASES if args.case == 'all' else (args.case,)
    passed = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and all(('EDIT_OBJECT_OK ' + case).encode() in text for case in cases)
              and b'Traceback' not in text and b'Not freed memory blocks' not in text
              and text.rstrip().endswith(b'Blender quit'))
    result.update(binary=binary, script=hashlib.sha256(script.read_bytes()).hexdigest(),
                  cases=cases, shortcut=args.shortcut, passed=passed)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(text[-3500:])
    if not passed:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bmesh
import bpy
from bl_ui import space_axismeld_layout as layout

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
CASE = os.environ['AXM_EDIT_CASE']
SHORTCUT = os.environ['AXM_EDIT_SHORTCUT'] == '1'
PRESET = 'AxisMeld_Maya_2026'


def settle(n=4):
    for _ in range(n):
        yield


def state(obj):
    data = obj.data
    record = dict(source=obj.get('fixture'), parent=obj.parent.name if obj.parent else None,
                  location=tuple(obj.location), mesh=data.name, users=data.users, mode=obj.mode)
    if obj.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(data)
        indices = {v: i for i, v in enumerate(bm.verts)}
        verts = list(indices)
        edges = [tuple(sorted(indices[v] for v in e.verts)) for e in bm.edges]
        faces = [tuple(indices[v] for v in f.verts) for f in bm.faces]
        elements = (verts, list(bm.edges), list(bm.faces))
        record.update(selected=[[i for i, e in enumerate(seq) if e.select] for seq in elements],
                      history=[(type(e).__name__, e.index) for e in bm.select_history],
                      active=bm.faces.active.index if bm.faces.active else None)
    else:
        verts = data.vertices
        edges = [tuple(sorted(e.vertices)) for e in data.edges]
        faces = [tuple(f.vertices) for f in data.polygons]
    record.update(coords=[tuple(v.co) for v in verts], edges=sorted(edges), faces=faces)
    return record


def read(case, step):
    C.view_layer.update()
    tool = C.workspace.tools.from_space_view3d_mode(C.mode, create=False)
    result = dict(mode=C.mode, active=C.active_object.name, tool=tool.idname if tool else None,
                  mask=tuple(C.tool_settings.mesh_select_mode), editing=sorted(o.name for o in C.objects_in_mode),
                  selected=sorted(o.name for o in C.selected_objects),
                  meshes={o.name: state(o) for o in C.scene.objects if o.type == 'MESH'})
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(case=case, step=step, **result)), file=stream)
    print('CHECK', case, step, result['active'], result['editing'], list(result['meshes']), flush=True)
    return result


def reject(case, label):
    before = read(case, label)
    op = bpy.ops.object.axismeld_duplicate_from_edit
    status = op('EXEC_DEFAULT', True) if op.poll() else {'POLL_REFUSED'}
    print('REJECT', label, status, flush=True)
    assert status in ({'CANCELLED'}, {'POLL_REFUSED'})
    yield from settle()
    assert read(case, label + '-after') == before


def setup(case):
    assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
    names = [case + 'Panel']
    if case == 'multi':
        names += ['Child', 'NoComponents', 'Outside']
    for i, name in enumerate(names):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(x, y, 0) for y in (0, 1) for x in range(5)], [],
                         [(x, x+1, x+6, x+5) for x in range(4)])
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        C.scene.collection.objects.link(obj)
        obj['fixture'] = name
        if i:
            obj.parent = C.scene.objects[names[0]]
            obj.location.y = 2 * i
        C.view_layer.update()
        obj.select_set(name != 'Outside')
    C.view_layer.objects.active = C.scene.objects[names[0]]
    C.view_layer.update()
    assert bpy.ops.ed.undo_push(message='Object fixture') == {'FINISHED'}
    if case == 'reject':
        yield from reject(case, 'object-mode')
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    domain = {'edge': 1, 'face': 2, 'multi': 2}.get(case, 0)
    C.tool_settings.mesh_select_mode = tuple(i == domain for i in range(3))
    for i, name in enumerate(names):
        if name == 'Outside':
            continue
        mesh = C.scene.objects[name].data
        bm = bmesh.from_edit_mesh(mesh)
        bm.select_mode = {('VERT', 'EDGE', 'FACE')[domain]}
        bm.select_history.clear()
        bm.faces.active = None
        # Never leave edit mode to flush these changes before the duplicate.
        bm.verts.ensure_lookup_table()
        bm.verts[8].co.z = (i + 1) * 0.25
        if case == 'face':
            bm.verts.new((7, 2, 0.5))
        for seq in (bm.verts, bm.edges, bm.faces):
            seq.index_update()
        if case != 'reject' and name != 'NoComponents':
            elem = list((bm.verts, bm.edges, bm.faces)[domain])[1]
            elem.select_set(True)
            bm.select_flush_mode()
            bm.select_history.add(elem)
            if domain == 2:
                bm.faces.active = elem
        bm.normal_update()
        bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=case == 'face')
    assert bpy.ops.ed.undo_push(message='Prepared original components') == {'FINISHED'}
    yield from settle()


def duplicate():
    if SHORTCUT:
        r = C.region
        xy = dict(x=r.x + r.width // 2, y=r.y + r.height // 2)
        C.window.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
        yield from settle()
        for key, value in (('LEFT_CTRL', 'PRESS'), ('D', 'PRESS'), ('D', 'RELEASE'), ('LEFT_CTRL', 'RELEASE')):
            C.window.event_simulate(type=key, value=value, ctrl=(key, value) != ('LEFT_CTRL', 'RELEASE'), **xy)
    else:
        assert bpy.ops.object.axismeld_duplicate_from_edit('EXEC_DEFAULT', True) == {'FINISHED'}
    yield from settle(9)


def check_duplicate(before, after, targets):
    old, new = before['meshes'], after['meshes']
    assert dict(after, meshes={n: new[n] for n in old}) == before
    added = new.keys() - old.keys()
    copies = {new[n]['source']: n for n in added}
    assert len(added) == len(targets) and copies.keys() == targets
    for source, name in copies.items():
        original = old[source]
        copy = new[name]
        assert copy['mode'] == 'OBJECT' and copy['users'] == 1
        assert copy['mesh'] != original['mesh'] and original['users'] == 1
        assert copy['parent'] == copies.get(original['parent'])
        for field in ('location', 'coords', 'edges', 'faces'):
            assert copy[field] == original[field], (name, field)


def move(case, label, before, dz):
    expected = deepcopy(before)
    for name in before['editing']:
        obj = expected['meshes'][name]
        for i in obj['selected'][0]:
            x, y, z = obj['coords'][i]
            obj['coords'][i] = (x, y, z + dz)
    assert expected != before
    assert bpy.ops.transform.translate('EXEC_DEFAULT', True, value=(0, 0, dz),
                                       orient_type='GLOBAL', use_proportional_edit=False) == {'FINISHED'}
    yield from settle()
    assert read(case, label) == expected


def history(case, label, expected, redo=False):
    assert (bpy.ops.ed.redo if redo else bpy.ops.ed.undo)() == {'FINISHED'}
    yield from settle()
    assert read(case, label) == expected, label


def exercise(case):
    yield from setup(case)
    if case == 'reject':
        yield from reject(case, 'empty')
        return
    before = read(case, 'prepared')
    targets = {case + 'Panel'}
    if case == 'multi':
        targets.add('Child')
        assert set(before['editing']) == targets | {'NoComponents'}
        assert not any(before['meshes']['NoComponents']['selected'])
    else:
        assert before['editing'] == [case + 'Panel']
    assert before['mode'] == 'EDIT_MESH' and before['active'] == case + 'Panel'
    domain = {'edge': 1, 'face': 2, 'multi': 2}.get(case, 0)
    assert before['mask'] == tuple(i == domain for i in range(3))
    for name in targets:
        item = before['meshes'][name]
        assert item['selected'][domain] == [1]
        assert item['history'] == [(('BMVert', 'BMEdge', 'BMFace')[domain], 1)]
        assert item['active'] == (1 if domain == 2 else None)
        assert len(item['edges']) == 13 and len(item['faces']) == 4
        assert item['coords'][8][2] != 0 and len(item['coords']) == 10 + (case == 'face')
    yield from duplicate()
    after = read(case, 'copy')
    check_duplicate(before, after, targets)
    yield from history(case, 'undo-copy', before)
    yield from history(case, 'redo-copy', after, redo=True)
    yield from move(case, 'move', after, 1)
    yield from history(case, 'undo-move', after)
    yield from history(case, 'undo-copy-again', before)
    yield from move(case, 'branch', before, -1)
    assert not bpy.ops.ed.redo.poll()


def suite():
    yield from settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(PRESET, 'keyconfig'))
    C.window.workspace['axismeld_maya_layout'] = 1
    yield from settle(10)
    assert layout.is_maya_panel(C)
    for case in CASES if CASE == 'all' else (CASE,):
        yield from exercise(case)
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        yield from settle()
        print('EDIT_OBJECT_OK', case, flush=True)


steps = suite()


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.6)
