# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Local-only CREATE tests. No Autodesk program or external file is used.

AxisMeld --background --factory-startup --offline-mode --disable-autoexec
         --python-exit-code 1 --python axismeld_instance_local.py
"""
from copy import deepcopy
import json
from math import dist
from pathlib import Path
import sys
from unittest.mock import patch

import bpy
from axismeld import component_sets, quick_sets
from axismeld.exchange import blender_scene, direct, native_scene


if not __debug__ or not bpy.app.background or bpy.app.online_access or bpy.data.filepath:
    raise RuntimeError('A fresh offline background process with assertions is required')

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import axismeld_instance_roundtrip as fixture
finally:
    sys.path.pop(0)
assert fixture.SCRIPT == Path(__file__).resolve().with_name('axismeld_instance_roundtrip.py')
C = bpy.context
A, B, COPY = fixture.A, fixture.B, fixture.COPY
RED = (.8, .1, .2, 1.0)


def reset():
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))


def select(names):
    for obj in C.scene.objects:
        obj.select_set(obj.name in names)
    C.view_layer.objects.active = C.scene.objects[names[0]]
    assert set(o.name for o in C.selected_objects) == set(names)


def snapshot():
    def values(attr):
        if attr.data_type == 'FLOAT_VECTOR':
            return [tuple(v.vector) for v in attr.data]
        if attr.data_type in ('INT', 'BOOLEAN'):
            return [v.value for v in attr.data]
        return None

    return dict(
        objects=[(o.name, o.session_uid, getattr(o.data, 'session_uid', None), o.select_get(),
                  getattr(o, component_sets.DIRECTORY), getattr(o, quick_sets.TAGS),
                  [(s.link, s.material.name) for s in o.material_slots], [m.name for m in o.modifiers])
                 for o in bpy.data.objects],
        meshes=[(m.session_uid, m.users, m.attributes.active_index,
                 [(a.name, a.domain, a.data_type, values(a)) for a in m.attributes],
                 [tuple(p.vertices) for p in m.polygons], [tuple(n.vector) for n in m.corner_normals],
                 [[tuple(v.vector) for v in layer.uv] for layer in m.uv_layers],
                 list(m.shape_keys.key_blocks.keys()) if m.shape_keys else []) for m in bpy.data.meshes],
        materials=[(m.name, m.session_uid, tuple(m.diffuse_color)) for m in bpy.data.materials],
        active=C.view_layer.objects.active, sets=getattr(C.scene, quick_sets.SETS))


def capture(case, selection=(), *, linked=False, expanded=False):
    if selection:
        select(selection)
    C.view_layer.update()
    before = snapshot()
    expected = set(selection) if selection else set(C.scene.objects.keys())
    target = Path(bpy.app.tempdir) / (case + '.ma')
    with patch.object(direct, 'write', return_value={}) as write:
        result = native_scene.save(C, target, selected=bool(selection), patch=False)
        write.assert_called_once()
        path, data = write.call_args.args
        assert path == target and not write.call_args.kwargs
    assert snapshot() == before and not target.exists(), case
    data = json.loads(json.dumps(data, allow_nan=False))
    direct.validate(data)
    nodes = {n['name']: n for n in data['nodes']}
    assert len(nodes) == len(data['nodes']) and set(nodes) == expected
    if linked:
        pair, = data['meshInstances']
        assert sorted(pair) == sorted([nodes[A]['id'], nodes[B]['id']])
        assert nodes[A]['mesh'] == nodes[B]['mesh']
    else:
        assert 'meshInstances' not in data
    warnings = data['warnings']
    assert sum('Instances expanded into separate objects' in w for w in warnings) == int(expanded), warnings
    assert result['quick_sets'] == len(data.get('quickSets', []))
    print(case, 'linked' if linked else 'expanded' if expanded else 'single', warnings, flush=True)
    return data, nodes


def panels(case, selection=(), *, linked=False, expanded=False, override=False):
    data, nodes = capture(case, selection, linked=linked, expanded=expanded)
    palette = {'PanelBlue': fixture.COLOR}
    if override:
        palette['PanelRed'] = RED
    assert set(data['materials']) == set(palette)
    for name, color in palette.items():
        assert dist(data['materials'][name]['color'], color) < 1e-6
    for name, (parent, offset, local) in fixture.PLACEMENT.items():
        if name not in nodes:
            continue
        row = nodes[name]
        assert row['type'] == 'MESH' and not row['samples']
        if parent in nodes:
            assert nodes[parent]['type'] == 'EMPTY' and row['parent'] == nodes[parent]['id']
            assert dist(nodes[parent]['matrix'][12:15], offset) < 1e-6
            expected = local
        else:
            assert row['parent'] is None
            expected = [a + b for a, b in zip(offset, local)]
        assert dist(row['matrix'][12:15], expected) < 1e-6
        mesh = row['mesh']
        assert mesh['materials'] == ['PanelRed' if override and name == B else 'PanelBlue']
        assert mesh['material_indices'] == [0, 0]
        assert list(map(tuple, mesh['vertices'])) == fixture.VERTS
        assert list(map(tuple, mesh['faces'])) == fixture.FACES
        uv, = mesh['uvs']
        assert uv['name'] == 'UVMap1' and list(map(tuple, uv['data'])) == fixture.UVS
        assert len(mesh['normals']) == len(fixture.NORMALS)
        assert all(dist(x, y) < .001 for x, y in zip(mesh['normals'], fixture.NORMALS))
    if COPY in nodes:
        group, = data['quickSets']
        assert group['name'] == fixture.GROUP
        assert group['members'] == [dict(id=i, domain='OBJECT', items=[])
                                    for i in sorted([nodes[A]['id'], nodes[COPY]['id']])]
    else:
        assert not data.get('quickSets')
    return data, nodes


def reject(data, nodes):
    # Neither direct validation nor direct use of the builder may link or allocate
    # a mesh before rejecting a contradictory instance declaration.
    bad = deepcopy(data)
    bad['meshInstances'] = [[nodes[A]['id'], nodes[B]['id']]]
    before = snapshot()
    for operation in (direct.validate, lambda d: blender_scene.build(C, d)):
        try:
            operation(deepcopy(bad))
        except ValueError as exc:
            assert 'Invalid mesh instance group' in str(exc), exc
        else:
            raise AssertionError('Contradictory link accepted')
        assert snapshot() == before


def ordinary():
    reset()
    fixture.build(bpy, C, quick_sets)
    a, b, copy = [C.scene.objects[k] for k in (A, B, COPY)]
    assert a.data == b.data != copy.data
    panels('one', (A,))
    panels('pair', (A, B), linked=True)
    panels('all', linked=True)
    red = bpy.data.materials.new('PanelRed')
    red.diffuse_color = RED
    shader = next(n for n in red.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    shader.inputs['Base Color'].default_value = RED
    b.material_slots[0].link = 'OBJECT'
    b.material_slots[0].material = red
    reject(*panels('override', expanded=True, override=True))
    b.material_slots[0].link = 'DATA'
    assert b.material_slots[0].material == a.data.materials[0]
    mod = b.modifiers.new(name='Inactive', type='TRIANGULATE')
    mod.show_viewport = False
    data, nodes = panels('modifier', expanded=True)
    assert nodes[A]['mesh'] == nodes[B]['mesh']
    assert any('Evaluated mesh snapshot' in w and B in w for w in data['warnings'])
    b.modifiers.remove(mod)
    a.shape_key_add(name='Basis', from_mix=False)
    a.shape_key_add(name='Dormant', from_mix=False)
    data, nodes = panels('shape', expanded=True)
    assert nodes[A]['mesh'] == nodes[B]['mesh']
    assert a.data == b.data != copy.data and a.data.shape_keys and not copy.data.shape_keys


def component():
    reset()
    mesh = bpy.data.meshes.new('SingleFace')
    mesh.from_pydata(fixture.VERTS, [], [(0, 1, 2, 3)])
    mesh.update()
    a = bpy.data.objects.new(A, mesh)
    C.scene.collection.objects.link(a)
    C.view_layer.update()
    select((A,))
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (False, False, True)
    assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    token = component_sets.edit(C, 'CREATE', name='OnlyPanelA')
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    # A fresh object receives the very same mesh with tracking layers, but
    # none of A's directory. Avoid Object.copy(), which copies both.
    b = bpy.data.objects.new(B, mesh)
    C.scene.collection.objects.link(b)
    C.view_layer.update()
    assert component_sets._read(a)[0][0] == token and not component_sets._read(b)
    data, nodes = capture('component', expanded=True)
    assert nodes[A]['mesh'] == nodes[B]['mesh']
    group, = data['quickSets']
    assert group == dict(name='OnlyPanelA', id='', members=[dict(id=nodes[A]['id'], domain='FACE', items=[0])])
    reject(data, nodes)
    assert a.data == b.data and not component_sets._read(b)
    assert component_sets._read(a)[0][0] == token


with patch.object(direct, '_job', side_effect=AssertionError('Unexpected host job')) as job:
    ordinary()
    component()
    job.assert_not_called()
print('INSTANCE_LOCAL_OK', flush=True)
