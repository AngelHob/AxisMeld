# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check identity and isolation of imported sets across edits and export."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cmd = [args.blender.resolve(strict=True), '--background', '--factory-startup', '--offline-mode',
           '--disable-autoexec', '--threads', '1', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    with log.open('xb') as stream:
        proc = subprocess.run(cmd, env=isolated_environment(root), cwd=root, stdout=stream,
                              stderr=subprocess.STDOUT, timeout=120)
    data = log.read_bytes()
    if proc.returncode or b'SET_ORIGINS_OK' not in data or b'Traceback' in data:
        sys.stdout.buffer.write(data[-2000:])
        raise SystemExit(1)
    print((root / 'result.json').read_text(encoding='utf8'))


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import component_sets as components, quick_sets as quick
from axismeld import set_management as sets, set_origins as origins
from axismeld.exchange import direct, native_scene, set_bindings

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False

scene = C.scene
cases = []
failures = []


def check(condition, label):
    if not condition:
        failures.append(label)
        print('FAIL', label, flush=True)


def passed(case):
    cases.append(case)
    print('PASS', case, flush=True)


def member(uid, *items):
    return dict(id=uid, domain='POINT' if items else 'OBJECT', items=list(items))


def group(name, *members):
    return dict(id=hashlib.sha256(name.encode()).hexdigest()[:32], name=name, sourceName=name,
                sourceHash=direct.fingerprint(members), members=list(members))


objects = group('OriginalObjects', member('a'), member('b'))
points = group('OriginalPoints', member('a', 1), member('b', 0))
nodes = [dict(id=k, name='Source_' + k, type='MESH', parent=None, matrix=[float(i % 5 == 0) for i in range(16)],
              mesh=dict(vertices=[[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], faces=[[0, 1, 2, 3]]))
         for k in 'ab']
payload = dict(version=1, nodes=nodes, fps=24, start=1, end=10, quickSetsVersion=1, quickSets=[objects, points])


def load():
    direct.validate(payload)
    path = ROOT / 'synthetic.ma'
    with patch.object(direct, 'read', return_value=(path, 'a' * 64, deepcopy(payload))):
        return native_scene.load(C, path)


def state():
    return (getattr(scene, quick.SETS), getattr(scene, origins.OBJECT_LINKS), deepcopy(quick._known),
            C.object, set(C.selected_objects), set(bpy.data.meshes),
            {o: (getattr(o, quick.TAGS), getattr(o, components.DIRECTORY), getattr(o, origins.MANIFEST),
                 dict(o.items())) for o in bpy.data.objects}, dict(scene.items()))


def failed(fn):
    before = state()
    try:
        fn()
    except RuntimeError as exc:
        assert str(exc) == 'injected'
    else:
        raise AssertionError('Failure hook missed')
    assert state() == before


def capture(selection='ab', expected=0, reason='', binding=None):
    data = dict(nodes=deepcopy(nodes))
    before = state()
    count = set_bindings.capture(C, data, mapping, source=source if binding is None else binding,
                                 selected=set(selection))
    assert state() == before
    print('capture', selection, count, data.get('warnings', []), flush=True)
    assert count == expected == len(data.get('quickSets', [])), (count, expected, data.get('quickSets'))
    if reason:
        assert any(reason in w for w in data.get('warnings', [])), data
    if not expected:
        assert not {'quickSets', 'quickSetsVersion', 'quickSetMeshes'}.intersection(data)
    return data


def edit(action, token='', name='', owner=None):
    import bmesh
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        C.tool_settings.mesh_select_mode = (True, False, False)
        bpy.ops.mesh.select_all(action='DESELECT')
        mesh = (owner or a).data
        bm = bmesh.from_edit_mesh(mesh)
        bm.verts.ensure_lookup_table()
        bm.verts[3 if owner else 2].select_set(True)
        bmesh.update_edit_mesh(mesh)
        return components.edit(C, action, token=token, name=name)
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')


quick.edit(bpy.data, scene, 'CREATE', name='LocalOnly', members=[C.object])
with patch.object(native_scene, '_capture', side_effect=RuntimeError('injected')):
    failed(load)
passed('late import rollback')
assert load()['quick_sets'] == 2
mapping = {native_scene._binding(o)['id']: o for o in C.selected_objects}
a, b = mapping['a'], mapping['b']
source = native_scene._binding(a)
old, = origins.object_links(scene)
point = components._read(a)[0][0]
assert origins.object_links(scene) == {old: old}
assert components._read(b)[0][4]['origin'] == components._read(a)[0][4]['origin'] == point
assert not capture().get('warnings')
passed('unchanged source')


def update():
    return quick.edit(bpy.data, scene, 'UPDATE', token=old, members=[a])


write = sets._write


def fail_last(owner, key, value):
    if key == quick.SETS:
        assert old not in origins.object_links(scene)
        raise RuntimeError('injected')
    write(owner, key, value)


with patch.object(sets, '_write', side_effect=fail_last):
    failed(update)
passed('object edit rollback')


def export(label, private):
    for obj in (a, b):
        obj.update_tag()
    C.view_layer.update()
    before = state()
    for fmt in ('glb', 'fbx'):
        path = ROOT / (label + '.' + fmt)
        errors = len(failures)
        if fmt == 'fbx':
            result = bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={'MESH'},
                                              use_custom_props=True, bake_anim=False)
        else:
            result = bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB', use_selection=True,
                                               export_attributes=True, export_extras=True)
        assert result == {'FINISHED'}
        data = path.read_bytes()
        assert all(s.encode() not in data for s in (old, point, objects['name'], points['name'], '.axm_'))
        if private:
            leaks = [m for m in ('synthetic.ma', source['batch'], source['quickSetManifest']) if m.encode() in data]
            check(not leaks, path.name + ' leaked binding')
        elif fmt == 'fbx':
            check(all(o[direct.TAG].encode() in data for o in (a, b)), path.name + ' lost user source')
        check(a[origins.MANIFEST].encode() in data, path.name + ' lost user manifest')
        if fmt == 'glb':
            doc = json.loads(data[20:20 + int.from_bytes(data[12:16], 'little')])
            node, = [n for n in doc['nodes'] if n['name'] == a.name]
            for obj in (a, b):
                extras, = [n.get('extras', {}) for n in doc['nodes'] if n['name'] == obj.name]
                if private:
                    check(direct.TAG not in extras, path.name + ' source key ' + obj.name)
                else:
                    assert extras[direct.TAG] == obj[direct.TAG]
            assert node['extras'][origins.MANIFEST] == a[origins.MANIFEST]
            assert doc['scenes'][0]['extras'][origins.OBJECT_LINKS] == scene[origins.OBJECT_LINKS]
        assert state() == before
        if len(failures) == errors:
            passed(path.name)


current = update()
assert old != current and origins.object_links(scene) == {current: old}
assert quick.edit(bpy.data, scene, 'RENAME', token=current, name='RevisedObjects') == current
new = edit('UPDATE', point)
assert point != new and components._read(a)[0][4]['origin'] == point and not components._read(b)
edit('RENAME', new, 'RevisedPoints')
for selected in 'ab':
    capture(selected, reason='PARTIAL_SELECTION')
data = capture(expected=2)
assert set(data['quickSetMeshes']) == {'a'}
assert {g['id']: g for g in data['quickSets']} == {
    objects['id']: dict(objects, name='RevisedObjects', members=[member('a')]),
    points['id']: dict(points, name='RevisedPoints', members=[member('a', 2)])}
passed('rename, update, previous owners and wire identity')

anchor = getattr(a, origins.MANIFEST)
setattr(a, origins.MANIFEST, anchor.replace('OriginalPoints', 'FakePoints'))
assert capture().get('warnings')
setattr(a, origins.MANIFEST, anchor)
capture(binding={'batch': source['batch']})
passed('hash mismatch and legacy import')
raw = getattr(scene, origins.OBJECT_LINKS)
for bad in ('AMQO1:?', 'AMQO1:' + json.dumps([[current, old], ['f' * 32, old]])):
    setattr(scene, origins.OBJECT_LINKS, bad)
    assert capture(expected=1, reason='DATA')['quickSets'][0]['id'] == points['id']
setattr(scene, origins.OBJECT_LINKS, raw)
passed('damaged and duplicate object origins')
directory = getattr(a, components.DIRECTORY)
for wrong in ('?', 'f' * 32):
    setattr(a, components.DIRECTORY, directory.replace(point, wrong))
    assert capture(expected=1, reason='SOURCE_SET_RETAINED')['quickSets'][0]['id'] == objects['id']
setattr(a, components.DIRECTORY, directory)
passed('malformed and unknown component origins')

duplicate = edit('CREATE', name='Copy')
rows = components._read(a)
assert rows[1][0] == duplicate and 'origin' not in rows[1][4]
rows[1][4]['origin'] = point
setattr(a, components.DIRECTORY, components._encode(rows))
assert capture(expected=1, reason='AMBIGUOUS_ORIGIN')['quickSets'][0]['id'] == objects['id']
passed('duplicate component origins')
rows[1][3] = 2
setattr(a, components.DIRECTORY, components._encode(rows))
damaged = dict(nodes=deepcopy(nodes))
set_bindings.capture(C, damaged, mapping, source=source, selected=set('ab'))
label = 'duplicate component origin with a missing owner'
if [g['id'] for g in damaged.get('quickSets', [])] == [objects['id']]:
    passed(label)
else:
    check(False, label)
rows[1][3] = 1
del rows[1][4]['origin']
setattr(a, components.DIRECTORY, components._encode(rows))
edit('DELETE', duplicate)


def outside_mapping():
    clone = a.copy()
    clone.data = a.data.copy()
    # Copy only the component lineage. Duplicating the object tag would
    # independently and correctly invalidate the object group.
    clone.property_unset(quick.TAGS)
    clone.property_unset(origins.MANIFEST)
    del clone[direct.TAG]
    assert not getattr(clone, quick.TAGS)
    C.collection.objects.link(clone)
    C.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    clone.select_set(True)
    C.view_layer.objects.active = clone
    revision = edit('UPDATE', new, owner=clone)
    claims = components._read(clone)
    assert revision != new and claims[0][0] == revision and claims[0][4]['origin'] == point
    second = bpy.data.scenes.new('OtherScene')
    second.collection.objects.link(clone)
    C.collection.objects.unlink(clone)
    C.view_layer.update()
    a.select_set(True)
    b.select_set(True)
    C.view_layer.objects.active = a
    assert clone.name not in scene.objects and clone.name in second.objects
    for size in (1, 2):
        claims[0][3] = size
        setattr(clone, components.DIRECTORY, components._encode(claims))
        data = dict(nodes=deepcopy(nodes))
        set_bindings.capture(C, data, mapping, source=source, selected=set('ab'))
        label = 'other scene origin, declared owners ' + str(size)
        ids = [g['id'] for g in data.get('quickSets', [])]
        print(label, ids, data.get('warnings', []), flush=True)
        if ids == [objects['id']] and data.get('warnings') and 'quickSetMeshes' not in data:
            passed(label)
        else:
            check(False, label)
    mesh = clone.data
    bpy.data.objects.remove(clone, do_unlink=True)
    bpy.data.meshes.remove(mesh)
    bpy.data.scenes.remove(second)
    capture(expected=2)


outside_mapping()


def recreate():
    quick.edit(bpy.data, scene, 'DELETE', token=current)
    edit('DELETE', new)
    assert not origins.object_links(scene)
    capture(reason='SOURCE_SET_RETAINED')
    quick.edit(bpy.data, scene, 'CREATE', name=objects['name'], members=[a])
    edit('CREATE', name=points['name'])
    assert not origins.object_links(scene) and 'origin' not in components._read(a)[0][4]
    warnings = capture(reason='SOURCE_NAME_CONFLICT')['warnings']
    assert sum('SOURCE_NAME_CONFLICT' in w for w in warnings) == 2
    passed('delete and recreate with original names')


a[origins.MANIFEST] = 'AMQM1:ArtistManifest'
scene[origins.OBJECT_LINKS] = 'AMQO1:ArtistLinks'
originals = {obj: obj[direct.TAG] for obj in (a, b)}
export('current', True)
for obj in (a, b):
    legacy = native_scene._binding(obj)
    del legacy['quickSetManifest']
    obj[direct.TAG] = json.dumps(legacy)
export('legacy', True)
a[direct.TAG] = 'ArtistSource'
similar = native_scene._binding(b)
del similar['fields']['matrix']
b[direct.TAG] = json.dumps(similar)
export('user', False)
for obj, value in originals.items():
    obj[direct.TAG] = value
recreate()
(ROOT / 'result.json').write_text(json.dumps(dict(passed=cases, failed=failures), indent=2), encoding='utf8')
assert not failures, failures
print('SET_ORIGINS_OK', flush=True)
