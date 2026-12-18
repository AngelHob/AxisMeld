# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Sample a translated Ctrl+D copy and its uncut source in isolated and ordinary views."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
PROBES = ('rear', 'overlap', 'front', 'side')
SAMPLES = (
    ('right', 'rear'), ('right', 'overlap'), ('right', 'front'), ('right', 'side'),
    ('right', 'empty'), ('left', 'source'), ('left', 'rear'), ('left', 'overlap'),
    ('left', 'front'), ('left', 'side'), ('right', 'overlap'),
    ('restored', 'overlap'), ('restored', 'front'), ('restored', 'side'), ('restored', 'source'),
)
COPY_SLOTS = ('MovedFront', 'MovedUnused', 'MovedSide', 'MovedRear')
XRAY_SAMPLES = (
    ('left', 'rear'), ('left', 'overlap'), ('left', 'front'), ('left', 'side'),
    ('right', 'overlap'), ('right', 'front'), ('right', 'side'), ('left', 'source'),
    ('left', 'overlap'), ('left', 'front'), ('restored', 'overlap'),
)
XRAY_OFF = 8


def wanted(case, side, site, baseline):
    if site == 'source':
        if case == 'object':
            return 'Panel'
        return 'PickRear' if side == 'left' else 'PickFront'
    if site == 'empty' or (side == 'left' and (baseline or site in {'front', 'side'})):
        return None
    if case == 'object':
        return 'COPY'
    if site == 'rear' or side == 'left':
        return 'MovedRear'
    return 'MovedSide' if site == 'side' else 'MovedFront'


def pixel_failures(rows, baseline):
    errors = []
    for row in rows:
        for site, value in zip(PROBES, row['contrast'], strict=True):
            shown = wanted('object', row['side'], site, baseline) is not None
            if not (value > .12 if shown else value < .06):
                errors.append((row['stage'], row['side'], site, value))
    return errors


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=('material', 'object'), default='material')
    parser.add_argument('--baseline', action='store_true')
    parser.add_argument('--xray', action='store_true', help='Toggle solid X-Ray on the isolated copy')
    args = parser.parse_args()
    if args.xray and args.baseline:
        parser.error('--xray requires native masked copies')
    samples = XRAY_SAMPLES if args.xray else SAMPLES
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    modules = [helper, fixtures / 'axismeld_masked_pick.py', fixtures / 'axismeld_duplicate_scope.py']
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    result = dict(case=args.case, baseline=args.baseline, binary=digest(exe), script=digest(SCRIPT),
                  helpers={p.name: digest(p) for p in modules}, passed=False, reproduced=False)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), args.case, str(int(args.baseline)), 'filtered']
    try:
        env = isolated_environment(root)
        env['AXISMELD_MASKED_XRAY'] = str(int(args.xray))
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        result.update(run_private(cmd, env, log, timeout=180))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2600:])
        trace = root / 'diagnostics.jsonl'
        records = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        rows = [r for r in records if r['stage'] == 'sample']
        result['last'] = records[-1] if records else None
        result['samplesChecked'] = len(rows)
        result['mismatches'] = [r for r in rows if r['actual'] != r['expected']]
        copies = [r for r in records if r['stage'] == 'duplicate']
        result['duplicate'] = copies[0] if len(copies) == 1 else None
        pixels = [r for r in records if r['stage'] in {'isolated', 'restored'}]
        result['pixelFailures'] = pixel_failures(pixels, args.baseline)
        if args.xray:
            toggles = [r for r in records if r['stage'] == 'xray']
            result['xray'] = toggles
            assert [r['enabled'] for r in toggles] == [True, False]
            assert toggles[0]['session'] == toggles[1]['session'] != 0
            assert [r['xray_left'] for r in rows] == [i < XRAY_OFF for i in range(len(samples))]
            for stage in ('solid-before', 'solid-again'):
                extra = [r for r in records if r['stage'] == stage]
                assert [r['side'] for r in extra] == ['left', 'right']
                result['pixelFailures'].extend(pixel_failures(extra, False))
                assert (root / (stage + '.png')).stat().st_size > 0
        ok = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and b'MOVED_PICK_DONE' in data and b'Traceback' not in data
              and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit')
              and [(r['side'], r['site']) for r in rows] == list(samples)
              and all(r['actual'] == wanted(args.case, r['side'], r['site'], args.baseline) for r in rows)
              and all((root / (s + '.png')).stat().st_size > 0 for s in ('isolated', 'restored'))
              and [(r['stage'], r['side']) for r in pixels] == [
                  ('isolated', 'left'), ('isolated', 'right'), ('restored', 'restored'), ('restored', 'right')]
              and len(copies) == 1 and copies[0]['uid'] != copies[0]['source']
              and (args.case != 'object' or all(
                  r['entries'] == [[copies[0]['name'], copies[0]['uid']]] for r in rows
                  if r['actual'] == 'COPY'))
              and not result['pixelFailures'] and not result['mismatches']
              and result['helpers'] == {p.name: digest(p) for p in modules}
              and result['script'] == digest(SCRIPT)
              and result['binary'] == digest(exe))
        result['reproduced' if args.baseline else 'passed'] = ok
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not ok:
        raise SystemExit(1)


def note(stage, **values):
    with (ROOT / 'diagnostics.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **values)), file=stream)
    print('PICK', stage, values, flush=True)


def suite():
    yield from panel.settle(12)
    win = next(w for w in C.window_manager.windows if not w.parent)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(10)
    assert C.window_manager.keyconfigs.active.name == preset
    yield from panel.split(win)
    areas = panel.views(win)
    left, right = areas

    def context(area, region=None):
        return C.temp_override(window=win, area=area, region=region or panel.region(area))

    def event(point, key='MOUSEMOVE', value='NOTHING', **mods):
        win.event_simulate(type=key, value=value, x=point[0], y=point[1], **mods)

    def toggle():
        event(empty)
        yield from panel.settle(4)
        event(empty, 'LEFT_CTRL', 'PRESS', ctrl=True)
        event(empty, 'ONE', 'PRESS', ctrl=True)
        event(empty, 'ONE', 'RELEASE', ctrl=True)
        event(empty, 'LEFT_CTRL', 'RELEASE')
        yield from panel.settle(14)

    def shot(name):
        with C.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (name + '.png'))) == {'FINISHED'}

    # The lower copy of the footprint is the edit source, the upper one is the new object.
    sites = {k: (panel.SITES[k][0], panel.SITES[k][1] + 3.) for k in PROBES}
    sites.update(source=panel.SITES['overlap'], empty=(.2, 1.5))
    panel.SITES = sites
    with context(left):
        node = pick.prepare()
    for area in areas:
        with context(area):
            panel.configure(area)
            C.space_data.region_3d.view_location = (0., 1.5, 0.)
    yield from panel.settle(16)
    for area in areas:
        r = panel.region(area)
        scale = panel.project(area, (1., 0))[0] - panel.project(area, (0., 0))[0]
        area.spaces.active.region_3d.view_distance *= scale / min(.82 * r.width / 6.8, .87 * r.height / 5.2)
        area.tag_redraw()
    yield from panel.settle(12)
    layout = panel.layout(areas)
    # Nearest independent face edge is .27 units away. Keep clear of the 14-pixel pick radius.
    assert panel.project(left, (1., 0))[0] - panel.project(left, (0., 0))[0] >= 64

    def point(area, site):
        x, y = layout['points'][site]
        r = panel.region(area)
        return x + r.x, y + r.y

    empty = point(left, 'empty')
    def geometry():
        state = panel.state()
        state['stable'].pop('dirty')
        # Edit-mode flush can materialize internal Mesh layers. Artist data is checked by panel.state.
        state['stable']['objects'] = [o[:-1] for o in state['stable']['objects']
                                     if o[0] in {'Panel', 'Control'}]
        state['matrix'] = list(map(tuple, C.edit_object.matrix_world))
        return state

    with context(left):
        before = geometry()
        assert before['selection']['FACE'] == [0] and before['active'] == ('FACE', 0)
        source = C.edit_object
        assert set(C.scene.objects.keys()) == {'Panel', 'Control'}
    yield from toggle()
    with context(left):
        assert tuple(C.space_data.axismeld_isolate_faces() or ()) == (0,)
        assert geometry() == before and not win.modal_operators
    event(empty)
    yield from panel.settle(4)
    for key, value in (('LEFT_CTRL', 'PRESS'), ('D', 'PRESS'), ('D', 'RELEASE'), ('LEFT_CTRL', 'RELEASE')):
        event(empty, key, value, ctrl=(key, value) != ('LEFT_CTRL', 'RELEASE'))
    yield from panel.settle(18)
    with context(left):
        assert not win.modal_operators and geometry() == before and C.edit_object == source
        moved, = [o for o in C.scene.objects if o.name not in {'Panel', 'Control'}]
        assert moved.mode == 'OBJECT' and not moved.select_get()
        assert moved.data != source.data and moved.data.users == source.data.users == 1
        transform = moved.matrix_world.copy()
        assert transform == source.matrix_world
        transform.translation.y += 3.
        moved.matrix_world = transform
        assert tuple(m.name for m in moved.data.materials) == pick.SLOTS
        for i, name in enumerate(COPY_SLOTS):
            moved.data.materials[i] = bpy.data.materials.new(name)
        C.view_layer.update()
        note('duplicate', name=moved.name, uid=moved.session_uid, mesh=moved.data.session_uid,
             source=source.session_uid, selection=before['selection'], history=before['history'],
             matrix=list(map(tuple, transform)), sites=layout['points'])
    yield from panel.settle(24)
    xray = os.environ.get('AXISMELD_MASKED_XRAY') == '1'
    session = left.spaces.active.axismeld_isolate_session

    def toggle_xray(enabled):
        km = C.window_manager.keyconfigs.user.keymaps['3D View']
        key = next(k.type for k in km.keymap_items if k.active and k.idname == 'view3d.toggle_xray'
                   and k.value == 'PRESS' and k.type in {'X', 'Z'} and k.alt
                   and not (k.ctrl or k.shift or k.oskey or k.any) and k.key_modifier == 'NONE')
        draws = []

        def drawn():
            if C.window == win and C.area == left and C.space_data.shading.show_xray == enabled:
                draws.append(True)

        token = bpy.types.SpaceView3D.draw_handler_add(drawn, (), 'WINDOW', 'POST_PIXEL')
        try:
            assert not win.modal_operators
            event(empty)
            yield from panel.settle(4)
            event(empty, 'LEFT_ALT', 'PRESS', alt=True)
            event(empty, key, 'PRESS', alt=True)
            event(empty, key, 'RELEASE', alt=True)
            event(empty, 'LEFT_ALT', 'RELEASE')
            yield from panel.settle(18)
            v = left.spaces.active
            note('xray', enabled=enabled, key=key, draws=len(draws), session=v.axismeld_isolate_session)
            assert draws and v.shading.show_xray == enabled and not right.spaces.active.shading.show_xray
            assert v.axismeld_isolate_session == session and not win.modal_operators
        finally:
            bpy.types.SpaceView3D.draw_handler_remove(token, 'WINDOW')

    if xray:
        left.spaces.active.shading.xray_alpha = .5
        yield from panel.settle(6)
        shot('solid-before')
        yield from toggle_xray(True)
    shot('isolated')

    hashes = {}
    if node:
        with context(left):
            note('crypto', layer=node.layer_name, source=node.source, scene=node.scene.name)
            assert node.layer_name == C.view_layer.name + '.CryptoMaterial', node.layer_name
            node.matte_id = ','.join(pick.SLOTS + COPY_SLOTS)
            hashes = {e.encoded_hash: e.name for e in node.entries}
            assert set(hashes.values()) == set(pick.SLOTS + COPY_SLOTS)
            node.matte_id = ''
            assert not node.entries
            note('hashes', values=hashes)

    def check_view(local):
        with context(left):
            now = geometry()
            assert now == before, [key for key in before if before[key] != now[key]]
            assert C.edit_object == source and source.select_get() and not moved.select_get()
            assert len(C.scene.objects) == 3 and C.scene.objects.get(moved.name) == moved
            assert moved.matrix_world == transform and moved.mode == 'OBJECT'
            assert moved.data != source.data and moved.data.users == source.data.users == 1
            assert tuple(f.material_index for f in bmesh.from_edit_mesh(source.data).faces) == pick.INDICES
            assert tuple(f.material_index for f in moved.data.polygons) == pick.INDICES
            assert tuple(m.name for m in source.data.materials) == pick.SLOTS
            assert tuple(m.name for m in moved.data.materials) == COPY_SLOTS
            assert [tuple(v.co) for v in moved.data.vertices] == before['stable']['vertices']
            assert [list(f.vertices) for f in moved.data.polygons] == before['stable']['faces']
        for area in areas:
            with context(area):
                v = C.space_data
                isolated = area == left and local
                faces = tuple(v.axismeld_isolate_faces() or ())
                assert bool(v.local_view) == isolated, (area.x, isolated)
                assert faces == ((0,) if isolated else ()), (area.x, faces)
        if xray and local:
            assert left.spaces.active.axismeld_isolate_session == session
        if xray and left.spaces.active.shading.show_xray:
            # panel.layout explicitly rejects X-Ray. Check its projection contract here.
            assert local and not right.spaces.active.shading.show_xray
            for area in areas:
                r = panel.region(area)
                assert area.spaces.active.shading.type == 'SOLID'
                assert (r.width, r.height) == layout['size']
                assert [tuple(row) for row in r.data.perspective_matrix] == layout['transform']
                assert {k: panel.project(area, xy) for k, xy in sites.items()} == layout['points']
        else:
            assert panel.layout(areas) == layout

    check_view(True)
    button = None
    if not node:
        region = next(r for r in right.regions if r.type == 'HEADER')
        note('header', bounds=[region.x, region.y, region.width, region.height])
        for dx in range(8, region.width, max(8, region.height // 2)):
            xy = region.x + dx, region.y + region.height // 2
            event(xy)
            yield from panel.settle(3)
            with context(right, region):
                if bpy.ops.ui.eyedropper_id.poll():
                    button = xy
                    break
        assert button, 'No active clearable Object search field in the right 3D header'
        note('button', xy=button)

    def modal():
        return [op.bl_idname for op in win.modal_operators]

    errors = []
    for i, (side, site) in enumerate(XRAY_SAMPLES if xray else SAMPLES):
        if xray and i == XRAY_OFF:
            yield from toggle_xray(False)
            shot('solid-again')
        if (side, site) == ('restored', 'overlap'):
            yield from toggle()
            shot('restored')
        check_view(side != 'restored')
        area = right if side == 'right' else left
        xy = point(area, site)
        assert not modal(), modal()
        note('begin', side=side, site=site, xy=xy)
        if node:
            with context(area):
                node.matte_id = ''
                assert not node.entries
                assert bpy.ops.ui.eyedropper_color.poll(), 'No color eyedropper in VIEW_3D'
                status = bpy.ops.ui.eyedropper_color(
                    'INVOKE_DEFAULT', prop_data_path='scene.compositing_node_group.nodes["Pick"].add')
            operator = 'UI_OT_eyedropper_color'
        else:
            win.scene.axm_pick_probe = None
            event(point(right, 'empty'))
            yield from panel.settle(2)
            event(button)
            yield from panel.settle(4)
            with context(right, region):
                assert bpy.ops.ui.eyedropper_id.poll(), 'Object search field lost focus'
                status = bpy.ops.ui.eyedropper_id('INVOKE_DEFAULT')
            operator = 'UI_OT_eyedropper_id'
        yield from panel.settle(2)
        note('invoke', status=sorted(status), modal=modal())
        assert status == {'RUNNING_MODAL'} and modal() == [operator], operator
        event(xy)
        yield from panel.settle(3)
        event(xy, 'LEFTMOUSE', 'PRESS')
        yield from panel.settle(2)
        event(xy, 'LEFTMOUSE', 'RELEASE')
        yield from panel.settle(7)
        assert not modal(), modal()
        entries = []
        if node:
            entries = [(e.name, e.encoded_hash) for e in node.entries]
            actual = None if not entries else hashes.get(entries[0][1], 'UNKNOWN')
            if len(entries) > 1 or (entries and entries[0][0] not in ('', actual)):
                actual = 'AMBIGUOUS'
        else:
            target = win.scene.axm_pick_probe
            actual = 'COPY' if target == moved else target.name if target else None
            if target:
                entries = [(target.name, target.session_uid)]
        expected = wanted(CASE, side, site, BASELINE)
        extra = {'xray_left': left.spaces.active.shading.show_xray} if xray else {}
        note('sample', side=side, site=site, xy=xy, expected=expected, actual=actual, entries=entries, **extra)
        check_view(side != 'restored')
        if actual != expected:
            errors.append((side, site, expected, actual))
            shot('mismatch-' + str(len(errors)))
    if not node:
        win.scene.axm_pick_probe = None
        bpy.types.VIEW3D_HT_header.remove(pick.header)
        del bpy.types.Scene.axm_pick_probe
    samples = [[point(area, key) for key in ('empty', *PROBES)] for area in areas]
    pixels = []
    captures = [('isolated', 'left'), ('restored', 'restored')]
    if xray:
        captures.extend([('solid-before', 'left'), ('solid-again', 'left')])
    for stage, first in captures:
        contrasts = scope.contrast(ROOT / (stage + '.png'), samples)
        for side, values in zip((first, 'right'), contrasts, strict=True):
            note(stage, side=side, contrast=values, probes=PROBES)
            pixels.append(dict(stage=stage, side=side, contrast=values))
    errors.extend(pixel_failures(pixels, BASELINE))
    assert not errors, errors


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('MOVED_PICK_DONE', CASE, BASELINE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        note('exception', error=traceback.format_exc())
        traceback.print_exc()
        try:
            with C.temp_override(window=next(w for w in C.window_manager.windows if not w.parent)):
                bpy.ops.screen.screenshot(filepath=str(ROOT / 'failure.png'))
        except Exception:
            traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import numpy as np
    import bmesh
    import bpy

    helper, CASE, baseline, mode = sys.argv[-4:]
    sys.path.insert(0, str(Path(helper).parent))
    import axismeld_panel_isolate_window as panel

    import axismeld_masked_pick as pick
    import axismeld_duplicate_scope as scope
    assert all(Path(m.__file__).resolve().parent == Path(helper).parent for m in (pick, scope))
    assert Path(panel.__file__).resolve() == Path(helper) and not bpy.app.timers.is_registered(panel.tick)
    C, ROOT, BASELINE = bpy.context, panel.ROOT, bool(int(baseline))
    assert mode == 'filtered'
    pick.C, pick.CASE, pick.panel, pick.bpy, pick.bmesh = C, CASE, panel, bpy, bmesh
    scope.bpy, scope.np = bpy, np
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
