# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated GUI only. --enable-event-simulate, AXISMELD_TEST_ROOT and AXISMELD_TEST_ARTIFACTS."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from axismeld import soft_selection
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False


def wait(count):
    for _ in range(count):
        yield


def suite():
    ctx = bpy.context
    win = ctx.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(10)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(16)
    area, = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    with override():
        for other in ctx.visible_objects:
            other.hide_set(True)
        coords = [(x / 2, y / 2, 0) for y in range(-3, 4) for x in range(-3, 4)]
        mesh = bpy.data.meshes.new('Influence')
        mesh.from_pydata(coords, [], [(i, i + 1, i + 8, i + 7)
                                     for i in range(42) if i % 7 != 6])
        mesh.update()
        obj = bpy.data.objects.new('Influence', mesh)
        ctx.collection.objects.link(obj)
        ctx.view_layer.objects.active = obj
        obj.select_set(True)
        view = ctx.space_data
        view.show_gizmo = False
        view.overlay.show_floor = view.overlay.show_axis_x = view.overlay.show_axis_y = False
        view.overlay.show_cursor = False
        view.overlay.show_overlays = True
        view.shading.type = 'SOLID'
        view.shading.light = 'FLAT'
        view.shading.show_xray = False
        ctx.region_data.view_perspective = 'ORTHO'
        ctx.region_data.view_rotation = Quaternion((1, 0, 0, 0))
        ctx.region_data.view_location = (0, 0, 0)
        ctx.region_data.view_distance = 8
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        if tuple(ctx.tool_settings.mesh_select_mode) != (True, False, False):
            assert bpy.ops.mesh.select_mode(type='VERT') == {'FINISHED'}
        assert tuple(ctx.tool_settings.mesh_select_mode) == (True, False, False)
        ts = ctx.tool_settings
        ts.use_mesh_automerge = False
        ts.use_proportional_edit = False
        ts.use_proportional_connected = ts.use_proportional_projected = False
        ts.proportional_edit_falloff = 'LINEAR'
        ts.proportional_size = 1
        assert view.axismeld_soft_colors
    samples = {}

    def reset(indices, offsets=(), hidden=()):
        bm = bmesh.from_edit_mesh(mesh)
        bm.verts.ensure_lookup_table()
        for i, v in enumerate(bm.verts):
            v.hide_set(False)
            v.co = coords[i]
            v.select_set(i in indices)
        for i, dx in offsets:
            bm.verts[i].co.x += dx
        for i in hidden:
            bm.verts[i].hide_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(mesh, destructive=False)
        area.tag_redraw()

    def state():
        return [(tuple(v.co), v.select, v.hide) for v in bmesh.from_edit_mesh(mesh).verts]

    def shot(name):
        before = state()
        area.tag_redraw()
        yield from wait(10)
        with override():
            pts = [location_3d_to_region_2d(region, ctx.region_data, Vector(p)) for p, _, _ in before]
            samples[name] = [(region.x + p.x, region.y + p.y) for p in pts]
            assert view.axismeld_soft_colors_supported()
            assert bpy.ops.screen.screenshot(filepath=str(ART / (name + '.png'))) == {'FINISHED'}
        assert before == state()
        (ART / 'influence.json').write_text(json.dumps(samples))
        print('INFLUENCE', name, flush=True)

    # Grid center = 24. Vertex 32 is at (.5, .5). X and Y partners are 30 and 18.
    reset([32])
    yield from shot('plain')
    mesh.use_mirror_y = True
    yield from shot('local-y')
    mesh.use_mirror_y = False
    view.axismeld_world_mirror_axis = 'Y'
    yield from shot('world-y')
    view.axismeld_world_mirror_axis = 'X'
    yield from shot('world-x')
    reset([32], hidden=[30])
    yield from shot('hidden')
    reset([])
    yield from shot('empty')
    # Two possible X partners must not produce a misleading preview or move either candidate.
    reset([32], [(29, .5)])
    yield from shot('ambiguous')
    view.axismeld_world_mirror_axis = 'LOCAL'
    reset([24])
    ts.use_proportional_edit = True
    yield from shot('linear')
    ts.proportional_size = 1.5
    yield from shot('larger')
    ts.proportional_edit_falloff = 'SHARP'
    yield from shot('sharp')
    ts.proportional_edit_falloff = 'LINEAR'
    ts.proportional_size = 1
    ts.use_proportional_connected = True
    yield from shot('connected')
    ts.use_proportional_connected = False
    ts.use_proportional_projected = True
    yield from shot('projected')
    ts.use_proportional_projected = False
    ts.use_proportional_edit = False
    yield from shot('off')

    # Use real component selections. No transform or hover is needed for these previews.
    def component(mode, indices):
        with override():
            assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
            assert bpy.ops.mesh.select_mode(type=mode) == {'FINISHED'}
            bm = bmesh.from_edit_mesh(mesh)
            bm.verts.index_update()
            items = bm.edges if mode == 'EDGE' else bm.faces
            item, = (e for e in items if {v.index for v in e.verts} == indices)
            item.select_set(True)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(mesh, destructive=False)
            assert {v.index for v in bm.verts if v.select} == indices

    def toggle(enabled):
        with override():
            assert soft_selection.run(ctx, soft_selection.TOGGLE) == {'FINISHED'}
            assert ts.use_proportional_edit == enabled

    for mode, indices in [('EDGE', {24, 25}), ('FACE', {24, 25, 31, 32})]:
        component(mode, indices)
        yield from shot(mode + '-off')
        toggle(True)
        yield from shot(mode)
        toggle(False)
        yield from shot(mode + '-restored')
    with override():
        assert bpy.ops.mesh.select_mode(type='VERT') == {'FINISHED'}
    reset([26])
    toggle(True)
    yield from shot('reselected')
    reset([24])
    assert not view.axismeld_soft_ramp_enabled
    view.axismeld_soft_ramp_enabled = True
    ramp = view.axismeld_soft_ramp
    assert [(e.position, tuple(e.color)) for e in ramp.elements] == [
        (0, (1, 1, 0, 1)), (.5, (1, .5, 0, 1)), (1, (1, 0, 0, 1))]
    ramp.elements[1].color = (0, 0, 1, 1)
    toggle(False)
    toggle(True)
    yield from shot('custom-ramp')
    view.axismeld_reset_soft_profile(color=True)
    assert tuple(view.axismeld_soft_ramp.elements[1].color) == (1, .5, 0, 1)
    yield from shot('reset-ramp')
    view.axismeld_soft_ramp_enabled = False

    def event(key, value, x, y):
        win.event_simulate(type=key, value=value, x=x, y=y)
        yield from wait(5)

    def drag(name, tool='move', cancel=False):
        before = state()
        with override():
            assert bpy.ops.wm.tool_set_by_id(name='builtin.' + tool) == {'FINISHED'}
        yield from wait(8)
        with override():
            view.show_gizmo = view.show_gizmo_tool = True
            assert win.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.' + tool
            selected = [Vector(p) for p, active, _ in before if active]
            center = location_3d_to_region_2d(region, ctx.region_data, sum(selected, Vector()) / len(selected))
        yield from wait(8)
        # Empty-space drags intentionally box-select in this profile. Acquire a real
        # transform handle. The two unmatched test points differ in Y, so scale along Y.
        for radius in range(24, 155, 3):
            dx, dy = {'move': (radius, 0), 'scale': (0, radius), 'rotate': (radius, radius)}[tool]
            x, y = round(region.x + center.x + dx), round(region.y + center.y + dy)
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
            yield from wait(2)
            with override():
                if bpy.ops.transform.axismeld_axis_select.poll():
                    break
        else:
            raise AssertionError(('no axis handle', tool, center))
        yield from event('LEFTMOUSE', 'PRESS', x, y)
        yield from event('MOUSEMOVE', 'NOTHING', x + 15, y + 2)
        yield from event('MOUSEMOVE', 'NOTHING', x + 60, y + 24)
        modal = [op.bl_idname for op in win.modal_operators]
        print('DRAG', name, modal, flush=True)
        assert any(op.startswith('TRANSFORM_OT_') for op in modal), modal
        # During an active drag the gizmo is hidden by the transform system.
        yield from shot(name)
        during = state()
        if cancel:
            yield from event('ESC', 'PRESS', x + 60, y + 24)
            yield from event('ESC', 'RELEASE', x + 60, y + 24)
        yield from event('LEFTMOUSE', 'RELEASE', x + 60, y + 24)
        after = state()
        assert not win.modal_operators
        assert after == (before if cancel else during)
        assert all(a[1:] == b[1:] for a, b in zip(before, after))
        return [Vector(a[0]) - Vector(b[0]) for a, b in zip(during, before)]

    ts.use_proportional_edit = True
    delta = yield from drag('volume')
    assert delta[24].length > .01
    for i, p in enumerate(coords):
        expected = max(0, 1 - Vector(p).length)
        assert (delta[i] - delta[24] * expected).length < .0001, (i, delta[i], expected)
    (ART / 'influence-motion.json').write_text(json.dumps(
        [d.dot(delta[24]) / delta[24].length_squared for d in delta]))
    view.axismeld_world_mirror_axis = 'X'
    for soft in (False, True):
        ts.use_proportional_edit = soft
        ts.proportional_size = .2
        for tool in ('move', 'rotate', 'scale'):
            reset([32, 39], [(32, .1), (39, .1)])
            delta = yield from drag(f'unmatched-{tool}-{soft}', tool)
            assert {i for i, d in enumerate(delta) if d.length > .0001} == {32, 39}, delta
        reset([32, 39], [(39, .1)])
        delta = yield from drag('partial-' + str(soft))
        assert {i for i, d in enumerate(delta) if d.length > .0001} == {30, 32, 39}
        assert (Vector((-delta[32].x, delta[32].y, delta[32].z)) - delta[30]).length < .0001
    ts.use_proportional_edit = False
    reset([32], [(29, .5)])
    delta = yield from drag('ambiguous-move')
    assert {i for i, d in enumerate(delta) if d.length > .0001} == {32}
    reset([32])
    ts.use_proportional_edit = True
    ts.proportional_size = 1
    delta = yield from drag('mirror-volume', cancel=True)
    assert delta[32].length > .01 and (delta[33] - delta[32] * .5).length < .0001
    assert (Vector((-delta[33].x, delta[33].y, delta[33].z)) - delta[29]).length < .0001
    print('AXISMELD_INFLUENCE_PASS', flush=True)


steps = suite()


def timer():
    try:
        next(steps)
        return .01
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(timer, first_interval=1)
