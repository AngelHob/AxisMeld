# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise direct export, import and source-bound edits through the registered operators.

Run once per format in an isolated AxisMeld process with --background --factory-startup
--offline-mode --disable-autoexec --python-exit-code 1 --python <this file>
-- <new output directory> <.max|.ma|.mb>. Requires the respective local Autodesk host.
"""

import hashlib
import json
from math import dist
from pathlib import Path
import sys

import bpy

from axismeld.exchange.direct import TAG


# Names that collide under naive punctuation replacement, plus Unicode.
ROOT = "Rail A"
CAMERA = "Rail-A"
PANEL = "Panel_面板"
LAMP = "RimLight"
KEYS = ((1, (1.0, 0.5, -0.25)), (7, (-1.25, 2.0, 0.75)), (13, (2.0, 3.25, 1.5)))
CAMERA_OFFSET = (0.5, -4.0, 2.5)
POSITION = (2.25, -1.5, 4.0)
VERTICES = ((-0.2, -0.1, 0.0), (1.4, 0.0, 0.0), (1.0, 0.8, 0.0), (0.0, 1.1, 0.0))
FACES = ((0, 1, 2), (0, 2, 3))
UVS = ((0.1, 0.2), (0.4, 0.2), (0.4, 0.6), (0.5, 0.2), (0.9, 0.6), (0.5, 0.6))
MATERIALS = (("PaintBlue", (0.2, 0.4, 0.8)), ("PaintRed", (0.8, 0.2, 0.4)))
LIGHT_DX, VERTEX_DY, UV_DX = 0.375, 0.125, 0.0625


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def add_object(name, data):
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def make_scene():
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 24, 1.0
    scene.frame_start, scene.frame_end = KEYS[0][0], KEYS[-1][0]
    root = add_object(ROOT, None)
    camera = add_object(CAMERA, bpy.data.cameras.new("Lens"))
    camera.parent = root
    camera.data.lens = 48.0
    camera.location = CAMERA_OFFSET
    for frame, location in KEYS:
        root.location = location
        root.keyframe_insert("location", frame=frame)
    light = add_object(LAMP, bpy.data.lights.new("Rim", "POINT"))
    light.location = POSITION
    light.data.energy = 3.5
    mesh = bpy.data.meshes.new("Panel")
    mesh.from_pydata(VERTICES, [], FACES)
    mesh.update()
    layer = mesh.uv_layers.new()
    for i, uv in enumerate(UVS):
        layer.uv[i].vector = uv
    for i, (name, rgb) in enumerate(MATERIALS):
        material = bpy.data.materials.new(name)
        material.diffuse_color = (*rgb, 1.0)
        shader = next(node for node in material.node_tree.nodes if node.type == 'BSDF_PRINCIPLED')
        shader.inputs["Base Color"].default_value = (*rgb, 1.0)
        mesh.materials.append(material)
        mesh.polygons[i].material_index = i
    add_object(PANEL, mesh).location = (-0.5, 1.0, 2.25)
    # Compare every in-between frame to Blender's original curve, independent of
    # the interpolation implementation used by the native host.
    reference = {}
    for frame in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(frame)
        reference[frame] = tuple(root.matrix_world.translation)
    scene.frame_set(5, subframe=0.375)
    return reference


def near(actual, expected, tolerance=2e-4):
    assert dist(actual, expected) < tolerance, (tuple(actual), tuple(expected), tolerance)


def check_scene(reference, *, moved=False, edited=False):
    scene = bpy.context.scene
    objects = scene.objects
    print("DIRECT_OBJECTS", [(o.name, o.type, getattr(o.parent, "name", None)) for o in objects], flush=True)
    assert set(objects.keys()) == {ROOT, CAMERA, PANEL, LAMP}
    assert (scene.frame_start, scene.frame_end) == (KEYS[0][0], KEYS[-1][0])
    assert abs(scene.render.fps / scene.render.fps_base - 24.0) < 1e-4
    root, camera, panel, lamp = (objects[key] for key in (ROOT, CAMERA, PANEL, LAMP))
    assert root.type == 'EMPTY' and root.animation_data and root.animation_data.action
    assert camera.type == 'CAMERA' and camera.parent == root and abs(camera.data.lens - 48.0) < 1e-3
    saved = scene.frame_current, scene.frame_subframe
    try:
        for frame, point in reference.items():
            scene.frame_set(frame)
            near(root.matrix_world.translation, point)
            near(camera.matrix_world.translation, [a + b for a, b in zip(point, CAMERA_OFFSET)])
    finally:
        scene.frame_set(saved[0], subframe=saved[1])
    assert lamp.type == 'LIGHT' and lamp.data.type == 'POINT' and abs(lamp.data.energy - 3.5) < 1e-4
    near(lamp.matrix_world.translation, (POSITION[0] + LIGHT_DX * moved, *POSITION[1:]))
    near(panel.matrix_world.translation, (-0.5, 1.0, 2.25))
    mesh = panel.data
    assert len(mesh.vertices) == len(VERTICES)
    assert [tuple(p.vertices) for p in mesh.polygons] == list(FACES)
    assert len(mesh.materials) == 2 and len(mesh.uv_layers) == 1
    for f, (name, rgb) in zip(mesh.polygons, MATERIALS):
        mat = mesh.materials[f.material_index]
        assert mat.name == name, (mat.name, name)
        near(mat.diffuse_color[:3], rgb, 0.01)
    for i, (x, y, z) in enumerate(VERTICES):
        near(mesh.vertices[i].co, (x, y + VERTEX_DY * (edited and i == 1), z))
    # Corners 0 and 3 share vertex 0 across a seam. Changing one must not move the other.
    for i, (u, v) in enumerate(UVS):
        near(mesh.uv_layers.active.uv[i].vector, (u + UV_DX * (edited and i == 3), v), 2e-5)
        near(mesh.corner_normals[i].vector, (0, 0, 1), 1e-3)


def state():
    scene = bpy.context.scene
    return (
        bpy.data.filepath, scene.frame_current, scene.frame_subframe, scene.frame_start, scene.frame_end,
        scene.render.fps, scene.render.fps_base, bpy.context.active_object,
        [(obj, obj.name, obj.parent, obj.select_get()) for obj in scene.objects],
        tuple(bpy.data.meshes), tuple(bpy.data.materials), tuple(bpy.data.actions),
    )


def exchange(path, mode, *, trusted=True, selected=False, reject=False):
    importing = mode == 'READ'
    maya = path.suffix != '.max'
    if importing:
        op = bpy.ops.import_scene.axismeld_import_maya if maya else bpy.ops.import_scene.axismeld_import_max
        options = dict(transfer='NATIVE', trusted=trusted)
    else:
        op = bpy.ops.export_scene.axismeld_export_maya if maya else bpy.ops.export_scene.axismeld_export_max
        options = dict(transfer=mode, use_selection=selected)
        if mode == 'PATCH':
            options['trusted'] = trusted
        if maya:
            options['format'] = path.suffix[1:].upper()
    before = state()
    previous = digest(path) if path.exists() else None
    print("DIRECT_EXCHANGE", op.idname(), path.name, options, "reject", reject, flush=True)
    result = op('EXEC_DEFAULT', filepath=str(path), **options)
    expected = {'CANCELLED'} if reject else {'FINISHED'}
    assert result == expected, (path, result, expected)
    if reject or not importing:
        assert state() == before, (path, before, state())
    if reject or importing:
        assert (digest(path) if path.exists() else None) == previous, path
    else:
        assert path.stat().st_size > 0


def main():
    if not __debug__ or not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Use an isolated background process with assertions enabled")
    directory, extension = sys.argv[sys.argv.index("--") + 1:]
    if extension not in {".max", ".ma", ".mb"}:
        raise ValueError("Choose .max, .ma or .mb")
    out = Path(directory).resolve()
    out.mkdir(parents=True, exist_ok=False)

    def target(stem):
        return out / (stem + extension)

    original, untouched = target("original"), target("unchanged")
    light_only, combined = target("light"), target("combined")
    blend = out / "bound.blend"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    reference = make_scene()
    exchange(target("no_source"), 'PATCH', reject=True)
    exchange(original, 'NATIVE')
    source_hash = digest(original)
    exchange(original, 'NATIVE', reject=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    exchange(original, 'READ', trusted=False, reject=True)
    exchange(original, 'READ')
    check_scene(reference)
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend)) == {'FINISHED'}
    assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
    check_scene(reference)
    exchange(untouched, 'PATCH')
    assert digest(untouched) == source_hash
    exchange(target("untrusted"), 'PATCH', trusted=False, reject=True)
    exchange(original, 'PATCH', reject=True)

    scene = bpy.context.scene
    lamp = scene.objects[LAMP]
    panel = scene.objects[PANEL]
    for label, time in (('subframe', 6.5), ('extended', 14.0)):
        assert lamp.keyframe_insert("location", index=0, frame=time)
        exchange(target(label), 'PATCH', reject=True)
        lamp.animation_data_clear()
    for obj in scene.objects:
        obj.select_set(obj == lamp)
    bpy.context.view_layer.objects.active = lamp
    # A copy outside the selection still duplicates a bound ID and must block publication.
    duplicate = lamp.copy()
    scene.collection.objects.link(duplicate)
    duplicate.select_set(False)
    exchange(target("duplicate"), 'PATCH', selected=True, reject=True)
    duplicate[TAG] = json.dumps(dict(json.loads(duplicate[TAG]), batch="other-import"))
    exchange(target("mixed"), 'PATCH', reject=True)
    bpy.data.objects.remove(duplicate, do_unlink=True)
    # Simulate a stale binding without modifying any of the original scene bytes.
    tags = {obj: obj[TAG] for obj in scene.objects}
    try:
        for obj, tag in tags.items():
            obj[TAG] = json.dumps(dict(json.loads(tag), sha="0" * 64))
        exchange(target("stale"), 'PATCH', reject=True)
    finally:
        for obj, tag in tags.items():
            obj[TAG] = tag
    panel.parent = lamp
    exchange(target("reparented"), 'PATCH', reject=True)
    panel.parent = None
    lamp.location.x += LIGHT_DX
    mesh = panel.data
    mesh.vertices[1].co.y += VERTEX_DY
    mesh.uv_layers.active.uv[3].vector.x += UV_DX
    mesh.update()
    scene.frame_set(6, subframe=0.25)
    check_scene(reference, moved=True, edited=True)
    # A concurrent vertex move must not mask a custom-normal edit.
    clean_mesh = panel.data
    normal_test = clean_mesh.copy()
    panel.data = normal_test
    normal_test.normals_split_custom_set([(1.0, 0.0, 0.0)] * len(normal_test.loops))
    normal_test.update()
    exchange(target("normals"), 'PATCH', reject=True)
    panel.data = clean_mesh
    bpy.data.meshes.remove(normal_test)
    # Selection must limit the edits without discarding the unselected original nodes.
    exchange(light_only, 'PATCH', selected=True)
    exchange(combined, 'PATCH')
    assert len({source_hash, digest(light_only), digest(combined)}) == 3
    for path, edited in ((light_only, False), (combined, True)):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        exchange(path, 'READ')
        check_scene(reference, moved=True, edited=edited)
        assert digest(original) == source_hash
    report = {
        "format": extension,
        "sha256": {path.name: digest(path) for path in (original, untouched, light_only, combined, blend)},
        "checked_frames": list(reference),
        "light_dx": LIGHT_DX, "vertex_dy": VERTEX_DY, "uv_dx": UV_DX,
    }
    (out / "pass.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("AXISMELD_DIRECT_SCENE_PASS", report, flush=True)


if __name__ == "__main__":
    main()
