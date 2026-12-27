# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Private desktop. Select individual groups with AXISMELD_018_QUAD_CASES."""

import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from bpy_extras.view3d_utils import region_2d_to_location_3d
from mathutils import Vector

from axismeld import quad_actions, quad_guard, quad_picking, quad_preview


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
OUT = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT)).resolve(strict=True)
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert '--enable-event-simulate' in sys.argv
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
C.preferences.edit.use_global_undo = True
OK = {'FINISHED'}
CASES = ('bridge', 'mixed', 'triangle', 'crossing', 'cancel', 'stale')
wanted = os.environ.get('AXISMELD_018_QUAD_CASES', ','.join(CASES)).split(',')
assert wanted and set(wanted) <= set(CASES) and len(set(wanted)) == len(wanted)
report = dict(passed=False, requested=wanted, completed=[], remaining=wanted)
case = 'setup'


def note(stage, **values):
    with (OUT / 'events.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(case=case, stage=stage, **values)), file=stream)


def save():
    report['remaining'] = [name for name in wanted if name not in report['completed']]
    (OUT / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')


def fixture(region, center):
    if C.mode == 'EDIT_MESH':
        assert bpy.ops.object.mode_set(mode='OBJECT') == OK
    for ob in list(C.scene.objects):
        ob.select_set(False)
        ob.hide_set(True)
    points = [(-50, -50), (50, -50), (50, 50), (-50, 50)]
    faces, edges = [], []
    if case == 'bridge':
        points = [(-180, -40), (180, -40), (180, 40), (-180, 40),
                  (-180, -95), (180, -95), (180, 95), (-180, 95)]
        faces = [(4, 5, 1, 0), (3, 2, 6, 7)]
    elif case == 'mixed':
        # The first two dots lie to the left; the third completes the right-hand side.
        points = [(-180, -40), (180, -40), (65, 40), (-60, 10),
                  (-180, -95), (180, -95), (-65, 10)]
        faces = [(4, 5, 1, 0)]
    elif case == 'triangle':
        points = [(-48, -32), (48, -32), (0, 56)]
        points += [(3*x, 3*y) for x, y in points]
        faces = [(3, 4, 1, 0), (4, 5, 2, 1), (5, 3, 0, 2)]
    elif case == 'crossing':
        points.extend([(25, -175), (25, 175)])
        edges = [(4, 5)]
    elif case == 'stale':
        points.append((30, 40))
    coords = [region_2d_to_location_3d(region, C.region_data, (center[0]+x, center[1]+y), Vector())
              for x, y in points]
    mesh = bpy.data.meshes.new(case)
    mesh.from_pydata(coords, edges, faces)
    mesh.update()
    for suffix in ('old', 'active'):
        mesh.materials.append(bpy.data.materials.new(case + suffix))
    obj = bpy.data.objects.new(case, mesh)
    C.scene.collection.objects.link(obj)
    obj.select_set(True)
    C.view_layer.objects.active = obj
    obj.active_material_index = 1
    C.view_layer.update()
    assert bpy.ops.object.mode_set(mode='EDIT') == OK
    assert bpy.ops.wm.tool_set_by_id(name='builtin.axismeld_quad_draw') == OK
    tool = quad_guard.tool(C)
    assert tool
    props = tool.operator_properties('mesh.axismeld_quad_draw')
    props.fill_radius = round(100 / C.preferences.system.ui_scale)
    assert abs(props.fill_radius * C.preferences.system.ui_scale - 100) < 3
    assert not C.space_data.axismeld_quad_reference_count()
    C.area.tag_redraw()


def loop_key(ring):
    return min(ring[i:]+ring[:i] for i in range(len(ring)))


def snapshot():
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    bm.verts.index_update()
    return (tuple(tuple(v.co) for v in bm.verts),
            sorted(tuple(sorted(v.index for v in edge.verts)) for edge in bm.edges),
            sorted((loop_key(tuple(v.index for v in face.verts)), face.material_index) for face in bm.faces))


def run(win, region, center):
    fixture(region, center)
    yield from range(10)
    assert bpy.ops.ed.undo_push(message='Before Shift fill') == OK
    before = snapshot()
    candidates, previews = [], []
    reveal = False
    native_plan, native_show = quad_actions.plan, quad_preview.show
    native_visible = quad_picking.Picker.visible

    def visible(picker, v):
        # Deterministic visibility change only in the stale case. Do not
        # modify the active mesh, its fingerprint, or the actual fill plan.
        return (reveal or v.index != 4) and native_visible(picker, v)

    def trace(picker, pos, kind, radius, fill_radius):
        result = native_plan(picker, pos, kind, radius, fill_radius)
        if kind == 'FILL':
            ring = loop_key(tuple(v.index for v in result[1])) if result else ()
            candidates.append(ring)
            note('planned', ring=ring)
        return result

    def show(ctx, **visual):
        accepted = native_show(ctx, **visual)
        if accepted and visual.get('faces'):
            face, = visual['faces']
            ring = loop_key(tuple(before[0].index(tuple(co)) for co in face))
            previews.append((ring, visual.get('tri_fill')))
            note('preview', ring=ring, tri_fill=visual.get('tri_fill'))
        return accepted

    def event(key, value='PRESS', shift=True, offset=0):
        note('event', key=key, value=value, shift=shift)
        win.event_simulate(type=key, value=value, x=region.x+center[0]+offset, y=region.y+center[1], shift=shift)
        yield from range(6)

    quad_actions.plan, quad_preview.show = trace, show
    if case == 'stale':
        quad_picking.Picker.visible = visible
    try:
        yield from event('MOUSEMOVE', 'NOTHING', False, -8)
        yield from event('LEFT_SHIFT')
        yield from event('MOUSEMOVE', 'NOTHING')
        expected = tuple(range(3 if case == 'triangle' else 4))
        if case == 'crossing':
            assert candidates and not any(candidates) and not previews, (candidates, previews)
        else:
            assert previews and previews[-1] == (expected, case == 'triangle'), previews
        count = len(previews)
        yield from event('LEFTMOUSE')
        assert any(op.bl_idname == 'MESH_OT_axismeld_quad_draw' for op in win.modal_operators)
        assert snapshot() == before
        if case != 'crossing':
            assert len(previews) > count and previews[-1] == previews[count-1]
            assert bpy.ops.screen.screenshot(filepath=str(OUT / (case + '-preview.png'))) == OK
        else:
            assert not any(candidates) and not previews
        if case == 'cancel':
            yield from event('ESC')
            yield from event('ESC', 'RELEASE')
        before_release = len(candidates)
        reveal = True
        yield from event('LEFTMOUSE', 'RELEASE')
        assert not win.modal_operators
        if case == 'stale':
            assert len(candidates) > before_release, candidates
            other = candidates[before_release]
            assert len(other) == 4 and 4 in other and other != expected, candidates
        yield from event('LEFT_SHIFT', 'RELEASE', False)
        after = snapshot()
        note('after', faces=after[2], edges=after[1])
        if case in {'crossing', 'cancel', 'stale'}:
            assert after == before
            return
        assert after[0] == before[0] and after[2] == sorted(before[2] + [(expected, 1)]), after
        sides = {tuple(sorted((v, expected[i-1]))) for i, v in enumerate(expected)}
        assert after[1] == sorted(set(before[1]) | sides)
        assert bpy.ops.ed.undo() == OK
        yield from range(10)
        assert snapshot() == before
        assert bpy.ops.ed.redo() == OK
        yield from range(10)
        assert snapshot() == after
    finally:
        quad_actions.plan, quad_preview.show = native_plan, native_show
        quad_picking.Picker.visible = native_visible


def suite():
    global case
    win, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from range(12)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == OK
        yield from range(24)
    region = C.region
    assert region.width > 400 and region.height > 370
    rv = C.region_data
    rv.view_perspective = 'ORTHO'
    rv.view_location = (0., 0., 0.)
    rv.view_distance = 5.
    rv.view_rotation = (1., 0., 0., 0.)
    rv.update()
    yield from range(10)
    for case in wanted:
        note('start')
        yield from run(win, region, (region.width // 2, region.height // 2))
        note('pass')
        report['completed'].append(case)
        save()
    report['passed'] = True
    save()


def tick():
    try:
        win, = C.window_manager.windows
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
        with C.temp_override(window=win, area=area, region=area.axismeld_active_view_region):
            next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_018_QUAD_PASS', flush=True)
        bpy.ops.wm.quit_blender()
    except Exception:
        report['failed'] = case
        report['error'] = traceback.format_exc()
        note('failure', error=report['error'])
        save()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


steps = suite()
bpy.app.timers.register(tick, first_interval=1.)
