# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Follow a recovered face bookmark through invalidated mesh and view mappings."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
CASES = ('mode', 'winding', 'hide')


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, indent=2), encoding='utf8')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--helpers', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('all', *CASES), default='all')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    program, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (args.helpers / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    assert not root.is_relative_to(program.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    cmd = [str(program), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), args.case, 'filtered']
    result = run_private(cmd, env, log, timeout=210)
    text = log.read_bytes()
    path = root / 'states.jsonl'
    stages = [json.loads(line)['stage'] for line in path.read_text('utf8').splitlines()] if path.exists() else []
    passed = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and b'LIFECYCLE_OK' in text and b'Traceback' not in text and text.rstrip().endswith(b'Blender quit')
              and b'Not freed memory blocks' not in text and (root / 'pixels.json').is_file()
              and stages and all((root / (stage + '.png')).is_file() for stage in stages))
    result.update(binary=digest(program), script=digest(SCRIPT), helper=digest(helper),
                  case=args.case, stages=stages, passed=bool(passed))
    dump(root / 'result.json', result)
    sys.stdout.buffer.write(text[-2700:])
    if not passed:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
import bmesh
import numpy as np
from axismeld import face_bookmarks as bookmarks, face_isolation as isolation

HELPER, CASE, mode = sys.argv[-3:]
assert CASE in ('all', *CASES) and mode == 'filtered'
assert os.environ['AXISMELD_TEST_ISOLATE_COMPONENTS'] == '1'
sys.path.insert(0, str(Path(HELPER).parent))
import axismeld_panel_isolate_window as panel

assert Path(panel.__file__).resolve() == Path(HELPER) and not bpy.app.timers.is_registered(panel.tick)
C, ROOT = bpy.context, panel.ROOT


def select_face(index):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    bm.faces.ensure_lookup_table()
    face = bm.faces[index]
    assert not face.hide
    bm.select_mode = {'FACE'}
    face.select_set(True)
    bm.faces.active = face
    bm.select_history.clear()
    bm.select_history.add(face)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def orient(ring):
    start = ring.index(min(ring))
    return ring[start:] + ring[:start]


def compare_pixels(win, areas, points, samples):
    # Inspect only the exposed strips and the pre-existing hidden island. Never
    # load a screenshot datablock between a native mesh edit and its undo.
    results, errors = {}, []
    for label, (masked, rear_hidden) in samples.items():
        image = bpy.data.images.load(str(ROOT / (label + '.png')), check_existing=False)
        try:
            image.colorspace_settings.name = 'Non-Color'
            w, h = image.size
            assert (w, h) == (win.width, win.height)
            data = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(data)
            rgb = data.reshape(h, w, 4)[:, :, :3]
            values = results[label] = {}
            for side, area in zip(('left', 'right'), areas):
                region = panel.region(area)

                def color(site):
                    x, y = points[site]
                    x, y = x + region.x, y + region.y
                    return np.median(rgb[y-3:y+4, x-3:x+4], axis=(0, 1))

                for site, shown in (('rear', not rear_hidden), ('front', not masked or side == 'right'),
                                    ('side', False)):
                    contrast = float(np.max(abs(color(site) - color('empty'))))
                    values[side + '-' + site] = contrast
                    if not (contrast > .12 if shown else contrast < .06):
                        errors.append((label, side, site, shown, contrast))
        finally:
            bpy.data.images.remove(image)
    dump(ROOT / 'pixels.json', dict(values=results, errors=errors))
    assert not errors, errors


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

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    def raw():
        return getattr(C.scene.objects['Panel'], bookmarks.DIRECTORY)

    with context():
        panel.seed()
        select_face(2)
        assert bpy.ops.mesh.hide('EXEC_DEFAULT', False, unselected=False) == {'FINISHED'}
        select_face(0)
        token = bookmarks.edit(C, 'CREATE', name='Rear')
        directory = raw()
        assert directory.startswith('AMFB1:')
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
    projection = panel.layout(areas)
    dump(ROOT / 'layout.json', projection)
    samples = {}
    with context():
        base = panel.state()['stable']
    assert [i for domain, i in base['hidden'] if domain == 'FACE'] == [2]

    def record(label, *, masked=False, flipped=False, hidden=False, phase='Panel'):
        # Capture actual drawing before asking the native getter to validate the mask.
        with C.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (label + '.png'))) == {'FINISHED'}
        views = []
        for area in areas:
            with context(area):
                space = C.space_data
                views.append(dict(local=bool(space.local_view), session=space.axismeld_isolate_session,
                                  mask=tuple(space.axismeld_isolate_faces() or ()), checked=isolation.checked(C),
                                  visible=sorted(o.name for o in C.scene.objects
                                                 if o.visible_get(view_layer=C.view_layer, viewport=space))))
        with context():
            state = panel.state() if phase == 'Panel' else dict(mode=C.mode, active=C.active_object.name)
            current = raw()
        with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(dict(stage=label, views=views, state=state, raw=current)), file=stream)
        print('CHECK', label, views, flush=True)
        assert current == directory and panel.layout(areas) == projection
        assert not views[1]['local'] and not views[1]['mask'] and not views[1]['checked']
        assert views[1]['visible'] == ['Control', 'Panel']
        assert views[0]['visible'] == (['Panel'] if views[0]['local'] else ['Control', 'Panel'])
        assert views[0]['mask'] == ((0,) if masked else ()) and views[0]['checked'] == (token if masked else '')
        if phase != 'Panel':
            assert state['mode'] == ('OBJECT' if phase == 'OBJECT' else 'EDIT_MESH')
            if phase == 'Control':
                assert state['active'] == 'Control'
            return
        samples[label] = (masked, hidden)
        stable = state['stable']
        for key in ('domains', 'attrs', 'active_attr', 'vertices', 'edges'):
            assert stable[key] == base[key], (label, key, stable[key], base[key])
        expected = [orient(ring) for ring in base['faces']]
        if flipped:
            expected[0] = orient(expected[0][::-1])
        assert [orient(ring) for ring in stable['faces']] == expected, (label, stable['faces'])
        if hidden:
            assert {i for k, i in stable['hidden'] if k == 'FACE'} == {0, 2}
            assert set(base['hidden']) <= set(stable['hidden'])
        else:
            assert stable['hidden'] == base['hidden']
        return state

    def input_event(*, undo=False):
        r = panel.region(left)
        x, y = projection['points']['empty' if undo else 'overlap']

        def event(key, value, **mods):
            win.event_simulate(type=key, value=value, x=r.x + x, y=r.y + y, **mods)
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)
        if undo:
            event('LEFT_CTRL', 'PRESS', ctrl=True)
            event('Z', 'PRESS', ctrl=True)
            event('Z', 'RELEASE', ctrl=True)
            event('LEFT_CTRL', 'RELEASE')
        else:
            event('LEFTMOUSE', 'PRESS')
            yield from panel.settle(2)
            event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(16)

    def activate(case):
        with context():
            select_face(1 if case == 'explicit' else 0)
            assert bookmarks.members(C, token) == {C.edit_object: {'FACE': (0,)}}
            assert bpy.ops.ed.undo_push(message='Before ' + case) == {'FINISHED'}
        yield from panel.settle()
        with context():
            before = panel.state()
            assert bpy.ops.view3d.axismeld_isolation_recall('EXEC_DEFAULT', kind=isolation.KIND,
                                                     token=token) == {'FINISHED'}
        yield from panel.settle(14)
        assert record(case + '-on', masked=True) == before

    def mode_change():
        with context():
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        yield from panel.settle(12)
        record('object-mode', phase='OBJECT')
        for name in ('Control', 'Panel'):
            with context(right):
                active = C.scene.objects[name]
                for obj in C.scene.objects:
                    obj.select_set(obj == active)
                C.view_layer.objects.active = active
                assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            yield from panel.settle(12)
            if name == 'Control':
                record('other-edit', phase='Control')
                with context(right):
                    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
                yield from panel.settle()

    for case in CASES if CASE == 'all' else (CASE,):
        yield from activate(case)
        if case == 'mode':
            yield from mode_change()
        else:
            with context():
                if case == 'winding':
                    assert bpy.ops.mesh.flip_normals('EXEC_DEFAULT', True) == {'FINISHED'}
                else:
                    assert bpy.ops.mesh.hide('EXEC_DEFAULT', True, unselected=False) == {'FINISHED'}
            yield from panel.settle(14)
            state = record(case + '-changed', flipped=case == 'winding', hidden=case == 'hide')
            if case == 'hide':
                with context():
                    assert bpy.ops.view3d.axismeld_isolation_recall('EXEC_DEFAULT', kind=isolation.KIND,
                                                             token=token) == {'CANCELLED'}
                    assert panel.state() == state and raw() == directory
                yield from panel.settle()
                record('hidden-refused', hidden=True)
            yield from input_event(undo=True)
        record(case + '-fallback')
        with context():
            assert bookmarks.members(C, token) == {C.edit_object: {'FACE': (0,)}}
        yield from input_event()
        assert record(case + '-pick')['selection']['FACE'] == [1]

    yield from activate('explicit')
    yield from input_event()
    assert record('explicit-pick', masked=True)['selection']['FACE'] == [0]
    compare_pixels(win, areas, projection['points'], samples)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('LIFECYCLE_OK', CASE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.0)
