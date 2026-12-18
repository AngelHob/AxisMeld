# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test same-name replacement during real component directory publication."""
import argparse
from array import array
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
import traceback
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()
STEPS = {
    'reopened-clean': ['created', 'reopened', 'write', 'committed', 'done'],
    'reopened-swap': ['created', 'reopened', 'write', 'replaced', 'committed', 'done'],
    'rollback': ['created', 'write', 'replaced', 'write', 'restored', 'done'],
    'no-borrow': ['created', 'replaced', 'validated', 'created-second', 'independent', 'done'],
}


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('all', *STEPS), default='all')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows and assertions required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent) and not args.output.is_symlink()
    root.mkdir(parents=True, exist_ok=False)
    result = dict(passed=False, case=args.case, binary=digest(exe), script=digest(SCRIPT), runs={})
    plan = list(STEPS) if args.case == 'all' else [args.case]
    try:
        for case in plan:
            work = root/case
            work.mkdir()
            env = isolated_environment(work)
            log = work/'events.log'
            options = ['--background', '--threads', '1']
            command = [str(exe), *options, '--factory-startup', '--offline-mode', '--disable-autoexec',
                       '--python-exit-code', '1', '--python', str(SCRIPT), '--', case]
            run = result['runs'][case] = run_private(command, env, log, timeout=180)
            raw = log.read_bytes()
            sys.stdout.buffer.write(raw[-1800:])
            trace = work/'states.jsonl'
            rows = [json.loads(line) for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
            run['steps'] = [r['step'] for r in rows]
            run['passed'] = (run['foreground'] == run['returncode'] == 0 and run['samples'] > 0
                             and run['steps'] == STEPS[case] and ('LAYER_PUBLISH_OK '+case).encode() in raw
                             and raw.rstrip().endswith(b'Blender quit')
                             and not any(k in raw for k in (b'Traceback', b'Not freed memory blocks',
                                                            b'BLI_assert failed:')))
            run['errors'] = [r for r in rows if r['step'] == 'exception']
        result['passed'] = list(result['runs']) == plan and all(r['passed'] for r in result['runs'].values())
    except Exception:
        result['exception'] = traceback.format_exc()
        raise
    finally:
        (root/'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def record(step, **fields):
    with (ROOT/'states.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(dict(step=step, case=CASE, **fields)), file=out, flush=True)
        os.fsync(out.fileno())
    print(CASE, step, flush=True)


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


def raw():
    return getattr(C.edit_object, groups.DIRECTORY)


def state(step, **fields):
    obj, bm = C.edit_object, mesh()
    owned = {k: bm._axm_layer_owned_v1(k) for k in catalog()}
    user = getattr(bm, '_axm_layer_user_v1', None)
    active = getattr(obj.data.attributes.active, 'name', None)
    record(step, directory=sha256(raw().encode()).hexdigest(), tokens=[r[0] for r in groups._read(obj)],
           hashes={k: fingerprint(k) for k in catalog()}, owned=owned, active=active,
           user={k: user(k) for k in catalog()} if user else None, **fields)


def artist():
    assert C.edit_object.data.attributes.active.name == 'Artist'
    bm = mesh()
    assert [f[bm.faces.layers.int['Artist']] for f in bm.faces] == [91, 92]


def fixture():
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    data = bpy.data.meshes.new(CASE)
    coords = [(x, y, 0) for x in range(3) for y in range(2)] + [(5, 0, 0), (9, 0, 0)]
    data.from_pydata(coords, [], [(0, 2, 3, 1), (2, 4, 5, 3)])
    data.update()
    data.attributes.new('Other', 'INT', 'FACE')
    layer = data.attributes.new('Artist', 'INT', 'FACE')
    layer.data.foreach_set('value', array('i', [91, 92]))
    data.attributes.active = layer
    obj = bpy.data.objects.new(CASE, data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    enter(obj)
    artist()


def pick(index, *, face=False):
    C.tool_settings.mesh_select_mode = (not face, False, face)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = mesh()
    seq = bm.faces if face else bm.verts
    seq.ensure_lookup_table()
    seq[index].select_set(True)
    bm.select_flush_mode()
    groups._flush(C.edit_object.data)


def recall(token, index):
    pick(7)
    assert groups.recall(C, token) == 0
    assert [i for i, v in enumerate(mesh().verts) if v.select] == [index]
    artist()


def replace(key, *, near=False):
    seq, store = layers('p')
    original = values(key)
    store.remove(store[key])
    layer = store.new(key)
    assert layer.name == key
    if near:
        assert all(not v.link_edges for i, v in enumerate(seq) if i in (6, 7))
        target = original[:6] + original[6:][::-1]
    else:
        target = [(17., i + .25, 3.) for i in range(len(seq))]
    assert original != target
    for v, xyz in zip(seq, target, strict=True):
        v[layer] = xyz
    assert values(key) == target and mesh()._axm_layer_owned_v1(key) is False
    state('replaced', replacement=key)
    return target


def reopen(token, key):
    text, expected = raw(), values(key)
    leave()
    path = ROOT/'before.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    checksum = digest(path)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert digest(path) == checksum and Path(bpy.data.filepath).resolve() == path
    enter(C.scene.objects[CASE])
    state('reopened', file=checksum)
    assert raw() == text and values(key) == expected
    assert mesh()._axm_layer_owned_v1(key) is False
    recall(token, 0)


class CallbackError(RuntimeError):
    pass


def publish(token, key):
    rollback = CASE == 'rollback'
    if not rollback:
        reopen(token, key)
    else:
        pick(1, face=True)
    old, original = raw(), values(key)
    writes, replaced = [], {}
    write = groups.sets._write
    obj = C.edit_object

    def callback(owner, field, text):
        write(owner, field, text)
        if owner != obj or field != groups.DIRECTORY:
            return
        assert raw() == text
        writes.append(text)
        state('write', number=len(writes))
        if len(writes) != 1:
            assert rollback and text == old
            return
        attrs = obj.data.attributes
        attrs.active = attrs['Other']
        assert attrs.active.name == 'Other'
        if rollback:
            new, = groups._read(obj)
            assert new[0] != token and new[4]['domain'] == 'FACE'
            staged = refs()
            assert {k[-1] for k in staged} == {'p', 'f'} and key not in staged
            fresh = next(k for k in staged if k.endswith('_p'))
            assert mesh()._axm_layer_owned_v1(fresh) is True
            replaced[fresh] = replace(fresh)
            raise CallbackError('after directory write')
        assert not text
        if CASE == 'reopened-swap':
            replaced[key] = replace(key)

    warning = False
    with patch.object(groups.sets, '_write', callback):
        try:
            groups.edit(C, 'UPDATE' if rollback else 'DELETE', token=token)
        except CallbackError as error:
            assert rollback and not getattr(error, 'rollback_incomplete', False)
        except groups.CleanupWarning:
            assert CASE == 'reopened-swap'
            warning = True
        else:
            assert not rollback, 'missing injected failure'
    state('restored' if rollback else 'committed', warning=warning)
    artist()
    if rollback:
        assert len(writes) == 2 and writes[0] != old and writes[1] == raw() == old
        assert refs() == {key} and values(key) == original
        recall(token, 0)
    else:
        assert writes == [''] and not raw() and not refs()
    assert set(catalog()) == refs() | replaced.keys(), (catalog(), replaced.keys())
    for name, expected in replaced.items():
        assert values(name) == expected and mesh()._axm_layer_owned_v1(name) is False


def no_borrow(token, key):
    expected = replace(key, near=True)
    groups._flush(C.edit_object.data)
    old, = groups._read(C.edit_object)
    assert groups.evidence.resolve(mesh(), token, old[4]) == {'POINT': (0,)}
    ids, _ = groups.evidence._identities(mesh(), token, 8, original=True)
    assert groups.evidence._topology(mesh(), ids) == old[4]['topology']
    recall(token, 0)
    state('validated')
    pick(4)
    second = groups.edit(C, 'CREATE', name='Independent')
    state('created-second')
    assert second != token
    rows = {r[0]: r for r in groups._read(C.edit_object)}
    assert set(rows) == {token, second} and rows[token] == old
    fresh, = groups.evidence.layers(second, rows[second][4])
    assert fresh != key and mesh()._axm_layer_owned_v1(fresh) is True
    assert set(catalog()) == refs() == {key, fresh} and values(key) == expected
    recall(second, 4)
    groups.edit(C, 'DELETE', token=token)
    assert refs() == {fresh} and values(key) == expected
    recall(second, 4)
    state('independent')


def run():
    assert __debug__ and bpy.app.background and bpy.app.factory_startup
    assert CASE in STEPS and ROOT.name == CASE
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert not bpy.app.online_access and not bpy.data.filepath and not C.preferences.filepaths.use_scripts_auto_execute
    for p in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(p).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = C.preferences.edit.use_global_undo = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    runtime = Path(bpy.app.binary_path).resolve().parent
    modules = (groups, groups.component_cleanup, groups.evidence, groups.tracking, groups.sets)
    assert all(Path(m.__file__).resolve(strict=True).is_relative_to(runtime) for m in modules)
    fixture()
    pick(0)
    token = groups.edit(C, 'CREATE', name='Original')
    key, = refs()
    state('created', modules={m.__name__: digest(Path(m.__file__)) for m in modules})
    assert key.endswith('_p') and mesh()._axm_layer_owned_v1(key) is True
    recall(token, 0)
    if CASE == 'no-borrow':
        no_borrow(token, key)
    else:
        publish(token, key)
    artist()
    state('done')
    leave()
    print('LAYER_PUBLISH_OK', CASE, flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_sets as groups

    C, ROOT = bpy.context, Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    CASE = sys.argv[-1]
    try:
        run()
    except Exception:
        record('exception', detail=traceback.format_exc())
        raise
