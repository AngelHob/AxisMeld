# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Update one of two native Max face groups with an identical 84-character prefix."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import traceback

SCRIPT = Path(__file__).resolve()
FLAG = 'AXISMELD_MAX_LABEL_ROUNDTRIP'
A, B = ('组' * 84 + suffix for suffix in '甲乙')


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    require(path.resolve(strict=True) == path and path.stat().st_size > 0, str(path))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def save(path, value):
    with path.open('x', encoding='utf8') as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)


def check_native(base, result, changed):
    require(result['passed'] is True and not result['errors'], 'Native activation failed')
    expected = {f"{owner['handle']}/{domain}": {group['name']: group['ids']}
                for owner in base['observed']['owners'] for domain, group in owner['sets'].items()}
    expected[f"{base['handles'][0]}/Face"].update({A: [2] if changed else [1], B: [3]})
    groups = result['groups']
    require(len(expected) == 6 and set(expected) == set(groups), 'Wrong owner/domain inventory')
    for key, members in expected.items():
        row = groups[key]
        require(row['actual'] == members and sorted(row['names']) == sorted(members), 'Wrong groups at ' + key)


def inputs(args):
    raw, labels = args.seed, args.labels
    files = dict(seed=raw / 'result.json', source=raw / 'seed/probe.max', labels=labels / 'labels.max',
                 receipt=labels / 'result.json', hashes=labels / 'hashes.json',
                 helper=args.fixtures / 'axismeld_max_subobject_probe.py',
                 unicode=args.helpers / 'axismeld_max_subobject_unicode.py')
    hashes = {k: sha(v) for k, v in files.items()}
    base_record, record, audit = (read(files[k]) for k in ('seed', 'receipt', 'hashes'))
    base = base_record['seed']
    pin = load('pin', args.helpers / 'axismeld_max_hidden_reopen.py')
    accepted = pin.helper_hashes(files['helper'].read_bytes())
    require(base_record['passed'] and base_record['reopen'] == base and base['version'][0] == 28000
            and base['sha256'] == hashes['source'] == audit['copy'] == audit['before']['source']
            and audit['before'] == audit['after'] and audit['before']['receipt'] == hashes['seed']
            and audit['before']['helper'] in accepted, 'Wrong raw fixture')
    require(record['completed'] and record['passed'] and hashes['labels'] == args.source_sha256.lower(),
            'Unverified label fixture')
    for step in ('write', 'reopen'):
        evidence = record[step]
        require(evidence == read(labels / step / 'result.json') and evidence['sha256'] == hashes['labels']
                and evidence['version'][0] == 28000, 'Different native receipt')
        check_native(base, evidence, False)
    return files, hashes, base


def inventory(c, owners, base, changed=False):
    import bmesh
    import bpy
    from axismeld import component_sets as groups, quick_sets

    a, b = map(str, base['handles'])
    (scene_token, _, _), = quick_sets.rows(c.scene)
    assert quick_sets.members(c.scene, scene_token) == (owners[b],)
    for obj in owners.values():
        obj.select_set(True)
    c.view_layer.objects.active = owners[a]
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    rows = groups.rows(c)
    assert len({t for t, _, _ in rows}) == len({s for _, s, _ in rows}) == len(rows) == 8
    found = {}
    for token, label, domain in rows:
        (obj, parts), = groups.members(c, token).items()
        handle, = [h for h, o in owners.items() if o == obj]
        assert set(parts) == {domain} and groups.recall(c, token) == 0
        for h, owner in owners.items():
            bm = bmesh.from_edit_mesh(owner.data)
            pool = {'POINT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[domain]
            hits = [item for item in pool if item.select]
            if h != handle:
                assert not hits
                continue
            ids = (sorted(tuple(sorted(v.index + 1 for v in e.verts)) for e in hits)
                   if domain == 'EDGE' else sorted(item.index + 1 for item in hits))
            key = h, domain, tuple(ids)
            assert key not in found
            found[key] = [token, label]
    expected = {}
    for owner in base['observed']['owners']:
        h = str(owner['handle'])
        for domain, stem in (('POINT', 'Vert'), ('EDGE', 'Edge'), ('FACE', 'Face')):
            g = owner['sets'][stem]
            ids = tuple(sorted(map(tuple, g['geometry']))) if domain == 'EDGE' else tuple(g['ids'])
            expected[h + '/' + domain] = found[h, domain, ids]
    expected['A'] = found[a, 'FACE', (2 if changed else 1,)]
    expected['B'] = found[a, 'FACE', (3,)]
    expected['object'] = scene_token
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    return expected


def blender():
    import bpy
    import bmesh
    from axismeld import menubar_runtime
    from axismeld.exchange import native_scene

    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    c = bpy.context
    require(__debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
            and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
            and not bpy.data.filepath and not c.preferences.filepaths.use_scripts_auto_execute
            and Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
            and Path(bpy.app.tempdir).resolve().is_relative_to(root)
            and Path(native_scene.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent),
            'Private packaged AxisMeld required')
    spec = read(root.parent / 'job.json')
    writer = load('writer', Path(spec['writer']))
    base = spec['base']
    first = str(base['handles'][0])
    bridge = root.parent / 'bridge'
    source, blend = bridge / 'labels.max', bridge / 'local.blend'
    assert sha(source) == spec['source']
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    c.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    if root == bridge:
        summary = native_scene.load(c, source)
        save(root / 'import.json', summary)
        assert summary['objects'] == 2 and summary['quick_sets'] == 1 and summary['max_component_sets'] == 8
    else:
        old = read(bridge / 'source.json')
        assert root.name == 'patch' and old['blend'] == sha(blend)
        assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
    owners = {native_scene._binding(obj)['id']: obj for obj in c.scene.objects}
    assert len(c.scene.objects) == len(owners) == 2
    before = inventory(c, owners, base)
    if root == bridge:
        assert not blend.exists()
        assert bpy.ops.wm.save_as_mainfile(filepath=str(blend), check_existing=False) == {'FINISHED'}
        save(root / 'source.json', dict(blend=sha(blend), rows=before))
        return
    assert before == old['rows']
    geometry = writer.geometry(owners)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    c.tool_settings.mesh_select_mode = False, False, True
    mesh = owners[first].data
    bm = bmesh.from_edit_mesh(mesh)
    face, = [f for f in bm.faces if f.index == 1]
    face.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, destructive=False, loop_triangles=False)
    assert bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', action='UPDATE', token=before['A'][0],
                                         source=menubar_runtime.source_token(c)) == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    after = inventory(c, owners, base, changed=True)
    save(root / 'rows.json', after)
    assert all(after[k] == before[k] for k in before if k != 'A') and after['A'][1] == before['A'][1]
    assert writer.geometry(owners) == geometry
    target = root / 'changed.max'
    assert not target.exists()
    report = native_scene.save(c, target, False, True)
    save(root / 'patch.json', report)
    assert report['ok'] and report['patched'] == 0 and report['max_component_sets'] == 1
    assert 'MAX_COMPONENT_UNSUPPORTED' not in json.dumps(report) and not report.get('copied')
    assert sha(blend) == old['blend'] and sha(source) == spec['source'] != sha(target)
    save(root / 'updated.json', dict(changed=sha(target), source=spec['source'], blend=old['blend']))


def max_worker():
    from pymxs import runtime as rt

    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    folder, spec = SCRIPT.parent, read(job)
    require(job == folder / 'job.json' and SCRIPT.name == 'audit.py' and spec['nonce'] == os.environ[FLAG]
            and Path(rt.getMAXIniFile()).resolve() == folder / '3dsmax.ini'
            and os.environ['AXISMELD_MAX_STANDALONE'] == '1', 'Private Max required')
    try:
        for file, digest in spec['files'].items():
            require(sha(folder / file) == digest, 'Invalid copy')
        raw = load('_raw', folder / 'raw.py')
        unicode = load('_unicode', folder / 'labels.py')
        raw.empty(rt)
        require(rt.maxVersion()[0] == 28000 and unicode.EXTRA == {A: [1], B: [3]}, 'Wrong probe')
        require(rt.loadMaxFile(str(folder / 'changed.max'), useFileUnits=True, quiet=True, allowPrompts=False),
                'Load failed')
        unicode.EXTRA = {A: [2], B: [3]}
        result = unicode.observe(rt, raw, folder, spec['base'], create=False)
        save(folder / 'observed.json', result)
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('seed', 'labels', 'output'):
        parser.add_argument('--' + option, type=Path, required=True)
    parser.add_argument('--source-sha256', required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--helpers', type=Path)
    parser.add_argument('--exchange', type=Path)
    parser.add_argument('--blender', type=Path)
    parser.add_argument('--audit-only', type=Path)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    args.fixtures = args.fixtures.resolve(strict=True)
    args.helpers = (args.helpers or args.fixtures).resolve(strict=True)
    args.seed, args.labels = args.seed.resolve(strict=True), args.labels.resolve(strict=True)
    sys.dont_write_bytecode = True
    files, hashes, base = inputs(args)
    if args.check_only:
        print('MAX_LABEL_INPUTS_OK', hashes['labels'])
        return
    if not args.audit_only and not args.blender:
        parser.error('--blender required to import and patch')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    batch = args.audit_only.resolve(strict=True) if args.audit_only else root
    if not args.audit_only:
        sys.path.insert(0, str(args.fixtures))
        from axismeld_monitor_runner import isolated_environment, run_private
        writer = args.helpers / 'axismeld_max_component_write.py'
        save(root / 'job.json', dict(base=base, source=hashes['labels'], writer=str(writer.resolve(strict=True))))
        cmd = [str(args.blender.resolve(strict=True)), '--background', '--factory-startup', '--offline-mode',
               '--disable-autoexec', '--python-exit-code', '1', '--python', str(SCRIPT)]
        for phase in ('bridge', 'patch'):
            folder = root / phase
            folder.mkdir()
            if phase == 'bridge':
                shutil.copyfile(files['labels'], folder / 'labels.max')
            status = run_private(cmd, isolated_environment(folder), folder / 'events.log', timeout=360)
            save(folder / 'status.json', status)
            require(not status['returncode'] and not status['foreground'] and status['samples'], str(folder))
    update = read(batch / 'patch/updated.json')
    target = batch / 'patch/changed.max'
    require(sha(target) == update['changed'] != update['source'] == hashes['labels']
            == sha(batch / 'bridge/labels.max') and sha(batch / 'bridge/local.blend') == update['blend'],
            'Invalid PATCH receipt')
    exchange_dir = args.exchange or args.helpers.parents[1] / 'scripts/modules/axismeld/exchange'
    unicode = load('unicode_probe', files['unicode'])
    exchange = unicode.load('_probe_exchange', exchange_dir.resolve(strict=True) / '__init__.py')
    from _probe_exchange.max_process import run_private as run_max

    exe = exchange.find_program('.max')
    require(exe and exe.name.lower() == '3dsmax.exe', 'Standalone Max required')
    folder = root / 'audit'
    folder.mkdir()
    entry, job = folder / 'audit.py', folder / 'job.json'
    shutil.copyfile(SCRIPT, entry)
    shutil.copyfile(files['helper'], folder / 'raw.py')
    shutil.copyfile(files['unicode'], folder / 'labels.py')
    shutil.copyfile(target, folder / 'changed.max')
    copies = {'raw.py': hashes['helper'], 'labels.py': hashes['unicode'], 'changed.max': update['changed']}
    nonce = secrets.token_hex(24)
    save(job, dict(base=base, files=copies, nonce=nonce))
    env = exchange._environment(folder, job, max_scene=True)
    for flag in (unicode.FLAG, 'AXISMELD_MAX_SUBOBJECT_PROBE'):
        env.pop(flag, None)
    env.update(AXISMELD_MAX_STANDALONE='1')
    env[FLAG] = nonce
    try:
        code = run_max(exchange._max_command(exe, entry, standalone=True), folder, env, 180)
    finally:
        after = {k: sha(p) for k, p in files.items()}
        save(root / 'hashes.json', dict(before=hashes, after=after, target=sha(target)))
        require(after == hashes and sha(target) == update['changed']
                and all(sha(folder / k) == v for k, v in copies.items()), 'Modified sample')
    if (folder / 'error.txt').exists():
        raise RuntimeError((folder / 'error.txt').read_text(encoding='utf8'))
    require(code == 0, 'Max audit failed')
    result = read(folder / 'observed.json')
    check_native(base, result, True)
    save(root / 'result.json', dict(passed=True, receipt=update, observed=result))
    print('MAX_LABEL_ROUNDTRIP_OK', root / 'result.json')


if os.environ.get(FLAG):
    max_worker()
elif __name__ == '__main__':
    if 'bpy' in sys.modules:
        blender()
    else:
        launch()
