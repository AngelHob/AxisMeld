# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure dense edit-mode point sets and audit original identities through topology changes."""
import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
from itertools import chain
import sys
from time import perf_counter_ns

SCRIPT = Path(__file__).resolve()
SIZES = (100_000, 1_000_000)


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--points', type=int, choices=SIZES, default=SIZES[0])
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
               '--offline-mode', '--python-exit-code', '1', '--python', str(SCRIPT), '--', str(args.points)]
    result = dict(binary=digest(exe), script=digest(SCRIPT), points=args.points, passed=False)
    try:
        result.update(run_private(command, isolated_environment(root), log, timeout=480))
        raw = log.read_bytes()
        sys.stdout.buffer.write(raw[-1500:])
        if (root / 'summary.json').is_file():
            report = result['report'] = json.loads((root / 'summary.json').read_bytes())
            result['passed'] = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
                                and b'DENSE_EDIT_OK' in raw and raw.rstrip().endswith(b'Blender quit')
                                and not any(s in raw for s in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
                                and report.get('phase') == 'done' and report['points'] == args.points
                                and report['split'] == report['reopened'] and digest(exe) == result['binary']
                                and digest(root / 'edited.blend') == report['sha256'])
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), 'utf8')
    if not result['passed']:
        raise SystemExit(1)


def phase(label):
    REPORT['phase'] = label
    (ROOT / 'summary.json').write_text(json.dumps(REPORT, indent=2), 'utf8')
    print('DENSE_EDIT', label, flush=True)


def measured(label, function, *args, **kwargs):
    phase(label)
    start = perf_counter_ns()
    try:
        return function(*args, **kwargs)
    finally:
        REPORT['ms'][label] = (perf_counter_ns() - start) / 1e6
        print(label, REPORT['ms'][label], 'ms', flush=True)


def build():
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    C.preferences.use_preferences_save = C.preferences.edit.use_global_undo = False
    mesh = bpy.data.meshes.new('Samples')
    ids = np.arange(N, dtype='i4')
    np.random.default_rng(141).shuffle(ids)
    coords = np.zeros((N, 3), dtype='f4')
    coords[:, 0] = 2 * (ids % 1024)
    coords[:, 1] = 2 * (ids // 1024)
    mesh.vertices.add(N)
    mesh.vertices.foreach_set('co', coords.ravel())
    mesh.edges.add(1)
    mesh.edges[0].vertices = tuple(int(np.flatnonzero(ids == i)[0]) for i in (1, 2))
    mesh.update(calc_edges_loose=True)
    artist = mesh.attributes.new('ArtistID', 'INT', 'POINT')
    artist.data.foreach_set('value', ids)
    mesh.attributes.active = artist
    obj = bpy.data.objects.new('Cloud', mesh)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    enter()
    return ids


def enter():
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = True, False, False


def mesh():
    return C.edit_object.data


def select(ids, wanted, *, hidden=False):
    data = mesh()
    bm = bmesh.from_edit_mesh(data)
    bm.select_history.clear()
    flags = wanted[ids]
    for v, selected in zip(bm.verts, flags, strict=True):
        v.select = bool(selected) and not v.hide
    if hidden:
        bm.verts.ensure_lookup_table()
        for uid in (10, 11):
            v = bm.verts[int(np.flatnonzero(ids == uid)[0])]
            v.select = False
            v.hide_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)


def visible_check(ids, wanted):
    bm = bmesh.from_edit_mesh(mesh())
    selected = np.fromiter((v.select for v in bm.verts), dtype=bool)
    hidden = np.fromiter((v.hide for v in bm.verts), dtype=bool)
    assert np.array_equal(hidden, (ids == 10) | (ids == 11))
    assert np.array_equal(selected, wanted[ids] & ~hidden)


def point_layer():
    bm = bmesh.from_edit_mesh(mesh())
    name, = [n for n in bm.verts.layers.float_vector.keys() if n.startswith('.axm_')]
    assert name.startswith('.axm_') and name.endswith('_p')
    return name


def audit_geometry(split=False):
    bm = bmesh.from_edit_mesh(mesh())
    assert len(bm.verts) == N + int(split) and len(bm.edges) == 1 + int(split) and not bm.faces
    key = bm.verts.layers.int['ArtistID']
    ids = np.fromiter((v[key] for v in bm.verts), dtype='i4')
    coords = np.fromiter(chain.from_iterable(v.co for v in bm.verts), dtype='f4').reshape(-1, 3)
    # Distinguish the interpolated vertex independently of its integer attribute.
    mid = (coords[:, 0] == 3) & (coords[:, 1] == 0)
    assert mid.sum() == int(split)
    ids[mid] = N
    assert np.array_equal(np.sort(ids), np.arange(len(ids)))
    assert (coords[:, 2] == 0).all()
    originals = ids[~mid]
    assert np.array_equal(coords[~mid, 0], 2 * (originals % 1024))
    assert np.array_equal(coords[~mid, 1], 2 * (originals // 1024))
    bm.verts.index_update()
    edges = {tuple(sorted(ids[v.index] for v in edge.verts)) for edge in bm.edges}
    assert edges == ({(1, N), (2, N)} if split else {(1, 2)})
    return ids


def identity_hash(ids):
    data = mesh()
    assert data.attributes.active.name == 'ArtistID'
    name = point_layer()
    bm = bmesh.from_edit_mesh(data)
    layer = bm.verts.layers.float_vector[name]
    read = getattr(bm, '_axm_read_v1', None)
    raw = read(name) if read else None
    descendants = getattr(bm, '_axm_descendants_v1', None)
    if descendants is not None:
        assert descendants(name, len(ids)) is None
        if len(ids) > N:
            assert descendants(name, False) is None and descendants(name, 1 << 80) is None
            assert descendants(name, 0) is None and descendants(name, N - 4096) is None
            assert descendants(None, N) is None and descendants(name[:-1] + 'e', N) is None
            assert descendants(name[:7] + '\0' + name[8:], N) is None
    if raw is None:
        values = np.fromiter(chain.from_iterable(v[layer] for v in bm.verts), dtype='f4')
    else:
        values = np.frombuffer(raw, dtype='f4')
    if descendants is not None and len(ids) > N:
        # Compare the optional stream with the pre-existing reference, including the inserted point.
        assert descendants(name, N) == values.tobytes()
        REPORT['descendant_bytes'] = values.nbytes
    # Compare original vectors keyed by ArtistID even when the array was reversed.
    by_id = np.empty((len(ids), 3), dtype='f4')
    by_id[ids] = values.reshape(len(ids), 3)
    return sha256(by_id[:N]).hexdigest()


def directory(tokens):
    rows = groups._read(C.edit_object)
    assert len(rows) == len(tokens) and {r[1]: r[0] for r in rows} == tokens
    layer = point_layer()
    for token, name, slot, size, record in rows:
        assert (slot, size, record['domain'], record['total']) == (0, 1, 'POINT', N)
        assert groups.evidence.layers(token, record) == {layer}
    return getattr(C.edit_object, groups.DIRECTORY)


def members(stage, token, ids, wanted):
    result = measured(stage + '.members', groups.members, C, token)
    obj = C.edit_object
    assert result.keys() == {obj} and result[obj].keys() == {'POINT'}
    indices = np.asarray(result[obj]['POINT'], dtype=np.int64)
    assert indices.ndim == 1 and np.all((indices >= 0) & (indices < len(ids)))
    actual = np.sort(ids[indices])
    assert np.array_equal(actual, np.flatnonzero(wanted)), stage
    return dict(count=len(indices), sha256=sha256(actual).hexdigest())


def change(label, action, name, tokens, ids, wanted):
    old = tokens.get(name, '')
    token = measured(label, groups.edit, C, action, name=name if not old else '', token=old)
    assert token and token not in tokens.values()
    tokens[name] = token
    directory(tokens)
    REPORT['edits'][label] = members(label, token, ids, wanted)


def rejected(action, code, tokens, ids):
    before = directory(tokens), identity_hash(ids)
    try:
        measured(code, groups.edit, C, action, token=tokens['Work'])
    except groups.sets.SetError as exc:
        assert str(exc) == code, str(exc)
    else:
        raise AssertionError(action + ' should refuse ' + code)
    assert (directory(tokens), identity_hash(ids)) == before
    REPORT['refused'][action] = code


def audit(stage, ids, tokens, masks, raw, original):
    assert directory(tokens) == raw and identity_hash(ids) == original
    REPORT[stage] = {name: members(stage + '.' + name, token, ids, masks[name])
                     for name, token in tokens.items()}


def split_edge():
    data = mesh()
    bm = bmesh.from_edit_mesh(data)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=1, use_grid_fill=False)
    bmesh.update_edit_mesh(data, loop_triangles=False, destructive=True)


def run():
    assert __debug__ and N in SIZES and bpy.app.background and bpy.app.factory_startup
    assert not bpy.app.online_access and not C.preferences.filepaths.use_scripts_auto_execute
    assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    for path in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(path).resolve().is_relative_to(ROOT)
    phase('build')
    ids = build()
    assert np.array_equal(audit_geometry(), ids)
    keys = np.arange(N, dtype='i4')
    masks = dict(Anchor=keys % 3 != 0, Work=keys % 5 != 0)
    tokens = {}
    for name, mask in masks.items():
        select(ids, mask)
        change('create.' + name, 'CREATE', name, tokens, ids, mask)
    original = REPORT['identity'] = identity_hash(ids)
    REPORT['layer'] = point_layer()

    visible = (keys != 10) & (keys != 11)
    add = keys % 2 == 0
    select(ids, add, hidden=True)
    masks['Work'] |= visible & add
    change('add', 'ADD', 'Work', tokens, ids, masks['Work'])
    remove = keys % 4 == 3
    select(ids, remove, hidden=True)
    masks['Work'] &= ~(visible & remove)
    change('remove', 'REMOVE', 'Work', tokens, ids, masks['Work'])
    assert not masks['Work'][10] and masks['Work'][11]
    missed = measured('recall', groups.recall, C, tokens['Work'])
    assert missed == 1
    REPORT['hidden_missed'] = missed
    visible_check(ids, masks['Work'])
    assert bpy.ops.mesh.reveal(select=False) == {'FINISHED'}

    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    rejected('UPDATE', 'COMPONENT_EMPTY', tokens, ids)
    members('empty', tokens['Work'], ids, masks['Work'])
    masks['Work'] = keys % 7 != 0
    select(ids, masks['Work'])
    change('update', 'UPDATE', 'Work', tokens, ids, masks['Work'])
    rejected('REMOVE', 'LAST', tokens, ids)
    raw = directory(tokens)
    REPORT['directory'] = sha256(raw.encode()).hexdigest()
    assert identity_hash(ids) == original and point_layer() == REPORT['layer']

    phase('reverse')
    assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    assert bpy.ops.mesh.sort_elements(type='REVERSE', elements={'VERT'}) == {'FINISHED'}
    ordered = audit_geometry()
    assert np.array_equal(ordered, ids[::-1])
    audit('reordered', ordered, tokens, masks, raw, original)
    phase('subdivide')
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    split_edge()
    audit('split', audit_geometry(split=True), tokens, masks, raw, original)
    assert REPORT['split'] == REPORT['reordered']

    phase('save')
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    path = ROOT / 'edited.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    REPORT['sha256'] = digest(path)
    phase('open')
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    enter()
    audit('reopened', audit_geometry(split=True), tokens, masks, raw, original)
    assert REPORT['reopened'] == REPORT['split'] and digest(path) == REPORT['sha256']
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    phase('done')
    print('DENSE_EDIT_OK', N, REPORT['ms'], flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bmesh
    import bpy
    import numpy as np
    from axismeld import component_sets as groups

    C, ROOT = bpy.context, Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    N = int(sys.argv[-1])
    REPORT = dict(points=N, ms={}, edits={}, refused={}, sets=digest(Path(groups.__file__)),
                  evidence=digest(Path(groups.evidence.__file__)))
    run()
