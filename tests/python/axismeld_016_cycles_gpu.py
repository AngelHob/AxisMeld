# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the selected Cycles GPU in a private Windows viewport and a final render."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
import time
import traceback


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def sample_batches(lines, backend, device):
    """Require completed samples from the requested GPU in both stages."""
    batches = {}
    stage = None
    for line in lines:
        if line.startswith('GPU_STAGE '):
            stage = line.split()[1]
        # Cycles also prints an aggregate duration without a device identifier.
        elif 'Rendered ' in line and ' samples in ' in line and 'seconds per sample)' in line:
            match = re.search(r'Rendered (\d+) samples in .+, device: (\w+) \((.+)\)\s*$', line)
            if not match or stage not in {'preview', 'final'} or match.groups()[1:] != (backend, device):
                raise ValueError('Unexpected sampling device or stage: ' + line)
            batches.setdefault(stage, []).append(int(match[1]))
    if not all(sum(batches.get(s, [])) >= 2 for s in ('preview', 'final')):
        raise ValueError('Missing samples: ' + str(batches))
    return batches


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--backend', required=True, choices=('CUDA', 'OPTIX', 'HIP', 'ONEAPI'))
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env.update(AXM_GPU_BACKEND=args.backend, LOCALAPPDATA=str(root / 'local'),
               CUDA_CACHE_PATH=str(root / 'cuda'), OPTIX_CACHE_PATH=str(root / 'optix'))
    for path in ('local', 'cuda', 'optix'):
        (root / path).mkdir()
    script = Path(__file__).resolve()
    cmd = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
           '--log', 'cycles', '--log-level', 'info', '--window-border',
           '--window-geometry', '30', '30', '1260', '820',
           '--python-exit-code', '1', '--python', str(script)]
    log = root / 'render.log'
    record = dict(binary=digest(binary), script=digest(script), backend=args.backend, passed=False)
    try:
        record.update(run_private(cmd, env, log, timeout=240))
        text = log.read_text('utf8', errors='replace')
        assert not record['foreground'] and record['samples'] and record['returncode'] == 0, log
        assert not any(s in text for s in ('Traceback', 'ERROR', 'Using locally compiled kernel.',
                                           'Kernel compilation finished', 'Falling back to CPU')), log
        assert 'GPU_RENDER_FINISHED' in text.splitlines(), log
        if args.backend == 'CUDA':
            assert 'Using precompiled kernel.' in text, log
        elif args.backend == 'OPTIX':
            assert 'OptiX: Loading module from ' in text and '.ptx' in text, log
        record.update(json.loads((root / 'pixels.json').read_bytes()))
        record['batches'] = sample_batches(text.splitlines(), args.backend, record['device'])
        record['files'] = {p: digest(root / p) for p in ('preview.png', 'final.png', 'render.log')}
        record['passed'] = True
    finally:
        (root / 'result.json').write_text(json.dumps(record, indent=2), encoding='utf8')
    print('AXISMELD_CYCLES_GPU_PASS', args.backend, record['device'], record['batches'])


def red_pixels(bpy, path):
    import numpy as np

    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        w, h = image.size
        assert w > 0 and h > 0
        pixels = np.empty(w * h * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        rgb = pixels.reshape(h, w, 4)[h // 4:3 * h // 4, w // 4:3 * w // 4, :3]
        assert np.isfinite(rgb).all()
        return int(((rgb[:, :, 0] > .6) & (rgb[:, :, 1] < .05) & (rgb[:, :, 2] < .05)).sum())
    finally:
        bpy.data.images.remove(image)


def suite(bpy):
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert not bpy.app.background and not bpy.app.online_access and bpy.app.factory_startup
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.utils.user_resource('CONFIG')).resolve() == root / 'user/config'
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects

    ensure_factory_objects()
    backend = os.environ['AXM_GPU_BACKEND']
    ctx = bpy.context
    win = ctx.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    space = area.spaces.active
    ctx.preferences.use_preferences_save = False
    ctx.preferences.view.render_display_type = 'NONE'
    prefs = ctx.preferences.addons['cycles'].preferences
    prefs.compute_device_type = backend
    devices = prefs.get_devices_for_type(backend)
    gpu = next(d for d in devices if d.type == backend and d.meets_driver_requirement)
    for d in prefs.devices:
        d.use = d.id == gpu.id
    assert prefs.has_active_device() and [d.id for d in prefs.devices if d.use] == [gpu.id]
    report = dict(device=gpu.name)
    scene = ctx.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'GPU'
    scene.cycles.use_denoising = scene.cycles.use_preview_denoising = False
    scene.cycles.use_adaptive_sampling = scene.cycles.use_preview_adaptive_sampling = False
    scene.cycles.preview_samples = scene.cycles.samples = 4
    scene.render.resolution_x = 384
    scene.render.resolution_y = 288
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = str(root / 'final.png')
    scene.view_settings.view_transform = 'Standard'
    cube = bpy.data.objects['Cube']
    mat = bpy.data.materials.new('GPU marker')
    nodes = mat.node_tree.nodes
    emission = nodes.new('ShaderNodeEmission')
    emission.inputs['Color'].default_value = (1, 0, 0, 1)
    output = next(n for n in nodes if n.type == 'OUTPUT_MATERIAL')
    mat.node_tree.links.new(emission.outputs[0], output.inputs['Surface'])
    cube.data.materials.clear()
    cube.data.materials.append(mat)
    space.overlay.show_overlays = False
    space.region_3d.view_perspective = 'CAMERA'
    print('GPU_STAGE preview', backend, gpu.name, flush=True)
    space.shading.type = 'RENDERED'
    area.tag_redraw()
    deadline = time.monotonic() + 140
    path = root / 'preview.png'
    while time.monotonic() < deadline:
        yield 1
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.screen.screenshot_area(filepath=str(path)) == {'FINISHED'}
        report['preview_pixels'] = red_pixels(bpy, path)
        if report['preview_pixels'] > 1000:
            break
    else:
        raise TimeoutError('GPU marker was not visible in viewport')
    yield .8
    space.shading.type = 'SOLID'
    yield .6
    print('GPU_STAGE final', backend, gpu.name, flush=True)
    events = []

    def complete(*_):
        events.append('complete')

    def cancel(*_):
        events.append('cancel')

    bpy.app.handlers.render_complete.append(complete)
    bpy.app.handlers.render_cancel.append(cancel)
    try:
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.render.render('INVOKE_DEFAULT', write_still=True) == {'RUNNING_MODAL'}
        deadline = time.monotonic() + 70
        while not events or bpy.app.is_job_running('RENDER'):
            assert time.monotonic() < deadline, events
            yield .15
        assert events == ['complete'], events
    finally:
        bpy.app.handlers.render_complete.remove(complete)
        bpy.app.handlers.render_cancel.remove(cancel)
    report['final_pixels'] = red_pixels(bpy, root / 'final.png')
    assert report['final_pixels'] > 1000 and scene.cycles.device == 'GPU'
    (root / 'pixels.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print('GPU_RENDER_FINISHED', flush=True)


def main():
    import bpy
    # Quick Setup is created before the first timer and obscures the preview marker.
    bpy.context.preferences.view.show_splash = False
    bpy.context.preferences.view.show_tooltips = False
    steps = suite(bpy)

    def tick():
        try:
            return next(steps)
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
        return None

    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if 'bpy' in sys.modules:
        main()
    else:
        launch()
