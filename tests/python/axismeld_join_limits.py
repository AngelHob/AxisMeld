# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""M120: native object Join preflight, cancellation integrity, and unmarked inputs."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()
CORE = ('label', 'bookmark', 'shared', 'damaged', 'unrelated', 'tagged', 'artist')
ALL = (*CORE, 'damaged-prefix')
DENY = {'label': 'LABEL', 'bookmark': 'LABEL', 'shared': 'SHARED',
        'damaged': 'DATA', 'damaged-prefix': 'DATA'}
FIELDS = ('axismeld_component_sets', 'axismeld_face_bookmarks', 'axismeld_quick_members', 'axismeld_isolate_tags')
OFFSET = {'A': 0, 'B': 4, 'C': 8}


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('core', 'all', *ALL), default='core')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and assertions required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    cases = {'core': CORE, 'all': ALL}.get(args.case, (args.case,))
    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    result = dict(passed=False, script=digest(SCRIPT), binary=digest(exe), runs={})
    try:
        for case in cases:
            work = root/case
            work.mkdir()
            log = work/'events.log'
            cmd = [str(exe), '--background', '--factory-startup', '--threads', '1', '--offline-mode',
                   '--disable-autoexec', '--python-exit-code', '1', '--python', str(SCRIPT), '--', case]
            run = result['runs'][case] = run_private(cmd, isolated_environment(work), log, timeout=90)
            raw = log.read_bytes()
            sys.stdout.buffer.write(raw[-1100:])
            state = work/'state.json'
            data = json.loads(state.read_text('utf8')) if state.exists() else {}
            run.update(trace=data.get('trace'), status=data.get('status'), errors=data.get('errors'))
            run['passed'] = bool(run['returncode'] == run['foreground'] == 0 and run['samples'] > 0
                                 and data.get('passed') and ('M120_OK '+case).encode() in raw
                                 and raw.rstrip().endswith(b'Blender quit')
                                 and not any(x in raw for x in
                                             (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed:')))
            if run['foreground'] or (run['returncode'] and not state.exists()):
                break
        result['passed'] = len(result['runs']) == len(cases) and all(r['passed'] for r in result['runs'].values())
    finally:
        (root/'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def geometry(name):
    x = OFFSET[name]
    return [(x+u, v, 0) for u, v in ((0, 0), (2, 0), (2, 1), (0, 1))], [(0, 1, 2), (0, 2, 3)]


def canonical(points):
    return min(points[i:]+points[:i] for i in range(len(points)))


def expected_geometry():
    vertices, edges, faces = [], set(), []
    for name in 'AB':
        points, polygons = geometry(name)
        vertices.extend(points)
        for i, poly in enumerate(polygons):
            loop = tuple(points[j] for j in poly)
            faces.append((OFFSET[name]+i, canonical(loop)))
            edges.update(tuple(sorted(pair)) for pair in zip(loop, loop[1:]+loop[:1]))
    return dict(vertices=sorted(vertices), edges=sorted(edges), faces=sorted(faces))


def create(name):
    mesh = bpy.data.meshes.new('Mesh'+name)
    points, faces = geometry(name)
    mesh.from_pydata(points, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    C.scene.collection.objects.link(obj)
    attr = mesh.attributes.new('ArtistFace', 'INT', 'FACE')
    for i, item in enumerate(attr.data):
        item.value = OFFSET[name]+i
    mesh.attributes.active = attr


def select(names, active):
    assert C.mode == 'OBJECT'
    for obj in C.scene.objects:
        obj.select_set(obj.name in names)
    C.view_layer.objects.active = C.scene.objects[active]
    C.view_layer.update()
    assert {o.name for o in C.selected_objects} == set(names)


def member(name, module, index, token=None, label='Panel', source=None):
    select(name, name)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    obj = C.edit_object
    assert tuple(C.objects_in_mode) == (obj,)
    try:
        if token is None:
            C.tool_settings.mesh_select_mode = (False, False, True)
            assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
            bm = bmesh.from_edit_mesh(obj.data)
            bm.select_mode = {'FACE'}
            bm.faces.ensure_lookup_table()
            bm.faces[index].select_set(True)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
            token = module.edit(C, 'CREATE', name=label)
        parts = module.members(C, token)
        assert set(parts) == {obj} and set(parts[obj]) == {'FACE'}
        bm = bmesh.from_edit_mesh(obj.data)
        layer = bm.faces.layers.int['ArtistFace']
        ids = [f[layer] for f in bm.faces]
        assert all(0 <= i < len(ids) for i in parts[obj]['FACE'])
        assert [ids[i] for i in parts[obj]['FACE']] == [OFFSET[source or name]+index]
        return token
    finally:
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        C.view_layer.update()


def corrupt(name, raw):
    obj = C.scene.objects[name]
    setattr(obj, groups.DIRECTORY, raw)
    assert getattr(obj, groups.DIRECTORY) == raw and groups.DIRECTORY not in obj
    try:
        groups._read(obj)
    except sets.SetError:
        return
    raise AssertionError('Damaged fixture unexpectedly decoded')


def setup():
    assert set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for name in 'ABC' if CASE in ('shared', 'unrelated', 'tagged') else 'AB':
        create(name)
    C.view_layer.update()
    objects = C.scene.objects
    tokens = {}
    if CASE in ('label', 'bookmark'):
        module = fb if CASE == 'bookmark' else groups
        tokens['A'] = member('A', module, 0)
        tokens['B'] = member('B', module, 1, label='Other' if module is fb else 'Panel')
        if module is fb:
            rows = fb.read(objects['B'])
            rows[0][1] = 'Panel'
            setattr(objects['B'], fb.DIRECTORY, fb.encode(rows))
        assert tokens['A'] != tokens['B']
        for i, name in enumerate('AB'):
            row, = groups._read(objects[name], directory=module.DIRECTORY)
            assert row[:2] == [tokens[name], 'Panel']
            member(name, module, i, tokens[name])
    elif CASE == 'shared':
        tokens['C'] = member('C', groups, 1)
        objects['B'].data = objects['C'].data
        C.view_layer.update()
        assert objects['B'].data.users == 2
        assert not any(getattr(objects[n], key) for n in 'AB' for key in FIELDS)
        member('C', groups, 1, tokens['C'])
    elif CASE in ('unrelated', 'tagged'):
        if CASE == 'tagged':
            tokens['A'] = member('A', groups, 0)
        corrupt('C', 'AMCS1:{broken')
    elif CASE == 'artist':
        for name in 'AB':
            obj = objects[name]
            for key, value in zip(FIELDS, ('AMCS1:{bad', 'AMFB1:{bad', 'a'*32+':0', 'b'*32)):
                obj[key] = value+name
                assert not getattr(obj, key) and obj[key] == value+name
                attr = obj.data.attributes.new(key, 'INT', 'FACE')
                for i, item in enumerate(attr.data):
                    item.value = 100+OFFSET[name]+i
    else:
        tokens['A'] = member('A', groups, 0)
        raw = getattr(objects['A'], groups.DIRECTORY)
        assert raw.startswith('AMCS1:')
        corrupt('A', 'AMCS1:{broken' if CASE == 'damaged' else 'X'+raw[1:])
    if CASE in DENY:
        objects['B'].parent = objects['A']
        objects['A'].location.y = 3
    select('AB', 'B')
    assert bpy.ops.object.join.poll()
    return tokens


def mesh_geometry(mesh):
    verts = [tuple(v.co) for v in mesh.vertices]
    tags = mesh.attributes['ArtistFace'].data
    return dict(vertices=sorted(verts),
                edges=sorted(tuple(sorted(verts[i] for i in e.vertices)) for e in mesh.edges),
                faces=sorted((tag.value, canonical(tuple(verts[i] for i in f.vertices)))
                             for tag, f in zip(tags, mesh.polygons, strict=True)))


def snapshot():
    result = {}
    for obj in bpy.data.objects:
        mesh = obj.data
        attrs = {}
        for attr in mesh.attributes:
            if attr.name in FIELDS or attr.name.startswith('.axm_') or attr.name == 'ArtistFace':
                values = [tuple(v.vector) if attr.data_type == 'FLOAT_VECTOR' else v.value for v in attr.data]
                attrs[attr.name] = (attr.domain, attr.data_type, values)
        result[obj.name] = dict(uid=obj.session_uid, mesh=mesh.session_uid, users=mesh.users,
                                parent=obj.parent.session_uid if obj.parent else None,
                                matrix=[tuple(row) for row in obj.matrix_world],
                                inverse=[tuple(row) for row in obj.matrix_parent_inverse],
                                geometry=mesh_geometry(mesh), attributes=attrs,
                                active=getattr(mesh.attributes.active, 'name', None),
                                system={key: getattr(obj, key) for key in FIELDS},
                                custom={key: obj.get(key) for key in FIELDS},
                                selected=obj.select_get())
    return dict(objects=result, scene=sorted(C.scene.objects.keys()), active=C.active_object.name)


def perform(state):
    prepare, finish = component_join.prepare, component_join.finish

    def observed_prepare(objects, offsets):
        result = prepare(objects, offsets)
        ready = isinstance(result, dict) and result['snapshot'].startswith('AMJOIN1:')
        state['trace'].append('READY' if ready else result)
        return result

    def observed_finish(active, snapshot):
        result = finish(active, snapshot)
        state['trace'].append('COMMITTED' if result else 'FAILED')
        return result

    with patch.object(component_join, 'prepare', observed_prepare), patch.object(component_join, 'finish', observed_finish):
        try:
            state['status'] = sorted(bpy.ops.object.join())
        except RuntimeError as exc:
            state['status'] = ['ERROR']
            state['report'] = str(exc)
    C.view_layer.update()


def check(state):
    before, after = state['before'], state['after']
    old, now = before['objects'], after['objects']
    errors = state['errors']
    tokens = state['tokens']
    if CASE in DENY:
        if state['status'] not in (['ERROR'], ['CANCELLED']) or state['trace'] != [DENY[CASE]]:
            errors.append('expected preflight rejection '+DENY[CASE])
        if before != after:
            errors.append('originals changed')
        elif CASE in ('label', 'bookmark', 'shared'):
            for name, token in tokens.items():
                member(name, fb if CASE == 'bookmark' else groups, int(name != 'A'), token)
        return
    if state['status'] != ['FINISHED'] or state['trace'] != (['READY', 'COMMITTED'] if CASE == 'tagged' else []):
        errors.append('wrong join path')
    if (set(now) != set(old)-{'A'} or set(after['scene']) != set(now) or after['active'] != 'B'
            or now['B']['uid'] != old['B']['uid'] or now['B']['mesh'] != old['B']['mesh']
            or now['B']['geometry'] != expected_geometry()):
        errors.append('joined geometry or identity')
    if 'C' in old and now.get('C') != old['C']:
        errors.append('external object changed')
    if CASE == 'tagged':
        member('B', groups, 0, tokens['A'], source='A')
    elif any(now['B']['system'].values()):
        errors.append('spurious system fields')
    if CASE == 'artist':
        if now['B']['custom'] != old['B']['custom']:
            errors.append('artist properties changed')
        for key in FIELDS:
            layer = now['B']['attributes'].get(key)
            if not layer or layer[:2] != ('FACE', 'INT') or layer[2] != [104, 105, 100, 101]:
                errors.append('artist layer '+key)


def run():
    assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.data.filepath
    assert not bpy.app.online_access and not C.preferences.filepaths.use_scripts_auto_execute
    assert CASE in ALL and ROOT.name == CASE and Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    state = dict(case=CASE, passed=False, errors=[], trace=[])
    path = ROOT/'state.json'
    try:
        state['tokens'] = setup()
        state['before'] = snapshot()
        path.write_text(json.dumps(state, indent=2), encoding='utf8')
        perform(state)
        state['after'] = snapshot()
        check(state)
        state['passed'] = not state['errors']
    except Exception:
        state['errors'].append(traceback.format_exc())
    finally:
        path.write_text(json.dumps(state, indent=2), encoding='utf8')
    print('M120_OK' if state['passed'] else 'M120_FAIL', CASE,
          state.get('status'), state['trace'], state['errors'], flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_join, component_sets as groups, face_bookmarks as fb, set_management as sets

    ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    C, CASE = bpy.context, sys.argv[-1]
    run()
