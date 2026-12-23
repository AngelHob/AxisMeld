# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify incremental selection set membership in isolated AxisMeld processes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--background', action='store_true')
    group.add_argument('--extended-gui', action='store_true')
    args = parser.parse_args()
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    result = dict(binarySha256=digest(exe), passed=False, cases=0)
    stages = ('create', 'verify') if args.background else ('gui',)
    for stage in stages:
        work = root / stage
        work.mkdir()
        options = ['--background', '--factory-startup'] if args.background else [
            '--window-border', '--window-geometry', '70', '70', '1440', '900']
        command = [str(exe), *options, '--offline-mode', '--disable-autoexec',
                   '--python-exit-code', '1', '--python', str(Path(__file__).resolve()), '--', stage]
        log = work / 'events.log'
        env = isolated_environment(work)
        if args.background:
            with log.open('xb') as stream:
                proc = subprocess.run(command, env=env, cwd=work, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
            report = dict(returncode=proc.returncode)
        else:
            from axismeld_monitor_runner import run_private
            report = run_private(command, env, log, timeout=120)
        data = log.read_bytes()
        sys.stdout.buffer.write(data)
        report['cases'] = data.count(b'MEMBER_CASE ')
        result[stage] = report
        result['cases'] += report['cases']
        path = root / 'result.json'
        path.write_text(json.dumps(result, indent=2), encoding='utf8')
        if (report['returncode'] or report.get('foreground') or b'MEMBERS_PASS' not in data or
                b'Traceback' in data or b'Not freed memory blocks' in data):
            raise SystemExit(1)
        if args.background:
            current = digest(root / 'members.blend')
            if result.setdefault('blendSha256', current) != current:
                raise RuntimeError('Saved file changed during verification')
    result['passed'] = True
    path.write_text(json.dumps(result, indent=2), encoding='utf8')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_sets, component_tracking, menubar_runtime, quick_sets

C = bpy.context
STAGE = sys.argv[-1]
FOLDER = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ROOT = FOLDER.parent
assert __debug__ and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(FOLDER)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
OPS = (bpy.ops.object.axismeld_quick_set, bpy.ops.mesh.axismeld_component_set)
ACTIONS = {op.idname(): [x.identifier for x in op.get_rna_type().properties['action'].enum_items] for op in OPS}
print('ACTION_ENUMS', ACTIONS, flush=True)
assert all({'ADD', 'REMOVE'} <= set(actions) for actions in ACTIONS.values()), 'ADD or REMOVE unavailable'


def passed(name):
    print('MEMBER_CASE', name, flush=True)


def action(verb, token='', *, name='', expected='FINISHED'):
    op = OPS[C.mode == 'EDIT_MESH']
    result = op('EXEC_DEFAULT', True, action=verb, token=token, name=name, source=menubar_runtime.source_token(C))
    assert result == {expected}, (verb, token, result, expected)


def row(name):
    rows = quick_sets.rows(C.scene) if C.mode == 'OBJECT' else component_sets.rows(C)
    result, = [r for r in rows if r[1] == name]
    return result


def object_pick(*names):
    assert C.mode == 'OBJECT'
    for obj in C.selectable_objects:
        obj.select_set(obj.name in names)
    C.view_layer.objects.active = C.scene.objects[names[0]]
    assert {obj.name for obj in C.selected_objects} == set(names)


def object_check(token, names):
    assert [obj.name for obj in quick_sets.members(C.scene, token)] == names
    action('SELECT', token)
    assert {o.name for o in C.selected_objects} == set(names)
    assert C.active_object.name == names[0]


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}


def cube():
    if C.mode != 'OBJECT':
        mode('OBJECT')
    assert bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0)) == {'FINISHED'}
    name = C.active_object.name
    mode('EDIT')
    return name


def edit(*names):
    if C.mode != 'OBJECT':
        mode('OBJECT')
    object_pick(*names)
    mode('EDIT')
    assert {obj.name for obj in C.objects_in_mode} == set(names)


def mesh(obj=None):
    return bmesh.from_edit_mesh((obj or C.edit_object).data)


MASKS = {'P': (True, False, False), 'B': (True, False, False),
         'E': (False, True, False), 'F': (False, False, True)}


def pick(part, owner=None):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = MASKS[part]
    obj = C.scene.objects[owner] if owner else C.edit_object
    bm = mesh(obj)
    if part in ('P', 'B'):
        target = (1, 1, 1) if part == 'P' else (-1, -1, -1)
        item, = [v for v in bm.verts if tuple(v.co) == target]
    elif part == 'E':
        item, = [e for e in bm.edges if all(v.co.x == v.co.z == 1 for v in e.verts)]
    else:
        item, = [f for f in bm.faces if all(v.co.z == 1 for v in f.verts)]
    item.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(obj.data, destructive=False, loop_triangles=False)
    assert item.select and not item.hide


def location(obj=None):
    bm = mesh(obj)
    return (sorted(tuple(v.co) for v in bm.verts if v.select),
            sorted(tuple(sorted(tuple(v.co) for v in e.verts)) for e in bm.edges if e.select),
            sorted(tuple(sorted(tuple(v.co) for v in f.verts)) for f in bm.faces if f.select))


def check_sources(obj, bm, layers):
    # Only pristine cubes here. The negative topology case deliberately removes a vertex.
    if len(bm.verts) != 8 or len(bm.faces) != 6:
        return
    raw = obj.axismeld_component_sets
    records = json.loads(raw.split(':', 1)[1]) if raw else []
    owners = {row[4].get('owner', row[0]) for row in records}
    assert all(row[4].get('witness') == 6 for row in records)
    assert {key for key in layers if key.endswith('_w')} == {f'.axm_{owner}_w' for owner in owners}
    assert {key for key in layers if key.endswith('_p')} == {f'.axm_{owner}_p' for owner in owners}
    for owner in owners:
        point_layer = bm.verts.layers.float_vector[f'.axm_{owner}_p']
        salt = int(owner[:6], 16)
        ids = {v: component_tracking._decode(v[point_layer]) ^ salt for v in bm.verts}
        assert sorted(ids.values()) == list(range(8))
        rings = []
        for face in bm.faces:
            seq = tuple(ids[v] for v in face.verts)
            rings.append(min(r[i:] + r[:i] for r in (seq, seq[::-1]) for i in range(len(seq))))
        ranks = [sorted(rings).index(ring) + 1 for ring in rings]
        assert layers[f'.axm_{owner}_w'] == ranks


def snapshot():
    if C.mode == 'OBJECT':
        return ((C.active_object.name, sorted(o.name for o in C.selected_objects)),
                getattr(C.scene, quick_sets.SETS),
                sorted((o.name, getattr(o, quick_sets.TAGS), o.hide_get()) for o in C.scene.objects))
    choices, records = {}, {}
    for obj in C.objects_in_mode:
        bm = mesh(obj)
        hidden = tuple(tuple(e.hide for e in seq) for seq in (bm.verts, bm.edges, bm.faces))
        choices[obj.name] = location(obj), hidden
        layers = {}
        for seq, store in ((bm.verts, bm.verts.layers.float_vector), (bm.edges, bm.edges.layers.int),
                           (bm.faces, bm.faces.layers.int)):
            for name in store.keys():
                if name.startswith('.axm_'):
                    layer = store[name]
                    layers[name] = [tuple(e[layer]) if isinstance(e, bmesh.types.BMVert) else e[layer] for e in seq]
        check_sources(obj, bm, layers)
        records[obj.name] = obj.axismeld_component_sets, layers
    return ((tuple(C.tool_settings.mesh_select_mode), choices), records, component_sets.rows(C))


def unchanged(verb, token, *, reason=None, expected='CANCELLED'):
    before = snapshot()
    action(verb, token, expected=expected)
    assert snapshot() == before
    if reason:
        try:
            if C.mode == 'OBJECT':
                quick_sets.edit(bpy.data, C.scene, verb, token=token, members=quick_sets.selected(C))
            else:
                component_sets.edit(C, verb, token=token)
        except ValueError as error:
            assert str(error) == reason, (verb, str(error), reason)
        else:
            raise AssertionError((verb, reason))
        assert snapshot() == before


def change(verb, token, name):
    before = snapshot()[0]
    action(verb, token)
    new = row(name)[0]
    assert new != token and snapshot()[0] == before
    return new


def object_cases():
    object_pick('Cube')
    action('CREATE', name='Objects')
    token = row('Objects')[0]
    unchanged('ADD', token)
    unchanged('REMOVE', token, reason='LAST')
    object_pick('Light')
    unchanged('REMOVE', token)
    stale = token
    token = change('ADD', token, 'Objects')
    unchanged('REMOVE', stale)
    object_check(token, ['Cube', 'Light'])
    object_pick('Camera')
    C.scene.objects['Cube'].hide_set(True)
    C.view_layer.update()
    token = change('ADD', token, 'Objects')
    assert row('Objects')[2] == ['Cube', 'Light', 'Camera']
    object_pick('Light')
    token = change('REMOVE', token, 'Objects')
    assert C.scene.objects['Cube'].hide_get()
    C.scene.objects['Cube'].hide_set(False)
    C.view_layer.update()
    object_check(token, ['Cube', 'Camera'])
    passed('object-add-remove-hidden-order-stale-last')
    dummy = bpy.data.objects.new('Gone', None)
    C.scene.collection.objects.link(dummy)
    C.view_layer.update()
    object_pick('Light', 'Gone')
    action('CREATE', name='Broken')
    broken = row('Broken')[0]
    bpy.data.objects.remove(dummy, do_unlink=True)
    C.view_layer.update()
    object_pick('Camera')
    unchanged('ADD', broken, reason='INCOMPLETE')
    object_pick('Light')
    unchanged('REMOVE', broken, reason='INCOMPLETE')
    action('DELETE', broken)
    passed('incomplete-object-group-preserved')
    return token


def check_parts(token, parts):
    pick('B')
    action('SELECT', token)
    assert tuple(C.tool_settings.mesh_select_mode) == tuple(p in parts for p in 'PEF')
    points, edges, faces = location()
    if 'F' in parts:
        assert points == [(x, y, 1) for x in (-1, 1) for y in (-1, 1)]
        assert len(edges) == 4 and faces == [tuple(points)]
    elif 'E' in parts:
        assert points == [(1, -1, 1), (1, 1, 1)] and edges == [tuple(points)] and not faces
    else:
        assert (points, edges, faces) == ([(1, 1, 1)], [], [])


def overlap():
    name = cube()
    pick('F')
    action('CREATE', name='Overlap')
    token = row('Overlap')[0]
    for part, parts in [('E', 'EF'), ('P', 'PEF')]:
        pick(part)
        token = change('ADD', token, 'Overlap')
        assert row('Overlap')[2] == 'MIXED'
        check_parts(token, parts)
    pick('P')
    unchanged('ADD', token)
    pick('B')
    unchanged('REMOVE', token)
    passed('explicit-face-edge-corner-overlap')
    return name, token


def split_overlap(token):
    check_parts(token, 'PEF')
    for part, parts in [('F', 'PE'), ('E', 'P')]:
        pick(part)
        token = change('REMOVE', token, 'Overlap')
        check_parts(token, parts)
    assert row('Overlap')[2] == 'POINT'
    pick('P')
    unchanged('REMOVE', token, reason='LAST')
    passed('independent-removal-back-to-point')


def hidden_and_invalid():
    cube()
    pick('P')
    action('CREATE', name='Hidden')
    token = row('Hidden')[0]
    assert bpy.ops.mesh.hide(unselected=False) == {'FINISHED'}
    pick('B')
    token = change('ADD', token, 'Hidden')
    action('SELECT', token)
    assert location()[0] == [(-1, -1, -1)]
    token = change('REMOVE', token, 'Hidden')
    assert any(v.hide and tuple(v.co) == (1, 1, 1) for v in mesh().verts)
    unchanged('SELECT', token)
    assert bpy.ops.mesh.reveal(select=False) == {'FINISHED'}
    check_parts(token, 'P')
    assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
    pick('B')
    unchanged('ADD', token)
    unchanged('REMOVE', token)
    action('DELETE', token)
    passed('hidden-component-and-removed-identity')


def cross_object():
    a, b = cube(), cube()
    edit(a, b)
    pick('F', a)
    action('CREATE', name='Pair')
    token = row('Pair')[0]
    pick('P', b)
    token = change('ADD', token, 'Pair')
    assert row('Pair')[2] == 'MIXED'
    pick('B', a)
    action('SELECT', token)
    assert len(location(C.scene.objects[a])[2]) == 1
    assert location(C.scene.objects[b])[0] == [(1, 1, 1)]
    edit(a)
    pick('B')
    unchanged('ADD', token)
    unchanged('REMOVE', token)
    edit(a, b)
    pick('F', a)
    token = change('REMOVE', token, 'Pair')
    assert row('Pair')[2] == 'POINT'
    assert not C.scene.objects[a].axismeld_component_sets
    assert not snapshot()[1][a][1]
    edit(b)
    check_parts(token, 'P')
    action('DELETE', token)
    passed('cross-object-join-partial-leave')


def shared_layers():
    cube()
    pick('B')
    action('CREATE', name='Anchor')
    base = row('Anchor')[0]
    anchor_layers = snapshot()[1][C.edit_object.name][1]
    points = {key for key in anchor_layers if key.endswith('_p')}
    assert points == {f'.axm_{base}_p'}
    assert set(anchor_layers) == points | {f'.axm_{base}_w'}
    pick('F')
    action('CREATE', name='Shared')
    token = row('Shared')[0]
    for verb, part in [('ADD', 'E'), ('ADD', 'P'), ('REMOVE', 'F')]:
        pick(part)
        token = change(verb, token, 'Shared')
        layers = snapshot()[1][C.edit_object.name][1]
        assert {key for key in layers if key.endswith('_p')} == points
        assert all(layers.get(key) == value for key, value in anchor_layers.items())
        action('SELECT', base)
        assert location()[0] == [(-1, -1, -1)]
    action('DELETE', base)
    layers = snapshot()[1][C.edit_object.name][1]
    assert set(layers) == set(anchor_layers) | {f'.axm_{token}_e'}
    assert all(layers[key] == values for key, values in anchor_layers.items())
    check_parts(token, 'PE')
    action('DELETE', token)
    assert not component_sets.rows(C)
    assert snapshot()[1][C.edit_object.name] == ('', {})
    mode('OBJECT')
    assert not any(name.startswith('.axm_') for name in C.active_object.data.attributes.keys())
    passed('shared-layer-retention-and-cleanup')


def background():
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))
    path = ROOT / 'members.blend'
    packet = ROOT / 'expected.json'
    if STAGE == 'create':
        objects = object_cases()
        hidden_and_invalid()
        cross_object()
        shared_layers()
        owner, token = overlap()
        split_overlap(token)
        pick('E')
        token = change('ADD', row('Overlap')[0], 'Overlap')
        pick('F')
        token = change('ADD', token, 'Overlap')
        check_parts(token, 'PEF')
        markers = snapshot()[1][owner][1]
        mode('OBJECT')
        values = dict(objects=objects, markers=markers, owner=owner, token=token, directory=C.active_object.axismeld_component_sets,
                      scene=getattr(C.scene, quick_sets.SETS))
        packet.write_text(json.dumps(values, indent=2), encoding='utf8')
        assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
        passed('save')
    else:
        assert STAGE == 'verify'
        assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False) == {'FINISHED'}
        expected = json.loads(packet.read_text(encoding='utf8'))
        assert getattr(C.scene, quick_sets.SETS) == expected['scene']
        object_check(expected['objects'], ['Cube', 'Camera'])
        edit(expected['owner'])
        assert C.edit_object.axismeld_component_sets == expected['directory']
        assert row('Overlap')[0] == expected['token']
        markers = snapshot()[1][expected['owner']][1]
        assert json.loads(json.dumps(markers)) == expected['markers']
        split_overlap(expected['token'])
        passed('fresh-process-recall-and-split')
    print('MEMBERS_PASS', STAGE, flush=True)


def settle():
    for _ in range(5):
        yield


def history(override, verb, token, label):
    with override():
        before = snapshot()
        assert bpy.ops.ed.undo_push(message='Before ' + verb) == {'FINISHED'}
        updated = change(verb, token, label)
        after = snapshot()
    yield from settle()
    for op, expected in ((bpy.ops.ed.undo, before), (bpy.ops.ed.redo, after)):
        with override():
            assert op() == {'FINISHED'}
        yield from settle()
        with override():
            actual = snapshot()
            assert actual == expected, (label, verb, op.idname(), actual, expected)
    passed(label + '-' + verb + '-undo-redo')
    return updated


def suite():
    window = C.window
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def override():
        return C.temp_override(window=window, area=area, region=region)

    with override():
        object_pick('Cube')
        action('CREATE', name='Objects')
        token = row('Objects')[0]
        object_pick('Light')
    token = yield from history(override, 'ADD', token, 'Objects')
    with override():
        object_check(token, ['Cube', 'Light'])
        object_pick('Cube')
    token = yield from history(override, 'REMOVE', token, 'Objects')
    with override():
        object_check(token, ['Light'])
        cube()
        pick('F')
        action('CREATE', name='Overlap')
        token = row('Overlap')[0]
    for verb, part, parts in [('ADD', 'E', 'EF'), ('ADD', 'P', 'PEF'), ('REMOVE', 'F', 'PE'), ('REMOVE', 'E', 'P')]:
        with override():
            pick(part)
        token = yield from history(override, verb, token, 'Overlap')
        with override():
            check_parts(token, parts)


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('MEMBERS_PASS', STAGE, flush=True)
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
    steps = suite()
    bpy.app.timers.register(tick, first_interval=.9)
