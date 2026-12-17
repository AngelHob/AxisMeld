# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two isolated processes for the synthetic LocalPanel reference fixture.

Keep wire, request, host reports, logs and scene files private to this test.
Only the summary contains no scene data or paths. --replay-read accepts a
previous load directory for diagnostics, never for a subsequent PATCH.
--xref-scene adds the max01 probe checks to both stages. Keep its result.json
and both original libraries beside source.max.
"""
import argparse
import hashlib
import json
from math import dist
import os
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path, row):
    with path.open('x', encoding='utf8') as stream:
        json.dump(row, stream, ensure_ascii=False, allow_nan=False, indent=2)


def inspect(ctx, source, data):
    from axismeld import quick_sets, set_origins
    from axismeld.exchange import direct

    stamp = data['referenceStamp']
    assert set(stamp) == {'version', 'host', 'count', 'loaded', 'verified', 'digest'}
    assert type(stamp['version']) is int and stamp['version'] == 1 and stamp['verified'] is True
    assert stamp['host'] == ('MAX' if source.suffix.lower() == '.max' else 'MAYA')
    assert type(stamp['count']) is type(stamp['loaded']) is int and 0 < stamp['loaded'] <= stamp['count']
    assert re.fullmatch('[0-9a-f]{64}', stamp['digest'])
    local, = (n for n in data['nodes'] if n['name'] == 'LocalPanel')
    group, = (g for g in data['quickSets'] if g['name'] == 'LocalSet')
    assert group['members'] == [dict(id=local['id'], domain='OBJECT', items=[])]
    obj = ctx.scene.objects['LocalPanel']
    token, = (t for t, name, _ in quick_sets.rows(ctx.scene) if name == 'LocalSet')
    assert list(quick_sets.members(ctx.scene, token)) == [obj]
    expected = digest(source)
    tags = {}
    for other in ctx.scene.objects:
        raw = other[direct.TAG]
        assert direct.is_source_tag(raw)
        tag = json.loads(raw)
        assert Path(tag['source']) == source and tag['sha'] == expected and 'referenceStamp' not in tag
        assert tag['id'] not in tags
        tags[tag['id']] = other
    assert tags.keys() == {n['id'] for n in data['nodes']} and tags[local['id']] == obj
    raw = getattr(tags[min(tags)], set_origins.MANIFEST)
    assert raw.startswith(set_origins.MANIFEST_PREFIX)
    manifest = json.loads(raw[len(set_origins.MANIFEST_PREFIX):])
    assert direct.fingerprint(manifest['referenceStamp']) == direct.fingerprint(stamp)
    assert {json.loads(o[direct.TAG])['quickSetManifest'] for o in tags.values()} == {direct.fingerprint(manifest)}
    groups = data.get('meshInstances', [])
    members = {json.loads(o[direct.TAG])['members'] for o in tags.values()}
    assert members == {direct.mesh_members(tags, groups, stamp)} and direct.mesh_members(tags, groups) not in members
    return obj, local['id'], stamp


def probe(source):
    native = read(source.with_name('result.json'))
    assert native['passed'] and native['mode'] == 'create' and all(native['checks'].values())
    assert source.name == 'source.max'
    assert set(native['hashes']) == {source.name, 'object-library.max', 'scene-library.max'}
    for name, expected in native['hashes'].items():
        assert digest(source.with_name(name)) == expected, name
    return native


def inspect_box(obj, mesh, ref, table):
    # The probe took a TriMesh snapshot, even for Editable_Poly. Compare the
    # eight original positions and the six outward box planes independently.
    from mathutils import Vector
    block = obj.data
    triangles = obj.name == 'ObjectPart'
    count, degree = (12, 3) if triangles else (6, 4)
    assert len(block.vertices) == len(mesh['vertices']) == ref['mesh']['vertices'] == 8
    assert len(block.polygons) == len(mesh['faces']) == count
    assert len(block.corner_normals) == len(mesh['normals']) == count * degree and block.has_custom_normals
    corners = [Vector(p) * .0254 for p in ref['mesh']['positions']]
    for vertex, point in zip(block.vertices, mesh['vertices']):
        assert dist(vertex.co, point) < 1e-6
    assert all(sum(dist(v.co, p) < 1e-6 for v in block.vertices) == 1 for p in corners)
    middle = sum(corners, Vector((0, 0, 0))) / 8
    planes = []
    for poly, face in zip(block.polygons, mesh['faces']):
        assert list(poly.vertices) == face and len(face) == degree and poly.material_index == 0
        assert poly.area > 0 and poly.normal.dot(poly.center - middle) > 0
        plane = tuple(round(x) for x in poly.normal)
        assert dist(plane, poly.normal) < 1e-5
        planes.append(plane)
        for k in poly.loop_indices:
            assert dist(mesh['normals'][k], plane) < 1e-5
            assert dist(block.corner_normals[k].vector, plane) < .001
    assert len(set(planes)) == 6 and all(planes.count(p) == count // 6 for p in planes)
    material, = block.materials
    assert mesh['materials'] == [material.name] == [ref['material']['name']]
    assert mesh['material_indices'] == [0] * count
    color = [int(x) / 255 for x in re.findall(r'[0-9]+', ref['material']['color'])] + [1.0]
    assert dist(material.diffuse_color, color) < 1e-6 and dist(table[material.name]['color'], color) < 1e-6
    # Box generation did not force map channels. Check the exact available
    # channels and all their corners, including the no-UV case.
    assert len(block.uv_layers) == len(mesh['uvs'])
    for layer, uv in zip(block.uv_layers, mesh['uvs']):
        assert layer.name == uv['name'] and len(layer.uv) == len(uv['data']) == len(block.loops)
        assert all(dist(v.vector, pair) < 1e-6 for v, pair in zip(layer.uv, uv['data']))
    return dict(vertices=len(block.vertices), faces=count, normals=len(block.corner_normals),
                material=material.name, uvLayers=len(block.uv_layers))


def inspect_tree(ctx, source, data, work, root):
    from mathutils import Matrix, Vector
    from axismeld.exchange import direct

    evidence = probe(source)['reopened']
    scene, = evidence['scenes']
    assert not scene['state']['hidden'] and not scene['state']['disabled']
    refs = {n['name']: n for n in evidence['nodes'] + scene['tree']}
    rows = {n['name']: n for n in data['nodes']}
    assert set(rows) == set(refs) == {'SceneRoot', 'ScenePart', 'ObjectRoot', 'ObjectPart', 'LocalPanel'}
    assert len(ctx.scene.objects) == len(data['nodes']) == 5 and len(data['quickSets']) == 1
    assert data['referenceStamp']['loaded'] == data['referenceStamp']['count'] == 2
    report = read(root / 'load/report.json')
    assert report['objects'] == 5 and report['meshes'] == 3 and report['referenceStamp'] == data['referenceStamp']
    ctx.view_layer.update()
    snapshot = {}
    for name, ref in refs.items():
        obj, row = ctx.scene.objects[name], rows[name]
        assert row['id'] == json.loads(obj[direct.TAG])['id']
        assert row['id'].startswith('max-xref:') == ref['scene'] == name.startswith('Scene')
        if not ref['scene']:
            assert row['id'] == str(ref['handle'])
        parent = ref['parent'] or None
        assert (obj.parent.name if obj.parent else None) == parent
        assert row['parent'] == (rows[parent]['id'] if parent else None)
        world = Vector(ref['position']) * .0254
        local = world - Vector(refs[parent]['position']) * .0254 if parent else world
        for actual, pos in ((obj.matrix_local, local), (obj.matrix_world, world)):
            assert all(dist(a, b) < 1e-6 for a, b in zip(actual, Matrix.Translation(pos)))
        assert dist(row['matrix'], [x for r in Matrix.Translation(local).transposed() for x in r]) < 1e-6
        assert obj.type == row['type'] == ('MESH' if ref['mesh'] else 'EMPTY')
        box = inspect_box(obj, row['mesh'], ref, data['materials']) if ref['mesh'] else None
        snapshot[name] = dict(parent=parent, local=list(obj.matrix_local.translation),
                              world=list(obj.matrix_world.translation), mesh=box)
    write(work / 'tree.json', snapshot)
    if work.name == 'patch':
        assert snapshot == read(root / 'load/tree.json')


def reject_external(ctx, work, direct, native):
    part = ctx.scene.objects['ScenePart']
    for other in ctx.view_layer.objects:
        other.select_set(other == part)
    ctx.view_layer.objects.active = part
    part.name = 'SceneReview'
    ctx.view_layer.update()
    assert list(ctx.selected_objects) == [part] and part.name == 'SceneReview'
    target = work / 'forbidden.max'
    try:
        with patch.object(direct, '_job', side_effect=AssertionError('External write')) as job, \
                patch.object(direct, 'publish', side_effect=AssertionError('External copy')) as publish:
            try:
                native.save(ctx, target, selected=True, patch=True)
            except ValueError as exc:
                assert 'XRef Scene' in str(exc), exc
            else:
                raise AssertionError('External rename accepted')
            job.assert_not_called()
            publish.assert_not_called()
        assert not target.exists()
    finally:
        part.name = 'ScenePart'
        ctx.view_layer.update()
    assert part.name == 'ScenePart'
    write(work / 'blocked.json', dict(reason='XRef Scene', jobs=0, published=False))


def worker(stage, source, root, replay, xref):
    import bpy
    from axismeld.exchange import direct, native_scene

    work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert work == root / stage and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(work)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(work)
    ctx = bpy.context
    ctx.preferences.use_preferences_save = False
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    blend = root / 'linked.blend'
    wire = root / 'load/wire.json'
    real = direct._job
    calls = []

    def job(mode, src, target, folder, payload):
        assert not calls and src == source and mode == ('READ' if stage == 'load' else 'PATCH')
        calls.append(mode)
        if mode == 'PATCH':
            (work / 'request.json').write_bytes(payload.read_bytes())
            request = read(payload)
            edit, = request['nodes']
            assert edit['id'] == uid and edit['name'] == 'LocalReview' and edit['changes'] == ['name']
            assert not any(request.get(k) for k in ('quickSets', 'isolateSets', 'meshEdits', 'meshInstances'))
            assert direct.fingerprint(request['referenceStamp']) == direct.fingerprint(stamp)
        try:
            if replay:
                assert mode == 'READ'
                payload.write_bytes((replay / 'wire.json').read_bytes())
                report = read(replay / 'report.json')
            else:
                report = real(mode, src, target, folder, payload)
            write(work / 'report.json', report)
        finally:
            if mode == 'READ' and payload.is_file():
                wire.write_bytes(payload.read_bytes())
        return report

    if stage == 'load':
        with patch.object(direct, '_job', job):
            info = native_scene.load(ctx, source)
        assert calls == ['READ'] and info['quick_sets'] >= 1
        inspect(ctx, source, read(wire))
        if xref:
            inspect_tree(ctx, source, read(wire), work, root)
        assert bpy.ops.wm.save_as_mainfile(filepath=str(blend)) == {'FINISHED'}
    else:
        assert not replay
        assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
        obj, uid, stamp = inspect(ctx, source, read(wire))
        if xref:
            inspect_tree(ctx, source, read(wire), work, root)
            reject_external(ctx, work, direct, native_scene)
        for other in ctx.view_layer.objects:
            other.select_set(other == obj)
        ctx.view_layer.objects.active = obj
        ctx.view_layer.update()
        assert list(ctx.selected_objects) == [obj]
        copy = root / ('copy' + source.suffix)
        with patch.object(direct, '_job', side_effect=AssertionError('Unexpected copy job')) as blocked:
            result = native_scene.save(ctx, copy, selected=True, patch=True)
            blocked.assert_not_called()
        write(work / 'copy.json', result)
        assert result['copied'] is True and result['patched'] == result['quick_sets'] == result['isolate_sets'] == 0
        assert digest(copy) == digest(source)
        assert any('dependencies' in w.lower() and '依赖' in w for w in result['warnings'])
        obj.name = 'LocalReview'
        ctx.view_layer.update()
        assert list(ctx.selected_objects) == [obj]
        changed = root / ('changed' + source.suffix)
        with patch.object(direct, '_job', job):
            info = native_scene.save(ctx, changed, selected=True, patch=True)
        assert calls == ['PATCH'] and info['patched'] == 1 and not info.get('copied')
        assert info['quick_sets'] == info['isolate_sets'] == 0 and digest(changed) != digest(source)
        assert direct.fingerprint(read(work / 'report.json')['referenceStamp']) == direct.fingerprint(stamp)
    print('REFERENCE_TRANSFER_OK', stage, flush=True)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('all', 'load', 'patch'), default='all')
    parser.add_argument('--xref-scene', action='store_true')
    parser.add_argument('--replay-read', type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment

    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert args.source.is_absolute() and not args.source.is_symlink()
    source = args.source.resolve(strict=True)
    assert source.suffix.lower() in {'.ma', '.mb', '.max'} and source.is_file()
    assert not root.is_relative_to(exe.parent) and not root.is_relative_to(SCRIPT.parent)
    if args.xref_scene:
        if source.suffix.lower() != '.max':
            parser.error('--xref-scene requires the Max fixture')
        baseline = probe(source)
    replay = args.replay_read.resolve(strict=True) if args.replay_read else None
    if replay and args.stage == 'patch':
        parser.error('Replay is diagnostic only')
    stages = ('load',) if replay else (('load', 'patch') if args.stage == 'all' else (args.stage,))
    if stages[0] == 'load':
        root.mkdir(parents=True)
    before = digest(source)
    blend = root / 'linked.blend'
    for stage in stages:
        if stage == 'patch':
            previous = read(root / 'load/evidence.json')
            assert previous['passed'] and not previous['diagnostic'] and previous['source'] == before
            assert previous['blend'] == digest(blend)
            assert previous.get('xrefScene', False) == args.xref_scene
            if args.xref_scene:
                assert previous['files']['tree.json'] == digest(root / 'load/tree.json')
            for name in ('wire.json', 'report.json'):
                assert previous['files'][name] == digest(root / 'load' / name)
        work = root / stage
        work.mkdir()
        cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage,
               str(source), str(root), str(replay) if replay else '-']
        if args.xref_scene:
            cmd.append('--xref-scene')
        log = work / 'events.log'
        with log.open('xb') as stream:
            proc = subprocess.run(cmd, cwd=work, env=isolated_environment(work), timeout=900,
                                  stdout=stream, stderr=subprocess.STDOUT)
        out = log.read_bytes()
        passed = (proc.returncode == 0 and b'Traceback' not in out and
                  f'REFERENCE_TRANSFER_OK {stage}'.encode() in out and before == digest(source))
        result = dict(passed=passed, diagnostic=bool(replay), stage=stage, format=source.suffix.lower()[1:],
                      source=before, binary=digest(exe), script=digest(SCRIPT),
                      blend=digest(blend) if blend.is_file() else None,
                      files={p.name: digest(p) for p in work.iterdir() if p.is_file() and
                             p.name in {'wire.json', 'request.json', 'report.json', 'copy.json', 'events.log'}})
        if args.xref_scene:
            assert probe(source) == baseline
            result['xrefScene'] = True
            for name in ('tree.json', 'blocked.json'):
                if (work / name).is_file():
                    result['files'][name] = digest(work / name)
        write(work / 'evidence.json', result)
        assert passed, log
        if stage == 'patch':
            assert result['blend'] == previous['blend']
            write(root / 'result.json', dict(passed=True, load=previous, patch=result,
                                             copy=digest(root / ('copy' + source.suffix)),
                                             changed=digest(root / ('changed' + source.suffix))))
        print('REFERENCE_DIAGNOSTIC_OK' if replay else 'REFERENCE_STAGE_OK', stage, flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if 'bpy' in sys.modules:
        args = sys.argv[sys.argv.index('--') + 1:]
        assert len(args) == 4 or (len(args) == 5 and args[4] == '--xref-scene')
        worker(args[0], Path(args[1]), Path(args[2]), None if args[3] == '-' else Path(args[3]), len(args) == 5)
    else:
        launch()
