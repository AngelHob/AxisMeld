# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""M155: Check runtime ownership on live and reconstructed BMesh evidence."""
import argparse
from array import array
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
CASES = ('directories', 'native', 'replace', 'replace-user', 'same-update', 'rename', 'copy-from', 'reenter')
TOP = sorted((x, y, 1) for x in (-1, 1) for y in (-1, 1))
TARGETS = {'corner': (0, TOP[:1]), 'rim': (1, [TOP[0], TOP[2]]), 'cap': (2, TOP)}


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--plain', action='store_true', help='Only test ordinary BMesh layers, including stock Blender')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows and assertions required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent) and not args.output.is_symlink()
    root.mkdir(parents=True, exist_ok=False)
    result = dict(passed=False, binary=digest(exe), script=digest(SCRIPT))
    try:
        env = isolated_environment(root)
        if args.plain:
            env['AXISMELD_PLAIN_COPY'] = '1'
        log = root/'events.log'
        command = [str(exe), '--background', '--threads', '1', '--factory-startup', '--offline-mode',
                   '--disable-autoexec', '--python-exit-code', '1', '--python', str(SCRIPT)]
        result.update(run_private(command, env, log, timeout=240))
        raw = log.read_bytes()
        sys.stdout.buffer.write(raw[-1800:])
        trace = root/'states.jsonl'
        rows = [json.loads(line) for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['errors'] = [r for r in rows if r['step'] == 'exception']
        result['checks'] = [r['case'] for r in rows if r['step'] == 'checked']
        expected = ['ordinary-copy'] if args.plain else list(CASES)
        result['passed'] = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
                            and not result['errors'] and result['checks'] == expected
                            and rows[-1]['step'] == ('checked' if args.plain else 'reopened') and b'M155_OK' in raw
                            and raw.rstrip().endswith(b'Blender quit')
                            and not any(k in raw for k in (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed:')))
    except Exception:
        result['exception'] = traceback.format_exc()
        raise
    finally:
        (root/'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def record(step, **fields):
    if step == 'exception':
        ERRORS.append(CURRENT)
    with (ROOT/'states.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(dict(step=step, case=CURRENT, **fields)), file=out, flush=True)
        os.fsync(out.fileno())
    print('M155', CURRENT, step, flush=True)


def enter(obj):
    assert C.mode == 'OBJECT'
    for old in list(C.selected_objects):
        old.select_set(False)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert tuple(C.objects_in_mode) == (obj,)


def leave():
    if C.mode == 'EDIT_MESH':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def layers(suffix):
    bm = mesh()
    seq = {'p': bm.verts, 'e': bm.edges, 'f': bm.faces, 'w': bm.faces}[suffix]
    return seq, (seq.layers.float_vector if suffix == 'p' else seq.layers.int)


def catalog():
    bm = mesh()
    return sorted(k for store in (bm.verts.layers.float_vector, bm.edges.layers.int, bm.faces.layers.int)
                  for k in store.keys() if k.startswith('.axm_'))


def refs():
    obj = C.edit_object
    return groups._references(groups._read(obj) + groups._read(obj, directory=groups.FACE_DIRECTORY))


def values(key):
    seq, store = layers(key[-1])
    layer = store[key]
    if key.endswith('_p'):
        return [tuple(e[layer]) for e in seq]
    return [e[layer] for e in seq]


def fingerprint(key):
    data = values(key)
    if key.endswith('_p'):
        data = array('f', (x for xyz in data for x in xyz))
    else:
        data = array('i', data)
    return sha256(data).hexdigest()


def audit(step, internal, user):
    keys = set(catalog())
    held = refs()
    flags = {n: mesh()._axm_layer_owned_v1(n) for n in sorted(keys)}
    hashes = {n: fingerprint(n) for n in sorted(keys)}
    explicit = {n: mesh()._axm_layer_user_v1(n) for n in sorted(keys)}
    record(step, flags=flags, explicit=explicit, values=hashes, referenced=sorted(held))
    assert all(explicit[n] is (n in user and CURRENT not in ('reenter', 'file')) for n in keys)
    assert held <= keys and keys == internal | user.keys(), (held, keys, internal, user.keys())
    assert all(flags[n] is (n in internal) for n in keys)
    assert all(hashes[n] == v for n, v in user.items())
    return hashes


def recreate(keys):
    expected = {}
    for key in sorted(keys):
        expected[key] = fingerprint(key)
        original = values(key)
        seq, store = layers(key[-1])
        store.remove(store[key])
        assert mesh()._axm_layer_owned_v1(key) is False
        layer = store.new(key)
        assert layer.name == key and mesh()._axm_layer_owned_v1(key) is False
        for elem, value in zip(seq, original, strict=True):
            elem[layer] = value
    groups._flush(C.edit_object.data)
    audit('recreated', set(), expected)
    return expected


def coords(item):
    vertices = [item] if isinstance(item, bmesh.types.BMVert) else item.verts
    return sorted(tuple(round(x, 5) for x in v.co) for v in vertices)


def pick(kind, predicate):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(i == kind for i in range(3))
    bm = mesh()
    for elem in (bm.verts, bm.edges, bm.faces)[kind]:
        if predicate(elem):
            elem.select_set(True)
    bm.select_flush_mode()
    groups._flush(C.edit_object.data)


def cube():
    assert bpy.ops.mesh.primitive_cube_add(size=2) == {'FINISHED'}
    obj = C.active_object
    obj.name = CURRENT
    enter(obj)
    assert callable(getattr(mesh(), '_axm_layer_owned_v1', None)), 'runtime ownership API missing'
    tokens = {}
    for label, (kind, target) in TARGETS.items():
        pick(kind, lambda e: coords(e) == target)
        tokens[label] = groups.edit(C, 'CREATE', name=label)
        audit('created-' + label, refs(), {})
    assert len(refs()) == 4 and {n[-1] for n in refs()} == set('pefw')
    return tokens


def recall(tokens, *, broken=False, duplicate=False):
    for label, token in tokens.items():
        try:
            missed = groups.recall(C, token)
        except groups.sets.SetError as exc:
            assert broken and str(exc) == 'TOPOLOGY', (label, exc)
        else:
            assert not broken and not missed
            kind, target = TARGETS[label]
            bm = mesh()
            actual = [coords(e) for e in (bm.verts, bm.edges, bm.faces)[kind] if e.select]
            want = [target] + ([[(x+3, y, z) for x, y, z in target]] if duplicate else [])
            assert sorted(actual) == sorted(want), (label, actual)


def release(tokens, user):
    for label, token in tokens.items():
        stored = {n: fingerprint(n) for n in refs()}
        groups.edit(C, 'DELETE', token=token)
        after = audit('deleted-' + label, refs() - user.keys(), user)
        assert all(stored[n] == after[n] for n in refs())
    assert not groups._read(C.edit_object)


def directories():
    tokens = cube()
    recall(tokens)
    pick(2, lambda f: coords(f) == TOP)
    mark = bookmarks.edit(C, 'CREATE', name='Independent')
    before = audit('bookmark', refs(), {})
    assert len(before) == 7
    release(tokens, {})
    assert len(refs()) == 3
    assert all(fingerprint(n) == before[n] for n in refs())
    bookmarks.edit(C, 'DELETE', token=mark)
    audit('last-release', set(), {})


def native():
    data = bpy.data.meshes.new('Large')
    data.vertices.add(100_000)
    data.update()
    obj = bpy.data.objects.new(CURRENT, data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    enter(obj)
    mesh().verts.index_update()
    pick(0, lambda v: v.index in (0, 99_999))
    token = groups.edit(C, 'CREATE', name='Ends')
    key, = refs()
    assert key.endswith('_p')
    audit('large', {key}, {})
    store = mesh().verts.layers.float_vector
    collision = store.new(key)
    assert collision.name != key and not mesh()._axm_layer_user_v1(key)
    store.remove(collision)
    ordinary = '.axm_' + '1' * 32 + '_p'
    assert mesh().verts.layers.float_vector.new(ordinary).name == ordinary
    user = {ordinary: fingerprint(ordinary)}
    audit('ordinary', {key}, user)
    release({'ends': token}, user)


def duplicate(user_layers):
    tokens = cube()
    previous = refs()
    pick(2, lambda f: coords(f) == TOP)
    assert bpy.ops.mesh.duplicate() == {'FINISHED'}
    assert bpy.ops.transform.translate(value=(3, 0, 0)) == {'FINISHED'}
    rows = groups._read(C.edit_object)
    storage = {t: r['storage'] for t, _, _, _, r in rows}
    assert set(storage) == set(tokens.values()) and all(t != k for t, k in storage.items())
    assert not previous.intersection(refs()) and len(mesh().verts) == 12
    record('rebuilt', mapping=storage)
    audit('duplicated', refs(), {})
    recall(tokens, duplicate=True)
    if user_layers:
        recreate(refs())
        recall(tokens, duplicate=True)
    pick(0, lambda v: tuple(v.co) in TOP)
    assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
    assert len(mesh().verts) == 8 and len(mesh().faces) == 2
    recall(tokens, broken=True)
    user = {n: fingerprint(n) for n in refs()} if user_layers else {}
    audit('original-deleted', refs() - user.keys(), user)
    release(tokens, user)


def same_update():
    tokens = cube()
    user = recreate(refs())
    recall(tokens)
    pick(2, lambda f: all(v.co.z == -1 for v in f.verts))
    old = tokens['cap']
    tokens['cap'] = groups.edit(C, 'UPDATE', token=old)
    assert tokens['cap'] != old
    audit('updated', refs() - user.keys(), user)
    assert not groups.recall(C, tokens['cap'])
    assert [coords(f) for f in mesh().faces if f.select] == [[(x, y, -1) for x, y, _ in TOP]]
    release(tokens, user)


def renamed():
    tokens = cube()
    key = next(k for k in refs() if k.endswith('_p'))
    alternate = '.axm_' + 'b' * 32 + '_p'
    original = fingerprint(key)
    attrs = C.edit_object.data.attributes
    attrs[key].name = alternate
    assert alternate in catalog() and key not in catalog()
    assert mesh()._axm_layer_owned_v1(alternate) is False
    assert mesh()._axm_layer_owned_v1(key) is False and fingerprint(alternate) == original
    attrs[alternate].name = key
    user = {key: original}
    audit('renamed-back', refs() - user.keys(), user)
    # The RNA path allocates the new layer through BKE, bypassing BMLayerCollection.new.
    face = next(n for n in refs() if n.endswith('_f'))
    prior = values(face)
    user[face] = fingerprint(face)
    attrs.remove(attrs[face])
    assert attrs.new(name=face, type='INT', domain='FACE').name == face
    bm = mesh()
    marker = bm.faces.layers.int[face]
    for item, value in zip(bm.faces, prior, strict=True):
        item[marker] = value
    audit('recreated-rna', refs() - user.keys(), user)
    recall(tokens)
    release(tokens, user)


def ordinary_copy():
    assert bpy.app.background and __debug__ and bpy.app.factory_startup and not bpy.app.online_access
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    for path in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(path).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = False
    record('begin', version=bpy.app.version_string, build=bpy.app.build_hash.decode('ascii'))
    bm, other = bmesh.new(), bmesh.new()
    try:
        bmesh.ops.create_cube(bm, size=1)
        for seq, vector in ((bm.faces, False), (bm.edges, False), (bm.verts, True)):
            store = seq.layers.float_vector if vector else seq.layers.int
            store.new('Source')
            store.new('Target')
            src, dst = store['Source'], store['Target']

            def read(layer):
                return [tuple(e[layer]) if vector else e[layer] for e in seq]

            for i, elem in enumerate(seq, 1):
                elem[src] = (i, -i, 2 * i) if vector else i * 71
            values = read(src)
            assert values != read(dst)
            assert dst.copy_from(src) is None and read(dst) == read(src) == values
            assert dst.copy_from(dst) is None and read(dst) == values
        faces = bm.faces.layers.int
        fresh = bm.faces.layers.float.new('Float')
        foreign = other.faces.layers.int.new('Other')
        old = faces.new('Temp')
        faces.remove(old)
        target = faces['Target']
        baseline = [f[target] for f in bm.faces]
        for item, failure in ((foreign, ValueError), (bm.edges.layers.int['Source'], ValueError),
                              (fresh, ValueError), (42, TypeError), (old, RuntimeError)):
            try:
                target.copy_from(item)
            except failure:
                pass
            else:
                raise AssertionError(failure)
            assert [f[target] for f in bm.faces] == baseline
    finally:
        other.free()
        bm.free()
    record('checked')
    print('M155_OK', flush=True)


def copy_from():
    cube()
    target = next(n for n in refs() if n.endswith('_f'))
    source = next(n for n in refs() if n.endswith('_w'))
    original = fingerprint(source)
    assert fingerprint(target) != original
    layers_int = mesh().faces.layers.int
    layers_int[target].copy_from(layers_int[target])
    assert mesh()._axm_layer_owned_v1(target) and not mesh()._axm_layer_user_v1(target)
    layers_int[target].copy_from(layers_int[source])
    audit('copied', refs() - {target}, {target: original})
    assert fingerprint(source) == original


def reenter():
    tokens = cube()
    data = audit('before-exit', refs(), {})
    old, obj = mesh(), C.edit_object
    key = next(iter(data))
    leave()
    assert not old.is_valid
    try:
        old._axm_layer_owned_v1(key)
    except ReferenceError:
        record('expired')
    else:
        raise AssertionError('expired edit BMesh accepted')
    enter(obj)
    audit('returned', set(), data)
    recall(tokens)
    audit('returned-read', set(), data)
    return tokens, data


def run():
    global CURRENT
    assert __debug__ and bpy.app.background and bpy.app.factory_startup
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert not bpy.app.online_access and not bpy.data.filepath and not C.preferences.filepaths.use_scripts_auto_execute
    for p in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(p).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = C.preferences.edit.use_global_undo = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    runtime = Path(bpy.app.binary_path).resolve().parent
    modules = (groups, groups.component_cleanup, groups.evidence, groups.tracking, bookmarks)
    assert all(Path(m.__file__).resolve(strict=True).is_relative_to(runtime) for m in modules)
    record('start', modules={m.__name__: digest(Path(m.__file__)) for m in modules})
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    actions = (directories, native, lambda: duplicate(False), lambda: duplicate(True),
               same_update, renamed, copy_from, reenter)
    saved = None
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
        for CURRENT, action in zip(CASES, actions, strict=True):
            record('begin')
            try:
                result = action()
                if CURRENT == 'reenter':
                    saved = result
                record('checked')
            except Exception:
                record('exception', detail=traceback.format_exc())
            finally:
                leave()
    CURRENT = 'file'
    assert saved is not None
    path = ROOT/'live.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    checksum = digest(path)
    record('saved', sha256=checksum)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert Path(bpy.data.filepath).resolve() == path and digest(path) == checksum
    tokens, data = saved
    enter(C.scene.objects['reenter'])
    audit('reopened-before-recall', set(), data)
    recall(tokens)
    audit('reopened', set(), data)
    leave()
    assert not ERRORS, ERRORS
    print('M155_OK', flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    C, ROOT = bpy.context, Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    CURRENT, ERRORS = 'startup', []
    try:
        if os.environ.get('AXISMELD_PLAIN_COPY') == '1':
            CURRENT = 'ordinary-copy'
            ordinary_copy()
        else:
            from axismeld import component_sets as groups, face_bookmarks as bookmarks
            run()
    except Exception:
        record('exception', detail=traceback.format_exc())
        raise
