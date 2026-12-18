# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shift handle actions and temporary backtick Move in isolated viewports."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
TOOLS = {'w': 'builtin.move', 'e': 'builtin.rotate', 'r': 'builtin.scale', 'q': 'builtin.select_box'}
DRAG = 'AXISMELD_OT_shift_drag'
GESTURE = 'initial press preview cancel second-press second-preview commit undo redo'
STAGES = {k: GESTURE for k in ('w', 'e', 'r', 'extrude')}
STAGES.update(flat='initial press preview rejected',
              tweak='visible held restored initial preview cancel held-drag released-drag commit undo visible-again')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--only', action='append', choices=STAGES)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    tests = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(tests))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    wanted = list(dict.fromkeys(args.only or STAGES))
    result = dict(requested=wanted, hashes={}, cases={}, passed=False)
    try:
        for path in (exe, SCRIPT, tests / 'axismeld_panel_isolate_window.py',
                     tests / 'axismeld_monitor_runner.py', tests / 'axismeld_test_environment.py'):
            with path.open('rb') as stream:
                result['hashes'][path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
        for case in wanted:
            out = root / case
            out.mkdir()
            log = out / 'events.log'
            cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
                   '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
                   '--python', str(SCRIPT), '--', str(tests), case, 'filtered']
            row = result['cases'][case] = {'passed': False}
            row.update(run_private(cmd, isolated_environment(out), log, timeout=135))
            data = log.read_bytes()
            sys.stdout.buffer.write(data[-1500:])
            sys.stdout.flush()
            states = out / 'states.jsonl'
            row['stages'] = ([json.loads(s)['stage'] for s in states.read_text('utf8').splitlines()]
                             if states.is_file() else [])
            row['passed'] = (row['returncode'] == row['foreground'] == 0 and row['samples'] > 0
                             and row['stages'] == STAGES[case].split()
                             and ('WER_ACTION_OK ' + case).encode() in data
                             and not any(tag in data for tag in (b'Traceback', b'Not freed memory blocks',
                                                                 b'ERROR runtime property'))
                             and data.rstrip().endswith(b'Blender quit'))
            if not row['passed']:
                raise SystemExit('Failed ' + case)
        result['passed'] = True
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')


def event(key, value='PRESS', **mods):
    if len(key) == 1 and value == 'PRESS' and not mods:
        mods['unicode'] = key.lower()
    C.window.event_simulate(type=key, value=value, x=pos[0], y=pos[1], **mods)


def tap(key, **mods):
    event(key, **mods)
    event(key, 'RELEASE', **mods)
    yield from panel.settle(10)


def move(x, y, *, shift=False, delay=3, **mods):
    pos[:] = round(x), round(y)
    r = C.region
    assert r.x < pos[0] < r.x+r.width and r.y < pos[1] < r.y+r.height, pos
    event('MOUSEMOVE', 'NOTHING', shift=shift, **mods)
    yield from panel.settle(delay)


def handle(tool):
    # Face +X has center (1,0,0), top face has center (0,0,1). Top orthographic projection.
    x, y = panel.project(C.area, (1 if case == 'extrude' else 0, 0))
    scale = C.preferences.system.ui_scale
    for radius in range(21, 162, 3):
        offset = radius*scale*(.707107 if tool == 'e' else 1)
        yield from move(C.region.x+x+offset, C.region.y+y+(offset if tool == 'e' else 0))
        if bpy.ops.axismeld.axis_select.poll():
            return
    raise AssertionError((tool, 'no live axis', pos))


def current():
    return C.workspace.tools.from_space_view3d_mode(C.mode).idname


def point(vec):
    return tuple(round(x, 5) for x in vec)


def geometry(mesh):
    if not mesh.is_editmode:
        return (sorted(point(v.co) for v in mesh.vertices), sorted(tuple(e.vertices) for e in mesh.edges),
                sorted(tuple(f.vertices) for f in mesh.polygons))
    bm = bmesh.from_edit_mesh(mesh)
    artist = bm.faces.layers.int['Artist']
    face = lambda f: sorted(point(v.co) for v in f.verts)
    return dict(counts=[len(bm.verts), len(bm.edges), len(bm.faces)],
                verts=sorted((point(v.co), v.select, v.hide) for v in bm.verts),
                edges=sorted((sorted(point(v.co) for v in e.verts), e.select, e.hide) for e in bm.edges),
                faces=sorted((face(f), f.select, f.hide, f[artist]) for f in bm.faces),
                active=face(bm.faces.active) if bm.faces.active else None,
                history=[face(f) for f in bm.select_history if isinstance(f, bmesh.types.BMFace)],
                closed=all(e.is_manifold and e.is_contiguous for e in bm.edges),
                min_area=round(min(f.calc_area() for f in bm.faces), 6))


def record(stage, owner=None, *, shot=False):
    objects = {o.name: dict(mesh=o.data.name, users=o.data.users, geo=geometry(o.data),
                            loc=point(o.location), rot=point(o.rotation_euler), size=point(o.scale))
               for o in C.scene.objects if o.type == 'MESH'}
    wm = C.window_manager
    state = dict(objects=objects, meshes=sorted(m.name for m in bpy.data.meshes),
                 active=C.active_object.name, selection=sorted(o.name for o in C.selected_objects),
                 mode=C.mode, tool=current())
    flags = [wm.axismeld_shift_duplicate, wm.axismeld_shift_extrude, wm.axismeld_tweak]
    owners = [o.bl_idname for o in C.window.modal_operators]
    evidence = dict(stage=stage, pos=pos, owners=owners, flags=flags, state=state,
                    id_pairs=[(o.session_uid, o.data.session_uid) for o in C.scene.objects if o.type == 'MESH'])
    with (panel.ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(evidence, allow_nan=False), file=f)
    if shot:
        assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / (stage + '.png'))) == {'FINISHED'}
    assert owners == ([owner] if owner else []), (stage, owners)
    assert flags == [case in ('w','e','r'), case in ('extrude','flat'), False], (stage, flags)
    assert C.space_data.show_gizmo
    return state


def check_change(before, after):
    name = before['active']
    src = before['objects'][name]
    assert before['tool'] == after['tool'] and before['mode'] == after['mode']
    if case in ('w', 'e', 'r'):
        assert after['objects'][name] == src
        other, = set(after['objects']) - {name}
        copy = after['objects'][other]
        assert after['selection'] == [other] and after['active'] == other
        assert copy['users'] == 1 and copy['mesh'] not in before['meshes']
        assert sorted(before['meshes'] + [copy['mesh']]) == after['meshes'] and copy['geo'] == src['geo']
        key, axis = {'w': ('loc', 0), 'e': ('rot', 2), 'r': ('size', 0)}[case]
        for prop in ('loc', 'rot', 'size'):
            for i in range(3):
                delta = abs(copy[prop][i] - src[prop][i])
                assert (delta > .001 if (prop, i) == (key, axis) else delta < .0001), (prop, i, delta)
    else:
        assert after['selection'] == [name] and after['active'] == name and before['meshes'] == after['meshes']
        g = after['objects'][name]['geo']
        assert g['counts'] == [12, 20, 10] and g['closed']
        cap, = [corners for corners, selected, hidden, tag in g['faces'] if selected and not hidden]
        assert len(cap) == 4
        if case == 'extrude':
            assert min(v[0] for v in cap) > 1.001 and g['min_area'] > 0
            assert all(old in g['faces'] for old in src['geo']['faces'] if not old[1])
            assert {v for v, _, _ in src['geo']['verts']} <= {v for v, _, _ in g['verts']}
            assert sorted(v[1:] for v in cap) == [(-1,-1), (-1,1), (1,-1), (1,1)]
            assert sum(not sel and any(v[0] > 1.001 for v in f) for f, sel, _, _ in g['faces']) == 4
        else:
            assert max(v[0] for v in cap) > 1.001 and all(v[2] == 1 for v in cap)


def shift(tool):
    assert bpy.ops.ed.undo_push(message='Before Shift gesture') == {'FINISHED'}
    before = record('initial')
    for cancel in ([False] if case == 'flat' else [True, False]):
        prefix = '' if cancel or case == 'flat' else 'second-'
        yield from handle(tool)
        assert bpy.ops.axismeld.shift_drag.poll()
        x, y = pos
        event('LEFT_SHIFT', shift=True)
        yield from panel.settle(2)
        event('LEFTMOUSE', shift=True)
        yield from panel.settle(3)
        assert record(prefix + 'press') == before
        for i in range(1, 10):
            yield from move(x+8*i, y+(-4*i if tool == 'e' else 0), shift=True, delay=1)
        yield from panel.settle()
        preview = record(prefix + 'preview', DRAG, shot=True)
        check_change(before, preview)
        if cancel:
            yield from tap('ESC', shift=True)
        event('LEFTMOUSE', 'RELEASE', shift=True)
        event('LEFT_SHIFT', 'RELEASE')
        yield from panel.settle(10)
        if cancel or case == 'flat':
            assert record('cancel' if cancel else 'rejected') == before
        else:
            committed = record('commit', shot=True)
            check_change(before, committed)
            assert committed == preview
            yield from tap('Z', ctrl=True)
            assert record('undo') == before
            yield from tap('Y', ctrl=True)
            assert record('redo') == committed


def tweak():
    yield from handle('w')
    x, y = pos
    visible = record('visible', shot=True)
    event('ACCENT_GRAVE')
    yield from panel.settle()
    yield from move(x+1, y)
    assert record('held', shot=True) == visible and not bpy.ops.axismeld.axis_select.poll()
    event('ACCENT_GRAVE', 'RELEASE')
    yield from panel.settle()
    yield from move(x, y)
    assert record('restored') == visible and bpy.ops.axismeld.axis_select.poll()
    yield from tap('Q')
    assert current() == TOOLS['q']
    assert bpy.ops.ed.undo_push(message='Temporary move') == {'FINISHED'}
    before = record('initial')
    name = before['active']
    for cancel in (True, False):
        yield from move(*center)
        event('ACCENT_GRAVE')
        yield from panel.settle(3)
        # Simulated mouse events must explicitly name the held non-modifier key.
        event('MIDDLEMOUSE', key_modifier='ACCENT_GRAVE')
        yield from panel.settle(2)
        for i in range(1, 7):
            yield from move(center[0]+10*i, center[1]+4*i, delay=1, key_modifier='ACCENT_GRAVE')
        yield from panel.settle()
        preview = record('preview' if cancel else 'held-drag', 'TRANSFORM_OT_translate')
        assert current() == TOOLS['q'] and preview['objects'][name]['loc'][0] > .01
        if cancel:
            yield from tap('ESC')
            event('MIDDLEMOUSE', 'RELEASE')
            event('ACCENT_GRAVE', 'RELEASE')
            yield from panel.settle()
            assert record('cancel') == before
        else:
            event('ACCENT_GRAVE', 'RELEASE')
            yield from move(center[0]+119, center[1]+44, delay=6)
            after = record('released-drag', 'TRANSFORM_OT_translate', shot=True)
            assert after['objects'][name]['loc'][0] > preview['objects'][name]['loc'][0]
            event('MIDDLEMOUSE', 'RELEASE')
            yield from panel.settle()
            assert record('commit') == after
            yield from tap('Z', ctrl=True)
            assert record('undo') == before
    yield from tap('W')
    yield from handle('w')
    assert record('visible-again') == visible


def prepare_face():
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.mesh.select_mode(type='FACE') == {'FINISHED'}
    bpy.ops.mesh.select_all(action='DESELECT')
    mesh = C.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    layer = bm.faces.layers.int.new('Artist')
    for index, f in enumerate(bm.faces):
        f[layer] = 100 + index
    axis = 0 if case == 'extrude' else 2
    face, = [f for f in bm.faces if f.normal[axis] > .99]
    face.select_set(True)
    bm.faces.active = face
    bm.select_history.clear()
    bm.select_history.add(face)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, destructive=False)


def suite():
    global center
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    wm = C.window_manager
    assert wm.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    assert not C.preferences.view.use_axismeld_blender_ui
    assert not (wm.axismeld_shift_duplicate or wm.axismeld_shift_extrude or wm.axismeld_tweak)
    obj, = [o for o in C.scene.objects if o.type == 'MESH']
    assert C.active_object == obj and list(C.selected_objects) == [obj] and obj.data.users == 1
    assert point(obj.location) == (0,0,0) and len(obj.data.vertices) == 8
    ts = C.tool_settings
    ts.use_snap = ts.use_keyframe_insert_auto = ts.use_transform_data_origin = False
    ts.use_mesh_automerge = ts.use_proportional_edit_objects = ts.use_proportional_edit = False
    ts.transform_pivot_point = 'MEDIAN_POINT'
    if case in ('extrude', 'flat'):
        prepare_face()
        wm.axismeld_shift_extrude = True
    elif case != 'tweak':
        wm.axismeld_shift_duplicate = True
    panel.configure(C.area)
    C.space_data.show_gizmo = C.space_data.show_gizmo_tool = True
    yield from panel.settle(12)
    center = (C.region.x+C.region.width//2, C.region.y+C.region.height//2)
    yield from move(*center)
    tool = case if case in TOOLS else 'w'
    yield from tap(tool.upper())
    assert current() == TOOLS[tool], current()
    if case == 'tweak':
        yield from tweak()
    else:
        yield from shift(tool)


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('WER_ACTION_OK', case, flush=True)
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
    tests, case, mode = sys.argv[-3:]
    sys.path.insert(0, tests)
    import axismeld_panel_isolate_window as panel
    C = bpy.context
    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    pos = [0, 0]
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.)
