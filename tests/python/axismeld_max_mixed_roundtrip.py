# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One Max PATCH combining a vertex edit and two same-name sets on distinct levels."""
import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import shutil
import sys
import traceback

SCRIPT = Path(__file__).resolve()
FLAG = 'AXISMELD_MAX_MIXED_REOPEN'


def expected(baseline):
    result = copy.deepcopy(baseline)
    observed = result['observed']
    first, second = observed['owners']
    assert result['named'] == observed['objects'] == ['ProbeSet', [second['handle']]]
    result['named'] = observed['objects'] = ['ProbeSet', [first['handle']]]
    point = first['mesh']['Vert'][6]
    assert point == [9, 1, 0] and first['sets']['Vert']['ids'] == [1, 5]
    point[0] = 10
    first['sets']['Vert'].update(ids=[7], geometry=[point])
    return result


def compare(actual, baseline):
    target = expected(baseline)
    unit, scale = baseline['units']
    from axismeld_max_subobject_reopen import METERS
    factor = METERS[unit.lower().strip('#')] * scale
    assert 0 < factor < math.inf
    out = copy.deepcopy(actual)
    for owner, wanted in zip(out['observed']['owners'], target['observed']['owners'], strict=True):
        points = owner['mesh']['Vert']
        for p, q in zip(points, wanted['mesh']['Vert'], strict=True):
            if not all(math.isclose(x * factor, y * factor, abs_tol=1e-6, rel_tol=2e-6)
                       for x, y in zip(p, q, strict=True)):
                raise ValueError(f"Vertex mismatch: {owner['handle']} {p} vs {q}")
        # Preserve every original index. Only tolerate native coordinate rounding.
        group = owner['sets']['Vert']
        assert group['geometry'] == [points[i - 1] for i in group['ids']]
        owner['mesh']['Vert'] = wanted['mesh']['Vert']
        group['geometry'] = [owner['mesh']['Vert'][i - 1] for i in group['ids']]
    for key in target:
        if out[key] != target[key]:
            raise ValueError(f'Mixed PATCH mismatch: {key}')


def blender():
    import bpy
    from axismeld import quick_sets, menubar_runtime
    from axismeld.exchange import native_scene

    c = bpy.context
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access and not bpy.data.filepath
    assert not c.preferences.filepaths.use_scripts_auto_execute
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
    assert Path(native_scene.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent)
    job = json.loads((root / 'job.json').read_text('utf8'))
    sys.path.append(job['fixtures'])
    import axismeld_max_component_bridge as bridge
    import axismeld_max_component_write as writer

    c.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    _, source_sha, handles, members = bridge.evidence(Path(job['seed']))
    blend = Path(job['blend'])
    assert bridge.sha(blend) == job['blendSha'] and source_sha == job['sourceSha']
    assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
    owners, rows = bridge.inspect(handles, members)
    assert [list(row) for row in rows] == bridge.read(blend.parent / 'source.json')['rows']
    a, b = [owners[h] for h in handles]
    assert all(Path(native_scene._binding(o)['source']).resolve(strict=True) == blend.parent / 'native.max'
               for o in (a, b)), 'Build the matching fixture locally; do not relocate its original'
    vertex = a.data.vertices[6]
    vertex.co.x *= 10 / 9
    a.data.update()
    c.view_layer.update()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    writer.replace(a, 'POINT', [6])
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    members[handles[0]]['POINT'] = [6]
    bridge.inspect(handles, members)
    a.select_set(True)
    b.select_set(False)
    c.view_layer.objects.active = a
    (token, _, _), = quick_sets.rows(c.scene)
    assert bpy.ops.object.axismeld_quick_set('EXEC_DEFAULT', action='UPDATE', token=token,
                                      source=menubar_runtime.source_token(c)) == {'FINISHED'}
    (current, _, _), = quick_sets.rows(c.scene)
    assert quick_sets.members(c.scene, current) == (a,)
    c.view_layer.update()
    target = root / 'mixed.max'
    assert not os.path.lexists(target)
    report = native_scene.save(c, target, selected=False, patch=True)
    bridge.save(root / 'patch.json', report)
    assert report['ok'] and not report.get('copied') and not report.get('warnings'), report
    assert all(type(report[k]) is int and report[k] == 1 for k in ('patched', 'quick_sets', 'max_component_sets'))
    assert bridge.sha(blend) == job['blendSha'] and bridge.sha(target) != source_sha
    bridge.save(root / 'updated.json', dict(changed=bridge.sha(target), source=source_sha, blend=job['blendSha']))


def max_worker():
    from pymxs import runtime as rt
    folder = SCRIPT.parent
    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    spec = json.loads(job.read_text(encoding='utf8'))
    if (job != folder / 'job.json' or SCRIPT.name != 'audit.py' or os.environ[FLAG] != spec['nonce']
            or Path(rt.getMAXIniFile()).resolve() != folder / '3dsmax.ini'
            or os.environ['AXISMELD_MAX_STANDALONE'] != '1'):
        raise RuntimeError('Private Max required')
    try:
        for name, digest in spec['files'].items():
            path = folder / name
            if path.resolve(strict=True) != path or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise RuntimeError('Wrong audit copy')
        sys.path.insert(0, str(folder))
        import axismeld_max_subobject_probe as probe
        probe.empty(rt)
        probe.require(rt.maxVersion()[0] == 28000, 'Max 2026 required')
        probe.require(rt.loadMaxFile(str(folder / 'mixed.max'), useFileUnits=True, quiet=True,
                                    allowPrompts=False), 'Cannot load mixed copy')
        handles = spec['handles']
        nodes = [rt.maxOps.getNodeByHandle(h) for h in handles]
        op = rt.polyOp
        ids = rt.execute('(fn amMixedIds bits = (bits as array))')
        # Adapt only this process's synthetic fixture requirements. Reuse native activation and decoy checks.
        original_objects = probe.objects
        probe.objects = lambda rt, owners: original_objects(rt, owners[::-1])
        probe.CASES = tuple((level, name, ([7], groups[1]) if name == 'Vert' else groups, decoy)
                            for level, name, groups, decoy in probe.CASES)

        def geometry(rt, node):
            base = node.baseObject
            probe.require(str(rt.classOf(base)).lower() == 'editable_poly' and not len(node.modifiers)
                          and node.parent is None, 'Owner changed')
            points = [op.getVert(base, i + 1) for i in range(op.getNumVerts(base))]
            return dict(Vert=[[p.x, p.y, p.z] for p in points],
                        Edge=[sorted(map(int, op.getEdgeVerts(base, i + 1))) for i in range(op.getNumEdges(base))],
                        Face=[list(map(int, op.getFaceVerts(base, i + 1))) for i in range(op.getNumFaces(base))])

        probe.geometry = geometry
        result = dict(objects=[int(n.handle) for n in rt.selection], named=probe.objects(rt, handles),
                      units=[str(rt.units.SystemType), float(rt.units.SystemScale)], matrices={},
                      selected=[], hidden=[])
        for n in nodes:
            result['selected'].append({k: list(ids(getattr(op, 'get' + k + 'Selection')(n.baseObject)))
                                       for _, k, _, _ in probe.CASES})
            result['hidden'].append(dict(Vert=list(ids(op.getHiddenVerts(n.baseObject))),
                                         Face=list(ids(op.getHiddenFaces(n.baseObject)))))
            result['matrices'][str(n.handle)] = [
                [[v.x, v.y, v.z] for v in (m.row1, m.row2, m.row3, m.row4)]
                for m in (n.transform, n.objectTransform)]
        probe.event(folder, 'beforeRecall', **result)
        result['observed'] = probe.measure(rt, folder, handles, create=False)
        probe.write(folder / 'observed.json', result)
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('write', 'seed', 'audit', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--exchange', type=Path)
    parser.add_argument('--blender', type=Path)
    parser.add_argument('--audit-sha256', required=True)
    parser.add_argument('--check-only', action='store_true')
    parser.add_argument('--audit-only', type=Path)
    args = parser.parse_args()
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_max_component_label_roundtrip import read, save, sha
    from axismeld_max_hidden_reopen import helper_hashes
    from axismeld_max_subobject_reopen import load
    seed = args.seed.resolve(strict=True)
    bridge = args.write.resolve(strict=True) / 'bridge'
    files = dict(audit=args.audit.resolve(strict=True) / 'result.json', source=seed / 'seed/probe.max',
                 receipt=seed / 'result.json', native=bridge / 'native.max', blend=bridge / 'local.blend',
                 local=bridge / 'source.json', raw=fixtures / 'axismeld_max_subobject_probe.py')
    hashes = {key: sha(path) for key, path in files.items()}
    assert hashes['audit'] == args.audit_sha256.lower()
    audit, receipt = read(files['audit']), read(files['receipt'])
    assert audit['passed'] and receipt['passed'] and receipt['seed'] == receipt['reopen']
    assert all(audit['hashes'][k] == hashes[k] for k in ('source', 'receipt', 'native', 'blend', 'local'))
    assert hashes['source'] == hashes['native'] == receipt['seed']['sha256']
    assert audit['hashes']['raw'] in helper_hashes(files['raw'].read_bytes())
    baseline = audit['source']
    assert baseline['observed'] == receipt['seed']['observed']
    expected(baseline)
    if args.check_only:
        print('MAX_MIXED_INPUTS_OK', hashes['blend'])
        return
    if not args.blender and not args.audit_only:
        parser.error('--blender required unless auditing an existing copy')
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    batch = args.audit_only.resolve(strict=True) if args.audit_only else out
    patch = batch / 'patch'
    try:
        if not args.audit_only:
            from axismeld_monitor_runner import run_private, isolated_environment
            patch.mkdir()
            save(patch / 'job.json', dict(fixtures=str(fixtures), seed=str(seed), blend=str(files['blend']),
                                          blendSha=hashes['blend'], sourceSha=hashes['source']))
            cmd = [str(args.blender.resolve(strict=True)), '--background', '--factory-startup', '--offline-mode',
                   '--disable-autoexec', '--python-exit-code', '1', '--python', str(SCRIPT)]
            status = run_private(cmd, isolated_environment(patch), patch / 'events.log', timeout=360)
            save(patch / 'status.json', status)
            assert not status['returncode'] and status['samples'] and not status['foreground'], status
        update = read(patch / 'updated.json')
        target = patch / 'mixed.max'
        assert update == dict(changed=sha(target), source=hashes['source'], blend=hashes['blend'])
        exchange = args.exchange or fixtures.parents[1] / 'scripts/modules/axismeld/exchange'
        module = load('_probe_exchange', exchange.resolve(strict=True) / '__init__.py')
        from _probe_exchange.max_process import run_private as run_max
        exe = module.find_program('.max')
        assert exe and exe.name.lower() == '3dsmax.exe'
        folder = out / 'audit'
        folder.mkdir()
        script, job = folder / 'audit.py', folder / 'job.json'
        shutil.copyfile(SCRIPT, script)
        shutil.copyfile(target, folder / 'mixed.max')
        shutil.copyfile(files['raw'], folder / files['raw'].name)
        copies = {'mixed.max': update['changed'], files['raw'].name: hashes['raw']}
        nonce = secrets.token_hex(24)
        save(job, dict(files=copies, nonce=nonce, handles=receipt['seed']['handles']))
        env = module._environment(folder, job, max_scene=True)
        env.pop('AXISMELD_MAX_SUBOBJECT_PROBE', None)
        env.update(AXISMELD_MAX_STANDALONE='1')
        env[FLAG] = nonce
        code = run_max(module._max_command(exe, script, standalone=True), folder, env, 180)
        if (folder / 'error.txt').exists():
            raise RuntimeError((folder / 'error.txt').read_text(encoding='utf8'))
        assert code == 0 and all(sha(folder / k) == v for k, v in copies.items()) and sha(target) == update['changed']
        result = read(folder / 'observed.json')
        compare(result, baseline)
    finally:
        after = {k: sha(p) for k, p in files.items()}
        save(out / 'hashes.json', dict(before=hashes, after=after))
        assert hashes == after, 'Baseline changed'
    save(out / 'result.json', dict(passed=True, report=read(patch / 'patch.json'), update=update, observed=result))
    print('MAX_MIXED_ROUNDTRIP_OK', out / 'result.json')


if os.environ.get(FLAG):
    max_worker()
elif __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    if 'bpy' in sys.modules:
        blender()
    else:
        launch()
