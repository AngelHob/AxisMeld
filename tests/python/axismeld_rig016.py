# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private factory-window comparison for skin operators and key-time dialog apply."""
import bpy
from bpy_extras.anim_utils import action_get_channelbag_for_slot
import json
from pathlib import Path
import os
from statistics import median
from time import perf_counter
from types import SimpleNamespace
import traceback

from axismeld import edit_keys, scale_keys

ctx = bpy.context
assert not bpy.app.background and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']).resolve())
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False
art = Path(os.environ['AXISMELD_TEST_ARTIFACTS'])
results = {}


def record(name, times, output):
    results[name] = dict(ms=times, median=median(times[1:]), maximum=max(times), output=output)
    (art/'rig016.json').write_text(json.dumps(results, allow_nan=False), 'utf8')
    print(name, times, flush=True)


def fixture():
    bpy.ops.object.select_all(action='DESELECT')
    bpy.ops.object.armature_add(enter_editmode=True)
    rig = ctx.active_object
    for name in ('A', 'B', 'Locked'):
        bone = rig.data.edit_bones.new(name)
        bone.tail.z = 1
    bpy.ops.object.mode_set(mode='OBJECT')
    rig.select_set(False)
    mesh = bpy.data.meshes.new('Weights')
    mesh.from_pydata([(i, 0, 0) for i in range(8192)], [], [])
    obj = bpy.data.objects.new('Weights', mesh)
    ctx.collection.objects.link(obj)
    obj.select_set(True)
    ctx.view_layer.objects.active = obj
    obj.modifiers.new('Skin', 'ARMATURE').object = rig
    for key in ('A', 'B', 'Locked', 'Mask'):
        obj.vertex_groups.new(name=key)
    obj.vertex_groups[2].lock_weight = True
    return obj


def weights(obj, prune):
    times = []
    indices = list(range(8192))
    modern = 'axismeld_skin_prune_weights' in dir(bpy.ops.object)
    legacy = getattr(bpy.ops, 'axismeld')
    prune_weights = bpy.ops.object.axismeld_skin_prune_weights if modern else legacy.skin_prune_weights
    normalize = bpy.ops.object.axismeld_skin_normalize_weights if modern else legacy.skin_normalize_weights
    for _ in range(5):
        for group, value in zip(obj.vertex_groups, (.05, .5, .25, .4)):
            group.add(indices, value, 'REPLACE')
        start = perf_counter()
        status = prune_weights(threshold=.1) if prune else normalize()
        times.append((perf_counter()-start)*1000)
        assert status == {'FINISHED'}, status
        output = []
        for v in obj.data.vertices:
            row = {g.group: g.weight for g in v.groups}
            assert row[2] == .25 and abs(row[3]-.4) < 1e-6
            assert (0 not in row) == prune and abs(row.get(0, 0)+row[1]-.75) < 1e-6
            if v.index in (0, 8191):
                output.append(row)
    record('prune' if prune else 'normalize', times, output)


def keys(obj):
    obj.keyframe_insert(data_path='location', index=0, frame=1)
    data = obj.animation_data
    fc = action_get_channelbag_for_slot(data.action, data.action_slot).fcurves[0]
    fc.keyframe_points.add(1023)
    op = SimpleNamespace(command=edit_keys.SCALE, factor=1.25, report=lambda *args: print(args))
    times = []
    for _ in range(5):
        for i, k in enumerate(fc.keyframe_points):
            k.co = (1+i, i%17)
            k.select_control_point = True
            k.handle_left_type = k.handle_right_type = 'VECTOR'
        fc.update()
        channel, issue = scale_keys.channel(fc, data, [True]*1024, True)
        assert not issue, issue
        signature = (1., obj.name, data.action.name, [channel])
        source = SimpleNamespace(selected_editable_fcurves=[fc], area=ctx.area)
        start = perf_counter()
        status = scale_keys.apply(op, source, signature)
        times.append((perf_counter()-start)*1000)
        assert status == {'FINISHED'}, status
        output = [list(k.co) for k in fc.keyframe_points]
        assert output == [[1+i*1.25, i%17] for i in range(1024)]
    record('key_apply', times, output)


def run():
    try:
        area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with ctx.temp_override(area=area, region=region):
            obj = fixture()
            weights(obj, False)
            weights(obj, True)
            keys(obj)
        print('AXISMELD_RIG016_PASS', flush=True)
        bpy.ops.wm.quit_blender()
    except Exception:
        print(traceback.format_exc(), flush=True)
        os._exit(1)


bpy.app.timers.register(run, first_interval=1)
