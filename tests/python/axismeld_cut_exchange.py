# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exchange one synthetic Knife/polySplit pair in four AxisMeld processes and one Maya audit."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys

SCRIPT = Path(__file__).resolve()
AUDIT = SCRIPT.with_name('axismeld_cut_exchange_audit.py')
STAGES = ('knife', 'load', 'edit', 'patch', 'audit')
CASES = {'parallel-bends': (2, 'mb', 'ma', 'LeftFace'), 'cross-bend': (1, 'ma', 'mb', 'PanelA')}
DOMAINS = ('POINT', 'EDGE', 'FACE')


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')


def digest(path):
    assert path.is_file() and not path.is_symlink(), path
    return sha256(path.read_bytes()).hexdigest()


def plan(knife, maya, root):
    k, m = read(knife / 'result.json'), read(maya / 'result.json')
    mode = k['mode']
    step, ext, new_ext, rename = CASES[mode]
    assert k['passed'] is True and k['differences'] == [] and m['passed'] is True
    assert m['mode'] == mode and m['api'] == 20260200
    assert k['reopenCode'] == k['returncode'] == k['foreground'] == 0 and k['samples'] > 0
    assert set(m['stages']) == {'seed', 'ma', 'mb'} and all(
        s['returncode'] == s['foreground'] == 0 and s['samples'] > 0 for s in m['stages'].values())
    source = maya / f'step{step}.{ext}'
    blend = knife / 'knife.blend'
    inputs = [knife / 'result.json', maya / 'result.json', blend, source,
              knife / 'reopen/members.jsonl', maya / ext / f'step{step}.json']
    hashes = {str(path): digest(path) for path in inputs}
    assert hashes[str(source)] == m['files'][source.name]
    assert len(read(inputs[-1])['sets']) == (11 if step == 1 else 7)
    return dict(mode=mode, step=step, knife=str(knife), maya=str(maya), source=str(source),
                new=str(root / ('new.' + new_ext)), changed=str(root / ('changed.' + ext)),
                rename=rename, target='FaceReview', inputs=hashes)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('blender', 'mayapy', 'knife', 'maya', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(SCRIPT.parent))
    from axismeld_exchange_roundtrip import environment
    from axismeld_monitor_runner import run_private

    binary, mayapy, knife, maya = (p.resolve(strict=True) for p in (args.blender, args.mayapy, args.knife, args.maya))
    root = args.output.resolve()
    assert sys.platform == 'win32' and mayapy.name.lower() == 'mayapy.exe'
    assert not any(root.is_relative_to(p) for p in (knife, maya, binary.parent, mayapy.parent, SCRIPT.parent))
    spec = plan(knife, maya, root)
    result = dict(passed=False, mode=spec['mode'], script=digest(SCRIPT), audit=digest(AUDIT),
                  blender=digest(binary), mayapy=digest(mayapy), inputs=spec['inputs'], files={}, stages={})
    root.mkdir(parents=True)
    manifest = root / 'manifest.json'
    dump(manifest, spec)
    checked = dict(spec['inputs'])
    checked[str(manifest)] = digest(manifest)
    for path in (knife / 'knife.blend', Path(spec['source'])):
        dest = root / path.name
        shutil.copyfile(path, dest)
        assert digest(dest) == checked[str(path)]
        checked[str(dest)] = checked[str(path)]
    expected = dict(knife=Path(spec['new']), load=root / 'baseline.blend',
                    edit=root / 'edited.blend', patch=Path(spec['changed']))
    report = root / 'result.json'
    dump(report, result)
    try:
        for stage in STAGES:
            work = root / stage
            work.mkdir()
            log = work / 'events.log'
            standalone = stage == 'audit'
            if standalone:
                cmd = [str(mayapy), '-B', str(AUDIT), '--manifest', str(manifest)]
            else:
                assert not expected[stage].exists()
                cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
                       '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
            print(spec['mode'], stage, log, flush=True)
            status = result['stages'][stage] = run_private(cmd, environment(work, mayapy, standalone), log, timeout=600)
            dump(report, result)
            text = log.read_bytes()
            assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
            assert b'Traceback' not in text, log
            if standalone:
                assert b'CUT_EXCHANGE_AUDIT_OK' in text, log
            else:
                assert b'CUT_EXCHANGE_AXIS_OK' in text and text.rstrip().endswith(b'Blender quit'), log
                assert b'Not freed memory blocks' not in text, log
                path = expected[stage]
                checksum = digest(path)
                assert path.stat().st_size and (stage != 'patch' or checksum != checked[spec['source']])
                result['files'][path.name] = checked[str(path)] = checksum
            status['result'] = read(work / 'result.json')
            assert status['result']['passed'] is True, work
            if not standalone:
                assert status['result']['sha256'] == result['files'][expected[stage].name]
            assert all(digest(Path(path)) == value for path, value in checked.items())
            dump(report, result)
        result['passed'] = True
    except Exception as exc:
        result.update(failedStage=stage, error=repr(exc))
        raise
    finally:
        result['changedFiles'] = [path for path, value in checked.items()
                                  if not Path(path).is_file() or Path(path).is_symlink() or digest(Path(path)) != value]
        result['passed'] &= not result['changedFiles']
        dump(report, result)
    assert result['passed'], report
    print('CUT_EXCHANGE_OK', spec['mode'], report, flush=True)


def reference(spec, knife):
    from axismeld_cut_parity import GROUPS, SEAM_GROUPS, maya_geometry, maya_members, ring

    catalog = dict(GROUPS)
    if spec['mode'] == 'cross-bend':
        catalog.update(SEAM_GROUPS)
    if not knife:
        ext = Path(spec['source']).suffix[1:]
        data = read(Path(spec['maya']) / ext / ('step%d.json' % spec['step']))
        assert data['mode'] == spec['mode']
        _, shapes = maya_geometry(data)
        members = maya_members(data, shapes, catalog)
        return shapes, {name: (domain, members[label]) for label, (name, domain) in catalog.items()}, {}

    rows = [json.loads(line) for line in (Path(spec['knife']) / 'reopen/members.jsonl').read_bytes().splitlines()]
    assert all(row['mode'] == spec['mode'] for row in rows)
    frame, = [row for row in rows if row['stage'] == 'reopen' and 'geometry' in row]
    assert frame['count'] == spec['step']
    shapes = {domain: [ring(map(tuple, entry[0])) for entry in seq]
              for domain, seq in zip(DOMAINS[:2], frame['geometry'][1:3])}
    shapes['FACE'] = [ring(map(tuple, loop)) for loop, _ in frame['faces']]
    # Window member keys ignore winding. Recover it from the independently stored face loops.
    loops = {frozenset(loop): loop for loop in shapes['FACE']}
    assert len(loops) == len(shapes['FACE'])
    groups, tokens = {}, {}
    for row in rows:
        if 'token' not in row:
            continue
        label, domain = row['name'], row['domain']
        assert row['stage'] == 'reopen' and row['correct'] is True and row['outcome'] == 'exact'
        assert label not in groups and catalog[label][1] == domain and set(row['resolved']) == {domain}
        parts = [ring(map(tuple, part)) for part in row['resolved'][domain]]
        if domain == 'FACE':
            parts = [loops[frozenset(part)] for part in parts]
        groups[label] = (domain, parts)
        tokens[label] = row['token']
    assert groups.keys() == catalog.keys()
    return shapes, groups, tokens


def measure(obj, knife):
    import bmesh
    from axismeld import component_sets
    from axismeld_cut_parity import ring

    def point(vertex):
        x, y, z = vertex.co
        # Y-up Maya fixture, centimeters. Window coordinates are already in Blender meters.
        coords = (x, y, z) if knife else (100 * x, 100 * z, -100 * y)
        return tuple(round(value, 5) for value in coords)

    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        shapes = dict(POINT=[(point(v),) for v in bm.verts],
                      EDGE=[ring(map(point, e.verts)) for e in bm.edges],
                      FACE=[ring(map(point, f.verts)) for f in bm.faces])
        members, tokens = {}, {}
        for token, name, slot, size, record in component_sets._read(obj):
            assert name not in tokens and token and (slot, size) == (0, 1)
            resolved = component_sets._resolve(bm, token, record, mesh=obj.data)
            domain, = resolved
            indices = resolved[domain]
            assert indices and all(0 <= i < len(shapes[domain]) for i in indices)
            members[name] = (domain, [shapes[domain][i] for i in indices])
            tokens[name] = token
        assert len(set(tokens.values())) == len(tokens)
        return shapes, members, tokens
    finally:
        bm.free()


def check(obj, spec, knife, renamed=False):
    from axismeld_cut_parity import ring

    def normalized(parts):
        return sorted(ring(tuple(round(value, 5) for value in point) for point in part) for part in parts)

    shapes, members, tokens = measure(obj, knife)
    expected, groups, original = reference(spec, knife)
    if renamed:
        groups[spec['target']] = groups.pop(spec['rename'])
    assert members.keys() == groups.keys(), (members.keys(), groups.keys())
    assert not knife or tokens == original, tokens
    for domain in DOMAINS:
        assert sorted(shapes[domain]) == normalized(expected[domain]), (domain, shapes[domain], expected[domain])
    for name, (domain, parts) in groups.items():
        kind, actual = members[name]
        assert domain == kind and sorted(actual) == normalized(parts), (name, domain, parts, kind, actual)
    return dict(shapes=shapes, members=members, tokens=tokens)


def blender(work):
    import bpy
    from axismeld import component_sets
    from axismeld.exchange import native_scene

    root, stage = work.parent, work.name
    assert stage in STAGES[:-1] and sys.argv[-2:] == ['--', stage]
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(work)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(work)
    spec = read(root / 'manifest.json')
    knife = stage == 'knife'
    total = 11 if spec['mode'] == 'cross-bend' else 7
    report = dict(passed=False, mode=spec['mode'], stage=stage)
    result = work / 'result.json'
    ctx = bpy.context

    def transfer(info, count):
        report['transfer'] = info
        dump(result, report)
        assert info['quick_sets'] == count and info['isolate_sets'] == 0, info
        # Maya's evaluated-history notice is expected. Never accept skipped groups.
        assert not any('skipped' in msg.lower() or '[quickSets:' in msg or '[isolateSets:' in msg
                       for msg in info.get('warnings', [])), info

    if stage == 'load':
        assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    ctx.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    if stage == 'load':
        source = root / Path(spec['source']).name
        assert digest(source) == spec['inputs'][spec['source']]
        info = native_scene.load(ctx, source)
        transfer(info, total)
        assert info['objects'] == 1
    else:
        name = dict(knife='knife.blend', edit='baseline.blend', patch='edited.blend')[stage]
        assert bpy.ops.wm.open_mainfile(filepath=str(root / name), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert ctx.mode == 'OBJECT' and not bpy.data.libraries
    obj = ctx.scene.objects['TwoPlates']
    assert obj.type == 'MESH' and not obj.parent and not obj.modifiers
    assert all(abs(value - (i == j)) < 1e-6 for i, row in enumerate(obj.matrix_world) for j, value in enumerate(row))
    assert ctx.scene.unit_settings.scale_length == 1
    assert knife or len(ctx.scene.objects) == 1
    for other in ctx.view_layer.objects:
        other.select_set(other == obj)
    ctx.view_layer.objects.active = obj
    assert list(ctx.selected_objects) == [obj]
    state = report['state'] = check(obj, spec, knife, renamed=stage == 'patch')
    dump(result, report)
    if stage in ('edit', 'patch'):
        prior = 'load' if stage == 'edit' else 'edit'
        assert read(result)['state'] == read(root / prior / 'result.json')['state'], 'changed across save/reopen'
    if stage == 'edit':
        old, new = spec['rename'], spec['target']
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        try:
            token = state['tokens'][old]
            component_sets.edit(ctx, 'RENAME', token=token, name=new)
            assert set(component_sets.members(ctx, token)) == {obj}
        finally:
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        updated = check(obj, spec, False, renamed=True)
        for key in ('members', 'tokens'):
            state[key][new] = state[key].pop(old)
        assert updated == state, 'rename changed a token, membership or geometry'
        report['state'] = updated
    if stage in ('load', 'edit'):
        dest = root / ('baseline.blend' if stage == 'load' else 'edited.blend')
        assert not dest.exists()
        assert bpy.ops.wm.save_as_mainfile(filepath=str(dest), relative_remap=False) == {'FINISHED'}
    else:
        dest = Path(spec['new' if knife else 'changed'])
        assert dest.parent == root and not dest.exists()
        info = native_scene.save(ctx, dest, selected=True, patch=not knife)
        transfer(info, total if knife else 1)
        assert knife or (info['patched'] == 0 and not info.get('copied')), info
        assert check(obj, spec, knife, renamed=not knife) == state
    report.update(passed=True, sha256=digest(dest))
    dump(result, report)
    print('CUT_EXCHANGE_AXIS_OK', stage, flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if 'bpy' in sys.modules:
        work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
        assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
        os.chdir(work)
        sys.path.insert(0, str(SCRIPT.parent))
        blender(work)
    else:
        launch()
