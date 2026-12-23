# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated D pivot, C curve snap and B radius input probes."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
STAGES = {
    'd': 'initial held released drag-cancel cancelled drag-first first drag-second second restored confirm reset undo redo',
    'shared': 'initial held released linked refused idle',
    'c': 'initial translating snapped free reacquired committed',
    'b': 'initial held enabled disabled preview-cancel cancelled preview-grow grown preview-shrink restored',
}
PIVOT = 'VIEW3D_OT_axismeld_pivot'
MOVE = 'TRANSFORM_OT_translate'
SOFT = 'VIEW3D_OT_axismeld_soft_selection'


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
                             and ('TRANSFORM_GESTURE_OK ' + case).encode() in data
                             and not any(tag in data for tag in (b'Traceback', b'Not freed memory blocks',
                                                                 b'ERROR runtime property'))
                             and data.rstrip().endswith(b'Blender quit'))
            if not row['passed']:
                raise SystemExit('Failed ' + case)
        result['passed'] = True
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')


def send(key, value='PRESS'):
    text = {'unicode': key.lower()} if len(key) == 1 and value == 'PRESS' else {}
    C.window.event_simulate(type=key, value=value, x=pos[0], y=pos[1], **text)


def tap(key):
    send(key)
    send(key, 'RELEASE')
    yield from panel.settle()


def move(xy, dx=0, dy=0):
    x, y = panel.project(C.area, xy)
    r = C.region
    assert 35 < x + dx < r.width - 35 and 35 < y + dy < r.height - 35
    pos[:] = r.x + x + dx, r.y + y + dy
    send('MOUSEMOVE', 'NOTHING')
    yield from panel.settle(6)


def record(stage, owner=None, shot=False):
    obj, ts = C.active_object, C.tool_settings
    row = dict(stage=stage, xy=list(pos), modal=[op.bl_idname for op in C.window.modal_operators],
               tool=C.workspace.tools.from_space_view3d_mode('OBJECT').idname,
               target=[obj.session_uid, obj.data.session_uid], users=obj.data.users,
               selection=sorted(o.session_uid for o in C.selected_objects),
               loc=list(obj.location), local=[tuple(v.co) for v in obj.data.vertices],
               world=[tuple(obj.matrix_world @ v.co) for v in obj.data.vertices],
               reset=bpy.ops.transform.axismeld_reset_pivot.poll(),
               options=[ts.use_transform_data_origin, ts.transform_pivot_point, tuple(C.scene.cursor.location),
                        ts.use_snap, sorted(ts.snap_elements), ts.snap_target, ts.proportional_edit_falloff,
                        ts.use_proportional_edit, ts.use_proportional_connected, ts.use_proportional_projected],
               radius=ts.proportional_size, enabled=ts.use_proportional_edit_objects)
    with (panel.ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(row, allow_nan=False), file=stream)
    if shot:
        assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / (stage + '.png'))) == {'FINISHED'}
    if case == 'd' and owner == MOVE:
        assert sorted(row['modal']) == sorted([PIVOT, MOVE]), row
    else:
        assert row['modal'] == ([owner] if owner else []), row
    if initial:
        for key in ('target', 'selection', 'tool', 'options'):
            assert row[key] == initial[key], (key, row)
        if case != 'b':
            assert (row['radius'], row['enabled']) == (initial['radius'], False)
        if case != 'c':
            assert all(math.dist(a, b) < 2e-5 for a, b in zip(row['world'], initial['world'], strict=True)), row
        if case != 'd':
            assert row['local'] == initial['local'] and not row['reset'], row
    return row


def unchanged(row):
    assert math.dist(row['loc'], initial['loc']) < 2e-5 and not row['reset'], row
    assert all(math.dist(a, b) < 2e-5 for a, b in zip(row['local'], initial['local'], strict=True)), row


def pivot():
    send('D')
    yield from panel.settle()
    unchanged(record('held', PIVOT))
    yield from panel.settle(12)
    send('D', 'RELEASE')
    yield from panel.settle()
    unchanged(record('released'))
    if case == 'shared':
        other = C.active_object.copy()
        other.location.x += 3
        C.scene.collection.objects.link(other)
        other.select_set(False)
        yield from panel.settle()
        assert record('linked')['users'] == 2
        # The destructive origin command remains unavailable on shared meshes.
        assert bpy.ops.view3d.axismeld_pivot('INVOKE_REGION_WIN', from_menu=True) == {'CANCELLED'}
        yield from panel.settle()
        unchanged(record('refused', shot=True))
        yield from panel.settle()
        unchanged(record('idle'))
        return

    last = initial['loc']
    for label, dx, dy in [('cancel', 72, 28), ('first', 96, 0), ('second', 0, 78)]:
        start = last[:2]
        yield from move(start)
        # Retain the previous local-coordinate, undo and reset checks for the explicit
        # Edit Object Origin menu. D itself is covered by axismeld_pivot_snap_015_events.
        assert bpy.ops.view3d.axismeld_pivot('INVOKE_REGION_WIN', from_menu=True) == {'RUNNING_MODAL'}
        yield from panel.settle(3)
        send('LEFTMOUSE')
        yield from panel.settle(2)
        yield from move(start, dx // 2, dy // 2)
        yield from move(start, dx, dy)
        preview = record('drag-' + label, MOVE)
        assert math.dist(preview['loc'], last) > .1, preview
        if label == 'cancel':
            yield from tap('ESC')
        send('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(3)
        yield from tap('RET')
        yield from panel.settle()
        if label == 'cancel':
            unchanged(record('cancelled'))
        else:
            row = record(label)
            assert row['reset'] and math.dist(row['loc'], preview['loc']) < 1e-4, row
            assert row['loc'][int(dy != 0)] > last[int(dy != 0)] + .1, row
            last = row['loc']
    from axismeld import modeling_adapter
    # Only the full invocation inspects this non-sampled vertex.
    mesh = C.active_object.data
    saved = mesh.vertices[1].co.copy()
    mesh.vertices[1].co.z += 0.125
    mesh.update()
    assert bpy.ops.transform.axismeld_reset_pivot('INVOKE_DEFAULT') == {'CANCELLED'}
    assert list(C.active_object.location) == last
    mesh.vertices[1].co = saved
    mesh.update()
    yield from panel.settle(3)
    assert record('restored')['reset']
    colors = C.preferences.themes[0].user_interface.wcol_tool
    colors.inner, colors.inner_sel = (.95, .02, .85, 1), (.01, .95, .95, 1)
    yield from move((-2.5, 1.6))
    assert modeling_adapter.run(C, 'transform.reset_d_pivot', invoke=True) == {'RUNNING_MODAL'}
    yield from panel.settle()
    assert record('confirm', shot=True)['loc'] == last
    pos[:] = confirm_position()
    send('MOUSEMOVE', 'NOTHING')
    yield from panel.settle(4)
    yield from tap('LEFTMOUSE')
    yield from panel.settle()
    unchanged(record('reset', shot=True))
    assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from panel.settle()
    restored = record('undo')
    assert restored['reset'] and math.dist(restored['loc'], last) < 2e-5, restored
    assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from panel.settle()
    unchanged(record('redo'))


def confirm_position():
    # Windows WM_operator_confirm_ex(cancel_default=true) highlights Cancel on the right.
    import numpy as np
    image = bpy.data.images.load(str(panel.ROOT / 'confirm.png'), check_existing=False)
    try:
        w, h = image.size
        assert (w, h) == (C.window.width, C.window.height)
        pixels = np.empty(w * h * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        rgb = pixels.reshape(h, w, 4)[h//3:2*h//3, w//4:3*w//4, :3]
        r, g, b = rgb.transpose(2, 0, 1)
        left = (r > .45) & (b > .35) & (g < .15)
        right = (r < .15) & (b > .45) & (g > .45)
        mid = left.shape[1] // 2
        rows = np.flatnonzero((left[:, :mid].sum(axis=1) > 32) &
                              (right[:, mid:].sum(axis=1) > 32))
        assert len(rows) > 6 and np.ptp(rows) < 65 * C.preferences.system.ui_scale, rows
        y = int(np.median(rows))
        xs = np.flatnonzero(left[rows, :mid].sum(axis=0) >= len(rows) // 2)
        assert len(xs) > 28 and xs[-1] >= mid - 30 * C.preferences.system.ui_scale, xs
        return w//4 + int(np.median(xs)), h//3 + y
    finally:
        bpy.data.images.remove(image)


def curve():
    data = bpy.data.curves.new('SnapLine', 'CURVE')
    data.dimensions = '3D'
    line = data.splines.new('POLY')
    line.points.add(1)
    for p, y in zip(line.points, (-1.3, 1.3)):
        p.co = (1.75, y, .7, 1.)
    target = bpy.data.objects.new('SnapLine', data)
    C.scene.collection.objects.link(target)
    yield from panel.settle()
    yield from move(initial['loc'][:2])
    assert bpy.ops.transform.translate('INVOKE_REGION_WIN', snap=False, snap_target='MEDIAN',
                                       release_confirm=False) == {'RUNNING_MODAL'}
    yield from move((.5, .2))
    record('translating', MOVE)

    def check_hit(row, y):
        assert math.dist(row['loc'], (1.75, y, .7)) < .02, row

    send('C')
    yield from move((1.75, .38), -4)
    check_hit(record('snapped', MOVE, shot=True), .38)
    send('C', 'RELEASE')
    yield from move((1.75, .44), -5)
    free = record('free', MOVE)
    assert abs(free['loc'][2]) < 1e-4 and free['loc'][0] < 1.745, free
    send('C')
    yield from move((1.75, -.47), 4)
    check_hit(record('reacquired', MOVE), -.47)
    yield from tap('LEFTMOUSE')
    send('C', 'RELEASE')
    yield from panel.settle()
    check_hit(record('committed', shot=True), -.47)
    assert not target.select_get() and all(abs(p.co.z - .7) < 1e-5 for p in line.points)


def radius():
    send('B')
    yield from panel.settle()
    assert not record('held', SOFT)['enabled']
    send('B', 'RELEASE')
    yield from panel.settle()
    assert record('enabled')['enabled']
    yield from tap('B')
    assert not record('disabled')['enabled']
    scale = C.preferences.system.ui_scale
    dx = round(100 * scale)
    for label, sign in [('cancel', 1), ('grow', 1), ('shrink', -1)]:
        yield from move((0, 0))
        send('B')
        yield from panel.settle(3)
        send('LEFTMOUSE')
        yield from panel.settle(3)
        yield from move((0, 0), dx * sign)
        preview = record('preview-' + label, SOFT, shot=label == 'grow')
        assert preview['enabled'] == (label == 'shrink')
        assert math.isclose(preview['radius'], 2 if label == 'shrink' else 1, rel_tol=.012)
        if label == 'cancel':
            yield from tap('ESC')
        buttons = ('B', 'LEFTMOUSE') if sign < 0 else ('LEFTMOUSE', 'B')
        for key in buttons:
            send(key, 'RELEASE')
            yield from panel.settle(4)
        row = record(dict(cancel='cancelled', grow='grown', shrink='restored')[label])
        unchanged(row)
        assert row['enabled'] == (label != 'cancel'), row
        assert math.isclose(row['radius'], 2 if label == 'grow' else 1, rel_tol=.012), row


def suite():
    global initial
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    assert not C.preferences.view.use_axismeld_blender_ui
    if C.active_object is None:
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
    obj = C.active_object
    assert obj and obj.type == 'MESH' and obj.mode == 'OBJECT' and obj.data.users == 1
    assert list(C.selected_objects) == [obj] and len(obj.data.vertices) == 8
    obj.location = (-.75, -.4, 0)
    for v in obj.data.vertices:
        v.co *= .23
        v.co.x += .08
    obj.data.update()
    ts = C.tool_settings
    ts.use_snap = ts.use_keyframe_insert_auto = ts.use_transform_data_origin = False
    ts.use_proportional_edit_objects = ts.use_proportional_edit = False
    ts.proportional_size = 1.
    assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    panel.configure(C.area)
    yield from panel.settle(12)
    yield from move((-.75, -.4))
    assert bpy.ops.ed.undo_push(message='Gesture baseline') == {'FINISHED'}
    initial = record('initial')
    assert not initial['reset'] and not initial['enabled']
    yield from {'d': pivot, 'shared': pivot, 'c': curve, 'b': radius}[case]()


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('TRANSFORM_GESTURE_OK', case, flush=True)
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
    tests, case, mode = sys.argv[-3:]
    sys.path.insert(0, tests)
    import axismeld_panel_isolate_window as panel
    C = bpy.context
    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    pos, initial = [0, 0], None
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.)
