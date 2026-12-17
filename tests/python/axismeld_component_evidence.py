# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated background regression for mesh evidence sharing, limits and round trips."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch
import zlib


SCRIPT = Path(__file__).resolve()
SOURCE = SCRIPT.parents[2] / 'scripts/modules/axismeld'


def launch():
    sys.path.insert(0, str(SCRIPT.parent))
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    for stage in ('create', 'reopen'):
        work = root / stage
        work.mkdir()
        cmd = [str(args.blender.resolve(strict=True)), '--background', '--factory-startup',
               '--offline-mode', '--disable-autoexec', '--threads', '4']
        if stage == 'reopen':
            cmd.append(str(root / 'evidence.blend'))
        cmd += ['--python-exit-code', '1', '--python', str(SCRIPT), '--', stage, str(root)]
        log = work / 'events.log'
        with log.open('xb') as stream:
            proc = subprocess.run(cmd, env=isolated_environment(work), cwd=work,
                                  stdout=stream, stderr=subprocess.STDOUT, timeout=180)
        data = log.read_bytes()
        sys.stdout.buffer.write(data)
        assert not proc.returncode and data.rstrip().endswith(b'Blender quit') and b'EVIDENCE_PASS' in data
        assert not any(w in data.lower() for w in (b'traceback', b'not freed memory blocks', b'error: python'))


def reject(func, *args):
    try:
        func(*args)
    except tr.TrackingError:
        return
    raise AssertionError(f'Expected rejection by {func.__name__}')


def token(i):
    return f'{i:02x}' * 16


MIXED = dict(POINT=(1, 5), EDGE=(0,), FACE=(2,))


def owned(bm):
    return {key for store in (bm.verts.layers.float_vector, bm.edges.layers.int, bm.faces.layers.int)
            for key in store.keys() if key.startswith('.axm_')}


def names(i, suffixes):
    return {f'.axm_{token(i)}_{suffix}' for suffix in suffixes}


def witness(bm, i, count, copies=1):
    layer = bm.faces.layers.int[f'.axm_{token(i)}_w']
    assert sorted(f[layer] for f in bm.faces) == [j for j in range(1, count + 1) for _ in range(copies)]


def decode_cases():
    for total, picks in ((129, [6]), (129, range(128)), (128, range(128)), (256, range(0, 256, 2)),
                         (9, [2, 5, 8]), (1, [0])):
        mask = bytearray(total)
        for i in picks:
            mask[i] = 1
        part = ev._encode(range(total), mask)
        bits = ev._decode(total, part)
        assert [i for i in range(total) if bits[i >> 3] & (1 << (i & 7))] == list(picks)
    compressed = zlib.compress(bytes(1024))
    for data in (compressed + compressed, compressed[:-1], zlib.compress(bytes(200_000)), b'x' * 1026):
        reject(ev._decode, 8192, dict(codec='zip', count=1, data=base64.b64encode(data).decode()))
    for value in (bytes(6), (500).to_bytes(3, 'little') * 2):
        reject(ev._decode, 256, dict(codec='ids', count=2, data=base64.b64encode(value).decode()))
    reject(ev._decode, 9, dict(count=1, codec='bits', data='AIA='))
    reject(ev._decode, 8, dict(count=1, codec='bits', data='****'))
    print('EVIDENCE_CASE sparse, inverse, bitmap, bounded zip, malformed data')


def generations(bm):
    v1 = tr.capture(bm, token(1), 'POINT', [0])
    assert ev.resolve(bm, token(1), v1) == dict(POINT=(0,))
    second = ev.capture(bm, token(2), dict(FACE=[0]), [(token(1), v1)])
    assert second['version'] == 1 and len(bm.verts.layers.float_vector) == 2
    assert tr.resolve(bm, token(2), second) == (0,)
    ev.remove(bm, ev.layers(token(1), v1))
    third = ev.capture(bm, token(3), MIXED, [(token(2), second)])
    assert third['domain'] == 'MIXED' and third['owner'] == token(2)
    assert ev.resolve(bm, token(3), third) == MIXED
    ev.remove(bm, ev.layers(token(2), second) - ev.layers(token(3), third))
    assert ev.resolve(bm, token(3), third) == MIXED
    assert owned(bm) == ev.layers(token(3), third)
    ev.remove(bm, owned(bm))
    first = ev.capture(bm, token(4), MIXED)
    assert first['owner'] == token(4) and ev.resolve(bm, token(4), first) == MIXED
    assert owned(bm) == names(4, 'pefw') == ev.layers(token(4), first)
    witness(bm, 4, 6)
    ev.remove(bm, owned(bm))
    assert not owned(bm)
    bm.free()

    bm = bmesh.new()
    a, b, c, d = (bm.verts.new(co) for co in ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)))
    edge = bm.edges.new((a, b))
    base = ev.capture(bm, token(1), dict(POINT=[0]))
    bm.edges.remove(edge)
    bm.edges.new(tuple(bm.verts)[2:])
    fresh = ev.capture(bm, token(2), dict(POINT=[1]), [(token(1), base)])
    assert fresh['version'] == 1 and owned(bm) == names(1, 'p') | names(2, 'p')
    # The original two-point island split; its old member cannot be certified.
    reject(ev.resolve, bm, token(1), base)
    assert ev.resolve(bm, token(2), fresh) == dict(POINT=(1,))
    bm.free()
    print('EVIDENCE_CASE old compatibility, owner release, first mixed and same-count rewire')


def failures(bm):
    topology = '_topology_shape' if hasattr(ev, '_topology_shape') else '_topology'
    for func in (topology, '_seal'):
        with patch.object(ev, func, side_effect=tr.TrackingError('TEST')) as failure:
            reject(ev.capture, bm, token(1), MIXED)
            failure.assert_called_once()
            assert not owned(bm)
    with patch.object(ev, topology, side_effect=tr.TrackingError('TEST')) as failure:
        reject(ev.capture, bm, token(1), dict(EDGE=[3]))
        failure.assert_called_once()
    assert not owned(bm)
    base = ev.capture(bm, token(1), dict(POINT=[2]))
    with patch.object(ev, '_seal', side_effect=tr.TrackingError('TEST')) as failure:
        reject(ev.capture, bm, token(2), MIXED, [(token(1), base)])
        failure.assert_called_once()
    assert owned(bm) == ev.layers(token(1), base)
    wrong = tr.layer_names(token(2), 'EDGE')[1]
    bm.faces.layers.float.new(wrong)
    reject(ev.capture, bm, token(2), MIXED, [(token(1), base)])
    ev.remove(bm, [wrong])
    assert bm.faces.layers.float.get(wrong) is not None
    assert ev.resolve(bm, token(1), base) == dict(POINT=(2,))
    for mode in ('duplicate', 'interpolate'):
        trial = bm.copy()
        trial.verts.ensure_lookup_table()
        pv = trial.verts.layers.float_vector[tr.layer_names(token(1), 'POINT')[0]]
        trial.verts[0][pv] = tuple(trial.verts[1][pv]) if mode == 'duplicate' else (0.5, 1.5, 12)
        reject(ev.resolve, trial, token(1), base)
        fresh = ev.capture(trial, token(3), dict(POINT=[1]), [(token(1), base)])
        assert fresh['version'] == 1 and owned(trial) == names(1, 'pw') | names(3, 'pw')
        trial.free()
    bm.free()
    print('EVIDENCE_CASE injected failures, conflicts, malformed identity and rollback')


def audit(bm):
    owner = 'aabbc0' + '0' * 26
    record = ev.capture(bm, owner, dict(POINT=[4]))
    shared = ev.capture(bm, token(3), dict(POINT=[4]), [(owner, record)])
    assert ev.resolve(bm, token(3), shared) == dict(POINT=(4,))
    ordered = bm.copy()
    ordered.verts.sort(key=lambda v: -v.index)
    assert ev.resolve(ordered, token(3), shared) == dict(POINT=(3,))
    ordered.free()
    reject(ev.capture, bm, owner, dict(EDGE=[0]), [(owner, record)])
    for prefix in ('aabbc0', 'aabbc1', 'aabbd0'):
        donor = prefix + '1' * 26
        trial = bm.copy()
        other = ev.capture(trial, donor, dict(POINT=[2]))
        assert ev.layers(donor, other).isdisjoint(ev.layers(owner, record))
        reject(ev.validate, token(3), dict(shared, owner=donor))
        current, incoming = [trial.verts.layers.float_vector[tr.layer_names(k, 'POINT')[0]]
                             for k in (owner, donor)]
        for v in trial.verts:
            v[current] = tuple(v[incoming])
        if prefix == 'aabbd0':
            reject(ev.resolve, trial, token(3), shared)
        else:
            # Diagnostic only: a complete attribute permutation can mimic a valid reorder.
            try:
                result = ev.resolve(trial, token(3), shared)['POINT']
            except tr.TrackingError:
                result = 'rejected'
            print('EVIDENCE_LIMIT manual layer substitution', prefix, 'expected (4,), observed', result)
        trial.free()
    bm.free()


def release_owner(source):
    obj = bpy.data.objects.new('Released owner', source.copy())
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    owner = token(10)
    base = ev.capture(bm, owner, dict(FACE=[1]))
    remaining = {}
    for i, selection in enumerate((dict(EDGE=[1]), dict(FACE=[4]), MIXED), start=11):
        record = ev.capture(bm, token(i), selection, [(owner, base)])
        assert record['owner'] == owner
        remaining[token(i)] = record
    referenced = set().union(*(ev.layers(k, r) for k, r in remaining.items()))
    ev.remove(bm, ev.layers(owner, base) - referenced)
    assert owned(bm) == referenced == names(10, 'pw') | names(11, 'e') | names(12, 'f') | names(13, 'ef')
    witness(bm, 10, 6)
    obj['evidence'] = json.dumps(remaining)
    bm.to_mesh(obj.data)
    bm.free()


def check_released():
    obj = bpy.data.objects['Released owner']
    records = json.loads(obj['evidence'])
    assert token(10) not in records
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    assert owned(bm) == names(10, 'pw') | names(11, 'e') | names(12, 'f') | names(13, 'ef')
    witness(bm, 10, 6)
    for i, expected in enumerate((dict(EDGE=(1,)), dict(FACE=(4,)), MIXED), start=11):
        assert ev.resolve(bm, token(i), records[token(i)]) == expected
    fresh = ev.capture(bm, token(14), dict(POINT=[7]), records.items())
    assert fresh['owner'] == token(10)
    assert ev.resolve(bm, token(14), fresh) == dict(POINT=(7,))
    for k, r in records.items():
        ev.remove(bm, ev.layers(k, r) - ev.layers(token(14), fresh))
    assert owned(bm) == names(10, 'pw') and ev.resolve(bm, token(14), fresh) == dict(POINT=(7,))
    ev.remove(bm, ev.layers(token(14), fresh))
    assert not owned(bm)
    bm.free()
    print('EVIDENCE_CASE post-reopen owner gone, edge, face, mixed, re-share and final cleanup')


def create(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    audit(bm.copy())
    release_owner(obj.data)
    generations(bm.copy())
    failures(bm.copy())
    records = {}
    for i, selection in enumerate((dict(POINT=[4, 7]), MIXED, dict(EDGE=[1]), dict(FACE=[3]), dict(POINT=[5]))):
        for v in bm.verts:
            v.co.z += 0.125
        record = ev.capture(bm, token(i), selection, records.items())
        assert ev.resolve(bm, token(i), record) == {d: tuple(values) for d, values in selection.items()}
        if i:
            assert record['owner'] == token(0) and record['version'] == 2
        records[token(i)] = record
    assert owned(bm) == names(0, 'pw') | names(1, 'ef') | names(2, 'e') | names(3, 'f')
    witness(bm, 0, 6)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=1, use_grid_fill=True)
    fresh = ev.capture(bm, token(5), dict(POINT=[8]), records.items())
    assert fresh['version'] == 1
    records[token(5)] = fresh
    records[token(6)] = ev.capture(bm, token(6), dict(POINT=[12]), records.items())
    assert records[token(6)]['owner'] == token(5)
    assert len(bm.verts.layers.float_vector) == 2
    verify(bm, records)
    obj['evidence'] = json.dumps(records)
    bm.to_mesh(obj.data)
    bm.free()
    print('EVIDENCE_CASE five sets on one generation, new generation after subdivision')


def verify(bm, records):
    assert owned(bm) == names(0, 'pw') | names(1, 'ef') | names(2, 'e') | names(3, 'f') | names(5, 'pw')
    assert [record['witness'] for record in records.values()] == [6, 6, 6, 6, 6, 24, 24]
    witness(bm, 0, 6, 4)
    witness(bm, 5, 24)
    counts = [(2,), (2, 2, 4), (2,), (4,), (1,), (1,), (1,)]
    for (key, record), expected in zip(records.items(), counts, strict=True):
        assert tuple(map(len, ev.resolve(bm, key, record).values())) == expected
    assert ev.resolve(bm, token(1), records[token(1)])['POINT'] == (1, 5)
    assert ev.resolve(bm, token(4), records[token(4)]) == dict(POINT=(5,))
    assert ev.resolve(bm, token(6), records[token(6)]) == dict(POINT=(12,))
    reject(ev.validate, token(1), dict(records[token(1)], owner=token(5)))
    reject(ev.validate, token(1), dict(records[token(1)], total=2 ** 24 + 1))
    trial = bm.copy()
    face_layers = tr.layer_names(token(1), 'FACE')
    layer = trial.faces.layers.int[face_layers[1]]
    extra = next(f for f in trial.faces if not f[layer])
    extra[layer] = 1
    reject(ev.resolve, trial, token(1), records[token(1)])
    ev.remove(trial, ev.layers(token(0), records[token(0)]))
    for key in list(records)[:5]:
        reject(ev.resolve, trial, key, records[key])
    assert ev.resolve(trial, token(6), records[token(6)]) == dict(POINT=(12,))
    trial.free()


def million():
    mesh = bpy.data.meshes.new('Million points')
    mesh.vertices.add(1_000_000)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    records = {}
    for i, picked in enumerate(((4097, 999999), (0, 4096, 4097, 999999), range(0, 1_000_000, 2),
                                range(1, 1_000_000))):
        start = time.perf_counter()
        record = ev.capture(bm, token(i), dict(POINT=picked), records.items())
        elapsed = time.perf_counter() - start
        encoded = json.dumps(record)
        records[token(i)] = json.loads(encoded)
        start = time.perf_counter()
        actual = ev.resolve(bm, token(i), records[token(i)])['POINT']
        resolved = time.perf_counter() - start
        assert len(actual) == len(picked) and all(x == y for x, y in zip(actual, picked, strict=True))
        print('EVIDENCE_MILLION', i, len(picked), len(encoded), round(elapsed, 3), round(resolved, 3), flush=True)
    assert owned(bm) == names(0, 'p')
    bm.free()
    bpy.data.meshes.remove(mesh)


if not __debug__:
    raise SystemExit('Use Python assertions')
if 'bpy' not in sys.modules:
    launch()
else:
    import bpy
    import bmesh
    import axismeld
    from axismeld import component_tracking as tr

    # The prior generation's preview supplies v1; load newer modules from the
    # workspace only when absent. On a new installation verify the bundled files.
    axismeld.__path__.append(str(SOURCE))
    from axismeld import component_evidence as ev, component_extrusion as extrusion

    assert bpy.app.background and not bpy.app.online_access
    for module in (tr, ev, extrusion):
        path = Path(module.__file__).resolve(strict=True)
        assert path.read_bytes() == (SOURCE / path.name).read_bytes(), path
        print('EVIDENCE_SHA256', path, hashlib.sha256(path.read_bytes()).hexdigest())
    stage, root = sys.argv[-2:]
    obj = bpy.context.active_object
    if stage == 'create':
        decode_cases()
        create(obj)
        million()
        assert bpy.ops.wm.save_as_mainfile(filepath=str(Path(root) / 'evidence.blend')) == {'FINISHED'}
    else:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        verify(bm, json.loads(obj['evidence']))
        bm.free()
        check_released()
    print('EVIDENCE_PASS', stage)
