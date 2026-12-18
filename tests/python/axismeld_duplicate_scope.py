# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Real Ctrl+D in two views of an isolated edit mesh."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
WEST = (0, 1, 7, 8)
EAST = (1, 2, 3, 8, 9, 10)


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=('inside', 'outside', 'other', 'pair'), default='inside')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    mode = args.case
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), mode, 'filtered']
    result = dict(mode=mode, passed=False, observation_only=mode == 'outside', inside_passed=False,
                  binary=digest(exe), script=digest(SCRIPT), helper=digest(helper),
                  grid=digest(fixtures / 'axismeld_isolate_loop_events.py'))
    log = root / 'events.log'
    try:
        result.update(run_private(cmd, env, log, timeout=180))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2500:])
        records = [json.loads(line) for line in (root / 'states.jsonl').read_text('utf8').splitlines()]
        last = records[-1]
        result.update(stages=[r['stage'] for r in records], summary=last)
        expected = ['before', 'after'] + (['undo', 'redo'] if mode != 'outside' else [])
        ok = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
              and result['stages'] == expected + ['summary'] and not last['failures']
              and all(r['mode'] == mode for r in records)
              and all((root / (name+'.png')).stat().st_size > 0 for name in expected)
              and ('DUPLICATE_SCOPE_OK ' + mode).encode() in data and b'Traceback' not in data
              and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
        result.update(passed=ok, inside_passed=ok and mode == 'inside')
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def record(stage, **kwargs):
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(dict(stage=stage, mode=MODE, **kwargs)), file=f)
    print(stage, kwargs.get('case'), kwargs.get('ok'), flush=True)


def copy_state(obj):
    mesh = obj.data
    return dict(name=obj.name, independent=mesh != C.edit_object.data and mesh.users == 1,
                mode=obj.mode, selected=obj.select_get(), matrix=[tuple(row) for row in obj.matrix_world],
                vertices=[tuple(v.co) for v in mesh.vertices], edges=[sorted(e.vertices) for e in mesh.edges],
                faces=[list(f.vertices) for f in mesh.polygons],
                attrs={d: [e.value for e in mesh.attributes['Artist'+d].data]
                       for d in ('POINT', 'EDGE', 'FACE') if 'Artist'+d in mesh.attributes})


def point(area, xy):
    r = panel.region(area)
    x, y = panel.project(area, xy)
    assert 10 < x < r.width-10 and 10 < y < r.height-10
    return r.x+x, r.y+y


def contrast(path, samples):
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        image.colorspace_settings.name = 'Non-Color'
        w, h = image.size
        data = np.empty(w*h*4, dtype=np.float32)
        image.pixels.foreach_get(data)
        rgb = data.reshape(h, w, 4)[:, :, :3]

        def sample(x, y):
            return np.median(rgb[y-3:y+4, x-3:x+4], axis=(0, 1))

        result = []
        for bg_xy, *sites in samples:
            bg = sample(*bg_xy)
            result.append([float(np.max(abs(sample(*site)-bg))) for site in sites])
        return result
    finally:
        bpy.data.images.remove(image)


def suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    C.preferences.edit.use_global_undo = True
    yield from panel.settle()
    assert C.window_manager.keyconfigs.active.name == preset
    yield from panel.split(win)
    left, right = areas = panel.views(win)

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context():
        m91.setup()
        C.tool_settings.mesh_select_mode = (False, False, True)
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    for area in areas:
        with context(area):
            panel.configure(area)
            C.space_data.overlay.show_text = True
    yield from panel.settle(14)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.5, 0))[0] - panel.project(area, (-3.5, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.81 * r.width, 1.6 * r.height)
        area.tag_redraw()
    yield from panel.settle(12)

    class TEST_OT_scope(bpy.types.Operator):
        bl_idname = 'axismeld.test_duplicate_scope'
        bl_label = 'Prepare duplicate scope'
        bl_options = {'UNDO', 'INTERNAL'}

        def execute(self, context):
            faces = WEST if context.area == left else EAST
            return {'FINISHED'} if context.space_data.axismeld_restore_faces(faces) else {'CANCELLED'}

    bpy.utils.register_class(TEST_OT_scope)
    try:
        for area in (areas if MODE == 'pair' else [left]):
            with context(area):
                assert bpy.ops.axismeld.test_duplicate_scope('EXEC_DEFAULT', True) == {'FINISHED'}
    finally:
        bpy.utils.unregister_class(TEST_OT_scope)
    yield from panel.settle(14)

    def event(xy, key, value, **mods):
        win.event_simulate(type=key, value=value, x=xy[0], y=xy[1], **mods)

    outside = MODE == 'outside'
    target = 5 if outside else 1
    xy = point(right if outside else left, (target-3., -.5))
    event(xy, 'MOUSEMOVE', 'NOTHING')
    yield from panel.settle(5)
    event(xy, 'LEFTMOUSE', 'PRESS')
    yield from panel.settle(2)
    event(xy, 'LEFTMOUSE', 'RELEASE')
    yield from panel.settle(10)
    xy = point(left, (0, -1.45))
    event(xy, 'MOUSEMOVE', 'NOTHING')
    yield from panel.settle(10)
    failures = []
    captures = {}

    def read(stage):
        path = ROOT / (stage+'.png')
        views = []
        for area in areas:
            with context(area):
                C.view_layer.update()
                v = C.space_data
                views.append(dict(local=bool(v.local_view), session=v.axismeld_isolate_session,
                                  mask=tuple(v.axismeld_isolate_faces() or ()),
                                  counts=tuple(v.axismeld_isolate_counts() or ()),
                                  visible=sorted(o.name for o in C.scene.objects if o.visible_get(viewport=v))))
        with context():
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
            source = panel.state()
            source['stable'].pop('objects')
            source['stable'].pop('dirty')
            source['matrix'] = [tuple(row) for row in C.edit_object.matrix_world]
            source['tool'] = C.workspace.tools.from_space_view3d_mode(C.mode, create=False).idname
            source['editing'] = sorted(o.name for o in C.objects_in_mode)
            copies = [copy_state(o) for o in C.scene.objects if o != C.edit_object]
        sites = [(0, -1.45)] + [(i%7-3.2, i//7-.63) for i in range(14)]
        captures[stage] = [[point(area, site) for site in sites] for area in areas]
        record(stage, source=source, copies=copies, views=views, sites=captures[stage])
        if stage == 'before' or not outside:
            if (not views[0]['local'] or views[0]['mask'] != WEST or
                    views[0]['counts'] != (4, 14, 0, 0, int(outside))):
                failures.append(stage+'-scope')
            if MODE == 'pair':
                if (not views[1]['local'] or views[1]['mask'] != EAST or
                        views[1]['counts'] != (len(EAST), 14, 0, 0, 0)):
                    failures.append(stage+'-east')
            elif views[1]['local'] or views[1]['session'] or views[1]['mask'] or views[1]['counts']:
                failures.append(stage+'-right')
        return source, copies

    before, initial = read('before')
    assert not initial and before['selection']['FACE'] == [target] and not failures, failures
    calls = []
    original = modeling_adapter.run

    def traced(ctx, command, **kwargs):
        item = dict(command=command, left=ctx.area == left, result=None)
        calls.append(item)
        result = original(ctx, command, **kwargs)
        item['result'] = sorted(result)
        return result

    modeling_adapter.run = traced
    try:
        event(xy, 'LEFT_CTRL', 'PRESS', ctrl=True)
        event(xy, 'D', 'PRESS', ctrl=True)
        event(xy, 'D', 'RELEASE', ctrl=True)
        event(xy, 'LEFT_CTRL', 'RELEASE')
        yield from panel.settle(16)
    finally:
        modeling_adapter.run = original
    after, copies = read('after')
    if not outside:
        if calls != [dict(command='edit.duplicate', left=True, result=['FINISHED'])]:
            failures.append('route')
        if before != after:
            failures.append('source')
        stable = before['stable']
        expected = dict(independent=True, mode='OBJECT', selected=False, matrix=before['matrix'],
                        vertices=stable['vertices'], edges=[sorted(e) for e in stable['edges']],
                        faces=stable['faces'], attrs=stable['attrs'])
        if len(copies) != 1 or not all(copies[0][k] == val for k, val in expected.items()):
            failures.append('copy')
        if copies:
            for stage, operation, wanted in [('undo', bpy.ops.ed.undo, []), ('redo', bpy.ops.ed.redo, copies)]:
                if MODE in ('pair', 'other'):
                    rp = point(right, (0, -1.45))
                    event(rp, 'MOUSEMOVE', 'NOTHING')
                    yield from panel.settle(6)
                    shift = stage == 'redo'
                    if shift:
                        event(rp, 'LEFT_SHIFT', 'PRESS', shift=True)
                    event(rp, 'Z', 'PRESS', shift=shift)
                    event(rp, 'Z', 'RELEASE', shift=shift)
                    if shift:
                        event(rp, 'LEFT_SHIFT', 'RELEASE')
                else:
                    with context():
                        assert operation() == {'FINISHED'}
                yield from panel.settle(16)
                if read(stage) != (before, wanted):
                    failures.append(stage+'-state')
    pixels = {stage: contrast(ROOT/(stage+'.png'), samples) for stage, samples in captures.items()}
    for stage, pair in pixels.items():
        if stage == 'before' or not outside:
            for side, values in enumerate(pair):
                for i, value in enumerate(values):
                    included = i in WEST if side == 0 else (MODE != 'pair' or i in EAST)
                    if not (value > .12 if included else value < .06):
                        failures.append(f'{stage}-pixels-{side}-{i}')
    record('summary', failures=failures, pixels=pixels, calls=calls, created=len(copies), source_unchanged=before == after,
           observation_only=outside)


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('DUPLICATE_SCOPE_OK', MODE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import numpy as np
    from axismeld import modeling_adapter
    import bpy

    helper, MODE, flag = sys.argv[-3:]
    assert flag == 'filtered' and MODE in ('inside', 'outside', 'other', 'pair')
    directory = str(Path(helper).parent)
    sys.path.insert(0, directory)
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_loop_events as m91

    assert all(Path(m.__file__).resolve().parent == Path(directory) for m in (panel, m91))
    assert not bpy.app.timers.is_registered(panel.tick)
    ROOT, C = panel.ROOT, bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    # M91 normally populates these globals only when launched as the main script.
    m91.C, m91.bpy = C, bpy
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
