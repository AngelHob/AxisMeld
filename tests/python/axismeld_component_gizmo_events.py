# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated GUI only. --enable-event-simulate, AXISMELD_TEST_ROOT and AXISMELD_TEST_ARTIFACTS."""
import json
import os
from pathlib import Path
import sys
from time import perf_counter
import traceback

import bmesh
import bpy

from axismeld import transform_components as components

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
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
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
    point = dict(x=region.x + region.width // 2, y=region.y + region.height // 2)

    def override():
        return ctx.temp_override(area=area, region=region, window=win)

    point['x'] += region.width // 4
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', **point)
    with override():
        for ob in ctx.visible_objects:
            ob.hide_set(True)
        bpy.ops.mesh.primitive_cylinder_add(vertices=12)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.wm.tool_set_by_id(name='builtin.move')
        ctx.region_data.view_distance = 5
        obj = ctx.edit_object
        slots = ctx.scene.transform_orientation_slots
        slots[0].type = 'LOCAL'
        slots[1].type = 'VIEW'
        view = ctx.space_data
    yield from wait(10)
    rows = []

    def state():
        return (tuple((slot.type, slot.use) for slot in slots), view.show_gizmo, view.show_gizmo_tool,
                view.show_gizmo_context, view.show_gizmo_object_translate, view.overlay.show_face_normals,
                view.overlay.use_normals_constant_screen_size, view.overlay.normals_constant_screen_size)

    before = state()
    for indices, key in (((0,), 'ESC'), ((3,), 'ESC'), ((0, 6), 'RET')):
        with override():
            bpy.ops.mesh.select_all(action='DESELECT')
            bm = bmesh.from_edit_mesh(obj.data)
            sides = [face for face in bm.faces if len(face.verts) == 4]
            expected = {v: v.co.copy() for v in bm.verts}
            for index in indices:
                face = sides[index]
                face.select_set(True)
                if key == 'RET':
                    for v in face.verts:
                        expected[v] += face.normal * .25
            bm.faces.active = sides[indices[0]]
            bmesh.update_edit_mesh(obj.data, destructive=False)
        yield from wait(8)
        with override():
            components._LAST[2] = dict(components._DEFAULTS, z=.25)
            result = bpy.ops.transform.axismeld_transform_components('INVOKE_DEFAULT')
            assert result == {'RUNNING_MODAL'}, result
        yield from wait(12)
        if len(indices) == 1:
            assert slots[1].type == 'NORMAL' and view.show_gizmo_tool, state()
        else:
            assert not view.show_gizmo_tool and view.overlay.show_face_normals, state()
        rows.append(dict(indices=indices, during=state(), normal=tuple(sides[indices[0]].normal)))
        with override():
            path = ART / ('component-' + '-'.join(map(str, indices)) + '.png')
            bpy.ops.screen.screenshot(filepath=str(path))
        win.event_simulate(type=key, value='PRESS', **point)
        win.event_simulate(type=key, value='RELEASE', **point)
        yield from wait(15)
        assert state() == before and not components._overrides, (state(), before)
        for v, co in expected.items():
            assert (v.co - co).length < 1e-5, (indices, v.co, co)
    (ART / 'component-gizmo.json').write_text(json.dumps(rows, indent=2), encoding='utf8')
    print('AXISMELD_COMPONENT_GIZMO_PASS', flush=True)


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
