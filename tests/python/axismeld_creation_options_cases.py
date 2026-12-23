# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Background creation services. GUI still needed for dialogs, file chooser, release and undo."""
import argparse
from functools import partial
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace


CASES = ('camera', 'light', 'image', 'set')


if 'bpy' not in sys.modules:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--only', choices=CASES, nargs='+', default=CASES)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    subprocess.run([str(args.blender.resolve(strict=True)), '--background', '--factory-startup',
                    '--offline-mode', '--disable-autoexec', '--python-exit-code', '1',
                    '--python', str(Path(__file__).resolve()), '--', *dict.fromkeys(args.only)],
                   env=isolated_environment(args.output), check=True)
    raise SystemExit

import bpy
from mathutils import Vector
from axismeld import create_camera, create_light, create_set, free_image_plane
from axismeld import menubar_runtime, object_partitions, quick_sets


root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
C, D = bpy.context, bpy.data
if (not __debug__ or not bpy.app.background or bpy.app.online_access or D.filepath or
        not Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)):
    raise RuntimeError('Requires isolated offline background factory startup with assertions')
C.preferences.use_preferences_save = False


def request(cls, **properties):
    # Only supply values normally collected by invoke(). Keep all host data and service calls real.
    op = SimpleNamespace(report=lambda level, message: print('REPORT', level, message), **properties)
    for name in ('_create', '_configure'):
        if hasattr(cls, name):
            setattr(op, name, partial(getattr(cls, name), op))
    return op


def state():
    return (tuple(tuple(item.session_uid for item in pool)
                  for pool in (D.objects, D.lights, D.cameras, D.images, D.collections)),
            C.active_object, set(C.selected_objects))


def reject(fn):
    before = state()
    assert fn() == {'CANCELLED'}
    assert state() == before


def camera():
    options = dict(lens=61, near=0.25, far=700, distance=6, height=3)
    add = bpy.ops.object.axismeld_create_camera
    reject(lambda: add('EXEC_DEFAULT', kind='AIM', near=3, far=1))
    for kind, count in (('CAMERA', 1), ('AIM', 2), ('AIM_UP', 3)):
        before = set(D.objects)
        if routed:
            cls = create_camera.OBJECT_OT_axismeld_create_camera
            op = request(cls, kind=kind, show_options=True, _origin=create_camera._source(C, kind), **options)
            if kind == 'CAMERA':
                C.scene.cursor.location.z += 1
                reject(lambda: cls.execute(op, C))
                C.scene.cursor.location.z -= 1
                op._origin = create_camera._source(C, kind)
            assert cls.execute(op, C) == {'FINISHED'}
        else:
            assert add('EXEC_DEFAULT', kind=kind, **options) == {'FINISHED'}
        obj = C.active_object
        assert set(D.objects) - before == {obj, *(con.target for con in obj.constraints)}
        assert len(D.objects) == len(before) + count and C.selected_objects == [obj]
        assert (obj.data.lens, obj.data.clip_start, obj.data.clip_end) == (61, 0.25, 700)
        assert obj.location == C.scene.cursor.location
        if kind == 'CAMERA':
            assert abs(obj.rotation_euler.to_quaternion().dot(C.region_data.view_rotation)) > 0.99999
            continue
        aim = obj.constraints[0].target
        assert aim.location - obj.location == Vector((0, 6, 0))
        aim.location.x += 2
        direction = (aim.location - obj.location).normalized()
        if kind == 'AIM_UP':
            guide = obj.constraints[1].target
            assert guide.location - obj.location == Vector((0, 0, 3))
            guide.location.x += 1
        C.view_layer.update()
        axes = obj.evaluated_get(C.evaluated_depsgraph_get()).matrix_world.to_3x3()
        assert (-axes.col[2]).dot(direction) > 0.99999
        if kind == 'AIM_UP':
            up = guide.location - obj.location
            assert axes.col[1].dot((up - up.project(direction)).normalized()) > 0.99999


def light():
    cls = create_light.OBJECT_OT_axismeld_create_light_options
    for kind in ('SUN', 'POINT', 'SPOT', 'AREA'):
        op = request(cls, kind=kind, color=(0.25, 0.5, 1), strength=3, power=123, angle=0.125,
                     radius=0.5, beam=1, blend=0.25, shape='ELLIPSE', size=3, size_y=2,
                     custom_distance=True, distance=17, _source=source, _stamp=create_light._snapshot(C, kind))
        assert op._stamp
        before = set(D.lights)
        assert (cls.execute(op, C) if routed else op._create(C)) == {'FINISHED'}
        obj = C.active_object
        data = obj.data
        assert set(D.lights) - before == {data} and data.type == kind
        assert C.selected_objects == [obj] and obj.location == C.scene.cursor.location
        assert tuple(data.color) == op.color and data.energy == (3 if kind == 'SUN' else 123)
        if kind == 'SUN':
            assert data.angle == 0.125
        elif kind == 'AREA':
            assert (data.shape, data.size, data.size_y) == ('ELLIPSE', 3, 2)
        else:
            assert data.shadow_soft_size == 0.5
            if kind == 'SPOT':
                assert (data.spot_size, data.spot_blend) == (1, 0.25)
        if kind != 'SUN' and C.engine == 'BLENDER_EEVEE':
            assert data.use_custom_distance and data.cutoff_distance == 17
    shared = D.scenes.new('Other')
    shared.collection.children.link(dest)
    assert C.collection == dest
    assert create_light._snapshot(C, 'AREA') is None
    shared.collection.children.unlink(dest)


def image():
    path = root / '视图参考.png'
    assert not path.exists()
    original = D.images.new('Artist', width=8, height=4)
    original.filepath_raw, original.file_format = str(path), 'PNG'
    original.save()
    cls = free_image_plane.OBJECT_OT_axismeld_free_image_plane_options

    def create(file):
        op = request(cls, filepath=str(file), align='WORLD', size=7, depth='BACK', opacity=0.5,
                     _stamp=free_image_plane._origin(C))
        assert op._stamp
        return cls.execute(op, C) if routed else op._create(C)

    reject(lambda: create(path.with_suffix('.blend')))
    before, selection = set(D.objects), state()[1:]
    assert create(path) == {'FINISHED'}
    obj, = set(D.objects) - before
    assert obj.type == 'EMPTY' and obj.empty_display_type == 'IMAGE' and obj.data != original
    assert obj.data.has_data and tuple(obj.data.size) == (8, 4) and original.name == 'Artist'
    assert obj.location == C.scene.cursor.location and state()[1:] == selection
    assert (obj.empty_display_size, obj.empty_image_depth, obj.color[3]) == (7, 'BACK', 0.5)
    assert obj.use_empty_image_alpha


def sets():
    from bl_ui import space_axismeld_partitions as ui
    cls = create_set.OBJECT_OT_axismeld_create_set_options
    selected = tuple(C.selected_objects)
    assert len(selected) == 1 and create_set.allowed(C)
    name = '独立集合'
    before = tuple(selected[0].users_collection)

    def create(label, destination='COLLECTION'):
        op = request(cls, _source=source, name=label, destination=destination,
                     _selection=create_set._selected(C), _choices=[(destination,)],
                     _stamp=ui._stamp(C.scene))
        return cls.execute(op, C)

    if routed:
        assert create(name) == {'FINISHED'}
        reject(lambda: create(name))
    else:
        assert bpy.ops.collection.create(name=name) == {'FINISHED'}
    group = D.collections[name]
    assert tuple(group.objects) == selected and set(selected[0].users_collection) == {*before, group}
    assert group not in tuple(C.scene.collection.children_recursive)
    members = [ob for ob in C.selectable_objects if ob not in selected][:2]
    assert len(members) == 2
    tokens = [quick_sets.edit(D, C.scene, 'CREATE', name='First' + str(i), members=[ob])
              for i, ob in enumerate(members)]
    key = object_partitions.edit(C.scene, 'CREATE', name='Partition', tokens=tokens)
    if routed:
        assert create('Third', 'P_' + key) == {'FINISHED'}
        stamp = ui._stamp(C.scene)
        reject(lambda: create('Overlap', 'P_' + key))
        assert stamp == ui._stamp(C.scene)
    else:
        quick_sets.edit(D, C.scene, 'CREATE', name='Third', members=selected, partition=key)
    row, = object_partitions.rows(C.scene)
    assert row[0] == key and row[2][:2] == tokens and len(row[2]) == 3
    assert quick_sets.members(C.scene, row[2][2]) == selected and tuple(C.selected_objects) == selected


cases = dict(camera=camera, light=light, image=image, set=sets)
only = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else CASES
win = C.window
area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')
with C.temp_override(window=win, area=area, region=region):
    dest = D.collections.new('Creation cases')
    C.scene.collection.children.link(dest)
    C.view_layer.update()
    C.view_layer.active_layer_collection = C.view_layer.layer_collection.children[dest.name]
    assert C.collection == dest
    C.scene.cursor.location = (2, -3, 4)
    source = menubar_runtime.source_token(C)
    routed = bool(menubar_runtime._from_token(C, source, True))
    print('CREATION_ROUTE', 'execute' if routed else 'services only; GUI confirmation guards pending')
    original = C.scene.camera
    lamp = next(obj for obj in C.scene.objects if obj.type == 'LIGHT')
    bpy.ops.object.select_all(action='DESELECT')
    lamp.select_set(True)
    C.view_layer.objects.active = lamp
    saved = (original.data.lens, lamp.data.energy, tuple(lamp.data.color), C.engine, C.space_data.camera)
    for key in dict.fromkeys(only):
        cases[key]()
        assert C.scene.camera == original
        assert saved == (original.data.lens, lamp.data.energy, tuple(lamp.data.color), C.engine, C.space_data.camera)
        print('CREATION_CASE_OK', key, flush=True)
