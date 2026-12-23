# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline acceptance on a local Tide07 duplicate in three fresh processes."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

SCRIPT = Path(__file__).resolve()
STEPS = ('create', 'modify', 'verify')
FILES = ('Input.blend', 'Initial.blend', 'Revised.blend')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def launch():
    if not __debug__:
        raise RuntimeError('Assertions are required for acceptance checks')
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('--blender', '--project', '--output'):
        parser.add_argument(option, type=Path, required=True)
    args = parser.parse_args()
    exe = args.blender.resolve(strict=True)
    source = args.project.resolve(strict=True)
    root = args.output.resolve()
    textures = source.parent.parent / 'textures'
    assert source.suffix.lower() == '.blend' and (textures / 'HullMark.png').is_file()
    assert not root.is_relative_to(exe.parent) and not root.is_relative_to(textures)
    assert not root.is_relative_to(source.parent)
    root.mkdir(parents=True)
    assets = root / 'assets'
    assets.mkdir()
    original = digest(source)
    report = dict(input=original, binary=digest(exe), script=digest(SCRIPT), stages=[], passed=False)
    try:
        shutil.copyfile(source, assets / FILES[0])
        shutil.copytree(textures, root / 'textures')
        assert digest(assets / FILES[0]) == original
        expected = original
        for index, step in enumerate(STEPS):
            folder = root / step
            folder.mkdir()
            env = isolated_environment(folder)
            env['PYTHONUTF8'] = '1'
            cmd = [exe, '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--threads', '1', '--python-exit-code', '1', '--python', SCRIPT, '--', step]
            log = folder / 'events.log'
            with log.open('xb') as stream:
                process = subprocess.run(cmd, cwd=folder, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                         timeout=300)
            data = log.read_bytes()
            sys.stdout.buffer.write(data[-1600:])
            assert process.returncode == 0 and b'RELATIONS_WORKFLOW_PASS' in data
            assert not any(flag in data for flag in (b'Traceback', b'Not freed memory blocks', b'| ERROR'))
            row = read(folder / 'stage.json')
            assert row['input'] == expected == digest(assets / FILES[index])
            if index:
                assert row['modules'] == report['stages'][0]['modules']
            report['stages'].append(row)
            expected = row.get('output')
        assert all(digest(assets / FILES[i]) == row['input'] for i, row in enumerate(report['stages']))
    finally:
        report['unchanged'] = (digest(source) == original and digest(exe) == report['binary']
                               and digest(SCRIPT) == report['script'])
        report['passed'] = report['unchanged'] and len(report['stages']) == len(STEPS) and sys.exc_info()[0] is None
        write(root / 'result.json', report)
    assert report['passed']


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy
import bmesh
from axismeld import component_sets, menubar_runtime, pose_sets, quick_sets, set_management
from bl_ui import space_axismeld_outliner_sets as reverse, space_axismeld_sets as editor

C, D = bpy.context, bpy.data
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ROOT = WORK.parent
STAGE = STEPS.index(sys.argv[-1])
INPUT = ROOT / 'assets' / FILES[STAGE]
BIN = Path(bpy.app.binary_path).resolve().parent
assert __debug__ and bpy.app.background and not bpy.app.online_access and not D.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
C.preferences.use_preferences_save = False
assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
MODULES = (component_sets, menubar_runtime, pose_sets, quick_sets, set_management, reverse, editor)
assert all(Path(m.__file__).resolve().is_relative_to(BIN) for m in MODULES)
report = dict(input=digest(INPUT), modules={m.__name__: digest(Path(m.__file__)) for m in MODULES},
              step=STEPS[STAGE], recalls=0, renames=0, lookups=0, foreignRejected=0)
assert bpy.ops.wm.open_mainfile(filepath=str(INPUT), load_ui=False, use_scripts=False) == {'FINISHED'}
assert Path(D.filepath).resolve() == INPUT and not D.libraries
assert Path(bpy.path.abspath(D.images['HullMark.png'].filepath)).resolve(strict=True) == ROOT / 'textures/HullMark.png'
C.workspace['axismeld_maya_layout'] = 1
C.preferences.view.use_axismeld_blender_ui = False
DOMAINS = ('POINT', 'EDGE', 'FACE')
TARGETS = ('Hull_Pressure', 'Flexible hose')
RIG = 'RIG_Sub'
COMMON = 'EDGE-12-5'


# Geometry fixtures from axismeld_component_production and axismeld_tide_component_sets.
def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def asset():
    obj = C.active_object
    data = obj.data
    return dict(size=[len(data.vertices), len(data.edges), len(data.polygons), len(data.loops)],
                vertices=fingerprint([tuple(v.co) for v in data.vertices]),
                edges=fingerprint([tuple(e.vertices) for e in data.edges]),
                faces=fingerprint([tuple(f.vertices) for f in data.polygons]),
                sharp=fingerprint([e.use_edge_sharp for e in data.edges]),
                seams=fingerprint([e.use_seam for e in data.edges]),
                smooth=fingerprint([f.use_smooth for f in data.polygons]),
                uv={uv.name: [uv.active_render, fingerprint([tuple(v.vector) for v in uv.uv])]
                    for uv in data.uv_layers}, activeUV=data.uv_layers.active.name,
                slots=[[m.name, list(m.diffuse_color)] for m in data.materials],
                materials=fingerprint([f.material_index for f in data.polygons]),
                groups=[g.name for g in obj.vertex_groups],
                weights=fingerprint([[(g.group, g.weight) for g in v.groups] for v in data.vertices]),
                keys={k.name: [k.value, k.relative_key.name, fingerprint([tuple(p.co) for p in k.data])]
                      for k in data.shape_keys.key_blocks},
                modifiers=[[m.name, m.type, m.show_viewport, m.show_render, getattr(m, 'levels', None),
                            list(m.use_axis) if m.type == 'MIRROR' else None] for m in obj.modifiers],
                user=[obj['axismeld_component_sets'], data['plate_code']],
                paint=fingerprint([i.value for i in data.attributes['finish_id'].data]))


def tracking():
    rows = {}
    for a in C.active_object.data.attributes:
        if a.name.startswith('.axm_'):
            vector = a.data_type == 'FLOAT_VECTOR'
            assert vector or a.data_type == 'INT'
            rows[a.name] = [a.domain, a.data_type, len(a.data) * (12 if vector else 4),
                            fingerprint([tuple(v.vector) if vector else v.value for v in a.data])]
    return rows


def plate():
    # Form a closed shell by bridging the top grid's unpaired directed edges to the underside.
    holes = [(6, 3), (6, 9), (20, 3), (20, 9)]
    points, faces, indices, boundary = [], [], {}, set()

    def index(x, y, z):
        key = (x, y, z)
        if key not in indices:
            indices[key] = len(points)
            for cx, cy in holes:
                if max(abs(x - cx), abs(y - cy)) == 1:
                    radius = 1 / math.hypot(x - cx, y - cy)
                    x, y = cx + radius * (x - cx), cy + radius * (y - cy)
                    break
            points.append((x, y, z))
        return indices[key]

    for x in range(1, 25):
        for y in range(12):
            if any(cx - 1 <= x < cx + 1 and cy - 1 <= y < cy + 1 for cx, cy in holes):
                continue
            ring = ((x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1))
            faces.append([index(*xy, 1) for xy in ring])
            faces.append([index(*xy, 0) for xy in reversed(ring)])
            for a, b in zip(ring, ring[1:] + ring[:1]):
                if (b, a) in boundary:
                    boundary.remove((b, a))
                else:
                    boundary.add((a, b))
    for a, b in sorted(boundary):
        faces.append([index(*a, 1), index(*a, 0), index(*b, 0), index(*b, 1)])
    data = bpy.data.meshes.new('Perforated')
    data.from_pydata(points, [], faces)
    bm = bmesh.new()
    bm.from_mesh(data)
    bm.normal_update()
    rims = [e for e in bm.edges if e.verts[0].co.z == e.verts[1].co.z and
            any(abs(f.normal.z) < .01 for f in e.link_faces)]
    assert len(rims) == 2 * len(boundary)
    bmesh.ops.bevel(bm, geom=rims, offset=.09, segments=2, affect='EDGES')
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert len(bm.verts) - len(bm.edges) + len(bm.faces) == -6
    bm.to_mesh(data)
    bm.free()
    obj = bpy.data.objects.new('Plate', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    C.view_layer.objects.active = obj
    obj.select_set(True)
    obj['axismeld_component_sets'] = 'User-owned metadata'
    data['plate_code'] = 'P04'
    for i, label in enumerate(('Alloy', 'Rim', 'Coating')):
        mat = bpy.data.materials.new(label)
        mat.diffuse_color = (.2 + .25 * i, .4, .6, 1)
        data.materials.append(mat)
    finish = data.attributes.new('finish_id', 'INT', 'FACE')
    for f in data.polygons:
        f.material_index = 2 if f.normal.z > .99 else int(abs(f.normal.z) > .01)
        f.use_smooth = f.material_index == 1
        finish.data[f.index].value = 12 + f.material_index
    for e in data.edges:
        e.use_seam = e.index % 13 == 0
        e.use_edge_sharp = e.index % 5 == 0
    for name, offset in (('Surface', 0), ('Bake', .125)):
        uv = data.uv_layers.new(name=name)
        for loop in data.loops:
            x, y, z = data.vertices[loop.vertex_index].co
            uv.uv[loop.index].vector = (x / 32 + offset, (y + z) / 16)
    for name, side in (('Mount', True), ('Flex', False)):
        group = obj.vertex_groups.new(name=name)
        group.add([v.index for v in data.vertices if (v.co.x < 13) == side], .75, 'REPLACE')
    obj.shape_key_add(name='Basis')
    flex = obj.shape_key_add(name='Flex')
    for v in flex.data:
        v.co.z += .08 * math.sin(v.co.y / 4)
    flex.value = .35
    obj.active_shape_key_index = 0
    obj.modifiers.new('Symmetry', 'MIRROR')
    obj.modifiers.new('Finish', 'SUBSURF').levels = 1
    mode('EDIT')
    mode('OBJECT')
    assert data.uv_layers.active and len(data.uv_layers) == 2 and len(data.materials) == 3
    assert any(e.use_edge_sharp for e in data.edges) and any(e.use_seam for e in data.edges)
    assert not tracking()


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def elements(domain):
    bm = mesh()
    return (bm.verts, bm.edges, bm.faces)[DOMAINS.index(domain)]


def key(item):
    verts = (item,) if isinstance(item, bmesh.types.BMVert) else item.verts
    return tuple(sorted(tuple(v.co) for v in verts))


def target(domain, x=12, y=5):
    return tuple(sorted(((x, y, 1), (x + 1, y, 1), (x, y + 1, 1),
                         (x + 1, y + 1, 1))[:1 << DOMAINS.index(domain)]))


def groups():
    for x in range(10, 14):
        for y in range(4, 7):
            for domain in DOMAINS:
                yield f'{domain}-{x}-{y}', domain, target(domain, x, y)


def selected(domain):
    return sorted(key(e) for e in elements(domain) if e.select)


def pick(domain, *items):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(d == domain for d in DOMAINS)
    chosen = [e for e in elements(domain) if key(e) in items]
    assert len(chosen) == len(items), (domain, items, len(chosen))
    for item in chosen:
        item.select_set(True)
    mesh().select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False, loop_triangles=False)


def act(verb, token='', name=''):
    return bpy.ops.mesh.axismeld_component_set(action=verb, name=name, token=token, source=menubar_runtime.source_token(C))


def tokens():
    return {name: token for token, name, domain in component_sets.rows(C)}


def assert_selection(domain, expected):
    assert tuple(C.tool_settings.mesh_select_mode) == tuple(d == domain for d in DOMAINS)
    assert selected(domain) == sorted(expected), (domain, selected(domain)[:3], expected)


def snapshot():
    rows = {}
    for obj in D.objects:
        if obj.type != 'MESH' or obj.name == 'Plate':
            continue
        mesh = obj.data
        assert not obj.library and not mesh.library and mesh.uv_layers.active and mesh.materials
        rows[obj.name] = {
            'mesh': mesh.name, 'size': [len(mesh.vertices), len(mesh.edges), len(mesh.polygons), len(mesh.loops)],
            'coordinates': fingerprint([tuple(v.co) for v in mesh.vertices]),
            'edges': fingerprint([tuple(e.vertices) for e in mesh.edges]),
            'polygons': fingerprint([tuple(p.vertices) for p in mesh.polygons]),
            'uv': [[layer.name, layer.active_render, fingerprint([tuple(v.vector) for v in layer.uv])]
                   for layer in mesh.uv_layers],
            'activeUV': mesh.uv_layers.active.name,
            'groups': [g.name for g in obj.vertex_groups],
            'weights': fingerprint([[(g.group, g.weight) for g in v.groups] for v in mesh.vertices]),
            'slots': [[s.link, s.material.name] for s in obj.material_slots],
            'materialIndices': fingerprint([p.material_index for p in mesh.polygons]),
        }
    assert len(rows) == 170 and rows[TARGETS[1]]['groups']
    return rows


def obj(name):
    return C.scene.objects[name]


def select(name):
    assert C.mode == 'OBJECT'
    assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
    obj(name).select_set(True)
    C.view_layer.objects.active = obj(name)
    assert list(C.selected_objects) == [obj(name)]


def original():
    rig = obj(RIG)
    assert len(rig.data.bones) == 7 and any(getattr(m, 'object', None) == rig for m in obj(TARGETS[1]).modifiers)
    binding = {o.name: (o.parent.name if o.parent else '', o.parent_type, o.parent_bone,
                        [(m.name, m.type, getattr(getattr(m, 'object', None), 'name', '')) for m in o.modifiers],
                        [(c.name, c.type) for c in o.constraints]) for o in D.objects if o.name != 'Plate'}
    bones = [(b.name, b.parent.name if b.parent else '', tuple(b.head_local), tuple(b.tail_local),
              tuple(rig.pose.bones[b.name].matrix_basis.to_4x4()[i][j] for i in range(4) for j in range(4)))
             for b in rig.data.bones]
    return dict(meshes=fingerprint(snapshot()), binding=fingerprint(binding), bones=fingerprint(bones))


def directories():
    return (C.scene.axismeld_quick_sets, obj('Plate').axismeld_component_sets,
            [(g.name, tuple(g.bone_ids.keys())) for g in obj(RIG).selection_sets])


def inspect(label, kind, expected):
    page, count, index = editor.page_rows(C, SimpleNamespace(query=label, page=0))
    assert count == len(page) == 1 and index == 0, (label, C.mode, page)
    token, name, domain = page[0]
    assert (name, domain) == (label, kind)
    _, (_, found, actual, entries) = editor._read_snapshot(C, token)
    assert (found, actual) == (token, label)
    assert [(e[0], e[1], e[2], e[3]) for e in entries] == expected, entries
    return token


def verify_board(label, split):
    lookup = tokens()
    assert len(lookup) == 36
    a, b = target('EDGE')
    mid = (12.5, 5, 1)
    for title, domain, coords in groups():
        expected = [coords]
        if title == COMMON:
            title = label
            if split:
                expected = [(a, mid), (mid, b)]
        elif split and domain == 'FACE' and a in coords and b in coords:
            expected = [tuple(sorted((*coords, mid)))]
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        assert act('SELECT', lookup[title]) == {'FINISHED'}, title
        assert_selection(domain, expected)
        report['recalls'] += 1
    token = inspect(label, 'EDGE', [('Plate', 'EDGE', 2 if split else 1, 0)])
    assert lookup[label] == token
    return token


def pose_check(label, names):
    bones = obj(RIG).pose.bones
    for bone in bones:
        bone.select = False
    token = inspect(label, 'BONE', [(name, 'BONE', 1, 0) for name in names])
    assert pose_sets.recall(C, token) == 0
    assert {b.name for b in bones if b.select} == set(names)
    for bone in bones:
        bone.select = False
    bones[names[0]].hide = True
    try:
        assert pose_sets.recall(C, token) == 1
        assert {b.name for b in bones if b.select} == set(names[1:])
        assert bones[names[0]].hide
    finally:
        bones[names[0]].hide = False
    return token


def row_context():
    area = next(a for a in C.screen.areas if a.type == 'OUTLINER')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=C.window, area=area, region=region, id=obj(TARGETS[0]))


def object_check(label):
    select('Plate')
    names = (*TARGETS, 'Plate')
    token = inspect(label, 'OBJECT', [(name, 'OBJECT', 1, 0) for name in names])
    assert quick_sets.recall(C, token) == 0 and {o.name for o in C.selected_objects} == set(names)
    select('Plate')
    obj(TARGETS[0]).hide_set(True)
    C.view_layer.update()
    try:
        before = directories()
        with row_context():
            ticket = reverse.origin(C)
            result = reverse.lookup(C, ticket, False)
            assert not result.blocked and [m.label for m in result.matches] == [label, 'Service']
            assert [(m.label, m.hits) for m in reverse.lookup(C, ticket, True).matches] == [(label, 1)]
            reverse.choose(C, result, token)
            report['lookups'] += 2
        browser = editor.state(C)
        assert browser.token == token
        entry = editor._snapshots[browser.name][3][0]
        assert entry[0] == TARGETS[0] and entry[3] == 1
        assert C.active_object == obj('Plate') and list(C.selected_objects) == [obj('Plate')]
        assert directories() == before
    finally:
        obj(TARGETS[0]).hide_set(False)
        C.view_layer.update()
    return token, result


def rename(index, token, previous=None):
    for name in ('制作 A', 'Studio B', COMMON):
        before = directories()
        if index == 0:
            token = quick_sets.edit(D, C.scene, 'RENAME', token=token, name=name)
            if previous:
                with row_context():
                    try:
                        reverse.choose(C, previous, token)
                    except set_management.SetError as exc:
                        assert str(exc) == 'MISSING'
                    else:
                        raise AssertionError('old Outliner request accepted after rename')
                previous = None
        elif index == 1:
            assert act('RENAME', token, name) == {'FINISHED'}
        else:
            token = pose_sets.edit(C, 'RENAME', token=token, name=name)
        after = directories()
        assert [i for i in range(3) if before[i] != after[i]] == [index]
        assert editor._read_snapshot(C, token)[1][2] == name
        report['renames'] += 1


def reject_other_scopes(*keys):
    before = directories()
    for foreign in keys:
        try:
            editor._read_snapshot(C, foreign)
        except set_management.SetError as exc:
            assert str(exc) == 'MISSING'
        else:
            raise AssertionError(('foreign token resolved', C.mode))
    assert before == directories()
    report['foreignRejected'] += len(keys)


def run():
    if STAGE == 0:
        assert 'Plate' not in C.scene.objects
        write(ROOT / 'original.json', original())
        plate()
        write(ROOT / 'plate.json', asset())
        quick_sets.edit(D, C.scene, 'CREATE', name=COMMON, members=[obj(k) for k in (*TARGETS, 'Plate')])
        quick_sets.edit(D, C.scene, 'CREATE', name='Service', members=[obj(k) for k in TARGETS])
    else:
        assert original() == read(ROOT / 'original.json')
        select('Plate')
        previous = read(ROOT / STEPS[STAGE - 1] / 'stage.json')
        assert fingerprint(directories()) == previous['directories']
        assert fingerprint([asset(), tracking()]) == previous['board']
    token, result = object_check(COMMON)
    if STAGE == 1:
        rename(0, token, result)
        object_check(COMMON)
    print('OBJECT OK', flush=True)
    select('Plate')
    mode('EDIT')
    if STAGE == 0:
        for name, domain, coords in groups():
            pick(domain, coords)
            assert act('CREATE', name=name) == {'FINISHED'}
    edge = verify_board(COMMON, STAGE == 2)
    if STAGE == 1:
        rename(1, edge)
        pick('EDGE', target('EDGE'))
        size = len(mesh().verts), len(mesh().edges), len(mesh().faces)
        assert bpy.ops.mesh.subdivide(number_cuts=1) == {'FINISHED'}
        assert (len(mesh().verts), len(mesh().edges), len(mesh().faces)) == (size[0] + 1, size[1] + 1, size[2])
        verify_board(COMMON, True)
    mode('OBJECT')
    if STAGE == 0:
        assert asset() == read(ROOT / 'plate.json')
    actual = asset()
    assert len(actual['uv']) == 2 and len(actual['keys']) == 2 and len(actual['slots']) == 3
    assert len([n for n in tracking() if n.endswith('_p')]) == 1
    report['board'] = fingerprint([actual, tracking()])
    if STAGE == 2:
        assert report['board'] == previous['board']
    print('BOARD OK', report['recalls'], flush=True)
    select(RIG)
    mode('POSE')
    if STAGE == 0:
        names = [b.name for b in C.visible_pose_bones if not b.bone.hide_select][:3]
        assert len(names) == 3
        for pb in C.object.pose.bones:
            pb.select = pb.name in names
        pose_sets.edit(C, 'CREATE', name=COMMON)
        write(ROOT / 'members.json', names)
    names = read(ROOT / 'members.json')
    bone = pose_check(COMMON, names)
    if STAGE == 1:
        rename(2, bone)
        pose_check(COMMON, names)
    assert len({token, edge, bone}) == 3
    reject_other_scopes(token, edge)
    mode('OBJECT')
    reject_other_scopes(edge, bone)
    select('Plate')
    mode('EDIT')
    reject_other_scopes(token, bone)
    mode('OBJECT')
    assert report['foreignRejected'] == 6 and fingerprint([asset(), tracking()]) == report['board']
    report['directories'] = fingerprint(directories())
    report['original'] = original()
    assert report['original'] == read(ROOT / 'original.json')
    if STAGE:
        assert report['directories'] == read(ROOT / 'create/stage.json')['directories']
    print('POSE AND SOURCE OK', flush=True)


area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
    run()
if STAGE < 2:
    output = ROOT / 'assets' / FILES[STAGE + 1]
    assert not output.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(output), relative_remap=True) == {'FINISHED'}
    report['output'] = digest(output)
write(WORK / 'stage.json', report)
print('RELATIONS_WORKFLOW_PASS', STAGE, flush=True)
