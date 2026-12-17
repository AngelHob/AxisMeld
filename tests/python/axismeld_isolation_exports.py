# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify viewport bookmark privacy and matching user fields in actual GLB and FBX files."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment

    root = args.output.resolve()
    binary = args.blender.resolve(strict=True)
    assert not root.is_relative_to(binary.parent) and not args.output.is_symlink()
    root.mkdir(parents=True)
    cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
           '--threads', '2', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    with log.open('xb') as stream:
        result = subprocess.run(cmd, env=isolated_environment(root), cwd=root, stdout=stream,
                                stderr=subprocess.STDOUT, timeout=120)
    raw = log.read_bytes()
    sys.stdout.buffer.write(raw[-1700:])
    assert not result.returncode and b'ISOLATION_EXPORTS_OK' in raw and raw.rstrip().endswith(b'Blender quit')
    assert b'Traceback' not in raw and b'Not freed memory blocks' not in raw
    assert json.loads((root / 'result.json').read_text(encoding='utf8'))['passed']


if not __debug__:
    raise RuntimeError('Assertions required')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import time_bookmarks, view_bookmarks as views, view_isolation as isolation, viewport_presets as presets


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
CONFIG = Path(bpy.utils.user_resource('CONFIG')).resolve(strict=True)
assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert CONFIG.is_relative_to(ROOT) and Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
obj, scene = C.object, C.scene
assert C.selected_objects == [obj] and obj.type == 'MESH'
camera = bpy.data.objects['Camera']
camera.name = 'PrivateCameraUnselected'
camera.hide_set(True)

# Never consult the user's preset file. Exercise the same writer in this isolated profile.
preset_file = CONFIG / 'axismeld' / 'viewport_presets.json'
assert not preset_file.exists()
flags = {'mesh': True, 'camera': False}
profile = presets.edit(preset_file, flags, 'PrivateViewportFilter', '-')
assert presets.load(preset_file, flags)[0] == {profile: flags}
time_name = 'PrivateMarkerRange'
scene.timeline_markers.new(time_bookmarks.encode(time_name, 4), frame=10)
assert (10, 13, time_name) in time_bookmarks.intervals(scene)

# Populate actual Scene RNA without a viewport or any GUI operators.
view = getattr(scene, views.BOOKMARKS).add()
view.title = 'PrivateViewState'
view.token = 'e8' * 16
view.payload = json.dumps(views._validate([1, 'CAMERA', [3, 4, 5], [1, 0, 0, 0], 7, 50, 0, [0, 0], 0]))
view.camera = camera
isolation.edit(bpy.data, scene, 'CREATE', name='PrivateIsolationFirst', members=[obj, camera])
isolation.edit(bpy.data, scene, 'CREATE', name='PrivateIsolationSecond', members=[obj])
bookmarks = isolation.bookmarks(scene)
assert len(bookmarks) == 2
tokens = [row[0] for row in bookmarks]
assert set(getattr(obj, isolation.TAGS).split()) == set(tokens)
assert set(getattr(camera, isolation.TAGS).split()) == {tokens[0]}
assert {views.BOOKMARKS, isolation.BOOKMARKS} <= set(scene.bl_system_properties_get().keys())
assert isolation.TAGS in obj.bl_system_properties_get().keys()
private = [camera.name, view.title, view.token, profile, time_name, *tokens, *(row[1] for row in bookmarks)]

user = {
    isolation.TAGS: 'a9' * 16,
    isolation.BOOKMARKS: json.dumps({'version': 1, 'sets': [['a9' * 16, 'ArtistIsolation', 1]]}),
    views.BOOKMARKS: 'ArtistViewDirectory',
    'axismeld_time_bookmarks': time_bookmarks.encode('ArtistRange', 7),
    'axismeld_viewport_presets': 'ArtistVisibility',
}
report = dict(passed=False, exports={})


def snapshot():
    return (getattr(scene, isolation.BOOKMARKS), getattr(obj, isolation.TAGS), getattr(camera, isolation.TAGS),
            [(r.token, r.title, r.payload, r.camera) for r in getattr(scene, views.BOOKMARKS)],
            dict(scene.items()), dict(obj.items()), preset_file.read_bytes(), time_bookmarks.intervals(scene))


def fields(path, raw):
    if path.suffix == '.glb':
        assert raw[:4] == b'glTF' and raw[16:20] == b'JSON'
        data = json.loads(raw[20:20 + int.from_bytes(raw[12:16], 'little')])
        node, = data['nodes']
        entry, = data['scenes']
        assert node['name'] == obj.name
        return node.get('extras', {}), entry.get('extras', {})
    from io_scene_fbx import parse_fbx
    tree, _ = parse_fbx.parse(str(path))
    objects, = [e for e in tree.elems if e.id == b'Objects']
    model, = [e for e in objects.elems if e.id == b'Model' and e.props[2] == b'Mesh']
    result = {}
    for block in model.elems:
        if block.id == b'Properties70':
            for prop in block.elems:
                if prop.id == b'P' and prop.props[0].startswith(b'axismeld_'):
                    key = prop.props[0].decode()
                    assert key not in result
                    result[key] = prop.props[-1].decode()
    return result, None


def export(phase, expected):
    obj.update_tag()
    scene.update_tag()
    C.view_layer.update()
    before = snapshot()
    for fmt in ('glb', 'fbx'):
        path = ROOT / (phase + '.' + fmt)
        if fmt == 'glb':
            result = bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB', use_selection=True,
                                              export_extras=True, export_attributes=True)
        else:
            result = bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={'MESH'},
                                              use_custom_props=True, use_mesh_modifiers=False, bake_anim=False)
        assert result == {'FINISHED'} and path.stat().st_size
        raw = path.read_bytes()
        actual, scene_props = fields(path, raw)
        leaked = [value for value in private if value.encode('utf8') in raw]
        exact = actual == expected and (scene_props is None or scene_props == expected)
        report['exports'][path.name] = dict(sha256=hashlib.sha256(raw).hexdigest(), leaked=leaked,
                                           object=actual, scene=scene_props, exact=exact)
        print('ISOLATION_EXPORT', path.name, 'leaked', leaked, 'exact', exact, flush=True)
        assert before == snapshot(), 'Export changed the source'
        (ROOT / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')


export('private', {})
for owner in (scene, obj):
    for key, value in user.items():
        owner[key] = value
export('collision', user)
from io_scene_gltf2.blender.com import extras
from io_scene_fbx import export_fbx_bin
report['modules'] = {module.__name__: hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
                     for module in (extras, export_fbx_bin)}
report['passed'] = all(row['exact'] and not row['leaked'] for row in report['exports'].values())
(ROOT / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
assert report['passed'], report
print('ISOLATION_EXPORTS_OK', flush=True)
