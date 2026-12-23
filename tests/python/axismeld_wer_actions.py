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
DRAG = 'TRANSFORM_OT_axismeld_shift_drag'
GESTURE = 'initial press preview cancel second-press second-preview commit undo redo'
STAGES = {k: GESTURE for k in ('w', 'e', 'r', 'edge', 'plane', 'center')}
STAGES.update(extrude=GESTURE.replace('initial', 'initial click'),
              flat='initial press preview rejected',
              rotate_axis='drag tap locked commit',
              surface_input='slide after-x after-shift-x commit',
              disabled='object-before object-disabled mesh-before mesh-disabled',
              tweak='visible held restored initial preview cancel held-drag released-drag commit undo visible-again')
TILT = math.radians(20)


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
    # The +X face and the open edge both have their pivot at (1, 0, 0).
    x, y = panel.project(C.area, (int(C.mode == 'EDIT_MESH' and case != 'flat'), 0))
    scale = C.preferences.system.ui_scale
    if case == 'center':
        yield from move(C.region.x+x, C.region.y+y)
        assert bpy.ops.transform.axismeld_shift_drag.poll() and not bpy.ops.transform.axismeld_axis_select.poll()
        return
    if case == 'plane':
        # Scan the projected XY diagonal from outside, away from the center disk.
        for radius in range(80, 17, -3):
            offset = radius * scale
            yield from move(C.region.x+x+offset, C.region.y+y+offset*math.cos(TILT), delay=2)
            if bpy.ops.transform.axismeld_shift_drag.poll() and not bpy.ops.transform.axismeld_axis_select.poll():
                return
        raise AssertionError(('no XY plane handle', pos))
    for radius in range(21, 162, 3):
        offset = radius*scale*(.707107 if tool == 'e' else 1)
        yield from move(C.region.x+x+offset, C.region.y+y+(offset if tool == 'e' else 0))
        if bpy.ops.transform.axismeld_axis_select.poll():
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


def record(stage, owner=None, *, shot=False, switches=(True, True)):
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
    assert flags == [*switches, False], (stage, flags)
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
        if case == 'edge':
            assert g['counts'] == [6, 7, 2] and g['min_area'] > 0
            end, = [pair for pair, selected, hidden in g['edges'] if selected and not hidden]
            assert end[0][0] == end[1][0] > 1.001 and [v[1:] for v in end] == [(-1, 0), (1, 0)]
            assert src['geo']['faces'][0] in g['faces']
            assert sorted(end + [(1, -1, 0), (1, 1, 0)]) in [face for face, *_ in g['faces']]
            return
        assert g['counts'] == [12, 20, 10] and g['closed']
        cap, = [corners for corners, selected, hidden, tag in g['faces'] if selected and not hidden]
        assert len(cap) == 4
        if case != 'flat':
            assert min(v[0] for v in cap) > 1.001 and g['min_area'] > 0
            assert all(old in g['faces'] for old in src['geo']['faces'] if not old[1])
            assert {v for v, _, _ in src['geo']['verts']} <= {v for v, _, _ in g['verts']}
            # The tilted view separates XY motion from screen-plane motion.
            dx, dy, dz = (sum(v[i] for v in cap) / 4 for i in range(3))
            assert all(abs(v[0] - dx) < .0001 for v in cap)
            assert sorted((round(v[1] - dy, 4), round(v[2] - dz, 4)) for v in cap) == [
                (-1, -1), (-1, 1), (1, -1), (1, 1)]
            assert (dy > .001 if case in ('plane', 'center') else abs(dy) < .0001), cap
            assert abs(dz - (dy * math.tan(TILT) if case == 'center' else 0)) < .0001, cap
            assert sum(not sel and any(v[0] > 1.001 for v in f) for f, sel, _, _ in g['faces']) == 4
        else:
            assert max(v[0] for v in cap) > 1.001 and all(v[2] == 1 for v in cap)


def shift(tool):
    assert bpy.ops.ed.undo_push(message='Before Shift gesture') == {'FINISHED'}
    before = record('initial')
    if case == 'extrude':
        yield from handle(tool)
        event('LEFT_SHIFT', shift=True)
        yield from tap('LEFTMOUSE', shift=True)
        event('LEFT_SHIFT', 'RELEASE')
        yield from panel.settle()
        assert record('click') == before
    for cancel in ([False] if case == 'flat' else [True, False]):
        prefix = '' if cancel or case == 'flat' else 'second-'
        yield from handle(tool)
        assert bpy.ops.transform.axismeld_shift_drag.poll()
        x, y = pos
        event('LEFT_SHIFT', shift=True)
        yield from panel.settle(2)
        event('LEFTMOUSE', shift=True)
        yield from panel.settle(3)
        assert record(prefix + 'press') == before
        dy = 4 if case in ('plane', 'center') else -4 if tool == 'e' else 0
        for i in range(1, 10):
            yield from move(x+8*i, y+dy*i, shift=True, delay=1)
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
    assert record('held', shot=True) == visible and not bpy.ops.transform.axismeld_axis_select.poll()
    event('ACCENT_GRAVE', 'RELEASE')
    yield from panel.settle()
    yield from move(x, y)
    assert record('restored') == visible and bpy.ops.transform.axismeld_axis_select.poll()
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
    if case == 'edge':
        mesh = C.active_object.data
        mesh.clear_geometry()
        mesh.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)])
        mesh.update()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.mesh.select_mode(type='EDGE' if case == 'edge' else 'FACE') == {'FINISHED'}
    bpy.ops.mesh.select_all(action='DESELECT')
    mesh = C.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    layer = bm.faces.layers.int.new('Artist')
    for index, f in enumerate(bm.faces):
        f[layer] = 100 + index
    bm.select_history.clear()
    if case == 'edge':
        edge, = [e for e in bm.edges if all(v.co.x == 1 for v in e.verts)]
        edge.select_set(True)
        bm.select_history.add(edge)
    else:
        axis = 2 if case == 'flat' else 0
        face, = [f for f in bm.faces if f.normal[axis] > .99]
        face.select_set(True)
        bm.faces.active = face
        bm.select_history.add(face)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, destructive=False)


def disabled():
    from axismeld import transform_gestures as gestures
    for mode, command, flags in (('object', gestures.DUPLICATE, (False, True)),
                                 ('mesh', gestures.EXTRUDE, (True, False))):
        if mode == 'mesh':
            prepare_face()
            yield from panel.settle(10)
            yield from tap('W')
        assert current() == TOOLS['w']
        yield from handle('w')
        assert bpy.ops.transform.axismeld_shift_drag.poll()
        before = record(mode + '-before')
        assert gestures.run(C, command) == {'FINISHED'}
        yield from panel.settle()
        yield from handle('w')
        assert not bpy.ops.transform.axismeld_shift_drag.poll()
        x, y = pos
        event('LEFT_SHIFT', shift=True)
        event('LEFTMOUSE', shift=True)
        yield from panel.settle(3)
        for i in range(1, 7):
            yield from move(x+8*i, y, shift=True, delay=1)
        assert DRAG not in [o.bl_idname for o in C.window.modal_operators]
        assert len([o for o in C.scene.objects if o.type == 'MESH']) == 1
        if mode == 'mesh':
            assert geometry(C.edit_object.data)['counts'] == [8, 12, 6]
        yield from tap('ESC', shift=True)
        event('LEFTMOUSE', 'RELEASE', shift=True)
        event('LEFT_SHIFT', 'RELEASE')
        yield from panel.settle(10)
        assert record(mode + '-disabled', switches=flags) == before
        assert gestures.run(C, command) == {'FINISHED'}


def rotate_axis(obj):
    # Scan the live Z ring, then change its constraint with the mouse still down.
    owner = 'TRANSFORM_OT_rotate'
    yield from handle('e')
    x, y = pos
    event('LEFTMOUSE')
    yield from panel.settle(3)
    for i in range(1, 8):
        yield from move(x + 8 * i, y - 4 * i, delay=2)
    yield from panel.settle(8)
    record('drag', owner, shot=True)
    before = obj.matrix_world.to_quaternion()
    assert before.angle > .001 and abs(before.axis.z) > .999, before
    yield from tap('X')
    record('tap', owner, shot=True)
    switched = obj.matrix_world.to_quaternion()
    for i in range(8, 13):
        yield from move(x + 8 * i, y - 4 * i, delay=2)
    yield from panel.settle(8)
    record('locked', owner, shot=True)
    locked = obj.matrix_world.to_quaternion()
    event('LEFTMOUSE', 'RELEASE')
    yield from panel.settle(12)
    record('commit')
    result = obj.matrix_world.to_quaternion()
    assert all(q.angle > .001 and abs(q.axis.x) > .999 for q in (switched, locked, result))
    assert switched.rotation_difference(locked).angle > .001
    assert locked.rotation_difference(result).angle < .001


def surface_input(obj):
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, False, False)
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.subdivide(number_cuts=1)
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(obj.data)
    bm.faces.layers.int.new('Artist')
    vertex, = [v for v in bm.verts if point(v.co) == (0, 0, 1)]
    vertex.select_set(True)
    bm.select_history.add(vertex)
    bmesh.update_edit_mesh(obj.data)
    C.space_data.axismeld_move_surface_slide = True
    yield from panel.settle(12)
    x, y = center[0] + 130, center[1]
    yield from move(x, y)
    yield from tap('W')
    assert current() == TOOLS['w'] and bpy.ops.transform.axismeld_axis_drag.poll()
    event('MIDDLEMOUSE')
    yield from panel.settle(8)
    previous = (0, 0, 1)
    for index, stage in enumerate(('slide', 'after-x', 'after-shift-x')):
        if index == 1:
            yield from tap('X')
        elif index == 2:
            yield from tap('X', shift=True)
        yield from move(x + 13 + 10 * index, y + 23 + 12 * index, delay=6)
        record(stage, 'TRANSFORM_OT_axismeld_move_surface_slide', shot=True)
        current_pt, = [point(v.co) for v in bmesh.from_edit_mesh(obj.data).verts if v.select]
        assert all(current_pt[i] > previous[i] + .01 for i in (0, 1)) and current_pt[2] == 1
        previous = current_pt
    event('MIDDLEMOUSE', 'RELEASE')
    yield from panel.settle(10)
    record('commit')
    assert [point(v.co) for v in bmesh.from_edit_mesh(obj.data).verts if v.select] == [previous]


def suite():
    global center
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    wm = C.window_manager
    assert wm.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    assert not C.preferences.view.use_axismeld_blender_ui
    assert wm.axismeld_shift_duplicate and wm.axismeld_shift_extrude and not wm.axismeld_tweak
    obj, = [o for o in C.scene.objects if o.type == 'MESH']
    assert C.active_object == obj and list(C.selected_objects) == [obj] and obj.data.users == 1
    assert point(obj.location) == (0,0,0) and len(obj.data.vertices) == 8
    ts = C.tool_settings
    ts.use_snap = ts.use_keyframe_insert_auto = ts.use_transform_data_origin = False
    ts.use_mesh_automerge = ts.use_proportional_edit_objects = ts.use_proportional_edit = False
    ts.transform_pivot_point = 'MEDIAN_POINT'
    if case in ('extrude', 'flat', 'edge', 'plane', 'center'):
        prepare_face()
    panel.configure(C.area)
    if case == 'rotate_axis':
        # A shallow tilt separates the Z ring from X when looking nearly straight down.
        C.preferences.view.language = 'zh_HANS'
        C.preferences.view.use_translate_interface = True
        C.space_data.region_3d.view_rotation = (math.cos(.22), 0, math.sin(.22), 0)
    elif case in ('plane', 'center'):
        C.space_data.region_3d.view_rotation = (math.cos(TILT/2), math.sin(TILT/2), 0, 0)
    C.space_data.show_gizmo = C.space_data.show_gizmo_tool = True
    yield from panel.settle(12)
    center = (C.region.x+C.region.width//2, C.region.y+C.region.height//2)
    yield from move(*center)
    if case == 'surface_input':
        yield from surface_input(obj)
        return
    tool = case if case in TOOLS else 'w'
    if case == 'rotate_axis':
        tool = 'e'
    yield from tap(tool.upper())
    assert current() == TOOLS[tool], current()
    if case == 'rotate_axis':
        yield from rotate_axis(obj)
    elif case == 'tweak':
        yield from tweak()
    elif case == 'disabled':
        yield from disabled()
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
