# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Move a linked, textured, animated shot and verify two actual renders after saving again."""
import hashlib
import json
import os
from pathlib import Path
import sys

LIBRARY = Path('资产库') / '标牌.blend'
TEXTURE = LIBRARY.parent / '贴图' / 'two colors.png'
SHOT = Path('镜头 01') / 'shot.blend'
REVISION = SHOT.with_name('shot v2.blend')


def sha(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def launch():
    import argparse
    import shutil
    import subprocess
    import tempfile

    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--window', action='store_true', help='Edit the copy on a private Windows desktop')
    args = parser.parse_args()
    if args.window and sys.platform != 'win32':
        parser.error('--window requires a private Windows desktop')
    binary = args.blender.resolve(strict=True)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)

    def step(folder, name):
        with tempfile.TemporaryDirectory(dir=out) as temp:
            env = isolated_environment(temp)
            env.update(AXISMELD_SHOT=str(folder), AXISMELD_STEP=name)
            env['AXISMELD_WINDOW_EDIT'] = '1' if args.window else '0'
            gui = args.window and name == 'resave'
            flags = ['--window-geometry', '60', '60', '1500', '920'] if gui else ['--background', '--factory-startup']
            cmd = [str(binary), *flags, '--offline-mode',
                   '--disable-autoexec', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
            log = out / (name + '.log')
            if gui:
                from axismeld_monitor_runner import run_private
                result = run_private(cmd, env, log)
                assert result['returncode'] == 0 and not result['foreground'], (result, log)
            else:
                with log.open('wb') as stream:
                    subprocess.run(cmd, env=env, cwd=out, timeout=180, stdout=stream,
                                   stderr=subprocess.STDOUT, check=True)
            text = log.read_text(encoding='utf8', errors='replace')
            assert 'HANDOFF_PASS ' + name in text and 'Traceback' not in text, log

    def hashes(base):
        return {p.as_posix(): sha(base / p) for p in (LIBRARY, TEXTURE, SHOT)}

    original, moved, negative = (out / name for name in ('原项目', '转交 副本', '缺图 对照'))
    (original / TEXTURE.parent).mkdir(parents=True)
    (original / SHOT.parent).mkdir()
    step(original, 'asset')
    step(original, 'animate')
    baseline = hashes(original)
    step(original, 'reference')
    shutil.copytree(original, moved)
    step(moved, 'resave')
    step(moved, 'reopen')
    variant = out / '换图 对照'
    shutil.copytree(original, variant, ignore=shutil.ignore_patterns(TEXTURE.name))
    step(variant, 'alternate')
    step(variant, 'recolor')
    assert sha(variant / TEXTURE) != baseline[TEXTURE.as_posix()]
    assert all(sha(variant / p) == baseline[p.as_posix()] for p in (LIBRARY, SHOT))
    shutil.copytree(original, negative, ignore=shutil.ignore_patterns(TEXTURE.name))
    step(negative, 'missing')
    assert hashes(original) == hashes(moved) == baseline
    metrics = [json.loads((out / (name + '.json')).read_text('utf8')) for name in ('reference', 'reopen')]
    for first, second in zip(*metrics, strict=True):
        assert abs(first['x'] - second['x']) < 1
        for key in ('red', 'green', 'pixels'):
            assert abs(first[key] - second[key]) <= first[key] * 0.03, (first, second)
    result = dict(binarySha256=sha(binary), sourceSha256=baseline, reference=metrics[0],
                  relocated=metrics[1], editedInWindow=args.window, missingTextureDetected=True,
                  alternate=json.loads((out / 'recolor.json').read_text('utf8')), status='PASS')
    (out / 'summary.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print('AXISMELD_SHOT_HANDOFF_PASS', result['binarySha256'], *metrics)


def make_texture(bpy, path, *, alternate=False):
    assert not path.exists()
    image = bpy.data.images.new('Two colors', width=16, height=16)
    red, green = [1, 0, 0, 1] * 8, [0, 1, 0, 1] * 8
    image.pixels[:] = (green + red if alternate else red + green) * 16
    image.filepath_raw = str(path)
    image.file_format = 'PNG'
    image.save()
    bpy.data.images.remove(image)


def asset(bpy, root):
    bpy.ops.mesh.primitive_plane_add(size=1.5)
    plane = bpy.context.object
    plane.name = 'Sign'
    plane.users_collection[0].name = 'Asset'
    path = root / TEXTURE
    make_texture(bpy, path)
    image = bpy.data.images.load(str(path))
    image.filepath = '//' + TEXTURE.relative_to(LIBRARY.parent).as_posix()
    material = bpy.data.materials.new('Print')
    tree = material.node_tree
    tree.nodes.clear()
    texture = tree.nodes.new('ShaderNodeTexImage')
    texture.image = image
    texture.interpolation = 'Closest'
    emission = tree.nodes.new('ShaderNodeEmission')
    output = tree.nodes.new('ShaderNodeOutputMaterial')
    tree.links.new(texture.outputs['Color'], emission.inputs['Color'])
    tree.links.new(emission.outputs[0], output.inputs['Surface'])
    plane.data.materials.append(material)
    assert bpy.ops.wm.save_as_mainfile(filepath=str(root / LIBRARY), relative_remap=False) == {'FINISHED'}


def animate(bpy, root):
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, 25
    scene.render.fps = 24
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 2
    scene.cycles.use_denoising = False
    scene.render.film_transparent = True
    scene.render.resolution_x, scene.render.resolution_y = 192, 108
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.view_settings.view_transform = 'Standard'
    bpy.ops.object.camera_add(location=(0, 0, 5))
    scene.camera = bpy.context.object
    scene.camera.data.type = 'ORTHO'
    scene.camera.data.ortho_scale = 6
    bpy.context.preferences.filepaths.save_version = 0
    assert bpy.ops.wm.save_as_mainfile(filepath=str(root / SHOT)) == {'FINISHED'}
    with bpy.data.libraries.load(str(root / LIBRARY), link=True, relative=True) as (source, dest):
        assert 'Asset' in source.collections
        dest.collections = ['Asset']
    prop = bpy.data.objects.new('Hero', None)
    scene.collection.objects.link(prop)
    prop.instance_type = 'COLLECTION'
    prop.instance_collection = dest.collections[0]
    for frame, x in ((1, -1.25), (25, 1.25)):
        prop.location.x = x
        assert prop.keyframe_insert(data_path='location', index=0, frame=frame)
    scene.frame_set(1)
    assert bpy.ops.wm.save_as_mainfile(filepath=str(root / SHOT)) == {'FINISHED'}


def render(bpy, scene, target, alternate):
    scene.render.filepath = str(target)
    assert bpy.ops.render.render(write_still=True) == {'FINISHED'}
    image = bpy.data.images.load(str(target))
    assert tuple(image.size) == (192, 108)
    rgba = image.pixels[:]
    bpy.data.images.remove(image)
    front = [i for i in range(0, len(rgba), 4) if rgba[i + 3] > 0.8]
    red = [i for i in front if rgba[i] > 0.7 and rgba[i + 1] < 0.1 and rgba[i + 2] < 0.1]
    green = [i for i in front if rgba[i + 1] > 0.7 and rgba[i] < 0.1 and rgba[i + 2] < 0.1]
    assert 2000 < len(front) < 2500 and min(len(red), len(green)) > 980, (len(front), len(red), len(green))

    def center(pixels):
        return sum(i // 4 % 192 for i in pixels) / len(pixels)

    delta = center(green) - center(red)
    assert abs(delta - (-24 if alternate else 24)) < 1, delta
    return dict(red=len(red), green=len(green), pixels=len(front), x=center(front), greenMinusRedX=delta)


def inspect_shot(bpy, root, step):
    if step != 'window':
        shot = REVISION if step == 'reopen' else SHOT
        assert bpy.ops.wm.open_mainfile(filepath=str(root / shot), use_scripts=False) == {'FINISHED'}
    scene = bpy.context.scene
    prop = scene.objects['Hero']
    obj = prop.instance_collection.objects['Sign']
    lib = obj.library
    assert lib and lib.filepath.startswith('//') and not obj.is_missing and not obj.data.is_missing
    assert Path(bpy.path.abspath(lib.filepath)).resolve(strict=True) == root / LIBRARY
    assert len(obj.data.vertices) == len(obj.data.loops) == 4 and len(obj.data.uv_layers) == 1
    material = obj.data.materials[0]
    assert material.library == lib and not material.is_missing
    image = next(n.image for n in material.node_tree.nodes if n.type == 'TEX_IMAGE')
    assert image.library == lib and image.filepath.startswith('//') and not image.packed_file
    actual = Path(bpy.path.abspath(image.filepath, library=image.library)).resolve()
    assert actual == root / TEXTURE
    missing = [Path(p).resolve() for p in bpy.utils.blend_paths(absolute=True) if p and not Path(p).is_file()]
    if step == 'missing':
        assert not actual.exists() and set(missing) == {actual}, missing
        return
    assert actual.is_file() and not missing, missing
    assert not prop.library and prop.animation_data.action and scene.render.fps == 24
    if step == 'window':
        return
    if step == 'resave':
        assert bpy.ops.wm.save_as_mainfile(filepath=str(root / REVISION)) == {'FINISHED'}
        return
    records = []
    for frame, expected in ((1, -1.25), (25, 1.25)):
        scene.frame_set(frame)
        assert abs(prop.location.x - expected) < 0.0001
        edited = step == 'reopen' and os.environ['AXISMELD_WINDOW_EDIT'] == '1'
        assert prop.location.z == (0.25 if edited and frame == 25 else 0.0)
        record = render(bpy, scene, root.parent / f'{step}-{frame}.png', step == 'recolor')
        assert abs(record['x'] - (95.5 + 32 * expected)) < 1, record
        records.append(record)
    (root.parent / (step + '.json')).write_text(json.dumps(records, indent=2), encoding='utf8')


def window_resave(bpy, root):
    import traceback
    from bl_ui import space_axismeld_workspaces as workspaces

    assert os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.app.background
    context = bpy.context

    def steps():
        yield 0.8
        assert bpy.ops.wm.open_mainfile(filepath=str(root / SHOT), use_scripts=False) == {'FINISHED'}
        yield 1.5
        inspect_shot(bpy, root, 'window')
        for key in ('ANIMATION', 'UV', 'RENDERING', 'GENERAL'):
            win, = (w for w in context.window_manager.windows if not w.parent)
            with context.temp_override(window=win):
                assert bpy.ops.workspace.axismeld_workspace_profile(
                    'EXEC_DEFAULT', False, action='PRESET', target=key) == {'FINISHED'}
            yield 1.0
            assert not workspaces._pending and workspaces._builtin(win.workspace) == key
            assert win.workspace.get('axismeld_maya_layout') == 1
            assert Path(bpy.data.filepath) == root / SHOT
            assert win.scene.objects['Hero'].instance_collection.library
            if key == 'ANIMATION':
                area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
                with context.temp_override(window=win, area=area):
                    assert bpy.ops.ed.undo_push(message='Before extra animation') == {'FINISHED'}
                    prop = win.scene.objects['Hero']
                    for frame, z in ((1, 0.0), (25, 0.25)):
                        prop.location.z = z
                        assert prop.keyframe_insert(data_path='location', index=2, frame=frame)
                    win.scene.frame_set(25)
                    assert bpy.ops.ed.undo_push(message='Added animation') == {'FINISHED'}
                    assert bpy.ops.ed.undo() == {'FINISHED'}
                    context.scene.frame_set(25)
                    assert context.scene.objects['Hero'].location.z == 0.0
                    assert bpy.ops.ed.redo() == {'FINISHED'}
            context.scene.frame_set(25)
            assert tuple(context.scene.objects['Hero'].location) == (1.25, 0.0, 0.25)
            print('WORKSPACE_PASS', key, flush=True)
        assert bpy.ops.wm.save_as_mainfile(filepath=str(root / REVISION)) == {'FINISHED'}
        print('HANDOFF_PASS resave', flush=True)

    iterator = steps()

    def tick():
        try:
            return next(iterator)
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)

    bpy.app.timers.register(tick, first_interval=1, persistent=True)


def main():
    import bpy
    root = Path(os.environ['AXISMELD_SHOT'])
    step = os.environ['AXISMELD_STEP']
    assert not bpy.app.online_access
    if step == 'resave' and os.environ['AXISMELD_WINDOW_EDIT'] == '1':
        window_resave(bpy, root)
        return
    assert bpy.app.background
    if step == 'alternate':
        make_texture(bpy, root / TEXTURE, alternate=True)
    elif step in {'asset', 'animate'}:
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete()
        (asset if step == 'asset' else animate)(bpy, root)
    else:
        inspect_shot(bpy, root, step)
    print('HANDOFF_PASS', step, flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    if 'bpy' in sys.modules:
        main()
    else:
        launch()
