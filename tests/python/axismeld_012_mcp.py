# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#87 parameter and typed input delta, inside a disposable factory instance."""
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path

import bpy

from axismeld import mcp_dispatch as host
from axismeld.mcp_bridge import ContextUnavailable

assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.data.filepath
C = bpy.context
REPORT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']) / 'mcp-012.json'
with Path(bpy.app.binary_path).open('rb') as exe:
    binary_hash = hashlib.file_digest(exe, 'sha256').hexdigest()
result = {'version': bpy.app.version_string,
          'exe_sha256': binary_hash,
          'groups': {'axismeld': Counter(), 'native_or_other': Counter()},
          'missing': [], 'extra': [], 'differences': [], 'typed': []}


def call(action, access='READ', **params):
    answer = host.dispatch(C, action, params, access)
    return json.loads(json.dumps(answer, allow_nan=False))


def reject(error, action, access, **params):
    try:
        call(action, access, **params)
    except error:
        result['typed'].append([action, access, params['path'], error.__name__])
        return
    raise AssertionError((error, action, params))


def public(name):
    return not name.startswith('_') and name.isidentifier()


def counts(path):
    return result['groups']['axismeld' if 'axismeld' in path.lower() else 'native_or_other']


def check(path, actual, expected):
    for key, value in expected.items():
        if key not in actual or actual[key] != value:
            result['differences'].append((path, key, actual.get(key), value))


def literal(value):
    if type(value) is float and not math.isfinite(value):
        return str(value)
    return {'hex': value.hex()} if isinstance(value, bytes) else value


def prop(path, p, row):
    expected = {field: getattr(p, field) for field in (
        'identifier', 'type', 'unit', 'is_readonly', 'is_required', 'is_output',
        'is_argument_optional', 'is_hidden', 'is_never_none')}
    expected['srna'] = p.srna.identifier if p.srna else None
    if 'subtype_reason' in row:
        counts(path)['unmapped_subtype'] += 1
    else:
        expected['subtype'] = p.subtype
    if p.type in {'FLOAT', 'INT', 'BOOLEAN'}:
        expected.update(is_array=p.is_array, array_length=p.array_length,
                        array_dimensions=[i for i in p.array_dimensions if i],
                        default=list(map(literal, p.default_array)) if p.is_array else literal(p.default))
        if p.type != 'BOOLEAN':
            for key in ('hard_min', 'hard_max', 'soft_min', 'soft_max'):
                expected[key] = literal(getattr(p, key))
    elif p.type == 'STRING':
        expected.update(default=literal(p.default), length_max=p.length_max)
    elif p.type == 'ENUM':
        entries = [dict(identifier=i.identifier, name=i.name, value=i.value, description=i.description)
                   for i in p.enum_items_static if i.identifier]
        expected.update(enum_items_static=entries, is_enum_flag=p.is_enum_flag)
        if not entries:
            counts(path)['dynamic_without_static'] += 1
            expected['default'] = None
        elif path.endswith('object.datalayout_transfer.data_type') or path.endswith('OBJECT_OT_datalayout_transfer.data_type'):
            expected.update(default=None, default_raw=0)
        else:
            expected['default'] = sorted(p.default_flag) if p.is_enum_flag else p.default
    elif p.type in {'POINTER', 'COLLECTION'}:
        expected['fixed_type'] = p.fixed_type.identifier if p.fixed_type else None
    check(path, row, expected)


def describe(path, rna):
    data = call('describe', path=path)
    check(path, data, dict(identifier=rna.identifier))
    for key in ('properties', 'functions'):
        members = [item for item in getattr(rna, key) if public(item.identifier)]
        actual = data[key]
        if [i.identifier for i in members] != [i['identifier'] for i in actual]:
            result['differences'].append([path, key])
            continue
        for item, row in zip(members, actual, strict=True):
            name = path + '.' + item.identifier
            counts(name)[key] += 1
            if key == 'properties':
                prop(name, item, row)
            else:
                check(name, row, dict(use_self=item.use_self, use_self_type=item.use_self_type))
                for p, parameter in zip(item.parameters, row['parameters'], strict=True):
                    counts(name)['parameters'] += 1
                    prop(name + '.' + p.identifier, p, parameter)


def compare(category, reference):
    actual = []
    while True:
        page = call('catalog', category=category, offset=len(actual), limit=1000)
        actual.extend(page['items'])
        if page['next_offset'] is None:
            break
        assert page['next_offset'] == len(actual)
    assert len(set(actual)) == len(actual) == page['total']
    result['missing'].extend(sorted(reference.keys() - set(actual)))
    result['extra'].extend(sorted(set(actual) - reference.keys()))
    for path in sorted(reference.keys() & set(actual)):
        counts(path)[category] += 1
        describe(path, reference[path])


def inputs():
    ctx = 'bpy.context.'
    path = ctx + 'tool_settings.snap_elements'
    original = C.tool_settings.snap_elements
    for grant in ('READ', 'EDIT'):
        reject(PermissionError, 'set', grant, path=path, value=['VERTEX'])
    assert C.tool_settings.snap_elements == original
    assert call('set', 'FULL', path=path, value=['VERTEX'])['value'] == ['VERTEX']
    assert C.tool_settings.snap_elements == {'VERTEX'}
    C.tool_settings.snap_elements = original
    bpy.ops.object.camera_add()
    camera = C.active_object
    camera_ref = {'$rna': ctx + 'active_object'}
    for grant in ('READ', 'EDIT'):
        reject(PermissionError, 'set', grant, path=ctx + 'scene.camera', value=camera_ref)
    assert call('set', 'FULL', path=ctx + 'scene.camera', value=camera_ref)['value']['name'] == camera.name
    assert C.scene.camera == camera
    reject(ValueError, 'set', 'FULL', path=ctx + 'scene.camera', value={'$rna': ctx + 'active_object.copy()'})
    reject(ValueError, 'set', 'FULL', path=ctx + 'scene.camera', value={'$rna': ctx + 'active_object.name'})
    assert C.scene.camera == camera
    assert call('set', 'FULL', path=ctx + 'scene.camera', value=None)['value'] is None
    bpy.ops.mesh.primitive_cube_add()
    obj = C.active_object
    pointer = {'$rna': ctx + 'active_object.data'}
    for grant in ('READ', 'EDIT'):
        reject(PermissionError, 'method', grant, path='bpy.data.objects.new', args=['Other', pointer])
    for params in (dict(args=['Other', pointer]), dict(kwargs=dict(name='Other', object_data=pointer))):
        answer = call('method', 'FULL', path='bpy.data.objects.new', **params)
        other = bpy.data.objects[answer['value']['name']]
        assert other.data == obj.data
        bpy.data.objects.remove(other)
    assert call('method', 'FULL', path=ctx + 'active_object.update_tag', kwargs=dict(refresh=['DATA'])) == {'value': None}
    reject(ContextUnavailable, 'operator', 'FULL', path='bpy.ops.mesh.subdivide')
    reject(LookupError, 'describe', 'READ', path='bpy.ops.mesh.axismeld_missing_delta')
    result['typed'].append('flags, pointer, null, method positional/keyword, permissions, lookup and context')


def projection():
    from axismeld import menubar_runtime
    from axismeld.uv_editor import viewport

    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.window.workspace['axismeld_maya_layout'] = 1
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(area=area, region=region):
        path = 'bpy.ops.uv.axismeld_uv_viewport'
        args = dict(action='planar_y', source=menubar_runtime.source_token(C), stamp=viewport._stamp(C))
        mesh = C.active_object.data
        layer = mesh.uv_layers.active
        for grant in ('READ', 'EDIT'):
            reject(PermissionError, 'operator', grant, path=path, kwargs=args)
        direct = bpy.ops.uv.axismeld_uv_viewport('EXEC_DEFAULT', **args)
        expected = [tuple(p.vector) for p in layer.uv]
        for p in layer.uv:
            p.vector = (2, 3)
        via_host = call('operator', 'FULL', path=path, kwargs=args)
        assert via_host['state'] == sorted(direct) == ['FINISHED']
        assert [tuple(p.vector) for p in layer.uv] == expected
        result['typed'].append([path, via_host['state'], len(expected)])


try:
    compare('operators', {'bpy.ops.' + module + '.' + op: getattr(getattr(bpy.ops, module), op).get_rna_type()
                          for module in dir(bpy.ops) if public(module)
                          for op in dir(getattr(bpy.ops, module)) if public(op)})
    compare('types', {'bpy.types.' + name: rna for name in dir(bpy.types) if public(name)
                      and (rna := getattr(getattr(bpy.types, name), 'bl_rna', None)) and rna.identifier == name})
    describe('bpy.context', C.bl_rna)
    describe('bpy.data', bpy.data.bl_rna)
    inputs()
    projection()
    assert not result['missing'] and not result['extra'] and not result['differences']
    print('AXISMELD_MCP_012_PASS', result['groups'])
finally:
    REPORT.write_text(json.dumps(result, indent=2), encoding='utf8')
