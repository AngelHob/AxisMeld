# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native edit undo and divergent duplicate history on the 400 x 250 sparse fixture."""
import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blender', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    p.add_argument('--dense', action='store_true', help='Also track a dense point group and force a rebuild')
    args = p.parse_args()
    if sys.platform != 'win32':
        p.error('Requires the Windows private desktop runner')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    program = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(program.parent)
    root.mkdir(parents=True)
    script = Path(__file__).resolve()
    cmd = [str(program), '--offline-mode', '--disable-autoexec', '--window-geometry', '40', '40', '1280', '800',
           '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    env = isolated_environment(root)
    env['AXISMELD_DENSE_GROUP'] = str(int(args.dense))
    result = run_private(cmd, env, log, timeout=180)
    text = log.read_bytes()
    with program.open('rb') as stream:
        binary = file_digest(stream, 'sha256').hexdigest()
    trace = root / 'states.jsonl'
    stages = [json.loads(line)['stage'] for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
    passed = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and len(stages) == 9 and b'SPARSE_WINDOW_OK' in text and b'Traceback' not in text
              and text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text)
    result.update(dense=args.dense, binary=binary, script=sha256(script.read_bytes()).hexdigest(), stages=stages, passed=passed)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(text[-3500:])
    if not passed:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
import bmesh
from axismeld import component_evidence as evidence, component_sets as sets, component_tracking as tracking

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
DENSE = os.environ['AXISMELD_DENSE_GROUP'] == '1'
DOMAINS = ('POINT', 'EDGE', 'FACE')
BASE = (100000, 399 * 250 + 249 * 400, 399 * 249)


def settle(n=4):
    for _ in range(n):
        yield


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def seq(bm, domain):
    items = (bm.verts, bm.edges, bm.faces)[DOMAINS.index(domain)]
    items.ensure_lookup_table()
    return items


def verts(element):
    return (element,) if isinstance(element, bmesh.types.BMVert) else element.verts


def shape(element):
    return sorted(tuple(v.co) for v in verts(element))


def select(domain, indices):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(d == domain for d in DOMAINS)
    bm = mesh()
    items = seq(bm, domain)
    for i in indices:
        items[i].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def setup():
    assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
    data = bpy.data.meshes.new('Grid')
    temp = bmesh.new()
    bmesh.ops.create_grid(temp, x_segments=399, y_segments=249, size=10)
    temp.to_mesh(data)
    temp.free()
    obj = bpy.data.objects.new('Grid', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.ed.undo_push(message='Sparse grid') == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bm = mesh()
    for items in (bm.verts, bm.edges, bm.faces):
        items.index_update()
    near = seq(bm, 'FACE')[0]
    edge = next(e for e in near.edges if len(e.link_faces) == 2)
    other, = (f for f in edge.link_faces if f != near)
    faces = (near.index, other.index)
    footprint = [shape(near), shape(other)]
    targets = [(d, item.index, shape(item)) for d, item in zip(DOMAINS, (edge.verts[0], edge, near))]
    groups = {}
    for domain, index, expected in targets:
        select(domain, [index])
        groups[domain] = (sets.edit(C, 'CREATE', name=domain), index, expected)
    if DENSE:
        selected = [i for i, v in enumerate(mesh().verts) if v.co.x < 5]
        assert len(selected) == 75_000
        select('POINT', selected)
        groups['Dense'] = (sets.edit(C, 'CREATE', name='Dense'),)
    select('FACE', faces)
    assert bpy.ops.ed.undo_push(message='Sets on adjacent faces') == {'FINISHED'}
    return groups, faces, footprint


def inspect(stage, groups, footprint, copies, width, previous=None):
    """Resolve coincident members by their exact geometry and independent generation IDs."""
    C.view_layer.update()
    assert C.mode == 'EDIT_MESH' and C.edit_object == C.active_object and C.object.name == 'Grid'
    assert tuple(C.tool_settings.mesh_select_mode) == (False, False, True)
    bm = mesh()
    stride = (6, 7, 2) if width == 2 else (4, 4, 1)
    counts = (len(bm.verts), len(bm.edges), len(bm.faces))
    assert counts == tuple(n + copies * delta for n, delta in zip(BASE, stride)), counts
    rows = sets._read(C.object)
    assert len(rows) == len(groups)
    owner = evidence.storage(rows[0][0], rows[0][-1])
    expected = {tracking.layer_names(groups[d][0], d)[-1] for d in DOMAINS}
    if DENSE:
        expected = sets._references(rows)
        assert len(expected) == 3
        if previous:
            assert expected.isdisjoint(previous['layers'])
    names = {name for store in (bm.verts.layers.float_vector, bm.edges.layers.int, bm.faces.layers.int)
             for name in store.keys() if name.startswith('.axm_')}
    assert names == expected, (stage, names)
    hashes = {}
    for name in sorted(names):
        raw = bm._axm_read_v1(name) if name.endswith('_p') else bm._axm_labels_v1(name)
        assert type(raw) is bytes
        if previous and not DENSE:
            size, digest = previous['layers'][name]
            assert sha256(memoryview(raw)[:size]).hexdigest() == digest, (stage, name)
        hashes[name] = (len(raw), sha256(raw).hexdigest())
    for token, label, _, _, record in rows:
        assert token == groups[label][0]
        assert record['domain'] == ('POINT' if label == 'Dense' else label)
        assert ('storage' in record) == bool(DENSE and copies)
        assert record.get('owner', evidence.storage(token, record)) == owner and record['total'] == counts[0]
    points = bm.verts.layers.float_vector[tracking.layer_names(owner, 'POINT')[0]]
    salt = int(owner[:6], 16)
    members = {}
    for k, domain in enumerate(DOMAINS):
        token, original, wanted = groups[domain]
        resolved = sets.members(C, token)
        assert set(resolved) == {C.object} and set(resolved[C.object]) == {domain}
        indices = sorted(resolved[C.object][domain])
        assert len(indices) == copies + 1 and indices[0] == original, (stage, domain, indices)
        items = seq(bm, domain)
        if DENSE and domain == 'POINT':
            # Complete rebuilds assign low IDs to members, including new
            # copies. Verify the whole generation, independently of its order.
            bm.verts.index_update()
            group = set(indices)
            seen = 0
            for i, v in enumerate(bm.verts):
                expected_id = seen if i in group else len(group) + i - seen
                assert tracking._decode(v[points]) ^ salt == expected_id
                seen += i in group
        members[domain] = []
        for generation, index in enumerate(indices):
            item = items[index]
            ids = sorted(tracking._decode(v[points]) ^ salt for v in verts(item))
            assert shape(item) == wanted
            slots = [v.index for v in verts(item)] if DENSE else ids
            if generation:
                start = BASE[k] + (generation - 1) * stride[k]
                assert start <= index < start + stride[k]
                low = BASE[0] + (generation - 1) * stride[0]
                assert all(low <= i < low + stride[0] for i in slots)
            else:
                assert all(0 <= i < BASE[0] for i in slots)
            members[domain].append((index, ids, shape(item)))
    if DENSE:
        expected_indices = tuple(i for i, v in enumerate(bm.verts) if v.co.x < 5)
        resolved = sets.members(C, groups['Dense'][0])
        assert set(resolved) == {C.object} and set(resolved[C.object]) == {'POINT'}
        assert tuple(resolved[C.object]['POINT']) == expected_indices
        assert len(expected_indices) == 75_000 + copies * stride[0]
        members['Dense'] = len(expected_indices)
    selected = [(i, shape(f)) for i, f in enumerate(bm.faces) if f.select]
    assert sorted(s for _, s in selected) == sorted(footprint[:width])
    if copies:
        assert [i for i, _ in selected] == list(range(counts[2] - width, counts[2]))
    result = dict(counts=counts, layers=hashes, members=members, selected=selected,
                  directory=sha256(getattr(C.object, sets.DIRECTORY).encode()).hexdigest())
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **result)), file=stream)
    print('CHECK', stage, counts, result['directory'], flush=True)
    return result


def suite():
    yield from settle(10)
    groups, faces, footprint = setup()
    yield from settle()

    def read(stage, copies=0, width=2, prefix=None):
        return inspect(stage, groups, footprint, copies, width, prefix)

    def duplicate():
        assert bpy.ops.mesh.duplicate('EXEC_DEFAULT', True) == {'FINISHED'}
        yield from settle(6)

    def step(op):
        assert op() == {'FINISHED'}
        yield from settle(6)

    initial = read('initial')
    yield from duplicate()
    first = read('pair', 1, 2, initial)
    yield from step(bpy.ops.ed.undo)
    assert read('undo') == initial
    yield from step(bpy.ops.ed.redo)
    assert read('redo', 1) == first
    yield from step(bpy.ops.ed.undo)
    assert read('undo-again') == initial
    assert bpy.ops.ed.redo.poll()
    # Change only the live selection. The following duplicate must truncate the old future.
    bm = mesh()
    items = seq(bm, 'FACE')
    items[faces[1]].select_set(False)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)
    del items, bm
    assert bpy.ops.ed.redo.poll()
    yield from duplicate()
    assert not bpy.ops.ed.redo.poll()
    one = read('branch-single', 1, 1, initial)
    yield from duplicate()
    two = read('branch-repeat', 2, 1, one)
    yield from step(bpy.ops.ed.undo)
    assert read('branch-undo', 1, 1) == one
    yield from step(bpy.ops.ed.redo)
    assert read('branch-redo', 2, 1) == two


steps = suite()


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            next(steps)
        return .04
    except StopIteration:
        print('SPARSE_WINDOW_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.7)
