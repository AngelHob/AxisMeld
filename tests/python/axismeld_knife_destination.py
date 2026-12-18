# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Continue a live Knife stroke on a differently projected workspace in one disposable private window."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()


def hashes(files):
    values = {}
    for path in files:
        with path.open('rb') as stream:
            values[path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return values


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    files = [exe, SCRIPT, fixtures / 'axismeld_knife_workspace.py', fixtures / 'axismeld_knife_duplicate_handoff.py',
             fixtures / 'axismeld_panel_isolate_window.py']
    result = dict(passed=False, case='destination', hashes=hashes(files))
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), 'filtered']
    try:
        try:
            result.update(run_private(cmd, isolated_environment(root), log, timeout=90))
        except Exception:
            result['launchError'] = traceback.format_exc()
            raise
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2200:])
        trace = root / 'history.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['visible'] = {r['stage']: r['visible'] for r in rows}
        result['stages'] = [r['stage'] for r in rows]
        expected = ['ready', 'preflight-away', 'preflight-return', 'anchor', 'preview']
        expected.extend(['duplicate', 'destination', 'point4', 'point5', 'continued', 'finish-Q', 'undo', 'redo'])
        images = [root / (stage + '.png') for stage in ('duplicate', 'destination', 'continued', 'finish-Q')]
        result['images'] = hashes(path for path in images if path.is_file() and path.stat().st_size)
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and len(result['images']) == 4 and result['stages'] == expected and result['hashes'] == hashes(files)
                            and b'KNIFE_DESTINATION_OK' in data and b'KNIFE_WORKSPACE_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)



def projection(label):
    area, = panel.views(C.window)
    assert C.area == area and len([r for r in area.regions if r.type == 'WINDOW']) == 1
    view = area.spaces.active
    rv = view.region_3d
    assert not view.local_view and not view.region_quadviews and rv.view_perspective == 'ORTHO'
    assert not rv.use_clip_planes and abs(rv.view_rotation.w) > .999999
    obj, = C.objects_in_mode
    assert obj == C.edit_object and obj.visible_get(view_layer=C.view_layer, viewport=view)
    assert obj.matrix_world.is_identity
    region = panel.region(area)
    def project(xy):
        x, y = panel.project(area, xy)
        assert 20 < x < region.width - 20 and 20 < y < region.height - 20
        return (x + region.x, y + region.y)
    pixels = [project(xy) for xy in live.MESH + live.HITS + live.MORE]
    ws.note('PROJECTION', stage=label, layout=ws.layout(), distance=rv.view_distance,
            center=list(rv.view_location), pixels=pixels)
    return pixels


def screenshot(stage):
    assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / (stage + '.png'))) == {'FINISHED'}


def suite():
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    source, origin = C.workspace, ws.layout()
    assert not C.screen.is_temporary and not C.screen.show_fullscreen
    assert bpy.ops.workspace.duplicate('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from panel.settle(16)
    other, destination = C.workspace, ws.layout()
    assert other.get('axismeld_maya_layout') == 1 and all(a != b for a,b in zip(origin,destination))
    yield from ws.switch(source, origin)
    name = live.prepare(C.area, cut_face=True)
    yield from panel.settle(12)
    ready, baseline = ws.record('ready')
    original = live.validate(ready, name)

    source_pixels = projection('ready')
    yield from ws.switch(other, destination)
    panel.configure(C.area)
    rv = C.space_data.region_3d
    rv.view_location = (1.2, .55, 0)
    rv.view_distance = 12.6
    C.area.tag_redraw()
    yield from panel.settle(12)
    target_pixels = projection('preflight-away')
    del rv
    offsets = [math.dist(a, b) for a, b in zip(source_pixels[-2:], target_pixels[-2:])]
    ws.note('DISPLACEMENT', pixels=offsets)
    assert min(offsets) >= 40

    def record(stage):
        row, hist = ws.record(stage)
        assert all(hist[k] == baseline[k] for k in ('window', 'scene', 'layer'))
        assert row['ids'][name] == ready['ids'][name]
        return row, hist

    away, _ = record('preflight-away')
    assert live.validate(away, name) == original
    yield from ws.switch(source, origin)
    back, _ = record('preflight-return')
    assert live.validate(back, name) == original and projection('preflight-return') == source_pixels
    assert bpy.ops.ed.undo_push(message=ws.ANCHOR) == {'FINISHED'}
    row, anchor = record('anchor')
    assert live.validate(row, name) == original and anchor['visible'][-1] == ws.ANCHOR
    win = C.window
    point = [0, 0]

    def event(key, value='PRESS', **kw):
        win.event_simulate(type=key, value=value, x=point[0], y=point[1], **kw)

    def move(xy):
        area = C.area
        region = panel.region(area)
        x, y = panel.project(area, xy)
        assert 20 < x < region.width - 20 and 20 < y < region.height - 20
        point[:] = x + region.x, y + region.y
        ws.note('MOVE', xy=xy, pixel=point, layout=ws.layout())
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

    yield from move(live.HITS[0])
    yield from tap('X', shift=True)
    assert C.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.knife'
    def click(xy):
        yield from move(xy)
        event('LEFTMOUSE')
        yield from panel.settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(4)
        assert [op.bl_idname for op in win.modal_operators] == [live.KNIFE]
    for xy in live.HITS:
        yield from click(xy)
    yield from move((0, -2))
    row, history = record('preview')
    assert live.validate(row, name, live=True) == original

    yield from tap('D')
    row, history = record('duplicate')
    ids = row['ids']
    pending = live.validate(row, name, live=True, copies=1)
    assert pending[name] == original[name]
    assert len({v[0] for v in ids.values()}) == len({v[1] for v in ids.values()}) == 2

    def unchanged(row, hist):
        assert hist['steps'] == anchor['steps'] and hist['active'] == anchor['active']
        assert not any(hist[k] for k in ('undo', 'redo', 'history'))
        assert row['ids'] == ids and live.validate(row, name, live=True, copies=1) == pending

    unchanged(row, history)
    screenshot('duplicate')
    yield from ws.switch(other, destination)
    row, hist = record('destination')
    screenshot('destination')
    unchanged(row, hist)
    assert projection('destination') == target_pixels
    ws.check_old_view(source, origin)
    for index, (xy, pixel) in enumerate(zip(live.MORE, target_pixels[-2:], strict=True), 4):
        assert ws.layout() == destination and projection('before-' + str(index)) == target_pixels
        yield from click(xy)
        assert tuple(point) == pixel
        unchanged(*record('point' + str(index)))
    yield from move((-1.4, 2))
    unchanged(*record('continued'))
    screenshot('continued')
    assert ws.layout() == destination
    yield from tap('Q', ctrl=False)
    row, final = record('finish-Q')
    screenshot('finish-Q')
    assert ws.layout() == destination and row['ids'] == ids
    meshes = live.validate(row, name, copies=1, cut=True)
    assert all(meshes[k] == pending[k] for k in pending if k != name)
    assert final['visible'][:-1] == anchor['visible'] and final['undo'] and final['history']
    yield from tap('Z')
    row, undo = ws.record('undo')
    assert live.validate(row, name) == original and undo['visible'] == anchor['visible']
    assert undo['redo'] and C.workspace.name == final['workspace']
    yield from tap('Y')
    row, redo = ws.record('redo')
    assert live.validate(row, name, copies=1, cut=True) == meshes
    assert redo['visible'] == final['visible'] and C.workspace.name == final['workspace']
    print('KNIFE_DESTINATION_OK', flush=True)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bpy
    import bmesh

    fixtures, mode = sys.argv[-2:]
    sys.path.insert(0, fixtures)
    import axismeld_knife_workspace as ws
    import axismeld_panel_isolate_window as panel
    import axismeld_knife_duplicate_handoff as live
    assert Path(ws.__file__).resolve() == Path(fixtures) / 'axismeld_knife_workspace.py'
    assert Path(live.__file__).resolve() == Path(fixtures) / 'axismeld_knife_duplicate_handoff.py'
    assert Path(panel.__file__).resolve() == Path(fixtures) / 'axismeld_panel_isolate_window.py'
    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = False
    live.CUT_FACE = live.CONTINUE_CUT = live.CLEAR_AFTER = True
    ws.C, ws.panel, ws.live, ws.bpy = C, panel, live, bpy
    ws.steps = suite()
    bpy.app.timers.register(ws.tick, first_interval=1.0)
