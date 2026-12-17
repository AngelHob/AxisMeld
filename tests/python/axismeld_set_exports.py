# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check private selection metadata against same-name custom fields in actual exports."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cmd = [args.blender.resolve(strict=True), '--background', '--factory-startup', '--offline-mode',
           '--disable-autoexec', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    with log.open('xb') as stream:
        proc = subprocess.run(cmd, env=isolated_environment(root), cwd=root, stdout=stream,
                              stderr=subprocess.STDOUT, timeout=120)
    data = log.read_bytes()
    if proc.returncode or b'SET_EXPORTS_OK' not in data or b'Traceback' in data:
        sys.stdout.buffer.write(data[-2000:])
        raise SystemExit(1)
    print((root / 'result.json').read_text(encoding='utf8'))


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import component_sets as components, quick_sets as quick

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
obj, scene = C.object, C.scene
hidden = bpy.data.objects['Camera']
hidden.name = 'PrivateHiddenUnselected'
hidden.hide_set(True)
assert C.selected_objects == [obj]
user_token = 'ab' * 16
user_scene = {quick.SETS: json.dumps([1, [[user_token, 'ArtistSet', ['Cube']]]]), 'studio_scene': 'KeepScene'}
user_object = {quick.TAGS: user_token + ':0', components.DIRECTORY: 'AMCS1:[]', 'studio_obj': 'KeepObject'}
for owner, fields in ((obj, user_object), (scene, user_scene)):
    for key, value in fields.items():
        owner[key] = value
report = {}


def source():
    return (scene.axismeld_quick_sets, obj.axismeld_quick_members, hidden.axismeld_quick_members,
            obj.axismeld_component_sets, dict(obj.items()), dict(scene.items()), tuple(obj.data.attributes.keys()))


def export(label, markers):
    before = source()
    for fmt in ('fbx', 'glb'):
        path = ROOT / (label + '.' + fmt)
        if fmt == 'fbx':
            result = bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={'MESH'},
                                              use_custom_props=True, bake_anim=False)
        else:
            result = bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB', use_selection=True,
                                               export_attributes=True, export_extras=True)
        assert result == {'FINISHED'} and path.stat().st_size
        data = path.read_bytes()
        leaked = [m for m in markers if m.encode() in data]
        print('EXPORT', label, fmt, 'leaked', leaked, flush=True)
        assert not leaked and b'KeepObject' in data
        if fmt == 'glb':
            assert data[:4] == b'glTF' and data[16:20] == b'JSON'
            payload = json.loads(data[20:20 + int.from_bytes(data[12:16], 'little')])
            node, = payload['nodes']
            entry, = payload['scenes']
            assert node['name'] == obj.name
            assert node['extras'] == user_object, node['extras']
            assert entry['extras'] == user_scene, entry['extras']
        assert before == source(), 'Export changed selection metadata or user fields'
        report[path.name] = hashlib.sha256(data).hexdigest()


export('user-only', [hidden.name, '.axm_'])
tokens = [quick.edit(bpy.data, scene, 'CREATE', name='PrivateObjects', members=[obj, hidden]),
          quick.edit(bpy.data, scene, 'CREATE', name='PrivateSecond', members=[obj])]
assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
tokens.append(components.edit(C, 'CREATE', name='PrivateFaces'))
tokens.append(components.edit(C, 'CREATE', name='PrivateShared'))
assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
assert [row[4]['version'] for row in components._read(obj)] == [1, 2]
assert all(t in obj.axismeld_quick_members for t in tokens[:2])
assert hidden.name in scene.axismeld_quick_sets
markers = [hidden.name, 'PrivateObjects', 'PrivateSecond', 'PrivateFaces', 'PrivateShared', '.axm_', *tokens]
export('current', markers)
version, records = json.loads(scene.axismeld_quick_sets)
assert version == 2
scene.axismeld_quick_sets = json.dumps([1, records], indent=2)
assert len(quick.rows(scene)) == 2
export('legacy', markers)
records[0][2][1] = None
scene.axismeld_quick_sets = json.dumps([2, records])
assert len(quick.rows(scene)) == 2
export('unresolved', markers)
from io_scene_gltf2.blender.com import extras
report['extras.py'] = hashlib.sha256(Path(extras.__file__).read_bytes()).hexdigest()
(ROOT / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
print('SET_EXPORTS_OK', flush=True)
