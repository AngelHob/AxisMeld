# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check source tag compatibility with a previous build, without launching a DCC worker."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


SCRIPT = Path(__file__).resolve()


def read(path):
    return json.loads(path.read_text('utf8'))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, data):
    with path.open('x', encoding='utf8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)


def rebuild(bpy, direct, root, inputs):
    from axismeld.exchange import native_scene as native
    from axismeld_instance_roundtrip import inspect
    from axismeld import quick_sets

    class Observed(Exception):
        pass

    for folder in inputs:
        report = read(folder / 'result.json')
        ext = report['format']
        assert report['passed'] and ext in ('ma', 'mb', 'max')
        source = folder / ('source.' + ext)
        assert digest(source) == report['files'][source.name]
        stages = report['stages']
        wires = {}
        for label in ('load', 'patch'):
            path = folder / stages[label]['work'] / 'wire.json'
            assert path.resolve().is_relative_to(folder) and digest(path) == stages[label]['wire']
            wires[label] = read(path)

        def replay(mode, src, target, work, payload):
            assert source == src and payload.parent == work
            if mode == 'READ':
                write(payload, wires['load'])
                return dict(objects=len(wires['load']['nodes']))
            assert mode == 'PATCH'
            assert read(payload) == wires['patch']
            raise Observed

        assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
        ctx = bpy.context
        ctx.preferences.use_preferences_save = False
        with patch.object(direct, '_job', replay), patch.object(direct, 'publish', side_effect=AssertionError):
            native.load(ctx, source)
            state = inspect(ctx, quick_sets, direct, source)
            f = root / ('linked-' + ext + '.blend')
            assert not f.exists() and bpy.ops.wm.save_as_mainfile(filepath=str(f)) == {'FINISHED'}
            assert bpy.ops.wm.open_mainfile(filepath=str(f), load_ui=False, use_scripts=False) == {'FINISHED'}
            assert inspect(ctx, quick_sets, direct, source) == state
            obj, peer, copy = [ctx.scene.objects[k] for k in ('PanelA', 'PanelB', 'PanelCopy')]
            for item in ctx.scene.objects:
                item.select_set(item == obj)
            ctx.view_layer.objects.active = obj
            out = root / ('forbidden.' + ext)
            obj.name = 'PanelReview'
            try:
                native.save(ctx, out, selected=True, patch=True)
            except Observed:
                pass
            else:
                raise AssertionError('Expected the same patch as the independent native run')
            with patch.object(direct, '_job', side_effect=AssertionError):
                for item, replacement in ((peer, copy.data), (copy, obj.data)):
                    original, item.data = item.data, replacement
                    try:
                        try:
                            native.save(ctx, out, selected=True, patch=True)
                        except ValueError as error:
                            assert '网格实例关系已改变' in str(error)
                        else:
                            raise AssertionError('Missing split or merge protection')
                    finally:
                        item.data = original
            assert not out.exists()
        print('REPLAY_OK', ext, digest(f), flush=True)


def old_exports(bpy, direct, root, inputs):
    path = root / 'linked-ma.blend'
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    ctx = bpy.context
    ctx.preferences.use_preferences_save = False
    objects = list(ctx.scene.objects)
    assert len(objects) == 6
    signatures = []
    for obj in objects:
        assert direct.is_source_tag(obj[direct.TAG]), obj.name
        tag = json.loads(obj[direct.TAG])
        signatures.extend((tag['batch'], tag['members'], tag['sha'], tag['quickSetManifest']))
    assert ctx.scene.objects['PanelA'].data == ctx.scene.objects['PanelB'].data
    assert ctx.scene.objects['PanelCopy'].data != ctx.scene.objects['PanelA'].data
    for obj in objects:
        obj.select_set(True)
    # A real user property with the same key must survive both exporters.
    sentinel = 'artist-authored-source-note'
    obj = bpy.data.objects.new('PlainProperty', ctx.scene.objects['PanelCopy'].data.copy())
    ctx.scene.collection.objects.link(obj)
    obj[direct.TAG] = sentinel
    obj.select_set(True)
    ctx.view_layer.update()
    saved = {}
    for ext in ('glb', 'fbx'):
        out = root / ('share.' + ext)
        assert not out.exists()
        if ext == 'fbx':
            result = bpy.ops.export_scene.fbx(filepath=str(out), use_selection=True, object_types={'MESH'},
                                              use_custom_props=True, bake_anim=False)
        else:
            result = bpy.ops.export_scene.gltf(filepath=str(out), export_format='GLB', use_selection=True,
                                              export_attributes=True, export_extras=True)
        assert result == {'FINISHED'}
        content = out.read_bytes()
        assert sentinel.encode() in content and direct.TAG.encode() in content
        assert all(t.encode() not in content for t in signatures + ['source.ma'])
        assert all(name.encode() in content for name in ('PanelA', 'PanelB', 'PanelCopy'))
        if ext == 'glb':
            doc = json.loads(content[20:20 + int.from_bytes(content[12:16], 'little')])
            tagged = {n['name']: n['extras'][direct.TAG] for n in doc['nodes']
                      if direct.TAG in n.get('extras', {})}
            assert tagged == {'PlainProperty': sentinel}
        saved[ext] = digest(out)
    print('EXPORT_PROTECTION_OK', saved, flush=True)
    write(root / 'exports.json', saved)


def worker(stage):
    import bpy
    from axismeld.exchange import direct
    sys.path.insert(0, str(SCRIPT.parent))
    directory = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(directory)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(directory)
    root = directory.parent
    inputs = [Path(p).resolve(strict=True) for p in read(root / 'inputs.json')]
    {'rebuild': rebuild, 'export': old_exports}[stage](bpy, direct, root, inputs)


def main():
    sys.path.insert(0, str(SCRIPT.parent))
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seed', type=Path, nargs='+', required=True, help='Passed instance round trips, ma required')
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    write(root / 'inputs.json', [str(p.resolve(strict=True)) for p in args.seed])
    proof = {}
    for stage, exe in (('rebuild', args.blender), ('export', args.previous)):
        work = root / stage
        work.mkdir()
        exe = exe.resolve(strict=True)
        cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
        log = work / 'events.log'
        with log.open('xb') as stream:
            rc = subprocess.run(cmd, cwd=work, env=isolated_environment(work), stdout=stream,
                                stderr=subprocess.STDOUT, timeout=150)
        raw = log.read_bytes()
        sys.stdout.buffer.write(raw[-1600:])
        assert not rc.returncode and b'Traceback' not in raw
        if stage == 'rebuild':
            assert raw.count(b'REPLAY_OK') == len(args.seed)
        else:
            assert b'EXPORT_PROTECTION_OK' in raw
        proof[stage] = dict(direct=digest(exe.parent / '5.4/scripts/modules/axismeld/exchange/direct.py'),
                            log=digest(log))
    assert proof['rebuild']['direct'] != proof['export']['direct']
    write(root / 'result.json', dict(passed=True, proof=proof, exports=read(root / 'exports.json')))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if 'bpy' in sys.modules:
        worker(sys.argv[-1])
    else:
        main()
