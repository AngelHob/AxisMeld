# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test mixed mesh component sets in an isolated background process or a private window."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
import sys
import traceback


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--background', action='store_true')
    parser.add_argument('--expect-legacy', action='store_true')
    parser.add_argument('--extended-gui', action='store_true')
    args = parser.parse_args()
    if args.extended_gui and args.background:
        parser.error('--extended-gui requires window mode')
    if args.expect_legacy and not args.background:
        parser.error('--expect-legacy requires --background')
    if sys.platform != 'win32':
        raise SystemExit('Windows and a private desktop are required')
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    options = ['--background', '--factory-startup'] if args.background else [
        '--enable-event-simulate', '--window-border', '--window-geometry', '70', '70', '1440', '900']
    cmd = [str(binary), *options, '--offline-mode', '--disable-autoexec',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    env = isolated_environment(root)
    env['AXISMELD_MIXED_LEGACY'] = str(int(args.expect_legacy))
    env['AXISMELD_MIXED_EXTENDED'] = str(int(args.extended_gui))
    if args.background:
        with log.open('wb') as stream:
            process = subprocess.run(cmd, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
        result = {'returncode': process.returncode, 'background': True}
    else:
        result = run_private(cmd, env, log, timeout=120)
    data = log.read_bytes()
    result['binarySha256'] = hashlib.sha256(binary.read_bytes()).hexdigest()
    result['extendedGui'] = args.extended_gui
    result['expectedLegacy'] = args.expect_legacy
    result['cases'] = data.count(b'MIXED_CASE ')
    result['passed'] = (not result['returncode'] and not result.get('foreground') and
                        b'AXISMELD_MIXED_SETS_PASS' in data and b'Traceback' not in data and
                        b'Not freed memory blocks' not in data)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_sets, menubar_runtime
from bl_ui import space_axismeld_menubar as bar

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True


def passed(name):
    print('MIXED_CASE', name, flush=True)


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}


POINT, EDGE, FACE = (True, False, False), (False, True, False), (False, False, True)
MIXED = (True, True, True)
COORDS = ((0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0),
          (4, 0, 0), (6, 0, 0), (8, 0, 0), (9, 0, 0))


def fixture():
    if C.mode != 'OBJECT':
        mode('OBJECT')
    data = bpy.data.meshes.new('Mixed')
    data.from_pydata(COORDS, [(4, 5)], [(0, 1, 2, 3)])
    obj = bpy.data.objects.new('Islands', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    edit(obj)
    return obj


def edit(*objects):
    if C.mode != 'OBJECT':
        mode('OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    C.view_layer.objects.active = objects[0]
    mode('EDIT')
    assert set(C.objects_in_mode) == set(objects)


def bm(obj=None):
    return bmesh.from_edit_mesh((obj or C.edit_object).data)


def selected(obj=None):
    mesh = bm(obj)
    return (sorted(tuple(v.co) for v in mesh.verts if v.select),
            sorted(tuple(sorted(tuple(v.co) for v in e.verts)) for e in mesh.edges if e.select),
            sorted(tuple(sorted(tuple(v.co) for v in f.verts)) for f in mesh.faces if f.select))


def state(obj=None):
    obj = obj or C.edit_object
    mesh = bm(obj)
    layers = []
    for seq, store in ((mesh.verts, mesh.verts.layers.float_vector),
                       (mesh.edges, mesh.edges.layers.int), (mesh.faces, mesh.faces.layers.int)):
        for name in sorted(store.keys()):
            if name.startswith('.axm_'):
                layers.append((name, [tuple(e[store[name]]) if isinstance(e, bmesh.types.BMVert)
                                      else e[store[name]] for e in seq]))
    return (tuple(C.tool_settings.mesh_select_mode), selected(obj), obj.axismeld_component_sets,
            component_sets.rows(C), layers)


def pick(parts, modes=MIXED, obj=None, clear=True):
    if clear:
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        C.tool_settings.mesh_select_mode = modes
    mesh = bm(obj)
    for f in mesh.faces:
        if 'F' in parts:
            f.select_set(True)
    for e in mesh.edges:
        if 'E' in parts and all(4 <= v.co.x <= 6 for v in e.verts):
            e.select_set(True)
    for v in mesh.verts:
        if (('P' in parts and v.co.x == 8) or ('S' in parts and v.co.x == 9) or
                ('V' in parts and v.co.x <= 2)):
            v.select_set(True)
    before = tuple(map(len, selected(obj)))
    mesh.select_flush_mode()
    bmesh.update_edit_mesh((obj or C.edit_object).data, destructive=False, loop_triangles=False)
    return before, tuple(map(len, selected(obj)))


def action(key, token='', name='', expected='FINISHED'):
    result = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', True, action=key, token=token, name=name,
                                           source=menubar_runtime.source_token(C))
    assert result == {expected}, (key, result, expected)


def native_probe():
    fixture()
    for modes in (POINT, (True, True, False), (True, False, True), MIXED):
        before, after = pick('V', modes)
        print('NATIVE_FLUSH', modes, before, after, flush=True)
        assert before == (4, 0, 0)
    before, after = pick('FEP')
    assert before == after == (7, 5, 1)
    passed('native-flush')


def background():
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))
    native_probe()
    if os.environ['AXISMELD_MIXED_LEGACY'] == '1':
        before = state()
        action('CREATE', name='Mixed', expected='CANCELLED')
        assert before == state()
        pick('F', FACE)
        action('CREATE', name='Single')
        assert component_sets.rows(C)[0][2] == 'FACE'
        passed('legacy-mixed-rejected-single-accepted')
    else:
        candidate()
    print('AXISMELD_MIXED_SETS_PASS', flush=True)


def token_for(name='Mixed', domain='MIXED'):
    row, = [r for r in component_sets.rows(C) if r[1] == name]
    assert row[2] == domain, row
    return row[0]


def create(name='Mixed', domain='MIXED'):
    before = state()[:2]
    action('CREATE', name=name)
    assert state()[:2] == before
    return token_for(name, domain)


def unchanged_rejection(token):
    before = state()
    assert before[1][0]
    action('SELECT', token, expected='CANCELLED')
    assert state() == before


def independent_counts(obj, token):
    # Inspect the persisted counts independently of the resolver. Do not count lower-dimensional closure.
    raw = obj.axismeld_component_sets
    item, = [row for row in json.loads(raw.split(':', 1)[1]) if row[0] == token]

    record = item[4]
    if record['version'] == 1:
        return [(record['domain'], record['count'])]
    return sorted((domain, part['count']) for domain, part in record['parts'].items())


def single_domains():
    fixture()
    for parts, modes, domain, count in (
            ('P', POINT, 'POINT', 1), ('E', EDGE, 'EDGE', 1), ('F', FACE, 'FACE', 1),
            ('V', POINT, 'POINT', 4), ('V', (True, True, False), 'EDGE', 4),
            ('V', MIXED, 'FACE', 1), ('E', MIXED, 'EDGE', 1), ('F', MIXED, 'FACE', 1)):
        pick(parts, modes)
        expected = selected()
        token = create('Single', domain)
        assert independent_counts(C.edit_object, token) == [(domain, count)]
        pick('S', POINT)
        action('SELECT', token)
        assert selected() == expected, (domain, selected(), expected)
        action('DELETE', token)
        assert not any(state()[2:])
    passed('single-domains-and-closure')


def subdivided():
    fixture()
    pick('FEP')
    token = create()
    assert independent_counts(C.edit_object, token) == [('EDGE', 1), ('FACE', 1), ('POINT', 1)]
    assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    assert bpy.ops.mesh.subdivide(number_cuts=1, smoothness=0) == {'FINISHED'}
    for stage in ('subdivide', 'reopen'):
        if stage == 'reopen':
            mode('OBJECT')
            path = ROOT / 'split.blend'
            assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
            assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False) == {'FINISHED'}
            mode('EDIT')
        pick('S', POINT)
        action('SELECT', token)
        assert tuple(C.tool_settings.mesh_select_mode) == MIXED
        points, edges, faces = selected()
        assert points == sorted([(x, y, 0) for x in range(3) for y in range(3)] +
                                [(x, 0, 0) for x in (4, 5, 6, 8)]), points
        assert len(edges) == 14 and [edge for edge in edges if edge[0][0] >= 4] == [
            ((4, 0, 0), (5, 0, 0)), ((5, 0, 0), (6, 0, 0))]
        assert faces == sorted(tuple((x + i, y + j, 0) for i in (0, 1) for j in (0, 1))
                               for x in (0, 1) for y in (0, 1))
        passed(stage + '-mixed-position')


def unavailable():
    fixture()
    pick('FEP')
    token = create()
    pick('FE')
    visible = selected()
    pick('P', POINT)
    assert bpy.ops.mesh.hide(unselected=False) == {'FINISHED'}
    pick('S', POINT)
    action('SELECT', token)
    assert selected() == visible
    assert any(v.hide and v.co.x == 8 for v in bm().verts)
    assert bpy.ops.mesh.hide(unselected=False) == {'FINISHED'}
    pick('S', POINT)
    unchanged_rejection(token)
    assert bpy.ops.mesh.reveal(select=False) == {'FINISHED'}
    pick('P', POINT)
    assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
    pick('S', POINT)
    unchanged_rejection(token)
    passed('partial-hidden-all-hidden-and-invalid')


def across_objects():
    owners = [fixture() for _ in range(3)]
    edit(*owners)
    for i, (obj, parts) in enumerate(zip(owners, 'FEP')):
        pick(parts, obj=obj, clear=i == 0)
    expected = [selected(obj) for obj in owners]
    token = create()
    pick('S', POINT)
    action('SELECT', token)
    assert tuple(C.tool_settings.mesh_select_mode) == MIXED
    assert [selected(obj) for obj in owners] == expected
    for obj, domain in zip(owners, ('FACE', 'EDGE', 'POINT')):
        assert independent_counts(obj, token) == [(domain, 1)]
    edit(*owners[:2])
    pick('S', POINT)
    unchanged_rejection(token)
    edit(*owners)
    action('DELETE', token)
    assert not component_sets.rows(C)
    passed('different-domains-across-objects')


def borrowed_layer():
    fixture()
    pick('P', POINT)
    owner = create('Original', 'POINT')
    pick('FEP')
    expected = selected()
    mixed = create()
    pick('S', POINT)
    last = create('Last', 'POINT')
    layer = '.axm_' + owner + '_p'
    assert {name for name, values in state()[4]} == {layer, f'.axm_{mixed}_e', f'.axm_{mixed}_f'}
    action('DELETE', owner)
    action('SELECT', mixed)
    assert selected() == expected
    action('DELETE', mixed)
    assert [name for name, values in state()[4]] == [layer]
    action('SELECT', last)
    assert selected() == ([COORDS[-1]], [], [])
    action('DELETE', last)
    assert not any(state()[2:])
    passed('shared-points-until-last-reference')


def grid_sources(large=False):
    if C.mode != 'OBJECT':
        mode('OBJECT')
    vertices = [(x, y, 0) for y in range(4) for x in range(4)]
    if large:
        vertices.extend((i, 5, 0) for i in range(65537 - len(vertices)))
    faces = [(i, i + 1, i + 5, i + 4) for i in (8, 1, 10, 4, 5, 0, 6, 9, 2)]
    data = bpy.data.meshes.new('Grid')
    data.from_pydata(vertices, [], faces)
    obj = bpy.data.objects.new('Grid', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    edit(obj)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, False, True)
    mesh = bm()
    next(f for f in mesh.faces if f.index == 4).select_set(True)
    next(v for v in mesh.verts if v.index == 15).select_set(True)
    mesh.select_flush_mode()
    bmesh.update_edit_mesh(data, destructive=False, loop_triangles=False)
    owner = create()
    base = f'.axm_{owner}_p'
    marker = f'.axm_{owner}_w'
    mode('OBJECT')
    names = {key for key in data.attributes.keys() if key.startswith('.axm_')}
    assert names == {base, f'.axm_{owner}_f', marker}, names
    attr = data.attributes[marker]
    assert (attr.domain, attr.data_type) == ('FACE', 'INT')
    rings = [min(r[i:] + r[:i] for r in (face, face[::-1]) for i in range(4)) for face in faces]
    expected = [sorted(rings).index(ring) + 1 for ring in rings]
    assert [item.value for item in attr.data] == expected
    mode('EDIT')
    if not large:
        pick('V', POINT)
        last = create('Borrow', 'POINT')
        assert dict(state()[4])[marker] == expected
        action('DELETE', owner)
        assert set(dict(state()[4])) == {base, marker}
        assert dict(state()[4])[marker] == expected
        action('DELETE', last)
    else:
        action('DELETE', owner)
    assert not any(state()[2:])
    passed('witness-loose-points' if large else 'witness-open-grid-sharing')


def shared_copy():
    obj = fixture()
    pick('FEP')
    initial = selected()
    token = create()
    mode('OBJECT')
    copy = obj.copy()
    C.scene.collection.objects.link(copy)
    C.view_layer.update()
    edit(obj)
    action('DELETE', token)
    assert not component_sets.rows(C)
    edit(copy)
    pick('S', POINT)
    action('SELECT', token)
    assert selected() == initial
    action('DELETE', token)
    assert not any(state()[2:])
    passed('shared-mesh-copy')


def linked_data():
    mode('OBJECT')
    data = C.active_object.data
    path = ROOT / 'library.blend'
    bpy.data.libraries.write(str(path), {data})
    with bpy.data.libraries.load(str(path), link=True) as (_, output):
        output.meshes = [data.name]
    obj = bpy.data.objects.new('Linked', output.meshes[0])
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert obj.is_editable and obj.data.library and not obj.data.is_editable
    before = tuple(obj.data.attributes.keys())
    try:
        assert bpy.ops.object.mode_set(mode='EDIT') == {'CANCELLED'}
    except RuntimeError as error:
        assert 'linked and not editable' in str(error), error
    assert C.mode == 'OBJECT' and not obj.axismeld_component_sets
    assert tuple(obj.data.attributes.keys()) == before
    passed('blender-linked-data-edit-guard')


def settle(n=6):
    for _ in range(n):
        yield


def history_state():
    return {obj.name: state(obj) for obj in C.objects_in_mode}


def management_history(override, verb, token='', *, prefix='', **kwargs):
    with override():
        before = history_state()
        assert bpy.ops.ed.undo_push(message='Before ' + verb) == {'FINISHED'}
        action(verb, token, **kwargs)
        after = history_state()
        assert before != after and before.keys() == after.keys()
        for owner in before:
            check = slice(2, None) if verb == 'SELECT' else slice(0, 2)
            assert before[owner][check] == after[owner][check], (verb, owner)
    yield from settle()
    for op, expected in ((bpy.ops.ed.undo, before), (bpy.ops.ed.redo, after)):
        with override():
            assert op() == {'FINISHED'}
        yield from settle()
        with override():
            actual = history_state()
            assert actual == expected, (verb, op.idname(), actual, expected)
    passed(prefix + verb.lower() + '-undo-redo')


def cross_object_history(override):
    # Object-mode undo may recreate IDs. Keep only unique fixture names between actions.
    def originals():
        return [C.scene.objects[name] for name in names]

    with override():
        names = [fixture().name for _ in range(3)]
        assert len(set(names)) == 3
        edit(*originals())
        for i, name in enumerate(names):
            pick('FEP'[i], obj=C.scene.objects[name], clear=i == 0)
    yield from management_history(override, 'CREATE', name='Trio', prefix='cross-')
    with override():
        token = token_for('Trio')
        for i, name in enumerate(names):
            pick(('PE', 'F', 'E')[i], obj=C.scene.objects[name], clear=i == 0)
        expected = [selected(obj) for obj in originals()]
    yield from management_history(override, 'UPDATE', token, prefix='cross-')
    with override():
        new = token_for('Trio')
        assert token != new
        pick('S', POINT)
    yield from management_history(override, 'SELECT', new, prefix='cross-')
    with override():
        assert tuple(C.tool_settings.mesh_select_mode) == MIXED
        assert [selected(obj) for obj in originals()] == expected
        mode('OBJECT')
        copy = C.scene.objects[names[0]].copy()
        copy.data = C.scene.objects[names[0]].data.copy()
        C.scene.collection.objects.link(copy)
        C.view_layer.update()
        edit(copy)
        del copy
        assert component_sets.needs_repair(C, new)
    yield from management_history(override, 'DETACH', new, prefix='cross-')
    with override():
        assert not any(state()[2:])
        edit(*originals())
        pick('S', POINT)
        action('SELECT', new)
        assert [selected(obj) for obj in originals()] == expected
    yield from management_history(override, 'DELETE', new, prefix='cross-')
    with override():
        assert all(not any(state(obj)[2:]) for obj in originals())


def suite():
    window = C.window
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2, region.y + region.height // 2

    def override():
        return C.temp_override(window=window, area=area, region=region)

    def key(key):
        for value in ('PRESS', 'RELEASE'):
            window.event_simulate(type=key, value=value, x=x, y=y)

    with override():
        assert bar.enabled(C)
        fixture()
        pick('FEP')
        expected = selected()
    yield from management_history(override, 'CREATE', name='Mixed')
    with override():
        token = token_for()
        pick('S', POINT)
        previous = state()
        assert bpy.ops.ed.undo_push(message='Before mixed recall') == {'FINISHED'}
    window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from settle()
    with override():
        assert bpy.ops.wm.call_menu(name=bar._MENU_NAMES[bar._QUICK_SELECT]) in ({'INTERFACE'}, {'FINISHED'})
    yield from settle()
    with override():
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / 'mixed.png')) == {'FINISHED'}
    key('ONE')
    yield from settle(10)
    with override():
        assert selected() == expected and tuple(C.tool_settings.mesh_select_mode) == MIXED
        current = state()
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from settle()
    with override():
        assert state() == previous
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from settle()
    with override():
        assert state() == current
    passed('mixed-menu-undo-redo')
    yield from management_history(override, 'RENAME', token, name='混合')
    with override():
        assert token_for('混合') == token
        pick('FS', (True, False, True))
        expected = selected()
    yield from management_history(override, 'UPDATE', token)
    with override():
        new = token_for('混合')
        assert new != token
        pick('E', EDGE)
        action('SELECT', new)
        assert selected() == expected and tuple(C.tool_settings.mesh_select_mode) == (True, False, True)
    yield from management_history(override, 'DELETE', new)
    with override():
        assert not any(state()[2:])
    if os.environ['AXISMELD_MIXED_EXTENDED'] == '1':
        yield from cross_object_history(override)


def candidate():
    single_domains()
    subdivided()
    unavailable()
    across_objects()
    borrowed_layer()
    grid_sources()
    grid_sources(large=True)
    shared_copy()
    linked_data()


if not bpy.app.background:
    steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_MIXED_SETS_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if bpy.app.background:
    background()
else:
    bpy.app.timers.register(tick, first_interval=.9)
