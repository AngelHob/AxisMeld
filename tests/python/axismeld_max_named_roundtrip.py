# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native Max object-set round trip using only fresh synthetic files.

Two isolated AxisMeld sessions share one saved blend. The intended Max
launches are CREATE, READ twice, one sets-only PATCH and a single independent
read-only audit of both native files. Byte copies do not need another host.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback

SCRIPT = Path(__file__).resolve()
NAMES = ('Hull', 'Trim', 'Lens', 'Rig')
BODY, DETAIL = '机身 主体', 'Trim Detail'
SOURCE = {BODY: ('Hull', 'Trim'), DETAIL: ('Trim', 'Lens'),
          'Z 保留': ('Rig', 'Hull'), 'A Keep': ('Lens', 'Hull', 'Rig')}
UPDATED, RENAMED, EXTRA = ('Hull', 'Lens'), '细节 Revised', 'New Pair'
CHANGED = {k: v for k, v in SOURCE.items() if k != DETAIL}
CHANGED.update({BODY: UPDATED, RENAMED: SOURCE[DETAIL], EXTRA: ('Rig', 'Trim')})
COPIES = ('same', 'missing_old', 'missing_new', 'other_batch', 'conflict')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def native():
    from pymxs import runtime as rt

    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    folder = job.parent
    if (SCRIPT != folder / 'audit.py' or Path(rt.getMAXIniFile()).resolve() != folder / '3dsmax.ini'
            or not __debug__ or folder.name != 'audit'):
        raise RuntimeError('Expected an isolated Max process with a private INI')
    try:
        observed = {}
        for name in ('source', 'changed'):
            path = folder.parent / (name + '.max')
            assert not path.is_symlink() and digest(path) == read(job)[name]
            rt.resetMaxFile(rt.name('noPrompt'))
            assert rt.loadMaxFile(str(path), useFileUnits=True, allowPrompts=False, quiet=True)
            nodes = sorted((str(n.name), str(n.handle), str(rt.classOf(n)),
                            [float(n.pos.x), float(n.pos.y), float(n.pos.z)]) for n in rt.objects)
            groups = []
            for index in range(1, int(rt.getNumNamedSelSets()) + 1):
                members = [str(rt.getNamedSelSetItem(index, j).handle)
                           for j in range(1, int(rt.getNamedSelSetItemCount(index)) + 1)]
                groups.append([str(rt.getNamedSelSetName(index)), members])
            observed[name] = dict(nodes=nodes, groups=groups)
            dump(folder / 'native.json', observed)
            assert digest(path) == read(job)[name]
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def verify_native(root):
    snapshots = read(root / 'audit/native.json')
    assert snapshots['source']['nodes'] == snapshots['changed']['nodes']
    nodes = snapshots['source']['nodes']
    handles = {name: handle for name, handle, _, _ in nodes}
    assert len(nodes) == len(set(handles.values())) == len(NAMES)
    assert handles == read(root / 'binding.json')['handles']
    for case, wanted in [('source', SOURCE), ('changed', CHANGED)]:
        entries = snapshots[case]['groups']
        actual = {name: sorted(members) for name, members in entries}
        expected = {name: sorted(handles[k] for k in members) for name, members in wanted.items()}
        assert len(entries) == len(actual) and actual == expected, (case, actual, expected)
    original, changed = (snapshots[k]['groups'] for k in ('source', 'changed'))
    expected = []
    for name, previous in original:
        if name == DETAIL:
            expected.append([RENAMED, previous])
        elif name == BODY:
            incoming = {handles[k] for k in UPDATED}
            kept = [key for key in previous if key in incoming]
            expected.append([name, kept + sorted(incoming.difference(kept))])
        else:
            expected.append([name, previous])
    expected.append([EXTRA, sorted(handles[k] for k in CHANGED[EXTRA])])
    assert changed == expected, (changed, expected)


def verify_collision(root):
    snapshots = read(root / 'audit/native.json')
    first = snapshots['source']
    second = snapshots['changed']
    assert first['groups'] == read(root / 'fixture.json')
    source = {handle: [label, kind, pos] for label, handle, kind, pos in first['nodes']}
    changed = {handle: [label, kind, pos] for label, handle, kind, pos in second['nodes']}
    assert len(source) == len(changed) == 4 and source['1'][0] == source['2'][0] == 'Twin'
    source['2'][0] = 'Twin Revised'
    assert source == changed
    assert first['groups'][1:3] == [['T_Right', ['2', '3', '1']], ['T_Right', ['3', '2']]]
    assert second['groups'] == [['Revised "甲"', ['4', '2']], *first['groups'][1:]]


def blender(stage):
    import bpy
    from axismeld import quick_sets as quick, set_origins
    from axismeld.exchange import native_scene as scene

    work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert stage == work.name and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(work)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(work)
    root = work.parent
    source, blend = root / 'source.max', root / 'two-imports.blend'
    C = bpy.context
    checks = {}

    def log(case, info):
        checks[case] = info
        dump(work / 'checks.json', checks)
        print('MAX_SETS', case, info, flush=True)

    def edit(action, **options):
        return quick.edit(bpy.data, C.scene, action, **options)

    def reset():
        assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
        C.preferences.use_preferences_save = False
        assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))

    def fingerprint():
        return (getattr(C.scene, quick.SETS), getattr(C.scene, set_origins.OBJECT_LINKS),
                C.view_layer.objects.active, sorted((o.name, o.select_get(), getattr(o, quick.TAGS),
                                                     getattr(o, set_origins.MANIFEST)) for o in C.scene.objects))

    def inspect():
        # No cross-process RNA references. Reconstruct each batch independently
        # from its persistent IDs, not the order of scene.objects or selection.
        rows = {label: token for token, label, _ in quick.rows(C.scene)}
        assert len(rows) == len(SOURCE) * 2
        links = set_origins.object_links(C.scene)
        assert set(rows.values()) == set(links) and all(t == o for t, o in links.items())
        assert len(C.scene.objects) == 2 * len(NAMES)
        batches = []
        for suffix in ('', '.001'):
            owners = {n: C.scene.objects[n + suffix] for n in NAMES}
            stamps = {n: scene._binding(o) for n, o in owners.items()}
            batch, = {b['batch'] for b in stamps.values()}
            assert all(Path(b['source']) == source and b['sha'] == original and b['quickSetManifest']
                       for b in stamps.values())
            handles = {n: b['id'] for n, b in stamps.items()}
            assert len(set(handles.values())) == len(owners)
            tokens = {name: rows[name + suffix] for name in SOURCE}
            for name, members in SOURCE.items():
                actual = quick.members(C.scene, tokens[name])
                assert len(actual) == len(members) and set(actual) == {owners[n] for n in members}, name
            batches.append(dict(batch=batch, tokens=tokens, handles=handles))
        first, second = batches
        assert first['batch'] != second['batch'] and first['handles'] == second['handles']
        return dict(handles=first['handles'], batches=batches)

    if stage == 'collision':
        reset()
        original = digest(source)
        info = scene.load(C, source)
        log('ambiguous', info)
        assert info['objects'] == 4 and info['quick_sets'] == 3 and not info['isolate_sets']
        warnings = info.get('warnings', [])
        assert sum('T_Right' in w and '(NAME)' in w for w in warnings) == 1
        assert sum('Empty' in w and '(EMPTY)' in w for w in warnings) == 1
        objs = {scene._binding(o)['id']: o for o in C.scene.objects}
        groups = {label: token for token, label, _ in quick.rows(C.scene)}
        expected = {name: keys for name, keys in read(root / 'fixture.json')
                    if name not in {'Empty', 'T_Right'}}
        assert set(groups) == set(expected)
        for name, keys in expected.items():
            assert set(quick.members(C.scene, groups[name])) == {objs[k] for k in keys}
        objs['2'].name = 'Twin Revised'
        changed = edit('UPDATE', token=groups['A_Left'], members=[objs['2'], objs['4']])
        edit('RENAME', token=changed, name='Revised "甲"')
        before = fingerprint()
        path = root / 'changed.max'
        info = scene.save(C, path, selected=False, patch=True)
        log('combined', info)
        assert info['quick_sets'] == 1 and info['patched'] == 1 and not info['isolate_sets']
        assert not info.get('copied') and digest(path) != original == digest(source) and fingerprint() == before
        return

    if stage == 'create':
        reset()
        for i, name in enumerate(NAMES):
            mesh = None
            if name == 'Hull':
                mesh = bpy.data.meshes.new('Shell')
                mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
                mesh.update()
            obj = bpy.data.objects.new(name, mesh)
            C.scene.collection.objects.link(obj)
            obj.location.x = i * 1.5
        C.view_layer.update()
        for label, names in SOURCE.items():
            edit('CREATE', name=label, members=[C.scene.objects[n] for n in names])
        before = fingerprint()
        info = scene.save(C, source, selected=False, patch=False)
        log('create', info)
        assert info['quick_sets'] == len(SOURCE) and not info['isolate_sets'] and fingerprint() == before
        original = digest(source)
        reset()
        for i in range(2):
            info = scene.load(C, source)
            log('import-' + str(i), info)
            assert info['objects'] == len(NAMES) and info['quick_sets'] == len(SOURCE) and not info['isolate_sets']
            assert digest(source) == original
        dump(root / 'binding.json', inspect())
        assert bpy.ops.wm.save_as_mainfile(filepath=str(blend)) == {'FINISHED'}
        return

    assert stage == 'patch'
    original = digest(source)
    reset()
    assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
    binding = inspect()
    assert binding == read(root / 'binding.json')
    first, second = (entry['tokens'] for entry in binding['batches'])
    batches = [{n: C.scene.objects[n + suffix] for n in NAMES} for suffix in ('', '.001')]

    def save(case, names=NAMES, *, batch=1, warning=''):
        selected = [batches[batch][name] for name in names]
        for obj in C.scene.objects:
            obj.select_set(obj in selected)
        C.view_layer.objects.active = selected[0]
        assert set(C.selected_objects) == set(selected)
        before = fingerprint()
        path = root / (case + '.max')
        info = scene.save(C, path, selected=True, patch=True)
        log(case, info)
        assert digest(source) == original and fingerprint() == before
        assert info['patched'] == 0 and info['isolate_sets'] == 0
        copied = case in COPIES
        assert info['quick_sets'] == (0 if copied else 3)
        assert bool(info.get('copied')) == copied == (digest(path) == original)
        messages = info.get('warnings', [])
        if warning:
            assert any(warning in w and BODY in w for w in messages), messages
        else:
            assert not any('Quick set skipped' in w or '[quickSets:' in w for w in messages), messages

    save('same')
    owners = batches[1]
    old = second[BODY]
    new = edit('UPDATE', token=old, members=[owners[n] for n in UPDATED])
    links = set_origins.object_links(C.scene)
    assert old != new and old not in links and links[new] == old
    save('missing_old', UPDATED, warning='PARTIAL_SELECTION')
    save('missing_new', SOURCE[BODY], warning='PARTIAL_SELECTION')
    assert edit('RENAME', token=second[DETAIL], name=RENAMED) == second[DETAIL]
    extra = edit('CREATE', name=EXTRA, members=[owners[n] for n in CHANGED[EXTRA]])
    assert extra not in set_origins.object_links(C.scene)
    save('other_batch', batch=0)
    save('changed')
    # A foreign replacement with the old display name must not acquire the
    # source claim, even if all the owners of the original are selected.
    edit('DELETE', token=first[BODY])
    replacement = edit('CREATE', name=BODY, members=[batches[0]['Rig']])
    assert replacement not in set_origins.object_links(C.scene)
    save('conflict', batch=0, warning='SOURCE_NAME_CONFLICT')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--collision-fixture', type=Path,
                        help='Explicitly trusted output of axismeld_max_named_probe.py, including collision.max')
    args = parser.parse_args()
    fixtures = args.fixtures.resolve(strict=True)
    sys.path[:0] = [str(fixtures), str(fixtures.parents[1] / 'scripts/modules')]
    from axismeld import exchange
    from axismeld.exchange.max_process import run_private
    from axismeld_test_environment import isolated_environment

    exe = args.blender.resolve(strict=True)
    program = exchange.find_program('.max')
    if sys.platform != 'win32' or not program or program.name.lower() != '3dsmax.exe':
        raise RuntimeError('Requires an installed standalone 3ds Max on Windows')
    root = args.output.resolve()
    assert not any(root.is_relative_to(folder) for folder in (exe.parent, program.parent, SCRIPT.parent))
    root.mkdir(parents=True)
    files = {}
    report = dict(passed=False, script=digest(SCRIPT), binary=digest(exe), files=files, stages={})
    dump(root / 'result.json', report)
    if args.collision_fixture:
        fixture = args.collision_fixture.resolve(strict=True)
        meta = read(fixture / 'result.json')
        assert all(meta['checks'].values()) and meta['version'][0] == 28000
        data = meta['steps']['collision']
        path = fixture / 'collision.max'
        assert not path.is_symlink() and digest(path) == data['sha256']
        assert data['before'] == data['after'] and data['identity']
        dump(root / 'fixture.json', [[name, [str(i) for i in keys]] for name, keys in data['before']])
        shutil.copyfile(path, root / 'source.max')
        files['source.max'] = data['sha256']
    for stage in (('collision',) if args.collision_fixture else ('create', 'patch')):
        work = root / stage
        work.mkdir()
        env = isolated_environment(work)
        env.pop('AXISMELD_MAX_SET_AUDIT', None)
        env['AXISMELD_3DSMAX'] = str(program)
        cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
        log = work / 'events.log'
        print(stage, log, flush=True)
        with log.open('xb') as stream:
            rc = subprocess.run(cmd, cwd=work, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=900)
        output = log.read_bytes()
        sys.stdout.buffer.write(output[-2500:])
        assert not rc.returncode and b'Traceback' not in output and ('MAX_BATCH_OK ' + stage).encode() in output, log
        assert all(digest(root / path) == sha for path, sha in files.items())
        paths = ('source.max', 'two-imports.blend') if stage == 'create' else [k + '.max' for k in (*COPIES, 'changed')]
        if stage == 'collision':
            paths = ('changed.max',)
        files.update({p: digest(root / p) for p in paths})
        report['stages'][stage] = read(work / 'checks.json')
        dump(root / 'result.json', report)
    if not args.collision_fixture:
        assert all(files[name + '.max'] == files['source.max'] for name in COPIES)
    assert files['changed.max'] != files['source.max']
    folder = root / 'audit'
    folder.mkdir()
    worker, job = folder / 'audit.py', folder / 'job.json'
    shutil.copyfile(SCRIPT, worker)
    dump(job, {name: files[name + '.max'] for name in ('source', 'changed')})
    env = exchange._environment(folder, job, max_scene=True)
    env['AXISMELD_MAX_SET_AUDIT'] = '1'
    print('native audit', folder, flush=True)
    code = run_private(exchange._max_command(program, worker, standalone=True), folder, env, 240)
    if (folder / 'error.txt').exists():
        raise RuntimeError((folder / 'error.txt').read_text(encoding='utf8'))
    assert not code and all(digest(root / path) == sha for path, sha in files.items())
    if args.collision_fixture:
        verify_collision(root)
    else:
        verify_native(root)
    report['passed'] = True
    dump(root / 'result.json', report)
    print('MAX_NAMED_ROUNDTRIP_OK', root, flush=True)


if os.environ.get('AXISMELD_MAX_SET_AUDIT') == '1':
    native()
elif not __debug__:
    raise SystemExit('Assertions required')
elif 'bpy' in sys.modules:
    assert sys.argv[-2] == '--'
    blender(sys.argv[-1])
    print('MAX_BATCH_OK', sys.argv[-1], flush=True)
elif __name__ == '__main__':
    launch()
