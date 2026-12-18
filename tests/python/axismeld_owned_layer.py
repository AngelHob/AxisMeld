# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""M152: Verify ownership when replacing or releasing component evidence."""
import argparse
from array import array
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
DOMAINS = {'p': 'POINT', 'e': 'EDGE', 'f': 'FACE'}
REPLACEMENTS = ('alternating', 'zero', 'partial', 'edge', 'face')
CASES = [(case, op) for case in REPLACEMENTS for op in ('DELETE', 'UPDATE')]
CASES += [(case, 'DELETE') for case in ('shared-damage', 'shared-clean', 'clean-p', 'clean-e', 'clean-f')]
NAMES = [case + '-' + op for case, op in CASES]


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--baseline', action='store_true', help='Mark old build evidence, preserving failure status')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows and assertions required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent) and not args.output.is_symlink()
    root.mkdir(parents=True, exist_ok=False)
    result = dict(passed=False, baseline=args.baseline, binary=digest(exe), script=digest(SCRIPT))
    try:
        env = isolated_environment(root)
        log = root/'events.log'
        command = [str(exe), '--background', '--threads', '1', '--factory-startup', '--offline-mode',
                   '--disable-autoexec', '--python-exit-code', '1', '--python', str(SCRIPT), '--', 'baseline' if args.baseline else 'candidate']
        result.update(run_private(command, env, log, timeout=240))
        raw = log.read_bytes()
        sys.stdout.buffer.write(raw[-1800:])
        trace = root/'states.jsonl'
        rows = [json.loads(line) for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['issues'] = [r for r in rows if r['step'] in ('issue', 'exception')]
        result['reopened'] = [r['case'] for r in rows if r['step'] == 'reopened']
        result['removed'] = [r['case'] for r in rows if r.get('step') == 'issue' and
                             r.get('reason') == 'removed' and r.get('phase') == 'edited']
        result['complete'] = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
                              and bool(rows) and rows[0].get('mode') == command[-1]
                              and rows[-1]['step'] == 'done' and rows[-1]['issues'] == len(result['issues'])
                              and [r['case'] for r in rows if r['step'] == 'edited'] == NAMES
                              and result['reopened'] == NAMES and b'M152_COMPLETE' in raw
                              and raw.rstrip().endswith(b'Blender quit')
                              and not any(k in raw for k in (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed:')))
        result['passed'] = bool(result['complete'] and not result['issues'])
        print(json.dumps({k: result[k] for k in ('passed', 'baseline', 'removed', 'reopened')}))
    except Exception:
        result['exception'] = traceback.format_exc()
        raise
    finally:
        (root/'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def record(step, **fields):
    with (ROOT/'states.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(dict(step=step, case=CURRENT, **fields)), file=out, flush=True)
        os.fsync(out.fileno())
    print('M152', CURRENT, step, flush=True)


def issue(reason, **fields):
    ISSUES.append((CURRENT, reason))
    record('issue', reason=reason, **fields)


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


def fixture(large):
    data = bpy.data.meshes.new(CURRENT)
    if large:
        data.vertices.add(100_000)
    else:
        data.from_pydata([(x, y, 0) for x in range(5) for y in range(2)], [],
                         [(i, i+2, i+3, i+1) for i in range(0, 8, 2)])
    data.update()
    obj = bpy.data.objects.new(CURRENT, data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    enter(obj)
    return obj


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def layers(suffix):
    bm = mesh()
    seq = {'p': bm.verts, 'e': bm.edges, 'f': bm.faces}[suffix]
    return seq, (seq.layers.float_vector if suffix == 'p' else seq.layers.int)


def pick(suffix, position):
    C.tool_settings.mesh_select_mode = tuple(d == suffix for d in DOMAINS)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = mesh()
    seq = groups._elements(bm, DOMAINS[suffix])
    seq.ensure_lookup_table()
    seq[position].select_set(True)
    bm.select_flush_mode()
    groups._flush(C.edit_object.data)


def catalog():
    bm = mesh()
    return sorted(k for store in (bm.verts.layers.float_vector, bm.edges.layers.int, bm.faces.layers.int)
                  for k in store.keys() if k.startswith('.axm_'))


def verify(token, suffix, position):
    domain = DOMAINS[suffix]
    assert groups.members(C, token) == {C.edit_object: {domain: (position,)}}
    pick(suffix, 3)
    assert groups.recall(C, token) == 0
    actual = [i for i, e in enumerate(groups._elements(mesh(), domain)) if e.select]
    assert actual == [position], actual


def replace(key, case):
    suffix = key[-1]
    seq, store = layers(suffix)
    first = tuple(next(iter(seq))[store[key]]) if suffix == 'p' else None
    store.remove(store[key])
    layer = store.new(key)
    assert layer.name == key
    for i, elem in enumerate(seq):
        if suffix != 'p':
            elem[layer] = int(i == 2)
        elif case == 'zero':
            elem[layer] = (0., 0., 0.)
        elif case == 'partial' and i == 0:
            elem[layer] = first
        else:
            elem[layer] = (0., 0., 2. + i % 2)
    groups._flush(C.edit_object.data)


def snapshot(key):
    if not key:
        return None
    suffix = key[-1]
    seq, store = layers(suffix)
    layer = store.get(key)
    if layer is None:
        return None
    if suffix == 'p':
        values = array('f', (x for e in seq for x in e[layer]))
    else:
        values = array('i', (e[layer] for e in seq))
    return dict(key=key, domain=DOMAINS[suffix], type=values.typecode, count=len(seq),
                first=values[:12].tolist(), sha256=sha256(values).hexdigest())


def check(row, phase):
    data = snapshot(row['key'])
    names = catalog()
    records = groups._read(C.edit_object)
    current = [r[0] for r in records]
    record(phase, layer=data, names=names, tokens=current)
    if row['expected'] != data:
        issue('removed' if data is None else 'changed', phase=phase, key=row['key'],
              expected=row['expected'], actual=data)
    if row['clean'] and names:
        issue('unreleased', phase=phase, names=names)
    if current != row['tokens']:
        issue('directory', phase=phase, expected=row['tokens'], actual=current)
    elif current:
        verify(current[0], row['suffix'], 1)


def exercise(case, op):
    obj = fixture(case == 'alternating')
    shared = case.startswith('shared-')
    clean = case.startswith('clean-') or case == 'shared-clean'
    suffix = case[-1] if case.startswith('clean-') else {'edge': 'e', 'face': 'f'}.get(case, 'p')
    pick(suffix, 0)
    token = groups.edit(C, 'CREATE', name='Original')
    verify(token, suffix, 0)
    key = '.axm_' + token + '_' + suffix
    assert key in catalog()
    if shared:
        pick('p', 2)
        second = groups.edit(C, 'CREATE', name='Borrow')
        verify(second, 'p', 2)
        other = next(r[4] for r in groups._read(obj) if r[0] == second)
        assert other['owner'] == token and other['version'] == 2
    original = snapshot(key)
    record('original', layer=original, names=catalog())
    if not clean:
        replace(key, case)
        assert snapshot(key) != original
        for target in ([token, second] if shared else [token]):
            try:
                groups.members(C, target)
            except groups.sets.SetError as exc:
                assert str(exc) == 'TOPOLOGY', exc
            else:
                issue('accepted replacement', token=target)
    expected = snapshot(key)
    assert expected is not None
    record('before', layer=expected, names=catalog(), action=op)
    if shared:
        groups.edit(C, 'DELETE', token=token)
        assert [r[0] for r in groups._read(obj)] == [second]
        actual = snapshot(key)
        record('first-release', layer=actual, names=catalog())
        if actual != expected:
            issue('premature shared release', key=key, actual=actual)
        if clean:
            verify(second, 'p', 2)
        token = second
    if op == 'UPDATE':
        pick(suffix, 1)
    new = groups.edit(C, op, token=token)
    if op == 'UPDATE':
        assert new and new != token
    row = dict(key=key, expected=None if clean else expected, clean=clean, suffix=suffix,
               tokens=[new] if op == 'UPDATE' else [])
    check(row, 'edited')
    return row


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
    modules = (groups, groups.component_cleanup, groups.evidence, groups.tracking)
    assert all(Path(m.__file__).resolve(strict=True).is_relative_to(runtime) for m in modules)
    record('start', mode=sys.argv[-1], modules={m.__name__: digest(Path(m.__file__)) for m in modules})
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    rows = {}
    for case, op in CASES:
        CURRENT = case + '-' + op
        record('begin')
        try:
            rows[CURRENT] = exercise(case, op)
        except Exception:
            record('exception', phase='exercise', detail=traceback.format_exc())
            ISSUES.append((CURRENT, 'exception'))
        finally:
            leave()
    CURRENT = 'file'
    path = ROOT/'owned.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    checksum = digest(path)
    record('saved', sha256=checksum)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert Path(bpy.data.filepath).resolve() == path and digest(path) == checksum
    for name, row in rows.items():
        CURRENT = name
        try:
            enter(C.scene.objects[name])
            check(row, 'reopened')
        except Exception:
            record('exception', phase='reopen', detail=traceback.format_exc())
            ISSUES.append((CURRENT, 'exception'))
        finally:
            leave()
    CURRENT = 'file'
    record('done', issues=len(ISSUES))
    print('M152_COMPLETE', len(ISSUES), flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_sets as groups

    C, ROOT = bpy.context, Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    CURRENT, ISSUES = 'startup', []
    try:
        run()
    except Exception:
        record('exception', phase='run', detail=traceback.format_exc())
        raise
