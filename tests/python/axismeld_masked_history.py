# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check displaced copies, Undo/Redo and scope lifetime with separate pixels in two 3D views."""
import argparse
import json
from pathlib import Path
import sys


SCRIPT = Path(__file__).resolve()
CASES = ('all', 'history', 'branch', 'exit')
ANCHOR = 'Panel before isolation'
FULL = tuple(range(14))
# Interior points followed by probes on both sides of all four candidate vertical edges
# and the top and bottom of the common column.
SITES = [(i % 7 - 3.20, i // 7 - .63) for i in FULL]
SITES += [(x + dx, -.35) for x in (-3.5, -2.5, -1.5, .5, 3.5) for dx in (-.15, .15)]
SITES += [(-2.25, y + dy) for y in (-1, 1) for dy in (-.15, .15)]
LABELS = ('left-source', 'left-copy', 'right-source', 'right-copy')


def stages(case):
    names = ['ordinary', 'isolated', 'copy']
    if case in ('all', 'history'):
        names += ['undo', 'redo']
    if case in ('all', 'branch'):
        names += ['fork', 'branch']
    if case in ('all', 'exit'):
        names += ['exit', 'exit-undo', 'exit-redo']
    return names


def judge(values, faces):
    failures = []
    for i, ((x, y), v) in enumerate(zip(SITES, values, strict=True)):
        expected = (-3.5 < x < 3.5 and -1 < y < 1 and int(x + 3.5) + 7 * int(y + 1) in faces)
        if not (v > .12 if expected else v < .06):
            failures.append(i)
    return failures


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--only', choices=CASES, default='all')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows with assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private, isolated_environment
    from axismeld_duplicate_scope import digest

    root, exe = args.output.resolve(), args.blender.resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    dependencies = [fixtures / ('axismeld_' + k + '.py') for k in
                    ('panel_isolate_window', 'duplicate_scope', 'isolate_loop_events', 'monitor_runner',
                     'test_environment')]

    def hashes():
        return dict(binary=digest(exe), script=digest(SCRIPT), helpers={p.name: digest(p) for p in dependencies})

    result = dict(passed=False, case=args.only, **hashes())
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    try:
        env = isolated_environment(root)
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
               '--python', str(SCRIPT), '--', str(fixtures), args.only, 'filtered']
        status = result['process'] = run_private(cmd, env, log, timeout=180)
        text = log.read_bytes()
        sys.stdout.buffer.write(text[-2000:])
        rows = [json.loads(line) for line in (root / 'states.jsonl').read_text('utf8').splitlines()]
        result['stages'] = [r['stage'] for r in rows]
        result['failures'] = {r['stage']: r['failures'] for r in rows if r['failures']}
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
        assert text.rstrip().endswith(b'Blender quit') and b'MASKED_HISTORY_OK' in text
        assert not any(t in text for t in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
        assert result['stages'] == stages(args.only) and not result['failures']
        for row in rows:
            assert digest(root / (row['stage'] + '.png')) == row['image']
            for pixels, faces in zip(row['pixels'], row['targets'], strict=True):
                assert not judge(pixels, faces)
        assert all(result[k] == v for k, v in hashes().items())
        result['passed'] = True
    except Exception as exc:
        result['error'] = repr(exc)
        raise
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')


def context(win, area):
    return C.temp_override(window=win, area=area, region=panel.region(area))


def history():
    stack = C.window_manager.undo_stack
    steps = [(s.type, s.name, s.is_substep) for s in stack.steps]
    return dict(index=stack.active_index, steps=steps, redo=bpy.ops.ed.redo.poll(),
                visible=[s[1] for s in steps[:stack.active_index+1] if not s[2]])


def source_state():
    state = panel.state()
    for key in ('objects', 'dirty'):
        del state['stable'][key]
    state['matrix'] = list(map(tuple, C.edit_object.matrix_world))
    assert [o.name for o in C.objects_in_mode] == ['Panel']
    return state


def ids(obj):
    return obj.session_uid, obj.data.session_uid


def displace(stage):
    source = C.edit_object
    copy, = (obj for obj in C.scene.objects if obj != source)
    h = history()
    origin = source.matrix_world.copy()
    shifted = origin.copy()
    shifted.translation.y += 3
    before = list(map(tuple, copy.matrix_world))
    assert origin.is_identity and copy.mode == 'OBJECT' and not copy.select_get()
    assert copy.data != source.data and copy.data.users == 1
    assert copy.matrix_world == origin or (stage in ('redo', 'exit-redo') and copy.matrix_world == shifted)
    if copy.matrix_world == origin:
        copy.matrix_world = shifted
        C.view_layer.update()
    assert copy.matrix_world == shifted and history() == h
    return before


def capture(stage, masks, moved, route=()):
    win, = C.window_manager.windows
    left, right = areas = panel.views(win)
    with context(win, left):
        C.view_layer.update()
        before = displace(stage) if moved and stage != 'exit' else None
    for area in areas:
        area.tag_redraw()
    yield from panel.settle(24)
    path = ROOT / (stage + '.png')
    with context(win, left):
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        source, h = source_state(), history()
        copies = [base.copy_state(o) for o in C.scene.objects if o != C.edit_object]
        identities = {o.name: ids(o) for o in C.scene.objects}
        assert len(copies) == int(moved)
        if moved:
            copy, = copies
            stable = source['stable']
            assert copy['independent'] and not copy['selected'] and copy['mode'] == 'OBJECT'
            assert copy['vertices'] == stable['vertices'] and copy['faces'] == stable['faces']
            assert copy['edges'] == [sorted(e) for e in stable['edges']] and copy['attrs'] == stable['attrs']
            assert copy['matrix'] == [(1., 0., 0., 0.), (0., 1., 0., 3.), (0., 0., 1., 0.), (0., 0., 0., 1.)]
    samples, views, targets, failures = [], [], [], {}
    for side, (area, mask) in enumerate(zip(areas, masks, strict=True)):
        with context(win, area):
            v, layer = C.space_data, C.view_layer
            assert v.shading.type == 'SOLID' and not v.shading.show_xray
            local = bool(v.local_view)
            members = sorted(o.name for o in layer.objects if local and o.evaluated_get(layer.depsgraph).local_view_get(v))
            state = dict(local=local, members=members, mask=tuple(v.axismeld_isolate_faces() or ()),
                         counts=tuple(v.axismeld_isolate_counts() or ()), session=v.axismeld_isolate_session,
                         visible=sorted(o.name for o in layer.objects if o.visible_get(view_layer=layer, viewport=v)))
            views.append(state)
            counts = (len(mask), 14, 0, 0, 0) if mask else ()
            if (local != bool(mask) or state['mask'] != mask or state['counts'] != counts or
                    bool(state['session']) != local or members != (['Panel'] if mask else [])):
                failures['scope-' + str(side)] = state
            for offset in (0, 3):
                sites = [(.45, 1.5)] + [(x, y + offset) for x, y in SITES]
                samples.append([base.point(area, xy) for xy in sites])
                targets.append((mask or FULL) if moved or not offset else ())
    pixels = base.contrast(path, samples)
    for label, values, faces in zip(LABELS, pixels, targets, strict=True):
        bad = judge(values, faces)
        if bad:
            failures[label] = bad
    base.record(stage, views=views, ids=identities, source=source, copies=copies, beforeProbe=before,
                stack=h, sites=samples, targets=targets, pixels=pixels, image=base.digest(path),
                failures=failures, calls=route)
    print('PIXELS', stage, failures, flush=True)
    return source, copies, identities, h


def tap(area_index, key):
    win, = C.window_manager.windows
    area = panel.views(win)[area_index]
    x, y = base.point(area, (0, 1.5))
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from panel.settle(5)
    original = modeling_adapter.run
    calls = []

    def trace(ctx, command, **kwargs):
        result = original(ctx, command, **kwargs)
        calls.append(dict(command=command, area=ctx.area == area, result=sorted(result)))
        return result

    if key == 'D':
        modeling_adapter.run = trace
    try:
        print('INPUT', area_index, key, flush=True)
        for button, value in (('LEFT_CTRL', 'PRESS'), (key, 'PRESS'), (key, 'RELEASE'), ('LEFT_CTRL', 'RELEASE')):
            win.event_simulate(type=button, value=value, ctrl=not (button == 'LEFT_CTRL' and value == 'RELEASE'),
                               x=x, y=y)
        yield from panel.settle(18)
    finally:
        if key == 'D':
            modeling_adapter.run = original
    if key == 'D':
        assert calls == [dict(command='edit.duplicate', area=True, result=['FINISHED'])], calls
    return calls


def suite():
    yield from panel.settle(14)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    C.preferences.edit.use_global_undo = True
    win, = C.window_manager.windows
    win.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle()
    assert C.window_manager.keyconfigs.active.name == preset
    yield from panel.split(win)
    left, right = areas = panel.views(win)
    with context(win, left):
        grid.setup()
        C.tool_settings.mesh_select_mode = (False, False, True)
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    for area in areas:
        with context(win, area):
            panel.configure(area)
            C.space_data.region_3d.view_location = (0, 1.5, 0)
    yield from panel.settle(14)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.5, 0))[0] - panel.project(area, (-3.5, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.79 * r.width, 1.03 * r.height)
        area.tag_redraw()
    yield from panel.settle(12)
    for area in areas:
        assert panel.project(area, (1, 0))[0] - panel.project(area, (0, 0))[0] >= 48
    x, y = base.point(left, (-2., -.5))
    for button, value, wait in (('MOUSEMOVE', 'NOTHING', 5), ('LEFTMOUSE', 'PRESS', 2), ('LEFTMOUSE', 'RELEASE', 10)):
        win.event_simulate(type=button, value=value, x=x, y=y)
        yield from panel.settle(wait)
    x, y = base.point(left, (0, 1.5))
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from panel.settle(5)
    with context(win, left):
        assert bpy.ops.ed.undo_push(message=ANCHOR) == {'FINISHED'}
    original, _, origin, anchor = yield from capture('ordinary', ((), ()), False)
    assert original['selection']['FACE'] == [1] and anchor['visible'][-1] == ANCHOR
    masks = (base.WEST, base.EAST)
    for area, mask in zip(areas, masks, strict=True):
        with context(win, area):
            assert C.space_data.axismeld_restore_faces(mask)
    state, _, initial, h = yield from capture('isolated', masks, False)
    assert state == original and origin == initial and h == anchor
    copy_id = old = step = None
    for stage in stages(CASE)[2:]:
        if stage == 'exit':
            masks = ((), base.EAST)
        side, key = {'copy': (0, 'D'), 'undo': (1, 'Z'), 'redo': (0, 'Y'), 'fork': (0, 'Z'),
                     'branch': (1, 'D'), 'exit': (0, 'ONE'), 'exit-undo': (1, 'Z'),
                     'exit-redo': (0, 'Y')}[stage]
        route = yield from tap(side, key)
        state, copies, identities, h = yield from capture(stage, masks, key != 'Z', route)
        assert state == original and identities['Panel'] == origin['Panel'], stage
        if key == 'Z':
            assert h['index'] == anchor['index'] and h['visible'] == anchor['visible']
            assert h['redo'] and h['steps'] == step['steps']
            continue
        assert h['visible'][:-1] == anchor['visible'] and h['index'] > anchor['index'] and not h['redo']
        obj, = copies
        current = identities[obj['name']]
        if key == 'D':
            if stage == 'branch':
                assert all(a != b for a, b in zip(copy_id, current)), 'Abandoned copy reused'
            copy_id, old, step = current, obj, h
        else:
            assert current == copy_id and old == obj and step == h, stage
    print('MASKED_HISTORY_OK', CASE, flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import numpy as np
    from axismeld import modeling_adapter

    directory, CASE, flag = sys.argv[-3:]
    assert flag == 'filtered' and CASE in CASES
    sys.path.insert(0, directory)
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_loop_events as grid
    import axismeld_duplicate_scope as base

    assert all(Path(m.__file__).resolve().parent == Path(directory) for m in (panel, grid, base))
    ROOT, C = panel.ROOT, bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    grid.C, grid.bpy = C, bpy
    base.C, base.panel, base.bpy, base.np = C, panel, bpy, np
    base.ROOT, base.MODE, base.steps = ROOT, CASE, suite()
    bpy.app.timers.register(base.tick, first_interval=1.0)
