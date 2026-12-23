# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the Sets sidebar on a private desktop, then verify the saved file in isolation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import traceback


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def launch():
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--language', choices=('en_US', 'zh_HANS'), default='en_US')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('Windows private desktop required')
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_EDITOR_LANGUAGE'] = args.language
    common = ['--offline-mode', '--disable-autoexec', '--python-exit-code', '1', '--python',
              str(Path(__file__).resolve())]
    cmd = [str(binary), '--window-border', '--window-geometry', '30', '30', '1620', '960', *common]
    log = root / 'events.log'
    result = run_private(cmd, env, log, timeout=150)
    result.update(binarySha256=digest(binary), language=args.language, passed=False)
    data = log.read_bytes()
    result['cases'] = data.count(b'EDITOR_CASE ')
    report = root / 'result.json'
    report.write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if (result['returncode'] or result['foreground'] or not result['samples'] or
            b'EDITOR_GUI_PASS' not in data or b'Traceback' in data or b'Not freed memory blocks' in data):
        raise SystemExit(1)

    path = root / 'editor.blend'
    result['blendSha256'] = digest(path)
    verify = root / 'verify'
    verify.mkdir()
    log = verify / 'events.log'
    with log.open('xb') as stream:
        proc = subprocess.run([str(binary), '--background', '--factory-startup', *common],
                              cwd=verify, env=isolated_environment(verify),
                              stdout=stream, stderr=subprocess.STDOUT, timeout=120)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    result['verifyReturncode'] = proc.returncode
    result['passed'] = (proc.returncode == 0 and b'EDITOR_FILE_PASS' in data and
                        b'Traceback' not in data and b'Not freed memory blocks' not in data and
                        digest(path) == result['blendSha256'])
    report.write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_sets, menubar_runtime, quick_sets
from bl_ui import space_axismeld_sets as editor

C = bpy.context
FOLDER = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ROOT = FOLDER.parent if bpy.app.background else FOLDER
LANGUAGE = os.environ.get('AXISMELD_EDITOR_LANGUAGE', 'en_US')
SEARCH = 'TemporaryQuery_D3B76C'
CONTROL = 'ArtistField_029DE4'
assert __debug__ and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(FOLDER)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False


def passed(name):
    print('EDITOR_CASE', name, flush=True)


def settle(n=10):
    for _ in range(n):
        yield


def view(win):
    return max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)


def region(area, kind):
    return next(r for r in area.regions if r.type == kind)


def override(win, kind='WINDOW'):
    area = view(win)
    return C.temp_override(window=win, area=area, region=region(area, kind))


def shot(name):
    path = ROOT / f'{LANGUAGE}-{name}.png'
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'} and path.stat().st_size


def sidebar(win, page):
    area = view(win)
    ui = region(area, 'UI')
    if page:
        assert area.spaces.active.show_region_ui and ui.width > 80
        assert ui.active_panel_category == page, (ui.active_panel_category, page)
    else:
        assert not area.spaces.active.show_region_ui or ui.width < 48, ui.width


def panel(action, token='', *, source=None, expected='FINISHED'):
    source = menubar_runtime.source_token(C) if source is None else source
    args = {'token': token} if token else {}
    result = bpy.ops.object.axismeld_set_editor('EXEC_DEFAULT', source=source, action=action, **args)
    assert result == {expected}, (action, result)


def browser():
    state = editor.state(C)
    assert state is not None
    return state


def directory():
    return component_sets.rows(C) if C.mode == 'EDIT_MESH' else quick_sets.rows(C.scene)


def token_for(label):
    token, = [row[0] for row in directory() if row[1] == label]
    return token


def edit(action, token='', name=''):
    op = bpy.ops.mesh.axismeld_component_set if C.mode == 'EDIT_MESH' else bpy.ops.object.axismeld_quick_set
    result = op('EXEC_DEFAULT', True, source=menubar_runtime.source_token(C), action=action, token=token, name=name)
    assert result == {'FINISHED'}, (action, result)


def single(token, obj, kind, *, expected='FINISHED'):
    previous = observation()
    op = bpy.ops.mesh.axismeld_component_set if C.mode == 'EDIT_MESH' else bpy.ops.object.axismeld_quick_set
    key = f'{obj.session_uid}/{kind}'
    result = op('EXEC_DEFAULT', True, source=menubar_runtime.source_token(C), action='SELECT', token=token, member=key)
    assert result == {expected}, (kind, expected, result)
    if expected == 'CANCELLED':
        assert observation() == previous


def choose(*names):
    for obj in C.selectable_objects:
        obj.select_set(obj.name in names)
    C.view_layer.objects.active = C.scene.objects[names[0]]
    assert {o.name for o in C.selected_objects} == set(names)


def archive():
    assert C.mode == 'OBJECT'
    objects = {}
    for obj in C.scene.objects:
        record = dict(tags=getattr(obj, quick_sets.TAGS), sets=obj.axismeld_component_sets,
                      collections=sorted(c.name for c in obj.users_collection),
                      user=obj.get('artist_marker'), visible=not obj.hide_get())
        if obj.type == 'MESH':
            mesh = obj.data
            record.update(points=[list(v.co) for v in mesh.vertices], edges=[list(e.vertices) for e in mesh.edges],
                          faces=[[list(f.vertices), f.material_index] for f in mesh.polygons],
                          materials=[m.name for m in mesh.materials],
                          uv={u.name: [list(x.vector) for x in u.uv] for u in mesh.uv_layers},
                          layers={a.name: [a.domain, a.data_type, [
                              list(v.vector) if a.data_type == 'FLOAT_VECTOR' else v.value for v in a.data]]
                              for a in mesh.attributes if a.name.startswith('.axm_')})
        objects[obj.name] = record
    return dict(objects=objects, directory=getattr(C.scene, quick_sets.SETS))


def observation():
    if C.mode == 'OBJECT':
        return C.active_object.name, sorted(o.name for o in C.selected_objects), archive()
    obj = C.edit_object
    bm = bmesh.from_edit_mesh(obj.data)
    layers = {}
    for seq, store in ((bm.verts, bm.verts.layers.float_vector), (bm.edges, bm.edges.layers.int),
                       (bm.faces, bm.faces.layers.int)):
        for name in store.keys():
            if name.startswith('.axm_'):
                layers[name] = [tuple(e[store[name]]) if isinstance(e, bmesh.types.BMVert)
                                else e[store[name]] for e in seq]
    return (tuple(C.tool_settings.mesh_select_mode), obj.axismeld_component_sets, layers,
            [(tuple(v.co), v.hide, v.select) for v in bm.verts],
            [[(tuple(v.index for v in e.verts), e.hide, e.select) for e in seq] for seq in (bm.edges, bm.faces)],
            [e.index for e in bm.select_history])


def inspect(token, total, hidden=0):
    before = observation()
    panel('INSPECT', token)
    state = browser()
    assert state.token == token and observation() == before
    print('INSPECT', state.summary, flush=True)
    numbers = [int(n) for n in re.findall(r'\d+', state.summary)]
    assert numbers[:1] == [total], state.summary
    if hidden:
        assert numbers[1:2] == [hidden] and any(text in state.summary.lower() for text in ('unavailable', '不可用'))
    else:
        assert not any(text in state.summary.lower() for text in ('unavailable', '不可用'))


def rebind(verb, token, label):
    edit(verb, token, label if verb == 'RENAME' else '')
    if verb == 'DELETE':
        assert not browser().token and not any(r[0] == token for r in directory())
        return
    new = token_for(label)
    assert (new == token) == (verb == 'RENAME')
    assert browser().token == new, (verb, browser().token, new)
    return new


def object_pages(win):
    with override(win, 'UI'):
        state = browser()
        all_rows = set()
        for i, size in enumerate((6, 6, 1)):
            state.page = i
            rows, total, page = editor.page_rows(C, state)
            assert (total, page, len(rows)) == (13, i, size)
            assert all(kind == 'OBJECT' for _, _, kind in rows)
            all_rows.update((token, label) for token, label, _ in rows)
        assert all_rows == {(token, label) for token, label, _ in directory()}
        state.query = 'Needle'
        assert state.page == 0
        rows, total, page = editor.page_rows(C, state)
        assert (total, page) == (2, 0) and {r[1] for r in rows} == {'Needle A', 'Needle B'}
        view(win).tag_redraw()
    yield from settle()
    with override(win):
        shot('search')
        state = browser()
        state.query = SEARCH
        rows, total, page = editor.page_rows(C, state)
        assert not rows and total == page == 0
        state.query = ''
    passed('three-pages-and-filter')


def separate_window(win, token):
    with override(win):
        pinned = menubar_runtime.source_token(C)
        browser().query = 'Needle'
        original = observation()
        assert bpy.ops.wm.window_new_main('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle(20)
    other, = [w for w in C.window_manager.windows if w != win]
    assert not other.parent and other.scene == win.scene
    with override(other):
        second = menubar_runtime.source_token(C)
        assert second != pinned
        panel('OPEN')
    yield from settle(16)
    with override(other):
        sidebar(other, 'Sets')
        browser().query = 'Rig'
        inspect(token_for('Rig 02'), 1)
        other_token = browser().token
        assert other_token != token
        panel('INSPECT', token, source=pinned, expected='CANCELLED')
        assert browser().token == other_token and browser().query == 'Rig'
    with override(win):
        assert browser().query == 'Needle' and browser().token == token
        panel('CLOSE', source=second, expected='CANCELLED')
        assert observation() == original
    with override(other):
        panel('CLOSE')
    yield from settle()
    with override(other):
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle(15)
    with override(win):
        sidebar(win, 'Sets')
        panel('INSPECT', token, source=second, expected='CANCELLED')
        assert browser().query == 'Needle' and browser().token == token and observation() == original
        browser().query = ''
    passed('two-windows-stale-source')


def mesh_fixture():
    data = bpy.data.meshes.new('EditorMesh')
    data.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
                      (2, 0, 0), (3, 0, 0), (4, 0, 0), (5, 0, 0)], [(4, 5)], [(0, 1, 2, 3)])
    data.uv_layers.new(name='Studio UV')
    data.materials.append(bpy.data.materials.new('Studio Material'))
    obj = bpy.data.objects.new('Panel Mesh', data)
    obj['artist_marker'] = CONTROL
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    choose(obj.name)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}


def pick(parts):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = ('P' in parts or 'S' in parts, 'E' in parts, 'F' in parts)
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    if 'F' in parts:
        next(iter(bm.faces)).select_set(True)
    if 'E' in parts:
        next(e for e in bm.edges if not e.link_faces).select_set(True)
    for v in bm.verts:
        if ('P' in parts and v.co.x == 4) or ('S' in parts and v.co.x == 5):
            v.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False, loop_triangles=False)


def mesh_cases(win):
    with override(win):
        mesh_fixture()
        pick('PEF')
        edit('CREATE', name='Mixed 混合')
        token = token_for('Mixed 混合')
        pick('S')
        panel('OPEN')
    yield from settle(15)
    with override(win, 'UI'):
        sidebar(win, 'Sets')
        browser().query = ''
        rows, total, page = editor.page_rows(C, browser())
        assert total == 1 and page == 0 and rows[0][2] == 'MIXED'
        inspect(token, 3)
    yield from settle()
    with override(win):
        shot('mixed')
        pick('P')
        assert bpy.ops.mesh.hide(unselected=False) == {'FINISHED'}
        pick('S')
        inspect(token, 3, 1)
    yield from settle()
    with override(win):
        shot('mixed-hidden')
        single(token, C.edit_object, 'POINT', expected='CANCELLED')
        single(token, C.edit_object, 'OBJECT', expected='CANCELLED')
        single(token, C.edit_object, 'EDGE')
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        assert tuple(C.tool_settings.mesh_select_mode) == (False, True, False)
        assert tuple(sum(e.select for e in seq) for seq in (bm.verts, bm.edges, bm.faces)) == (2, 1, 0)
        single(token, C.edit_object, 'FACE')
        assert tuple(C.tool_settings.mesh_select_mode) == (False, False, True)
        assert tuple(sum(e.select for e in seq) for seq in (bm.verts, bm.edges, bm.faces)) == (4, 4, 1)
        assert bpy.ops.mesh.reveal(select=False) == {'FINISHED'}
        pick('S')
        token = rebind('ADD', token, 'Mixed 混合')
        inspect(token, 4)
        token = rebind('REMOVE', token, 'Mixed 混合')
        inspect(token, 3)
        edit('SELECT', token)
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        assert tuple(sum(e.select for e in seq) for seq in (bm.verts, bm.edges, bm.faces)) == (7, 5, 1)
        token = rebind('RENAME', token, 'Revised')
        pick('F')
        token = rebind('UPDATE', token, 'Revised')
        inspect(token, 1)
        rebind('DELETE', token, 'Revised')
        pick('PEF')
        edit('CREATE', name='Saved Mix')
        pick('S')
        inspect(token_for('Saved Mix'), 3)
        panel('CLOSE')
    yield from settle()
    with override(win):
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    passed('mixed-hidden-inspect-and-management')


def suite():
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    win = C.window
    C.preferences.view.language = LANGUAGE
    C.preferences.view.use_translate_interface = LANGUAGE == 'zh_HANS'
    yield from settle(16)
    with override(win):
        assert C.preferences.view.language == LANGUAGE and C.mode == 'OBJECT'
        choose('Cube', 'Light')
        C.active_object['artist_marker'] = CONTROL
        edit('CREATE', name='Needle A')
        token = token_for('Needle A')
        choose('Cube')
        for name in ['Needle B'] + [f'Rig {i:02}' for i in range(1, 12)]:
            edit('CREATE', name=name)
        choose('Camera')
        C.scene.objects['Light'].hide_set(True)
        C.view_layer.update()
        original = observation()
        view(win).spaces.active.show_region_ui = True
    yield from settle()
    with override(win):
        region(view(win), 'UI').active_panel_category = 'Item'
        view(win).tag_redraw()
    yield from settle()
    with override(win):
        sidebar(win, 'Item')
        panel('OPEN')
    yield from settle(15)
    with override(win):
        sidebar(win, 'Sets')
        panel('OPEN')
        assert observation() == original
    yield from settle()
    with override(win):
        sidebar(win, 'Sets')
        panel('CLOSE')
    yield from settle(15)
    with override(win):
        sidebar(win, 'Item')
        assert observation() == original
        view(win).spaces.active.show_region_ui = False
    yield from settle(15)
    with override(win):
        sidebar(win, None)
        panel('OPEN')
    yield from settle(15)
    with override(win):
        sidebar(win, 'Sets')
        inspect(token, 2, 1)
    yield from settle()
    with override(win):
        shot('objects-hidden')
        single(token, C.scene.objects['Light'], 'OBJECT', expected='CANCELLED')
        single(token, C.scene.objects['Camera'], 'OBJECT', expected='CANCELLED')
        single(token, C.scene.objects['Cube'], 'OBJECT')
        assert [o.name for o in C.selected_objects] == ['Cube'] and C.active_object.name == 'Cube'
        choose('Camera')
        assert observation() == original
    passed('repeated-open-native-item-and-hidden-inspect')
    yield from object_pages(win)
    with override(win):
        inspect(token, 2, 1)
        assert observation() == original
    yield from separate_window(win, token)
    with override(win):
        C.scene.objects['Light'].hide_set(False)
        C.view_layer.update()
        choose('Camera')
        token = rebind('ADD', token, 'Needle A')
        inspect(token, 3)
        token = rebind('REMOVE', token, 'Needle A')
        inspect(token, 2)
        edit('SELECT', token)
        assert {o.name for o in C.selected_objects} == {'Cube', 'Light'}
        token = rebind('RENAME', token, 'Renamed')
        choose('Camera')
        token = rebind('UPDATE', token, 'Renamed')
        inspect(token, 1)
        rebind('DELETE', token, 'Renamed')
        panel('CLOSE')
    yield from settle(16)
    with override(win):
        sidebar(win, None)
    passed('object-management-and-restore-collapsed')
    yield from mesh_cases(win)
    with override(win):
        before = observation()
        panel('OPEN')
    yield from settle(14)
    with override(win):
        inspect(token_for('Needle B'), 1)
        browser().query = SEARCH
    yield from settle()
    with override(win):
        assert observation() == before and browser().query == SEARCH
        path = ROOT / 'editor.blend'
        (ROOT / 'expected.json').write_text(json.dumps(archive(), indent=2), encoding='utf8')
        assert bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=False) == {'FINISHED'}
        data = path.read_bytes()
        assert CONTROL.encode() in data and SEARCH.encode() not in data
        assert observation() == before
    passed('search-not-written-to-blend')


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('EDITOR_GUI_PASS', LANGUAGE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if bpy.app.background:
    assert bpy.ops.wm.open_mainfile(filepath=str(ROOT / 'editor.blend'), load_ui=False) == {'FINISHED'}
    assert archive() == json.loads((ROOT / 'expected.json').read_text(encoding='utf8'))
    print('EDITOR_FILE_PASS', flush=True)
else:
    steps = suite()
    bpy.app.timers.register(tick, first_interval=.9)
