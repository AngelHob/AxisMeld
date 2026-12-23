# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""M145: live read-only point selection, mixed-mode fallback and private-window undo."""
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
STEPS = {'data': ['outside', 'lower', 'flags', 'swapped', 'hidden-group', 'mixed', 'upper'],
         'window': [label+'-'+step for label in ('Base', 'Borrow') for step in ('before', 'create', 'undo', 'redo')]}
POINT = (True, False, False)
MIXED = (True, True, False)
N = 100_003


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('both', *STEPS), default='both')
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
    plan = list(STEPS) if args.case == 'both' else [args.case]
    try:
        for case in plan:
            work = root/case
            work.mkdir()
            env = isolated_environment(work)
            log = work/'events.log'
            options = (['--background', '--threads', '1'] if case == 'data'
                       else ['--window-geometry', '40', '40', '1440', '900'])
            command = [str(exe), *options, '--factory-startup', '--offline-mode', '--disable-autoexec',
                       '--python-exit-code', '1', '--python', str(SCRIPT), '--', case]
            run = result['runs'][case] = run_private(command, env, log, timeout=180)
            raw = log.read_bytes()
            sys.stdout.buffer.write(raw[-1800:])
            trace = work/'states.jsonl'
            rows = [json.loads(line) for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
            run['steps'] = [r['step'] for r in rows]
            run['passed'] = (run['foreground'] == run['returncode'] == 0 and run['samples'] > 0
                             and run['steps'] == STEPS[case] and ('M145_OK '+case).encode() in raw
                             and raw.rstrip().endswith(b'Blender quit')
                             and not any(k in raw for k in (b'Traceback', b'Not freed memory blocks',
                                                            b'BLI_assert failed:')))
            if not run['passed']:
                break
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
        print(json.dumps(dict(step=step, **fields)), file=out)
    print('M145', step, flush=True)


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def setup(count, *, standalone=False):
    if C.mode == 'EDIT_MESH':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    data = bpy.data.meshes.new('Points')
    data.vertices.add(count)
    data.update()
    if count < 200_000:
        layer = data.attributes.new('Artist', 'INT', 'POINT')
        layer.data.foreach_set('value', array('i', range(count)))
        data.attributes.active = layer
    if standalone:
        detached = bmesh.new(use_operators=False)
        detached.from_mesh(data)
        assert len(detached.verts) == count and not detached.is_wrapped
        assert detached._axm_point_selection_v1() is None
        detached.free()
        try:
            detached._axm_point_selection_v1()
        except ReferenceError:
            pass
        else:
            raise AssertionError('freed BMesh was accepted')
    obj = bpy.data.objects.new('Probe', data)
    C.scene.collection.objects.link(obj)
    obj.select_set(True)
    C.view_layer.objects.active = obj
    C.view_layer.update()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = POINT
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = mesh()
    assert bm.is_wrapped and len(bm.verts) == count
    return bm


def byte_mask(count, indices):
    flags = bytearray(count)
    for i in indices:
        flags[i] = 1
    return bytes(flags)


def artists(bm):
    values = bm.verts.layers.int['Artist']
    return sha256(array('i', (v[values] for v in bm.verts))).hexdigest()


def observation(bm):
    data = sha256()
    for seq in (bm.verts, bm.edges, bm.faces):
        data.update(array('i', (e.index for e in seq)))
        data.update(bytes(int(e.select) | (int(e.hide) << 1) for e in seq))
    return dict(state=data.hexdigest(), artist=artists(bm), mode=sorted(bm.select_mode),
                history=[(type(v).__name__, v.index) for v in bm.select_history],
                active=bm.faces.active.index, attributes=sorted(C.edit_object.data.attributes.keys()))


def probe(bm, label, selected):
    before = observation(bm)
    expected = bytes(int(v.select and not v.hide) for v in bm.verts)
    assert expected == byte_mask(len(bm.verts), selected)
    history = tuple(bm.select_history)
    face = bm.faces.active
    vertex, edge = next(iter(bm.verts)), next(iter(bm.edges))
    layer = bm.verts.layers.int['Artist']
    raw = bm._axm_point_selection_v1()
    assert type(raw) is bytes and raw == expected
    indices = groups._point_selection(bm)
    assert type(indices) is list and indices == selected and all(type(i) is int for i in indices)
    assert vertex.is_valid and edge.is_valid and face.is_valid and vertex[layer] == 0
    assert vertex is next(iter(bm.verts)) and edge is next(iter(bm.edges)) and face is bm.faces.active
    assert tuple(bm.select_history) == history and observation(bm) == before
    record(label, **before, bits=sha256(raw).hexdigest(), indices=indices)
    return raw


def resolved(token):
    obj = C.edit_object
    members = groups.members(C, token)
    assert set(members) == {obj}
    return {domain: tuple(ids) for domain, ids in members[obj].items()}


def boundaries():
    bm = setup(99_999)
    assert bm._axm_point_selection_v1() is None and groups._point_selection(bm) is None
    record('outside', count=len(bm.verts))
    bm = setup(100_000, standalone=True)
    assert bm._axm_point_selection_v1() == bytes(100_000) and groups._point_selection(bm) == []
    try:
        bm._axm_point_selection_v1(0)
    except TypeError:
        pass
    else:
        raise AssertionError('unexpected argument accepted')
    record('lower', count=len(bm.verts), detached=True, expired=True, empty=True)
    bm.verts.ensure_lookup_table()
    v = bm.verts
    v[1].co.x, v[2].co.y = 1, 1
    face = bm.faces.new((v[0], v[1], v[2]))
    wire = bm.edges.new((v[3], v[4]))
    bm.faces.active = face
    bm.normal_update()
    for seq in (v, bm.edges, bm.faces):
        seq.index_update()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=True, destructive=True)
    for i in (0, 7, 13, 84321, 99999):
        v[i].select_set(True)
    bm.select_history.clear()
    for i in (99999, 0, 7):
        bm.select_history.add(v[i])
    # Raw hide deliberately leaves the underlying SELECT bit set.
    v[13].hide = True
    assert v[13].hide and v[13].select
    v[84321].index = 84320
    wire.index = 0
    first = probe(bm, 'flags', [0, 7, 84321, 99999])
    v[84321].select_set(False)
    v[84320].select_set(True)
    second = probe(bm, 'swapped', [0, 7, 84320, 99999])
    assert first != second and first[84321] == 1 and first[84320] == 0
    v.index_update()
    bm.edges.index_update()
    assert v[84321].index == 84321
    # Do not hand the intentionally inconsistent hide/selection flags to an undo operator.
    try:
        token = groups.edit(C, 'CREATE', name='Visible')
        assert v[13].select and v[13].hide
        assert resolved(token) == {'POINT': (0, 7, 84320, 99999)}
    finally:
        v[13].hide = False
    record('hidden-group', token=token)
    C.tool_settings.mesh_select_mode = MIXED
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = mesh()
    bm.select_mode = {'VERT', 'EDGE'}
    bm.verts.ensure_lookup_table()
    bm.edges.index_update()
    wire = bm.edges.get((bm.verts[3], bm.verts[4]))
    wire.select_set(True)
    bm.verts[17].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)
    assert tuple(C.tool_settings.mesh_select_mode) == MIXED
    assert bm._axm_point_selection_v1() == byte_mask(len(bm.verts), [3, 4, 17])
    edge_index, = [i for i, e in enumerate(bm.edges) if e.select]
    with patch.object(groups, '_point_selection', side_effect=AssertionError('mixed selection took point-only path')):
        mixed = groups.edit(C, 'CREATE', name='Mixed')
    assert resolved(mixed) == dict(POINT=(17,), EDGE=(edge_index,))
    C.tool_settings.mesh_select_mode = POINT
    assert groups._point_selection(mesh()) == [3, 4, 17]
    record('mixed', token=mixed, edge=edge_index, points=[17])


def upper():
    bm = setup(1_000_000)
    bm.verts.ensure_lookup_table()
    for i in (0, 634_579, 999_999):
        bm.verts[i].select_set(True)
    raw = bm._axm_point_selection_v1()
    assert type(raw) is bytes and raw == byte_mask(1_000_000, (0, 634_579, 999_999))
    bm.verts.new((4, 5, 6))
    assert len(bm.verts) == 1_000_001
    assert bm._axm_point_selection_v1() is None and groups._point_selection(bm) is None
    bm.verts.index_update()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=True)
    record('upper', count=len(raw), beyond=len(bm.verts))


def wanted(label):
    return list(range(0, N, 3)) if label == 'Base' else list(range(1, N, 2))


def pick(label):
    bm = mesh()
    bm.select_history.clear()
    selected = wanted(label)
    mask = byte_mask(N, selected)
    for v, flag in zip(bm.verts, mask, strict=True):
        v.select = bool(flag)
    bm.select_flush_mode()
    bm.verts.ensure_lookup_table()
    bm.select_history.add(bm.verts[selected[-1]])
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)
    assert bm._axm_point_selection_v1() == mask


def snapshot(step, label, labels):
    bm = mesh()
    assert C.mode == 'EDIT_MESH' and (len(bm.verts), len(bm.edges), len(bm.faces)) == (N, 0, 0)
    assert tuple(C.tool_settings.mesh_select_mode) == POINT
    flags = bytes(int(v.select) | int(v.hide) << 1 for v in bm.verts)
    assert flags == byte_mask(N, wanted(label)) == bm._axm_point_selection_v1()
    art = artists(bm)
    assert art == sha256(array('i', range(N))).hexdigest()
    obj = C.edit_object
    raw = getattr(obj, groups.DIRECTORY)
    rows = groups._read(obj)
    assert [r[1] for r in rows] == labels
    layers = {}
    for name in bm.verts.layers.float_vector.keys():
        if name.startswith('.axm_'):
            data = bm._axm_read_v1(name)
            assert type(data) is bytes and len(data) == N*12
            layers[name] = sha256(data).hexdigest()
    tokens = {}
    if rows:
        owner = rows[0][4].get('owner', rows[0][4].get('storage', rows[0][0]))
        assert set(layers) == {'.axm_'+owner+'_p'}
        for token, name, slot, size, details in rows:
            assert details['domain'] == 'POINT' and (slot, size) == (0, 1)
            assert details.get('owner', details.get('storage', token)) == owner
            assert resolved(token) == {'POINT': tuple(wanted(name))}
            tokens[name] = token
        assert len(set(tokens.values())) == len(rows)
    else:
        assert not raw and not layers
    state = dict(directory=sha256(raw.encode()).hexdigest(), layers=layers,
                 flags=sha256(flags).hexdigest(), artist=art, tokens=tokens)
    record(step, **state)
    return raw, state


def window():
    yield
    C.window.workspace['axismeld_maya_layout'] = 1
    setup(N)
    yield
    prior = []
    for label in ('Base', 'Borrow'):
        pick(label)
        assert bpy.ops.ed.undo_push(message='Before '+label) == {'FINISHED'}
        before = snapshot(label+'-before', label, prior)
        hits = []
        actual = groups._point_selection

        def observed(bm):
            indices = actual(bm)
            assert type(indices) is list and all(type(i) is int for i in indices)
            assert indices == wanted(label)
            hits.append(len(indices))
            return indices

        with patch.object(groups, '_point_selection', observed):
            result = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', True, action='CREATE', name=label,
                                                    source=menu.source_token(C))
        assert result == {'FINISHED'} and hits, (result, hits)
        print('M145_SELECTION', label, hits, flush=True)
        yield
        after = snapshot(label+'-create', label, prior+[label])
        assert before[0] != after[0]
        if prior:
            assert after[1]['layers'] == before[1]['layers']
            assert after[1]['tokens']['Base'] == before[1]['tokens']['Base']
        for step, op, labels, expected in (('undo', bpy.ops.ed.undo, prior, before),
                                            ('redo', bpy.ops.ed.redo, prior+[label], after)):
            assert op() == {'FINISHED'}
            yield
            assert snapshot(label+'-'+step, label, labels) == expected
        prior.append(label)


def override():
    win, = C.window_manager.windows
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=win, area=area, region=region)


def tick():
    try:
        with override():
            next(steps)
        return .18
    except StopIteration:
        print('M145_OK window', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_sets as groups, menubar_runtime as menu

    CASE = sys.argv[-1]
    C, ROOT = bpy.context, Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert __debug__ and CASE in STEPS and ROOT.name == CASE and bpy.app.background == (CASE == 'data')
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert not bpy.app.online_access and not bpy.data.filepath and not C.preferences.filepaths.use_scripts_auto_execute
    for p in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(p).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = C.preferences.view.show_splash = False
    C.preferences.edit.use_global_undo = CASE == 'window'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    if CASE == 'data':
        area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
        with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
            boundaries()
            upper()
        print('M145_OK data', flush=True)
    else:
        steps = window()
        bpy.app.timers.register(tick, first_interval=1.)
