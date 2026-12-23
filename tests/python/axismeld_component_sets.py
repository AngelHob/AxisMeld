# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test mesh component sets in an isolated background process or a private window."""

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
    args = parser.parse_args()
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
    if args.background:
        with log.open('wb') as stream:
            process = subprocess.run(cmd, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
        result = {'returncode': process.returncode, 'background': True}
    else:
        result = run_private(cmd, env, log, timeout=120)
    data = log.read_bytes()
    result['binarySha256'] = hashlib.sha256(binary.read_bytes()).hexdigest()
    result['cases'] = data.count(b'COMPONENT_CASE ')
    result['passed'] = (not result['returncode'] and not result.get('foreground') and
                        b'AXISMELD_COMPONENT_SETS_PASS' in data and b'Traceback' not in data and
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
from axismeld import component_sets, menubar_runtime, quick_sets as qs
from bl_ui import space_axismeld_menubar as bar

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True


def passed(name):
    print('COMPONENT_CASE', name, flush=True)


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}


def old_routes():
    assert bar.enabled(C)
    cube = bpy.data.objects['Cube']
    assert C.selected_objects == [cube]
    source = menubar_runtime.source_token(C)
    quick = bpy.ops.object.axismeld_quick_set
    assert quick(action='CREATE', name='objects', source=source) == {'FINISHED'}
    token = qs.rows(C.scene)[0][0]
    cube.select_set(False)
    bpy.data.objects['Camera'].select_set(True)
    assert quick(action='SELECT', token=token, source=source) == {'FINISHED'}
    assert C.selected_objects == [cube]
    assert quick(action='DELETE', token=token, source=source) == {'FINISHED'}
    passed('object')
    assert bpy.ops.object.armature_add() == {'FINISHED'}
    mode('POSE')
    assert bpy.ops.pose.select_all(action='SELECT') == {'FINISHED'}
    assert bpy.ops.pose.selection_set_add_and_assign() == {'FINISHED'}
    assert bpy.ops.pose.select_all(action='DESELECT') == {'FINISHED'}
    assert not C.selected_pose_bones
    assert bpy.ops.pose.selection_set_select() == {'FINISHED'}
    assert [b.name for b in C.selected_pose_bones] == ['Bone']
    mode('OBJECT')
    passed('native-pose')


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def cube():
    if C.mode != 'OBJECT':
        mode('OBJECT')
    assert bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0)) == {'FINISHED'}
    mode('EDIT')
    return C.edit_object


def pick(domain, predicate):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(d == domain for d in ('VERT', 'EDGE', 'FACE'))
    bm = mesh()
    for item in {'VERT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[domain]:
        if predicate(item):
            item.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False, loop_triangles=False)


def snapshot():
    bm = mesh()
    return (tuple(C.tool_settings.mesh_select_mode),
            *(tuple(i for i, e in enumerate(seq) if e.select) for seq in (bm.verts, bm.edges, bm.faces)))


def points():
    return sorted(tuple(v.co) for v in mesh().verts if v.select)


def upper(v):
    return tuple(v.co) == (1, 1, 1)


def rail(edge):
    return all(v.co.x == v.co.y == 1 for v in edge.verts)


def roof(face):
    return all(v.co.z == 1 for v in face.verts)


def action(verb, token='', *, name='', expected='FINISHED'):
    actual = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', True, action=verb, token=token, name=name,
                                           source=menubar_runtime.source_token(C))
    assert actual == {expected}, (verb, expected, actual)


def lookup(name):
    result, = [row for row in component_sets.rows(C) if row[1] == name]
    return result


def create(name, domain='POINT'):
    before = snapshot()
    action('CREATE', name=name)
    token, _, actual = lookup(name)
    assert actual == domain and snapshot() == before
    return token


def rejected(token):
    before = snapshot()
    assert any(before[1:])
    action('SELECT', token, expected='CANCELLED')
    assert snapshot() == before


def roundtrip(name):
    mode('OBJECT')
    active = C.active_object.name
    path = ROOT / (name + '.blend')
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False) == {'FINISHED'}
    assert C.active_object.name == active
    mode('EDIT')


def tracking():
    cube()
    pick('VERT', upper)
    corner = create('角点')
    pick('VERT', lambda v: True)
    corners = points()
    all_points = create('全部')
    pick('EDGE', rail)
    edge = create('纵边', 'EDGE')
    pick('FACE', roof)
    face = create('顶面', 'FACE')
    assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    assert bpy.ops.mesh.subdivide(number_cuts=1, smoothness=0) == {'FINISHED'}
    for stage in ('subdivide', 'reopened'):
        if stage == 'reopened':
            roundtrip('split')
        assert len(mesh().verts) == 26
        action('SELECT', corner)
        assert tuple(C.tool_settings.mesh_select_mode) == (True, False, False)
        assert points() == [(1, 1, 1)], points()
        action('SELECT', all_points)
        assert points() == corners, points()
        action('SELECT', edge)
        assert tuple(C.tool_settings.mesh_select_mode) == (False, True, False)
        selected = [e for e in mesh().edges if e.select]
        assert all(rail(e) for e in selected)
        assert sorted(sorted(v.co.z for v in e.verts) for e in selected) == [[-1, 0], [0, 1]]
        action('SELECT', face)
        assert tuple(C.tool_settings.mesh_select_mode) == (False, False, True)
        selected = [f for f in mesh().faces if f.select]
        assert all(roof(f) and f.calc_area() == 1 for f in selected)
        assert sorted(tuple(f.calc_center_median()) for f in selected) == [
            (x, y, 1) for x in (-.5, .5) for y in (-.5, .5)]
        passed(stage + '-1-2-4-8')

    cube()
    pick('VERT', lambda v: v.co.x == v.co.y == 1)
    pair = create('两端')
    pick('EDGE', rail)
    assert bpy.ops.mesh.subdivide(number_cuts=1) == {'FINISHED'}
    assert len(mesh().verts) == 9
    action('SELECT', pair)
    assert points() == [(1, 1, -1), (1, 1, 1)]
    passed('single-edge')


def large_indices():
    mode('OBJECT')
    data = bpy.data.meshes.new('Line')
    count = 65539
    data.from_pydata([(i, 0, 0) for i in range(count)], [(i, i + 1) for i in range(count - 1)], [])
    obj = bpy.data.objects.new('Line', data)
    bpy.ops.object.select_all(action='DESELECT')
    C.scene.collection.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    mode('EDIT')
    pick('VERT', lambda v: True)
    token = create('all')
    pick('EDGE', lambda e: e.index in {4096, 65536})
    assert bpy.ops.mesh.subdivide(number_cuts=1) == {'FINISHED'}
    assert len(mesh().verts) == count + 2
    roundtrip('large')
    action('SELECT', token)
    assert points() == [(i, 0, 0) for i in range(count)]
    passed('65539-original-points')


def manage():
    cube()
    pick('VERT', upper)
    token = create('before')
    action('CREATE', name=' before ', expected='CANCELLED')
    assert len(component_sets.rows(C)) == 1 and lookup('before')[0] == token
    action('RENAME', token, name='  改名 ')
    assert lookup('改名')[0] == token
    pick('VERT', lambda v: v.co.x == -1)
    expected = points()
    action('UPDATE', token)
    new = lookup('改名')[0]
    assert new != token
    pick('FACE', roof)
    rejected(token)
    action('SELECT', new)
    assert points() == expected
    pick('VERT', lambda v: tuple(v.co) == (-1, -1, -1))
    assert bpy.ops.mesh.hide(unselected=False) == {'FINISHED'}
    pick('VERT', upper)
    action('SELECT', new)
    assert points() == expected[1:]
    assert bpy.ops.mesh.reveal(select=False) == {'FINISHED'}
    action('SELECT', new)
    assert points() == expected
    assert bpy.ops.mesh.hide(unselected=False) == {'FINISHED'}
    pick('VERT', upper)
    rejected(new)
    assert bpy.ops.mesh.reveal(select=False) == {'FINISHED'}
    action('SELECT', new)
    assert points() == expected
    assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
    pick('VERT', upper)
    rejected(new)
    action('DELETE', new)
    assert not component_sets.rows(C)
    passed('rename-update-stale-hidden-missing-delete')


def destructive_edits():
    for operation in ('duplicate', 'mirror', 'decimate', 'remesh'):
        obj = cube()
        pick('VERT', upper)
        token = create(operation)
        if operation == 'duplicate':
            assert bpy.ops.mesh.duplicate() == {'FINISHED'}
            assert len(mesh().verts) == 9
        else:
            mode('OBJECT')
            if operation == 'mirror':
                modifier = obj.modifiers.new('Mirror', 'MIRROR')
                modifier.use_mirror_merge = False
                assert bpy.ops.object.modifier_apply(modifier=modifier.name) == {'FINISHED'}
                assert len(obj.data.vertices) == 16
            elif operation == 'decimate':
                modifier = obj.modifiers.new('Decimate', 'DECIMATE')
                modifier.ratio = .5
                assert bpy.ops.object.modifier_apply(modifier=modifier.name) == {'FINISHED'}
                assert len(obj.data.vertices) < 8
            else:
                obj.data.remesh_voxel_size = .2
                obj.data.use_remesh_preserve_attributes = False
                assert bpy.ops.object.voxel_remesh() == {'FINISHED'}
                assert len(obj.data.vertices) > 8
            mode('EDIT')
        pick('FACE', lambda f: True)
        rejected(token)
        passed(operation + '-preserve-selection')


def edit_objects(first, *others):
    if C.mode != 'OBJECT':
        mode('OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    C.view_layer.objects.active = first
    for obj in (first, *others):
        obj.select_set(True)
    mode('EDIT')
    assert len(C.objects_in_mode) == 1 + len(others)


def duplicate_ownership(shared_data):
    a = cube()
    b = cube()
    edit_objects(a, b)
    pick('VERT', upper)
    before = set(mesh().verts.layers.float_vector.keys())
    other = bmesh.from_edit_mesh(b.data)
    for vert in other.verts:
        vert.select_set(tuple(vert.co) == (-1, -1, -1))
    bmesh.update_edit_mesh(b.data)
    token = create('Pair')
    tracked = set(mesh().verts.layers.float_vector.keys())
    assert tracked > before
    original = (a.axismeld_component_sets, b.axismeld_component_sets)

    edit_objects(a)
    action('DETACH', token, expected='CANCELLED')
    assert original == (a.axismeld_component_sets, b.axismeld_component_sets)
    mode('OBJECT')
    copy = a.copy()
    if not shared_data:
        copy.data = a.data.copy()
    C.scene.collection.objects.link(copy)
    C.view_layer.update()
    for first in (a, copy):
        edit_objects(first, b)
        pick('FACE', roof)
        state = point_state()
        rejected(token)
        action('UPDATE', token, expected='CANCELLED')
        action('RENAME', token, name='changed', expected='CANCELLED')
        action('DELETE', token, expected='CANCELLED')
        assert point_state() == state and a.axismeld_component_sets == copy.axismeld_component_sets
        assert original == (a.axismeld_component_sets, b.axismeld_component_sets)
    edit_objects(copy)
    action('DETACH', token)
    assert not component_sets.rows(C)
    assert set(mesh().verts.layers.float_vector.keys()) == (tracked if shared_data else before)
    assert original == (a.axismeld_component_sets, b.axismeld_component_sets)

    edit_objects(a, b)
    action('SELECT', token)
    assert points() == [(1, 1, 1)]
    assert [tuple(v.co) for v in bmesh.from_edit_mesh(b.data).verts if v.select] == [(-1, -1, -1)]
    mode('OBJECT')
    bpy.data.objects.remove(b, do_unlink=True)
    C.view_layer.update()
    edit_objects(a)
    pick('FACE', roof)
    rejected(token)
    action('DETACH', token)
    assert not component_sets.rows(C) and set(mesh().verts.layers.float_vector.keys()) == before
    pick('VERT', upper)
    replacement = create('Pair')
    assert replacement != token
    action('DELETE', replacement)
    passed('detach-' + ('shared' if shared_data else 'independent'))


def multi_object():
    a = cube()
    b = cube()
    edit_objects(a, b)
    pick('VERT', upper)
    other = bmesh.from_edit_mesh(b.data)
    for v in other.verts:
        v.select_set(tuple(v.co) == (-1, -1, -1))
    bmesh.update_edit_mesh(b.data)
    token = create('双对象')
    pick('FACE', roof)
    action('SELECT', token)
    assert points() == [(1, 1, 1)]
    assert [tuple(v.co) for v in bmesh.from_edit_mesh(b.data).verts if v.select] == [(-1, -1, -1)]
    edit_objects(a)
    pick('FACE', roof)
    rejected(token)
    passed('multi-object-and-missing-owner')

    a = cube()
    mode('OBJECT')
    shared = bpy.data.objects.new('Shared', a.data)
    C.scene.collection.objects.link(shared)
    C.view_layer.update()
    edit_objects(a)
    pick('VERT', upper)
    baseline = set(mesh().verts.layers.float_vector.keys())
    token = create('原件')
    edit_objects(shared)
    assert not component_sets.rows(C)
    pick('FACE', roof)
    rejected(token)
    mode('OBJECT')
    shared.select_set(True)
    a.select_set(True)
    C.view_layer.objects.active = a
    mode('EDIT')
    assert C.objects_in_mode == [a]
    assert not shared.axismeld_component_sets
    pick('FACE', roof)
    action('SELECT', token)
    assert points() == [(1, 1, 1)]
    mode('OBJECT')
    copied = a.copy()
    C.scene.collection.objects.link(copied)
    C.view_layer.update()
    edit_objects(a)
    pick('VERT', lambda v: v.co.x == -1)
    action('UPDATE', token)
    updated = lookup('原件')[0]
    assert updated != token
    edit_objects(copied)
    pick('FACE', roof)
    action('SELECT', token)
    assert points() == [(1, 1, 1)]
    edit_objects(a)
    action('SELECT', updated)
    assert len(points()) == 4 and all(x == -1 for x, y, z in points())
    action('DELETE', updated)
    assert not component_sets.rows(C)
    edit_objects(copied)
    pick('FACE', roof)
    action('SELECT', token)
    assert points() == [(1, 1, 1)]
    action('DELETE', token)
    assert set(mesh().verts.layers.float_vector.keys()) == baseline
    edit_objects(a)
    pick('VERT', upper)
    token = create('Delete original')
    mode('OBJECT')
    inherited = a.copy()
    C.scene.collection.objects.link(inherited)
    C.view_layer.update()
    edit_objects(a)
    action('DELETE', token)
    edit_objects(inherited)
    pick('FACE', roof)
    action('SELECT', token)
    assert points() == [(1, 1, 1)]
    action('DELETE', token)
    assert set(mesh().verts.layers.float_vector.keys()) == baseline
    passed('shared-mesh-ownership')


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


def background():
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))
    old_routes()
    tracking()
    large_indices()
    manage()
    destructive_edits()
    multi_object()
    duplicate_ownership(False)
    duplicate_ownership(True)
    linked_data()
    print('AXISMELD_COMPONENT_SETS_PASS', flush=True)


def settle(n=6):
    for _ in range(n):
        yield


def point_state():
    # Freeze both the edit-time directory and actual values, never hold a BMVert across undo.
    assert C.mode == 'EDIT_MESH'
    bm = mesh()
    layers = bm.verts.layers.float_vector
    return (tuple(tuple(row) for row in component_sets.rows(C)), C.edit_object.axismeld_component_sets,
            tuple((name, tuple(tuple(v[layers[name]]) for v in bm.verts)) for name in sorted(layers.keys())),
            snapshot())


def management_history(override, verb, token='', **kwargs):
    with override():
        before = point_state()
        assert bpy.ops.ed.undo_push(message='Before ' + verb) == {'FINISHED'}
        action(verb, token, **kwargs)
        after = point_state()
        assert before != after and before[-1] == after[-1], (verb, before, after)
    yield from settle()
    for op, expected in ((bpy.ops.ed.undo, before), (bpy.ops.ed.redo, after)):
        with override():
            assert op() == {'FINISHED'}
        yield from settle()
        with override():
            actual = point_state()
            assert actual == expected, (verb, op.idname(), actual, expected)
    passed(verb.lower() + '-undo-redo')


def repair_dialog(override, key):
    with override():
        a = cube()
        pick('VERT', upper)
        first = create('Set 1')
        b = cube()
        pick('VERT', lambda v: tuple(v.co) == (-1, -1, -1))
        second = create('Set 1')
        edit_objects(a, b)
        pick('FACE', roof)
        owners = {first: a, second: b}
        rows = list(component_sets.menu_rows(C))
        assert {token for token, _, _ in rows} == set(owners)
        assert all(owners[token].name in label for token, label, _ in rows)
        assert len({label for _, label, _ in rows}) == 2
        assert [row[1] for row in component_sets.rows(C)] == ['Set 1', 'Set 1']
        assert bpy.ops.wm.call_menu(name=bar._MENU_NAMES[bar._QUICK_SELECT]) in ({'INTERFACE'}, {'FINISHED'})
    yield from settle()
    with override():
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / 'same-name.png')) == {'FINISHED'}
    key('ONE')
    yield from settle(10)
    with override():
        assert points() == ([(1, 1, 1)] if rows[0][0] == first else [])
        other = bmesh.from_edit_mesh(b.data)
        selected = [tuple(v.co) for v in other.verts if v.select]
        assert selected == ([(-1, -1, -1)] if rows[0][0] == second else [])
        passed('same-name-menu')
        pick('VERT', upper)
        for v in other.verts:
            v.select_set(upper(v))
        bmesh.update_edit_mesh(b.data)
        broken = create('Pair')
        mode('OBJECT')
        bpy.data.objects.remove(b, do_unlink=True)
        C.view_layer.update()
        edit_objects(a)
        pick('FACE', roof)
        assert component_sets.needs_repair(C, broken)
        assert bpy.ops.ed.undo_push(message='Before detach') == {'FINISHED'}
        before = point_state()
    for event in ('ESC', 'RET'):
        with override():
            assert bpy.ops.mesh.axismeld_component_set(
                'INVOKE_DEFAULT', True, action='RENAME', token=broken, source=menubar_runtime.source_token(C),
                owners=component_sets.signature(C)) == {'RUNNING_MODAL'}
        yield from settle()
        with override():
            assert point_state() == before
            path = ROOT / f'detach-{event}.png'
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        key(event)
        yield from settle(10)
        with override():
            if event == 'ESC':
                assert point_state() == before
                passed('detach-cancel')
    with override():
        after = point_state()
        assert [row[0] for row in after[0]] == [first]
        # Both point sets used the first set's identity layer. Detaching the
        # second record must not free, rename, or rewrite that shared layer.
        assert [name for name, _ in before[2]] == ['.axm_' + first + '_p']
        assert after[2:] == before[2:]
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from settle()
    with override():
        assert point_state() == before
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from settle()
    with override():
        assert point_state() == after
        action('SELECT', first)
        assert points() == [(1, 1, 1)]
    passed('detach-confirm-undo-redo')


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
        cube()
        pick('VERT', upper)
        baseline = set(mesh().verts.layers.float_vector.keys())
    yield from management_history(override, 'CREATE', name='角点 Corner')
    with override():
        token = lookup('角点 Corner')[0]
    window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    for locale in ('en_US', 'zh_HANS'):
        C.preferences.view.language = locale
        yield from settle()
        assert C.preferences.view.language == locale
        with override():
            pick('FACE', roof)
            before = snapshot()
            assert bpy.ops.ed.undo_push(message='Before component recall') == {'FINISHED'}
        for identifier in ('maya.common.create.sets', bar._QUICK_SELECT):
            with override():
                assert bpy.ops.wm.call_menu(name=bar._MENU_NAMES[identifier]) in ({'INTERFACE'}, {'FINISHED'})
            yield from settle()
            with override():
                path = ROOT / f'{locale}-{identifier}.png'
                assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
                assert path.stat().st_size > 0
            key('ESC' if identifier != bar._QUICK_SELECT else 'ONE')
            yield from settle(10)
        with override():
            assert points() == [(1, 1, 1)], points()
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from settle()
        with override():
            assert snapshot() == before
            assert bpy.ops.ed.redo() == {'FINISHED'}
        yield from settle()
        with override():
            assert points() == [(1, 1, 1)], points()
        passed(locale + '-menu-undo-redo')

    yield from management_history(override, 'RENAME', token, name='更新目标')
    with override():
        assert lookup('更新目标')[0] == token
        pick('VERT', lambda v: v.co.x == -1)
        expected = points()
    yield from management_history(override, 'UPDATE', token)
    with override():
        new = lookup('更新目标')[0]
        assert new != token
        pick('FACE', roof)
        action('SELECT', new)
        assert points() == expected
    yield from management_history(override, 'DELETE', new)
    with override():
        assert not component_sets.rows(C)
        assert set(mesh().verts.layers.float_vector.keys()) == baseline

    yield from repair_dialog(override, key)


if not bpy.app.background:
    steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_COMPONENT_SETS_PASS', flush=True)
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
