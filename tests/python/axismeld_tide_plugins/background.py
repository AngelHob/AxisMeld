# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run a single real editing or exchange step and write a verifiable observation."""
from pathlib import Path
from mathutils import Vector
from collections import Counter
from array import array
import hashlib
import json
import os
import sys
import xml.etree.ElementTree as ET
import bpy
import bmesh
import addon_utils

out = Path(os.environ['TIDE_DIR']).resolve()
stage = os.environ['TIDE_STAGE']
asset = os.environ['TIDE_MODE'] in {'asset', 'reuse'}
src = out / 'project' / 'assets' / 'Tide07.blend'
C = bpy.context
D = bpy.data
assert bpy.app.background and not bpy.app.online_access and not C.preferences.filepaths.use_scripts_auto_execute
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(
    Path(os.environ['AXISMELD_TEST_ROOT']).resolve())
C.preferences.use_preferences_save = False
plugins = {}


def enable(name):
    if not addon_utils.check(name)[1]:
        assert addon_utils.enable(name, default_set=True), name
    assert addon_utils.check(name)[1]
    mod = sys.modules[name]
    plugins[name] = list(mod.bl_info.get('version', ()))
    return mod


def op(result):
    assert result == {'FINISHED'}, result


def active(ob):
    for item in C.selected_objects:
        item.select_set(False)
    ob.select_set(True)
    C.view_layer.objects.active = ob
    assert C.active_object == ob


def load(name, folder=out):
    return json.loads((folder / (name + '.json')).read_text('utf8'))


def saved(name, folder=out):
    op(bpy.ops.wm.save_as_mainfile(filepath=str(folder / (name + '.blend')), check_existing=False))


def opened(name, folder=out):
    op(bpy.ops.wm.open_mainfile(filepath=str(folder / (name + '.blend')), load_ui=False, use_scripts=False))


def linked():
    assert src.is_file()
    with D.libraries.load(str(src), link=True, relative=True) as (a, b):
        assert 'TIDE07' in a.collections
        b.collections = ['TIDE07']
    coll = b.collections[0]
    C.scene.collection.children.link(coll)
    C.view_layer.update()
    assert coll.library and len(coll.all_objects) > 10
    return coll


def rigstate(rig):
    meta = D.objects['TideReference']
    assert meta.data.rigify_target_rig == rig
    counts = Counter(('deforms' if b.name.startswith('DEF-') else
                      'mechanisms' if b.name.startswith(('MCH-', 'ORG-')) else 'controls') for b in rig.data.bones)
    assert counts['deforms'] > 10 and counts['controls'] > 10 and rig.data.get('rig_id')
    constraints = sum(len(b.constraints) for b in rig.pose.bones)
    widgets = sum(b.custom_shape is not None for b in rig.pose.bones)
    assert constraints > 10 and widgets > 5
    return dict(counts=dict(counts), constraints=constraints, widgets=widgets,
                metarigBones=len(meta.pose.bones), rig=rig.name, root=list(rig.pose.bones['root'].location))


def rigify():
    import rigify as module
    plugins['rigify_builtin'] = list(module.bl_info['version'])
    assert bpy.ops.object.armature_basic_human_metarig_add.poll()
    op(bpy.ops.object.armature_basic_human_metarig_add())
    meta = C.active_object
    meta.name = 'TideReference'
    op(bpy.ops.pose.rigify_generate())
    rig = meta.data.rigify_target_rig
    assert rig and rig != meta
    C.view_layer.update()
    defbones = [b for b in rig.pose.bones if b.name.startswith('DEF-')]
    before = [b.head.copy() for b in defbones]
    rig.pose.bones['root'].location = Vector((.32, .18, .11))
    C.view_layer.update()
    moved = sum((b.head - p).length > .15 for b, p in zip(defbones, before))
    assert moved >= 10, moved
    state = rigstate(rig)
    saved('rig')
    report = dict(state=state, defMoved=moved)
    if 'TIDE_MWK' in os.environ:
        from bl_pkg import bl_extension_utils as ex
        archive = os.environ['TIDE_MWK']
        m = ex.pkg_manifest_dict_from_archive_or_error(archive)
        assert m['id'] == 'allset' and m['version'] == '0.22.0'
        errors = []

        def rejects(v):
            return ex.pkg_manifest_params_compatible_or_error(
                blender_version_min=m['blender_version_min'], blender_version_max=m['blender_version_max'],
                platforms=m.get('platforms') or [], python_versions=[], this_platform=ex.platform_from_this_system(),
                this_blender_version=v, this_python_version=sys.version_info[:3], error_fn=errors.append)
        assert rejects(tuple(bpy.app.version)) and not rejects((5, 3, 0)) and not errors
        report['MWK'] = dict(version=m['version'], maxExclusive=m['blender_version_max'], manifestOnly=True,
                             accepted53=True, accepted54=False,
                             sha=hashlib.sha256(Path(archive).read_bytes()).hexdigest())
    return report


def rig_back():
    opened('rig')
    expected = load('rigify')['state']
    rig = D.objects[expected['rig']]
    assert rigstate(rig) == expected
    assert not C.preferences.filepaths.use_scripts_auto_execute
    return dict(restored=True, generatedScriptExecuted=False)


def motion(rig, frames):
    values = {}
    for frame in frames:
        C.scene.frame_set(frame)
        values[str(frame)] = {}
        for bone in rig.pose.bones:
            delta = rig.matrix_world @ bone.matrix @ bone.bone.matrix_local.inverted()
            values[str(frame)][bone.name] = dict(
                head=list(rig.matrix_world @ bone.head), rotation=[x for row in delta.to_3x3() for x in row])
    return values


def bvh():
    enable('io_anim_bvh')
    coll = linked()
    rig = coll.all_objects['RIG_Sub']
    assert rig.animation_data and rig.animation_data.action
    C.scene.render.fps = 24
    active(rig)
    frames = range(1, 145)
    mv = motion(rig, frames)
    assert all((Vector(mv['1'][k]['head']) - Vector(mv['96'][k]['head'])
                ).length > .025 for k in ('Finger.A', 'Finger.B'))
    assert len(mv['1']) == 7
    for rotor in ('Rotor.L', 'Rotor.R'):
        ref = mv['1'][rotor]['rotation']
        assert max(abs(x - y) for x, y in zip(ref, mv['5'][rotor]['rotation'])) > .5
    op(bpy.ops.export_anim.bvh(filepath=str(out / 'motion.bvh'), frame_start=1, frame_end=144, rotate_mode='XYZ'))
    txt = (out / 'motion.bvh').read_text()
    assert 'Frames: 144' in txt
    (out / 'motion.json').write_text(json.dumps(mv), 'utf8')
    return dict(bones=sorted(mv['1']), frames=len(mv), fps=24,
                motionHash=hashlib.sha256((out / 'motion.json').read_bytes()).hexdigest())


def bvh_back():
    enable('io_anim_bvh')
    C.scene.render.fps = 24
    import warnings
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter('always', ResourceWarning)
        op(bpy.ops.import_anim.bvh(filepath=str(out / 'motion.bvh'), target='ARMATURE', axis_forward='Y', axis_up='Z',
                                   frame_start=1, rotate_mode='QUATERNION'))
    unclosed = [str(w.message) for w in captured if issubclass(w.category, ResourceWarning)]
    for warning in captured:
        print(warning.category.__name__, str(warning.message), flush=True)
    rig = C.active_object
    assert rig.type == 'ARMATURE' and rig.animation_data.action
    ref = load('motion')
    mv = motion(rig, range(1, 145))
    assert set(ref) == set(mv) and all(set(mv[f]) == set(ref[f]) for f in mv)
    errors = {k: max((Vector(ref[f][k]['head']) - Vector(mv[f][k]['head'])).length for f in mv) for k in ref['1']}
    rotation_errors = {k: max(abs(x - y) for f in mv for x, y in
                              zip(ref[f][k]['rotation'], mv[f][k]['rotation'])) for k in ref['1']}
    print('BVH_POSITION_ERRORS', errors, flush=True)
    print('BVH_ROTATION_MATRIX_ERRORS', rotation_errors, flush=True)
    assert max(errors.values()) < .00005 and max(rotation_errors.values()) < .00005
    assert not unclosed, unclosed
    return dict(frames=len(mv), bones=len(errors), maxPositionError=max(errors.values()),
                maxRotationMatrixError=max(rotation_errors.values()), unclosedFiles=0)


def mapped_image(o):
    for mat in o.data.materials:
        if not mat or not mat.node_tree:
            continue
        for n in mat.node_tree.nodes:
            if n.type == 'TEX_IMAGE' and n.image:
                return n.image


def picture(image):
    assert image and image.size[0] and image.size[1], image
    pixels = array('f', [0.0]) * len(image.pixels)
    image.pixels.foreach_get(pixels)
    return dict(size=list(image.size), digest=hashlib.sha256(pixels.tobytes()).hexdigest())


def snapshot(obj):
    mesh = obj.data
    uv = mesh.uv_layers.active
    assert uv and len(uv.data) == len(mesh.loops) > 0 and len(mesh.polygons) > 0
    flat = []
    for loop in mesh.loops:
        pt = obj.matrix_world @ mesh.vertices[loop.vertex_index].co
        flat.append([*pt, *uv.data[loop.index].uv])
    return flat


def checkmesh(ob, ref, folder=out):
    seen = snapshot(ob)
    expected = load('coords', folder)
    assert len(seen) == len(expected) == len(ob.data.polygons) * 3
    queue = list(seen)
    delta = 0
    for row in expected:
        # Preserve duplicate corners along the UV seam and tolerate coordinate conversion noise.
        near = min(queue, key=lambda item: max(abs(v - w) for v, w in zip(row, item)))
        delta = max(delta, max(abs(v - w) for v, w in zip(row, near)))
        queue.remove(near)
    assert not queue and delta < .00002, delta
    image = picture(mapped_image(ob)) if asset else None
    assert image == ref['texture'], image
    return dict(triangles=len(ob.data.polygons), uvLayer=ob.data.uv_layers.active.name, cornerCount=len(seen),
                maxCornerError=delta, texture=image)


def export(folder=out):
    for name in ('io_mesh_uv_layout', 'io_scene_fbx', 'io_scene_gltf2'):
        enable(name)
    if asset:
        coll = linked()
        source = coll.all_objects['Decal_Port']
        assert source.library and source.data.uv_layers.active and source.type == 'MESH'
        image = mapped_image(source)
        assert Path(bpy.path.abspath(image.filepath, library=image.library)
                    ).resolve() == out / 'project' / 'textures' / 'HullMark.png'
        ob = D.objects.new('ExportPart', source.data.copy())
        C.scene.collection.objects.link(ob)
        ob.matrix_world = source.matrix_world.copy()
        assert not ob.modifiers
        texture = picture(image)
        linked_count = len(coll.all_objects)
    else:
        op(bpy.ops.mesh.primitive_cube_add(size=2, location=(.17, .24, .32), calc_uvs=True))
        ob = C.active_object
        ob.name = 'ExportPart'
        texture = None
        linked_count = 0
    C.view_layer.update()
    active(ob)
    assert len(C.selected_objects) == 1
    faces = len(ob.data.polygons)
    op(bpy.ops.uv.export_layout(filepath=str(folder / 'Layout.svg'), mode='SVG', size=(1024, 1024),
                                export_all=True, modified=False))
    root = ET.parse(folder / 'Layout.svg').getroot()
    polys = list(root.iter('{http://www.w3.org/2000/svg}polygon'))
    assert len(polys) == faces and root.get('width') == '1024'
    assert all(len(row.attrib['points'].split()) >= 3 for row in polys)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    coords = snapshot(ob)
    (folder / 'coords.json').write_text(json.dumps(coords), 'utf8')
    op(bpy.ops.export_scene.fbx(filepath=str(folder / 'Part.fbx'), use_selection=True, bake_anim=False,
                                object_types={'MESH'}, use_mesh_modifiers=False, path_mode='COPY', embed_textures=True))
    op(bpy.ops.export_scene.gltf(filepath=str(folder / 'Part.glb'), export_format='GLB', use_selection=True,
                                 export_texcoords=True, export_animations=False, export_apply=False))
    for name in ('Part.fbx', 'Part.glb'):
        assert (folder / name).stat().st_size > 100
    saved('handoff', folder)
    return dict(source='Decal_Port' if asset else 'cube', links=linked_count, faces=faces,
                corners=len(coords), texture=texture, polygonSVG=len(polys))


def exchange(kind=stage, folder=out):
    ref = load('export', folder)
    old = set(C.scene.objects)
    if kind == 'glb':
        enable('io_scene_gltf2')
        op(bpy.ops.import_scene.gltf(filepath=str(folder / 'Part.glb'), merge_vertices=False))
    else:
        enable('io_scene_fbx')
        op(bpy.ops.import_scene.fbx(filepath=str(folder / 'Part.fbx'), use_image_search=False))
    items = [o for o in C.scene.objects if o not in old and o.type == 'MESH']
    assert len(items) == 1
    assert not any(o.library for o in D.objects)
    return checkmesh(items[0], ref, folder)


def svg():
    enable('io_curve_svg')
    op(bpy.ops.import_curve.svg(filepath=str(out / 'Layout.svg')))
    curves = [o for o in C.scene.objects if o.type == 'CURVE']
    splines = [s for o in curves for s in o.data.splines]
    print('SVG', len(curves), len(splines))
    assert len(splines) == load('export')['polygonSVG']
    assert all(s.use_cyclic_u for s in splines)
    return dict(curves=len(curves), closedPaths=len(splines))


def reopen(folder=out):
    ref = load('export', folder)
    opened('handoff', folder)
    if asset:
        coll = D.collections['TIDE07']
        assert len(coll.all_objects) == ref['links']
        assert coll.library.filepath.startswith('//') and Path(bpy.path.abspath(coll.library.filepath)).resolve() == src
        assert all(Path(v).is_file() for v in bpy.utils.blend_paths(absolute=True, local=False, packed=False))
    ob = C.scene.objects['ExportPart']
    return checkmesh(ob, ref, folder)


def extrema(mesh, matrix):
    pts = [matrix @ vertex.co for vertex in mesh.vertices]
    return [fn(row[i] for row in pts) for fn in (min, max) for i in range(3)]


def shot_write():
    kind = stage.split('_')[1]
    path = out / 'project' / 'shots' / 'Tide07.blend'
    op(bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False))
    sub = C.scene.objects['Tide07 • flight']
    C.scene.frame_set(94)
    active(sub)
    assert len(C.selected_objects) == 1 and sub.instance_type == 'COLLECTION'
    collection = sub.instance_collection
    assert Path(bpy.path.abspath(collection.library.filepath)).resolve() == src
    decals = {}
    meshes = {}
    graph = C.evaluated_depsgraph_get()
    for item in collection.all_objects:
        if item.type != 'MESH':
            continue
        ev = item.evaluated_get(graph)
        meshes[item.name] = extrema(ev.data, sub.matrix_world @ ev.matrix_world)
        if item.name in ('Decal_Port', 'Decal_Starboard'):
            decals[item.name] = [[*(sub.matrix_world @ Vector(row[:3])), *row[3:]] for row in snapshot(ev)]
    assert len(decals) == 2 and len(meshes) > 100
    (out / ('coords_' + kind + '.json')).write_text(json.dumps(decals), 'utf8')
    (out / ('meshes_' + kind + '.json')).write_text(json.dumps(meshes), 'utf8')
    texture = picture(mapped_image(collection.all_objects['Decal_Port']))
    target = out / ('Vehicle.' + kind)
    if kind == 'glb':
        enable('io_scene_gltf2')
        # Current frame alone still leaves bone-parented children in their rest pose.
        op(bpy.ops.export_scene.gltf(
            filepath=str(target), export_format='GLB', use_selection=True,
            export_animations=False, export_apply=True, export_current_frame=True,
            export_skins=False, export_rest_position_armature=False))
    else:
        enable('io_scene_fbx')
        op(bpy.ops.export_scene.fbx(
            filepath=str(target), use_selection=True, bake_anim=False,
            object_types={'MESH', 'EMPTY'}, use_mesh_modifiers=True, path_mode='COPY', embed_textures=True))
    return dict(meshes=len(meshes), frame=94, texture=texture, size=target.stat().st_size)


def shot_read():
    kind = stage.split('_')[1]
    ref = load('shot_' + kind)
    old = set(C.scene.objects)
    if kind == 'glb':
        enable('io_scene_gltf2')
        op(bpy.ops.import_scene.gltf(filepath=str(out / 'Vehicle.glb'), merge_vertices=False))
    else:
        enable('io_scene_fbx')
        op(bpy.ops.import_scene.fbx(filepath=str(out / 'Vehicle.fbx'), use_image_search=False))
    C.view_layer.update()
    items = [o for o in C.scene.objects if o.type == 'MESH' and o not in old]

    def key(name):
        if kind == 'glb':
            return name
        # FBX names include an instance prefix and can end in a truncated-name hash.
        assert name.startswith('Tide07 • flight|') and '_L_Tide07.blend' in name, name
        return name.split('|')[1].partition('_L_Tide07.blend')[0]

    actual = {key(o.name): o for o in items}
    expected = load('meshes_' + kind)
    missing = sorted(set(expected) - actual.keys())
    extra = sorted(actual.keys() - set(expected))
    print('MESH_COUNTS', len(actual), len(expected), 'MISSING', missing, 'EXTRA', extra, flush=True)
    assert len(actual) == len(items) == len(expected) == ref['meshes'] and not missing and not extra
    bounds = {name: max(abs(x - y) for x, y in zip(extrema(ob.data, ob.matrix_world), expected[name]))
              for name, ob in actual.items()}
    print('BOUNDS', sorted(bounds.items(), key=lambda it: -it[1])[:8], flush=True)
    assert max(bounds.values()) < .0001

    def distance(src_rows, dst_rows):
        # GLB splits quads. Test both directions without requiring the same number of repeated corners.
        return max(min(max(abs(x - y) for x, y in zip(p, q)) for q in dst_rows) for p in src_rows)

    details = {}
    for name, grid in load('coords_' + kind).items():
        ob = actual[name]
        seen = snapshot(ob)
        delta = max(distance(grid, seen), distance(seen, grid))
        data = picture(mapped_image(ob))
        details[name] = dict(worldUV=delta, texture=data == ref['texture'], before=len(grid), after=len(seen))
        print('TIDE_SHOT_MESH', name, details[name], flush=True)
    assert len(details) == 2 and all(v['texture'] and v['worldUV'] < .00005 for v in details.values())
    return dict(meshes=len(items), details=details, maxBoundsError=max(bounds.values()))


def gn_write():
    path = out / 'project' / 'shots' / 'Tide07.blend'
    op(bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False))
    C.scene.frame_set(94)
    bubbles = C.scene.objects['Bubble columns']
    active(bubbles)
    assert len(C.selected_objects) == 1 and bubbles.modifiers['Rising current'].type == 'NODES'
    graph = C.evaluated_depsgraph_get()
    source = bubbles.evaluated_get(graph)
    # Copy matrices by value. Only the exporter itself should access temporary Object wrappers.
    matrices = [[x for row in ins.matrix_world for x in row] for ins in graph.object_instances
                if ins.is_instance and ins.parent == source]
    assert len(matrices) == len(bubbles.data.vertices) == 164
    (out / 'bubbles.json').write_text(json.dumps(matrices), 'utf8')
    print('TIDE_BUBBLES', len(matrices), flush=True)
    enable('io_scene_gltf2')
    target = out / 'Bubbles.glb'
    op(bpy.ops.export_scene.gltf(
        filepath=str(target), export_format='GLB', use_selection=True, export_gn_mesh=True,
        export_animations=False, export_apply=True, export_current_frame=True,
        export_skins=False, export_rest_position_armature=False))
    return dict(instances=len(matrices), frame=94, size=target.stat().st_size, experimental=True)


def gn_read():
    old = set(C.scene.objects)
    enable('io_scene_gltf2')
    op(bpy.ops.import_scene.gltf(filepath=str(out / 'Bubbles.glb'), merge_vertices=False))
    C.view_layer.update()
    items = [o for o in C.scene.objects if o.type == 'MESH' and o not in old and len(o.data.polygons)]
    counts = Counter(len(o.data.polygons) for o in items)
    expected = load('bubbles')
    print('TIDE_BUBBLE_FACES', len(items), counts, flush=True)
    assert len(items) == len(expected) and set(counts) == {80}
    seen = [[x for row in item.matrix_world for x in row] for item in items]
    delta = 0
    for row in expected:
        near = min(seen, key=lambda item: max(abs(v - w) for v, w in zip(row, item)))
        delta = max(delta, max(abs(v - w) for v, w in zip(row, near)))
        seen.remove(near)
    assert not seen and delta < .00002, delta
    return dict(instances=len(items), triangles=80 * len(items), maxMatrixError=delta, experimental=True)


def pose_make():
    enable('pose_library')
    from pose_library.pose_creation import PoseActionCreator, PoseCreationParams
    coll = linked()
    C.scene.frame_set(96)
    rig = coll.all_objects['RIG_Sub']
    selected = frozenset(('Shoulder', 'Elbow', 'Finger.A', 'Finger.B'))
    expected = {key: list(rig.pose.bones[key].rotation_euler) for key in sorted(selected)}
    assert all(abs(euler[2]) > .15 for euler in expected.values())
    anim = rig.animation_data
    params = PoseCreationParams(armature_ob=rig, src_action=anim.action, src_action_slot=anim.action_slot,
                                src_frame_nr=96, bone_names=selected, new_asset_name='Inspect')
    action = PoseActionCreator(params).create()
    action.asset_mark()
    assert action.asset_data and len(action.slots) == 1
    curves = action.layers[0].strips[0].channelbags[0].fcurves
    assert len(curves) >= 36
    assert all(len(fc.keyframe_points) == 1 and fc.keyframe_points[0].co.x == 96 for fc in curves)
    assert {fc.group.name for fc in curves} == selected
    target = rig.copy()
    target.data = rig.data.copy()
    target.animation_data_clear()
    target.name = 'PoseTarget'
    C.scene.collection.objects.link(target)
    for bone in target.pose.bones:
        bone.rotation_euler = (0, 0, 0)
    C.view_layer.update()
    active(target)
    saved('poses')
    return dict(action=action.name, channels=len(curves), source=anim.action.name, expected=expected)


def pose_read():
    opened('poses')
    if addon_utils.check('pose_library')[1]:
        addon_utils.disable('pose_library', default_set=True)
    assert not addon_utils.check('pose_library')[1]
    ref = load('pose_make')
    rig = D.objects['RIG_Sub']
    target = D.objects['PoseTarget']
    active(target)
    action = D.actions[ref['action']]
    assert action.asset_data and rig.animation_data.action.name == ref['source']
    before = {b.name: list(b.rotation_euler) for b in target.pose.bones}
    assert len(before) == 7 and all(abs(before[key][2]) < 1e-6 for key in ref['expected'])
    target.pose.apply_pose_from_action(action, evaluation_time=96)
    C.view_layer.update()
    expected = before | ref['expected']
    error = max((Vector(values) - Vector(target.pose.bones[k].rotation_euler)).length
                for k, values in expected.items())
    assert error < 1e-6, error
    assert rig.animation_data.action.name == ref['source']
    return dict(changed=len(ref['expected']), unchanged=len(before) - len(ref['expected']),
                maxEulerError=error, addonRequired=False)


def reset_exchange():
    op(bpy.ops.wm.read_factory_settings(use_empty=True))
    C.preferences.use_preferences_save = False
    assert not bpy.app.online_access and not C.preferences.filepaths.use_scripts_auto_execute
    assert not C.scene.objects and not D.libraries


def import_order(index):
    return ('glb', 'fbx') if index % 2 else ('fbx', 'glb')


def reuse():
    from statistics import median
    from time import perf_counter

    if sys.platform == 'win32':
        sys.path.insert(0, os.environ['TIDE_TESTS'])
        from axismeld_tool_endurance import resources

    rounds = int(os.environ['TIDE_ROUNDS'])
    samples = []
    start = perf_counter()
    with (out / 'samples.jsonl').open('x', encoding='utf8') as stream:
        for index in range(1, rounds + 1):
            now = perf_counter()
            folder = out / f'cycle-{index:04d}'
            folder.mkdir()
            reset_exchange()
            result = export(folder)
            (folder / 'export.json').write_text(json.dumps(result), 'utf8')
            if index == 1:
                reference = result
            assert result == reference and result['polygonSVG'] == 12 and result['corners'] == 72
            errors = {}
            for kind in import_order(index):
                reset_exchange()
                errors[kind] = exchange(kind, folder)['maxCornerError']
            assert reopen(folder)['maxCornerError'] == 0
            row = resources() if sys.platform == 'win32' else {}
            row.update(round=index, seconds=round(perf_counter() - now, 3), elapsed=round(perf_counter() - start, 3),
                       order=import_order(index), errors=errors)
            stream.write(json.dumps(row) + '\n')
            stream.flush()
            samples.append(row)
            print('TIDE_REUSE', index, row['elapsed'], flush=True)

    # Keep all peaks. For trends, compare the second and final fifths after warm-up.
    warmup = rounds // 5
    size = max(1, warmup)
    metrics = {}
    for field in ('seconds', 'privateMiB', 'rssMiB', 'handles'):
        if field not in samples[0]:
            continue
        values = [s[field] for s in samples]
        metrics[field] = dict(first=values[0], peak=max(values), last=values[-1],
                              earlyMedian=median(values[warmup:warmup + size]), lateMedian=median(values[-size:]))
    return dict(rounds=len(samples), seconds=samples[-1]['elapsed'], metrics=metrics,
                earlyRounds=[warmup + 1, warmup + size], lateRounds=[rounds - size + 1, rounds],
                maxCornerError=max(max(s['errors'].values()) for s in samples), texture=reference['texture'])


def reuse_back():
    rounds = int(os.environ['TIDE_ROUNDS'])
    ref = load('reuse')
    data = (out / 'samples.jsonl').read_bytes()
    samples = [json.loads(line) for line in data.splitlines()]
    assert len(samples) == ref['rounds'] == rounds and samples[-1]['elapsed'] == ref['seconds']
    assert max(max(row['errors'].values()) for row in samples) == ref['maxCornerError'] < .00002
    for index, row in enumerate(samples, 1):
        assert row['round'] == index and tuple(row['order']) == import_order(index)
        assert set(row['errors']) == {'glb', 'fbx'}
        folder = out / f'cycle-{index:04d}'
        for name in ('Part.fbx', 'Part.glb', 'Layout.svg', 'handoff.blend'):
            assert (folder / name).stat().st_size > 100
        assert load('export', folder)['texture'] == ref['texture']
    final = reopen(out / f'cycle-{rounds:04d}')
    assert final['maxCornerError'] == 0 and final['texture'] == ref['texture']
    return dict(rounds=rounds, samplesSha256=hashlib.sha256(data).hexdigest(), finalMesh=final)


report = {'reuse': reuse, 'reuse_back': reuse_back,
          'pose_make': pose_make, 'pose_back': pose_read,
          'gn_glb': gn_write, 'gn_glb_back': gn_read,
          'shot_glb': shot_write, 'shot_glb_back': shot_read, 'shot_fbx': shot_write, 'shot_fbx_back': shot_read,
          'rigify': rigify, 'rig_back': rig_back, 'bvh': bvh, 'bvh_back': bvh_back, 'export': export,
          'glb': exchange, 'fbx': exchange, 'svg': svg, 'open': reopen}[stage]()
report['plugins'] = plugins
# A script-only fix may ship with an unchanged executable and add-on version.
if 'io_scene_fbx' in plugins:
    report['fbxModulesSha256'] = {
        name: hashlib.sha256(Path(sys.modules[name].__file__).read_bytes()).hexdigest()
        for name in ('io_scene_fbx.export_fbx_bin', 'io_scene_fbx.import_fbx') if name in sys.modules
    }
(out / (stage + '.json')).write_text(json.dumps(report, indent=2, ensure_ascii=False), 'utf8')
print('TIDE_STAGE_OK', stage, report, flush=True)
