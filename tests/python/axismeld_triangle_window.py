# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise native triangle CENTER on a private Windows desktop, with real edit-mode undo."""

import argparse
from hashlib import md5, sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback

SCRIPT = Path(__file__).resolve()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, allow_nan=False, indent=2), encoding='utf8')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--input', type=Path, help='Existing triangle_writer output directory')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('Windows private desktop required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(binary.parent)
    root.mkdir(parents=True, exist_ok=False)
    if args.input:
        source = args.input.resolve(strict=True)
    else:
        source = root / 'writer'
        subprocess.run([sys.executable, '-B', str(fixtures / 'axismeld_triangle_writer.py'),
                        '--blender', str(binary), '--output', str(source), '--writer-only'], check=True)
    report = json.loads((source / 'result.json').read_text(encoding='utf8'))
    assert report['passed'] is True
    seeds = {}
    for k in (1, 2):
        name = f'seed{k}.blend'
        original = source / name
        assert original.is_file() and not original.is_symlink()
        seeds[name] = digest(original)
        assert report['files'][name] == seeds[name]
        shutil.copyfile(original, root / name)
        assert digest(root / name) == seeds[name]
    env = isolated_environment(root)
    command = [str(binary), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-border', '--window-geometry', '30', '30', '1620', '960',
               '--python-exit-code', '1', '--python', str(SCRIPT)]
    log = root / 'events.log'
    status = run_private(command, env, log, timeout=240)
    data = log.read_bytes()
    sys.stdout.buffer.write(data[-3000:])
    unchanged = all(digest(root / name) == digest(source / name) == code for name, code in seeds.items())
    files = {p.name: digest(p) for p in root.glob('merged*.blend')}
    status.update(script=digest(SCRIPT), binary=digest(binary), seeds=seeds, files=files, unchanged=unchanged,
                  cases=data.count(b'TRIANGLE_WINDOW_CASE '))
    status['passed'] = (status['returncode'] == status['foreground'] == 0 and status['samples'] > 0 and unchanged
                        and status['cases'] == 6 and set(files) == {'merged1.blend', 'merged2.blend'}
                        and b'TRIANGLE_WINDOW_PASS' in data and b'Traceback' not in data
                        and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    write(root / 'result.json', status)
    if not status['passed']:
        raise SystemExit(1)


if not __debug__:
    raise SystemExit('Enable assertions')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_sets, menubar_runtime

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.edit.use_global_undo = True
C.preferences.view.show_splash = False
C.preferences.view.language = 'en_US'
C.preferences.view.use_translate_interface = False

A, B, M = (-1, -1, -1), (-1, -1, 1), (-1, -1, 0)
DIR = 'axismeld_component_sets'
USER = 'AMCS1:artist-owned'
ACTIVE = 'ArtistVector'
HIDDEN = '.artist_private'
TWIN = 'LinkedCopy'
CHECKS = {}


def fingerprint(value):
    return sha256(json.dumps(value, separators=(',', ':'), sort_keys=True, allow_nan=False).encode()).hexdigest()


def passed(key, data):
    CHECKS[key] = data
    write(ROOT / 'checks.json', CHECKS)
    print('TRIANGLE_WINDOW_CASE', key, flush=True)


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


def shot(label):
    path = ROOT / (label + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'} and path.stat().st_size


def same(actual, expected, label):
    if actual == expected:
        return
    changed = sorted(k for k in actual.keys() | expected.keys() if actual.get(k) != expected.get(k))
    write(ROOT / (label + '-diff.json'), dict(changed=changed, actual=actual, expected=expected))
    raise AssertionError((label, changed))


def bm():
    return bmesh.from_edit_mesh(C.edit_object.data)


def records(text):
    def unique(pairs):
        result = dict(pairs)
        assert len(pairs) == len(result)
        return result

    assert text.startswith('AMCS1:')
    return json.loads(text[6:], object_pairs_hook=unique)


def prepare(k):
    obj = C.object
    assert C.mode == 'OBJECT' and obj.type == 'MESH' and len(records(getattr(obj, DIR))) == 11 + 3*k
    for other in C.scene.objects:
        other.select_set(other == obj)
        if other != obj:
            other.hide_set(True)
    data = obj.data
    data['axismeld_merge_proof'] = 'Artist proof'
    active = data.attributes.new(ACTIVE, 'FLOAT_VECTOR', 'POINT')
    for item in active.data:
        item.vector = (0.25, -1.5, 37)
    hidden = data.attributes.new(HIDDEN, 'INT', 'FACE')
    for item in hidden.data:
        item.value = 41
    data.attributes.active = data.attributes[ACTIVE]
    twin = obj.copy()
    twin.name = TWIN
    C.scene.collection.objects.link(twin)
    C.view_layer.update()
    twin.select_set(False)
    twin.hide_set(True)
    assert twin.name == TWIN and twin.data == data and getattr(twin, DIR) == getattr(obj, DIR)


def metadata():
    obj = C.object
    twin = C.scene.objects[TWIN]
    assert twin.hide_get() and obj != twin and twin.data == obj.data
    assert obj[DIR] == obj.data[DIR] == twin[DIR] == USER
    attrs = obj.data.attributes
    assert attrs.active and attrs.active.name == ACTIVE, (
        obj.name, attrs.active_index, getattr(attrs.active, 'name', None), list(attrs.keys()),
        obj.data.axismeld_merge_proof, len(getattr(obj, DIR)), C.mode)
    assert obj.data['axismeld_merge_proof'] == 'Artist proof'
    return dict(object=obj.name, active=attrs.active.name, directory=getattr(obj, DIR), sibling=getattr(twin, DIR),
                proof=obj.data.axismeld_merge_proof)


def snapshot():
    assert C.mode == 'EDIT_MESH' and len(C.objects_in_mode) == 1
    mesh = bm()
    seqs = mesh.verts, mesh.edges, mesh.faces
    for seq in seqs:
        seq.index_update()
    layers = {}
    stores = ((mesh.verts, mesh.verts.layers.float_vector, True), (mesh.verts, mesh.verts.layers.float, False),
              (mesh.edges, mesh.edges.layers.int, False), (mesh.faces, mesh.faces.layers.int, False))
    for seq, store, vector in stores:
        for name in store.keys():
            if name.startswith('.axm_') or name in (ACTIVE, HIDDEN, DIR):
                layer = store[name]
                layers[name] = [tuple(el[layer]) if vector else el[layer] for el in seq]
    assert layers[DIR] == [37.0] * len(mesh.verts) and layers[HIDDEN] == [41] * len(mesh.faces)
    assert layers[ACTIVE] == [(0.25, -1.5, 37)] * len(mesh.verts)
    assert sum(key.startswith('.axm_') for key in layers) >= 10
    selection = dict(mode=tuple(C.tool_settings.mesh_select_mode),
                     history=[(type(el).__name__, el.index) for el in mesh.select_history],
                     flags=[[(e.select, e.hide) for e in seq] for seq in seqs],
                     face=mesh.faces.active.index if mesh.faces.active else None)
    return dict(meta=metadata(), selection=selection, layers=layers, size=tuple(map(len, seqs)),
                points=[tuple(v.co) for v in mesh.verts], edges=[tuple(v.index for v in e.verts) for e in mesh.edges],
                faces=[tuple(v.index for v in f.verts) for f in mesh.faces])


def persisted():
    assert C.mode == 'OBJECT'
    data = C.object.data
    layers = {}
    for attr in data.attributes:
        if attr.name.startswith('.axm_') or attr.name in (ACTIVE, HIDDEN, DIR):
            values = [tuple(el.vector) if attr.data_type == 'FLOAT_VECTOR' else el.value for el in attr.data]
            layers[attr.name] = (attr.domain, attr.data_type, values)
    return dict(meta=metadata(), layers=layers, points=[tuple(v.co) for v in data.vertices],
                edges=[tuple(e.vertices) for e in data.edges], faces=[tuple(p.vertices) for p in data.polygons])


def select(order):
    C.tool_settings.mesh_select_mode = (True, False, False)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    mesh = bm()
    mesh.select_history.clear()
    mesh.faces.active = None
    mesh.verts.index_update()
    ranks = {p: i - 2 for i, p in enumerate(order)}
    mesh.verts.sort(key=lambda v: ranks.get(tuple(v.co), v.index))
    mesh.verts.index_update()
    for point in reversed(order):
        v, = [v for v in mesh.verts if tuple(v.co) == point]
        v.select_set(True)
        mesh.select_history.add(v)
    mesh.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=True)
    assert tuple(tuple(v.co) for v in mesh.verts if v.select) == order
    assert tuple(tuple(v.co) for v in mesh.select_history) == order[::-1]


def expected(before):
    rows = records(before['meta']['directory'])
    averages = {}
    for token, _, _, _, record in rows:
        owner = record.get('owner', token)
        layer = '.axm_' + owner + '_p'
        pair = before['layers'][layer][:2]
        codes = []
        for x, y, z in pair:
            assert -2048 <= x < 2048 and -2048 <= y < 2048
            assert x.is_integer() and y.is_integer() and z == x*x + y*y + 1
            codes.append((int(x) + 2048) | ((int(y) + 2048) << 12))
        assert codes[0] != codes[1] and 'mergeCenter' not in record and 'mergeTriangle' not in record
        payload = ('AMMT1', token, owner, record['total'], record['topology'], record['digest'], *codes)
        checksum = md5('/'.join(map(str, payload)).encode('ascii')).hexdigest()
        record['mergeTriangle'] = ['AMMT1', *codes, checksum]
        averages[layer] = tuple((x + y)/2 for x, y in zip(*pair))
    return rows, averages


def load(path):
    assert bpy.ops.wm.open_mainfile('EXEC_DEFAULT', filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    yield from settle(20)
    with override():
        assert C.mode == 'OBJECT' and Path(bpy.data.filepath).resolve() == path


def edit():
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}


def trace_active(event):
    obj = C.edit_object
    if obj is None:
        print('ATTRIBUTE', event, C.mode, flush=True)
        return
    attrs = obj.data.attributes
    print('ATTRIBUTE', event, obj.session_uid, obj.data.session_uid, obj.data.is_editmode,
          attrs.active_index, getattr(attrs.active, 'name', None), attrs.find(ACTIVE),
          len(getattr(obj, DIR)), len(obj.data.axismeld_merge_proof), flush=True)


def history_pre(*_args):
    trace_active('pre')


def history_post(*_args):
    trace_active('post')


def merge(k, reverse):
    label = f'k{k}-' + ('BA' if reverse else 'AB')
    order = (B, A) if reverse else (A, B)
    with override():
        select(order)
        before = snapshot()
        assert before['size'] == (8, 12 + k, 6 + k) and tuple(before['points'][:2]) == order
        projected, averages = expected(before)
        assert len(projected) == 11 + 3*k
        assert before['meta']['directory'] == before['meta']['sibling']
        assert bpy.ops.ed.undo_push(message='Before triangle CENTER') == {'FINISHED'}
    event('MOUSEMOVE', 'NOTHING')
    yield from settle()
    with override():
        assert bpy.ops.wm.call_menu(name='VIEW3D_MT_edit_mesh_merge') in ({'INTERFACE'}, {'FINISHED'})
    yield from settle()
    with override():
        shot(label + '-menu')
    for value in ('PRESS', 'RELEASE'):
        event('ONE', value)
    yield from settle(16)
    with override():
        after = snapshot()
        assert after['size'] == (7, 11, 6), after['size']
        assert [tuple(v.co) for v in bm().verts if v.select] == [M]
        assert all(e.is_contiguous and e.is_manifold for e in bm().edges)
        assert set(after['points']) == (set(before['points']) - {A, B}) | {M}
        assert after['layers'].keys() == before['layers'].keys()
        center = after['points'].index(M)
        assert all(after['layers'][name][center] == mean for name, mean in averages.items())
        raw = after['meta']['directory']
        assert raw != before['meta']['directory'] and fingerprint(records(raw)) == fingerprint(projected)
        assert not before['meta']['proof']
        lines = {f"{r.get('owner', key)}/{r['mergeTriangle'][1]}/{r['mergeTriangle'][2]}"
                 for key, _, _, _, r in projected}
        proof = f'AMMP1:{k}:' + ','.join(sorted(lines))
        same(after['meta'], dict(before['meta'], directory=raw, proof=proof), label + '-metadata')
        shot(label + '-merged')
    # The menu operation itself must own the undo step. Never push a post-merge snapshot.
    history = [('undo', before), ('redo', after)]
    if not reverse:
        history.append(('undo', before))
    for i, (op, target) in enumerate(history):
        with override():
            pre = getattr(bpy.app.handlers, op + '_pre')
            post = getattr(bpy.app.handlers, op + '_post')
            pre.append(history_pre)
            post.append(history_post)
            try:
                trace_active('before')
                assert getattr(bpy.ops.ed, op)() == {'FINISHED'}
                trace_active('returned')
            finally:
                pre.remove(history_pre)
                post.remove(history_post)
        yield from settle()
        with override():
            print('HISTORY', label, i, op, C.object.name, C.object.data.name,
                  len(bm().verts), C.object.data.attributes.active_index, flush=True)
            same(snapshot(), target, f'{label}-{i}-{op}')
    passed(label, dict(before=before, after=after, operations=[op for op, _ in history]))
    return after


def recall(label, accepted):
    token, = [t for t, name, _ in component_sets.rows(C) if name == label]
    status = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', False, action='SELECT', token=token,
                                           owners=component_sets.signature(C), source=menubar_runtime.source_token(C))
    assert status == ({'FINISHED'} if accepted else {'CANCELLED'}), (label, status)


def verify_members():
    # The second merge has B before A in BMesh order, and A before B in selection history.
    before = snapshot()
    recall('pointB', True)
    assert [tuple(v.co) for v in bm().verts if v.select] == [M]
    current = snapshot()
    same(dict(current, selection=before['selection']), before, 'winner-preservation')
    for label in ('pointA', 'gone', 'lost0'):
        recall(label, False)
        same(snapshot(), current, 'rejected-' + label)
    return current


def case(k):
    yield from load(ROOT / f'seed{k}.blend')
    with override():
        prepare(k)
        edit()
    yield from settle(14)
    first = yield from merge(k, False)
    second = yield from merge(k, True)
    assert first['meta']['directory'] != second['meta']['directory']
    path = ROOT / f'merged{k}.blend'
    with override():
        selected = verify_members()
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        asset = persisted()
        same(asset['meta'], second['meta'], 'exit-edit')
        same({key: values for key, (_, _, values) in asset['layers'].items()}, selected['layers'], 'exit-layers')
        assert not path.exists()
        assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
        same(persisted(), asset, 'saved')
        checksum = digest(path)
    yield from settle()
    yield from load(path)
    with override():
        same(persisted(), asset, 'reopened')
        edit()
    yield from settle(12)
    with override():
        same(snapshot()['layers'], selected['layers'], 'reopened-edit')
        same(snapshot()['meta'], second['meta'], 'reopened-directory')
        verify_members()
        shot(f'k{k}-reopened')
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        C.object.select_set(False)
        twin = C.scene.objects[TWIN]
        twin.hide_set(False)
        twin.select_set(True)
        C.view_layer.objects.active = twin
        edit()
    yield from settle()
    with override():
        assert C.edit_object.name == TWIN and getattr(C.edit_object, DIR) == second['meta']['sibling']
        selection = [(v.select, v.hide) for v in bm().verts]
        recall('pointB', False)
        assert selection == [(v.select, v.hide) for v in bm().verts]
        assert digest(path) == checksum
        passed(f'k{k}-reopen', dict(file=checksum, asset=fingerprint(asset), unprovenCopy='CANCELLED'))


def suite():
    yield from settle(15)
    for k in (1, 2):
        yield from case(k)


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('TRIANGLE_WINDOW_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=.9, persistent=True)
