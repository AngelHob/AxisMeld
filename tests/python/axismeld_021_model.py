# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated, offline UI. AXISMELD_021_MODEL_CASES selects the new preview cases."""

import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

from axismeld import component_options_preview as preview, connect_options, edit_session, merge_options

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_015_keys import ART, view, wait
from axismeld_019_connect import seed, state, check_strip


C = bpy.context
OK = {'FINISHED'}
CASES = ('strip', 'vertex', 'merge', 'guards')
STRIP = dict(cuts=2, slide=.375, pinch=1.)
WELD = dict(threshold=.125, use_centroid=True)
report = dict(completed=[], previews=[])


def saved():
    return connect_options._vertex.values, connect_options._strip.values, merge_options._settings.values


def geometry():
    return sorted((obj.name, tuple(map(tuple, obj.matrix_world)),
                   tuple((tuple(v.co), v.select) for v in bmesh.from_edit_mesh(obj.data).verts))
                  for obj in C.objects_in_mode_unique_data), state()


def weld_fixture(*, extra=False, protected=False):
    if C.edit_object:
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    for i in range(2 if extra else 1):
        mesh = bpy.data.meshes.new('WeldPreview')
        mesh.from_pydata([(0, 0, 0), (1. if i else .0625, 0, 0), (4, 0, 0), (.04, 0, 0)], [], [])
        mesh.update()
        obj = bpy.data.objects.new('WeldPreview', mesh)
        C.collection.objects.link(obj)
        obj.select_set(True)
        if not i:
            C.view_layer.objects.active = obj
            obj.location.x = 3
            obj.scale.x = 4
            if protected:
                obj.shape_key_add(name='Basis')
                obj.shape_key_add(name='Pose')
                obj.vertex_groups.new(name='Mask').add([0], .75, 'REPLACE')
                obj.vertex_groups.new(name='Distant').add([2], .5, 'REPLACE')
    assert bpy.ops.object.mode_set(mode='EDIT') == OK
    C.tool_settings.mesh_select_mode = (True, False, False)
    bpy.ops.mesh.select_all(action='SELECT')
    for obj in C.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bm.verts[3].select_set(False)
        bmesh.update_edit_mesh(obj.data, destructive=False)
    C.view_layer.update()
    assert bpy.ops.ed.undo_push(message='Before weld preview') == OK
    return geometry()


def popup(operator, *, cancel=False, change=None, blocked=False, **kwargs):
    calls = []
    original = preview._draw

    def observe(reference):
        overlay = reference()
        previous = (overlay.lines, overlay.points, overlay.targets)
        original(reference)
        current = (overlay.lines, overlay.points, overlay.targets)
        assert all(old is None or old is new for old, new in zip(previous, current))
        calls.append(overlay.result)

    with view():
        pos = dict(x=C.region.x + C.region.width // 2, y=C.region.y + C.region.height // 2)
        C.window.event_simulate(type='MOUSEMOVE', value='NOTHING', **pos)
    yield from wait(4)
    preview._draw = observe
    try:
        with view():
            before, previous = geometry(), saved()
            assert operator('INVOKE_DEFAULT', True, **kwargs) == {'RUNNING_MODAL'}
            C.area.tag_redraw()
        yield from wait(8)
        with view():
            assert calls and geometry() == before and saved() == previous
            result = calls[-1]
            report['previews'].append([result.message, len(result.lines), len(result.points), len(result.targets)])
            print('MODEL021_PREVIEW', ascii(report['previews'][-1]), flush=True)
            if change:
                change()
            expected = geometry()
            for value in ('PRESS', 'RELEASE'):
                C.window.event_simulate(type='ESC' if cancel else 'RET', value=value, **pos)
        yield from wait(10)
        calls.clear()
        with view():
            if cancel or change or blocked:
                assert geometry() == expected and saved() == previous
            C.area.tag_redraw()
        yield from wait()
        assert not calls, 'Preview callback still active'
        return result
    finally:
        preview._draw = original


def undo(before):
    with view():
        after, values = geometry(), saved()
    assert after != before
    for step, expected in (('undo', before), ('redo', after)):
        with view():
            assert getattr(bpy.ops.ed, step)() == OK
        yield from wait(8)
        with view():
            assert geometry() == expected and saved() == values, step


def strip():
    with view():
        seed('EDGE', invalid=True)
        assert not C.space_data.axismeld_connect_preview(2, .375, 1.)
        seed('EDGE')
        before = geometry()
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        indices = [v.index for v in bm.verts]
        raw = C.space_data.axismeld_connect_preview(2, .375, 1.)
        assert len(raw) == 24 and [v.index for v in bm.verts] == indices
        assert sorted(raw[1::3]) == [.3125] * 4 + [.4375] * 4
        assert geometry() == before
    result = yield from popup(bpy.ops.mesh.axismeld_connect_options, **STRIP)
    assert len(result.lines) == 8, result
    with view():
        check_strip(state(), (.3125, .4375))
        assert connect_options._strip.values == STRIP
    yield from undo(before)
    with view():
        seed('FACE')
    result = yield from popup(bpy.ops.mesh.axismeld_connect_options, cancel=True, cuts=3, slide=.5, pinch=0.)
    assert len(result.lines) == 12
    assert sorted(v.y for v in result.lines) == [.25] * 4 + [.5] * 4 + [.75] * 4


def vertex():
    with view():
        seed('VERT', cross=True)
        assert not C.space_data.axismeld_connect_preview(2, .5, 0.)
    result = yield from popup(bpy.ops.mesh.axismeld_connect_options, cancel=True, method='PATH')
    assert not result.lines and len(result.points) == 2
    with view():
        seed('VERT')
        before = geometry()
    result = yield from popup(bpy.ops.mesh.axismeld_connect_options, method='PAIRS')
    assert tuple(map(tuple, result.lines)) == ((0., 0., 0.), (1., 1., 0.))
    with view():
        assert len(state()['edges']) == 8
    yield from undo(before)


def merge():
    with view():
        before = weld_fixture(extra=True)
    result = yield from popup(bpy.ops.mesh.axismeld_merge_options, cancel=True, threshold=.125, use_centroid=False)
    assert len(result.points) == 2 and len(result.targets) == 1 and result.targets[0].x == 3.
    result = yield from popup(bpy.ops.mesh.axismeld_merge_options, **WELD)
    assert sorted(p.x for p in result.points) == [3., 3.25] and [p.x for p in result.targets] == [3.125]
    with view():
        points = [v.co.x for v in bmesh.from_edit_mesh(C.object.data).verts]
        assert len(points) == 3 and .03125 in points
        assert merge_options._settings.values == WELD
    yield from undo(before)
    result = yield from popup(bpy.ops.mesh.axismeld_merge_options, blocked=True, threshold=.25)
    assert result.message and not result.points and not result.targets


def guards():
    def move():
        C.edit_object.location.x += 1
        C.view_layer.update()

    def change_unselected():
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        next(v for v in bm.verts if not v.select).co.y += 1
        bmesh.update_edit_mesh(C.edit_object.data, destructive=False)

    def lock_key():
        C.edit_object.data.shape_keys.key_blocks['Pose'].lock_shape = True

    with view():
        seed('EDGE')
    yield from popup(bpy.ops.mesh.axismeld_connect_options, change=move, **STRIP)
    with view():
        weld_fixture()
    yield from popup(bpy.ops.mesh.axismeld_merge_options, change=change_unselected, **WELD)
    with view():
        weld_fixture(protected=True)
        assert not edit_session.protection(C)
    yield from popup(bpy.ops.mesh.axismeld_merge_options, change=lock_key, **WELD)
    with view():
        assert edit_session.protection(C)
        C.edit_object.data.shape_keys.key_blocks['Pose'].lock_shape = False
        C.edit_object.vertex_groups['Mask'].lock_weight = True
        assert edit_session.protection(C)
    result = yield from popup(bpy.ops.mesh.axismeld_merge_options, blocked=True, **WELD)
    assert result.message and not result.points and not result.targets
    with view():
        C.edit_object.vertex_groups['Mask'].lock_weight = False
        C.edit_object.vertex_groups['Distant'].lock_weight = True
        assert not merge_options.problem(C, WELD['threshold'])
    result = yield from popup(bpy.ops.mesh.axismeld_merge_options, **WELD)
    assert len(result.points) == 2 and len(result.targets) == 1
    with view():
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        assert len(bm.verts) == 3
        far = next(v for v in bm.verts if v.co.x == 4.)
        assert far[bm.verts.layers.deform.active][C.edit_object.vertex_groups['Distant'].index] == .5


def save():
    (ART / 'model021.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf8')


def suite():
    names = os.environ.get('AXISMELD_021_MODEL_CASES', ','.join(CASES)).split(',')
    assert names and set(names) <= set(CASES) and '--enable-event-simulate' in sys.argv
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not C.window_manager.windows[0].workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == OK
        yield from wait(24)
    for name in names:
        report['current'] = name
        yield from dict(strip=strip, vertex=vertex, merge=merge, guards=guards)[name]()
        report['completed'].append(name)
        save()
    print('AXISMELD_021_MODEL_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        report['failure'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


steps = suite()
bpy.app.timers.register(tick, first_interval=1.)
