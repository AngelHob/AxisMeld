# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run selected native modeling paths together in a disposable Windows session."""
import argparse
from pathlib import Path
import os
import sys

CASES = ('components', 'shells', 'loft', 'direction', 'brushes')


def launch():
    from axismeld_monitor_runner import run_private, isolated_environment

    p = argparse.ArgumentParser()
    p.add_argument('--blender', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--only', choices=CASES, nargs='+', default=CASES)
    opt = p.parse_args()
    root = opt.output.resolve()
    root.mkdir(parents=True)
    env = isolated_environment(root)
    env['AXISMELD_MODEL_CASES'] = ' '.join(dict.fromkeys(opt.only))
    cmd = [str(opt.blender.resolve(strict=True)), '--factory-startup', '--offline-mode',
           '--disable-autoexec', '--enable-event-simulate', '--python-exit-code', '1',
           '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    status = run_private(cmd, env, log)
    data = log.read_text(encoding='utf8', errors='replace')
    for line in data.splitlines():
        if line.startswith(('MODEL_', 'NATIVE_COMPONENTS_', 'Error:', 'Traceback', 'AssertionError')):
            print(line)
    if (status['returncode'] or status['foreground'] or not status['samples'] or 'Traceback' in data or
            not data.rstrip().endswith('Blender quit') or 'MODEL_PASS '+env['AXISMELD_MODEL_CASES'] not in data.splitlines()):
        raise SystemExit('Check ' + str(log))


if 'bpy' not in sys.modules:
    if not __debug__:
        raise SystemExit('Assertions required')
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    launch()
    raise SystemExit

import bpy
import runpy
import traceback
from mathutils import Vector
from axismeld import modeling_adapter as adapter
from axismeld.sculpt_brushes import BRUSHES

assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.online_access and not bpy.data.filepath
ctx = bpy.context
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False


def select(*objects):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    ctx.view_layer.objects.active = objects[0]
    ctx.view_layer.update()


def run(key):
    assert adapter.available(ctx, key)[0], (key, adapter.available(ctx, key))
    result = adapter.run(ctx, key)
    assert result == {'FINISHED'}, (key, result)


def shells():
    mesh = bpy.data.meshes.new('Two triangles')
    mesh.from_pydata([(0, 0, z) for z in (0, 2)] + [(x, y, z) for z in (0, 2)
                      for x, y in [(1, 0), (0, 1)]], [], [(0, 2, 3), (1, 4, 5)])
    obj = bpy.data.objects.new('Shells', mesh)
    ctx.collection.objects.link(obj)
    select(obj)
    before = len(ctx.scene.objects)
    key = 'mesh.separate_shells'
    run(key)
    assert len(ctx.scene.objects) == before + 1
    assert len(ctx.selected_objects) == 2
    assert sorted(tuple(sorted(v.co.z for v in ob.data.vertices)) for ob in ctx.selected_objects) == [(0, 0, 0), (2, 2, 2)]
    assert not adapter.available(ctx, key)[0]


def loft():
    profiles = []
    original = []
    for z in (0, 2):
        data = bpy.data.curves.new('Profile', 'CURVE')
        data.dimensions = '3D'
        row = data.splines.new('NURBS')
        row.points.add(3)
        row.order_u, row.use_endpoint_u = 4, True
        for i, p in enumerate(row.points):
            p.co[:3] = (i, (0, 1, -1, 0)[i], 0)
            p.weight = (1, .8, .8, 1)[i]
        ob = bpy.data.objects.new('Profile', data)
        ctx.collection.objects.link(ob)
        ob.location.z = z
        profiles.append(ob)
        original.append(tuple((tuple(p.co[:3]), p.weight) for p in row.points))
    select(*profiles)
    expected = tuple((tuple(o.matrix_world @ Vector(p.co[:3])), p.weight) for o in profiles for p in o.data.splines[0].points)
    names = [o.name for o in profiles]
    key = 'surface.loft_linear'
    assert bpy.ops.ed.undo_push(message='Profiles') == {'FINISHED'}
    run(key)
    result = ctx.active_object
    assert result.type == 'SURFACE' and result.mode == 'OBJECT'
    surface, = result.data.splines
    assert (surface.point_count_u, surface.point_count_v, surface.order_v) == (4, 2, 2)
    assert tuple((tuple(p.co[:3]), p.weight) for p in surface.points) == expected
    assert all(tuple((tuple(p.co[:3]), p.weight) for p in o.data.splines[0].points) == snapshot
               for o, snapshot in zip(profiles, original))
    name = result.name
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert bpy.data.objects.get(name) is None and all(n in bpy.data.objects for n in names), 'loft undo'


def brushes():
    ob = bpy.data.objects['Cube']
    select(ob)
    from axismeld.hotbox_runtime import snapshot
    from axismeld.menubar_runtime import state, source_token
    assert not adapter.available(ctx, 'sculpt.grab')[0]
    assert '"mesh.separate_shells"' in snapshot(ctx)
    assert bpy.ops.object.mode_set(mode='SCULPT') == {'FINISHED'}
    before = [tuple(v.co) for v in ob.data.vertices]
    try:
        for key in BRUSHES:
            run(key)
            assert adapter.command_state(ctx, key) == ('radio', True), key
        assert state(ctx, 'command', 'sculpt.fill', source_token(ctx)) == ('radio', True)
        assert '"sculpt.fill"' in snapshot(ctx)
        assert [tuple(v.co) for v in ob.data.vertices] == before
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')


def direction(win, area, region):
    bpy.ops.surface.primitive_nurbs_surface_surface_add()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.curve.select_all(action='SELECT')
    key = 'surface.choose_open_close'
    assert adapter.available(ctx, key)[0]
    assert adapter.run(ctx, key, invoke=False) == {'CANCELLED'}
    result = adapter.run(ctx, key)
    assert result in ({'INTERFACE'}, {'RUNNING_MODAL'}), result
    yield
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type='ESC', value=value, x=region.x + region.width//2, y=region.y + region.height//2)
        yield
    spline = ctx.active_object.data.splines[0]
    assert not spline.use_cyclic_u and not spline.use_cyclic_v
    bpy.ops.object.mode_set(mode='OBJECT')


def suite():
    for case in os.environ['AXISMELD_MODEL_CASES'].split():
        print('MODEL_BEGIN', case, flush=True)
        win = ctx.window_manager.windows[0]
        area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        if case == 'direction':
            events = direction(win, area, region)
            while True:
                try:
                    with ctx.temp_override(window=win, area=area, region=region):
                        next(events)
                except StopIteration:
                    break
                yield
        elif case == 'components':
            runpy.run_path(str(Path(__file__).with_name('axismeld_native_components.py')))['check']()
        else:
            with ctx.temp_override(window=win, area=area, region=region):
                {'shells': shells, 'loft': loft, 'brushes': brushes}[case]()
        print('MODEL_OK', case, flush=True)
        yield
    print('MODEL_PASS', os.environ['AXISMELD_MODEL_CASES'], flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .15
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1.2)
