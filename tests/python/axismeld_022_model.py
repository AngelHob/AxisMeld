# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native viewport picks in a private factory UI. AXISMELD_022_MODEL_CASES selects groups."""

import json
from math import dist
import os
from pathlib import Path
import sys
import traceback
from unittest.mock import patch

import bmesh
import bpy

from axismeld import component_options_preview as preview, component_pick_order as picks, ordered_vertices

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_015_keys import ART, view, wait
from axismeld_022_picks import pick_vertices


C = bpy.context
OK = {'FINISHED'}
GROUPS = ('arrange', 'pairs', 'stale', 'protected')
ORDER = (2, 3, 0, 1)
POINTS = ((.25, .75, 0), (1., 0., 0), (-1., 0., 0), (-.75, .5, 0),
          (-1., -1., 0), (-.75, -1., 0), (.25, -1., 0), (1., -1., 0))
FACES = ((2, 4, 5, 3), (3, 5, 6, 0), (0, 6, 7, 1))
REPORT = dict(completed=[], previews=[])


def live():
    return bmesh.from_edit_mesh(C.edit_object.data)


def state():
    bm = live()
    ids = {v: i for i, v in enumerate(bm.verts)}
    uv = bm.loops.layers.uv.values()
    return dict(points=tuple(tuple(v.co) for v in bm.verts),
                selected=tuple((v.select, v.hide) for v in bm.verts),
                edges=tuple((tuple(ids[v] for v in e.verts), e.select, e.hide, e.seam) for e in bm.edges),
                faces=tuple((tuple(ids[v] for v in f.verts), f.select, f.hide) for f in bm.faces),
                maps=(tuple(bm.loops.layers.uv.keys()), C.edit_object.data.uv_layers.active_index),
                uv=tuple((tuple(l[layer].uv), l[layer].pin_uv, l.uv_select_vert, l.uv_select_edge)
                         for f in bm.faces for l in f.loops for layer in uv),
                history=tuple(ids[v] for v in bm.select_history if v in ids))


def seed(indices=ORDER, *, separate=False, shape=False):
    with view():
        if C.edit_object:
            assert bpy.ops.object.mode_set(mode='OBJECT') == OK
        bpy.ops.object.select_all(action='DESELECT')
        for previous in list(C.visible_objects):
            previous.hide_set(True)
        me = bpy.data.meshes.new('Ordered')
        points = list(POINTS)
        if separate:
            points[5] = (-.75, -1.5, 0.)
        me.from_pydata(points, [], [(4, 5, 6)] if separate else FACES)
        me.update()
        for label in ('Primary', 'Lightmap'):
            me.uv_layers.new(name=label)
        me.uv_layers.active_index = 1
        obj = bpy.data.objects.new('Ordered', me)
        C.collection.objects.link(obj)
        obj.scale = (2., 1., 1.)
        obj.select_set(True)
        C.view_layer.objects.active = obj
        if shape:
            obj.shape_key_add(name='Basis')
            obj.shape_key_add(name='Pose')
        assert bpy.ops.object.mode_set(mode='EDIT') == OK
        C.tool_settings.mesh_select_mode = (True, False, False)
        assert bpy.ops.mesh.select_all(action='DESELECT') == OK
        bm = live()
        for i, layer in enumerate(bm.loops.layers.uv.values()):
            for face in bm.faces:
                for j, loop in enumerate(face.loops):
                    loop[layer].uv = (j + i * 2., i + j * .25)
                    loop[layer].pin_uv = j == 0
        next(iter(bm.edges)).seam = True
        bmesh.update_edit_mesh(me, destructive=False)
        rv = C.region_data
        rv.view_perspective = 'ORTHO'
        rv.view_rotation = (1., 0., 0., 0.)
        rv.view_distance = 9.
        rv.view_location = (0., 0., 0.)
        C.area.tag_redraw()
    yield from wait(8)
    with view():
        C.area.tag_redraw()
    yield from wait(4)
    with view():
        obj = C.edit_object
        if indices:
            pick_vertices(C, obj, indices)
            bm = live()
            ids = {v: i for i, v in enumerate(bm.verts)}
            order = tuple(ids[v] for v in picks.ordered_elements(C, obj, bm, domain='VERT'))
            assert order == indices, (order, indices)
        else:
            assert bpy.ops.mesh.select_all(action='SELECT') == OK
            assert not picks.ordered_elements(C, obj, live(), domain='VERT')
        assert bpy.ops.ed.undo_push(message='Before ordered vertices') == OK
        return state()


def popup(op, *, cancel=False, refuse=False, change=None, **kwargs):
    calls = []
    original = preview._draw

    def observe(reference):
        original(reference)
        overlay = reference()
        if overlay:
            calls.append(overlay.result)

    with view():
        xy = dict(x=C.region.x + C.region.width // 2, y=C.region.y + C.region.height // 2)
        C.window.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from wait(4)
    with patch.object(preview, '_draw', observe):
        with view():
            before = state()
            assert op('INVOKE_DEFAULT', True, **kwargs) == {'RUNNING_MODAL'}
            C.area.tag_redraw()
        yield from wait(8)
        with view():
            assert calls and state() == before, 'Preview missing or modified geometry'
            plan = calls[-1]
            record = (plan.message, len(plan.lines), len(plan.labels), len(plan.targets))
            REPORT['previews'].append(record)
            print('MODEL022_PREVIEW', ascii(record), flush=True)
            if change:
                change()
            expected = state()
            for value in ('PRESS', 'RELEASE'):
                C.window.event_simulate(type='ESC' if cancel else 'RET', value=value, **xy)
        yield from wait(10)
        calls.clear()
        with view():
            if cancel or refuse or change:
                assert state() == expected
            if refuse:
                assert plan.message and not plan.targets
            C.area.tag_redraw()
        yield from wait()
        assert not calls, 'Overlay was not removed'
        return plan


def verify(before, expected):
    with view():
        after = state()
    assert after != before
    assert all(after[key] == before[key] for key in before if key != 'points')
    for i, co in enumerate(after['points']):
        if i in expected:
            assert dist(co, expected[i]) < 2.e-6, (i, co, expected[i])
        else:
            assert co == before['points'][i]
    for step, wanted in (('undo', before), ('redo', after)):
        with view():
            assert getattr(bpy.ops.ed, step)() == OK
        yield from wait(9)
        with view():
            actual = state()
            assert wanted == actual, (step, [k for k in wanted if actual[k] != wanted[k]])


def arrange():
    for mode in ('EVEN', 'WORLD'):
        before = yield from seed()
        plan = yield from popup(bpy.ops.mesh.axismeld_arrange_vertices, spacing=mode)
        lengths = ([1.] * 3 if mode == 'EVEN' else
                   [dist((2 * POINTS[i][0], POINTS[i][1]), (2 * POINTS[j][0], POINTS[j][1]))
                    for i, j in zip(ORDER, ORDER[1:])])
        expected = {v: (-1 + 2 * sum(lengths[:i]) / sum(lengths), 0., 0.)
                    for i, v in enumerate(ORDER[1:-1], 1)}
        assert tuple(label for _, label in plan.labels) == ('1', '2', '3', '4')
        assert len(plan.targets) == 2
        for target, point in zip(plan.targets, expected.values()):
            assert dist(target, (2 * point[0], 0., 0.)) < 2.e-6
        yield from verify(before, expected)


def pairs():
    for mode, reverse, mapping in [('HALVES', False, {2: 0, 3: 1}), ('ALTERNATE', True, {3: 2, 1: 0})]:
        before = yield from seed(separate=True)
        plan = yield from popup(bpy.ops.mesh.axismeld_match_vertex_pairs, pairing=mode, reverse=reverse)
        assert len(plan.labels) == 4 and len(plan.targets) == 2 and len(plan.lines) == 4
        yield from verify(before, {i: POINTS[j] for i, j in mapping.items()})


def stale():
    def move():
        C.edit_object.location.x += .5
        C.view_layer.update()

    def pick_again():
        pick_vertices(C, C.edit_object, tuple(reversed(ORDER)))

    yield from seed()
    yield from popup(bpy.ops.mesh.axismeld_arrange_vertices, cancel=True)
    yield from popup(bpy.ops.mesh.axismeld_arrange_vertices, change=move)
    yield from seed(separate=True)
    yield from popup(bpy.ops.mesh.axismeld_match_vertex_pairs, change=pick_again)
    yield from seed(())
    yield from popup(bpy.ops.mesh.axismeld_arrange_vertices, refuse=True)


def protected():
    for indices in ((2, 3), (2, 5)):
        yield from seed(indices)
        yield from popup(bpy.ops.mesh.axismeld_match_vertex_pairs, refuse=True)
    yield from seed((2, 4, 5, 3))
    yield from popup(bpy.ops.mesh.axismeld_arrange_vertices, refuse=True)
    yield from seed(shape=True)
    with view():
        assert not bpy.ops.mesh.axismeld_match_vertex_pairs.poll()
        assert not bpy.ops.mesh.axismeld_arrange_vertices.poll()
    before = yield from seed()
    with view():
        bm = live()
        original = bmesh.update_edit_mesh
        calls = []

        def fail_once(*args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError('Injected refresh failure')
            return original(*args, **kwargs)

        with patch.object(bmesh, 'update_edit_mesh', fail_once):
            try:
                ordered_vertices._commit(C.edit_object.data, bm, {next(iter(bm.verts)): (.25, .25, 0.)})
            except RuntimeError:
                pass
        assert len(calls) == 2 and state() == before


def save():
    (ART / 'model022.json').write_text(json.dumps(REPORT, indent=2, ensure_ascii=False), encoding='utf8')


def suite():
    names = os.environ.get('AXISMELD_022_MODEL_CASES', ','.join(GROUPS)).split(',')
    assert names and set(names) <= set(GROUPS) and '--enable-event-simulate' in sys.argv
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not C.window_manager.windows[0].workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == OK
        yield from wait(24)
    for name in names:
        REPORT['current'] = name
        yield from dict(arrange=arrange, pairs=pairs, stale=stale, protected=protected)[name]()
        REPORT['completed'].append(name)
        save()
    print('AXISMELD_022_MODEL_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        REPORT['failure'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


steps = suite()
bpy.app.timers.register(tick, first_interval=1.)
