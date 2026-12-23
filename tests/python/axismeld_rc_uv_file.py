# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""L05. Save multi-tile UVs in each real interface and inspect in a fresh process."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
MODES = ('maya', 'native')


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def write(path, data):
    with path.open('x', encoding='utf8') as stream:
        json.dump(data, stream, indent=2, allow_nan=False)


def read(path):
    return json.loads(path.read_bytes())


def launch():
    sys.path.insert(0, str(SCRIPT.parent))
    from axismeld_monitor_runner import isolated_environment, run_private

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--only', choices=MODES)
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and Python assertions required')
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    binary = digest(exe)
    results = {}
    for mode in ([args.only] if args.only else MODES):
        folder = root / mode
        folder.mkdir()
        # The processes share only this test's disposable preferences and files.
        env = isolated_environment(folder)
        env.update(AXM_UV_MODE=mode, LOCALAPPDATA=str(folder / 'local'))
        project = folder / 'tiles.blend'
        duplicate = folder / 'same-path.blend'
        library = folder / 'library.blend'
        stages = {}
        for phase in ('save', 'reopen', 'copy-reopen'):
            env['AXM_UV_PHASE'] = phase
            cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--window-geometry', '30', '30', '1440', '900']
            if phase != 'save':
                cmd.append(str(project if phase == 'reopen' else duplicate))
            cmd.extend(['--python-exit-code', '1', '--python', str(SCRIPT)])
            log = folder / (phase + '.log')
            status = run_private(cmd, env, log, timeout=150)
            text = log.read_text(encoding='utf8', errors='replace')
            print(text[-1000:], flush=True)
            status.update(logSha256=digest(log), phase=phase)
            write(folder / (phase + '-process.json'), status)
            assert status['samples'] and status['foreground'] == status['returncode'] == 0, log
            assert text.rstrip().endswith('Blender quit') and f'UV_FILE_OK {mode} {phase}' in text.splitlines()
            if phase == 'save':
                assert f'UV_RECOVERY_OK {mode}' in text.splitlines()
                assert f'UV_SAME_PATH_OK {mode}' in text.splitlines()
            assert not any(s in text for s in ('Traceback', 'BLI_assert', 'ERROR runtime property', 'Not freed memory'))
            assert binary == digest(exe) and digest(library) == read(folder / 'before.json')['librarySha256']
            stages[phase] = digest(project), digest(duplicate)
        assert stages['save'] == stages['reopen'] == stages['copy-reopen']
        assert read(folder / 'save.json') == read(folder / 'reopen.json') == read(folder / 'copy-reopen.json')
        results[mode] = dict(blendSha256=stages['save'][0], copySha256=stages['save'][1], librarySha256=digest(library),
                             observedSha256=digest(folder / 'reopen.json'))
        write(folder / 'result.json', results[mode])
    if not args.only:
        assert read(root / 'maya/before.json')['meshes'] == read(root / 'native/before.json')['meshes']
    status = 'PARTIAL_PASS' if args.only else 'PASS'
    write(root / 'result.json', dict(status=status, binarySha256=binary, scriptSha256=digest(SCRIPT), modes=results))
    print(status, root / 'result.json')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bmesh
import bpy
from axismeld.commands import PRESET_NAME
from axismeld.uv_editor import save


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
MODE = os.environ['AXM_UV_MODE']
PHASE = os.environ['AXM_UV_PHASE']
LIBRARY = ROOT / 'library.blend'
PROJECT = ROOT / 'tiles.blend'
COPY = ROOT / 'same-path.blend'
BLOCKED = ROOT / 'occupied'
NATIVE = MODE == 'native'
DONE = {'FINISHED'}


def create():
    def mesh(name, offset, uv=True):
        data = bpy.data.meshes.new(name)
        data.from_pydata([(x, y, 0) for y in range(2) for x in range(4)], [],
                         [(i, i + 1, i + 5, i + 4) for i in range(3)])
        data.update()
        if uv:
            for index, title in enumerate(('Tiles', 'Bake')):
                layer = data.uv_layers.new(name=title)
                for loop in data.loops:
                    x, y = loop.vertex_index % 4, loop.vertex_index // 4
                    # Tiles has continuous corners across 1001/1002 and a cut into 1013.
                    if index == 0:
                        pair = (.625 + .5 * x + (.75 if loop.index >= 8 else 0),
                                .125 + .5 * y + (1 if loop.index >= 8 else 0))
                    else:
                        pair = (3.125 + .25 * x, 1.75 + .5 * y)
                    layer.uv[loop.index].vector = (pair[0] + offset / 32, pair[1])
            data.uv_layers.active_index = 1
        for edge in data.edges:
            edge.use_seam = sorted(edge.vertices) == [1, 5] or (edge.index + offset) % 4 == 0
        data.update()
        return data

    def link(name, data):
        obj = bpy.data.objects.new(name, data)
        C.scene.collection.objects.link(obj)
        return obj

    src = mesh('ReadOnly', 3)
    bpy.data.libraries.write(str(LIBRARY), {src}, fake_user=True)
    bpy.data.meshes.remove(src)
    library_hash = digest(LIBRARY)
    with bpy.data.libraries.load(str(LIBRARY), link=True) as (_, linked):
        linked.meshes = ['ReadOnly']
    link('External', linked.meshes[0])
    shared = mesh('SharedTiles', 0)
    # A removed uv_seam shifts all following attribute indices. Keep the original
    # property selected, even when there is another editable row at its old index.
    shared.attributes.new('paint source', 'BOOLEAN', 'EDGE').data[0].value = True
    shared.attributes.new('paint neighbor', 'BOOLEAN', 'EDGE')
    shared.attributes.active = shared.attributes['paint source']
    link('Primary', shared)
    link('Instance', shared)
    hidden = mesh('HiddenTiles', 1)
    hidden.attributes.active = hidden.attributes['uv_seam']
    link('Hidden', hidden).hide_viewport = True
    link('NoUV', mesh('WithoutMap', 2, uv=False))
    C.view_layer.update()
    return library_hash


def snapshot():
    objects = bpy.data.objects
    assert objects['Primary'].data == objects['Instance'].data and objects['Primary'].data.users == 2
    assert objects['Hidden'].hide_viewport and not objects['Hidden'].visible_get()
    result = {}
    for name in ('Primary', 'Hidden', 'NoUV', 'External'):
        data = objects[name].data
        if name == 'External':
            assert data.library and not data.is_editable
            assert Path(bpy.path.abspath(data.library.filepath)).samefile(LIBRARY)
        else:
            assert data.is_editable and data.library is None
        maps = {layer.name: [list(item.vector) for item in layer.uv] for layer in data.uv_layers}
        if name == 'NoUV':
            assert not maps
        else:
            assert list(maps) == ['Tiles', 'Bake'] and data.uv_layers.active.name == 'Bake'
            assert all(len(values) == 12 for values in maps.values())
            assert {1001 + int(u) + 10 * int(v) for u, v in maps['Tiles']} == {1001, 1002, 1013}
            assert maps['Tiles'][1] == maps['Tiles'][4] and maps['Tiles'][5] != maps['Tiles'][8]
        if name == 'Primary':
            assert data.attributes['paint source'].data[0].value
            assert not data.attributes['paint neighbor'].data[0].value
            assert data.attributes.active.name == 'paint source'
        result[name] = dict(mesh=data.name, loops=[p.vertex_index for p in data.loops], maps=maps,
                            edges=[list(e.vertices) for e in data.edges], flags=[e.use_seam for e in data.edges])
    return dict(meshes=result, librarySha256=digest(LIBRARY))


def checked_save(path, *, copy=False, fail=False, pre=None, nested=False, current=False):
    """Observe actual callbacks after AxisMeld, including the outer flag after re-entry."""
    assert bpy.app._axismeld_save_as_copy is None and not save._pending
    events = []
    handlers = bpy.app.handlers
    filename = str(path) if path else ''
    inner = str(ROOT / 'nested.blend')

    def record(stage, target):
        flag = bpy.app._axismeld_save_as_copy
        assert type(flag) is bool
        events.append((stage, target, flag, len(save._pending)))

    def before(target):
        record('pre', target)
        if target == filename:
            if nested:
                assert bpy.ops.wm.save_as_mainfile(filepath=inner, copy=True) == DONE
                record('resume', target)
            if pre:
                pre()
                record('modified', target)

    def after(target):
        record('post', target)

    def failed(target):
        record('fail', target)

    probes = ((handlers.save_pre, before), (handlers.save_post, after), (handlers.save_post_fail, failed))
    for group, fn in probes:
        group.append(fn)
    try:
        if path is None:
            assert copy and bpy.ops.wm.save_homefile('EXEC_DEFAULT') == DONE
        elif current:
            assert not copy and Path(bpy.data.filepath).samefile(path)
            assert bpy.ops.wm.save_mainfile('EXEC_DEFAULT') == DONE
        else:
            try:
                result = bpy.ops.wm.save_as_mainfile(filepath=filename, copy=copy)
                assert result == ({'CANCELLED'} if fail else DONE), result
            except RuntimeError as error:
                if not fail or path.name not in str(error):
                    raise
    finally:
        for group, fn in probes:
            group.remove(fn)
    expected = [('pre', filename, copy, 1)]
    if nested:
        expected.extend([('pre', inner, True, 2), ('post', inner, True, 1), ('resume', filename, copy, 1)])
    if pre:
        expected.append(('modified', filename, copy, 1))
    expected.append(('fail' if fail else 'post', filename, copy, 0))
    print('UV_SAVE_EVENTS', MODE, events, flush=True)
    assert events == expected, (events, expected)
    assert bpy.app._axismeld_save_as_copy is None and not save._pending


def save_recovery(before):
    """A later add-on callback can discard a temporary mesh while our snapshot is pending."""
    hidden = bpy.data.objects['Hidden'].data
    assert hidden.attributes.active.name == 'uv_seam'
    BLOCKED.write_bytes(b'keep')
    checked_save(BLOCKED / 'fail.blend', fail=True)
    assert BLOCKED.read_bytes() == b'keep' and snapshot() == before
    assert hidden.attributes.active.name == 'uv_seam' and not save._pending

    transient = bpy.data.objects['Primary'].data.copy()
    transient.name = 'ZZ transient mesh'
    transient.use_fake_user = True
    replaced = []

    def discard():
        name = transient.name
        uid = transient.session_uid
        bpy.data.meshes.remove(transient)
        replacement = bpy.data.objects['Primary'].data.copy()
        replacement.name = name
        assert replacement.name == name and replacement.session_uid != uid
        if attr := replacement.attributes.get('uv_seam'):
            replacement.attributes.remove(attr)
        replaced.append(replacement)

    try:
        checked_save(ROOT / 'copy.blend', copy=True, pre=discard)
        assert len(replaced) == 1 and replaced[0].attributes.get('uv_seam') is None
        assert Path(bpy.data.filepath).samefile(COPY)
        assert snapshot() == before and hidden.attributes.active.name == 'uv_seam'
    finally:
        for replacement in replaced:
            bpy.data.meshes.remove(replacement)
    print('UV_RECOVERY_OK', MODE, flush=True)


ORDER_NAMES = ('ObjectOrder', 'EditOrder')


def edge_state(data):
    if data.is_editmode:
        bm = bmesh.from_edit_mesh(data)
        bm.verts.index_update()
        return [(tuple(sorted(v.index for v in e.verts)), e.seam) for e in bm.edges]
    return [(tuple(sorted(e.vertices)), e.use_seam) for e in data.edges]


def order_snapshot():
    result = {}
    for name in ORDER_NAMES:
        data = bpy.data.objects[name].data
        assert not data.is_editmode and data.uv_layers.active.name == 'Bake'
        # Join attributes and UV corners to their real geometry, independent of storage order.
        paint = data.attributes['paint source']
        edges = sorted([list(pair), seam, paint.data[i].value]
                       for i, (pair, seam) in enumerate(edge_state(data)))
        maps = {layer.name: sorted([loop.vertex_index, *layer.uv[loop.index].vector] for loop in data.loops)
                for layer in data.uv_layers}
        result[name] = dict(edges=edges, maps=maps)
    return result


def same_path_copy(before):
    """Force both storage paths through a post-strip reorder and verify real edge identity."""
    assert Path(bpy.data.filepath).samefile(COPY) and C.mode == 'OBJECT'
    assert bpy.ops.object.select_all(action='DESELECT') == DONE
    for name in ORDER_NAMES:
        mesh = bpy.data.objects['Primary'].data.copy()
        obj = bpy.data.objects.new(name, mesh)
        C.scene.collection.objects.link(obj)
        for edge in mesh.edges:
            edge.use_seam = edge.index == 0
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    saved = order_snapshot()
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert C.edit_object == obj

    for fail in (True, False):
        original = {name: edge_state(bpy.data.objects[name].data) for name in ORDER_NAMES}
        # A later handler adds a marking on failure. It must survive restoration.
        extra = {name: rows[2][0] for name, rows in original.items()} if fail else {}

        def reorder():
            for name in ORDER_NAMES:
                data = bpy.data.objects[name].data
                assert data.is_editmode == (name == 'EditOrder')
                rows = edge_state(data)
                assert rows == [(pair, seam and NATIVE) for pair, seam in original[name]]
                edit = data.is_editmode
                bm = bmesh.from_edit_mesh(data) if edit else bmesh.new()
                try:
                    if not edit:
                        bm.from_mesh(data)
                    bm.verts.index_update()
                    bm.edges.index_update()
                    if fail:
                        for edge in bm.edges:
                            if tuple(sorted(v.index for v in edge.verts)) == extra[name]:
                                edge.seam = True
                    bm.edges.sort(key=lambda edge: -edge.index)
                    bm.edges.index_update()
                    if edit:
                        bmesh.update_edit_mesh(data, loop_triangles=False, destructive=True)
                    else:
                        bm.to_mesh(data)
                        data.update()
                finally:
                    if not edit:
                        bm.free()
                assert [p for p, _ in edge_state(data)] == [p for p, _ in reversed(rows)], name

        checked_save(BLOCKED / 'fail.blend' if fail else COPY, copy=True, fail=fail, pre=reorder)
        assert C.mode == 'EDIT_MESH' and C.edit_object == obj and Path(bpy.data.filepath).samefile(COPY)
        assert snapshot() == before and BLOCKED.read_bytes() == b'keep'
        assert bpy.data.objects['Hidden'].data.attributes.active.name == 'uv_seam'
        for name in ORDER_NAMES:
            actual = edge_state(bpy.data.objects[name].data)
            wanted = {pair for pair, marked in original[name] if marked}
            if fail:
                wanted.add(extra[name])
                next(row for row in saved[name]['edges'] if row[0] == list(extra[name]))[1] = True
            assert {pair for pair, marked in actual if marked} == wanted, (name, actual, wanted)
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    assert order_snapshot() == saved
    write(ROOT / 'order-memory.json', saved)
    print('UV_SAME_PATH_OK', MODE, flush=True)


def suite():
    assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.app.factory_startup
    assert MODE in MODES and PHASE in ('save', 'reopen', 'copy-reopen') and '--disable-autoexec' in sys.argv
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.utils.user_resource('CONFIG')).resolve() == ROOT / 'user/config'
    assert Path(save.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent)
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = False
    main, = (w for w in C.window_manager.windows if not w.parent)
    if PHASE == 'save':
        assert not bpy.data.filepath and not PROJECT.exists() and not LIBRARY.exists()
        if NATIVE:
            with C.temp_override(window=main):
                assert bpy.ops.screen.userpref_show(section='INTERFACE') == DONE
            yield .5
            pref, area = next((w, a) for w in C.window_manager.windows for a in w.screen.areas
                              if a.type == 'PREFERENCES')
            with C.temp_override(window=pref, area=area):
                assert bpy.ops.wm.axismeld_interface_mode(native=True) == DONE
            yield .5
            with C.temp_override(window=pref, area=area):
                assert bpy.ops.wm.save_userpref() == DONE
                assert bpy.ops.wm.window_close() == DONE
            yield .5
    else:
        assert bpy.data.filepath and Path(bpy.data.filepath).samefile(PROJECT if PHASE == 'reopen' else COPY)
    with C.temp_override(window=main):
        assert C.preferences.view.use_axismeld_blender_ui == NATIVE
        assert C.window_manager.keyconfigs.active.name == ('Blender' if NATIVE else PRESET_NAME)
        assert save._enabled(C) == (not NATIVE) and save.before_save in bpy.app.handlers.save_pre
        assert bpy.app._axismeld_save_as_copy is None
        if PHASE == 'save':
            try:
                bpy.app._axismeld_save_as_copy = True
            except (TypeError, AttributeError):
                pass
            else:
                raise AssertionError('Save mode must be read-only')
            assert not COPY.exists() and not (ROOT / 'user/config/startup.blend').exists()
            checked_save(None, copy=True)
            checked_save(COPY, nested=True)
            original = create()
            before = snapshot()
            assert before['librarySha256'] == original
            assert all(0 < sum(row['flags']) < len(row['edges']) for row in before['meshes'].values())
            write(ROOT / 'before.json', before)
            save_recovery(before)
            same_path_copy(before)
            checked_save(PROJECT)
            if not NATIVE:
                assert not any(e.use_seam for e in bpy.data.objects['Primary'].data.edges)
                bpy.data.objects['Primary'].data.edges[0].use_seam = True
            checked_save(PROJECT, current=True)
        elif C.mode == 'EDIT_MESH':
            assert C.edit_object.name == 'EditOrder' and bpy.ops.object.mode_set(mode='OBJECT') == DONE
        order = read(ROOT / 'order-memory.json')
        if not NATIVE:
            for row in order.values():
                for edge in row['edges']:
                    edge[1] = False
        assert order_snapshot() == order, (MODE, PHASE, order_snapshot(), order)
        expected = read(ROOT / 'before.json')
        if not NATIVE:
            for name in ('Primary', 'Hidden'):
                row = expected['meshes'][name]
                row['flags'] = [False] * len(row['edges'])
        observed = snapshot()
        write(ROOT / (PHASE + '.json'), observed)
        assert observed['librarySha256'] == expected['librarySha256'] and not save._pending
        for name, row in expected['meshes'].items():
            for key, value in row.items():
                assert observed['meshes'][name][key] == value, (MODE, PHASE, name, key)
        print('UV_FILE_OK', MODE, PHASE, flush=True)


steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender('EXEC_DEFAULT')


bpy.app.timers.register(tick, first_interval=1.2)
