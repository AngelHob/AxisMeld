# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check dense point-only Join against ordered BMesh edges and variable face loops."""
import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
from struct import pack
import sys
from time import perf_counter

SCRIPT = Path(__file__).resolve()
WIDTHS, HEIGHT = (250, 256), 200
TOTAL = sum((width + 1) * (HEIGHT + 1) for width in WIDTHS)
FACES = sum(WIDTHS) * HEIGHT + 1
DIVISORS = (3, 5, 7)


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    command = [str(exe), '--background', '--factory-startup', '--threads', '1', '--disable-autoexec',
               '--offline-mode', '--python-exit-code', '1', '--python', str(SCRIPT)]
    result = dict(binary=digest(exe), script=digest(SCRIPT), passed=False)
    try:
        result.update(run_private(command, isolated_environment(root), log, timeout=480))
        raw = log.read_bytes()
        sys.stdout.buffer.write(raw[-1500:])
        if (root / 'summary.json').is_file():
            report = result['report'] = json.loads((root / 'summary.json').read_bytes())
            result['passed'] = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
                                and b'JOIN_GRID_OK' in raw and raw.rstrip().endswith(b'Blender quit')
                                and not any(s in raw for s in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
                                and report.get('phase') == 'done' and report['joined'] == report['reopened']
                                and len(report['extended']['counts']) == 3 and digest(exe) == result['binary']
                                and digest(root / 'joined.blend') == report['sha256'])
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), 'utf8')
    if not result['passed']:
        raise SystemExit(1)


def phase(label):
    REPORT['phase'] = label
    (ROOT / 'summary.json').write_text(json.dumps(REPORT, indent=2), 'utf8')
    print('JOIN_GRID', label, flush=True)


def rings(width, reverse):
    for y in range(HEIGHT):
        for x in range(width):
            i = y * (width + 1) + x
            ring = (i, i + 1, i + width + 2, i + width + 1)
            if reverse:
                ring = ring[::-1]
                if (x, y) == (81, 127):
                    yield ring[:3]
                    yield ring[0], ring[2], ring[3]
                    continue
            yield ring


def read(data, key, width=1, dtype='i4'):
    values = np.empty(width * len(data), dtype=dtype)
    data.foreach_get(key, values)
    return values


def geometry(mesh):
    assert mesh.attributes.active.name == 'ArtistID' and mesh.uv_layers.active.name == 'Atlas'
    attr = mesh.attributes['ArtistID']
    assert (attr.domain, attr.data_type) == ('POINT', 'INT')
    return dict(ids=read(attr.data, 'value'), xyz=read(mesh.vertices, 'co', 3, 'f4'),
                edges=read(mesh.edges, 'vertices', 2), corners=read(mesh.loops, 'vertex_index'),
                sizes=np.fromiter((p.loop_total for p in mesh.polygons), dtype='i4'),
                uv=read(mesh.uv_layers['Atlas'].uv, 'vector', 2, 'f4'))


def create(objects, group):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    for obj in objects:
        bm = bmesh.from_edit_mesh(obj.data)
        layer = bm.verts.layers.int['ArtistID']
        for v in bm.verts:
            v.select = v[layer] % DIVISORS[group] != 0
        bm.select_flush_mode()
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
    return groups.edit(C, 'CREATE', name=f'Dense{group}')


def setup():
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    C.preferences.use_preferences_save = C.preferences.edit.use_global_undo = False
    objects, labels = [], []
    offset = 0
    for side, width in enumerate(WIDTHS):
        mesh = bpy.data.meshes.new('Grid')
        coords = [(x + side * 300, y, side) for y in range(HEIGHT + 1) for x in range(width + 1)]
        mesh.from_pydata(coords, [], list(rings(width, side)))
        mesh.update()
        ids = np.arange(offset, offset + len(coords), dtype='i4')
        np.random.default_rng(438 + side).shuffle(ids)
        labels.append(ids)
        offset += len(coords)
        atlas = mesh.uv_layers.new(name='Atlas', do_init=False)
        # Exact binary fractions with a different UV for each corner.
        indices = np.arange(len(mesh.loops), dtype='i4')
        uv = np.column_stack((indices % 512 + side * 512, indices // 512)).astype('f4') / 512
        atlas.uv.foreach_set('vector', uv.ravel())
        artist = mesh.attributes.new('ArtistID', 'INT', 'POINT')
        artist.data.foreach_set('value', ids)
        mesh.attributes.active = artist
        obj = bpy.data.objects.new('Panel', mesh)
        C.scene.collection.objects.link(obj)
        C.view_layer.update()
        obj.select_set(True)
        objects.append(obj)
    C.view_layer.objects.active = objects[-1]
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert set(C.objects_in_mode) == set(objects)
    C.tool_settings.mesh_select_mode = True, False, False
    tokens = [create(objects, i) for i in range(2)]
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    C.view_layer.update()
    assert C.active_object == objects[-1] and set(C.selected_objects) == set(objects)
    first, second = (geometry(obj.data) for obj in reversed(objects))
    for key in ('edges', 'corners'):
        second[key] += len(first['ids'])
    expected = {k: np.concatenate((first[k], second[k])) for k in first}
    assert np.array_equal(expected['ids'], np.concatenate(labels[::-1]))
    assert len(expected['sizes']) == FACES > 65536 and len(expected['ids']) == TOTAL > 100000
    assert np.count_nonzero(expected['sizes'] == 3) == 2
    assert np.count_nonzero(expected['sizes'] == 4) == FACES - 2
    return tokens, expected


def topology(bm, owner):
    # Independent of the Mesh fast path and the native BMesh stream reader.
    ids, _ = evidence._identities(bm, owner, TOTAL, original=True)
    bm.verts.index_update()
    h = sha256(pack('<III', len(ids), len(bm.edges), len(bm.faces)))
    h.update(np.asarray(ids, dtype='<u4').tobytes())
    for edge in bm.edges:
        a, b = edge.verts
        h.update(pack('<II', a.index, b.index))
    for face in bm.faces:
        indices = [v.index for v in face.verts]
        h.update(pack(f'<{1 + len(indices)}I', len(indices), *indices))
    shape = [len(bm.edges), len(bm.faces), all(edge.is_manifold for edge in bm.edges)]
    assert shape == [2 * sum(WIDTHS) * HEIGHT + sum(WIDTHS) + 2 * HEIGHT + 1, FACES, False]
    return h.hexdigest(), shape


def catalog(obj, tokens):
    rows = groups._read(obj)
    assert len(rows) == len(set(tokens)) == len(tokens) and {row[0] for row in rows} == set(tokens)
    records, owners = {}, set()
    for token, name, slot, size, record in rows:
        assert name == f'Dense{tokens.index(token)}' and (slot, size) == (0, 1)
        assert record['version'] in (1, 2) and record['domain'] == 'POINT' and record['total'] == TOTAL
        evidence.validate(token, record)
        owners.add(record.get('owner', evidence.storage(token, record)))
        records[token] = record
    owner, = owners
    point, = evidence.tracking.layer_names(owner, 'POINT')
    assert {a.name for a in obj.data.attributes if a.name.startswith('.axm_')} == {point}
    attribute = obj.data.attributes[point]
    assert (attribute.domain, attribute.data_type) == ('POINT', 'FLOAT_VECTOR')
    vectors = read(attribute.data, 'vector', 3, 'f4')
    return records, owner, sha256(vectors).hexdigest()


def verify(tokens, expected, stage, *, extend=False):
    phase(stage)
    obj, = C.scene.objects
    mesh = obj.data
    actual = geometry(mesh)
    for key, values in expected.items():
        assert np.array_equal(actual[key], values), (stage, key)
    obj.select_set(True)
    C.view_layer.objects.active = obj
    if extend:
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        C.tool_settings.mesh_select_mode = True, False, False
        tokens.append(create([obj], 2))
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    records, owner, vectors = catalog(obj, tokens)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    try:
        bm = bmesh.from_edit_mesh(mesh)
        signature, shape = topology(bm, owner)
        artist = bm.verts.layers.int['ArtistID']
        ids = np.fromiter((v[artist] for v in bm.verts), dtype='i4')
        assert np.array_equal(ids, expected['ids'])
        counts, seals = [], {}
        for i, token in enumerate(tokens):
            record = records[token]
            assert record['shape'] == shape and record['topology'] == signature, (stage, token, signature)
            result = groups.members(C, token)
            assert result.keys() == {obj} and result[obj].keys() == {'POINT'}
            indices = np.asarray(result[obj]['POINT'], dtype=np.int64)
            assert np.all((indices >= 0) & (indices < TOTAL))
            actual_ids = np.sort(ids[indices])
            all_ids = np.arange(TOTAL, dtype='i4')
            assert np.array_equal(actual_ids, all_ids[all_ids % DIVISORS[i] != 0]), (stage, token)
            counts.append(len(indices))
            seals[token] = sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
    finally:
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    for key, values in geometry(mesh).items():
        assert np.array_equal(values, expected[key]), (stage, 'after edit', key)
    assert catalog(obj, tokens) == (records, owner, vectors)
    REPORT[stage] = dict(counts=counts, owner=owner, vectors=vectors, records=seals, topology=signature,
                         shape=shape, versions=[records[t]['version'] for t in tokens])


def run():
    assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
    assert not C.preferences.filepaths.use_scripts_auto_execute and not bpy.data.filepath
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    for path in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(path).resolve().is_relative_to(ROOT)
    phase('setup')
    tokens, expected = setup()
    phase('join')
    start = perf_counter()
    status = bpy.ops.object.join()
    REPORT['join_seconds'] = perf_counter() - start
    assert status == {'FINISHED'}
    C.view_layer.update()
    verify(tokens, expected, 'joined')
    phase('save')
    path = ROOT / 'joined.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    REPORT['sha256'] = digest(path)
    phase('open')
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    verify(tokens, expected, 'reopened')
    before = REPORT['joined']
    assert before == REPORT['reopened']
    verify(tokens, expected, 'extended', extend=True)
    after = REPORT['extended']
    for key in ('owner', 'vectors', 'topology', 'shape'):
        assert before[key] == after[key], key
    assert before['records'].items() <= after['records'].items()
    assert digest(path) == REPORT['sha256']
    phase('done')
    print('JOIN_GRID_OK', after['counts'], flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bmesh
    import bpy
    import numpy as np
    from axismeld import component_sets as groups, component_evidence as evidence, component_join

    C, ROOT = bpy.context, Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    REPORT = dict(vertices=TOTAL, faces=FACES, module=digest(Path(component_join.__file__)))
    run()
