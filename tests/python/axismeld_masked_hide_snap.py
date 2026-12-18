# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Change copy visibility during a single translate, with an ordinary viewport as control."""
import argparse
import json
from pathlib import Path
import sys

SCRIPT = Path(__file__).resolve()
SIDES = ('right', 'left')
STEPS = (('hit', -2.04, 1.5), ('hide', -1.74, .32), ('show', -1.43, 1.5))


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('blender', 'output', 'fixtures'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    fixtures, exe, root = (p.resolve() for p in (args.fixtures, args.blender, args.output))
    assert exe.is_file() and not root.is_relative_to(exe.parent)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private, isolated_environment
    from axismeld_isolate_snap_events import digest, compare
    files = [fixtures / ('axismeld_' + name + '.py') for name in (
        'masked_snap', 'panel_isolate_window', 'duplicate_scope', 'isolate_snap_events',
        'monitor_runner', 'test_environment')]

    def hashes():
        return dict(binary=digest(exe), script=digest(SCRIPT), helpers={p.name: digest(p) for p in files})

    result = dict(passed=False, **hashes())
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    try:
        cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
               '--python', str(SCRIPT), '--', str(fixtures), 'filtered']
        env = isolated_environment(root)
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        result.update(run_private(cmd, env, log, timeout=150))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1800:])
        rows = [json.loads(s) for s in (root / 'states.jsonl').read_text('utf8').splitlines()]
        result['depths'] = {r['stage']: r['actual'][2] for r in rows if 'actual' in r}
        assert result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
        assert b'SNAP_DONE' in data and data.rstrip().endswith(b'Blender quit')
        assert not any(s in data for s in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
        assert [r['stage'] for r in rows] == ['setup'] + [
            side + '-' + name for side in SIDES for name in ('hit', 'hide', 'show', 'cancelled')]
        for i, side in enumerate(SIDES):
            group = rows[1+4*i:4+4*i]
            assert len({r['modal'] for r in group}) == 1 and group[0]['modal']
            assert all(r[k] == rows[0][k] for k in ('uid', 'mesh', 'session') for r in group)
            for row, (name, x, z) in zip(group, STEPS, strict=True):
                assert row['hidden'] == (name == 'hide') and row['visibleRight'] != row['hidden']
                assert not row['errors'] and not compare('face', (x, 3.16, z), row['actual'], row['scale'])
                assert digest(root / (row['stage'] + '.png')) == row['image']
        assert all(result[k] == v for k, v in hashes().items())
        result['passed'] = True
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')


def suite():
    yield from panel.settle(12)
    win, = C.window_manager.windows
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(10)
    assert C.window_manager.keyconfigs.active.name == preset
    yield from panel.split(win)
    left, right = panel.views(win)

    def context(area):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    def send(area, xy, key=None, ctrl=False):
        x, y = base.point(area, xy)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from panel.settle(7)
        if key:
            if ctrl:
                win.event_simulate(type='LEFT_CTRL', value='PRESS', ctrl=True, x=x, y=y)
            for value in ('PRESS', 'RELEASE'):
                win.event_simulate(type=key, value=value, ctrl=ctrl, x=x, y=y)
            if ctrl:
                win.event_simulate(type='LEFT_CTRL', value='RELEASE', x=x, y=y)
            yield from panel.settle(12)

    with context(left):
        snap.prepare()
        source = C.edit_object
        assert set(C.scene.objects.keys()) == {'Panel', 'Control'} and source.matrix_world.is_identity
    for area in (left, right):
        with context(area):
            panel.configure(area)
            C.space_data.region_3d.view_location = (0., 1.5, 0.)
    yield from panel.settle(14)
    for area in (left, right):
        r = panel.region(area)
        span = panel.project(area, (3.4, 0))[0] - panel.project(area, (-3.4, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.81*r.width, 1.02*r.height)
        area.tag_redraw()
    yield from panel.settle(14)
    start = fixture.POINTS[snap.SOURCE][:2]
    yield from send(left, start, 'ONE', True)
    yield from send(left, start, 'D', True)
    with context(left):
        copy, = [o for o in C.scene.objects if o.name not in {'Panel', 'Control'}]
        assert copy.mode == 'OBJECT' and not copy.select_get() and copy.matrix_world == source.matrix_world
        copy.location = fixture.OFFSET
        C.view_layer.update()
        snap.select_source()
        tools = C.tool_settings
        tools.use_snap_nonedit = True
        tools.use_snap_selectable = False
        tools.snap_elements = {'FACE'}
        session = C.space_data.axismeld_isolate_session
    yield from panel.settle(14)
    with context(left):
        original, moved = panel.state(), base.copy_state(copy)
        assert session and moved['independent'] and moved['vertices'] == original['stable']['vertices']
        assert original['selection'] == dict(POINT=[snap.SOURCE], EDGE=[], FACE=[])
        snap.log('setup', uid=copy.session_uid, mesh=copy.data.session_uid, session=session,
                 source=original, copy=moved)
    km = C.window_manager.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    trigger = km.keymap_items.new('transform.translate', 'F20', 'PRESS')
    failures = []
    try:
        C.window_manager.keyconfigs.update()
        for side, area in zip(SIDES, (right, left), strict=True):
            scale = panel.project(area, (1, 0))[0] - panel.project(area, (0, 0))[0]
            assert scale > 40
            yield from send(area, start, 'F20')
            op, = win.modal_operators
            modal = op.as_pointer()
            assert op.bl_idname == 'TRANSFORM_OT_translate'
            for name, x, z in STEPS:
                stage = side + '-' + name
                hidden = name == 'hide'
                if name != 'hit':
                    with context(right):
                        copy.hide_set(hidden)
                        C.view_layer.update()
                    yield from panel.settle(8)
                for _ in range(2):
                    yield from send(area, (x, 3.16))
                with context(area):
                    op, = win.modal_operators
                    assert op.as_pointer() == modal and op.bl_idname == 'TRANSFORM_OT_translate'
                    lv, rv = left.spaces.active, right.spaces.active
                    assert lv.axismeld_isolate_session == session and not rv.local_view
                    with context(left):
                        assert tuple(lv.axismeld_isolate_faces()) == (0, 2)
                        assert not copy.evaluated_get(C.view_layer.depsgraph).local_view_get(lv)
                    visible = copy.visible_get(viewport=rv)
                    assert copy.hide_get() == hidden and visible != hidden
                    assert tools.use_snap and tools.use_snap_nonedit and not tools.use_snap_selectable
                    assert tools.snap_elements == {'FACE'} and not copy.hide_viewport
                    current = panel.state()
                    path = ROOT / (stage + '.png')
                    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
                    actual = current['stable']['vertices'][snap.SOURCE]
                    errors = snap.compare('face', (x, 3.16, z), actual, scale)
                    snap.log(stage, actual=actual, scale=scale, modal=modal, hidden=hidden,
                             visibleRight=visible, hideSelect=copy.hide_select,
                             onlySelectable=tools.use_snap_selectable, hideViewport=copy.hide_viewport,
                             uid=copy.session_uid, mesh=copy.data.session_uid, session=session,
                             image=snap.digest(path), errors=errors)
                    current['stable']['vertices'][snap.SOURCE] = original['stable']['vertices'][snap.SOURCE]
                    objects = current['stable']['objects']
                    index, = [i for i, item in enumerate(objects) if item[0] == copy.name]
                    item = objects[index]
                    assert item[5] == hidden
                    objects[index] = (*item[:5], False, *item[6:])
                    assert current == original and base.copy_state(copy) == moved
                    if errors:
                        failures.append(stage)
            yield from send(area, (x, 3.16), 'ESC')
            with context(area):
                assert not win.modal_operators and panel.state() == original and base.copy_state(copy) == moved
                assert lv.axismeld_isolate_session == session and not rv.local_view
                snap.log(side + '-cancelled', session=session)
    finally:
        km.keymap_items.remove(trigger)
    assert not failures, failures


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bmesh
    import bpy
    directory, mode = sys.argv[-2:]
    sys.path.insert(0, directory)
    import axismeld_masked_snap as fixture
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_snap_events as snap
    import axismeld_duplicate_scope as base

    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    assert all(Path(m.__file__).resolve().parent == Path(directory) for m in (panel, snap, base, fixture))
    ROOT, C = panel.ROOT, bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    base.C, base.bpy, base.panel = C, bpy, panel
    snap.C, snap.bpy, snap.bmesh, snap.panel, snap.ROOT = C, bpy, bmesh, panel, ROOT
    snap.POINTS, snap.steps = fixture.POINTS, suite()
    bpy.app.timers.register(snap.tick, first_interval=1.)
