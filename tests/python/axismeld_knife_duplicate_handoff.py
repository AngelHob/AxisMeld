# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya keymap: hand off a live bent Knife stroke directly to whole-object Ctrl+D."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()


def stages(control, repeat, escape, extend=False):
    start = ['initial', 'preview']
    if control:
        return start + ['control-Q', 'duplicate', 'undo-copy', 'undo-cut', 'redo-cut', 'redo-copy']
    copied = ['duplicate', 'duplicate-2'] if repeat else ['duplicate']
    if escape:
        return start + copied + ['escape', 'undo-escape', 'redo-escape']
    return start + copied + (['point4', 'point5', 'continued'] if extend else []) + [
        'finish-Q', 'undo-both', 'redo-both']


MESH = ((-2, -2), (2, -2), (2, 2), (-2, 2), (2.4, -.5), (3.3, -.5), (2.4, .5))
HITS = ((-2, 0), (0, .55), (2, 0))
FRAME = ((0, 1, 2, 3), (4, 5, 6))
CUT = ((0, 1, 9, 8, 7), (2, 3, 7, 8, 9), (4, 5, 6))
MORE = ((.65, -.5), (-.7, -2))
EXTENDED = ((0, 11, 10, 9, 8, 7), (11, 1, 9, 10), (2, 3, 7, 8, 9), (4, 5, 6))
KNIFE = 'MESH_OT_knife_tool'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', default=SCRIPT.parent, type=Path)
    parser.add_argument('--control', action='store_true', help='Explicit Q before Ctrl+D, not direct handoff')
    parser.add_argument('--cut-face', action='store_true', help='Select the quad being cut instead of the triangle')
    parser.add_argument('--repeat', action='store_true', help='Press Ctrl+D twice during the same stroke')
    parser.add_argument('--escape', action='store_true', help='Esc cancels the stroke and retains the copies')
    parser.add_argument('--continue-cut', action='store_true', help='Click twice more after Ctrl+D')
    args = parser.parse_args()
    if args.control and (args.escape or args.repeat):
        parser.error('--control cannot be combined with --escape or --repeat')
    if args.continue_cut and (args.control or args.escape):
        parser.error('--continue-cut requires Ctrl+D followed by Q')
    args.clear_after = not (args.control or args.escape)
    if sys.platform != 'win32' or not __debug__:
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
    result = dict(binary=digest(exe), script=digest(SCRIPT), helper=digest(helper), control=args.control,
                  cutFace=args.cut_face, repeat=args.repeat, escape=args.escape, clearAfter=args.clear_after,
                  continueCut=args.continue_cut, observed=False, passed=False)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1', '--python', str(SCRIPT),
           '--', str(helper), str(int(args.control)), str(int(args.cut_face)), str(int(args.repeat)),
           str(int(args.escape)), str(int(args.clear_after)), str(int(args.continue_cut)), 'filtered']
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=120))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2400:])
        ok = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and b'KNIFE_DUPLICATE_OK' in data and b'Traceback' not in data
              and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
        trace = root / 'states.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['stages'] = [r['stage'] for r in rows]
        required = stages(args.control, args.repeat, args.escape, args.continue_cut)
        result['observed'] = (ok and result['stages'] == required and result['binary'] == digest(exe)
                              and result['script'] == digest(SCRIPT) and result['helper'] == digest(helper))
        result['passed'] = result['observed']
        if args.cut_face and 'finish-Q' in result['stages']:
            row = rows[result['stages'].index('finish-Q')]
            result['selectedAfterQ'] = row['meshes'][row['active']]['selection'][2]
            result['mayaHover01SelectionAfterQ'] = []
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['observed']:
        raise SystemExit(1)


def cycle(ring):
    return min(ring[i:] + ring[:i] for i in range(len(ring)))


def proof(mesh, cut, *, cut_face=False, extend=False, clear=False):
    points = MESH + HITS + (MORE if extend else ()) if cut else MESH
    expected = (EXTENDED if extend else CUT) if cut else FRAME
    assert len(mesh['points']) == len(points)
    labels = []
    for x, y, z in mesh['points']:
        matches = [i for i, (u, v) in enumerate(points) if (x-u)**2 + (y-v)**2 + z*z < .025**2]
        assert len(matches) == 1, (x, y, z)
        labels.append(matches[0])
    assert len(set(labels)) == len(points)
    faces = sorted(cycle(tuple(labels[v] for v in f)) for f in mesh['faces'])
    assert faces == sorted(cycle(f) for f in expected), faces
    edges = {tuple(sorted((a, b))) for f in expected for a, b in zip(f, f[1:] + f[:1])}
    assert sorted(tuple(sorted((labels[a], labels[b]))) for a, b in mesh['edges']) == sorted(edges)
    if 'selection' in mesh:
        verts, lines, polys = mesh['selection']
        selected = () if clear else (expected[:-1] if cut_face else expected[-1:])
        selected_edges = {tuple(sorted(pair)) for f in selected for pair in zip(f, f[1:] + f[:1])}
        assert sorted(labels[i] for i in verts) == sorted({v for f in selected for v in f})
        assert sorted(tuple(sorted(labels[j] for j in mesh['edges'][i])) for i in lines) == sorted(selected_edges)
        assert sorted(cycle(tuple(labels[j] for j in mesh['faces'][i])) for i in polys) == sorted(map(cycle, selected))
        assert not mesh['hidden']


def snapshot(obj):
    data = obj.data
    result = dict(name=obj.name, mesh=data.name, mode=obj.mode, selected=obj.select_get(), users=data.users,
                  location=list(obj.location))
    if obj.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(data)
        groups = (list(bm.verts), list(bm.edges), list(bm.faces))
        ids = {item: (d, i) for d, seq in enumerate(groups) for i, item in enumerate(seq)}
        result.update(points=[list(v.co) for v in groups[0]],
                      edges=[sorted(ids[v][1] for v in e.verts) for e in groups[1]],
                      faces=[[ids[v][1] for v in f.verts] for f in groups[2]],
                      selection=[[i for i, e in enumerate(seq) if e.select] for seq in groups],
                      history=[ids[e] for e in bm.select_history], active=ids.get(bm.faces.active),
                      hidden=[key for e, key in ids.items() if e.hide])
    else:
        result.update(points=[list(v.co) for v in data.vertices],
                      edges=[sorted(e.vertices) for e in data.edges], faces=[list(f.vertices) for f in data.polygons])
    return result


def record(stage):
    C.view_layer.update()
    tool = C.workspace.tools.from_space_view3d_mode(C.mode, create=False)
    row = dict(stage=stage, mode=C.mode, active=C.active_object.name if C.active_object else None,
               mask=list(C.tool_settings.mesh_select_mode), tool=tool.idname if tool else None,
               modal=[op.bl_idname for op in C.window.modal_operators],
               last=[op.bl_idname for op in list(C.window_manager.operators)[-5:]],
               ids={o.name: (o.session_uid, o.data.session_uid) for o in C.scene.objects if o.type == 'MESH'},
               meshes={o.name: snapshot(o) for o in C.scene.objects if o.type == 'MESH'})
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(row), file=stream)
    print('STAGE', stage, row['tool'], row['modal'], row['last'], list(row['meshes']), flush=True)
    return row


def validate(row, original, *, cut=False, copies=0, live=False):
    assert row['mode'] == 'EDIT_MESH' and row['mask'] == [False, False, True] and row['active'] == original
    if row['stage'] == 'escape':
        assert row['modal'] in ([], [KNIFE]), row['modal']
    else:
        assert row['modal'] == ([KNIFE] if live else []), row['modal']
    if live or row['stage'] == 'escape':
        assert row['tool'] == 'builtin.knife'
    if row['stage'] in {'finish-Q', 'control-Q'}:
        assert row['tool'] == 'builtin.select_box'
    meshes = row['meshes']
    assert len(meshes) == 1 + copies, 'Expected a separate object, not in-place components'
    assert len({o['mesh'] for o in meshes.values()}) == len(meshes)
    source = meshes[original]
    assert source['selected'] and source['mode'] == 'EDIT' and source['users'] == 1
    proof(source, cut, cut_face=CUT_FACE, extend=CONTINUE_CUT, clear=cut and CLEAR_AFTER)
    if cut and CLEAR_AFTER:
        assert not source['history'] and source['active'] is None, 'Stale component target after Q'
    for name, other in meshes.items():
        if name == original:
            continue
        assert not other['selected'] and other['mode'] == 'OBJECT' and other['users'] == 1
        assert other['location'] == source['location']
        proof(other, cut and CONTROL)
    return meshes


def prepare(area, *, cut_face=False):
    obj = C.active_object
    assert obj and obj.type == 'MESH' and obj.mode == 'OBJECT'
    obj.data.clear_geometry()
    obj.data.from_pydata([(x, y, 0) for x, y in MESH], [], FRAME)
    obj.data.update()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.mesh.select_mode(type='FACE') == {'FINISHED'}
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(obj.data)
    face, = [f for f in bm.faces if len(f.verts) == (4 if cut_face else 3)]
    face.select_set(True)
    bm.faces.active = face
    bm.select_history.clear()
    bm.select_history.add(face)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(obj.data, destructive=False)
    assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    panel.configure(area)
    return obj.name


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    win, area = C.window, C.area
    name = prepare(area, cut_face=CUT_FACE)
    yield from panel.settle(12)
    point = [0, 0]

    def event(key, value='PRESS', **kw):
        win.event_simulate(type=key, value=value, x=point[0], y=point[1], **kw)

    def move(xy):
        region = panel.region(area)
        x, y = panel.project(area, xy)
        assert 20 < x < region.width - 20 and 20 < y < region.height - 20
        point[:] = x + region.x, y + region.y
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)

    def tap(key, ctrl=True, shift=False):
        print('INPUT', key, ctrl, shift, point, flush=True)
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        event(key, ctrl=ctrl, shift=shift, **({} if ctrl else dict(unicode=key.lower())))
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(10)

    initial = record('initial')
    start = validate(initial, name)
    assert bpy.ops.ed.undo_push(message='Before knife and duplicate') == {'FINISHED'}
    yield from move(HITS[0])
    yield from tap('X', shift=True)
    assert C.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.knife'
    def click(xy):
        yield from move(xy)
        event('LEFTMOUSE')
        yield from panel.settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(4)
        assert [op.bl_idname for op in win.modal_operators] == [KNIFE]
    for xy in HITS:
        yield from click(xy)
    yield from move((0, -2))
    preview = record('preview')
    assert validate(preview, name, live=True) == start
    assert initial['ids'] == preview['ids']
    assert bpy.ops.screen.screenshot(filepath=str(ROOT / 'preview.png')) == {'FINISHED'}
    if CONTROL:
        yield from tap('Q', ctrl=False)
        control = validate(record('control-Q'), name, cut=True)
    for km in C.window_manager.keyconfigs.user.keymaps:
        for kmi in km.keymap_items:
            if kmi.active and kmi.type == 'D' and kmi.ctrl and not (kmi.shift or kmi.alt or kmi.oskey):
                print('CTRL_D_BINDING', km.name, kmi.idname, getattr(kmi.properties, 'command', ''),
                      getattr(kmi.properties, 'axismeld_tool_target', None), flush=True)
    old = control if CONTROL else start
    identities = initial['ids']
    count = 2 if REPEAT else 1
    for index in range(count):
        yield from tap('D')
        stage = 'duplicate-2' if index else 'duplicate'
        row = record(stage)
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (stage + '.png'))) == {'FINISHED'}
        copied = validate(row, name, cut=CONTROL, copies=index + 1, live=not CONTROL)
        assert all(copied.get(k) == v for k, v in old.items()), 'Previous geometry or selection changed'
        assert all(row['ids'].get(k) == v for k, v in identities.items()), 'Existing object replaced'
        old, identities = copied, row['ids']
    if CONTINUE_CUT:
        for index, xy in enumerate(MORE, 4):
            yield from click(xy)
            row = record('point' + str(index))
            assert validate(row, name, copies=count, live=True) == copied
            assert row['ids'] == identities
        yield from move((-1.4, 2))
        row = record('continued')
        assert validate(row, name, copies=count, live=True) == copied
        assert row['ids'] == identities
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / 'continued.png')) == {'FINISHED'}
    if ESCAPE:
        event('ESC')
        event('ESC', 'RELEASE')
        yield from panel.settle(10)
        row = record('escape')
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / 'escape.png')) == {'FINISHED'}
        assert validate(row, name, copies=count) == copied and row['ids'] == identities
        history = [('Z', 'undo-escape', start, False, 0), ('Y', 'redo-escape', copied, False, count)]
    elif CONTROL:
        history = [('Z', 'undo-copy', control, True, 0), ('Z', 'undo-cut', start, False, 0),
                   ('Y', 'redo-cut', control, True, 0), ('Y', 'redo-copy', copied, True, 1)]
    else:
        yield from tap('Q', ctrl=False)
        row = record('finish-Q')
        final = validate(row, name, cut=True, copies=count)
        assert all(final[k] == copied[k] for k in copied if k != name), 'Q changed a duplicate'
        assert identities == row['ids'], 'Q replaced a mesh or object'
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / 'finish-Q.png')) == {'FINISHED'}
        history = [('Z', 'undo-both', start, False, 0), ('Y', 'redo-both', final, True, count)]
    for key, stage, expected, split, clones in history:
        yield from tap(key)
        assert validate(record(stage), name, cut=split, copies=clones) == expected, stage


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('KNIFE_DUPLICATE_OK', 'escape' if ESCAPE else 'control' if CONTROL else 'direct', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bmesh
    import bpy

    helper, control, face, repeat, escape, clear, extend, mode = sys.argv[-8:]
    sys.path.insert(0, str(Path(helper).parent))
    import axismeld_panel_isolate_window as panel

    C, ROOT = bpy.context, panel.ROOT
    CONTROL, CUT_FACE, REPEAT, ESCAPE = (bool(int(x)) for x in (control, face, repeat, escape))
    CLEAR_AFTER, CONTINUE_CUT = bool(int(clear)), bool(int(extend))
    assert Path(panel.__file__).resolve() == Path(helper) and not bpy.app.timers.is_registered(panel.tick)
    assert mode == 'filtered' and not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
