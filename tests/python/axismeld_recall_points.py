# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""M148: Compare private edit-mesh point recall with the original Python selection loop."""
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
STEPS = ['bounds', 'reject', 'ordered', 'empty', 'dense', 'mixed', 'partial', 'one-empty', 'unavailable', 'broken']
POINT = (True, False, False)
N = 100_000


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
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
        log = root/'events.log'
        command = [str(exe), '--background', '--threads', '1', '--factory-startup', '--offline-mode',
                   '--disable-autoexec', '--python-exit-code', '1', '--python', str(SCRIPT)]
        result.update(run_private(command, env, log, timeout=240))
        raw = log.read_bytes()
        sys.stdout.buffer.write(raw[-1800:])
        trace = root/'states.jsonl'
        rows = [json.loads(line) for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['steps'] = [r['step'] for r in rows]
        result['passed'] = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
                            and result['steps'] == STEPS and b'M148_OK' in raw and raw.rstrip().endswith(b'Blender quit')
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
        print(json.dumps(dict(step=step, **fields)), file=out)
    print('M148', step, flush=True)


def mesh(obj):
    return bmesh.from_edit_mesh(obj.data)


def setup(*counts):
    if C.mode == 'EDIT_MESH':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    objects = []
    for n in counts:
        data = bpy.data.meshes.new('Test')
        data.vertices.add(n)
        data.update()
        obj = bpy.data.objects.new('Recall', data)
        C.scene.collection.objects.link(obj)
        obj.select_set(True)
        objects.append(obj)
    C.view_layer.objects.active = objects[0]
    C.view_layer.update()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = POINT
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    return objects


def bounds():
    for count in (N - 1, 1_000_000):
        obj, = setup(count)
        bm = mesh(obj)
        if count == 1_000_000:
            assert bm._axm_point_visibility_v1() == b'\1' * count
            assert bm._axm_select_points_v1([count - 1]) is True
            assert bm._axm_point_selection_v1() == bytes(count - 1) + b'\1'
            bm.select_history.clear()
            assert bm._axm_select_points_v1([]) is True
            bm.verts.new((1, 2, 3))
        assert bm._axm_point_visibility_v1() is None
        assert bm._axm_select_points_v1([0]) is None
        assert groups._point_visibility(bm) is None and not groups._select_points(bm, [0])
        assert not any(v.select for v in bm.verts)
    a, b = setup(N, N + 3)
    detached = mesh(a).copy()
    assert not detached.is_wrapped
    assert detached._axm_point_visibility_v1() is None and detached._axm_select_points_v1([0]) is None
    detached.free()
    for call in (lambda: detached._axm_point_visibility_v1(), lambda: detached._axm_select_points_v1([0])):
        try:
            call()
        except ReferenceError:
            continue
        raise AssertionError('expired BMesh accepted')
    for obj in (a, b):
        bm = mesh(obj)
        v = bm.verts
        v.ensure_lookup_table()
        for i, co in enumerate(((0, 0), (2, 0), (2, 2), (0, 2), (4, 0), (5, 0))):
            v[i].co = (*co, 0)
        bm.faces.new((v[0], v[1], v[2]))
        bm.faces.new((v[0], v[2], v[3]))
        bm.edges.new((v[4], v[5]))
        bm.normal_update()
        bmesh.update_edit_mesh(obj.data, loop_triangles=True, destructive=True)
    record('bounds', sizes=[N-1, N, N+3, 1_000_000, 1_000_001])
    return a, b


def reset(obj):
    bm = mesh(obj)
    bm.select_history.clear()
    bm.faces.active = None
    for seq in (bm.faces, bm.edges, bm.verts):
        seq.index_update()
        seq.ensure_lookup_table()
        for elem in seq:
            if elem.hide:
                elem.hide = False
            if elem.select:
                elem.select_set(False)
    return bm


def seed(obj):
    bm = reset(obj)
    bm.select_mode = {'VERT'}
    for i in (0, 2, 3, 9, 13):
        bm.verts[i].select_set(True)
    bm.select_flush_mode()
    bm.faces.active = bm.faces[1]
    bm.verts[13].hide = bm.verts[14].hide = True
    assert bm.verts[13].select and bm.faces[1].select
    return bm


def state(obj):
    bm = mesh(obj)
    data = obj.data
    fields = dict(mode=sorted(bm.select_mode), history=[(type(e).__name__, e.index) for e in bm.select_history],
                  active=bm.faces.active.index if bm.faces.active is not None else None,
                  counts=[data.total_vert_sel, data.total_edge_sel, data.total_face_sel],
                  catalog=sha256(getattr(obj, groups.DIRECTORY).encode()).hexdigest())
    for name, seq in [('verts', bm.verts), ('edges', bm.edges), ('faces', bm.faces)]:
        flags = bytes(int(e.select) + 2 * int(e.hide) for e in seq)
        indices = array('i', (e.index for e in seq))
        fields[name] = (sha256(flags).hexdigest(), sha256(indices).hexdigest(), flags.count(3))
    return fields


def reject(obj):
    class Integer(int):
        pass

    class Indexable:
        def __index__(self):
            raise AssertionError('index coercion')

    bm = seed(obj)
    bm.verts[14].index = 15
    before = state(obj)
    expected = bytes(not v.hide for v in bm.verts)
    flags = bm._axm_point_visibility_v1()
    assert type(flags) is bytes and flags == expected == groups._point_visibility(bm)
    assert flags.count(0) == 2 and state(obj) == before
    invalid = (None, (3,), range(5), [3, True], [3, Integer(2)], [3, Indexable()], [3, 1.0],
               [3, -1], [3, N], [3, 1 << 80], [3, 13], [3, 14], [3, 5, 3])
    for i, value in enumerate(invalid):
        assert bm._axm_select_points_v1(value) is None, i
        assert state(obj) == before, i
    assert groups._select_points(bm, [1, 14]) is False and state(obj) == before
    bm.verts.index_update()
    bm.select_history.add(bm.verts[9])
    for mode in ({'VERT'}, {'EDGE'}, {'VERT', 'EDGE'}):
        bm.select_mode = mode
        before = state(obj)
        assert bm._axm_select_points_v1([7]) is None and state(obj) == before
        bm.select_history.clear()
    record('reject', invalid=len(invalid), state=before)


def compare(obj, name, indices):
    assert not set(indices).intersection((13, 14))
    expected = bytearray(N)
    for i in indices:
        expected[i] = 1
    expected[13] = 1
    outputs = []
    for path in ('original', 'native', 'integrated'):
        bm = seed(obj)
        v = bm.verts
        v[84321].index = 84320
        if path == 'integrated':
            real = groups._select_points
            calls = []

            def observe(target, values):
                ok = real(target, values)
                calls.append((len(values), ok))
                return ok

            with patch.object(groups, '_select_points', observe):
                groups._select(obj, bm, {'POINT'}, {'POINT': indices} if indices else {})
            assert calls == [(len(indices), True)], calls
        else:
            bm.select_history.clear()
            bm.faces.active = None
            old = state(obj)
            if path == 'original':
                for elem in v:
                    if elem.select:
                        elem.select_set(False)
                for i in indices:
                    v[i].select_set(True)
                if indices:
                    bm.select_history.add(v[indices[-1]])
            else:
                assert bm._axm_select_points_v1(indices) is True
            raw = state(obj)
            assert all(raw[d] == old[d] for d in ('edges', 'faces'))
            assert v[84321].index == 84320 and bytes(e.select for e in v) == expected
            bm.select_flush_mode()
            groups._flush(obj.data)
        assert bm.faces.active is None
        assert bytes(e.select for e in v) == expected
        assert tuple(bm.select_history) == ((v[indices[-1]],) if indices else ())
        assert v[13].hide and v[13].select and v[14].hide and not v[14].select
        outputs.append(state(obj))
    assert outputs[0] == outputs[1] == outputs[2], (name, outputs)
    record(name, selected=len(indices), state=outputs[0])


def mixed(obj):
    bm = reset(obj)
    wire = bm.edges.get((bm.verts[4], bm.verts[5]))
    with patch.object(groups, '_select_points', side_effect=AssertionError('mixed fast path')):
        groups._select(obj, bm, {'POINT', 'EDGE'}, {'POINT': [19], 'EDGE': [wire.index]})
    assert bm.select_mode == {'VERT', 'EDGE'} and tuple(bm.select_history) == (bm.verts[19], wire)
    assert [i for i, v in enumerate(bm.verts) if v.select] == [4, 5, 19]
    record('mixed', state=state(obj))


MEMBERS = (11, 12, 15)


def prepare(objects, hidden):
    C.tool_settings.mesh_select_mode = (False, False, True)
    for obj, indices in zip(objects, hidden, strict=True):
        bm = reset(obj)
        bm.select_mode = {'FACE'}
        for i in indices:
            bm.verts[i].hide_set(True)
        face = bm.faces[1]
        face.select_set(True)
        bm.faces.active = face
        bm.select_history.add(face)
        bm.select_flush_mode()
        groups._flush(obj.data)


def success(objects, token, name, hidden):
    prepare(objects, hidden)
    with patch.object(groups, '_point_visibility', return_value=None), patch.object(groups, '_select_points', return_value=False):
        missed = groups.recall(C, token)
    baseline = list(map(state, objects))
    assert missed == sum(map(len, hidden))
    prepare(objects, hidden)
    read, apply = groups._point_visibility, groups._select_points
    reads, writes = [], []

    def observe_read(bm):
        flags = read(bm)
        assert type(flags) is bytes and flags == bytes(not v.hide for v in bm.verts)
        reads.append(len(flags))
        return flags

    def observe_write(bm, indices):
        ok = apply(bm, indices)
        assert ok is True
        writes.append((len(bm.verts), list(indices)))
        return ok

    with patch.object(groups, '_point_visibility', observe_read), patch.object(groups, '_select_points', observe_write):
        assert groups.recall(C, token) == missed
    assert tuple(C.tool_settings.mesh_select_mode) == POINT
    assert list(map(state, objects)) == baseline
    expected = []
    for obj, skip in zip(objects, hidden, strict=True):
        bm = mesh(obj)
        want = [i for i in MEMBERS if i not in skip]
        assert [i for i, v in enumerate(bm.verts) if v.select] == want
        assert [i for i, v in enumerate(bm.verts) if v.hide] == sorted(skip)
        expected.append((len(bm.verts), want))
    assert sorted(reads) == [N, N+3] and sorted(writes) == expected, (reads, writes)
    record(name, missed=missed, writes=writes, states=baseline)


def fail(objects, token, name, error):
    before = list(map(state, objects))
    mode = tuple(C.tool_settings.mesh_select_mode)
    with patch.object(groups, '_select', side_effect=AssertionError('premature write')), \
            patch.object(groups, '_resolve', wraps=groups._resolve) as resolve:
        try:
            groups.recall(C, token)
        except groups.sets.SetError as exc:
            assert str(exc) == error, exc
        else:
            raise AssertionError('preflight accepted invalid group')
        assert resolve.call_count == 2
    assert tuple(C.tool_settings.mesh_select_mode) == mode and list(map(state, objects)) == before
    record(name, expected=error, states=before)


def pair(objects):
    C.tool_settings.mesh_select_mode = POINT
    for obj in objects:
        bm = reset(obj)
        bm.select_mode = {'VERT'}
        for i in MEMBERS:
            bm.verts[i].select_set(True)
        bm.select_flush_mode()
        groups._flush(obj.data)
    token = groups.edit(C, 'CREATE', name='RecallProbe')
    success(objects, token, 'partial', ((11,), (12,)))
    success(objects, token, 'one-empty', ((12,), MEMBERS))
    prepare(objects, (MEMBERS, MEMBERS))
    fail(objects, token, 'unavailable', 'UNAVAILABLE')
    prepare(objects, ((), ()))
    last = groups._owners(C)[-1]
    item, = groups._read(last)
    assert item[0] == token
    owner = item[4].get('owner', item[4].get('storage', token))
    bm = mesh(last)
    layers = bm.verts.layers.float_vector
    layers.remove(layers['.axm_' + owner + '_p'])
    fail(objects, token, 'broken', 'TOPOLOGY')


def suite():
    a, b = bounds()
    reject(a)
    compare(a, 'ordered', [N-2, 0, 2, 5, 4, 84321, 1])
    compare(a, 'empty', [])
    compare(a, 'dense', [i for i in range(0, N, 3) if i not in (13, 14)])
    mixed(a)
    pair((a, b))


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_sets as groups

    C, ROOT = bpy.context, Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert __debug__ and bpy.app.background
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert not bpy.app.online_access and not bpy.data.filepath and not C.preferences.filepaths.use_scripts_auto_execute
    for p in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(p).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = C.preferences.edit.use_global_undo = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
        suite()
    print('M148_OK', flush=True)
