# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate whole-object slots and source receipts on a one-to-many loose split."""
import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()

QUICK = {'Assembly': 'ab', 'CarrierOnly': 'a', 'GuideOnly': 'b'}
ISOLATE = {'Assembly': 'a', 'Reference': 'b'}


def signature(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and assertions required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--background', '--factory-startup', '--threads', '1', '--offline-mode',
           '--disable-autoexec', '--python-exit-code', '1', '--python', str(SCRIPT)]
    result = dict(passed=False, script=signature(SCRIPT), binary=signature(exe))
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=150))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2000:])
        trace = root / 'states.jsonl'
        rows = [json.loads(line) for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['steps'] = [r['stage'] for r in rows]
        result['failures'] = [r['stage'] for r in rows if r.get('failures')]
        blend = root / 'members.blend'
        if blend.exists():
            result['blend'] = signature(blend)
        result['passed'] = bool(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                                and 'blend' in result and not result['failures'] and result['steps'][-1:] == ['done']
                                and b'PARTITION_MEMBERS_OK' in data and b'Traceback' not in data
                                and data.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in data)
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def record(stage, **kwargs):
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(dict(stage=stage, **kwargs)), file=f)
    print(stage, kwargs.get('failures', []), flush=True)



def items(ids):
    return [dict(id=uid, domain='OBJECT', items=[]) for uid in sorted(ids)]


def wire(direct):
    def node(uid, name, count):
        verts = [[3*i+x, y, 0] for i in range(count) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        mesh = dict(vertices=verts, faces=[list(range(i, i+4)) for i in range(0, len(verts), 4)])
        return dict(id=uid, name=name, type='MESH', parent=None, mesh=mesh,
                    matrix=[float(i % 5 == 0) for i in range(16)])

    def group(role, name, ids):
        members = items(ids)
        return dict(id=sha256((role + name).encode()).hexdigest()[:32], name=name,
                    sourceName=name, sourceHash=direct.fingerprint(members), members=members)

    return dict(version=1, nodes=[node('a', 'Carrier', 4), node('b', 'Guide', 1)],
                fps=24, start=1, end=10, materials={}, quickSetsVersion=1, isolateSetsVersion=1,
                quickSets=[group('quick', k, v) for k, v in QUICK.items()],
                isolateSets=[group('isolate', k, v) for k, v in ISOLATE.items()])


def setup():
    assert set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    C.scene.unit_settings.system = 'NONE'
    SOURCE.write_bytes(b'//Maya ASCII 2026 scene\n// Synthetic receipt fixture only.\n')
    data = wire(direct)
    direct.validate(data)
    with patch.object(direct, 'read', return_value=(SOURCE, signature(SOURCE), data)):
        native_scene.load(C, SOURCE)
    a, b = (C.scene.objects[name] for name in ('Carrier', 'Guide'))
    manifest = getattr(a, origins.MANIFEST)
    assert manifest.startswith(origins.MANIFEST_PREFIX)
    catalog = json.loads(manifest[len(origins.MANIFEST_PREFIX):])
    assert len(catalog['sets']) == 5
    receipts = {}
    for key, obj in [('a', a), ('b', b)]:
        receipts[key] = obj[direct.TAG]
        tag = direct.source_tag(receipts[key])
        assert tag and tag['id'] == key and tag['source'] == str(SOURCE)
        assert tag['sha'] == signature(SOURCE) and tag['batch'] == catalog['batch']
        assert tag['quickSetManifest'] == direct.fingerprint(catalog)
        obj['fixture'] = key
        for prop in FIELDS:
            obj[prop] = 'artist-' + key + prop

    attr = a.data.attributes.new('PartId', 'INT', 'FACE')
    for i, slot in enumerate(attr.data):
        slot.value = i
    a.name, b.name = 'Panel', 'Panel.001'
    local = quick.edit(bpy.data, C.scene, 'CREATE', name='Reverse', members=(b, a))
    b.name = 'Anchor'
    for key, name, old in [('u', 'Carrier', a), ('v', 'Guide', b)]:
        fake = bpy.data.objects.new(name, bpy.data.meshes.new('Namesake'))
        C.scene.collection.objects.link(fake)
        fake['fixture'] = key
        for prop in FIELDS:
            fake[prop] = getattr(old, prop) or 'artist'
        assert fake.name == name
    C.view_layer.update()
    tokens = {(row['kind'], row['localName']): row['origin'] for row in catalog['sets']}
    tokens['OBJECT', 'Reverse'] = local
    return tokens, receipts, manifest


def inspect(stage, tokens, receipts, manifest):
    split = stage != 'before'
    objs = {}
    raw = {}
    for obj in C.scene.objects:
        role = obj['fixture']
        parts = [] if role != 'a' else [v.value for v in obj.data.attributes['PartId'].data]
        raw[obj.name] = dict(role=role, parts=parts, quick=getattr(obj, quick.TAGS),
                             isolate=getattr(obj, iso.TAGS), source=direct.TAG in obj,
                             anchor=bool(getattr(obj, origins.MANIFEST)))
    record(stage, objects=raw, sets=quick.rows(C.scene), bookmarks=iso.bookmarks(C.scene))
    for obj in C.scene.objects:
        row = raw[obj.name]
        role, parts = row['role'], row['parts']
        key = role
        if role == 'a':
            assert len(parts) == len(obj.data.polygons)
            if split:
                assert len(parts) == 1 and parts[0] in range(4)
                key = 'axyz'[parts[0]]
            else:
                assert parts == [0, 1, 2, 3]
        assert key not in objs
        objs[key] = obj
        assert not getattr(obj, groups.DIRECTORY) and not getattr(obj, faces.DIRECTORY)
        assert not any(attr.name.startswith('.axm_') for attr in obj.data.attributes)
        if key in receipts:
            assert obj[direct.TAG] == receipts[key]
        else:
            assert direct.TAG not in obj
        assert getattr(obj, origins.MANIFEST) == (manifest if key == 'a' else '')
        if role in 'ab':
            for prop in FIELDS:
                assert obj[prop] == 'artist-' + role + prop
    extra = 'xyz' if split else ''
    assert set(objs) == set('abuv' + extra)
    assert objs['u'].name == 'Carrier' and objs['v'].name == 'Guide'
    assert objs['a'].name == 'Panel' and objs['b'].name == 'Anchor'
    links = origins.object_links(C.scene)
    assert links == {t: t for (kind, name), t in tokens.items() if name != 'Reverse'}
    expected = {}
    tags = {k: [] for k in objs}
    bookmarks = {k: [] for k in objs}
    rows = quick.rows(C.scene)
    assert len(rows) == 4 and {r[1] for r in rows} == {*QUICK, 'Reverse'}
    for token, name, labels in rows:
        assert token == tokens['OBJECT', name]
        prior = 'ba' if name == 'Reverse' else QUICK[name]
        ids = prior + (extra if 'a' in prior else '')
        expected['OBJECT', name] = ids
        assert len(labels) == len(set(labels)) == len(ids) and None not in labels
        for i, key in enumerate(ids):
            tags[key].append(f'{token}:{i}')
        members = tuple(objs[k] for k in ids)
        assert quick.members(C.scene, token) == members, name
        assert quick.recall(C, token) == 0
        assert set(C.selected_objects) == set(members) and C.active_object == members[0]
    marks = iso.bookmarks(C.scene)
    assert len(marks) == 2 and {r[1] for r in marks} == set(ISOLATE)
    for token, name, count in marks:
        assert token == tokens['ISOLATE', name] and count == len(ISOLATE[name])
        ids = ISOLATE[name] + (extra if 'a' in ISOLATE[name] else '')
        expected['ISOLATE', name] = ids
        for key in ids:
            bookmarks[key].append(token)
    for key, obj in objs.items():
        assert sorted(raw[obj.name]['quick'].split()) == sorted(tags[key]), key
        assert sorted(raw[obj.name]['isolate'].split()) == sorted(bookmarks[key]), key
    captured = set_members.capture(C, {}, objs, full_scene=True)
    assert len(captured) == len(expected)
    assert {(b['kind'], g['name']): g['members'] for b, g in captured} == {
        k: items(v) for k, v in expected.items()}
    for binding, group in captured:
        token = tokens[binding['kind'], group['name']]
        assert binding['token'] == token and binding['origin'] == links.get(token, '')
    if split:
        warnings = []
        available = set_members.capture(C, {}, {k: objs[k] for k in 'ab'}, warnings=warnings)
        assert {(b['kind'], g['name']) for b, g in available} == {k for k, v in expected.items() if 'x' not in v}
        assert len(warnings) == 4 and {(w['kind'], w['name'], w['reason']) for w in warnings} == {
            (*k, 'PARTIAL') for k, v in expected.items() if 'x' in v}, warnings
    return raw, rows, marks


def run():
    assert __debug__ and bpy.app.background and C.mode == 'OBJECT'
    args = setup()
    inspect('before', *args)
    obj = C.scene.objects['Panel']
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert C.selected_objects == [obj] and C.mode == 'OBJECT'
    assert bpy.ops.mesh.separate(type='LOOSE') == {'FINISHED'}
    C.view_layer.update()
    assert C.mode == 'OBJECT' and C.scene.objects.get('Panel') == obj
    before = inspect('split', *args)
    path = ROOT / 'members.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    digest = signature(path)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert inspect('reopen', *args) == before
    assert signature(path) == digest and signature(SOURCE) == direct.source_tag(args[1]['a'])['sha']
    record('done', source=signature(SOURCE))
    print('PARTITION_MEMBERS_OK', flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    from axismeld import component_sets as groups, face_bookmarks as faces
    from axismeld import quick_sets as quick, set_origins as origins, view_isolation as iso
    from axismeld.exchange import direct, native_scene, set_members

    C = bpy.context
    ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    SOURCE = ROOT / 'synthetic.ma'
    FIELDS = (quick.TAGS, iso.TAGS, origins.MANIFEST, groups.DIRECTORY, faces.DIRECTORY)
    run()
