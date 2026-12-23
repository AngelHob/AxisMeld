# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify single-face extrusion by position on an isolated, installed AxisMeld."""

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2), encoding='utf8')


def launch():
    script = Path(__file__).resolve()
    sys.path.insert(0, str(script.parent))
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--expect-legacy', action='store_true')
    args = parser.parse_args()
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    if root.is_relative_to(exe.parent) or root.exists() or args.output.is_symlink():
        parser.error('Use a new directory outside the installation')
    root.mkdir(parents=True)
    report = dict(legacy=args.expect_legacy, binary=digest(exe), script=digest(script), stages={}, passed=False)
    try:
        for stage in ('create', 'reopen'):
            work = root / stage
            work.mkdir()
            cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--threads', '4', '--python-exit-code', '1', '--python', str(script), '--', stage,
                   'legacy' if args.expect_legacy else 'candidate']
            log = work / 'events.log'
            with log.open('xb') as stream:
                rc = subprocess.run(cmd, cwd=work, env=isolated_environment(work),
                                    stdout=stream, stderr=subprocess.STDOUT, timeout=180)
            data = log.read_bytes()
            sys.stdout.buffer.write(data)
            assert not rc.returncode and data.rstrip().endswith(b'Blender quit') and b'EXTRUSION_PASS' in data
            assert not any(w in data.lower() for w in (b'traceback', b'not freed memory blocks', b'error: python'))
            report['stages'][stage] = json.loads((work / 'checks.json').read_text(encoding='utf8'))
        first, second = report['stages'].values()
        assert first['modules'] == second['modules'] and first['file'] == second['file']
        assert first['positions'] == second['positions']
        assert digest(script) == report['script'] and digest(exe) == report['binary']
        report['passed'] = True
    finally:
        write(root / 'result.json', report)
        print('EXTRUSION_RESULT', root / 'result.json', report['passed'])


if not __debug__:
    raise SystemExit('Run without Python optimization')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_sets, component_tracking, menubar_runtime


C = bpy.context
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
FILE = WORK.parent / 'extrusion.blend'
STAGE, EXPECT = sys.argv[-2:]
LEGACY = EXPECT == 'legacy'
DOMAINS = ('POINT', 'EDGE', 'FACE')
ANCHOR = (-.5, -.5, .5)
RIM = (ANCHOR, (.5, -.5, .5))
OTHER = ((-.5, .5, -.5), (.5, .5, -.5))
FRONT = [(x, -.5, h) for x in (-.5, .5) for h in (-.5, .5)]


def panel(z):
    return [(x, y, z) for x in (-.5, .5) for y in (-.5, .5)]


def shell(z):
    height = .8 if z > 0 else -.8
    sides = [[(x, y, h) for y in (-.5, .5) for h in (z, height)] for x in (-.5, .5)]
    sides += [[(x, y, h) for x in (-.5, .5) for h in (z, height)] for y in (-.5, .5)]
    return [panel(height), *sides]


def expected(z=None):
    return {
        'Anchor': {'POINT': [(ANCHOR,)]},
        'Rim': {'EDGE': [RIM]},
        'Roof': {'FACE': shell(.5) if z == .5 else [panel(.5)]},
        'Floor': {'FACE': shell(-.5) if z == -.5 else [panel(-.5)]},
        'Front': {'FACE': [FRONT]},
        'Mixed': {'POINT': [(ANCHOR,), (OTHER[0],), (OTHER[1],)], 'EDGE': [OTHER]},
    }


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def vertices(item, domain):
    verts = [item] if domain == 'POINT' else item.verts
    return tuple(sorted(tuple(round(x, 5) for x in v.co) for v in verts))


def by_domain():
    bm = mesh()
    return dict(zip(DOMAINS, (bm.verts, bm.edges, bm.faces)))


def flush():
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=True)


def pick(parts):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(d in parts for d in DOMAINS)
    bm = mesh()
    bm.select_history.clear()
    for domain, seq in by_domain().items():
        desired = {tuple(sorted(shape)) for shape in parts.get(domain, ())}
        for item in seq:
            if vertices(item, domain) in desired:
                item.select_set(True)
                bm.select_history.add(item)
                if domain == 'FACE':
                    bm.faces.active = item
    bm.select_flush_mode()
    flush()


def call(verb, token='', name='', status='FINISHED'):
    source = menubar_runtime.source_token(C)
    assert source
    result = bpy.ops.mesh.axismeld_component_set(action=verb, token=token, name=name, source=source)
    assert result == {status}, (verb, name, token, status, result)


def tokens():
    return {label: token for token, label, _ in component_sets.rows(C)}


def create_sets():
    for name, selection in expected().items():
        pick(selection)
        call('CREATE', name=name)
    assert set(tokens()) == set(expected())
    assert len(mesh().verts.layers.float_vector) == 1
    assert any(label == 'Mixed' and kind == 'MIXED' for _, label, kind in component_sets.rows(C))


def state():
    bm = mesh()
    return (tuple(C.tool_settings.mesh_select_mode), tuple(sorted(bm.select_mode)),
            tuple(tuple(i for i, elem in enumerate(seq) if elem.select) for seq in by_domain().values()),
            tuple((type(item).__name__, item.index) for item in bm.select_history),
            bm.faces.active.index if bm.faces.active is not None else None)


def rejected(key):
    # Keep a real non-empty face selection and history while checking cancellation.
    face = next(iter(mesh().faces))
    pick({'FACE': [vertices(face, 'FACE')]})
    before = state()
    assert before[2][2] and before[3] and before[4] is not None
    call('SELECT', key, status='CANCELLED')
    assert state() == before, (before, state())


def check(z=None):
    keys = tokens()
    result = {}
    for name, parts in expected(z).items():
        if z is not None and LEGACY:
            rejected(keys[name])
            result[name] = 'CANCELLED'
            continue
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        call('SELECT', keys[name])
        assert tuple(C.tool_settings.mesh_select_mode) == tuple(d in parts for d in DOMAINS)
        result[name] = {}
        for domain, shapes in parts.items():
            actual = sorted(vertices(e, domain) for e in by_domain()[domain] if e.select)
            assert actual == sorted(tuple(sorted(shape)) for shape in shapes), (name, domain, actual, shapes)
            result[name][domain] = actual
    print('EXTRUSION_POSITIONS', z, {k: v if isinstance(v, str) else list(map(len, v.values()))
                                     for k, v in result.items()}, flush=True)
    return result


def move(z):
    assert bpy.ops.transform.translate(value=(0, 0, z), use_proportional_edit=False) == {'FINISHED'}


def extrusion(z=.5, distance=.3):
    pick({'FACE': [panel(z)]})
    assert bpy.ops.mesh.extrude_region() == {'FINISHED'}
    if distance:
        move(distance if z > 0 else -distance)
    bm = mesh()
    assert [len(seq) for seq in by_domain().values()] == [12, 20, 10]
    assert all(e.is_manifold for e in bm.edges)
    layer, = bm.verts.layers.float_vector.values()
    assert sorted(Counter(tuple(v[layer]) for v in bm.verts).values()) == [1] * 4 + [2] * 4


def edit(obj):
    if C.mode != 'OBJECT':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    for selected in C.selected_objects:
        selected.select_set(False)
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}


def clone(source, name):
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = name
    C.collection.objects.link(obj)
    edit(obj)
    return obj


def negative(source, case):
    obj = clone(source, case)
    key = 'Roof'
    if case in ('duplicate', 'replace'):
        pick({'FACE': [panel(.5)]})
        assert bpy.ops.mesh.duplicate() == {'FINISHED'}
        move(.3)
        if case == 'replace':
            pick({'FACE': [panel(.5)]})
            assert bpy.ops.mesh.delete(type='ONLY_FACE') == {'FINISHED'}
    elif case == 'edge':
        key = 'Rim'
        pick({'EDGE': [RIM]})
        assert bpy.ops.mesh.extrude_edges_indiv() == {'FINISHED'}
        move(.3)
    elif case == 'point':
        key = 'Anchor'
        pick({'POINT': [(ANCHOR,)]})
        assert bpy.ops.mesh.extrude_verts_indiv() == {'FINISHED'}
        move(.3)
    elif case == 'mirror':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        mod = obj.modifiers.new('Mirror', 'MIRROR')
        mod.use_mirror_merge = False
        assert bpy.ops.object.modifier_apply(modifier=mod.name) == {'FINISHED'}
        edit(obj)
        assert len(mesh().verts) == 16
    elif case == 'two':
        pick({'FACE': [panel(.5), panel(-.5)]})
        assert bpy.ops.mesh.extrude_region() == {'FINISHED'}
        move(.3)
        assert len(mesh().verts) == 16
    elif case == 'adjacent':
        pick({'FACE': [panel(.5), FRONT]})
        assert bpy.ops.mesh.extrude_region() == {'FINISHED'}
        assert bpy.ops.transform.translate(value=(0, -.3, .3)) == {'FINISHED'}
        assert len(mesh().verts) == 14
    elif case == 'coincident':
        extrusion(distance=0)
    else:
        extrusion()
        bm = mesh()
        if case == 'broken-link':
            link = next(e for e in bm.edges if {p[2] for p in vertices(e, 'EDGE')} == {.5, .8})
            bmesh.ops.delete(bm, geom=[link], context='EDGES')
        elif case == 'open-wall':
            side = next(f for f in bm.faces if {p[2] for p in vertices(f, 'FACE')} == {.5, .8})
            bmesh.ops.delete(bm, geom=[side], context='FACES_ONLY')
        elif case == 'flat-wall':
            for v in bm.verts:
                if v.co.z > .7:
                    v.co.z = .5
                    v.co.x += .25
            assert sum(f.calc_area() == 0 for f in bm.faces) == 2
        elif case == 'flat-cap':
            for v in bm.verts:
                if v.co.z > .7:
                    v.co.xy = (0, 0)
            assert sum(f.calc_area() == 0 for f in bm.faces) == 1
        elif case == 'one-zero-bridge':
            next(v for v in bm.verts if v.co.z > .7).co.z = .5
            assert sum(e.calc_length() == 0 for e in bm.edges) == 1
            assert all(f.calc_area() > 0 for f in bm.faces)
        elif case == 'corrupt-point':
            layer, = bm.verts.layers.float_vector.values()
            next(v for v in bm.verts if v.co.z > .7)[layer] = (0, 0, 0)
        elif case == 'forged-rim':
            key = 'Rim'
            layer = bm.edges.layers.int[component_tracking.layer_names(tokens()[key], 'EDGE')[1]]
            upper, = [e for e in bm.edges if e[layer] and all(v.co.z > .7 for v in e.verts)]
            upper[layer] = 0
        elif case == 'no-proof':
            key = 'Anchor'
            prefix, payload = getattr(obj, component_sets.DIRECTORY).split(':', 1)
            rows = json.loads(payload)
            record, = [r[4] for r in rows if r[1] == key]
            assert record['version'] == 1 and record.pop('topology')
            assert record.pop('witness') == 6 and record.pop('islands') and record.pop('shape') == [12, 6, True]
            setattr(obj, component_sets.DIRECTORY, prefix + ':' + json.dumps(rows))
        elif case == 'missing-tag':
            layer = bm.faces.layers.int[component_tracking.layer_names(tokens()[key], 'FACE')[1]]
            next(f for f in bm.faces if all(v.co.z > .7 for v in f.verts))[layer] = 0
        else:
            raise AssertionError(case)
        flush()
    rejected(tokens()[key])
    print('EXTRUSION_REJECT', case, key, flush=True)
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    data = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(data)


def suite():
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
    assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
    runtime = Path(bpy.app.binary_path).resolve().parent
    modules = [module for name, module in sys.modules.items() if name.startswith('axismeld.component_')]
    paths = {m.__name__: Path(m.__file__).resolve(strict=True) for m in modules}
    assert paths and all(p.is_relative_to(runtime) for p in paths.values())
    report = dict(modules={name: digest(p) for name, p in paths.items()}, positions={})
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    if STAGE == 'reopen':
        assert bpy.ops.wm.open_mainfile(filepath=str(FILE), load_ui=False, use_scripts=False) == {'FINISHED'}
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
        if STAGE == 'create':
            assert bpy.ops.mesh.primitive_cube_add(size=1) == {'FINISHED'}
            source = C.active_object
            source.name = 'Original'
            edit(source)
            create_sets()
            check()
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        for name, z in (('Member', .5), ('Other', -.5)):
            if STAGE == 'create':
                clone(source, name)
                extrusion(z)
            else:
                edit(bpy.data.objects[name])
            report['positions'][name] = check(z)
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        if STAGE == 'create':
            report['rejected'] = ['duplicate', 'replace', 'edge', 'point', 'mirror', 'two', 'adjacent',
                                  'broken-link', 'open-wall', 'corrupt-point', 'missing-tag', 'forged-rim',
                                  'no-proof', 'coincident', 'flat-wall', 'flat-cap', 'one-zero-bridge']
            for case in report['rejected']:
                negative(source, case)
            assert bpy.ops.wm.save_as_mainfile(filepath=str(FILE)) == {'FINISHED'}
    report['file'] = digest(FILE)
    write(WORK / 'checks.json', report)
    print('EXTRUSION_PASS', STAGE, EXPECT, flush=True)


suite()
