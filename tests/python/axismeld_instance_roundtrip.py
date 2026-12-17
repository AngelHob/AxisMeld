# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise one native format at a time, with a fresh private AxisMeld process per stage.

Run with --blender EXE --output NEW_DIRECTORY --format ma|mb|max.
After a failure --stage load|patch|verify resumes there using recorded inputs.
Each stage has its own private log. A successful host transfer is never replayed
to generate a missing diagnostic and existing scene files are never overwritten.
"""
import argparse
from hashlib import sha256
import json
from math import dist
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


SCRIPT = Path(__file__).resolve()
STAGES = ('create', 'load', 'patch', 'verify')
A, B, COPY, REVIEW = 'PanelA', 'PanelB', 'PanelCopy', 'PanelReview'
GROUP = 'PanelSubset'
# Integer and dyadic translations avoid cancellation in native object-offset matrices.
PLACEMENT = {
    A: ('MountA', (2, 0, 1), (.5, -.25, .75)),
    B: ('MountB', (-3, 2, 0), (1, .5, -.25)),
    COPY: ('MountCopy', (0, -3, 2), (-.5, 1, .25)),
}
VERTS = [(0, 0, 0), (2, 0, 0), (1.5, 1, 0), (0, 1, 0)]
FACES = [(0, 1, 2), (0, 2, 3)]
UVS = [(0, 0), (.5, 0), (.5, .5), (.625, .5), (1, 1), (.625, 1)]
NORMALS = [(0, .28, .96)] * 3 + [(.28, 0, .96)] * 3
COLOR = (.2, .4, .8, 1.0)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')


def build(bpy, ctx, quick):
    mesh = bpy.data.meshes.new('PanelMesh')
    mesh.from_pydata(VERTS, [], FACES, shade_flat=False)
    mesh.update()
    layer = mesh.uv_layers.new(name='UVMap1')
    for value, uv in zip(layer.uv, UVS):
        value.vector = uv
    mesh.normals_split_custom_set(NORMALS)
    material = bpy.data.materials.new('PanelBlue')
    material.diffuse_color = COLOR
    shader = next(n for n in material.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    shader.inputs['Base Color'].default_value = COLOR
    mesh.materials.append(material)
    mesh.update()
    for name, (mount, parent_position, position) in PLACEMENT.items():
        parent = bpy.data.objects.new(mount, None)
        ctx.scene.collection.objects.link(parent)
        parent.location = parent_position
        item = bpy.data.objects.new(name, mesh.copy() if name == COPY else mesh)
        ctx.scene.collection.objects.link(item)
        item.parent = parent
        item.location = position
    ctx.view_layer.update()
    quick.edit(bpy.data, ctx.scene, 'CREATE', name=GROUP, members=[ctx.scene.objects[n] for n in (A, COPY)])


def geometry(mesh):
    points = [list(v.co) for v in mesh.vertices]
    assert len(points) == len(VERTS) and len(mesh.polygons) == 2 and len(mesh.loops) == 6
    indices = []
    for p in points:
        i, = [i for i, co in enumerate(VERTS) if dist(p, co) < 1e-5]
        indices.append(i)
    assert sorted(indices) == list(range(len(VERTS)))
    material, = mesh.materials
    assert material.name == 'PanelBlue' and dist(material.diffuse_color, COLOR) < .005, material.name
    layer, = mesh.uv_layers
    assert layer.name == 'UVMap1'
    # Associate each UV and normal with both the directed polygon and the vertex.
    # The shared diagonal deliberately has a discontinuity in both attributes.
    seen, corners = set(), []
    for poly in mesh.polygons:
        assert poly.material_index == 0
        ring = tuple(indices[i] for i in poly.vertices)
        f, = [i for i, face in enumerate(FACES) if any(face[j:] + face[:j] == ring for j in range(3))]
        assert f not in seen
        seen.add(f)
        for loop, v in zip(poly.loop_indices, ring):
            uv = list(layer.uv[loop].vector)
            normal = list(mesh.corner_normals[loop].vector)
            k = 3 * f + FACES[f].index(v)
            assert dist(uv, UVS[k]) < 1e-5 and dist(normal, NORMALS[k]) < .001, (f, v, uv, normal)
            corners.append([f, v, uv, normal])
    return dict(points=points, corners=sorted(corners), material=material.name, color=list(material.diffuse_color))


def inspect(ctx, quick, direct, source=None, renamed=False):
    objects = ctx.scene.objects
    first = REVIEW if renamed else A
    assert len(objects) == 6 and objects[first].data == objects[B].data != objects[COPY].data
    token, label, _ = next(iter(quick.rows(ctx.scene)))
    assert len(quick.rows(ctx.scene)) == 1 and label == GROUP
    members = sorted(o.name for o in quick.members(ctx.scene, token))
    assert members == sorted([first, COPY]), members
    ctx.view_layer.update()
    panels = {}
    for key, (mount, origin, local) in PLACEMENT.items():
        obj = objects[first if key == A else key]
        parent = objects[mount]
        assert parent.type == 'EMPTY' and parent.parent is None and obj.parent == parent and obj.type == 'MESH'
        for matrix, xyz in ((parent.matrix_world, origin), (obj.matrix_local, local),
                            (obj.matrix_world, [a + b for a, b in zip(origin, local)])):
            assert dist(matrix.translation, xyz) < 1e-5
            assert all(abs(matrix[i][j] - int(i == j)) < 1e-5 for i in range(3) for j in range(3))
        panels[obj.name] = dict(parent=mount, world=list(obj.matrix_world.translation),
                                local=list(obj.matrix_local.translation), mesh=geometry(obj.data))
    state = dict(token=token, members=members, panels=panels, shared=sorted([first, B]))
    if source:
        tags = {obj.name: json.loads(obj[direct.TAG]) for obj in objects}
        assert len({t['batch'] for t in tags.values()}) == 1 and len({t['id'] for t in tags.values()}) == 6
        expected = digest(source)
        assert all(Path(t['source']) == source and t['sha'] == expected for t in tags.values())
        links = [[tags[first]['id'], tags[B]['id']]]
        expected_members = direct.mesh_members([t['id'] for t in tags.values()], links)
        assert all(t['members'] == expected_members and 'instanceManifest' not in t for t in tags.values())
        state['tags'] = tags
    return state


def check_wire(data, mode, first):
    if mode == 'PATCH':
        assert 'meshInstances' not in data
        row, = data['nodes']
        assert row['name'] == REVIEW and row['changes'] == ['name']
        assert not data.get('quickSets')
        return
    nodes = {node['name']: node for node in data['nodes']}
    assert len(nodes) == len(data['nodes']) == 6
    pair, = data['meshInstances']
    assert len(pair) == 2 and set(pair) == {nodes[first]['id'], nodes[B]['id']}
    assert nodes[first]['mesh'] == nodes[B]['mesh']
    group, = data['quickSets']
    assert group['name'] == GROUP and group['members'] == [
        dict(id=k, domain='OBJECT', items=[]) for k in sorted([nodes[first]['id'], nodes[COPY]['id']])]


def split_guard(bpy, ctx, native, direct, path):
    other = ctx.scene.objects[B]
    original = other.data
    clone = original.copy()
    other.data = clone
    ctx.view_layer.update()
    try:
        with patch.object(direct, '_job', side_effect=AssertionError('worker requested')) as job, \
                patch.object(direct, 'publish', side_effect=AssertionError('copy requested')) as publish:
            try:
                native.save(ctx, path, selected=True, patch=True)
            except ValueError as exc:
                reason = str(exc)
                assert 'Mesh instance links changed' in reason or '网格实例关系已改变' in reason, reason
            else:
                raise AssertionError('Split link accepted')
            job.assert_not_called()
            publish.assert_not_called()
            assert not path.exists()
            return reason
    finally:
        other.data = original
        bpy.data.meshes.remove(clone)
        ctx.view_layer.update()


def blender(stage, ext):
    import bpy
    from axismeld import quick_sets as quick
    from axismeld.exchange import direct, native_scene as native

    work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    root, ctx = work.parent, bpy.context
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(work)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(work)
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    ctx.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    source, blend, changed = root / ('source.' + ext), root / 'imported.blend', root / ('changed.' + ext)
    state, original_job = {}, direct._job
    mode = {'create': 'CREATE', 'load': 'READ', 'patch': 'PATCH', 'verify': 'READ'}[stage]

    def observed(action, src, dst, folder, payload):
        assert action == mode and not (work / 'wire.json').exists()
        if mode != 'READ':
            write(work / 'wire.json', read(payload))
        report = original_job(action, src, dst, folder, payload)
        if mode == 'READ':
            write(work / 'wire.json', read(payload))
        return report

    with patch.object(direct, '_job', observed):
        if stage == 'create':
            build(bpy, ctx, quick)
            state['input'] = inspect(ctx, quick, direct)
            info = native.save(ctx, source, selected=False, patch=False)
            assert inspect(ctx, quick, direct) == state['input']
        elif stage in ('load', 'verify'):
            target = source if stage == 'load' else changed
            info = native.load(ctx, target)
            write(work / 'report.json', info)
            state['imported'] = inspect(ctx, quick, direct, target, renamed=stage == 'verify')
            if stage == 'verify':
                baseline = read(root / 'binding.json')['tags']
                for label, tag in state['imported']['tags'].items():
                    # Maya appends a DAG path to a stable transform UUID. Max uses the handle.
                    old = baseline[A if label == REVIEW else label]['id']
                    assert tag['id'].partition(':')[0] == old.partition(':')[0], (label, tag['id'], old)
        else:
            assert stage == 'patch'
            assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
            state['reopened'] = inspect(ctx, quick, direct, source)
            assert state['reopened'] == read(root / 'binding.json')
            obj = ctx.scene.objects[A]
            for item in ctx.scene.objects:
                item.select_set(item == obj)
            ctx.view_layer.objects.active = obj
            assert list(ctx.selected_objects) == [obj]
            if ext == 'ma':
                state['splitRejected'] = split_guard(bpy, ctx, native, direct, root / 'forbidden.ma')
                assert inspect(ctx, quick, direct, source) == state['reopened']
            obj.name = REVIEW
            state['renamed'] = inspect(ctx, quick, direct, source, renamed=True)
            info = native.save(ctx, changed, selected=True, patch=True)
            assert info['patched'] == 1 and not info.get('copied') and digest(changed) != digest(source)
            assert inspect(ctx, quick, direct, source, renamed=True) == state['renamed']
    assert info['quick_sets'] == int(stage != 'patch') and not info['isolate_sets'], info
    assert not any('Instances expanded' in w or 'Quick set skipped' in w for w in info.get('warnings', [])), info
    check_wire(read(work / 'wire.json'), mode, REVIEW if stage == 'verify' else A)
    if stage == 'load':
        assert not blend.exists()
        assert bpy.ops.wm.save_as_mainfile(filepath=str(blend)) == {'FINISHED'}
        write(root / 'binding.json', state['imported'])
    write(work / 'checks.json', dict(info=info, state=state))
    print('INSTANCE_STAGE_OK', stage, flush=True)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--format', choices=('ma', 'mb', 'max'), required=True)
    parser.add_argument('--stage', choices=STAGES, default='create', help='Start here and run all following stages')
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent, help='Directory with axismeld_test_environment')
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment

    root, exe, ext = args.output.resolve(), args.blender.resolve(strict=True), args.format
    assert not root.is_relative_to(exe.parent) and not root.is_relative_to(SCRIPT.parent)
    result = root / 'result.json'
    if args.stage == 'create':
        root.mkdir(parents=True)
        report = dict(format=ext, passed=False, stages={}, files={})
    else:
        report = read(result)
        assert report['format'] == ext and not report['passed']
        assert list(report['stages']) == list(STAGES[:STAGES.index(args.stage)])
    files = report['files']
    outputs = dict(create=['source.' + ext], load=['imported.blend', 'binding.json'],
                   patch=['changed.' + ext], verify=[])
    for stage in STAGES[STAGES.index(args.stage):]:
        assert all(digest(root / name) == sha for name, sha in files.items())
        assert all(not os.path.lexists(root / name) for name in outputs[stage])
        work = root / stage
        for i in range(1, 100):
            if not work.exists():
                break
            work = root / f'{stage}-{i}'
        work.mkdir()
        report['pending'] = work.name
        write(result, report)
        cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage, ext]
        log = work / 'events.log'
        print(stage, log, flush=True)
        with log.open('xb') as stream:
            rc = subprocess.run(cmd, cwd=work, env=isolated_environment(work), timeout=900,
                                stdout=stream, stderr=subprocess.STDOUT)
        out = log.read_bytes()
        sys.stdout.buffer.write(out[-2400:])
        assert not rc.returncode and b'Traceback' not in out and ('INSTANCE_STAGE_OK ' + stage).encode() in out, log
        assert all(digest(root / name) == sha for name, sha in files.items())
        files.update({name: digest(root / name) for name in outputs[stage]})
        report['stages'][stage] = dict(work=work.name, script=digest(SCRIPT), binary=digest(exe),
                                       wire=digest(work / 'wire.json'), checks=read(work / 'checks.json'))
        report.pop('pending')
        write(result, report)
    report['passed'] = True
    write(result, report)
    print('INSTANCE_ROUNDTRIP_OK', ext, flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Requires assertions')
    if 'bpy' in sys.modules:
        assert sys.argv[-3] == '--'
        blender(*sys.argv[-2:])
    else:
        launch()
