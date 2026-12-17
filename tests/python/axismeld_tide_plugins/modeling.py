# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise two pinned modeling extensions, then check native editing without their files."""
import hashlib
import json
import os
from pathlib import Path

import addon_utils
import bmesh
import bpy

C, D = bpy.context, bpy.data
out = Path(os.environ['TIDE_DIR']).resolve()
stage = os.environ['TIDE_STAGE']
extension_dir = Path(os.environ['BLENDER_USER_EXTENSIONS']).resolve() / 'user_default'
test_root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(test_root)
assert extension_dir.is_relative_to(test_root)
assert bpy.app.background and not bpy.app.online_access and not C.preferences.filepaths.use_scripts_auto_execute
C.preferences.use_preferences_save = False
pkg = ('looptools', 'extra_mesh_objects')
ids = ['bl_ext.user_default.' + name for name in pkg]


def size(ob):
    return [len(ob.data.vertices), len(ob.data.edges), len(ob.data.polygons)]


def shape(ob):
    points = [tuple(v.co) for v in ob.data.vertices]
    edges = [tuple(e.vertices) for e in ob.data.edges]
    faces = [tuple(p.vertices) for p in ob.data.polygons]
    raw = json.dumps([points, edges, faces], separators=(',', ':')).encode('utf8')
    return dict(size=size(ob), geometrySha256=hashlib.sha256(raw).hexdigest(),
                groups=[g.name for g in ob.vertex_groups])


def op(result):
    assert result == {'FINISHED'}, result


def activate(ob):
    for other in C.selected_objects:
        other.select_set(False)
    ob.select_set(True)
    C.view_layer.objects.active = ob
    assert C.active_object == ob and len(C.selected_objects) == 1


def check_loaded(enabled):
    for mod in ids:
        assert addon_utils.check(mod)[1] is enabled, mod
    for op_id in ('MESH_OT_looptools_flatten', 'MESH_OT_looptools_space', 'MESH_OT_primitive_gear'):
        assert hasattr(bpy.types, op_id) is enabled, op_id
    assert hasattr(bpy.types.WindowManager, 'looptools') is enabled
    callbacks = []
    for menu in ('VIEW3D_MT_edit_mesh_context_menu', 'VIEW3D_MT_mesh_add', 'VIEW3D_MT_object_context_menu'):
        draw = getattr(bpy.types, menu).draw
        registered = [fn for fn in getattr(draw, '_draw_funcs', ()) if fn.__module__ in ids]
        callbacks.extend([menu + '.' + f.__name__ for f in registered])
    print('EXT_MENU_CALLBACKS', enabled, callbacks, flush=True)
    assert len(callbacks) == (3 if enabled else 0), callbacks
    return callbacks


def enter_edit(obj):
    activate(obj)
    op(bpy.ops.object.mode_set(mode='EDIT'))
    C.tool_settings.mesh_select_mode = (True, False, False)
    assert tuple(C.tool_settings.mesh_select_mode) == (True, False, False)
    op(bpy.ops.mesh.select_all(action='DESELECT'))


def make_gear():
    op(bpy.ops.mesh.primitive_gear(number_of_teeth=12, radius=1.0, width=.18))
    wheel = C.active_object
    wheel.name = 'ServiceGear'
    before = size(wheel)
    assert wheel.data['number_of_teeth'] == 12
    mat = bpy.data.materials.new('Inspection')
    wheel.data.materials.append(mat)
    op(bpy.ops.mesh.primitive_gear(change=True, number_of_teeth=18, radius=1.0, width=.18))
    after = size(wheel)
    assert wheel == C.active_object and wheel.data['number_of_teeth'] == 18
    assert after[0] > before[0] and after[2] > before[2] and wheel.data.materials[0] == mat
    assert {g.name for g in wheel.vertex_groups} == {'Tips', 'Valleys'}
    initial = {v.index: v.co.copy() for v in wheel.data.vertices}
    enter_edit(wheel)
    bm = bmesh.from_edit_mesh(wheel.data)
    top = [v for v in bm.verts if v.co.z > 0]
    assert len(top) * 2 == len(initial)
    for v in top:
        v.co.z += .03 * (v.co.x ** 2 - v.co.y ** 2)
        v.select_set(True)
    bm.select_flush_mode()
    # The test itself changed vertex coordinates before tessellation.
    bm.normal_update()
    bmesh.update_edit_mesh(wheel.data)
    spread = max(v.co.z for v in top) - min(v.co.z for v in top)
    assert spread > .04
    print('PERTURBED_AND_READY', len(top), spread, flush=True)
    op(bpy.ops.mesh.looptools_flatten(plane='best_fit', influence=100.0))
    op(bpy.ops.object.mode_set(mode='OBJECT'))
    heights = [v.co.z for v in wheel.data.vertices if initial[v.index].z > 0]
    residue = max(heights) - min(heights)
    error = max((v.co - initial[v.index]).length for v in wheel.data.vertices)
    untouched = all(v.co == initial[v.index] for v in wheel.data.vertices if initial[v.index].z < 0)
    print('GEAR', before, after, spread, residue, error, untouched, flush=True)
    assert error < .00005 and residue < .00002 and untouched and size(wheel) == after
    return dict(teeth=[12, 18], meshCounts=[before, after], perturbed=len(heights),
                spreadBefore=spread, spreadAfter=residue, maxDeltaFromOriginal=error, oppositeUntouched=untouched)


def make_chain():
    mesh = D.meshes.new('ControlPath')
    xs = [0., .25, 1.4, 1.9, 3.85, 5.]
    mesh.from_pydata([(x, 2, -.5) for x in xs], [(i, i + 1) for i in range(5)], [])
    curve = D.objects.new('ControlPath', mesh)
    C.scene.collection.objects.link(curve)
    enter_edit(curve)
    op(bpy.ops.mesh.select_all(action='SELECT'))
    op(bpy.ops.mesh.looptools_space(input='selected', interpolation='linear', influence=100.))
    op(bpy.ops.object.mode_set(mode='OBJECT'))
    after = [v.co.x for v in mesh.vertices]
    print('SPACING', xs, after, flush=True)
    assert size(curve) == [6, 5, 0] and max(abs(x-i) for i, x in enumerate(after)) < .00001
    assert all(abs(v.co.y - 2) < .00001 and abs(v.co.z + .5) < .00001 for v in mesh.vertices)
    return dict(before=xs, after=after)


def edit():
    op(bpy.ops.wm.read_factory_settings(use_empty=True))
    C.preferences.use_preferences_save = False
    assert not C.preferences.filepaths.use_scripts_auto_execute
    source = out / 'project' / 'assets' / 'Tide07.blend'
    with D.libraries.load(str(source), link=True, relative=True) as (_, load):
        load.collections = ['TIDE07']
    coll, = load.collections
    C.scene.collection.children.link(coll)
    C.view_layer.update()
    assert coll.library and len(coll.all_objects) == 171
    check_loaded(False)
    for name in ids:
        mod = addon_utils.enable(name, default_set=True)
        assert mod and Path(mod.__file__).resolve().parent == extension_dir / name.split('.')[-1]
    callbacks = check_loaded(True)
    result = dict(gear=make_gear(), spacing=make_chain(), activeMenuCallbacks=len(callbacks))
    result['geometry'] = {n: shape(D.objects[n]) for n in ('ServiceGear', 'ControlPath')}
    for name in reversed(ids):
        addon_utils.disable(name, default_set=True)
    assert not check_loaded(False)
    result['residualMenuCallbacks'] = 0
    op(bpy.ops.wm.save_as_mainfile(filepath=str(out / 'work.blend'), check_existing=False))
    return result


def reopen():
    assert not any((extension_dir / n).exists() for n in pkg)
    op(bpy.ops.wm.open_mainfile(filepath=str(out / 'work.blend'), load_ui=False, use_scripts=False))
    assert not check_loaded(False)
    expected = json.loads((out / 'extension_edit.json').read_text('utf8'))['geometry']
    for key, state in expected.items():
        assert shape(D.objects[key]) == state
    linked = D.collections['TIDE07']
    assert len(linked.all_objects) == 171
    assert Path(bpy.path.abspath(linked.library.filepath)).resolve() == out / 'project' / 'assets' / 'Tide07.blend'
    wheel = D.objects['ServiceGear']
    assert wheel.data['number_of_teeth'] == 18 and wheel.data.materials[0].name == 'Inspection'
    curve = D.objects['ControlPath']
    enter_edit(curve)
    op(bpy.ops.mesh.select_all(action='SELECT'))
    op(bpy.ops.mesh.subdivide(number_cuts=1))
    op(bpy.ops.object.mode_set(mode='OBJECT'))
    assert size(curve) == [11, 10, 0]
    assert all(abs(x - i * .5) < .00001 for i, x in enumerate(sorted(v.co.x for v in curve.data.vertices)))
    return dict(linkedObjects=171, extensionFilesPresent=False, matchedMeshes=2,
                nativeSubdivision=size(curve), savedProperties=True)


report = {'extension_edit': edit, 'extension_reopen': reopen}[stage]()
(out / (stage + '.json')).write_text(json.dumps(report, indent=2), encoding='utf8')
print('TIDE_STAGE_OK', stage, flush=True)
