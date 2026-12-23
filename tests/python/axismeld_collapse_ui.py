# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise component inheritance through the native merge menu on one private Windows desktop."""
import argparse
from hashlib import md5, sha256
import json
import os
from pathlib import Path
import shutil
import sys
import traceback


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding='utf8')


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--production', type=Path, required=True, help='Production four-hole plate sets.blend')
    parser.add_argument('--winner', action='store_true', help='Also require the original A point to inherit')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('Windows private desktop required')
    binary = args.blender.resolve(strict=True)
    source = args.production.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(binary.parent) and source.suffix.lower() == '.blend'
    root.mkdir(parents=True, exist_ok=False)
    script = Path(__file__).resolve()
    original = digest(source)
    local = root / 'sets.blend'
    shutil.copyfile(source, local)
    assert digest(local) == original
    env = isolated_environment(root)
    env['AXISMELD_COLLAPSE_WINNER'] = str(int(args.winner))
    command = [str(binary), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-border', '--window-geometry', '30', '30', '1620', '960',
               '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    result = run_private(command, env, log, timeout=180)
    data = log.read_bytes()
    sys.stdout.buffer.write(data[-4600:])
    result.update(script=digest(script), binary=digest(binary), production=original, winner=args.winner,
                  unchanged=original == digest(source) == digest(local), cases=data.count(b'COLLAPSE_CASE '))
    merged = root / 'merged.blend'
    result['merged'] = digest(merged) if merged.is_file() else None
    result['passed'] = (result['returncode'] == 0 and not result['foreground'] and result['samples'] > 0
                        and result['unchanged'] and result['merged'] is not None and result['cases'] == 7
                        and b'COLLAPSE_UI_PASS' in data and b'Traceback' not in data
                        and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    write(root / 'result.json', result)
    if not result['passed']:
        raise SystemExit(1)


if not __debug__:
    raise SystemExit('Assertions required')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_sets, menubar_runtime
from bl_ui import space_axismeld_menubar as bar

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
WINNER = os.environ['AXISMELD_COLLAPSE_WINNER'] == '1'
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.edit.use_global_undo = True
C.preferences.view.show_splash = False
C.preferences.view.language = 'en_US'
C.preferences.view.use_translate_interface = False
DOMAINS = ('POINT', 'EDGE', 'FACE')
A, B, MID = (12, 5, 1), (13, 5, 1), (12.5, 5, 1)
NEIGHBORS = ('EDGE-11-5', 'EDGE-13-5', 'FACE-12-4', 'FACE-12-5',
             'FACE-11-4', 'FACE-11-5', 'FACE-13-4', 'FACE-13-5')
LOST = 'EDGE-12-5'
checks = {'winner': WINNER}


def passed(name, data):
    checks[name] = data
    write(ROOT / 'checks.json', checks)
    print('COLLAPSE_CASE', name, flush=True)


def settle(n=10):
    for _ in range(n):
        yield


def view():
    win, = C.window_manager.windows
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    return win, area, next(r for r in area.regions if r.type == 'WINDOW')


def override():
    win, area, region = view()
    return C.temp_override(window=win, area=area, region=region)


def event(key, value):
    win, _, region = view()
    win.event_simulate(type=key, value=value, x=region.x + region.width // 2, y=region.y + region.height // 2)


def shot(name):
    path = ROOT / (name + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'} and path.stat().st_size


def fingerprint(value):
    return sha256(json.dumps(value, separators=(',', ':'), allow_nan=False).encode('utf8')).hexdigest()


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def coords(element):
    verts = (element,) if isinstance(element, bmesh.types.BMVert) else element.verts
    return tuple(sorted(tuple(v.co) for v in verts))


def expected(name, collapsed):
    domain, x, y = name.split('-')
    x, y = int(x), int(y)
    points = ((x, y, 1), (x + 1, y, 1), (x, y + 1, 1), (x + 1, y + 1, 1))[:1 << DOMAINS.index(domain)]
    if collapsed:
        points = {MID if p in (A, B) else p for p in points}
    return tuple(sorted(points))


def rows():
    lookup = {name: token for token, name, _ in component_sets.rows(C)}
    assert len(lookup) == 36
    return lookup


def unique_fields(pairs):
    result = dict(pairs)
    assert len(result) == len(pairs), 'Duplicate directory field'
    return result


def canonical(records):
    # Keep record order and JSON types, independent of dictionary insertion order.
    return json.dumps(records, sort_keys=True, separators=(',', ':'), allow_nan=False)


def directory(obj):
    raw = obj.axismeld_component_sets
    assert raw.startswith('AMCS1:')
    records = json.loads(raw[6:], object_pairs_hook=unique_fields)
    assert isinstance(records, list) and len(records) == 36
    return canonical(records)


def merge_directory(original):
    """Build the expected complete directory while both original identities still exist."""
    records = json.loads(original)
    bm = mesh()
    ends = [v for v in bm.verts if v.select]
    assert [tuple(v.co) for v in ends] == [A, B]
    notes = {}
    for token, label, _, _, record in records:
        assert 'mergeCenter' not in record
        if record['domain'] != 'POINT' or 'shape' not in record:
            continue
        assert record['total'] == len(bm.verts) and record['witness'] == len(bm.faces)
        assert record['shape'][:2] == [len(bm.edges), len(bm.faces)]
        owner = record.get('owner', token)
        layer = bm.verts.layers.float_vector['.axm_' + owner + '_p']
        codes = []
        for vertex in ends:
            x, y, z = vertex[layer]
            assert -2048 <= x < 2048 and -2048 <= y < 2048
            assert x.is_integer() and y.is_integer() and z == x * x + y * y + 1
            codes.append((int(x) + 2048) | ((int(y) + 2048) << 12))
        assert codes[0] != codes[1]
        fields = ('AMMC1', token, owner, record['total'], record['topology'], record['digest'], *codes)
        check = md5('/'.join(map(str, fields)).encode('ascii'), usedforsecurity=False).hexdigest()
        record['mergeCenter'] = notes[label] = ['AMMC1', *codes, check]
    if WINNER or notes:
        assert set(notes) == {f'POINT-{x}-{y}' for x in range(10, 14) for y in range(4, 7)}
    return canonical(records), notes


def verify_merge_meta(before, after, projected, notes):
    # Older candidates may leave the directory entirely unchanged. Partial writes never qualify.
    changed = after['directory'] != before['directory']
    if WINNER:
        assert changed and len(notes) == 12
    expected_meta = dict(before, directory=projected if changed else before['directory'])
    if changed:
        lines = {f"{r.get('owner', key)}/{r['mergeCenter'][1]}/{r['mergeCenter'][2]}"
                 for key, _, _, _, r in json.loads(projected) if 'mergeCenter' in r}
        expected_meta['proof'] = 'AMMP1:0:' + ','.join(sorted(lines))
    same(after, expected_meta, 'merge-meta')
    checks['directory'] = dict(before=fingerprint(before['directory']), after=fingerprint(after['directory']),
                               additions=notes if changed else {})
    print('MERGE_CENTER_FIELDS', len(checks['directory']['additions']), flush=True)


def attributes(obj):
    data = obj.data
    assert obj['axismeld_component_sets'] == 'User-owned metadata' and data['plate_code'] == 'P04'
    return dict(directory=directory(obj), proof=getattr(data, 'axismeld_merge_proof', ''),
                groups=[g.name for g in obj.vertex_groups],
                keys=[(k.name, k.value) for k in data.shape_keys.key_blocks],
                materials=[(m.name, tuple(m.diffuse_color)) for m in data.materials],
                modifiers=[(m.name, m.type, m.show_viewport, m.show_render) for m in obj.modifiers])


def persisted():
    assert C.mode == 'OBJECT' and C.object.name == 'Plate'
    obj = C.object
    data = obj.data
    return dict(meta=attributes(obj),
                vertices=fingerprint([(tuple(v.co), [(g.group, g.weight) for g in v.groups]) for v in data.vertices]),
                edges=fingerprint([(tuple(e.vertices), e.use_seam, e.use_edge_sharp) for e in data.edges]),
                faces=fingerprint([(tuple(f.vertices), f.material_index, f.use_smooth) for f in data.polygons]),
                finish=fingerprint([v.value for v in data.attributes['finish_id'].data]),
                uv={layer.name: fingerprint([tuple(item.vector) for item in layer.uv]) for layer in data.uv_layers},
                shapes={k.name: fingerprint([tuple(v.co) for v in k.data]) for k in data.shape_keys.key_blocks})


def snapshot():
    assert C.mode == 'EDIT_MESH' and C.edit_object.name == 'Plate'
    bm = mesh()
    sequences = bm.verts, bm.edges, bm.faces
    for seq in sequences:
        seq.index_update()
    layers = {}
    for seq, store in ((bm.verts, bm.verts.layers.float_vector), (bm.edges, bm.edges.layers.int),
                       (bm.faces, bm.faces.layers.int)):
        for name in store.keys():
            if name.startswith('.axm_') or name == 'finish_id':
                layer = store[name]
                layers[name] = fingerprint([tuple(e[layer]) if isinstance(e, bmesh.types.BMVert) else e[layer] for e in seq])
    assert 'finish_id' in layers and len(layers) >= 27, layers.keys()
    weights = bm.verts.layers.deform.active
    assert weights is not None
    state = dict(mode=tuple(C.tool_settings.mesh_select_mode), flags=[fingerprint([(e.select, e.hide) for e in seq])
                                                                    for seq in sequences],
                 history=[(type(e).__name__, e.index) for e in bm.select_history],
                 active=bm.faces.active.index if bm.faces.active else None)
    return dict(selection=state, size=tuple(map(len, sequences)), meta=attributes(C.edit_object), layers=layers,
                vertices=fingerprint([(tuple(v.co), sorted(v[weights].items())) for v in bm.verts]),
                edges=fingerprint([(tuple(v.index for v in e.verts), e.seam, e.smooth) for e in bm.edges]),
                faces=fingerprint([(tuple(v.index for v in f.verts), f.material_index, f.smooth) for f in bm.faces]),
                uv={name: fingerprint([tuple(loop[bm.loops.layers.uv[name]].uv) for f in bm.faces for loop in f.loops])
                    for name in bm.loops.layers.uv.keys()},
                shapes={name: fingerprint([tuple(v[bm.verts.layers.shape[name]]) for v in bm.verts])
                        for name in bm.verts.layers.shape.keys()})


def same(actual, reference, label):
    delta = {key: (actual.get(key), reference.get(key)) for key in actual.keys() | reference.keys()
             if actual.get(key) != reference.get(key)}
    if delta:
        write(ROOT / (label + '-diff.json'), delta)
        raise AssertionError((label, sorted(delta)))


def load(name):
    path = ROOT / name
    assert bpy.ops.wm.open_mainfile('EXEC_DEFAULT', filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    yield from settle(20)
    with override():
        assert Path(bpy.data.filepath).resolve() == path and bar.enabled(C)
        assert C.object.name == 'Plate' and C.mode == 'OBJECT'
        if name == 'merged.blend':
            same(persisted(), checks['save']['asset'], 'file')
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    yield from settle(14)


def recall(name, collapsed, *, undo=False, reject=False):
    domain = name.split('-')[0]
    status = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', undo, action='SELECT', token=rows()[name],
                                           owners=component_sets.signature(C), source=menubar_runtime.source_token(C))
    print('RECALL', name, status, flush=True)
    if reject:
        assert status == {'CANCELLED'}
        return None
    assert status == {'FINISHED'}, name
    bm = mesh()
    sequence = (bm.verts, bm.edges, bm.faces)[DOMAINS.index(domain)]
    actual = [coords(e) for e in sequence if e.select]
    assert actual == [expected(name, collapsed)], (name, actual)
    assert tuple(C.tool_settings.mesh_select_mode) == tuple(d == domain for d in DOMAINS)
    return actual[0]


def verify(collapsed):
    before = snapshot()
    names = list(NEIGHBORS)
    if not collapsed:
        names.append(LOST)
    if WINNER:
        names.extend(('POINT-12-5',) if collapsed else ('POINT-12-5', 'POINT-13-5'))
    result = {name: recall(name, collapsed) for name in names}
    if collapsed:
        recall('FACE-12-5', True)
        assert len(result['FACE-12-5']) == len(result['FACE-12-4']) == 3
        reference = snapshot()
        for name in (LOST, 'POINT-13-5') if WINNER else (LOST,):
            recall(name, True, reject=True)
            same(snapshot(), reference, name + '-reject')
            result[name] = 'CANCELLED'
    after = snapshot()
    before.pop('selection')
    after.pop('selection')
    same(after, before, 'recall-attributes')
    return result


def select_pair():
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, False, False)
    bm = mesh()
    bm.select_history.clear()
    bm.faces.active = None
    for p in (A, B):
        v, = [item for item in bm.verts if tuple(item.co) == p]
        print('ENDPOINT', p, v.index, flush=True)
        v.select_set(True)
        bm.select_history.add(v)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False, loop_triangles=False)
    assert sorted(tuple(v.co) for v in bm.verts if v.select) == [A, B]


def history(label, before, after):
    for op, reference in ((bpy.ops.ed.undo, before), (bpy.ops.ed.redo, after)):
        with override():
            assert op() == {'FINISHED'}
        yield from settle()
        with override():
            same(snapshot(), reference, label + '-' + op.idname())
    passed(label, dict(before=before, after=after))


def merge():
    with override():
        select_pair()
        before = snapshot()
        assert before['size'] == (1058, 2128, 1064)
        projected, notes = merge_directory(before['meta']['directory'])
        assert bpy.ops.ed.undo_push(message='Before native merge') == {'FINISHED'}
    event('MOUSEMOVE', 'NOTHING')
    yield from settle()
    with override():
        assert bpy.ops.wm.call_menu(name='VIEW3D_MT_edit_mesh_merge') in ({'INTERFACE'}, {'FINISHED'})
    yield from settle()
    with override():
        shot('center-menu')
    for value in ('PRESS', 'RELEASE'):
        event('ONE', value)
    yield from settle(16)
    with override():
        after = snapshot()
        assert after['size'] == (1057, 2127, 1064), after['size']
        verify_merge_meta(before['meta'], after['meta'], projected, notes)
        assert [tuple(v.co) for v in mesh().verts if v.select] == [MID]
        assert not any(tuple(v.co) in (A, B) for v in mesh().verts)
        shot('center-applied')
    yield from history('merge', before, after)


def recall_history(name):
    with override():
        before = snapshot()
        assert bpy.ops.ed.undo_push(message='Before ' + name) == {'FINISHED'}
        recall(name, True, undo=True)
    yield from settle()
    with override():
        after = snapshot()
        assert before['selection'] != after['selection']
        same({**after, 'selection': before['selection']}, before, name + '-attributes')
        shot(name)
    yield from history(name, before, after)


def suite():
    yield from settle(15)
    yield from load('sets.blend')
    with override():
        passed('original', verify(False))
    yield from merge()
    yield from recall_history('EDGE-11-5')
    yield from recall_history('FACE-12-4')
    with override():
        passed('collapsed', verify(True))
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        path = ROOT / 'merged.blend'
        assert not path.exists()
        asset = persisted()
        same(asset['meta'], checks['merge']['after']['meta'], 'exit-edit-meta')
        assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
        same(persisted(), asset, 'save-asset')
        passed('save', dict(asset=asset, sha256=digest(path)))
    yield from settle()
    yield from load('merged.blend')
    with override():
        same(attributes(C.edit_object), checks['merge']['after']['meta'], 'reopened-edit-meta')
        result = verify(True)
        assert result == checks['collapsed'] and digest(path) == checks['save']['sha256']
        shot('reopened')
        passed('reopen', result)


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('COLLAPSE_UI_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=.9, persistent=True)
