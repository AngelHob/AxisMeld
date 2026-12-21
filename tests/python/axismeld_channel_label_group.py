# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Real mouse/keyboard input on Properties > Common, on an isolated Windows desktop."""

import argparse
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import sys
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    command = [str(binary), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-border', '--window-geometry', '40', '40', '1600', '950',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    result = run_private(command, isolated_environment(root), log, timeout=180)
    data = log.read_bytes()
    result['passed'] = (not result['returncode'] and not result['foreground'] and
                        b'AXISMELD_CHANNEL_LABEL_GROUP_PASS' in data and b'Traceback' not in data)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
import numpy as np
from bl_ui import space_axismeld_dock as dock
from axismeld_r4_channel_cases import _divider, _panel_image

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
C.preferences.view.language = 'en_US'
C.preferences.edit.use_global_undo = True
FIELDS = [(path, i) for path in ('location', 'rotation_euler', 'scale') for i in range(3)]
NAMES = ('Active', 'Peer')
samples = []


def wait(n=5):
    for _ in range(n):
        yield


def panel():
    area, = [a for a in win.screen.areas if a.type == 'PROPERTIES']
    assert area.spaces.active.context == 'AXISMELD_CHANNEL' and not area.spaces.active.use_pin_id
    return area, next(r for r in area.regions if r.type == 'WINDOW')


def override(area, region):
    return C.temp_override(window=win, area=area, region=region)


def grab(name):
    with override(*panel()):
        assert bpy.ops.screen.screenshot('EXEC_DEFAULT', False, filepath=str(ROOT / (name + '.png'))) == {'FINISHED'}


def move(point):
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=point[0], y=point[1])
    yield from wait(3)


def key(point, kind, char='', **mods):
    for action in ('PRESS', 'RELEASE'):
        text = {'unicode': char} if char and action == 'PRESS' else {}
        win.event_simulate(type=kind, value=action, x=point[0], y=point[1], **text, **mods)
        yield from wait(2)


def drag(start, end, button='LEFTMOUSE', cancel=False, preview=None):
    yield from move(start)
    win.event_simulate(type=button, value='PRESS', x=start[0], y=start[1])
    yield from wait(2)
    for i in range(1, 5):
        yield from move(tuple(round(a + (b - a) * i / 4) for a, b in zip(start, end)))
    if preview:
        preview()
    if cancel:
        yield from key(end, 'ESC')
    win.event_simulate(type=button, value='RELEASE', x=end[0], y=end[1])
    yield from wait()


def locate(mode):
    # Difference the real control text, one RNA component at a time. Coordinates
    # include the editor's window offset and the extra component rows in Edit Mode.
    area, region = panel()
    api = dict(win=win, root=ROOT, grab=grab)
    yield from move((region.x - 30, region.y + region.height // 2))
    yield from wait()
    baseline = _panel_image(api, region, mode + '-base')
    obj = win.view_layer.objects.active
    scale = C.preferences.system.ui_scale
    labels, values = [], []
    for row, (path, index) in enumerate(FIELDS):
        data = getattr(obj, path)
        previous = data[index]
        try:
            data[index] = 1.234 if path == 'rotation_euler' else 12.345
            area.tag_redraw()
            yield from wait(4)
            image = _panel_image(api, region, mode + '-probe-' + str(row))
        finally:
            data[index] = previous
            area.tag_redraw()
        changed = np.max(np.abs(image - baseline), axis=2) > .05
        changed[:, :round(region.width * .4)] = False
        ys, xs = np.nonzero(changed)
        assert len(ys) > 8 and np.ptp(ys) < 24 * scale, (mode, row, 'missing or ambiguous number', len(ys))
        y = region.y + round(float(np.median(ys)))
        values.append((region.x + round(float(np.median(xs))), y))
        # Both compact and full-width labels occupy the left column.
        labels.append((region.x + round(region.width * .18), y))
    pitches = -np.diff([y for x, y in values])
    print('GEOMETRY', mode, labels, values, flush=True)
    assert min(pitches) > 10 * scale and np.ptp(pitches) <= 6 * scale, pitches
    yield from wait()
    return labels, values


def selection(*rows):
    with override(*panel()):
        token = dock._channel_token(C, transform=True)
        assert token, C.mode
        _, shown, mask, _ = dock._channel_view(C, token)
        assert shown == 511 and mask == sum(1 << i for i in rows), (C.mode, rows, shown, mask)
        return token


def state():
    active = win.view_layer.objects.active
    assert active.name == NAMES[0]
    result = {'mode': active.mode, 'selected': sorted(obj.name for obj in win.view_layer.objects if obj.select_get()),
              'values': {}, 'locks': {}, 'mesh': {}}
    for name in NAMES:
        obj = bpy.data.objects[name]
        result['values'][name] = [getattr(obj, path)[index] for path, index in FIELDS]
        result['locks'][name] = [list(getattr(obj, 'lock_' + path)) for path in ('location', 'rotation', 'scale')]
        if obj.data.is_editmode:
            bm = bmesh.from_edit_mesh(obj.data)
            result['mesh'][name] = ([tuple(v.co) for v in bm.verts],
                                    [[e.select for e in seq] for seq in (bm.verts, bm.edges, bm.faces)])
    return result


def verify(label, before, changes):
    expected = deepcopy(before)
    for name, edits in changes.items():
        for row, value in edits.items():
            expected['values'][name][row] = value
    after = state()
    actual = deepcopy(after)
    for name in NAMES:
        for row, value in enumerate(expected['values'][name]):
            if math.isclose(value, after['values'][name][row], abs_tol=1e-5):
                actual['values'][name][row] = value
    ok = actual == expected
    samples.append(dict(case=label, expected=expected, actual=after, passed=ok))
    (ROOT / 'samples.json').write_text(json.dumps(samples, indent=2), encoding='utf8')
    print('CHECK', label, after['values'], ok, flush=True)
    assert ok, (label, expected, after)


def click(point, **mods):
    yield from move(point)
    # Button operators read window.eventstate after release. Flags on the
    # synthetic mouse event alone do not hold the keyboard modifier down.
    keyboard = [key for name, key in (('ctrl', 'LEFT_CTRL'), ('shift', 'LEFT_SHIFT')) if mods.get(name)]
    for modifier in keyboard:
        win.event_simulate(type=modifier, value='PRESS', x=point[0], y=point[1], **mods)
        yield from wait(2)
    yield from key(point, 'LEFTMOUSE', **mods)
    for modifier in reversed(keyboard):
        win.event_simulate(type=modifier, value='RELEASE', x=point[0], y=point[1])
        yield from wait(2)
    yield from wait(3)


def number(point, *, finish='RET', alt=False, digit=7, alt_confirm=False):
    yield from move(point)
    if alt:
        win.event_simulate(type='LEFT_ALT', value='PRESS', x=point[0], y=point[1], alt=True)
        yield from wait(2)
    yield from key(point, 'LEFTMOUSE', alt=alt)
    if alt:
        win.event_simulate(type='LEFT_ALT', value='RELEASE', x=point[0], y=point[1])
        yield from wait(2)
    yield from key(point, {7: 'SEVEN', 3: 'THREE'}[digit], str(digit))
    if alt_confirm:
        win.event_simulate(type='LEFT_ALT', value='PRESS', x=point[0], y=point[1], alt=True)
        yield from wait(2)
    yield from key(point, finish, alt=alt_confirm)
    if alt_confirm:
        win.event_simulate(type='LEFT_ALT', value='RELEASE', x=point[0], y=point[1])
        yield from wait(2)
    if finish == 'TAB':
        yield from key(point, 'ESC')
    yield from wait()


def viewport():
    with override(*panel()):
        view = dock.channel_host.source_area(C)
    assert view and view.type == 'VIEW_3D'
    return view, next(r for r in view.regions if r.type == 'WINDOW')


def scrub(labels, mode):
    yield from click(labels[0])
    yield from click(labels[2], ctrl=True)
    token = selection(0, 2)
    view, body = viewport()
    with override(view, body):
        assert dock._scrub_source(C) == token
    start = body.x + body.width // 4, body.y + body.height // 3
    dx = round(100 * C.preferences.system.ui_scale)
    end = start[0] + dx, start[1]
    before = state()

    def preview():
        assert token in dock._scrub_preview, 'MMB did not enter channel preview'
        assert state() == before, 'Preview mutated geometry or transforms'

    for cancel in (True, False):
        yield from drag(start, end, button='MIDDLEMOUSE', cancel=cancel, preview=preview)
        assert token not in dock._scrub_preview
        delta = dx / (100 * C.preferences.system.ui_scale)
        targets = NAMES if mode == 'OBJECT' else NAMES[:1]
        edits = {name: {i: before['values'][name][i] + delta for i in (0, 2)} for name in targets}
        verify(mode + ('-scrub-cancel' if cancel else '-scrub-commit'), before, {} if cancel else edits)


def cases(mode):
    view, body = viewport()
    with override(view, body):
        assert C.mode == mode
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    yield from wait()
    initial = state()
    labels, values = yield from locate(mode)
    assert state() == initial
    targets = NAMES if mode == 'OBJECT' else NAMES[:1]
    # Select XYZ including locked Y. Remove it with Ctrl and add it back.
    yield from click(labels[0])
    selection(0)
    yield from click(labels[2], shift=True)
    selection(0, 1, 2)
    yield from click(labels[1], ctrl=True)
    selection(0, 2)
    yield from click(labels[1], ctrl=True)
    selection(0, 1, 2)
    grab(mode + '-selected')
    yield from number(values[0], finish='ESC')
    verify(mode + '-cancel', initial, {})
    selection(0, 1, 2)
    assert bpy.ops.ed.undo_push(message='Channel label group ' + mode) == {'FINISHED'}
    yield from number(values[0])
    verify(mode + '-locked', initial, {name: {0: 7, 2: 7} for name in targets})
    x, y = values[0]
    win.event_simulate(type='LEFT_CTRL', value='PRESS', x=x, y=y, ctrl=True)
    yield from key(values[0], 'Z', ctrl=True)
    win.event_simulate(type='LEFT_CTRL', value='RELEASE', x=x, y=y)
    yield from wait(9)
    verify(mode + '-single-undo', initial, {})
    if mode == 'OBJECT':
        grab(mode + '-after-undo')
        yield from click(labels[0])
        selection(0)
        yield from click(labels[2], ctrl=True)
        selection(0, 2)
        yield from number(values[2], alt=True)
        verify(mode + '-alt-active', initial, {'Active': {0: 7, 2: 7}})

    before = state()
    yield from drag(labels[6], labels[8])
    selection(6, 7, 8)
    yield from number(values[4])
    verify(mode + '-outside', before, {name: {4: math.radians(7)} for name in targets})
    yield from drag(labels[8], labels[6])
    selection(6, 7, 8)
    before = state()
    yield from number(values[6], digit=3, finish='TAB')
    verify(mode + '-drag-tab', before, {name: {6: 3, 7: 3, 8: 3} for name in targets})
    yield from scrub(labels, mode)
    if mode == 'EDIT_MESH':
        selection(0, 2)
        before = state()
        yield from number(values[6], alt_confirm=True)
        verify('EDIT_MESH-alt-outside', before, {'Active': {6: 7}})
    grab(mode + '-complete')


def suite():
    yield from wait(12)
    assert win.workspace.get('axismeld_maya_layout')
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    C.scene.tool_settings.use_keyframe_insert_auto = False
    active = win.view_layer.objects.active
    assert active and active.type == 'MESH' and active.mode == 'OBJECT'
    peer = active.copy()
    peer.data = active.data.copy()
    win.scene.collection.objects.link(peer)
    for obj, name in zip((active, peer), NAMES):
        obj.name = name
        obj.rotation_mode = 'XYZ'
        obj.lock_location = (False, True, False)
        obj.select_set(True)
    peer.location = (4, 5, 6)
    yield from wait(8)
    assert state()['selected'] == sorted(NAMES)
    # Enlarge the channel section only if needed. Locate the actual factory
    # divider in the screenshot, leaving both lower sections accessible.
    _, body = panel()
    scale = C.preferences.system.ui_scale
    if body.height * .47 < 345 * scale:
        image = _panel_image(dict(win=win, root=ROOT, grab=grab), body, 'divider')
        center = round(body.height * .53)
        y = center - 9 + _divider(image[center - 9:center + 10])
        start = (body.x + body.width // 2, body.y + y)
        yield from drag(start, (start[0], body.y + round(body.height * .36)))
    yield from cases('OBJECT')

    # Edit two meshes with different component selections. Only the active
    # object's nine transform components may change, never the local vertices.
    for i, name in enumerate(NAMES):
        obj = bpy.data.objects[name]
        obj.location = (4 * i, 0, 0)
        obj.rotation_euler = (0, 0, 0)
        obj.scale = (1, 1, 1)
    with override(*viewport()):
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        if tuple(C.tool_settings.mesh_select_mode) != (True, False, False):
            assert bpy.ops.mesh.select_mode(type='VERT') == {'FINISHED'}
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        for index, name in enumerate(NAMES):
            mesh = bpy.data.objects[name].data
            bm = bmesh.from_edit_mesh(mesh)
            bm.verts.ensure_lookup_table()
            bm.verts[index].select_set(True)
            bm.select_history.add(bm.verts[index])
            bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    yield from wait(10)
    assert len(state()['mesh']) == 2
    yield from cases('EDIT_MESH')


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_CHANNEL_LABEL_GROUP_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


win = C.window
steps = suite()
bpy.app.timers.register(tick, first_interval=1.0)
