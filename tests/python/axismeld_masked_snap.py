# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify native face and vertex snaps on a displaced edit-mode duplicate in two views."""
import argparse
import json
from pathlib import Path
import sys


SCRIPT = Path(__file__).resolve()
RECTS = ((-2.35, -1.15, .75, 0.), (-.65, .55, .75, .65), (.95, 2.15, .75, .32))
POINTS = [(x, y, z) for a, b, h, z in RECTS for x, y in ((a, -h), (b, -h), (b, h), (a, h))]
OFFSET = (0., 3., 1.5)


def plan(case, baseline):
    for mode in ('face', 'vertex'):
        if case not in ('all', mode):
            continue
        for index, (a, b, height, depth) in enumerate(RECTS[:2]):
            x, y = (b, height) if mode == 'vertex' else ((a + b) / 2 + .13, .16)
            for side in ('left', 'right'):
                hit = side == 'right' or (not baseline and index == 0)
                z = depth + OFFSET[2] if hit else POINTS[8][2]
                target_x = x
                if mode == 'vertex' and index == 1 and side == 'left' and not baseline:
                    target_x, z = RECTS[2][0], RECTS[2][3] + OFFSET[2]
                yield f'{mode}-{index}-{side}', mode, side, (target_x, y + OFFSET[1], z)
        if mode == 'vertex':
            for side in ('left', 'right'):
                a, _, height, depth = RECTS[1]
                z = depth + OFFSET[2] if side == 'right' else POINTS[8][2]
                yield 'vertex-gap-' + side, mode, side, (a, height + OFFSET[1], z)


def cursor_xy(name, target):
    # Probe the same excluded corner in both views, even when its visible neighbor wins.
    if name.startswith('vertex-1-'):
        return RECTS[1][1], RECTS[1][2] + OFFSET[1]
    return target[:2]


def gap_valid(name, gap):
    if name.startswith('vertex-1-'):
        return type(gap) is int and 0 < gap < 30
    if name.startswith('vertex-gap-'):
        return type(gap) is int and gap > 30
    return gap is None


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('all', 'face', 'vertex'), default='all')
    parser.add_argument('--baseline', action='store_true', help='Require all four isolated copy snaps to miss')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private, isolated_environment
    from axismeld_isolate_snap_events import digest, compare

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    files = [fixtures / ('axismeld_' + n + '.py') for n in
             ('panel_isolate_window', 'isolate_snap_events', 'duplicate_scope')]

    def hashes():
        return dict(binary=digest(exe), script=digest(SCRIPT), helpers={p.name: digest(p) for p in files})

    result = dict(case=args.case, baseline=args.baseline, passed=False, candidate_passed=False,
                  baseline_reproduced=False, **hashes())
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    try:
        env = isolated_environment(root)
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
               '--python', str(SCRIPT), '--', str(fixtures), args.case, str(int(args.baseline)), 'filtered']
        result.update(run_private(cmd, env, log, timeout=150))
        text = log.read_bytes()
        sys.stdout.buffer.write(text[-1600:])
        rows = [json.loads(line) for line in (root / 'states.jsonl').read_text('utf8').splitlines()]
        trials = result['trials'] = [row for row in rows if row['stage'] == 'preview']
        result['failures'] = {row['name']: row['errors'] for row in trials if row['errors']}
        assert result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
        assert b'SNAP_DONE' in text and text.rstrip().endswith(b'Blender quit')
        assert not any(t in text for t in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
        cases = list(plan(args.case, args.baseline))
        assert [r['stage'] for r in rows] == ['isolated', 'moved'] + ['start', 'preview', 'cancelled'] * len(cases)
        for i, (name, mode, side, target) in enumerate(cases):
            row = trials[i]
            assert all(r['name'] == name for r in rows[2+i*3:5+i*3])
            assert row['target'] == list(target) and len(row['actual']) == 3
            assert row['cursor'] == list(cursor_xy(name, target)) and gap_valid(name, row['gap_px']), name
            assert not compare(mode, target, row['actual'], row['pixels_per_unit']), name
            assert digest(root / (name + '.png')) == row['image']
        assert not result['failures'] and all(result[k] == v for k, v in hashes().items())
        result.update(passed=True, baseline_reproduced=args.baseline, candidate_passed=not args.baseline)
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')


def suite():
    yield from panel.settle(12)
    win, = C.window_manager.windows
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(10)
    wm = C.window_manager
    assert wm.keyconfigs.active.name == preset
    yield from panel.split(win)
    areas = panel.views(win)
    views = dict(zip(('left', 'right'), areas, strict=True))

    def context(side='left'):
        area = views[side]
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context():
        snap.prepare()
        source = C.edit_object
        assert source.matrix_world.is_identity and source.name == 'Panel'
        initial = set(C.scene.objects.keys())
        assert initial == {'Panel', 'Control'}
    for side, area in views.items():
        with context(side):
            panel.configure(area)
            C.space_data.region_3d.view_location = (0., 1.5, 0.)
    yield from panel.settle(14)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.4, 0))[0] - panel.project(area, (-3.4, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.81*r.width, 1.02*r.height)
        area.tag_redraw()
    yield from panel.settle(14)
    layout = panel.layout(areas)
    scale = panel.project(areas[0], (1, 0))[0] - panel.project(areas[0], (0, 0))[0]
    assert scale > 40
    position = [0, 0]

    def event(kind, value='PRESS', **kw):
        win.event_simulate(type=kind, value=value, x=position[0], y=position[1], **kw)

    def move(side, point):
        position[:] = base.point(views[side], point[:2])
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(7)

    def ctrl(key):
        event('LEFT_CTRL', ctrl=True)
        event(key, ctrl=True)
        event(key, 'RELEASE', ctrl=True)
        event('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(16)

    def scopes():
        values = {}
        for side in views:
            with context(side):
                v, layer = C.space_data, C.view_layer
                local = bool(v.local_view)
                mask = tuple(v.axismeld_isolate_faces() or ())
                members = sorted(o.name for o in layer.objects if local and o.evaluated_get(layer.depsgraph).local_view_get(v))
                assert (local, mask, members) == ((True, (0, 2), ['Panel']) if side == 'left' else (False, (), []))
                values[side] = dict(local=local, mask=mask, members=members,
                                    visible=sorted(o.name for o in layer.objects if o.visible_get(viewport=v)))
        return values

    start = POINTS[snap.SOURCE]
    yield from move('left', start)
    yield from ctrl('ONE')
    snap.log('isolated', scopes=scopes(), layout=layout)
    with context():
        prior = panel.state()
    yield from ctrl('D')
    with context():
        C.view_layer.update()
        name, = set(C.scene.objects.keys()) - initial
        copy = C.scene.objects[name]
        assert C.edit_object == source and copy.mode == 'OBJECT' and not copy.select_get()
        assert source.data != copy.data and copy.data.users == 1 and copy.matrix_world == source.matrix_world
        data = base.copy_state(copy)
        assert data['vertices'] == prior['stable']['vertices'] and data['faces'] == prior['stable']['faces']
        assert data['attrs'] == prior['stable']['attrs'] and data['edges'] == [sorted(e) for e in prior['stable']['edges']]
        copy.location = OFFSET
        C.view_layer.update()
        snap.select_source()
        C.tool_settings.use_snap_nonedit = True
        C.tool_settings.use_snap_selectable = False
        moved = base.copy_state(copy)
        assert tuple(copy.matrix_world.translation) == OFFSET
    yield from panel.settle(14)
    with context():
        before = panel.state()
        assert before['selection'] == dict(POINT=[snap.SOURCE], EDGE=[], FACE=[]) and not before['stable']['hidden']
        assert before['stable']['vertices'] == data['vertices']
    snap.log('moved', scopes=scopes(), copy=moved, state=before, baseline=BASELINE)
    km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    trigger = km.keymap_items.new('transform.translate', 'F20', 'PRESS')
    try:
        wm.keyconfigs.update()
        for name, mode, side, target in plan(CASE, BASELINE):
            with context(side):
                tools = C.tool_settings
                tools.snap_elements = {snap.MODES[mode]}
                assert tools.use_snap and tools.use_snap_nonedit and not tools.use_snap_selectable
                assert tools.snap_elements == {snap.MODES[mode]}
            yield from move(side, start)
            event('F20')
            event('F20', 'RELEASE')
            yield from panel.settle(6)
            owners = [op.bl_idname for op in win.modal_operators]
            snap.log('start', name=name, owners=owners, pixel=position)
            assert owners == ['TRANSFORM_OT_translate']
            cursor = cursor_xy(name, target)
            yield from move(side, cursor)
            gap = None
            if name.startswith(('vertex-1-', 'vertex-gap-')):
                neighbor = RECTS[2][0] if name.startswith('vertex-1-') else RECTS[0][1]
                gap = abs(base.point(views[side], (neighbor, cursor[1]))[0] - position[0])
                assert gap_valid(name, gap), (name, gap)
            event('MOUSEMOVE', 'NOTHING')
            yield from panel.settle(8)
            with context(side):
                current = panel.state()
                path = ROOT / (name + '.png')
                assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
            xyz = current['stable']['vertices'][snap.SOURCE]
            errors = snap.compare(mode, target, xyz, scale)
            current['stable']['vertices'][snap.SOURCE] = before['stable']['vertices'][snap.SOURCE]
            if current != before:
                errors.append('other-mesh-state')
            owners = [op.bl_idname for op in win.modal_operators]
            snap.log('preview', name=name, target=target, actual=xyz, errors=errors, pixel=position,
                     cursor=cursor, gap_px=gap,
                     owners=owners, scopes=scopes(), pixels_per_unit=scale, image=snap.digest(path))
            assert owners == ['TRANSFORM_OT_translate']
            event('ESC')
            event('ESC', 'RELEASE')
            yield from panel.settle(8)
            assert not win.modal_operators
            with context(side):
                assert panel.state() == before and base.copy_state(copy) == moved
            snap.log('cancelled', name=name, scopes=scopes())
    finally:
        km.keymap_items.remove(trigger)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bmesh
    import bpy
    directory, CASE, baseline, flag = sys.argv[-4:]
    sys.path.insert(0, directory)
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_snap_events as snap
    import axismeld_duplicate_scope as base

    assert flag == 'filtered' and baseline in ('0', '1') and snap.SOURCE == 8
    assert all(Path(m.__file__).resolve().parent == Path(directory) for m in (panel, snap, base))
    BASELINE, ROOT, C = baseline == '1', panel.ROOT, bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute and not bpy.app.timers.is_registered(panel.tick)
    base.C, base.bpy, base.panel = C, bpy, panel
    snap.C, snap.bpy, snap.bmesh, snap.panel, snap.ROOT = C, bpy, bmesh, panel, ROOT
    snap.POINTS, snap.steps = POINTS, suite()
    bpy.app.timers.register(snap.tick, first_interval=1.0)
