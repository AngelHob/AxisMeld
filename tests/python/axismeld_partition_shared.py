# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Separate one shared mesh, preserving pre-existing linked and independent occurrences."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys

SCRIPT = Path(__file__).resolve()
OWNERS = ('source', 'linked', 'alias')
BASE = ('Source', 'Linked', 'Alias', 'Independent')


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--owner', choices=OWNERS, default='source')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    helper = (fixtures / 'axismeld_separate_groups.py').resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--background', '--factory-startup', '--threads', '1', '--disable-autoexec',
           '--offline-mode', '--python-exit-code', '1', '--python', str(SCRIPT), '--', str(helper), args.owner]
    report = dict(binary=digest(exe), script=digest(SCRIPT), helper=digest(helper), passed=False, owner=args.owner)
    try:
        report.update(run_private(cmd, isolated_environment(root), log, timeout=150))
        data = log.read_bytes()
        trace = root / 'states.jsonl'
        rows = [json.loads(x) for x in trace.read_text('utf8').splitlines()] if trace.exists() else []
        stages = [row['stage'] for row in rows]
        errors = {row['stage']: row['errors'] for row in rows if row['errors']}
        passed = (report['returncode'] == report['foreground'] == 0 and report['samples'] > 0
                  and stages == ['original', 'split', 'reopen'] and not errors and b'SHARED_PARTITION_DONE' in data
                  and b'Traceback' not in data and b'Not freed memory blocks' not in data
                  and data.rstrip().endswith(b'Blender quit'))
        report.update(stages=stages, errors=errors, passed=passed)
        sys.stdout.buffer.write(data[-2400:])
    finally:
        (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    if not report['passed']:
        raise SystemExit(1)


def duplicate(source, name, linked):
    for obj in C.scene.objects:
        obj.select_set(obj == source)
    C.view_layer.objects.active = source
    assert bpy.ops.object.duplicate('EXEC_DEFAULT', False, linked=linked) == {'FINISHED'}
    assert C.object != source and (C.object.data == source.data) == linked
    C.object.name = name


def setup():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Camera', 'Light', 'Cube'}
    for old in list(C.scene.objects):
        bpy.data.objects.remove(old, do_unlink=True)
    mesh = bpy.data.meshes.new('Shared')
    mesh.from_pydata(fx.CORNERS[101] + fx.CORNERS[202], [], [(0, 1, 2, 3), (4, 5, 6, 7)])
    mesh.update()
    attr = mesh.attributes.new('ArtistFace', 'INT', 'FACE')
    for i, value in enumerate(fx.CORNERS):
        attr.data[i].value = value
    source = bpy.data.objects.new('Source', mesh)
    C.scene.collection.objects.link(source)
    C.view_layer.update()
    duplicate(source, 'Alias', True)
    fx.edit([source])
    tokens = {k: {} for k in ROLES}
    for name, ids in fx.MEMBERS.items():
        fx.choose(ids)
        for k, role in ROLES.items():
            tokens[k][name] = role.edit(C, 'CREATE', name=name)
    assert len({token for row in tokens.values() for token in row.values()}) == 6
    fx.mode('OBJECT')
    duplicate(source, 'Independent', False)
    duplicate(source, 'Linked', True)
    return tokens


def mesh_state(obj):
    bm = bmesh.from_edit_mesh(obj.data)
    attr = bm.faces.layers.int['ArtistFace']
    faces = {}
    for f in bm.faces:
        points = [tuple(v.co) for v in f.verts]
        assert f[attr] not in faces and any(points[i:] + points[:i] == fx.CORNERS[f[attr]] for i in range(4))
        faces[f[attr]] = points
    assert len(bm.verts) == len(bm.edges) == 4 * len(faces)
    layers = {}
    for seq, store, cast in ((bm.verts, bm.verts.layers.float_vector, tuple),
                             (bm.edges, bm.edges.layers.int, int), (bm.faces, bm.faces.layers.int, int)):
        for key in store.keys():
            if key.startswith('.axm_'):
                layers[key] = [cast(e[store[key]]) for e in seq]
    return dict(faces=faces, layers=layers)


def wanted(name, split):
    if not split or name == 'Independent':
        return [101, 202]
    return [202] if name == 'Piece' else [101]


def members(names, ids, split):
    return {name: sorted(set(wanted(name, split)).intersection(ids)) for name in names
            if name != 'Alias' and set(wanted(name, split)).intersection(ids)}


def validate_occurrences(role, title, occurrences, previous, errors):
    # Linked/independent identities survive on their original objects. A wholly
    # transferred B keeps the original slot. Both has one additional occurrence.
    seen = set()
    for name, value in occurrences.items():
        canonical = name == 'Source' or (name == 'Piece' and title == 'B')
        if canonical:
            valid = value is None
        else:
            valid = set_management.valid_token(value) and value not in seen
            if previous is not None:
                if name == 'Piece':
                    valid &= value not in previous.values()
                else:
                    valid &= previous.get(name) == value
        if not valid:
            errors.append([role, title, name, 'copy', value])
        seen.add(value)


def inspect(stage, tokens, original=None, reference=None):
    split = original is not None
    names = BASE + (('Piece',) if split else ())
    objects = C.scene.objects
    errors = []
    assert set(objects.keys()) == set(names)
    source = objects['Source'].data
    assert source == objects['Linked'].data == objects['Alias'].data
    assert source.users == 3 and len({o.data for o in objects}) == (3 if split else 2)

    def raw():
        return {name: {k: getattr(objects[name], role.DIRECTORY) for k, role in ROLES.items()} for name in names}

    texts = raw()
    physical, readings, required = {}, {}, {}
    identities = {k: {title: {} for title in fx.MEMBERS} for k in ROLES}
    for name in names:
        obj = objects[name]
        mesh_key = obj.data.name
        needed = required.setdefault(mesh_key, set())
        for k, role in ROLES.items():
            rows = quick._decode(texts[name][k], directory=role.DIRECTORY)
            expected = {title: tokens[k][title] for title, ids in fx.MEMBERS.items() if members([name], ids, split)}
            if {r[1]: r[0] for r in rows} != expected:
                errors.append([name, k, 'wrong directory'])
            for token, title, slot, total, record in rows:
                if (slot, total, record['domain']) != (0, 1, 'FACE'):
                    errors.append([name, k, title, 'slot/domain'])
                identities[k][title][name] = record.get('copy')
                needed.update(quick.evidence.layers(token, record))
        fx.edit([obj])
        actual = physical[name] = mesh_state(obj)
        if sorted(actual['faces']) != wanted(name, split):
            errors.append([name, 'geometry'])
        fx.mode('OBJECT')
    for name in names:
        if physical[name]['layers'].keys() != required[objects[name].data.name]:
            errors.append([name, 'physical layers'])
    for k, groups in identities.items():
        for title, occurrences in groups.items():
            prev = original['identities'][k][title] if split else None
            validate_occurrences(k, title, occurrences, prev, errors)
    if split:
        for field, value in (('raw', texts), ('physical', physical)):
            if original[field]['Independent'] != value['Independent']:
                errors.append(['Independent', field, 'changed'])

    # One representative per physical mesh; never force two linked users into edit mode.
    batches = [(name,) for name in names]
    if split:
        batches.extend((representative, 'Independent', 'Piece') for representative in ('Source', 'Linked'))
    for batch in batches:
        fx.edit([objects[name] for name in batch])
        key = '+'.join(batch)
        found = readings[key] = fx.read_all(tokens)
        fx.mode('OBJECT')
        for k, groups in found.items():
            for title, result in groups.items():
                target = members(batch, fx.MEMBERS[title], split) or 'MISSING'
                if result != target:
                    errors.append([key, k, title, result, target])
    if raw() != texts:
        errors.append('read changed directories')
    state = dict(raw=texts, physical=physical, identities=identities, readings=readings)
    if reference is not None and state != reference:
        errors.append('changed after reopen')
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, owner=OWNER, tokens=tokens, errors=errors, **state)), file=stream)
    print(stage, errors, flush=True)
    if not split:
        assert not errors, 'Invalid duplicate fixture'
    return state


def run():
    assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert bpy.app.factory_startup and not C.preferences.filepaths.use_scripts_auto_execute and bookmarks.available()
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    for path in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(path).resolve().is_relative_to(ROOT)
    tokens = setup()
    original = inspect('original', tokens)
    fx.edit([C.scene.objects[OWNER.title()]])
    fx.choose([202])
    assert bpy.ops.mesh.separate(type='SELECTED') == {'FINISHED'}
    fx.mode('OBJECT')
    C.view_layer.update()
    piece, = set(C.scene.objects.keys()) - set(BASE)
    C.scene.objects[piece].name = 'Piece'
    state = inspect('split', tokens, original)
    path = ROOT / 'partition.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    signature = digest(path)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    inspect('reopen', tokens, original, state)
    assert digest(path) == signature
    print('SHARED_PARTITION_DONE', flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_sets as quick, face_bookmarks as bookmarks, set_management

    helper, OWNER = sys.argv[-2:]
    sys.path.insert(0, str(Path(helper).parent))
    import axismeld_separate_groups as fx

    assert Path(fx.__file__).resolve() == Path(helper) and OWNER in OWNERS
    C = bpy.context
    ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    ROLES = dict(quick=quick, bookmark=bookmarks)
    fx.C, fx.bpy, fx.bmesh = C, bpy, bmesh
    fx.ROLES, fx.set_management = ROLES, set_management
    run()
