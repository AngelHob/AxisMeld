# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private sparse duplication test for same-name user edge labels."""
import argparse
import ast
from unittest.mock import patch
from array import array
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
CASES = ('before', 'planned', 'tentative')
HELPERS = {'mesh', 'sequences', 'select', 'setup', 'artist', 'snapshot', 'inherited', 'check_records'}


def fixture_code(path):
    tree = ast.parse(path.read_text('utf8'), str(path))
    tree.body = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name in HELPERS]
    assert {f.name for f in tree.body} == HELPERS
    return compile(tree, str(path), 'exec')


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('all', *CASES), default='all')
    args = parser.parse_args()
    fixture = (args.fixtures/'axismeld_sparse_guard.py').resolve(strict=True)
    fixture_code(fixture)
    plan = list(CASES) if args.case == 'all' else [args.case]
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows and assertions required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent) and not args.output.is_symlink()
    root.mkdir(parents=True, exist_ok=False)
    result = dict(passed=False, binary=digest(exe), script=digest(SCRIPT), fixture=digest(fixture))
    try:
        env = isolated_environment(root)
        log = root/'events.log'
        command = [str(exe), '--background', '--threads', '1', '--factory-startup', '--offline-mode',
                   '--disable-autoexec', '--python-exit-code', '1', '--python', str(SCRIPT), '--', str(fixture), *plan]
        result.update(run_private(command, env, log, timeout=240))
        raw = log.read_bytes()
        sys.stdout.buffer.write(raw[-1800:])
        trace = root/'states.jsonl'
        rows = [json.loads(line) for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['errors'] = [r for r in rows if r['step'] == 'exception']
        result['checks'] = [r['case'] for r in rows if r['step'] == 'checked']
        result['passed'] = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
                            and not result['errors'] and result['checks'] == plan
                            and b'SPARSE_USER_OK' in raw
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
    with (ROOT/'states.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(dict(step=step, case=CURRENT, **fields)), file=out, flush=True)
        os.fsync(out.fileno())
    print('SPARSE_USER', CURRENT, step, flush=True)


def swap(name, raw):
    bm = mesh()
    store = bm.edges.layers.int
    assert bm._axm_labels_v1(name) == raw
    store.remove(store[name])
    layer = store.new(name)
    assert layer.name == name
    for e, value in zip(bm.edges, memoryview(raw).cast('i'), strict=True):
        e[layer] = value
    assert bm._axm_labels_v1(name) == raw and bm._axm_layer_owned_v1(name) is False


def trial(case):
    F.TARGET = F.setup()
    F.check_records(1)
    F.select('FACE', 0)
    obj = C.edit_object
    before, artist = F.snapshot(), F.artist()
    old = {r[0]: evidence.storage(r[0], r[4]) for r in groups._read(obj)}
    key, = [k for k in before[1] if k.endswith('_e')]
    record('start', key=key, targets=F.TARGET)
    if case == 'before':
        swap(key, before[1][key])
    finish, confirm, commit = duplicate.finish, duplicate.confirm, duplicate._commit
    events, saved = [], {}

    def on_finish(*args, **kwargs):
        native = kwargs.get('native', False)
        events.append('native' if native else 'retry')
        saved[events[-1]] = F.snapshot()
        result = finish(*args, **kwargs)
        if isinstance(result, dict):
            events.append('plan')
            saved['update'] = result['updates'][key][:]
            if case == 'planned':
                swap(key, saved['native'][1][key])
        else:
            events.append('done' if result is True else 'failed')
        return result

    def on_confirm(*args, **kwargs):
        events.append('confirm')
        saved['tentative'] = F.snapshot()
        if case == 'tentative':
            swap(key, saved['tentative'][1][key])
        status = confirm(*args, **kwargs)
        events.append('status=' + str(status) if type(status) is int else 'invalid')
        return status

    def on_commit(*args, **kwargs):
        events.append('commit')
        saved['commit'] = F.snapshot()
        return commit(*args, **kwargs)

    with patch.object(duplicate, 'finish', on_finish), patch.object(duplicate, 'confirm', on_confirm), \
            patch.object(duplicate, '_commit', on_commit):
        assert bpy.ops.mesh.duplicate('EXEC_DEFAULT', False) == {'FINISHED'}
    record('route', events=events, update=saved.get('update'))
    middle = {'before': [], 'planned': ['plan', 'retry'],
              'tentative': ['plan', 'confirm', 'status=0', 'retry']}
    assert events == ['native', *middle[case], 'commit', 'done'], events
    sizes, data, directory = saved['native']
    F.inherited(before, saved['native'], artist, F.artist())
    wanted = data.copy()
    if case != 'before':
        index, prior, new = saved['update']
        labels = array('i')
        labels.frombytes(data[key])
        assert index >= before[0]['EDGE'] and labels[index] == prior != new
        if case == 'tentative':
            labels[index] = new
            wanted[key] = labels.tobytes()
            temp = saved['tentative']
            assert temp[2] == directory and temp[1][key] == wanted[key]
            assert all(temp[1][k] != data[k] for k in data)
        assert saved['retry'] == (sizes, wanted, directory)
    assert saved['commit'] == (sizes, wanted, directory)
    bm = mesh()
    rows = groups._read(obj)
    fresh = groups._references(rows)
    names = {n for seq in F.sequences(bm).values() for store in (seq.layers.int, seq.layers.float_vector)
             for n in store.keys() if n.startswith('.axm_')}
    assert {r[0] for r in rows} == set(old) and not fresh.intersection(data)
    assert names == fresh | {key} and getattr(obj, groups.DIRECTORY).encode() != directory
    assert bm._axm_labels_v1(key) == wanted[key] and bm._axm_layer_owned_v1(key) is False
    F.check_records(2)
    for token, kind, _, _, item in rows:
        assert item['storage'] not in old.values() and item['binding'] == evidence.binding(token, item)
        assert groups.recall(C, token) == 0
        seq = F.sequences(mesh())[kind]
        layer = seq.layers.int['Artist' + kind]
        assert [e[layer] for e in seq if e.select] == [F.TARGET[kind]] * 2
    record('checked', names=sorted(names), labels=list(memoryview(wanted[key]).cast('i')))


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    from types import SimpleNamespace
    import bpy
    import bmesh
    from axismeld import component_duplicate as duplicate, component_evidence as evidence, component_sets as groups

    C, ROOT = bpy.context, Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    for p in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(p).resolve().is_relative_to(ROOT)
    fixture, *plan = sys.argv[sys.argv.index('--')+1:]
    F = SimpleNamespace(C=C, bpy=bpy, bmesh=bmesh, groups=groups, evidence=evidence, array=array,
                        DOMAINS=('POINT', 'EDGE', 'FACE'), N=100_000)
    exec(fixture_code(Path(fixture)), vars(F))
    mesh = F.mesh
    for CURRENT in plan:
        try:
            trial(CURRENT)
        except Exception:
            record('exception', detail=traceback.format_exc())
            raise
    print('SPARSE_USER_OK', flush=True)
