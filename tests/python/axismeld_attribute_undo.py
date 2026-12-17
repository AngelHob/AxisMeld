# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check active attributes across component directory changes and regular edit-mesh undo."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(binary.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    command = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    with log.open('xb') as stream:
        proc = subprocess.run(command, cwd=root, env=isolated_environment(root), timeout=120,
                              stdout=stream, stderr=subprocess.STDOUT)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    cases = data.count(b'ATTRIBUTE_CASE ')
    passed = (proc.returncode == 0 and cases == len(CASES) and b'ATTRIBUTE_PASS' in data and
              b'Traceback' not in data and b'Not freed memory blocks' not in data)
    result = dict(returncode=proc.returncode, cases=cases, passed=passed)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not passed:
        raise SystemExit(1)


UV = 'PaintUV'
COLOR = 'PaintColor'
CASES = ('POINTFLOAT_VECTOR', 'EDGEINT', 'FACEINT', 'CORNERFLOAT_VECTOR', UV, COLOR, None, 'switch')
if not __debug__:
    raise SystemExit('Run with assertions enabled')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_sets as sets

C = bpy.context
assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']).resolve())
C.preferences.use_preferences_save = False
C.preferences.edit.use_global_undo = True
assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))


def activate(data, name):
    if name is None:
        data.attributes.active_index = -1
    else:
        data.attributes.active = data.attributes[name]


def model(name):
    assert bpy.ops.mesh.primitive_cube_add(size=2) == {'FINISHED'}
    data = C.active_object.data
    for domain in ('POINT', 'EDGE', 'FACE', 'CORNER'):
        for kind in ('FLOAT_VECTOR', 'INT'):
            attr = data.attributes.new(name=domain + kind, type=kind, domain=domain)
            for i, item in enumerate(attr.data):
                if kind == 'INT':
                    item.value = i + 7
                else:
                    item.vector = (i + 3, 1, 2)
    data.uv_layers.new(name=UV)
    data.uv_layers.active = data.uv_layers[UV]
    data.color_attributes.new(name='Underpaint', type='BYTE_COLOR', domain='CORNER')
    color = data.color_attributes.new(name=COLOR, type='FLOAT_COLOR', domain='CORNER')
    for i, item in enumerate(color.data):
        item.color = (i / 32, 0.5, 0.25, 1)
    data.color_attributes.active_color = color
    activate(data, name)
    return fields(data)


def fields(data):
    values = {}
    for attr in data.attributes:
        if attr.name.startswith(('POINT', 'EDGE', 'FACE', 'CORNER')):
            values[attr.name] = [v.value if attr.data_type == 'INT' else tuple(v.vector) for v in attr.data]
    for uv in data.uv_layers:
        values[uv.name] = [tuple(v.vector) for v in uv.uv]
    for color in data.color_attributes:
        values[color.name] = [tuple(v.color) for v in color.data]
    return values


def active(data, name, label):
    attr = data.attributes.active
    actual = attr.name if attr else None
    index = data.attributes.active_index
    print('ATTRIBUTE_STATE', label, name, actual, index, flush=True)
    assert actual == name and (index == -1) == (name is None), (label, name, actual, index)
    assert data.uv_layers.active.name == UV
    assert data.color_attributes.active_color.name == COLOR
    return index


def snapshot(name, label):
    assert C.mode == 'EDIT_MESH'
    data = C.edit_object.data
    index = active(data, name, label)
    bm = bmesh.from_edit_mesh(data)
    markers = sorted(key for store in (bm.verts.layers.float_vector, bm.edges.layers.int, bm.faces.layers.int)
                     for key in store.keys() if key.startswith('.axm_'))
    rows = list(sets.rows(C))
    raw = C.edit_object.axismeld_component_sets
    assert bool(rows) == bool(raw) == bool(markers)
    return index, raw, rows, markers, [tuple(v.co) for v in bm.verts]


def push(label):
    assert bpy.ops.ed.undo_push(message=label) == {'FINISHED'}


def history(name, label, operation, switch=None):
    before = snapshot(name, label + '-before')
    push('Before ' + label)
    operation()
    after = snapshot(name, label + '-after')
    push('After ' + label)
    if switch:
        activate(C.edit_object.data, switch)
        name = switch
        after = snapshot(name, label + '-switch')
    assert before != after
    assert bpy.ops.ed.undo() == {'FINISHED'}
    restored = snapshot(name, label + '-undo')
    if switch:
        assert restored[1:] == before[1:]
    else:
        assert restored == before, (restored, before)
    assert bpy.ops.ed.redo() == {'FINISHED'}
    assert snapshot(name, label + '-redo') == after
    return name


def move():
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    bmesh.ops.translate(bm, verts=list(bm.verts), vec=(1, 0, 0))
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False)


def run(case):
    name = 'EDGEINT' if case == 'switch' else case
    baseline = model(name)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (False, False, True)
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    top, = [f for f in bm.faces if all(v.co.z == 1 for v in f.verts)]
    top.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False)
    assert not C.edit_object.axismeld_component_sets
    if case == 'EDGEINT':
        history(name, 'ordinary-empty', move)
    name = history(name, 'create', lambda: sets.edit(C, 'CREATE', name='Cap'),
                   'CORNERFLOAT_VECTOR' if case == 'switch' else None)
    (token, label, domain), = sets.rows(C)
    assert (label, domain) == ('Cap', 'FACE')
    if case == 'EDGEINT':
        history(name, 'ordinary-populated', move)
    history(name, 'delete', lambda: sets.edit(C, 'DELETE', token=token))
    assert not C.edit_object.axismeld_component_sets
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    active(C.active_object.data, name, 'object')
    assert fields(C.active_object.data) == baseline
    print('ATTRIBUTE_CASE', case, flush=True)


area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
    for case in CASES:
        run(case)
print('ATTRIBUTE_PASS', flush=True)
