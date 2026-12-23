# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline regression for fractional timing, merged actions and same-name external images."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_sample(root):
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 0.01
    scene.render.fps, scene.render.fps_base = 30, 1.001
    scene.frame_start, scene.frame_end = 1, 301
    materials = []
    for i, color in enumerate(((0.9, 0.1, 0.1, 1.0), (0.1, 0.1, 0.9, 1.0))):
        path = root / '色板' / str(i) / 'mark.png'
        path.parent.mkdir(parents=True)
        image = bpy.data.images.new('Color', width=8, height=5)
        image.pixels[:] = color * 40
        image.file_format = 'PNG'
        image.filepath_raw = str(path)
        image.save()
        bpy.data.images.remove(image)
        mat = bpy.data.materials.new('Paint' + str(i))
        tree = mat.node_tree
        texture = tree.nodes.new('ShaderNodeTexImage')
        texture.image = bpy.data.images.load(str(path), check_existing=False)
        tree.links.new(texture.outputs['Color'], tree.nodes['Principled BSDF'].inputs['Base Color'])
        materials.append(mat)
    bpy.ops.object.empty_add()
    parent = bpy.context.object
    parent.name = 'Fixture'
    for frame, x in ((1, 0), (151, 240), (301, -75)):
        parent.location.x = x
        parent.keyframe_insert(data_path='location', index=0, frame=frame)
    for i, name in enumerate(('Panel_A', 'Panel A', '主 舱盖')):
        bpy.ops.mesh.primitive_cube_add(size=100 - i * 20, location=(0, i * 150, 0))
        ob = bpy.context.object
        ob.name = name
        ob.parent = parent
        for material in materials:
            ob.data.materials.append(material)
        for face in ob.data.polygons:
            face.material_index = (i + (face.index < 2)) % 2
    scene.frame_set(226)
    expected = dict(x=parent.matrix_world.translation.x * scene.unit_settings.scale_length,
                    images=[sha(root / '色板' / str(i) / 'mark.png') for i in range(2)])
    assert len(set(expected['images'])) == 2
    (root / 'sample.json').write_text(json.dumps(expected), encoding='utf8')
    scene.frame_set(12, subframe=0.25)
    assert len(bpy.context.selected_objects) == 1
    result = bpy.ops.export_scene.axismeld_export_maya(filepath=str(root / 'original.ma'))
    assert result == {'FINISHED'} and (scene.frame_current, scene.frame_subframe) == (12, 0.25)
    assert bpy.ops.export_scene.fbx(filepath=str(root / 'direct.fbx'), path_mode='ABSOLUTE',
                                    bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False,
                                    bake_anim_simplify_factor=0.0) == {'FINISHED'}


def make_relative_scenes(root):
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        import maya.api.OpenMaya as om
        import maya.cmds as cmds
        assert cmds.about(batch=True)
        assert Path(cmds.internalVar(userAppDir=True)).resolve() == Path(os.environ['MAYA_APP_DIR']).resolve()
        cmds.file((root / 'original.ma').as_posix(), open=True, force=True, prompt=False,
                  executeScriptNodes=False)
        assert len(cmds.ls(type='mesh', noIntermediate=True)) == 3
        assert abs(cmds.findKeyframe('Fixture', which='last') - 301) < 0.001
        assert len(cmds.ls(type='file')) == 2
        for name in cmds.ls(type='file'):
            selection = om.MSelectionList()
            selection.add(name)
            plug = om.MFnDependencyNode(selection.getDependNode(0)).findPlug('fileTextureName', False)
            relative = Path(plug.asString()).relative_to(root)
            plug.setString(relative.as_posix())
        cmds.playbackOptions(minTime=1, maxTime=301, animationStartTime=1, animationEndTime=301)
        for suffix, kind in (('ma', 'mayaAscii'), ('mb', 'mayaBinary')):
            cmds.file(rename=(root / ('relative.' + suffix)).as_posix())
            cmds.file(save=True, type=kind, prompt=False)
        cmds.file(new=True, force=True, executeScriptNodes=False)
    finally:
        maya.standalone.uninitialize()


def action_times(obj):
    return [tuple(point.co) for layer in obj.animation_data.action.layers
            for strip in layer.strips for bag in strip.channelbags for curve in bag.fcurves
            for point in curve.keyframe_points]


def verify(root):
    import bpy

    sample = json.loads((root / 'sample.json').read_text(encoding='utf8'))
    expected = sample['images']
    special = root / '附件 ; $ %'
    missing = root / '缺少同名图 ;'
    shutil.copytree(root / '色板', special / '色板')
    shutil.copytree(root / '色板/0', missing / '色板/0')
    shutil.copyfile(root / '色板/0/mark.png', missing / 'mark.png')  # Deliberate decoy.
    shutil.copyfile(root / 'relative.ma', root / '样机 ; $ %.ma')
    shutil.copyfile(root / 'relative.mb', special / '相对.mb')
    shutil.copyfile(root / 'relative.ma', missing / '缺图.ma')
    originals = {p: sha(p) for p in root.rglob('*') if p.is_file()}

    def check(path, merge=False, missing_image=False, another=False):
        if not another:
            bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.unit_settings.system = 'METRIC'
        scene.unit_settings.scale_length = 0.001 if merge else 1
        scale = scene.unit_settings.scale_length
        if merge and not another:
            scene.render.fps, scene.render.fps_base = 24, 1.001
            bpy.ops.object.empty_add()
            held = bpy.context.object
            held.name = 'Fixture'
            for f in (33, 104):
                held.location.y = f
                held.keyframe_insert(data_path='location', index=1, frame=f)
            bpy.ops.mesh.primitive_cube_add()
            bpy.context.object.name = 'Panel_A'
            bpy.context.object.data.materials.append(bpy.data.materials.new('Paint0'))
        before = set(scene.objects)
        curves = {o: action_times(o) for o in before if o.animation_data and o.animation_data.action}
        direct = path.suffix == '.fbx'
        if direct:
            result = bpy.ops.import_scene.fbx(filepath=str(path), use_image_search=False)
        else:
            result = bpy.ops.import_scene.axismeld_import_maya(filepath=str(path), trusted=True)
        assert result == {'FINISHED'} and all(action_times(o) == old for o, old in curves.items())
        assert scene.render.fps == (24 if merge else 30) and abs(scene.render.fps_base - 1.001) < 1e-6
        added = set(scene.objects) - before
        parent, = [o for o in added if o.type == 'EMPTY']
        parts = sorted((o for o in added if o.type == 'MESH'), key=lambda o: -o.dimensions.x)
        assert len(parts) == 3 and len(added) == 4
        ratio, offset = (0.8 if merge else 1.0), (1 if direct else 0)
        span = list(parent.animation_data.action.frame_range)
        assert max(abs(x - f * ratio - offset) for x, f in zip(span, (1, 301))) < 0.0005, span
        position = 226 * ratio + offset
        scene.frame_set(int(position), subframe=position - int(position))
        assert abs(parent.matrix_world.translation.x * scale - sample['x']) < 0.00001
        for i, obj in enumerate(parts):
            assert obj.parent == parent and len(obj.data.uv_layers.active.uv) == 24
            assert abs(obj.dimensions.x * scale - (1 - i * 0.2)) < 0.00001
            hashes = []
            for mat in obj.data.materials:
                image, = [link.from_node.image for link in mat.node_tree.links
                          if link.to_socket.name == 'Base Color' and link.from_node.type == 'TEX_IMAGE']
                actual = Path(bpy.path.abspath(image.filepath)).resolve()
                hashes.append(sha(actual) if actual.is_file() else None)
            by_face = [hashes[poly.material_index] for poly in obj.data.polygons]
            want = [expected[0], None if missing_image else expected[1]]
            assert by_face == [want[(i + (j < 2)) % 2] for j in range(6)], by_face
        print('CHECKED', path.name, merge, span, flush=True)

    check(root / 'direct.fbx')
    check(root / 'relative.ma')
    check(root / '样机 ; $ %.ma')
    check(special / '相对.mb')
    check(root / '样机 ; $ %.ma', merge=True)
    check(special / '相对.mb', merge=True, another=True)
    check(missing / '缺图.ma', missing_image=True)
    assert all(sha(p) == original for p, original in originals.items())


def launch():
    import argparse
    import subprocess
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--mayapy', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    maya = args.mayapy.resolve(strict=True)
    axis = args.blender.resolve(strict=True)
    assert maya.name.lower() == 'mayapy.exe' and axis.suffix.lower() == '.exe'
    for phase in ('create', 'relative', 'verify'):
        folder = out / phase
        folder.mkdir()
        env = isolated_environment(folder)
        env.update(AXM_FPS_IMAGES_PHASE=phase, AXM_FPS_IMAGES_SAMPLE=str(out / '样机 甲'), AXISMELD_MAYAPY=str(maya),
                   MAYA_APP_DIR=str(folder / 'maya'), MAYA_PROJECT=str(folder / 'project'),
                   MAYA_SKIP_USERSETUP_PY='1', MAYA_DISABLE_CIP='1', MAYA_DISABLE_ADP='1', MAYA_NO_HOME='1')
        if phase == 'relative':
            for key in ('MAYA_SCRIPT_PATH', 'MAYA_MODULE_PATH', 'MAYA_PLUG_IN_PATH',
                        'MAYA_SHELF_PATH', 'MAYA_ENV_DIR', 'MAYA_CUSTOM_TEMPLATE_PATH'):
                env.pop(key, None)
            (folder / 'maya').mkdir()
            (folder / 'project').mkdir()
            shutil.copyfile(__file__, folder / 'scene_test.py')
            cmd = [maya, '-B', 'scene_test.py']
        else:
            cmd = [axis, '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--threads', '4', '--python-exit-code', '1', '--python', Path(__file__).resolve()]
        log = out / (phase + '.log')
        with log.open('xb') as stream:
            proc = subprocess.run(cmd, cwd=folder, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=420)
        text = log.read_bytes()
        assert proc.returncode == 0 and b'PHASE_COMPLETE' in text and b'Traceback' not in text, log
        if phase == 'verify':
            assert text.count(b'Check unresolved relative texture links') == 1, log
        print(phase, 'ok', flush=True)
    print('AXISMELD_MAYA_FPS_IMAGES_PASS')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    if 'AXM_FPS_IMAGES_PHASE' not in os.environ:
        launch()
    else:
        stage = os.environ['AXM_FPS_IMAGES_PHASE']
        if stage != 'relative':
            import bpy
            assert bpy.app.background and not bpy.app.online_access
            bpy.context.preferences.view.language = 'en_US'
        {'create': make_sample, 'relative': make_relative_scenes, 'verify': verify}[stage](
            Path(os.environ['AXM_FPS_IMAGES_SAMPLE']))
        print('PHASE_COMPLETE', stage, flush=True)
