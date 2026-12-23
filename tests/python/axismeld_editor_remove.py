# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Click individual member buttons in the Sets sidebar on a private Windows desktop."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--rapid', action='store_true', help='Move and click without an intervening redraw')
    parser.add_argument('--focus', action='store_true', help='Rebind a stationary hovered or pressed row')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('Windows private desktop required')
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(binary.parent)
    root.mkdir(parents=True, exist_ok=False)
    command = [str(binary), '--enable-event-simulate', '--window-border', '--window-geometry',
               '30', '30', '1620', '960', '--offline-mode', '--disable-autoexec',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    env = isolated_environment(root)
    env['AXISMELD_ROW_RAPID'] = '1' if args.rapid else '0'
    env['AXISMELD_ROW_FOCUS'] = '1' if args.focus else '0'
    result = run_private(command, env, log, timeout=150)
    result['rapid'] = args.rapid
    result['focus'] = args.focus
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    result['cases'] = data.count(b'REMOVE_CASE ')
    result['passed'] = (result['returncode'] == 0 and not result['foreground'] and result['samples'] > 0 and
                        result['cases'] == (11 if args.focus else 5) and b'REMOVE_EDITOR_PASS' in data and b'Traceback' not in data and
                        b'Not freed memory blocks' not in data)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
import numpy as np
from axismeld import component_sets, menubar_runtime, quick_sets
from bl_ui import space_axismeld_sets as editor

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False


def settle(n=8):
    for _ in range(n):
        yield


def area():
    return max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)


def region(kind):
    return next(r for r in area().regions if r.type == kind)


def override():
    return C.temp_override(window=win, area=area(), region=region('WINDOW'))


def source():
    return menubar_runtime.source_token(C)


def panel(action, token=''):
    status = bpy.ops.object.axismeld_set_editor('EXEC_DEFAULT', source=source(), action=action, token=token)
    assert status == {'FINISHED'}, (action, status)


def create(label):
    op = bpy.ops.object.axismeld_quick_set if C.mode == 'OBJECT' else bpy.ops.mesh.axismeld_component_set
    assert op('EXEC_DEFAULT', True, source=source(), action='CREATE', name=label) == {'FINISHED'}


def parent():
    rows = quick_sets.rows(C.scene) if C.mode == 'OBJECT' else component_sets.rows(C)
    token, = [t for t, name, _ in rows if name == 'Target']
    return token


def entries():
    state = editor.state(C)
    assert state.token == parent() and state.detail_page == 0
    _, token, label, rows = editor._snapshots[state.name]
    assert token == state.token and label == 'Target'
    return rows


def snapshot():
    if C.mode == 'OBJECT':
        data = (getattr(C.scene, quick_sets.SETS), sorted((o.name, getattr(o, quick_sets.TAGS)) for o in C.scene.objects))
        selection = (C.active_object.name, sorted((o.name, o.hide_get(), o.select_get()) for o in C.scene.objects))
        return data, selection
    assert C.mode == 'EDIT_MESH'
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    layers = {}
    for seq, store in ((bm.verts, bm.verts.layers.float_vector), (bm.edges, bm.edges.layers.int),
                       (bm.faces, bm.faces.layers.int)):
        for name in store.keys():
            if name.startswith('.axm_'):
                layers[name] = [tuple(e[store[name]]) if isinstance(e, bmesh.types.BMVert)
                                else e[store[name]] for e in seq]
    data = C.edit_object.axismeld_component_sets, layers
    selection = (tuple(C.tool_settings.mesh_select_mode), [tuple(v.co) for v in bm.verts],
                 [[(e.hide, e.select) for e in seq] for seq in (bm.verts, bm.edges, bm.faces)])
    return data, selection


def frame(label):
    path = ROOT / (label + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        width, height = image.size
        assert (width, height) == (win.width, win.height)
        pixels = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        return pixels.reshape(height, width, 4)[:, :, 1].copy()
    finally:
        bpy.data.images.remove(image)


def locate(label, target, select=False):
    ui = region('UI')
    assert ui.active_panel_category == 'Sets' and ui.width > 150
    rows = entries()
    index, = [i for i, row in enumerate(rows) if row[:2] == target]
    # The last full-width pair of bright buttons is the Add / Remove strip.
    # Positions are in Blender's bottom-up window coordinates, independent of translated labels.
    pixels = frame(label)
    strip = pixels[ui.y:ui.y + ui.height, ui.x + ui.width // 6:ui.x + ui.width * 3 // 4]
    level = np.median(strip, axis=1)
    base = np.median(level[:len(level) // 4])
    threshold = base + (level.max() - base) * .35
    scale = C.preferences.system.ui_scale
    high = np.where(level > threshold)[0]
    runs = [run for run in np.split(high, np.where(np.diff(high) > 1)[0] + 1) if len(run) >= 10 * scale]
    assert runs, (label, ui.width, ui.height, base, threshold)
    center = ui.y + (runs[0][0] + runs[0][-1]) / 2
    offset = index + (C.mode == 'EDIT_MESH')
    point = (round(ui.x + ui.width - (65 if select else 45) * scale),
             round(float(center) - (28 + 20 * offset) * scale))
    assert ui.x < point[0] < ui.x + ui.width and ui.y < point[1] < ui.y + ui.height
    print('REMOVE_HIT', label, target, point, rows[index], scale, flush=True)
    return point, pixels, rows[index][4]


def event(point, key):
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type=key, value=value, x=point[0], y=point[1])


def verify_members(expected):
    if C.mode == 'OBJECT':
        control, = [t for t, n, _ in quick_sets.rows(C.scene) if n == 'Control']
        assert {o.name for o in quick_sets.members(C.scene, control)} == {'Cube', 'Light'}
        actual = {o.name for o in quick_sets.members(C.scene, parent())}
        assert C.scene.objects['Light'].hide_get()
    else:
        domains = component_sets.members(C, parent())[C.edit_object]
        actual = set(domains)
        assert all(len(ids) == 1 for ids in domains.values())
    assert expected == actual, (expected, actual)


def click(point):
    if os.environ['AXISMELD_ROW_RAPID'] == '1':
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=point[0], y=point[1])
        event(point, 'LEFTMOUSE')
        yield from settle(14)
        return
    # Let the previous hover exit and the new button become active before pressing.
    for x in (point[0] - 100, point[0]):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=point[1])
        yield from settle(4)
    win.event_simulate(type='LEFTMOUSE', value='PRESS', x=point[0], y=point[1])
    yield from settle(3)
    win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=point[0], y=point[1])
    yield from settle(14)


def popup_delta(point, pixels, dialog):
    # Only inspect the actual popup footprint. A warning in the status bar is not a dialog.
    x, y = point
    box = np.s_[y - 20:y + 145, x - 290:x + 30]
    return np.count_nonzero(np.abs(pixels[box] - dialog[box]) > .05)


def remove(label, target, expected, *, cancel=False):
    with override():
        old = parent()
        before = snapshot()
        point, pixels, key = locate(label, target)
        assert bpy.ops.ed.undo_push(message='Before ' + label) == {'FINISHED'}
    yield from click(point)
    with override():
        assert snapshot() == before
        dialog = frame(label + '-dialog')
        delta = popup_delta(point, pixels, dialog)
        print('REMOVE_POPUP', label, delta, flush=True)
        if delta <= 1500:
            obj, row = editor._checked_row(C, old, key)
            plan = editor.set_membership.prepare(C, old, obj, row[0][1])
            print('REMOVE_PROBE', label, row, plan, flush=True)
        assert delta > 1500, (label, 'dialog not visible', delta)
    event(point, 'ESC' if cancel else 'RET')
    yield from settle(12)
    with override():
        if cancel:
            assert snapshot() == before and parent() == old
            assert any(row[4] == key for row in entries())
            print('REMOVE_CASE', label, flush=True)
            return
        after = snapshot()
        print('REMOVE_RESULT', label, old, parent(), before[1], after[1], flush=True)
        assert parent() != old and before[1] == after[1], (label, old, parent(), before[1], after[1])
        assert not any(row[4] == key for row in entries())
        verify_members(expected)
        status = bpy.ops.object.axismeld_remove_set_member('INVOKE_DEFAULT', source=source(), token=old, member=key)
        assert status == {'CANCELLED'} and snapshot() == after
    for op, reference in ((bpy.ops.ed.undo, before), (bpy.ops.ed.redo, after)):
        with override():
            assert op() == {'FINISHED'}
        yield from settle()
        with override():
            actual = snapshot()
            assert actual == reference, (op.idname(), actual, reference)
            panel('INSPECT', parent())
        yield from settle()
    with override():
        verify_members(expected)
    print('REMOVE_CASE', label, flush=True)


def last(label, target):
    with override():
        assert len(entries()) == 1
        original = snapshot()
        point, pixels, _ = locate(label, target)
    yield from click(point)
    with override():
        delta = popup_delta(point, pixels, frame(label + '-click'))
        assert delta < 1500, ('last row opened a dialog', delta)
    event(point, 'RET')
    yield from settle()
    with override():
        assert snapshot() == original and len(entries()) == 1


def choose(*names):
    for obj in C.selectable_objects:
        obj.select_set(obj.name in names)
    C.view_layer.objects.active = C.scene.objects[names[0]]


def mesh_fixture():
    data = bpy.data.meshes.new('Panel')
    data.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
                      (2, 0, 0), (3, 0, 0), (4, 0, 0), (5, 0, 0)], [(4, 5)], [(0, 1, 2, 3)])
    obj = bpy.data.objects.new('Panel', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    choose(obj.name)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}

    def pick(initial, x):
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        C.tool_settings.mesh_select_mode = (True, initial, initial)
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        if initial:
            next(iter(bm.faces)).select_set(True)
            next(e for e in bm.edges if not e.link_faces).select_set(True)
        next(v for v in bm.verts if v.co.x == x).select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(C.edit_object.data, destructive=False)

    pick(True, 4)
    create('Target')
    pick(False, 4)
    assert bpy.ops.mesh.hide(unselected=False) == {'FINISHED'}
    pick(False, 5)


def move(point):
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=point[0], y=point[1])
    yield from settle(4)


def shift_rows():
    with override():
        before = snapshot()
        key = next(entry[4] for entry in entries() if entry[0] == 'Light')
        cube = C.scene.objects['Cube']
        cube.name = 'Sibling Renamed'
        try:
            assert bpy.ops.object.axismeld_remove_set_member(
                'INVOKE_DEFAULT', source=source(), token=parent(), member=key) == {'CANCELLED'}
        finally:
            cube.name = 'Cube'
        assert snapshot() == before
        print('REMOVE_CASE stale-sibling', flush=True)
        C.scene.objects['Light'].hide_set(False)
        C.view_layer.update()
        panel('INSPECT', parent())
    yield from settle()
    for during_press in (False, True):
        with override():
            choose('Camera')
            point, _, _ = locate('before-shift-' + str(during_press), ('Cube', 'OBJECT'), select=True)
            away = point[0] - 330, point[1] - 60
        yield from move(away)
        yield from move(point)
        if during_press:
            win.event_simulate(type='LEFTMOUSE', value='PRESS', x=point[0], y=point[1])
            yield from settle(3)
        with override():
            editor.state(C).query = 'Target'
            area().tag_redraw()
        yield from settle()
        with override():
            hit, _, _ = locate('after-shift-' + str(during_press), ('Light', 'OBJECT'), select=True)
            assert max(abs(a - b) for a, b in zip(point, hit)) < 3, (point, hit)
        if during_press:
            win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=point[0], y=point[1])
        else:
            event(point, 'LEFTMOUSE')
        yield from settle()
        with override():
            selected = [o.name for o in C.selected_objects]
            assert selected == (['Camera'] if during_press else ['Light']), (during_press, selected)
            assert before[0] == snapshot()[0]
            editor.state(C).query = ''
            area().tag_redraw()
        print('REMOVE_CASE moved-pressed' if during_press else 'REMOVE_CASE moved-hover', flush=True)
        yield from settle()
    with override():
        choose('Camera')
        C.scene.objects['Light'].hide_set(True)
        C.view_layer.update()
        panel('INSPECT', parent())
        assert snapshot() == before
    yield from settle()


def focus():
    with override():
        before = snapshot()
        old = parent()
        other, = [t for t, n, _ in quick_sets.rows(C.scene) if n == 'Control']
        point, pixels, _ = locate('hover', ('Light', 'OBJECT'))
    away = point[0] - 340, point[1] - 50
    yield from move(away)
    yield from move(point)
    win.event_simulate(type='LEFTMOUSE', value='PRESS', x=point[0], y=point[1])
    yield from move(away)
    win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=away[0], y=away[1])
    yield from settle()
    with override():
        assert snapshot() == before
        assert popup_delta(point, pixels, frame('drag-out')) < 1500
    print('REMOVE_CASE drag-out', flush=True)
    # Record the same parent highlight before testing a click across a redraw.
    # The two set headers overlap the later dialog footprint.
    with override():
        panel('INSPECT', other)
    yield from settle()
    with override():
        control_pixels = frame('control')
        panel('INSPECT', old)
    yield from settle()
    yield from move(point)
    win.event_simulate(type='LEFTMOUSE', value='PRESS', x=point[0], y=point[1])
    yield from settle(3)
    with override():
        panel('INSPECT', other)
    yield from settle()
    win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=point[0], y=point[1])
    yield from settle()
    with override():
        assert snapshot() == before
        # A changed parent must never turn a previous press into a new operation.
        delta = popup_delta(point, control_pixels, frame('rebound'))
        assert delta < 1500, ('released into a different set', delta)
        panel('INSPECT', old)
    print('REMOVE_CASE changed-during-press', flush=True)
    yield from settle()
    yield from move(away)
    yield from move(point)
    with override():
        assert bpy.ops.ed.undo_push(message='Before stationary click') == {'FINISHED'}
        panel('INSPECT', other)
    yield from settle()
    with override():
        same_place = frame('stationary')
    event(point, 'LEFTMOUSE')
    yield from settle()
    with override():
        assert snapshot() == before
        assert popup_delta(point, same_place, frame('stationary-confirm')) > 1500
    event(point, 'RET')
    yield from settle(12)
    with override():
        assert parent() == old and snapshot()[1] == before[1]
        new, = [t for t, n, _ in quick_sets.rows(C.scene) if n == 'Control']
        assert new != other and {o.name for o in quick_sets.members(C.scene, new)} == {'Cube'}
        assert {o.name for o in quick_sets.members(C.scene, old)} == {'Cube', 'Light'}
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from settle()
    with override():
        assert snapshot() == before
        panel('INSPECT', parent())
    yield from settle()
    print('REMOVE_CASE stationary', flush=True)


def suite():
    global win
    win = C.window
    C.preferences.view.language = 'en_US'
    C.preferences.view.use_translate_interface = False
    yield from settle(14)
    with override():
        choose('Cube', 'Light')
        create('Control')
        create('Target')
        choose('Camera')
        C.scene.objects['Light'].hide_set(True)
        C.view_layer.update()
        panel('OPEN')
    yield from settle(16)
    with override():
        panel('INSPECT', parent())
    yield from settle()
    if os.environ['AXISMELD_ROW_FOCUS'] == '1':
        yield from focus()
        yield from shift_rows()
    with override():
        verify_members({'Cube', 'Light'})
        before = snapshot()
        point, _, _ = locate('en-select', ('Cube', 'OBJECT'), select=True)
    yield from click(point)
    with override():
        assert C.active_object.name == 'Cube' and [o.name for o in C.selected_objects] == ['Cube']
        assert before[0] == snapshot()[0]
        choose('Camera')
        assert snapshot() == before
    print('REMOVE_CASE adjacent-select', flush=True)
    yield from remove('en-cancel', ('Light', 'OBJECT'), set(), cancel=True)
    yield from remove('en-hidden', ('Light', 'OBJECT'), {'Cube'})
    yield from last('en-last', ('Cube', 'OBJECT'))
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    yield from settle(16)
    with override():
        assert C.preferences.view.language == 'zh_HANS'
        mesh_fixture()
        panel('INSPECT', parent())
        verify_members({'POINT', 'EDGE', 'FACE'})
        assert '不可用' in editor.state(C).summary
    yield from settle()
    yield from remove('zh-hidden', ('Panel', 'POINT'), {'EDGE', 'FACE'})
    yield from remove('zh-edge', ('Panel', 'EDGE'), {'FACE'})
    yield from last('zh-last', ('Panel', 'FACE'))


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('REMOVE_EDITOR_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=.9)
