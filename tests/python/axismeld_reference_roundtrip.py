# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two isolated processes for the synthetic LocalPanel reference fixture.

Keep wire, request, host reports, logs and scene files private to this test.
Only the summary contains no scene data or paths. --replay-read accepts a
previous load directory for diagnostics, never for a subsequent PATCH.
"""
import argparse
import hashlib
import json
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


def worker(stage, source, root, replay):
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
        assert bpy.ops.wm.save_as_mainfile(filepath=str(blend)) == {'FINISHED'}
    else:
        assert not replay
        assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
        obj, uid, stamp = inspect(ctx, source, read(wire))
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
            for name in ('wire.json', 'report.json'):
                assert previous['files'][name] == digest(root / 'load' / name)
        work = root / stage
        work.mkdir()
        cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage,
               str(source), str(root), str(replay) if replay else '-']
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
        assert sys.argv[-5] == '--'
        replay = None if sys.argv[-1] == '-' else Path(sys.argv[-1])
        worker(sys.argv[-4], Path(sys.argv[-3]), Path(sys.argv[-2]), replay)
    else:
        launch()
