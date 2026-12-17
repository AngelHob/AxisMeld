# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify quick-set exchange on real meshes without launching external software."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()
MODULES = ('set_members',)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--workspace', action='store_true')
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment

    root = args.output.resolve()
    binary = args.blender.resolve(strict=True)
    assert not root.is_relative_to(binary.parent) and not args.output.is_symlink()
    root.mkdir(parents=True)
    if args.workspace:
        (root / 'modules').mkdir()
        for name in MODULES:
            source = SCRIPT.parents[2] / 'scripts/modules/axismeld/exchange' / (name + '.py')
            shutil.copyfile(source, root / 'modules' / source.name)
    report = {}
    stages = ('create', 'reopen', 'negative', 'subdivide')
    for stage in stages:
        work = root / stage
        work.mkdir()
        cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
        log = work / 'events.log'
        with log.open('xb') as stream:
            rc = subprocess.run(cmd, env=isolated_environment(work), cwd=work, stdout=stream,
                                stderr=subprocess.STDOUT, timeout=120)
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1300:])
        assert not rc.returncode and data.rstrip().endswith(b'Blender quit') and b'MEMBERS_OK' in data
        assert b'Traceback' not in data and b'Not freed memory blocks' not in data
        result = json.loads((work / 'checks.json').read_text(encoding='utf8'))
        modules = result.pop('modules')
        assert report.setdefault('modules', modules) == modules
        report[stage] = result
    assert report['create'] == report['reopen']
    report['binary'] = hashlib.sha256(binary.read_bytes()).hexdigest()
    report['passed'] = True
    (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')


if not __debug__:
    raise SystemExit('Use Python assertions')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import axismeld.exchange
import bpy
import bmesh

C = bpy.context
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
BASE = WORK.parent / 'modules'
FILE = WORK.parent / 'members.blend'
if BASE.is_dir():
    axismeld.exchange.__path__.insert(0, str(BASE))
from axismeld.exchange import set_members as sets, blender_scene
from axismeld import quick_sets, component_sets

if BASE.is_dir():
    assert Path(sets.__file__).resolve() == BASE / 'set_members.py'


def member(uid, domain, *items):
    return dict(id=uid, domain=domain, items=list(items))


def group(name, *members):
    return dict(id=hashlib.md5(name.encode()).hexdigest(), name=name, members=list(members))


GROUPS = [
    group('整体', member('a', 'OBJECT'), member('c', 'OBJECT')),
    group('多个域', member('a', 'EDGE', [0, 1], [3, 4]), member('a', 'FACE', 1),
          member('a', 'POINT', 0, 4), member('b', 'FACE', 0)),
    group('边', member('b', 'EDGE', [1, 2])),
    group('点', member('a', 'POINT', 2)),
]
FACES = [[0, 1, 2, 3], [3, 2, 4]]


def data():
    mesh = dict(vertices=[[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 2, 0]],
                faces=FACES, normals=[[0, 0, 1]] * 7,
                uvs=[dict(name='uv', data=[[i / 10, i / 20] for i in range(7)])])
    nodes = [dict(id=k, name='Source_' + k, type='MESH' if k != 'c' else 'EMPTY',
                  matrix=[float(i % 5 == 0) for i in range(16)]) for k in 'abc']
    for n in nodes[:2]:
        n['mesh'] = deepcopy(mesh)
    return dict(nodes=nodes, fps=24, start=1, end=10, quickSetsVersion=1, quickSets=deepcopy(GROUPS))


def state(mapping):
    result = [C.mode, C.view_layer.objects.active, list(C.selected_objects), C.scene.frame_current]
    for obj in mapping.values():
        if obj.type != 'MESH':
            continue
        mesh = obj.data
        result.append((obj.hide_get(), mesh.attributes.active.name, mesh.has_custom_normals,
                       [tuple(n.vector) for n in mesh.corner_normals],
                       [tuple(uv.vector) for uv in mesh.uv_layers['uv'].uv],
                       [tuple(c.color) for c in mesh.color_attributes['Color'].data],
                       [(tuple(e.vertices), e.select) for e in mesh.edges],
                       [(tuple(p.vertices), p.material_index) for p in mesh.polygons]))
    return result


def build(payload):
    mapping = blender_scene.build(C, payload)
    for k in 'ab':
        mesh = mapping[k].data
        colors = mesh.color_attributes.new('Color', 'FLOAT_COLOR', 'POINT')
        colors.data[2].color = (1, 0.5, 0.25, 1)
        mesh.attributes.active = colors
    mapping['b'].hide_set(True)
    return mapping


def check(mapping, bindings):
    before = state(mapping)
    ids = {v: k for k, v in mapping.items()}
    payload = blender_scene.capture(C, list(ids), ids)
    values = sets.capture(C, payload, mapping)
    expected = {g['name']: dict(g, id='') for g in GROUPS}
    assert {g['name']: g for _, g in values} == expected, values
    assert {b['name']: b for b, _ in values} == {b['name']: dict(b, id='') for b in bindings}
    assert state(mapping) == before
    extra = dict(quickSetMeshes={k: dict(total=5, faces=[[1, 2, 3, 0], [4, 3, 2]]) for k in 'ab'})
    assert sets.capture(C, extra, mapping) == values
    return dict(bindings=bindings, values=values)


def refuse(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except ValueError as exc:
        return str(exc)
    raise AssertionError('Accepted invalid input')


def negative(payload, mapping):
    report = {}
    bad = [group('mix', member('a', 'OBJECT'), member('b', 'EDGE', [1, 2])),
           group('missing', member('a', 'POINT', 1), member('d', 'FACE', 0)),
           group('range', member('a', 'POINT', 5)), group('boolean', member('b', 'FACE', True)),
           group('edge', member('b', 'EDGE', [0, 2])), group('direction', member('a', 'EDGE', [1, 0])),
           group('repeat', member('a', 'FACE', 1, 1)), group('order', member('a', 'POINT', 2, 1)),
           group('domain', member('b', 'EDGE', [0, 1]), member('b', 'EDGE', [1, 2]))]
    before = state(mapping)
    original = sets._copy_layers

    def failed(*args):
        original(*args)
        raise ValueError('FAULT')

    with patch.object(sets, '_copy_layers', failed):
        assert refuse(sets.install, C, payload, mapping) == 'FAULT'
    meshes = {k: dict(total=5, faces=FACES) for k in 'ab'}
    meshes['c'] = None
    assert [sets.validate(g, meshes) for g in GROUPS] == ['OBJECT', 'COMPONENT', 'COMPONENT', 'COMPONENT']
    assert all(refuse(sets.validate, g, meshes) for g in bad)
    assert not quick_sets.rows(C.scene) and state(mapping) == before
    assert all(not getattr(obj, quick_sets.TAGS) and not component_sets._read(obj) for obj in mapping.values())
    assert not any(attr.name.startswith('.axm_') for k in 'ab' for attr in mapping[k].data.attributes)
    payload['quickSets'].extend(bad)
    bindings, warnings = sets.install(C, payload, mapping)
    assert len(bindings) == 4 and len(warnings) == len(bad), warnings
    report['skipped'] = warnings
    check(mapping, bindings)
    subset = dict(a=mapping['a'], c=mapping['c'])
    report['partial'] = refuse(sets.capture, C, payload, subset)
    warnings = []
    partial = sets.capture(C, payload, subset, warnings=warnings)
    assert len(warnings) == 1 and {g['name'] for _, g in partial} == {'点', '整体'}
    assert sets.capture(C, payload, subset, tokens={(b['kind'], b['token']) for b, _ in partial}) == partial
    for key, faces in (('winding', [[3, 2, 1, 0], [3, 2, 4]]), ('order', FACES[::-1]),
                       ('duplicate', FACES[:1] * 2), ('loop', [[0, 1, 1, 3], [3, 2, 4]])):
        stale = deepcopy(payload)
        stale['nodes'][0]['mesh']['faces'] = faces
        report[key] = refuse(sets.capture, C, stale, mapping)
    obj = mapping['b']
    clone = bpy.data.objects.new('Linked', obj.data)
    C.scene.collection.objects.link(clone)
    report['instance'] = refuse(sets.capture, C, payload, mapping)
    assert report['instance'] == 'INSTANCE'
    bpy.data.objects.remove(clone, do_unlink=True)
    clone = obj.copy()
    C.scene.collection.objects.link(clone)
    clone.data = obj.data.copy()
    key = {('COMPONENT', bindings[2]['token'])}
    report['copy'] = refuse(sets.capture, C, payload, mapping, tokens=key)
    bpy.data.objects.remove(clone, do_unlink=True)
    mod = obj.modifiers.new('mirror', 'MIRROR')
    report['modifier'] = refuse(sets.capture, C, payload, mapping)
    obj.modifiers.remove(mod)
    original = [tuple(e.vertices) for e in obj.data.edges]
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        bm.edges.sort(key=lambda edge: -edge.index)
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    assert [tuple(e.vertices) for e in obj.data.edges] == original[::-1]
    report['edge_reversal'] = len(original)
    obj.data.vertices[0].co.z += 0.2
    check(mapping, bindings)
    attr = next(a for a in obj.data.attributes if a.name.endswith('_p'))
    obj.data.attributes.remove(attr)
    report['lost'] = refuse(sets.capture, C, payload, mapping)
    report['version'] = refuse(sets.install, C, dict(payload, quickSetsVersion=True), mapping)
    assert report['version'] == 'VERSION'
    assert report['lost'] == report['winding'] == report['order'] == 'TOPOLOGY'
    assert report['copy'] == 'PARTIAL_OR_COPY' and report['modifier'] == 'UNSUPPORTED_MESH'
    return report


def subdivide():
    payload = data()
    for node in payload['nodes'][:2]:
        node['mesh'].pop('uvs')
        node['mesh'].pop('normals')
    mapping = blender_scene.build(C, payload)

    def active():
        return [getattr(mapping[k].data.attributes.active, 'name', None) for k in 'ab']

    before = active()
    bindings, warnings = sets.install(C, payload, mapping)
    assert not warnings and before == active()
    obj = mapping['b']
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=1, use_grid_fill=True)
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    key = {('COMPONENT', bindings[2]['token'])}
    assert refuse(sets.capture, C, payload, mapping, tokens=key) == 'TOPOLOGY'
    ids = {obj: k for k, obj in mapping.items()}
    current = blender_scene.capture(C, list(ids), ids)
    (_, group), = sets.capture(C, current, mapping, tokens=key)
    midpoint, = [v.index for v in obj.data.vertices if tuple(v.co) == (1, 0.5, 0)]
    assert group['members'] == [member('b', 'EDGE', [1, midpoint], [2, midpoint])]
    return dict(stale='TOPOLOGY', current=group['members'])


def main(stage):
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
    C.preferences.use_preferences_save = False
    C.preferences.edit.use_global_undo = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    if stage == 'subdivide':
        return subdivide()
    if stage == 'reopen':
        assert bpy.ops.wm.open_mainfile(filepath=str(FILE), load_ui=False, use_scripts=False) == {'FINISHED'}
        mapping = {k: bpy.data.objects['Source_' + k] for k in 'abc'}
        bindings = json.loads((WORK.parent / 'create/checks.json').read_text())['bindings']
    else:
        payload = data()
        mapping = build(payload)
        if stage == 'negative':
            return negative(payload, mapping)
        before = state(mapping)
        bindings, warnings = sets.install(C, payload, mapping)
        assert not warnings and len(bindings) == 4, warnings
        assert state(mapping) == before
        assert bpy.ops.wm.save_as_mainfile(filepath=str(FILE)) == {'FINISHED'}
    return check(mapping, bindings)


result = main(sys.argv[-1])
result['modules'] = {name: hashlib.sha256(Path(mod.__file__).read_bytes()).hexdigest()
                     for name, mod in [('set_members', sets), ('component_sets', component_sets)]}
(WORK / 'checks.json').write_text(json.dumps(result, indent=2), encoding='utf8')
print('MEMBERS_OK')
