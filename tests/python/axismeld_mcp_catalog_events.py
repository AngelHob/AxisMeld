# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Live registry and edit-mode checks in the disposable offline GUI runner."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy
import bmesh
from axismeld.mcp_catalog import dispatch

ctx = bpy.context
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_') and not bpy.data.filepath
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
artifacts = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
assert artifacts.is_relative_to(root) and Path(bpy.app.tempdir).resolve().is_relative_to(root)
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
report = {}


def call(action, **params):
    result = dispatch(ctx, action, params)
    json.dumps(result, allow_nan=False)
    return result


def rejected(error, action, **params):
    try:
        call(action, **params)
    except error:
        return
    raise AssertionError((error, action, params))


def public(s):
    return not s.startswith('_') and s.isidentifier()


def group(name):
    return 'axismeld' if 'axismeld' in name.lower() else 'native_or_other'


def compare(category, reference):
    result = []
    offset = 0
    while True:
        page = call('catalog', category=category, limit=1000, offset=offset)
        assert page['offset'] == offset
        result.extend(page['items'])
        offset = page['next_offset']
        if offset is None:
            break
        assert offset == len(result)
    assert result == sorted(set(result)) and page['total'] == len(result)
    actual = set(result)
    for label in ('axismeld', 'native_or_other'):
        expected = {x for x in reference if group(x) == label}
        got = {x for x in actual if group(x) == label}
        report[category + '_' + label] = dict(count=len(got), reference=len(expected),
                                             missing=sorted(expected - got), extra=sorted(got - expected))
    print('MCP_CATALOG', category, len(reference), len(actual), flush=True)
    assert actual == reference and actual, (category, sorted(actual ^ reference)[:20])


def check_members(category, paths):
    # Count fully qualified public members, including inherited members.
    # Compare the actual JSON payload as well as the root names. No operator poll.
    tally = {key: dict(properties=0, functions=0, parameters=0)
             for key in ('axismeld', 'native_or_other')}
    report[category + '_members'] = tally
    for path in sorted(paths):
        report['checking'] = path
        if category == 'operators':
            _, _, module, name = path.split('.')
            reference = getattr(getattr(bpy.ops, module), name).get_rna_type()
        else:
            reference = getattr(bpy.types, path.split('.')[-1]).bl_rna
        data = call('describe', path=path)
        assert data['identifier'] == reference.identifier, path
        for key, members in [('properties', reference.properties), ('functions', reference.functions)]:
            expected = [item for item in members if public(item.identifier)]
            assert [item.identifier for item in expected] == [row['identifier'] for row in data[key]], path
            for item, row in zip(expected, data[key], strict=True):
                counts = tally[group(path + '.' + item.identifier)]
                counts[key] += 1
                if key == 'functions':
                    expected_params = [(p.identifier, p.type, p.is_output) for p in item.parameters]
                    assert expected_params == [(p['identifier'], p['type'], p['is_output'])
                                               for p in row['parameters']], (path, item.identifier)
                    counts['parameters'] += len(expected_params)
                else:
                    assert (item.type, item.is_readonly) == (row['type'], row['is_readonly']), path
                    if row.get('subtype_reason'):
                        report.setdefault('unmapped_subtypes', []).append(
                            [path, item.identifier, row['unit'], row.get('subtype_raw')])
                    if 'default_raw' in row:
                        report.setdefault('unmapped_defaults', []).append([path, item.identifier, row['default_raw']])
    del report['checking']
    print('MCP_MEMBERS', category, tally, flush=True)


def inventory():
    # Independent public Python reference, once per module, including non-UI operators.
    ops = {'bpy.ops.' + module + '.' + op for module in dir(bpy.ops) if public(module)
           for op in dir(getattr(bpy.ops, module)) if public(op)}
    compare('operators', ops)
    assert any(group(op) == 'axismeld' for op in ops)
    types = set()
    for name in dir(bpy.types):
        if public(name):
            cls = getattr(bpy.types, name)
            rna = getattr(cls, 'bl_rna', None)
            if rna is not None and rna.identifier == name:
                types.add('bpy.types.' + name)
    compare('types', types)
    assert 'bpy.types.Object' in types
    check_members('operators', ops)
    check_members('types', types)
    # Check every property and method of representative roots, including
    # namespaced additions to types whose own names are native.
    for path, rna in (('bpy.context', ctx.bl_rna), ('bpy.data', bpy.data.bl_rna),
                      ('bpy.types.Mesh', bpy.types.Mesh.bl_rna), ('bpy.types.Object', bpy.types.Object.bl_rna),
                      ('bpy.types.SpaceView3D', bpy.types.SpaceView3D.bl_rna)):
        data = call('describe', path=path)
        assert data['identifier'] == rna.identifier
        report[path] = {}
        for key, members in [('properties', rna.properties), ('functions', rna.functions)]:
            ids = [v.identifier for v in members if public(v.identifier)]
            assert [v['identifier'] for v in data[key]] == ids, (path, key)
            report[path][key] = dict(count=len(ids), axismeld=[x for x in ids if group(x) == 'axismeld'])
    op = call('describe', path='bpy.ops.mesh.select_all')
    action, = [p for p in op['properties'] if p['identifier'] == 'action']
    expected = bpy.ops.mesh.select_all.get_rna_type().properties['action']
    assert action['default'] == expected.default
    assert [i['identifier'] for i in action['enum_items_static']] == [
        i.identifier for i in expected.enum_items_static if i.identifier]
    sample = call('describe', path='bpy.types.Mesh', member='axismeld_attribute_samples')
    method, = sample['functions']
    params = {p['identifier']: p for p in method['parameters']}
    assert params['count']['hard_min'] == 1 and params['count']['default'] == 128
    assert params['integers']['is_output'] and params['name']['is_required']
    prop, = call('describe', path='bpy.types.SpaceView3D', member='axismeld_soft_colors')['properties']
    assert prop['type'] == 'BOOLEAN' and not prop['is_readonly']
    lens, = call('describe', path='bpy.types.SpaceView3D', member='lens')['properties']
    assert lens['unit'] == 'CAMERA' and lens['subtype'] is None and lens['subtype_raw'] == 655360
    loc, = call('describe', path='bpy.types.Object', member='location')['properties']
    assert loc['subtype'] == bpy.types.Object.bl_rna.properties['location'].subtype
    transfer, = call('describe', path='bpy.ops.object.datalayout_transfer', member='data_type')['properties']
    assert transfer['default'] is None and transfer['default_raw'] == 0
    objects, = call('describe', path='bpy.data', member='objects')['properties']
    assert objects['fixed_type'] == 'Object' and objects['srna'] == 'BlendDataObjects'
    assert call('describe', path='bpy.types.' + objects['srna'], member='new')['functions']
    name = next(x for x in sorted(ops) if '.axismeld_' in x)
    assert call('describe', path=name)['kind'] == 'operator'
    rejected(LookupError, 'describe', path='bpy.types.Object', member='not_a_real_member')
    rejected(LookupError, 'describe', path='bpy.types.NoSuchCatalogType')
    rejected(ValueError, 'describe', path='bpy.types.Object.__class__')


def live_registration():
    callbacks = []

    def dynamic(self, context):
        callbacks.append('enum')
        return [('ONE', 'One', '')]

    class WM_OT_catalog_probe(bpy.types.Operator):
        bl_idname = 'wm.catalog_probe'
        bl_label = 'Disposable metadata probe'
        choice: bpy.props.EnumProperty(items=dynamic)

        @classmethod
        def poll(cls, context):
            callbacks.append('poll')
            return True

        def execute(self, context):
            raise AssertionError('Catalog queries must never execute an operator')

    path = 'bpy.ops.wm.catalog_probe'
    assert not call('catalog', prefix=path)['items']
    bpy.utils.register_class(WM_OT_catalog_probe)
    try:
        callbacks.clear()
        assert call('catalog', prefix=path)['items'] == [path]
        assert call('describe', path=path, member='choice')['properties'][0]['enum_items_static'] == []
        rejected(PermissionError, 'poll', path=path)
        rejected(ValueError, 'poll', path=path, allow_poll=True)
        assert not callbacks, callbacks
    finally:
        bpy.utils.unregister_class(WM_OT_catalog_probe)
    assert not call('catalog', prefix=path)['items']
    rejected(LookupError, 'describe', path=path)
    report['registration'] = 'added, described, denied poll, removed'


def scene():
    for ob in ctx.selected_objects:
        ob.select_set(False)
    mesh = bpy.data.meshes.new('Catalog')
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2)])
    mesh.update()
    obj = bpy.data.objects.new('Catalog example', mesh)
    ctx.collection.objects.link(obj)
    ctx.view_layer.objects.active = obj
    obj.select_set(True)
    ctx.view_layer.update()

    def check(expected, count):
        before = (ctx.mode, ctx.active_object, tuple(ctx.selected_objects))
        info = call('scene')
        assert info['active'] == obj.name and info['selected_count'] == 1
        assert info['mode'] == expected and info['selected'][0]['name'] == obj.name
        assert info['selected'][0]['faces'] == count
        args = {'path': 'bpy.ops.mesh.select_all'}
        rejected(PermissionError, 'poll', **args)
        result = dispatch(ctx, 'poll', args, allow_poll=True)
        assert result['allowed'] == bpy.ops.mesh.select_all.poll() == (expected == 'EDIT_MESH')
        assert bool(result['reason']) != result['allowed']
        assert before == (ctx.mode, ctx.active_object, tuple(ctx.selected_objects))
        report[expected] = dict(scene=info, poll=result)

    check('OBJECT', 1)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bm.faces.new([bm.verts[i] for i in (0, 2, 3)])
    bm.normal_update()
    bmesh.update_edit_mesh(mesh)

    def state():
        return ([(tuple(v.co), v.select) for v in bm.verts],
                [(tuple(v.index for v in f.verts), f.select) for f in bm.faces], len(mesh.polygons))

    before = state()
    check('EDIT_MESH', 2)
    assert before == state()


def run():
    try:
        win = ctx.window
        area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with ctx.temp_override(window=win, area=area, region=region):
            inventory()
            live_registration()
            scene()
        report['passed'] = True
    except Exception:
        traceback.print_exc()
        report['passed'] = False
    (artifacts / 'mcp-catalog.json').write_text(json.dumps(report, indent=2, allow_nan=False), encoding='utf8')
    if not report['passed']:
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    print('AXISMELD_MCP_CATALOG_PASS', flush=True)
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(run, first_interval=1.0)
