# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline disposable scene. Compare structured requests with the current Python RNA."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy
from axismeld.mcp_access import dispatch

C = bpy.context
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_') and not bpy.data.filepath
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
artifacts = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
assert artifacts.is_relative_to(root) and Path(bpy.app.tempdir).resolve().is_relative_to(root)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
report = {}


def request(path, action='get', *, edit=False, full=False, **params):
    reply = dispatch(C, action, dict(path=path, **params), edit=edit, full=full)
    json.dumps(reply, allow_nan=False)
    return reply


def reject(error, *args, **kwargs):
    try:
        request(*args, **kwargs)
    except error:
        return
    raise AssertionError((error, args, kwargs))


def exercise():
    for obj in tuple(C.selected_objects):
        obj.select_set(False)
    assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
    obj = C.active_object
    obj.name = 'RNA "87".示例'
    mesh = obj.data
    prefix = 'bpy.context.active_object'
    named = 'bpy.data.objects[' + json.dumps(obj.name) + ']'
    assert request(prefix + '.name')['value'] == obj.name
    assert request('bpy.context.selected_objects[0].name')['value'] == obj.name
    assert request('bpy.context.selected_objects')['total'] == 1
    report['mesh'] = request(prefix + '.data')['value']
    assert report['mesh'] == dict(vertices=8, edges=12, polygons=6)
    for group in ('vertices', 'edges', 'polygons'):
        path = prefix + '.data.' + group
        items = getattr(mesh, group)
        page = request(path, limit=2, offset=1)
        assert page['total'] == len(items) and page['next_offset'] == 3
        assert [i['index'] for i in page['value']] == [1, 2]
        assert request(path+'[1]')['value'] == page['value'][0]
        assert request(path, offset=len(items))['value'] == []
        assert request(path, full=True, limit=2, offset=1) == page
        report[group] = page
    assert request(prefix+'.data.vertices[0].co')['value'] == list(mesh.vertices[0].co)
    assert request(prefix+'.data.edges[0].use_edge_sharp')['value'] == mesh.edges[0].use_edge_sharp
    assert request(prefix+'.data.polygons[1].vertices')['value'] == list(mesh.polygons[1].vertices)
    reject(PermissionError, named + '.name', edit=True)
    reject(PermissionError, prefix + '.location', 'set', value=[2, 0, 0])
    reject(PermissionError, prefix + '.name', 'set', value='other', edit=True)
    reject(PermissionError, 'bpy.context.preferences.filepaths', edit=True)
    reject(ValueError, prefix + '.__class__', full=True)
    reject(LookupError, prefix + '.data.vertices[100]')
    reject(LookupError, 'bpy.data.objects["missing87"]', full=True)
    assert request(named + '.name', full=True)['value'] == obj.name
    assert request(named + '.location', full=True)['value'] == list(obj.location)
    for field, vector in (('location', [1, 2, 3]), ('rotation_euler', [.25, 0, 0]), ('scale', [2, 2, 2])):
        result = request(prefix + '.' + field, 'set', edit=True, value=vector)
        assert result['value'] == list(getattr(obj, field)) == vector
        report[field] = result
    assert request(named + '.location[1]', 'set', value=7, full=True)['value'] == obj.location.y == 7
    obj.lock_location[0] = True
    reject(PermissionError, prefix + '.location', 'set', value=[3, 3, 3], edit=True)
    assert tuple(obj.location) == (1, 7, 3)
    path = 'bpy.context.scene.axismeld_scaled_key_times'
    args = [[1, 1, 3, 1], 1, 2]
    for edit in (False, True):
        reject(PermissionError, path, 'method', args=args, edit=edit)
    times = request(path, 'method', args=args, full=True)['value']
    assert times == list(C.scene.axismeld_scaled_key_times(*args)) == [0, 1, 1, 1, 3, 5]
    report['scaled_key_times'] = times
    score = mesh.attributes.new('score', 'FLOAT', 'POINT')
    for i, item in enumerate(score.data):
        item.value = i * .25
    result = request(named + '.data.axismeld_attribute_samples', 'method', full=True,
                     args=['score'], kwargs={'start': 1, 'count': 3})
    expected = mesh.axismeld_attribute_samples('score', start=1, count=3)
    assert result['value'] == [list(x) for x in expected] and any(expected)
    report['attribute_samples'] = result
    assert request(named + '.select_get', 'method', full=True)['value'] == obj.select_get()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    reject(ValueError, prefix + '.data.polygons')
    reject(PermissionError, prefix + '.scale', 'set', value=[1, 1, 1], edit=True)
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def run():
    try:
        win = C.window
        area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            exercise()
        report['passed'] = True
    except Exception:
        traceback.print_exc()
        report['passed'] = False
    (artifacts / 'mcp-access.json').write_text(json.dumps(report, indent=2, allow_nan=False), encoding='utf8')
    if not report['passed']:
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    print('AXISMELD_MCP_ACCESS_PASS', flush=True)
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(run, first_interval=1.0)
