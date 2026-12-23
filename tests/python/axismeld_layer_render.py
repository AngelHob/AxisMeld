# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Prove visibility via rendered alpha in a disposable window and scene."""
import os
import sys
from pathlib import Path
import traceback


def launch():
    import argparse
    import hashlib
    import json
    import tempfile
    parser = argparse.ArgumentParser(description=__doc__)
    if sys.platform != 'win32':
        parser.error('An isolated Windows desktop is required')
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='visibility-', dir=output) as temp:
        env = isolated_environment(temp)
        env['AXISMELD_TEST_ARTIFACTS'] = str(output)
        log = output/'events.log'
        cmd = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--window-geometry', '80', '80', '1100', '760', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
        result = run_private(cmd, env, log, timeout=240)
        if not result['returncode']:
            import subprocess
            for name in ('before', 'linked', 'removed'):
                cmd = [str(binary), '--background', '--offline-mode', '--factory-startup', '--disable-autoexec',
                       str(output / (name + '.blend')), '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
                with log.open('ab') as stream:
                    subprocess.run(cmd, env=env, timeout=90, check=True, stdout=stream, stderr=subprocess.STDOUT)
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    text = log.read_text(encoding='utf8', errors='replace')
    result['passed'] = (not result['returncode'] and not result['foreground'] and 'SCENES_SAVED' in text and text.count('ALPHA_PASS') == 3 and
                        'Traceback' not in text)
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print(text[-620:])
    sys.exit(0 if result['passed'] else 1)


if 'bpy' not in sys.modules:
    launch()

import bpy
C = bpy.context
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS'])
assert bpy.app.background or os.environ['AXISMELD_TEST_DESKTOP']
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False


def save(scene, name):
    assert bpy.ops.wm.save_as_mainfile(filepath=str(ART / (name + '.blend')), copy=True) == {'FINISHED'}


def render(scene):
    name = Path(bpy.data.filepath).stem
    path = ART / (name + '.png')
    scene.render.filepath = str(path)
    assert bpy.ops.render.render(write_still=True) == {'FINISHED'}
    image = bpy.data.images.load(str(path))
    alpha = sum(f > 0.5 for f in image.pixels[3::4])
    bpy.data.images.remove(image)
    print('ALPHA', name, alpha, flush=True)
    assert (alpha > 10 if name == 'linked' else alpha == 0)
    print('ALPHA_PASS', name, alpha, flush=True)


def suite():
    win = C.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    yield .4
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield .8
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    with C.temp_override(window=win, area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
        scene = win.scene
        scene.render.engine = 'CYCLES'
        scene.cycles.device = 'CPU'
        scene.cycles.samples = 1
        scene.cycles.use_denoising = False
        scene.render.film_transparent = True
        scene.render.resolution_x = scene.render.resolution_y = 96
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = 'PNG'
        scene.render.image_settings.color_mode = 'RGBA'
        cube = scene.objects['Cube']
        assert set(C.selected_objects) == {cube}
        src = cube.users_collection[0]
        src.hide_render = True
        dest = bpy.data.collections.new('Visible')
        scene.collection.children.link(dest)
        token = str(dest.session_uid)
        C.view_layer.update()
        save(scene, 'before')
        assert bpy.ops.outliner.axismeld_layer_edit(action='ADD', token=token) == {'FINISHED'}
        assert set(cube.users_collection) == {src, dest} and src.hide_render and not dest.hide_render
        save(scene, 'linked')
        assert bpy.ops.outliner.axismeld_layer_edit(action='REMOVE', token=token) == {'FINISHED'}
        assert set(cube.users_collection) == {src} and not cube.hide_render and src.hide_render
        save(scene, 'removed')
        print('SCENES_SAVED', flush=True)


steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


if bpy.app.background:
    render(C.scene)
else:
    bpy.app.timers.register(tick, first_interval=1.0, persistent=True)
