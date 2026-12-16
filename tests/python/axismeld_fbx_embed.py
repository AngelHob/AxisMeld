# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check which file is actually embedded for library-relative FBX textures."""
import hashlib
import json
import os
from pathlib import Path
import sys


def exercise(out):
    import bpy
    assert bpy.app.background and not bpy.app.online_access
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(
        Path(os.environ['AXISMELD_TEST_ROOT']))

    def reset():
        assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}

    def write_png(path, color):
        image = bpy.data.images.new('Sample', width=4, height=4)
        image.pixels[:] = (*color, 1.0) * 16
        image.file_format = 'PNG'
        image.filepath_raw = str(path)
        image.save()
        bpy.data.images.remove(image)
        return path.read_bytes()

    def cube(path):
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        ob = bpy.context.active_object
        mat = bpy.data.materials.new('Test')
        ob.data.materials.append(mat)
        tree = mat.node_tree
        tex = tree.nodes.new('ShaderNodeTexImage')
        tex.image = bpy.data.images.load(str(path))
        bsdf = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
        tree.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
        tex.image.filepath = '//' + path.name
        return tex.image

    def save(path):
        assert bpy.ops.wm.save_as_mainfile(filepath=str(path), relative_remap=False) == {'FINISHED'}

    def check(name, expected, other):
        path = out / (name + '.fbx')
        assert bpy.ops.export_scene.fbx(filepath=str(path), object_types={'MESH'}, bake_anim=False,
                                        path_mode='COPY', embed_textures=True) == {'FINISHED'}
        payload = path.read_bytes()
        result = dict(expected=payload.count(expected), other=payload.count(other))
        result['passed'] = result['expected'] == 1 and result['other'] == 0
        return result

    reset()
    asset = out / 'library'
    asset.mkdir()
    image = asset / 'sample.png'
    neighbor = out / image.name
    red = write_png(image, (1, 0, 0))
    blue = write_png(neighbor, (0, 0, 1))
    assert red != blue
    cube(image)
    library = asset / 'asset.blend'
    save(library)
    reset()
    save(out / 'shot.blend')
    with bpy.data.libraries.load(str(library), link=True, relative=True) as (src, dest):
        dest.objects = ['Cube']
    ob, = dest.objects
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    tex = next(n.image for n in ob.active_material.node_tree.nodes if n.type == 'TEX_IMAGE')
    assert tex.library and bpy.path.is_subdir(bpy.path.abspath(tex.filepath, library=tex.library), str(asset))
    assert Path(bpy.path.abspath(tex.filepath)).resolve() == neighbor
    results = {'linked_decoy': check('linked_decoy', red, blue)}
    neighbor.rename(out / 'moved.png')
    results['linked_missing_neighbor'] = check('linked_missing_neighbor', red, blue)
    (out / 'moved.png').rename(neighbor)
    reset()
    save(out / 'local.blend')
    tex = cube(neighbor)
    results['local'] = check('local', blue, red)
    tex.pack()
    neighbor.rename(out / 'packed.png')
    results['packed'] = check('packed', blue, red)
    (out / 'checks.json').write_text(json.dumps(results, indent=2), encoding='utf8')
    print('FBX_EMBED_COMPLETE', results, flush=True)


def launch():
    import argparse
    import subprocess
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    log = out / 'process.log'
    profile = out / 'profile'
    profile.mkdir()
    env = isolated_environment(profile)
    env.update(TIDE_FBX_DIR=str(out))
    with log.open('xb') as stream:
        proc = subprocess.run([str(binary), '--background', '--factory-startup', '--offline-mode',
                               '--threads', '2', '--disable-autoexec', '--python-exit-code', '1',
                               '--python', str(Path(__file__).resolve())],
                              cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
    text = log.read_text(encoding='utf8', errors='replace')
    checks = out / 'checks.json'
    results = json.loads(checks.read_text(encoding='utf8')) if checks.exists() else {}
    finished = 'FBX_EMBED_COMPLETE' in text and 'Blender quit' in text and not proc.returncode
    passed = (finished and len(results) == 4 and all(r['passed'] for r in results.values()) and
              not any(m in text for m in ('Traceback', 'WARNING: embedding file', 'EXCEPTION_ACCESS_VIOLATION')))
    with binary.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    report = dict(binarySha256=digest, cases=results, returncode=proc.returncode, passed=passed)
    (out / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print(report, flush=True)
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    if 'bpy' in sys.modules:
        exercise(Path(os.environ['TIDE_FBX_DIR']))
    else:
        launch()
