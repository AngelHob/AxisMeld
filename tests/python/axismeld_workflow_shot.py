# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify preview, camera bookmarks, isolation and protected channels in one saved shot."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import traceback


def launch():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    program = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    source = output / 'shot.blend'
    for stage in ('save', 'reopen'):
        root = output / stage
        root.mkdir()
        env = isolated_environment(root)
        command = [str(program), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
                   '--window-geometry', '20', '20', '1620', '960']
        if stage == 'reopen':
            command.append(str(source))
        command.extend(['--python-exit-code', '1', '--python', str(Path(__file__).resolve())])
        log = root / 'events.log'
        if os.name == 'nt':
            from axismeld_monitor_runner import run_private
            result = run_private(command, env, log, timeout=120)
            code = result['returncode']
            print(stage, result, flush=True)
        else:
            with log.open('wb') as out:
                code = subprocess.run(command, env=env, stdout=out, stderr=subprocess.STDOUT, timeout=120).returncode
        content = log.read_bytes()
        if code or b'Traceback' in content or ('SHOT_PASS ' + stage).encode() not in content:
            sys.stdout.buffer.write(content[-3500:])
            raise SystemExit('Failed ' + stage)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if stage == 'save':
            expected = digest
        assert digest == expected, 'Reopen changed the saved fixture'
        print('PASS', stage, digest, flush=True)
    print('AXISMELD_WORKFLOW_SHOT_PASS', flush=True)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import channel_actions, view_bookmarks, view_isolation
from bl_ui import space_time
from bpy_extras.anim_utils import action_get_channelbag_for_slot

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
FILE = ROOT.parent / 'shot.blend'
STAGE = ROOT.name
LABEL = '镜头 03'
assert __debug__ and not bpy.app.background
assert Path(bpy.utils.user_resource('CONFIG')).resolve() == ROOT / 'user/config'
C.preferences.use_preferences_save = False


def area_context(window, area):
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=window, area=area, region=region)


def curves(obj):
    data = obj.animation_data
    return action_get_channelbag_for_slot(data.action, data.action_slot).fcurves


def create_shot(window, view):
    scene = C.scene
    scene.use_preview_range = True
    scene.frame_preview_start, scene.frame_preview_end = 10, 90
    scene.frame_set(32)
    camera = scene.camera.copy()
    camera.data = scene.camera.data.copy()
    camera.data.lens = 73
    camera.name = 'Scouting'
    scene.collection.objects.link(camera)
    cube = bpy.data.objects['Cube']
    cube.location = (3, 4, 5)
    cube.keyframe_insert(data_path='location', index=0, frame=1)
    curves(cube)[0].group.lock = True
    prop = bpy.data.objects.new('Prop', None)
    scene.collection.objects.link(prop)
    prop.location.y = 6
    C.view_layer.update()
    with area_context(window, view):
        space = C.space_data
        space.use_local_camera = True
        space.camera = camera
        space.region_3d.view_perspective = 'CAMERA'
        assert bpy.ops.view3d.axismeld_view_bookmark(action='CREATE', name=LABEL) == {'FINISHED'}
        space.region_3d.view_perspective = 'PERSP'
        space.use_local_camera = False
        for obj in C.view_layer.objects:
            obj.select_set(obj == cube)
        C.view_layer.objects.active = cube
        assert bpy.ops.view3d.localview(frame_selected=False, allow_empty=True) == {'FINISHED'}
        assert bpy.ops.view3d.axismeld_isolation_bookmark(action='CREATE', name=LABEL) == {'FINISHED'}
        assert bpy.ops.view3d.localview(frame_selected=False, allow_empty=True) == {'FINISHED'}
    assert scene.camera != camera
    assert bpy.ops.wm.save_as_mainfile(filepath=str(FILE)) == {'FINISHED'}


def camera_state(scene):
    return (scene.camera.name, sorted((o.name, tuple(o.location), tuple(o.rotation_euler), o.data.lens)
                                      for o in scene.objects if o.type == 'CAMERA'))


def suite():
    window = C.window_manager.windows[0]
    view = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    timeline = next(a for a in window.screen.areas if a.ui_type == 'TIMELINE')
    if STAGE == 'save':
        create_shot(window, view)
        return

    scene = C.scene
    cube, prop = bpy.data.objects['Cube'], bpy.data.objects['Prop']
    before = camera_state(scene)
    assert before[0] != 'Scouting'
    row, = getattr(scene, view_bookmarks.BOOKMARKS)
    (tag, label, count), = view_isolation.bookmarks(scene)
    assert row.title == label == LABEL and count == 1
    with area_context(window, timeline):
        space_time._set_time_selection(space_time._time_owner(C), (28, 39))
        assert bpy.ops.action.axismeld_use_time_selection() == {'FINISHED'}
        assert (scene.frame_preview_start, scene.frame_preview_end) == (28, 39)
    with area_context(window, view):
        assert bpy.ops.view3d.axismeld_view_recall(token=row.token) == {'FINISHED'}
        assert C.space_data.camera.name == 'Scouting' and C.space_data.use_local_camera
        assert C.region_data.view_perspective == 'CAMERA'
        assert camera_state(scene) == before
        for obj in C.view_layer.objects:
            obj.select_set(obj == prop)
        C.view_layer.objects.active = prop
        assert bpy.ops.view3d.localview(frame_selected=False, allow_empty=True) == {'FINISHED'}
        assert set(view_isolation.current(C)) == {prop}
        assert bpy.ops.view3d.axismeld_isolation_recall(token=tag) == {'FINISHED'}
        assert set(view_isolation.current(C)) == {cube}
        assert bpy.ops.view3d.localview(frame_selected=False, allow_empty=True) == {'FINISHED'}
    yield
    result = channel_actions.apply([cube, prop], 'RESET', [('location', 1)], frame=32, options=set())
    assert result.changed == 1 and result.unkeyable == 1 and not result.failed_keys, result
    with area_context(window, timeline):
        assert bpy.ops.action.axismeld_loaded_preview() == {'FINISHED'}
        space_time._set_time_selection(space_time._time_owner(C), None)
    yield
    assert scene.use_preview_range and (scene.frame_preview_start, scene.frame_preview_end) == (10, 90)
    assert scene.frame_current == 32 and camera_state(scene) == before
    assert len(curves(cube)) == 1 and curves(cube)[0].group.lock and cube.location.y == 4
    assert len(curves(prop)) == 1 and curves(prop)[0].array_index == 1 and prop.location.y == 0
    assert tuple(curves(prop)[0].keyframe_points[0].co) == (32, 0)
    assert row.title == LABEL and view_isolation.bookmarks(scene)[0][0] == tag


steps = suite()


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        print('SHOT_PASS', STAGE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6)
