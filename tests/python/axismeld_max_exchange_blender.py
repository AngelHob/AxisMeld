# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Round-trip real .max files through locally licensed 3ds Max.

Use an isolated AxisMeld process with --background --factory-startup --offline-mode
--disable-autoexec --python-exit-code 1 --python <this file> -- <new output directory>.
"""

import hashlib
import json
from math import dist
from pathlib import Path
import sys

import bpy


KEYS = ((1, (1.0, 0.4, 0.15)), (13, (2.25, -0.75, 0.6)), (25, (0.125, 0.52, 2.5)))
POSITION_EPS = 2e-4
UV_EPS = 2e-5


def make_scene():
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 24, 1.0
    scene.frame_start, scene.frame_end = 1, 25
    parent = bpy.data.objects.new("Tide 07 ; 组-A (N)", None)
    scene.collection.objects.link(parent)
    parent.location = (-2.3, 3.2, 1.125)
    parent.rotation_euler.z = 0.31

    # A skew prism with a separate UV island on every face.
    base = [(-0.21, -0.55, -0.32), (1.77, -0.18, -0.32), (0.3, 0.91, -0.32)]
    vertices = base + [(x + 0.15, y + 0.21, z + 1.64) for x, y, z in base]
    faces = [(0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)]
    mesh = bpy.data.meshes.new("Skew prism")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    layer = mesh.uv_layers.new()
    island = ((0.0, 0.0), (0.24, 0.0), (0.19, 0.32), (0.01, 0.31))
    for face in mesh.polygons:
        for index, (u, v) in zip(face.loop_indices, island):
            layer.uv[index].vector = (0.04 + 0.3 * (face.index % 3) + u, 0.08 + 0.42 * (face.index // 3) + v)
    mesh.materials.append(bpy.data.materials.new("TideBlue"))
    child = bpy.data.objects.new("Hull ; 螺旋件 #04", mesh)
    scene.collection.objects.link(child)
    child.parent = parent
    for frame, location in KEYS:
        child.location = location
        child.keyframe_insert("location", frame=frame)

    bpy.ops.mesh.primitive_cube_add(size=0.8, location=(4.2, -0.3, 2.7))
    bpy.context.active_object.name = "Static only"
    scene.frame_set(7, subframe=0.25)


def state():
    scene = bpy.context.scene
    return (
        bpy.data.filepath, scene.frame_current, scene.frame_subframe, scene.frame_start, scene.frame_end,
        scene.render.fps, scene.render.fps_base, bpy.context.active_object,
        [(o, o.name, o.parent, o.select_get()) for o in scene.objects],
        tuple(bpy.data.meshes), tuple(bpy.data.materials), tuple(bpy.data.actions),
    )


def call(op, path, *, reject=False, **options):
    before = state()
    print("MAX_EXCHANGE", op.idname(), path.name, options, flush=True)
    # Keep legacy FBX regression coverage independent of the new default.
    result = op('EXEC_DEFAULT', filepath=str(path), transfer='FBX', **options)
    expected = {'CANCELLED'} if reject else {'FINISHED'}
    assert result == expected, (path, result, expected)
    if reject or op.idname() == 'EXPORT_SCENE_OT_axismeld_export_max':
        assert state() == before, (path, before, state())


def sample_mesh(obj):
    mesh = obj.data
    uv = mesh.uv_layers.active
    world = [tuple(obj.matrix_world @ v.co) for v in mesh.vertices]
    return {
        "name": obj.name,
        "material": obj.active_material.name if obj.active_material else None,
        "origin": tuple(obj.matrix_world.translation),
        "triangles": sum(len(face.vertices) - 2 for face in mesh.polygons),
        "vertices": sorted(set(world)),
        "corners": sorted({world[loop.vertex_index] + tuple(uv.uv[loop.index].vector)
                           for loop in mesh.loops}) if uv else [],
    }


def sample_scene():
    scene = bpy.context.scene
    print("MAX_SCENE", [(o.name, o.type, getattr(o.parent, "name", None)) for o in scene.objects], flush=True)
    assert len(scene.objects) == 3
    # Name escaping varies across FBX versions. Identify by hierarchy and record actual names.
    child, = [o for o in scene.objects if o.parent]
    static, = [o for o in scene.objects if o.type == 'MESH' and not o.parent]
    assert child.type == 'MESH' and child.parent.type == 'EMPTY'
    saved = scene.frame_current, scene.frame_subframe
    result = {"fps": scene.render.fps / scene.render.fps_base, "parent": child.parent.name, "frames": {}}
    try:
        for frame, _ in KEYS:
            scene.frame_set(frame)
            result["frames"][frame] = {
                "parent_origin": tuple(child.parent.matrix_world.translation),
                "child": sample_mesh(child),
                "static": sample_mesh(static),
            }
    finally:
        scene.frame_set(saved[0], subframe=saved[1])
    return result


def check_mesh(expected, actual):
    assert expected["triangles"] == actual["triangles"], actual
    assert dist(expected["origin"], actual["origin"]) <= POSITION_EPS, (expected["origin"], actual["origin"])
    # Compare both ways. Triangulating quads or splitting seams may reorder and duplicate corners.
    # Match UVs together with their world positions so a swapped island cannot pass.
    for key in ("vertices", "corners"):
        assert expected[key] and actual[key], (actual["name"], key)
        for source, target in ((expected, actual), (actual, expected)):
            for point in source[key]:
                assert any(dist(point[:3], other[:3]) <= POSITION_EPS and dist(point[3:], other[3:]) <= UV_EPS
                           for other in target[key]), (actual["name"], key, point, target[key])


def check_scene(folder, label, expected):
    actual = sample_scene()
    write_report(folder, label, actual)
    assert abs(actual["fps"] - expected["fps"]) < 1e-5, actual["fps"]
    for frame, reference in expected["frames"].items():
        current = actual["frames"][frame]
        assert dist(reference["parent_origin"], current["parent_origin"]) <= POSITION_EPS, frame
        assert current["child"]["material"], frame
        for role in ("child", "static"):
            print("CHECK", label, frame, role, current[role]["origin"], flush=True)
            check_mesh(reference[role], current[role])


def write_report(folder, label, data):
    (folder / (label + ".json")).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if not bpy.app.background or bpy.data.filepath or not __debug__:
        raise RuntimeError("Requires a fresh background process with assertions enabled")
    output, = sys.argv[sys.argv.index("--") + 1:]
    folder = Path(output).resolve()
    folder.mkdir(parents=True, exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    export = bpy.ops.export_scene.axismeld_export_max
    load = bpy.ops.import_scene.axismeld_import_max
    assert export.poll() and load.poll(), "Check AXISMELD_3DSMAX and Object Mode"
    make_scene()
    expected = sample_scene()
    write_report(folder, "source", expected)
    source = folder / "master.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(source))
    hashes = {source.name: digest(source)}
    full = folder / "导出 ; 动画 (全部).max"
    selected = folder / "选中 静态.max"
    wrong = folder / "wrong.ma"
    empty = folder / "empty.max"
    static, = bpy.context.selected_objects
    static.select_set(False)
    call(export, empty, reject=True, use_selection=True)
    static.select_set(True)
    call(export, wrong, reject=True, use_selection=False)
    assert not empty.exists() and not wrong.exists()

    for path in (full, selected):
        call(export, path, use_selection=(path == selected))
        with path.open("rb") as stream:
            assert stream.read(8) == bytes.fromhex("D0CF11E0A1B11AE1"), path
        hashes[path.name] = digest(path)
    call(export, full, reject=True, use_selection=False)
    call(load, full, reject=True)
    wrong.write_bytes(full.read_bytes())
    call(load, wrong, reject=True, trusted=True)
    assert digest(wrong) == hashes[full.name]
    check_scene(folder, "after_export", expected)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    call(load, full, trusted=True)
    check_scene(folder, "imported", expected)
    receiver = folder / "roundtrip.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(receiver))
    bpy.ops.wm.open_mainfile(filepath=str(receiver), load_ui=False, use_scripts=False)
    check_scene(folder, "reopened", expected)

    # Merge a static subset into an existing project. The animated pair must not be exported
    # with it or cause an animation bake on the selected cube.
    existing = set(bpy.context.scene.objects)
    before = state()
    call(load, selected, trusted=True)
    assert state()[:7] == before[:7]
    merged = set(bpy.context.scene.objects)
    assert existing < merged
    added, = merged - existing
    assert added.type == 'MESH' and not added.parent and not added.animation_data, added.name
    sample = sample_mesh(added)
    write_report(folder, "selected", sample)
    check_mesh(expected["frames"][1]["static"], sample)
    for name, sha in hashes.items():
        assert digest(folder / name) == sha, name
    assert not list(folder.glob("axm-*"))
    write_report(folder, "pass", {"passed": True, "fps": 24, "frames": list(expected["frames"]), "sha256": hashes})
    print("AXISMELD_MAX_EXCHANGE_PASS", str(folder), flush=True)


if __name__ == "__main__":
    main()
