# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Join two large meshes carrying several dense point sets and one sparse set."""
import argparse
from contextlib import ExitStack
from functools import wraps
import ctypes as ct
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()
PRIMES = (3, 5, 7, 11, 13, 17)


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--points', type=int, default=200006)
    parser.add_argument('--groups', type=int, choices=range(1, 7), default=3)
    parser.add_argument('--baseline', action='store_true')
    parser.add_argument('--profile', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__ or not 100000 <= args.points <= 1000000:
        parser.error('Windows, assertions and 100000..1000000 vertices required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, out = args.blender.resolve(strict=True), args.output.resolve()
    assert not out.is_relative_to(exe.parent)
    out.mkdir(parents=True, exist_ok=False)
    log = out/'events.log'
    mode = 'baseline' if args.baseline else 'candidate'
    cmd = [str(exe), '--background', '--factory-startup', '--disable-autoexec', '--threads', '1',
           '--offline-mode', '--python-exit-code', '1', '--python', str(SCRIPT), '--', str(int(args.profile)), mode,
           str(args.points), str(args.groups)]
    receipt = dict(binary=digest(exe), script=digest(SCRIPT), points=args.points, groups=args.groups,
                   mode=mode, passed=False, candidate_passed=False)
    try:
        receipt.update(run_private(cmd, isolated_environment(out), log, timeout=480))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1650:])
        if (out/'summary.json').is_file():
            receipt['report'] = json.loads((out/'summary.json').read_text('utf8'))
        receipt['passed'] = bool(receipt['returncode'] == receipt['foreground'] == 0 and receipt['samples'] > 0
                                 and ('DENSE_JOIN_OK '+mode).encode() in data and b'Traceback' not in data
                                 and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit')
                                 and 'report' in receipt and digest(exe) == receipt['binary']
                                 and receipt['report']['sha256'] == digest(out/'joined.blend'))
        receipt['candidate_passed'] = receipt['passed'] and not args.baseline
    finally:
        (out/'result.json').write_text(json.dumps(receipt, indent=2), 'utf8')
    if not receipt['passed']:
        raise SystemExit(1)


def memory():
    info = ct.create_string_buffer(80)
    fn = ct.windll.kernel32.K32GetProcessMemoryInfo
    fn.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_uint32]
    assert ct.sizeof(ct.c_void_p) == 8 and fn(ct.c_void_p(-1), info, len(info))
    return {key: ct.c_uint64.from_buffer(info, pos).value for key, pos in
            [('peak_working', 8), ('working', 16), ('peak_commit', 64), ('private', 72)]}


def selection(ids, index):
    if index == COUNT:
        return np.isin(ids, [0, CUT-1, CUT, SIZE-1])
    return ids % PRIMES[index] != 0


def build():
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    C.preferences.use_preferences_save = False
    objects, labels = {}, {}
    for name, start, stop in [('Alpha', 0, CUT), ('Beta', CUT, SIZE)]:
        ids = labels[name] = np.arange(start, stop, dtype=np.int32)
        np.random.default_rng(1128 + start).shuffle(ids)
        mesh = bpy.data.meshes.new(name)
        mesh.vertices.add(len(ids))
        coords = np.zeros((len(ids), 3), dtype=np.float32)
        coords[:, 0] = np.arange(len(ids)) % 1000
        coords[:, 1] = np.arange(len(ids)) // 1000
        mesh.vertices.foreach_set('co', coords.ravel())
        mesh.update()
        layer = mesh.attributes.new('ArtistID', 'INT', 'POINT')
        layer.data.foreach_set('value', ids)
        mesh.attributes.active = layer
        obj = objects[name] = bpy.data.objects.new(name, mesh)
        C.scene.collection.objects.link(obj)
        C.view_layer.update()
        obj.select_set(True)
    C.view_layer.objects.active = objects['Beta']
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert set(C.objects_in_mode) == set(objects.values())
    C.tool_settings.mesh_select_mode = True, False, False
    tokens = []
    for i in range(COUNT+1):
        for name, obj in objects.items():
            bm = bmesh.from_edit_mesh(obj.data)
            bm.select_history.clear()
            for v, flag in zip(bm.verts, selection(labels[name], i), strict=True):
                v.select = bool(flag)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        tokens.append(groups.edit(C, 'CREATE', name=f'Join{i}'))
    assert len(set(tokens)) == COUNT+1
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    C.view_layer.update()
    assert set(C.selected_objects) == set(objects.values()) and C.active_object == objects['Beta']
    return tokens, np.concatenate((labels['Beta'], labels['Alpha']))


def verify(tokens, wanted):
    obj, = C.scene.objects
    mesh = obj.data
    assert obj.name == 'Beta' and mesh.attributes.active.name == 'ArtistID'
    ids = np.empty(SIZE, dtype=np.int32)
    mesh.attributes['ArtistID'].data.foreach_get('value', ids)
    assert np.array_equal(ids, wanted)
    rows = groups._read(obj)
    assert {t for t, _, _, _, _ in rows} == set(tokens)
    assert all((slot, total) == (0, 1) for _, _, slot, total, _ in rows)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    counts = []
    for i, token in enumerate(tokens):
        targets = groups.members(C, token)
        assert targets.keys() == {obj} and targets[obj].keys() == {'POINT'}
        actual = np.asarray(targets[obj]['POINT'], dtype=np.int32)
        assert np.array_equal(np.sort(actual), np.flatnonzero(selection(ids, i)))
        counts.append(len(actual))
        del targets, actual
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    return counts


def run():
    assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
    assert not C.preferences.filepaths.use_scripts_auto_execute and not bpy.data.filepath
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    PHASE[0] = 'setup'
    tokens, expected = build()
    PHASE[0] = 'join'
    report = dict(points=SIZE, groups=COUNT, before=memory(), module=digest(Path(join.__file__)))
    original = join.finish

    def observe(obj, raw):
        report.update(snapshot_bytes=len(raw.encode('utf8')), compact=raw.count('"indexBitsV1"'), handoff=memory())
        return original(obj, raw)

    with patch.object(join, 'finish', observe):
        start = time.perf_counter()
        status = bpy.ops.object.join()
        report['join_seconds'] = time.perf_counter()-start
    report['after'] = memory()
    print('DENSE_JOIN', report, flush=True)
    assert status == {'FINISHED'} and report['compact'] == (0 if MODE == 'baseline' else COUNT)
    if MODE == 'candidate':
        assert report['snapshot_bytes'] < SIZE * COUNT // 4
    PHASE[0] = 'verify'
    C.view_layer.update()
    report['joined'] = verify(tokens, expected)
    path = ROOT/'joined.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    report['sha256'] = digest(path)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    report['reopened'] = verify(tokens, expected)
    assert report['joined'] == report['reopened'] and digest(path) == report['sha256']
    if TIMES:
        report['profile'] = TIMES
    (ROOT/'summary.json').write_text(json.dumps(report, indent=2), 'utf8')
    print('DENSE_JOIN_OK', MODE, report['reopened'], flush=True)


PHASE, TIMES = [''], {}


def instrument(stack):
    def measure(function, name):
        @wraps(function)
        def timed(*args, **kwargs):
            key = PHASE[0] + '.' + name
            record = TIMES.setdefault(key, [0, 0.0])
            record[0] += 1
            now = time.perf_counter()
            try:
                return function(*args, **kwargs)
            finally:
                record[1] += time.perf_counter() - now
        return timed

    for obj, functions in [
            (join, 'prepare _collect _pack _unpack _finish'),
            (join.partition, '_install _rebuild'),
            (join.duplicate, '_stage _changes'),
            (groups, '_resolve edit'),
            (join.tracking, 'resolve capture'),
            (join.evidence, '_identities _topology_shape _point_members capture _mask _decode'),
            (join.compact, '_bits'),
            (join.component_cleanup, 'protected')]:
        for key in functions.split():
            label = obj.__name__.split('.')[-1]+'.'+key
            stack.enter_context(patch.object(obj, key, measure(getattr(obj, key), label)))


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    import numpy as np
    from axismeld import component_join as join, component_sets as groups

    C, ROOT = bpy.context, Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    MODE = sys.argv[-3]
    SIZE, COUNT = map(int, sys.argv[-2:])
    CUT = SIZE // 2 - 2
    with ExitStack() as stack:
        if sys.argv[-4] == '1':
            instrument(stack)
        run()
