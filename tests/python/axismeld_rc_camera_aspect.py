# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""L03: create a local camera in a narrow view, then reload its saved UI in a fresh process."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback


HERE = Path(__file__).resolve()
ASPECTS = {'persp': (2, 1), 'ortho': (1, 2)}


def digest(path):
    with path.open('rb') as handle:
        return file_digest(handle, 'sha256').hexdigest()


def save(path, payload):
    with path.open('x', encoding='utf8') as handle:
        json.dump(payload, handle, indent=2, allow_nan=False)


def launch():
    from axismeld_monitor_runner import isolated_environment, run_private

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--only', choices=ASPECTS, required=True)
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and Python assertions required')
    exe = args.blender.resolve(strict=True)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    inputs = [exe, HERE]
    hashes = [digest(p) for p in inputs]
    for phase in ('write', 'reopen'):
        folder = out / phase
        folder.mkdir()
        env = isolated_environment(folder)
        env.update(AXM_CAMERA_CASE=args.only, LOCALAPPDATA=str(folder / 'local'))
        command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--window-border', '--window-geometry', '30', '30', '680', '940',
                   '--python-exit-code', '1', '--python', str(HERE)]
        log = folder / 'events.log'
        result = run_private(command, env, log, timeout=150)
        result['logSha256'] = digest(log)
        save(folder / 'process.json', result)
        output = log.read_text(encoding='utf8', errors='replace')
        print(output[-2200:], flush=True)
        assert result['samples'] and result['foreground'] == result['returncode'] == 0, result
        assert output.rstrip().endswith('Blender quit') and not any(word in output for word in (
            'Traceback', 'BLI_assert', 'ERROR runtime property', 'Not freed memory', 'Error: Python:')), log
        markers = [s for s in output.splitlines() if s.startswith('RC_CAMERA_OK ')]
        assert markers == [f'RC_CAMERA_OK {args.only} {phase}'], log
        assert [digest(p) for p in inputs] == hashes
        if phase == 'write':
            inputs.extend((out / 'camera.blend', out / 'expected.json', log))
            hashes.extend(digest(p) for p in inputs[2:])
    save(out / 'result.json', dict(status='PASS', case=args.only, sha256=dict(zip(map(str, inputs), hashes)),
                                   reopenLog=result['logSha256']))
    print('PASS RC_CAMERA_ASPECT', args.only)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import gpu
from axismeld import hotbox_runtime, menubar_runtime
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Euler, Vector


ctx = bpy.context
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
phase, case = root.name, os.environ['AXM_CAMERA_CASE']
project, reference = root.parent / 'camera.blend', root.parent / 'expected.json'
assert __debug__ and not bpy.app.background and not bpy.app.online_access
assert phase in {'write', 'reopen'} and case in ASPECTS and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False
ctx.preferences.view.smooth_view = 0
print('RC_CAMERA_BACKEND', gpu.platform.backend_type_get(), os.getpid(), case, phase, flush=True)


def viewport():
    win, = ctx.window_manager.windows
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return ctx.temp_override(window=win, area=area, region=region)


def camera(obj):
    data = obj.data
    return dict(object=obj.name, data=data.name, type=data.type, lens=data.lens,
                clip=[data.clip_start, data.clip_end], scale=data.ortho_scale,
                sensor=[data.sensor_fit, data.sensor_width, data.sensor_height],
                shift=[data.shift_x, data.shift_y], matrix=[list(row) for row in obj.matrix_world])


def protected():
    scene = ctx.scene
    r = scene.render
    return dict(scene=scene.name, render=camera(scene.camera), workspace=ctx.workspace.name,
                pixels=[r.pixel_aspect_x, r.pixel_aspect_y], active=ctx.active_object.name,
                resolution=[r.resolution_x, r.resolution_y, r.resolution_percentage])


def sample():
    region, rv = ctx.region, ctx.region_data
    w, h = region.width, region.height
    assert 160 < w < h, (w, h)
    points = []
    for xyz in ((-.8, .7, .45), (.75, .6, -.4), (.65, -.8, .55), (-.7, -.65, -.5)):
        p = location_3d_to_region_2d(region, rv, Vector(xyz))
        assert p and 0 < p.x < w and 0 < p.y < h, (xyz, p, w, h)
        points.append(list(p))
    return dict(size=[w, h], points=points)


def configure():
    scene, view, rv = ctx.scene, ctx.space_data, ctx.region_data
    ctx.workspace['rc_camera_aspect'] = case
    scene.render.resolution_x, scene.render.resolution_y = 1500, 1000
    scene.render.pixel_aspect_x, scene.render.pixel_aspect_y = ASPECTS[case]
    scene.camera.data.lens, scene.camera.data.shift_x = 73, .125
    view.use_local_camera = False
    view.lens, view.clip_start, view.clip_end = 46, .25, 640
    rv.view_perspective = case.upper()
    rv.view_rotation = Euler((.28, -.17, .35)).to_quaternion()
    rv.view_location, rv.view_distance = (0, 0, 0), 12
    ctx.view_layer.update()
    ctx.area.tag_redraw()


def create():
    assert ctx.region_data.view_perspective == case.upper()
    render = ctx.scene.camera
    original = render.data
    before = dict(protected=protected(), free=sample(), objects=sorted(ctx.scene.objects.keys()),
                  cameras=sorted(bpy.data.cameras.keys()))
    print('RC_CAMERA_BEFORE', before, flush=True)
    cmd = 'view.create_camera_from_view'
    token = menubar_runtime.source_token(ctx)
    assert menubar_runtime.available(ctx, 'command', cmd, token)[0]
    if case == 'persp':
        assert hotbox_runtime.dispatch(ctx, cmd) == {'FINISHED'}
    else:
        assert menubar_runtime.run(ctx, 'command', cmd, token) == {'FINISHED'}
    assert ctx.scene.camera == render and render.data == original
    return before


def check_camera(actual, expected):
    # Evaluated transforms can differ by a few float ULPs after file load.
    actual, expected = actual.copy(), expected.copy()
    for a, b in zip(actual.pop('matrix'), expected.pop('matrix')):
        assert (Vector(a) - Vector(b)).length < 1e-5, (a, b)
    assert actual == expected, (actual, expected)


def verify(info):
    view, rv = ctx.space_data, ctx.region_data
    target = view.camera
    print('RC_CAMERA_OWNER', ctx.workspace.name, ctx.workspace.get('rc_camera_aspect'),
          view.use_local_camera, target, rv.view_perspective, protected(), flush=True)
    assert ctx.workspace.get('rc_camera_aspect') == case
    current, saved = protected(), info['protected'].copy()
    check_camera(current.pop('render'), saved.pop('render'))
    assert current == saved and tuple(saved['pixels']) == ASPECTS[case]
    assert view.use_local_camera and rv.view_perspective == 'CAMERA'
    assert target and target != ctx.scene.camera and target.data != ctx.scene.camera.data
    assert target.data.type == case.upper() and target.data.lens == 46
    assert (target.data.clip_start, target.data.clip_end) == (.25, 640)
    assert sorted(ctx.scene.objects.keys()) == sorted(info['objects'] + [target.name])
    assert sorted(bpy.data.cameras.keys()) == sorted(info['cameras'] + [target.data.name])
    projection = dict(local=camera(target), zoom=rv.view_camera_zoom, offset=list(rv.view_camera_offset))
    actual = sample()
    print('RC_CAMERA_PROJECTION', projection, actual, flush=True)
    if phase == 'write':
        info['projection'] = projection
    else:
        expected = info['projection'].copy()
        check_camera(projection.pop('local'), expected.pop('local'))
        assert projection == expected, (projection, expected)
    # Saved screen and launch geometry are deliberately identical in both processes.
    assert actual['size'] == info['free']['size'], (actual['size'], info['free']['size'])
    errors = [(Vector(a) - Vector(b)).length for a, b in zip(actual['points'], info['free']['points'])]
    print('RC_CAMERA_PIXEL_DELTAS', errors, flush=True)
    assert max(errors) < .1, errors
    save(root / 'samples.json', dict(screen=actual, errors=errors))


def suite():
    preset = bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig')
    assert preset and bpy.utils.keyconfig_set(preset)
    for _ in range(10):
        yield
    if phase == 'write':
        with viewport():
            assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        for _ in range(24):
            yield
        with viewport():
            configure()
        for _ in range(10):
            yield
        with viewport():
            info = create()
        for _ in range(12):
            yield
        with viewport():
            verify(info)
            assert not project.exists()
            assert bpy.ops.wm.save_as_mainfile(filepath=str(project)) == {'FINISHED'}
            save(reference, info)
    else:
        info = json.loads(reference.read_bytes())
        assert bpy.ops.wm.open_mainfile(filepath=str(project), load_ui=True, use_scripts=False) == {'FINISHED'}
        for _ in range(24):
            yield
        assert Path(bpy.data.filepath).resolve() == project
        with viewport():
            verify(info)
    print('RC_CAMERA_OK', case, phase, flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .055
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.8, persistent=True)
