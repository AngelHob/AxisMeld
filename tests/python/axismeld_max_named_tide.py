# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A legacy Tide07 no-sets import and a current native Max guest project.

Use only explicitly trusted test files from the direct-scene Tide07 frame 94 fixture.
The old blend must still point at the supplied original .max. No source is saved.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

SCRIPT = Path(__file__).resolve()
NAMES = ('All parts', '左舷 "甲组"', 'Detail bolts')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text('utf8'))


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2), 'utf8')


def geometry(obj):
    mesh = obj.data
    digest = hashlib.sha256()
    uv = mesh.uv_layers.active
    assert uv and len(uv.data) == len(mesh.loops) and mesh.materials
    for row in obj.matrix_world:
        digest.update(struct.pack('<4f', *row))
    for v in mesh.vertices:
        digest.update(struct.pack('<3f', *v.co))
    for corner in mesh.corner_normals:
        digest.update(struct.pack('<3f', *corner.vector))
    for f in mesh.polygons:
        digest.update(struct.pack('<3I', f.loop_start, f.loop_total, f.material_index))
    for loop, tex in zip(mesh.loops, uv.data):
        digest.update(struct.pack('<I2f', loop.vertex_index, *tex.uv))
    return dict(name=obj.name, verts=len(mesh.vertices), polygons=len(mesh.polygons), uv=len(uv.data),
                slots=[m.name if m else None for m in mesh.materials], sha=digest.hexdigest())


def run(stage):
    import bpy
    from axismeld import quick_sets as quick
    from axismeld.exchange import native_scene as scene

    work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert stage == work.name and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(work)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(work)
    root = work.parent
    source, legacy = [Path(s) for s in load(root / 'inputs.json')]
    C = bpy.context
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.preferences.view.language = 'zh_HANS'
    target = root / 'named.max'
    if stage == 'legacy':
        assert bpy.ops.wm.open_mainfile(filepath=str(legacy), load_ui=False, use_scripts=False) == {'FINISHED'}
    else:
        current = source if stage == 'create' else target
        assert bpy.ops.import_scene.axismeld_import_max(filepath=str(current), trusted=True, transfer='NATIVE') == {'FINISHED'}
    C.view_layer.update()
    objs = {scene._binding(o)['id']: o for o in C.scene.objects}
    assert len(objs) == len(C.scene.objects) == 170 and all(o.type == 'MESH' for o in objs.values())
    assert {Path(scene._binding(o)['source']) for o in objs.values()} == {target if stage == 'audit' else source}
    assert all(('quickSetManifest' in scene._binding(o)) == (stage != 'legacy') for o in objs.values())
    handles = sorted(objs, key=int)
    spec = dict(zip(NAMES, (handles, handles[::3], handles[2:19:2])))
    if stage == 'legacy':
        assert not quick.rows(C.scene)
        quick.edit(bpy.data, C.scene, 'CREATE', name=NAMES[0], members=list(objs.values()))
        path = root / 'preserved.max'
        info = scene.save(C, path, selected=False, patch=True)
        dump(work / 'copy.json', info)
        assert info.get('copied') and not info['patched'] and not info['quick_sets']
        assert sha(path) == sha(source) and any('SOURCE_UNTRACKED' in w for w in info['warnings'])
        return
    report = dict(meshes={uid: geometry(obj) for uid, obj in objs.items()},
                  colors={m.name: list(m.diffuse_color) for m in bpy.data.materials if m.users},
                  images=sorted((img.name, list(img.size)) for img in bpy.data.images if img.source == 'FILE'))
    assert any(size == [2048, 620] for _, size in report['images'])
    if stage == 'create':
        assert not quick.rows(C.scene)
        for name, ids in spec.items():
            quick.edit(bpy.data, C.scene, 'CREATE', name=name, members=[objs[k] for k in ids])
        before = set(C.selected_objects), C.view_layer.objects.active
        assert bpy.ops.export_scene.axismeld_export_max(filepath=str(target), use_selection=False, transfer='PATCH',
                                           trusted=True) == {'FINISHED'}
        assert target.exists() and sha(target) != sha(source)
        assert (set(C.selected_objects), C.view_layer.objects.active) == before
    report['groups'] = {label: sorted((scene._binding(o)['id'] for o in quick.members(C.scene, token)), key=int)
                        for token, label, _ in quick.rows(C.scene)}
    dump(work / 'scene.json', report)
    assert report['groups'] == spec


def launch():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('blender', 'source', 'legacy', 'output'):
        parser.add_argument('--' + arg, required=True, type=Path)
    args = parser.parse_args()
    exe, source, legacy = [p.resolve(strict=True) for p in (args.blender, args.source, args.legacy)]
    root = args.output.resolve()
    assert source.suffix.lower() == '.max' and legacy.suffix.lower() == '.blend' and not root.is_relative_to(exe.parent)
    root.mkdir(parents=True)
    files = {str(p): sha(p) for p in (source, legacy)}
    dump(root / 'inputs.json', files)
    report = dict(passed=False, files=files, binary=sha(exe), script=sha(SCRIPT), stages={})
    dump(root / 'result.json', report)
    for stage in ('legacy', 'create', 'audit'):
        work = root / stage
        work.mkdir()
        start = time.monotonic()
        cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
        with (work / 'events.log').open('xb') as out:
            code = subprocess.run(cmd, env=isolated_environment(work), cwd=work, timeout=600,
                                  stdout=out, stderr=subprocess.STDOUT).returncode
        data = (work / 'events.log').read_bytes()
        report['stages'][stage] = dict(seconds=round(time.monotonic() - start, 2), code=code)
        dump(root / 'result.json', report)
        sys.stdout.buffer.write(data[-1100:])
        assert all(sha(Path(name)) == value for name, value in files.items())
        assert code == 0 and ('TIDE_STAGE_OK ' + stage).encode() in data and b'Traceback' not in data
        if stage == 'create':
            files[str(root / 'named.max')] = sha(root / 'named.max')
    original, returned = (load(root / stage / 'scene.json') for stage in ('create', 'audit'))
    assert original == returned
    report.update(passed=True, meshes=len(returned['meshes']),
                  sets={name: len(keys) for name, keys in returned['groups'].items()})
    dump(root / 'result.json', report)
    print('MAX_TIDE_OK', report['meshes'], report['sets'])


if not __debug__:
    raise SystemExit('Assertions required')
if 'bpy' in sys.modules:
    assert sys.argv[-2] == '--'
    run(sys.argv[-1])
    print('TIDE_STAGE_OK', sys.argv[-1], flush=True)
elif __name__ == '__main__':
    launch()
