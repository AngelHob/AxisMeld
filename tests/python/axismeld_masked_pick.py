# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use real ID and Cryptomatte material eyedroppers over matching solid views."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
SAMPLES = (
    ('right', 'overlap'), ('right', 'front'), ('right', 'side'), ('right', 'empty'),
    ('left', 'rear'), ('left', 'overlap'), ('left', 'front'), ('left', 'side'),
    ('right', 'overlap'), ('restored', 'overlap'), ('restored', 'side'),
)
SLOTS = ('PickFront', 'Unused', 'PickSide', 'PickRear')
INDICES = (3, 0, 2)


def wanted(case, side, site, baseline):
    filtered = side == 'left' and not baseline
    if site == 'empty' or (filtered and site in {'front', 'side'}):
        return None
    if case == 'object':
        return 'Panel'
    if site == 'rear' or filtered:
        return 'PickRear'
    return 'PickSide' if site == 'side' else 'PickFront'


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
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    result = dict(case=args.case, baseline=args.baseline, binary=digest(exe), script=digest(SCRIPT),
                  helper=digest(helper), passed=False, reproduced=False)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), args.case, str(int(args.baseline)), 'filtered']
    try:
        env = isolated_environment(root)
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
        ok = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and b'MASKED_PICK_DONE' in data and b'Traceback' not in data
              and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit')
              and [(r['side'], r['site']) for r in rows] == list(SAMPLES)
              and all(r['actual'] == wanted(args.case, r['side'], r['site'], args.baseline) for r in rows)
              and all((root / (s + '.png')).stat().st_size > 0 for s in ('isolated', 'restored'))
              and result['helper'] == digest(helper) and result['script'] == digest(SCRIPT)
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


def header(self, context):
    self.layout.prop_search(context.scene, 'axm_pick_probe', bpy.data, 'objects', text='')


def prepare():
    panel.seed()
    data = C.edit_object.data
    for name in SLOTS:
        mat = bpy.data.materials.new(name)
        assert mat.name == name
        data.materials.append(mat)
    bm = bmesh.from_edit_mesh(data)
    for f, slot in zip(bm.faces, INDICES, strict=True):
        f.material_index = slot
    bmesh.update_edit_mesh(data, destructive=False)
    if CASE == 'object':
        bpy.types.Scene.axm_pick_probe = bpy.props.PointerProperty(type=bpy.types.Object)
        bpy.types.VIEW3D_HT_header.prepend(header)
        return None
    layer = C.view_layer
    layer.use_pass_cryptomatte_material = True
    layer.use_pass_cryptomatte_object = layer.use_pass_cryptomatte_asset = False
    tree = bpy.data.node_groups.new('PickTree', 'CompositorNodeTree')
    C.scene.compositing_node_group = tree
    node = tree.nodes.new('CompositorNodeCryptomatteV2')
    node.name = 'Pick'
    if node.scene != C.scene:
        node.scene = C.scene
    assert node.source == 'RENDER' and node.scene == C.scene
    return node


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

    with context(left):
        node = prepare()
    for area in areas:
        with context(area):
            panel.configure(area)
    yield from panel.settle(16)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.4, 0))[0] - panel.project(area, (-3.4, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.84 * r.width, 1.55 * r.height)
        area.tag_redraw()
    yield from panel.settle(12)
    layout = panel.layout(areas)

    def point(area, site):
        x, y = layout['points'][site]
        r = panel.region(area)
        return x + r.x, y + r.y

    empty = point(left, 'empty')
    hashes = {}
    if node:
        with context(left):
            note('crypto', layer=node.layer_name, source=node.source, scene=node.scene.name)
            assert node.layer_name == C.view_layer.name + '.CryptoMaterial', node.layer_name
            node.matte_id = ','.join(SLOTS)
            hashes = {e.encoded_hash: e.name for e in node.entries}
            assert set(hashes.values()) == set(SLOTS)
            node.matte_id = ''
            assert not node.entries
            note('hashes', values=hashes)
    def geometry():
        state = panel.state()
        # Changing a real ID pointer or compositor node can dirty the scratch file.
        state['stable'].pop('dirty')
        return state

    with context(left):
        before = geometry()
        assert before['selection']['FACE'] == [0] and before['active'] == ('FACE', 0)
    yield from toggle()
    shot('isolated')

    def check_view(local):
        with context(left):
            obj = C.edit_object
            now = geometry()
            assert now == before, [key for key in before if before[key] != now[key]]
            assert tuple(f.material_index for f in bmesh.from_edit_mesh(obj.data).faces) == INDICES
            assert tuple(m.name for m in obj.data.materials) == SLOTS
        for area in areas:
            with context(area):
                v = C.space_data
                isolated = area == left and local
                faces = tuple(v.axismeld_isolate_faces() or ())
                assert bool(v.local_view) == isolated, (area.x, isolated)
                assert faces == ((0,) if isolated else ()), (area.x, faces)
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
    for side, site in SAMPLES:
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
            actual = target.name if target else None
        expected = wanted(CASE, side, site, BASELINE)
        note('sample', side=side, site=site, xy=xy, expected=expected, actual=actual, entries=entries)
        check_view(side != 'restored')
        if actual != expected:
            errors.append((side, site, expected, actual))
            shot('mismatch-' + str(len(errors)))
    if not node:
        win.scene.axm_pick_probe = None
        bpy.types.VIEW3D_HT_header.remove(header)
        del bpy.types.Scene.axm_pick_probe
    assert not errors, errors


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('MASKED_PICK_DONE', CASE, BASELINE, flush=True)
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
    import bmesh
    import bpy

    helper, CASE, baseline, mode = sys.argv[-4:]
    sys.path.insert(0, str(Path(helper).parent))
    import axismeld_panel_isolate_window as panel

    assert Path(panel.__file__).resolve() == Path(helper) and not bpy.app.timers.is_registered(panel.tick)
    C, ROOT, BASELINE = bpy.context, panel.ROOT, bool(int(baseline))
    assert mode == 'filtered'
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
