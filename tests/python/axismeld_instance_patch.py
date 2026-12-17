# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""PATCH and READ of one previously authenticated linked fixture. No CREATE or initial host READ.

--inputs points at the prior run containing compat01 and ma01/mb01/max01.
--stage patch and --stage verify run separately against one output directory.
--stage replay rechecks saved evidence in AxisMeld without any Autodesk jobs.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


SCRIPT = Path(__file__).resolve()
NEW_X, NEW_U = 2.125, .6875


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path, value):
    with path.open('x', encoding='utf8') as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)


def inputs(folder, ext):
    seed, compat = folder / (ext + '01'), folder / 'compat01'
    source = seed / ('source.' + ext)
    linked = compat / ('linked-' + ext + '.blend')
    receipt = read(seed / 'result.json')
    proof = read(compat / 'result.json')
    assert proof['passed'] and receipt['passed'] and receipt['format'] == ext
    assert seed in [Path(p) for p in read(compat / 'inputs.json')]
    log = compat / 'rebuild/events.log'
    assert digest(log) == proof['proof']['rebuild']['log']
    assert f'REPLAY_OK {ext} {digest(linked)}'.encode() in log.read_bytes()
    assert digest(source) == receipt['files'][source.name]
    previous = receipt['stages']['load']
    baseline = (seed / previous['work'] / 'wire.json').resolve(strict=True)
    assert baseline.is_relative_to(seed) and digest(baseline) == previous['wire']
    return dict(source=source, blend=linked, baseline=baseline)


def expected_mesh(mesh, edited):
    expected = deepcopy(mesh)
    if edited:
        assert expected['vertices'][1] == [2, 0, 0] and expected['uvs'][0]['data'][3] == [.625, .5]
        expected['vertices'][1][0] = NEW_X
        expected['uvs'][0]['data'][3][0] = NEW_U
    return expected


def check_wire(f, original, data, mode):
    before = {o['name']: o for o in original['nodes']}
    nodes = {o['name']: o for o in data['nodes']}
    assert len(nodes) == len(data['nodes'])
    if mode == 'PATCH':
        assert set(nodes) == {f.REVIEW, f.B} and 'meshInstances' not in data and not data.get('quickSets')
        pair, = data['meshEdits']
        assert sorted(pair) == sorted([before[f.A]['id'], before[f.B]['id']])
        assert nodes[f.REVIEW]['mesh'] == nodes[f.B]['mesh']
    else:
        assert 'meshEdits' not in data and set(nodes) == (set(before) - {f.A}) | {f.REVIEW}
        f.check_wire(data, 'READ', f.REVIEW)
        assert data['quickSets'][0]['id'] == original['quickSets'][0]['id']
    for name, node in nodes.items():
        ref = before[f.A if name == f.REVIEW else name]
        assert node['parent'] == ref['parent']
        if mode == 'PATCH':
            assert node['id'] == ref['id']
            allowed = ['vertices', 'uvs'] + (['name'] if name == f.REVIEW else [])
            assert sorted(node['changes']) == sorted(allowed)
        else:
            # A Maya ID includes the path. The UUID preceding it must survive.
            assert node['id'].partition(':')[0] == ref['id'].partition(':')[0]
            if name != f.REVIEW:
                assert node['id'] == ref['id']
        if node['type'] == 'MESH':
            expected = expected_mesh(ref['mesh'], name != f.COPY)
            for key in ('vertices', 'faces', 'uvs', 'materials', 'material_indices'):
                assert node['mesh'][key] == expected[key], (name, key, node['mesh'][key], expected[key])


def inspect_changed(f, ctx, quick, direct, path):
    shared = ctx.scene.objects[f.REVIEW].data
    geometry = f.geometry
    verts, uvs = list(f.VERTS), list(f.UVS)
    verts[1], uvs[3] = (NEW_X, 0, 0), (NEW_U, .5)

    def inspect_mesh(mesh):
        if mesh != shared:
            return geometry(mesh)
        with patch.object(f, 'VERTS', verts), patch.object(f, 'UVS', uvs):
            return geometry(mesh)

    with patch.object(f, 'geometry', inspect_mesh):
        return f.inspect(ctx, quick, direct, path, renamed=True)


def worker(stage, ext, root, fixtures):
    import bpy
    from axismeld import quick_sets as quick
    from axismeld.exchange import direct, native_scene as native

    sys.path.insert(0, str(fixtures))
    import axismeld_instance_roundtrip as f
    assert f.SCRIPT == fixtures / 'axismeld_instance_roundtrip.py'
    work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert work.parent == root and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(work)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(work)
    ctx = bpy.context
    meta = read(root / 'inputs.json')
    paths = {k: Path(v) for k, v in meta['paths'].items()}
    source, blend = paths['source'], paths['blend']
    original = read(paths['baseline'])
    changed = root / ('changed.' + ext)
    mode = 'PATCH' if stage == 'patch' else 'READ'
    real = direct._job
    calls = []

    def job(action, src, target, folder, payload):
        assert action == mode and not calls and src == (source if mode == 'PATCH' else changed)
        calls.append(mode)
        wire = work / 'wire.json'
        if mode == 'PATCH':
            wire.write_bytes(payload.read_bytes())
            check_wire(f, original, read(wire), mode)
        if stage == 'replay':
            payload.write_bytes((root / 'verify/wire.json').read_bytes())
            report = read(root / 'verify/report.json')
        else:
            report = real(action, src, target, folder, payload)
        if mode == 'READ':
            wire.write_bytes(payload.read_bytes())
        write(work / 'report.json', report)
        return report

    if stage == 'replay':
        check_wire(f, original, read(root / 'patch/wire.json'), 'PATCH')
        assert 'Select all mesh instances' in read(root / 'patch/refused.json')['reason']
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    ctx.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    if mode == 'PATCH':
        assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
        state = f.inspect(ctx, quick, direct, source)
        write(work / 'before.json', state)
        f.check_wire(original, 'READ', f.A)
        a, b, copy = (ctx.scene.objects[n] for n in (f.A, f.B, f.COPY))
        mesh = a.data
        assert tuple(mesh.vertices[1].co) == (2, 0, 0)
        assert tuple(mesh.uv_layers[0].uv[3].vector) == (.625, .5)
        mesh.vertices[1].co.x = NEW_X
        mesh.uv_layers[0].uv[3].vector = (NEW_U, .5)
        mesh.update()
        a.name = f.REVIEW
        for obj in ctx.scene.objects:
            obj.select_set(obj == a)
        ctx.view_layer.objects.active = a
        ctx.view_layer.update()
        assert list(ctx.selected_objects) == [a]
        assert b.data.vertices[1].co.x == NEW_X and b.data.uv_layers[0].uv[3].vector[0] == NEW_U
        assert f.geometry(copy.data) == state['panels'][f.COPY]['mesh']
        forbidden = work / ('forbidden.' + ext)
        with patch.object(direct, '_job', side_effect=AssertionError('Partial host job')) as blocked, \
                patch.object(direct, 'publish', side_effect=AssertionError('Partial copy')) as publish:
            try:
                native.save(ctx, forbidden, selected=True, patch=True)
            except ValueError as exc:
                assert 'Select all mesh instances' in str(exc), exc
                write(work / 'refused.json', dict(reason=str(exc), selected=[a.name]))
            else:
                raise AssertionError('Single-owner write accepted')
            blocked.assert_not_called()
            publish.assert_not_called()
        assert not forbidden.exists() and list(ctx.selected_objects) == [a]
        b.select_set(True)
        assert set(ctx.selected_objects) == {a, b}
        with patch.object(direct, '_job', job):
            result = native.save(ctx, changed, selected=True, patch=True)
        write(work / 'result.json', result)
        assert result['patched'] == 2 and not result.get('copied') and not result['quick_sets']
        assert digest(changed) != digest(source) and set(ctx.selected_objects) == {a, b}
        assert f.geometry(copy.data) == state['panels'][f.COPY]['mesh']
    else:
        with patch.object(direct, '_job', job):
            result = native.load(ctx, changed)
        write(work / 'result.json', result)
        assert result['objects'] == 6 and result['quick_sets'] == 1 and not result['isolate_sets']
        check_wire(f, original, read(work / 'wire.json'), 'READ')
        final = inspect_changed(f, ctx, quick, direct, changed)
        write(work / 'after.json', final)
        assert not any('meshEdits' in tag for tag in final['tags'].values())
    assert calls == [mode]
    print('INSTANCE_PATCH_OK', stage, ext, flush=True)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--inputs', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--format', choices=('ma', 'mb', 'max'), required=True)
    parser.add_argument('--stage', choices=('all', 'patch', 'verify', 'replay'), default='all')
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_test_environment import isolated_environment

    exe = args.blender.resolve(strict=True)
    root, ext, previous = args.output.resolve(), args.format, args.inputs.resolve(strict=True)
    assert not any(root.is_relative_to(d) for d in (previous, exe.parent, SCRIPT.parent))
    paths = inputs(previous, ext)
    meta = dict(format=ext, paths={k: str(v) for k, v in paths.items()},
                hashes={k: digest(v) for k, v in paths.items()})
    if args.stage in ('all', 'patch'):
        root.mkdir(parents=True)
        write(root / 'inputs.json', meta)
    else:
        assert read(root / 'inputs.json') == meta
    changed = root / ('changed.' + ext)

    def check(stage):
        saved = read(root / stage / 'evidence.json')
        assert saved['changed'] == digest(changed)
        for name, checksum in saved['files'].items():
            assert digest(root / stage / name) == checksum

    for stage in (('patch', 'verify') if args.stage == 'all' else (args.stage,)):
        if stage != 'patch':
            check('patch')
            assert read(root / 'patch/evidence.json')['passed']
        if stage == 'replay':
            check('verify')
            assert {'wire.json', 'report.json'} <= read(root / 'verify/evidence.json')['files'].keys()
        work = root / stage
        work.mkdir()
        cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT),
               '--', stage, ext, str(root), str(fixtures)]
        log = work / 'events.log'
        print(stage, log, flush=True)
        with log.open('xb') as stream:
            rc = subprocess.run(cmd, cwd=work, env=isolated_environment(work), timeout=900,
                                stdout=stream, stderr=subprocess.STDOUT)
        out = log.read_bytes()
        sys.stdout.buffer.write(out[-2400:])
        passed = (rc.returncode == 0 and b'Traceback' not in out and
                  f'INSTANCE_PATCH_OK {stage} {ext}'.encode() in out)
        assert {k: digest(v) for k, v in paths.items()} == meta['hashes']
        if stage != 'patch':
            check('patch')
        evidence = dict(passed=passed, stage=stage, format=ext, binary=digest(exe), script=digest(SCRIPT),
                        fixture=digest(fixtures / 'axismeld_instance_roundtrip.py'),
                        changed=digest(changed) if changed.is_file() else None,
                        files={p.name: digest(p) for p in work.iterdir() if p.is_file()})
        write(work / 'evidence.json', evidence)
        assert passed, log
        if stage in ('verify', 'replay'):
            write(root / ('result.json' if stage == 'verify' else 'replay.json'),
                  dict(passed=True, format=ext, replay=stage == 'replay', inputs=meta,
                       patch=read(root / 'patch/evidence.json'), verification=evidence))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if 'bpy' in sys.modules:
        assert sys.argv[-5] == '--'
        worker(sys.argv[-4], sys.argv[-3], Path(sys.argv[-2]), Path(sys.argv[-1]))
    else:
        launch()
