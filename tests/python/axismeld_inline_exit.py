# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the lifetime of temporary shader and instance RNA through process exit."""
import json
import os
from pathlib import Path
import sys

CASES = ('control', 'early', 'persist', 'weakref', 'glb', 'repeat', 'reopen',
         'instances', 'break', 'source', 'late')


def instances(case):
    import bpy
    import gc
    from mathutils import Vector
    bpy.ops.mesh.primitive_cube_add()
    source = bpy.context.object
    group = bpy.data.collections.new('Rig')
    group.objects.link(source)
    for i in range(5):
        ob = bpy.data.objects.new(f'Copy {i}', None)
        ob.instance_type = 'COLLECTION'
        ob.instance_collection = group
        ob.location.x = i + 3
        bpy.context.scene.collection.objects.link(ob)
    graph = bpy.context.evaluated_depsgraph_get()
    original = source.evaluated_get(graph) if case == 'source' else None
    retained = []
    positions = []
    for entry in graph.object_instances:
        if not entry.is_instance:
            continue
        temporary = entry.object
        assert temporary.name == source.name and temporary == entry.object
        assert temporary.matrix_world.translation == entry.matrix_world.translation
        positions.append(int(temporary.matrix_world.translation.x))
        retained.append((temporary, temporary.modifiers))
        if case == 'break':
            break
    if case == 'break':
        assert len(positions) == 1
        gc.collect()
        assert entry.object.name == source.name
        del entry
        gc.collect()
    else:
        assert sorted(positions) == list(range(3, 8))
    exhausted = iter(bpy.context.scene.objects)
    assert len(list(exhausted)) == 6
    assert next(exhausted, None) is None
    graph_iter = iter(graph.object_instances)
    assert sum(row.is_instance for row in graph_iter) == 5
    assert next(graph_iter, None) is None
    assert next(graph_iter, None) is None
    for obj, modifiers in retained:
        for value, read in ((obj, lambda x: x.name), (modifiers, len)):
            try:
                read(value)
            except ReferenceError:
                continue
            raise AssertionError('Retained temporary RNA after the iterator finished')
    assert source.name == 'Cube'
    if original:
        assert original.name == source.name
        assert original.matrix_world.translation == Vector((0, 0, 0))


def exercise():
    import bpy
    import weakref
    case = os.environ['TIDE_CASE']
    out = Path(os.environ['TIDE_DIR'])
    assert bpy.app.background and not bpy.app.online_access
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(
        Path(os.environ['AXISMELD_TEST_ROOT']))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if case in ('instances', 'break', 'source'):
        return instances(case)
    if case == 'reopen':
        assert bpy.ops.import_scene.gltf(filepath=str(out / 'glb.glb')) == {'FINISHED'}
        ob, = bpy.context.scene.objects
        assert ob.type == 'MESH' and ob.active_material.name == 'Enamel'
        assert len(ob.data.loop_triangles) == 12
        return
    bpy.ops.mesh.primitive_cube_add()
    mat = bpy.data.materials.new('Enamel')
    if not mat.node_tree:
        mat.use_nodes = True
    bpy.context.object.data.materials.append(mat)
    if case in ('glb', 'repeat'):
        for i in range(1 if case == 'glb' else 5):
            path = out / ('glb.glb' if case == 'glb' else f'pass-{i}.glb')
            assert bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB') == {'FINISHED'}
            with path.open('rb') as stream:
                assert stream.read(4) == b'glTF'
        return
    owner = bpy.types.InlineShaderNodes.from_material(mat)
    if case == 'control':
        return
    tree = owner.node_tree
    nodes = tree.nodes
    assert len(nodes)
    if case == 'late':
        refs = weakref.getweakrefs(tree)
        assert refs
        del nodes, owner
        replacement = bpy.types.InlineShaderNodes.from_material(mat)
        current = replacement.node_tree
        del tree
        assert all(ref() is None for ref in refs)
        assert len(current.nodes)
        return
    if case == 'early':
        del owner
        try:
            print(tree.name)
        except ReferenceError:
            return
        raise AssertionError('Expired RNA is still accessible')
    # Keep the owner alive through interpreter teardown, as a cache in an add-on can do.
    sys._tide_owner = owner
    if case == 'weakref':
        sys._tide_refs = weakref.getweakrefs(tree)
        assert sys._tide_refs


def launch():
    import argparse
    import hashlib
    import subprocess
    import tempfile
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    results = {}
    for case in CASES:
        log = out / (case + '.log')
        with tempfile.TemporaryDirectory(dir=out) as profile, log.open('xb') as stream:
            env = isolated_environment(profile)
            env.update(TIDE_DIR=str(out), TIDE_CASE=case)
            proc = subprocess.run([str(binary), '--background', '--factory-startup', '--offline-mode',
                                   '--disable-autoexec', '--python-exit-code', '1',
                                   '--python', str(Path(__file__).resolve())],
                                  env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
        text = log.read_text(encoding='utf8', errors='replace')
        completed = 'TIDE_COMPLETE ' + case in text
        passed = (not proc.returncode and completed and 'Blender quit' in text and
                  all(m not in text for m in ('EXCEPTION_ACCESS_VIOLATION', 'Traceback', 'Not freed memory blocks')))
        if case in ('instances', 'break', 'source'):
            passed = passed and 'remaining ID(s)' not in text and 'unreleased ID' not in text
        results[case] = dict(returncode=proc.returncode, completed=completed, passed=passed)
        print(case, results[case], flush=True)
    with binary.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    report = dict(binarySha256=digest, cases=results, passed=all(r['passed'] for r in results.values()))
    (out / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    if not report['passed']:
        raise SystemExit(1)
    print('AXISMELD_INLINE_EXIT_PASS')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    if 'bpy' in sys.modules:
        exercise()
        print('TIDE_COMPLETE', os.environ['TIDE_CASE'], flush=True)
    else:
        launch()
