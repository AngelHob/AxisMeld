# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build a limited, animated production exercise on a verified private copy of Field-014."""

import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from mathutils import Vector

from axismeld import construction_history_data as history

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
SOURCE = Path(os.environ['FIELD_EXAMPLE']).resolve(strict=True)
SOURCE_HASH = '3e144ee10cf938be331bfc546a5595b3aa5baec14b6c7ce73735cab757de49c5'
STATES = ((1, 0., 0.), (7, 1., 0.), (13, 1., 1.), (19, .5, .5), (25, 0., 0.))
PRESS, SHIFT, RISE = .042, .018, .032
EPS = 4.e-6
assert __debug__ and not bpy.app.background and not bpy.app.online_access and bpy.app.axismeld_version == '0.1.15'
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT) and not SOURCE.is_relative_to(ROOT)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.filepaths.save_version = 0


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def view():
    win, = (w for w in C.window_manager.windows if not w.parent)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=win, area=area, region=region)


def pause(count=6):
    for _ in range(count):
        yield


def parts():
    objects = C.scene.objects
    assert len(objects) == 128 and not bpy.data.libraries
    legend, = [o for o in objects if o.type == 'FONT' and o.data.body.startswith('FIELD    /')]
    ink, = [o for o in objects if o.type == 'FONT' and o.data.body == '03']
    return objects['软键.002'], objects['通道灯.002'], ink, legend


def untouched():
    changed = {o.name for o in parts()}
    digest = hashlib.sha256()

    def put(value):
        digest.update(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode())

    for ob in sorted(C.scene.objects, key=lambda o: o.name):
        put((ob.name, ob.type, tuple(sorted(c.name for c in ob.users_collection)),
             tuple(m.name for m in ob.data.materials)))
        if ob.name in changed:
            continue
        put(tuple(tuple(row) for row in ob.matrix_world))
        assert not ob.animation_data
        if ob.type == 'MESH':
            put([tuple(v.co) for v in ob.data.vertices])
            put([tuple(e.vertices) for e in ob.data.edges])
            put([(tuple(p.vertices), p.material_index, p.use_smooth) for p in ob.data.polygons])
        else:
            assert ob.type == 'FONT'
            put((ob.data.body, ob.data.size))
    put(sorted((m.name, tuple(m.diffuse_color)) for m in bpy.data.materials))
    put(sorted((t.name, t.as_string()) for t in bpy.data.texts))
    # The older button's history must still be attached. Do not replay the previous release test.
    original = C.scene.objects['01 · 橙色按键'].data
    bm = bmesh.new()
    try:
        bm.from_mesh(original)
        header = history.header(bm)
        assert history.unpack(header)[:2] == (True, 2)
        put((header, history.load(original, bm, header)))
    finally:
        bm.free()
    return digest.hexdigest()


def select(ob):
    assert C.mode == 'OBJECT', C.mode
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    C.view_layer.objects.active = ob


def select_top(ob):
    select(ob)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(ob.data)
    top = max(bm.faces, key=lambda f: f.calc_center_median().z)
    assert top.normal.z > .999 and len(top.verts) == 20
    top.select_set(True)
    bm.faces.active = top
    bm.select_history.add(top)
    bmesh.update_edit_mesh(ob.data)
    assert len([f for f in bm.faces if f.select]) == 1


def topology(ob):
    bm = bmesh.new()
    try:
        bm.from_mesh(ob.data)
        assert all(v.is_manifold for v in bm.verts)
        assert all(e.is_contiguous and e.calc_length() > 0 for e in bm.edges)
        assert all(f.calc_area() > 0 and f.material_index == 0 for f in bm.faces)
        assert len(bm.verts) - len(bm.edges) + len(bm.faces) == 2
        assert bm.calc_volume(signed=True) > 0
        return dict(vertices=len(bm.verts), edges=len(bm.edges), faces=len(bm.faces),
                    volume=bm.calc_volume(), top=max(v.co.z for v in bm.verts))
    finally:
        bm.free()


def make_lamp():
    _, lamp, _, _ = parts()
    before = topology(lamp)
    select_top(lamp)
    action = bpy.ops.mesh.axismeld_smart_extrude(
        'EXEC_DEFAULT', True, distance=.019, offset_x=.002, offset_y=.001, scale=.94,
        rotation=.012, tilt_x=.017, tilt_y=-.009)
    assert action == {'FINISHED'}, (lamp.name, action)
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    after = topology(lamp)
    assert after['volume'] > before['volume'] and after['vertices'] > before['vertices']
    assert .019 < after['top'] - before['top'] < .024
    return dict(before=before, after=after)


def add_motion(ob, ink):
    me = ob.data
    assert not me.shape_keys and not ob.vertex_groups
    base, press, shift = [ob.shape_key_add(name=n, from_mix=False) for n in ('Basis', '按压', '侧移')]
    shift.relative_key = press
    travel = ob.vertex_groups.new(name='行程')
    coords = [v.co.z for v in me.vertices]
    low, high = min(coords), max(coords)
    for i, v in enumerate(me.vertices):
        weight = (coords[i] - low) / (high - low)
        travel.add([i], weight, 'REPLACE')
        press.data[i].co = v.co + Vector((0., 0., -PRESS * weight))
        shift.data[i].co = press.data[i].co + Vector((SHIFT * weight, 0., 0.))
    travel.lock_weight = True
    ob.active_shape_key_index = 0
    ob.show_only_shape_key = False
    rest = ink.location.copy() + Vector((0., 0., RISE))
    for frame, a, b in STATES:
        press.value, shift.value = a, b
        assert press.keyframe_insert(data_path='value', frame=frame)
        assert shift.keyframe_insert(data_path='value', frame=frame)
        ink.location = rest + Vector((SHIFT * b, 0., -PRESS * a))
        for axis in (0, 2):
            assert ink.keyframe_insert(data_path='location', index=axis, frame=frame)
    C.scene.frame_start, C.scene.frame_end = STATES[0][0], STATES[-1][0]
    C.scene.frame_set(STATES[0][0])
    return list(rest)


def make_button():
    ob, _, ink, legend = parts()
    before = topology(ob)
    rest = add_motion(ob, ink)
    select_top(ob)
    assert bpy.ops.mesh.axismeld_check_point_data() == {'FINISHED'}
    assert bpy.ops.mesh.axismeld_extrude_faces('EXEC_DEFAULT', True, thickness=RISE, offset=.018,
                                               divisions=2, keep_faces_together=True) == {'FINISHED'}
    intermediate = len(bmesh.from_edit_mesh(ob.data).verts)
    assert intermediate == before['vertices'] + 40, (before, intermediate)
    assert bpy.ops.mesh.axismeld_bevel_region_boundary(
        'EXEC_DEFAULT', True, offset=.0045, segments=3, profile=.5) == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    after = topology(ob)
    assert after['vertices'] > intermediate and abs(after['top'] - before['top'] - RISE) < EPS, (before, after)
    assert legend.data.body.endswith('014'), legend.data.body
    legend.data.body = legend.data.body[:-3] + '015'
    return dict(before=before, extruded=intermediate, after=after, ink=rest)


def verify_motion(expected):
    ob, lamp, ink, legend = parts()
    assert legend.data.body.endswith('015') and topology(lamp) == expected['lamp']['after']
    assert topology(ob) == expected['button']['after']
    base, press, shift = ob.data.shape_keys.key_blocks
    assert press.relative_key == base and shift.relative_key == press
    group, = ob.vertex_groups
    assert group.name == '行程' and group.lock_weight
    count = len(ob.data.vertices)
    assert all(len(block.data) == count for block in (base, press, shift))
    weights = [group.weight(i) for i in range(count)]
    assert all(0 <= w <= 1 for w in weights)
    # The cap came solely from the top ring. No other ring gains or loses members.
    upper = sum(w == 1 for w in weights)
    assert upper == 20 + count - expected['button']['before']['vertices'], upper
    points = []
    for i, v in enumerate(ob.data.vertices):
        assert (base.data[i].co - v.co).length < EPS
        down = Vector((0., 0., -PRESS * weights[i]))
        across = Vector((SHIFT * weights[i], 0., 0.))
        assert (press.data[i].co - v.co - down).length < EPS
        assert (shift.data[i].co - press.data[i].co - across).length < EPS
        points.append((v.co.copy(), down, across))
    samples = []
    for frame, a, b in STATES:
        C.scene.frame_set(frame)
        assert (press.value, shift.value) == (a, b)
        live = ob.evaluated_get(C.evaluated_depsgraph_get()).data
        assert len(live.vertices) == count
        error = max((p + a * d + b * s - v.co).length for (p, d, s), v in zip(points, live.vertices))
        target = Vector(expected['button']['ink']) + Vector((b * SHIFT, 0., -a * PRESS))
        ink_error = (ink.matrix_world.translation - target).length
        gap = ink.matrix_world.translation.z - max((ob.matrix_world @ v.co).z for v in live.vertices)
        assert max(error, ink_error) < EPS and abs(gap - .003) < EPS, (frame, error, ink_error, gap)
        samples.append(dict(frame=frame, vertices=count, maxError=error, legendError=ink_error, gap=gap))
    C.scene.frame_set(1)
    return samples


def save_step(name, record):
    dst = ROOT / (name + '.blend')
    assert not dst.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(dst), relative_remap=False,
                                       compress=True, copy=True) == {'FINISHED'}
    record[name] = sha(dst)
    (ROOT / (name + '.json')).write_text(json.dumps(record, indent=2), 'utf8')
    print('FIELD015_SAVED', name, record[name], flush=True)
    return dst


def suite():
    assert sha(SOURCE) == SOURCE_HASH
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from pause(9)
    prior = os.environ.get('FIELD_RESUME')
    if prior:
        previous = Path(prior).resolve(strict=True)
        record = json.loads(previous.with_suffix('.json').read_bytes())
        assert record['input'] == SOURCE_HASH and record[previous.stem] == sha(previous)
    else:
        previous, record = SOURCE, dict(input=SOURCE_HASH)
    assert bpy.ops.wm.open_mainfile(filepath=str(previous), load_ui=True, use_scripts=False) == {'FINISHED'}
    yield from pause(18)
    with view():
        assert C.workspace.get('axismeld_maya_layout') and C.mode == 'OBJECT'
        C.view_layer.update()
        if not prior:
            record.update(objects=len(C.scene.objects), untouched=untouched())
        assert untouched() == record['untouched']
        if 'lamp' not in record:
            record['lamp'] = make_lamp()
            save_step('lamp-ready', record)
        if 'button' not in record:
            record['button'] = make_button()
            assert untouched() == record['untouched']
            save_step('button-ready', record)
        if 'Field-015' not in record:
            C.scene.frame_set(1)
            select(parts()[0])
            C.view_layer.update()
            destination = save_step('Field-015', record)
        else:
            destination = previous
    if destination != previous:
        yield from pause()
        assert bpy.ops.wm.open_mainfile(filepath=str(destination), load_ui=True, use_scripts=False) == {'FINISHED'}
        yield from pause(18)
    with view():
        assert Path(bpy.data.filepath).resolve() == destination and sha(destination) == record['Field-015']
        assert C.workspace.get('axismeld_maya_layout') and C.object == parts()[0]
        assert untouched() == record['untouched']
        record['samples'] = verify_motion(record)
        assert untouched() == record['untouched'] and sha(SOURCE) == SOURCE_HASH
    yield from pause(11)
    with view():
        assert bpy.ops.screen.screenshot_area(filepath=str(ROOT / 'Field-015.png')) == {'FINISHED'}
    record.update(originalPreserved=True, passed=True)
    (ROOT / 'result.json').write_text(json.dumps(record, indent=2), 'utf8')
    print('FIELD_015_CHECKED', record['objects'], record['button']['after'], flush=True)


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        sys.stdout.flush()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1., persistent=True)
