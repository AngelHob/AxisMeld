# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Click the N sidebar in a live Vertex Face pick and verify shared-corner independence."""
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_menu_palette_events import find, gesture, shot, wait
from axismeld import face_corners, normal_toolkit
from bl_ui import space_axismeld_dock as dock

assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.online_access and __debug__


def suite():
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    ctx = bpy.context
    win = ctx.window
    view = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in view.regions if r.type == 'WINDOW')
    panel = dock._sidebar(view)
    assert win.workspace.get('axismeld_maya_layout')

    def override():
        return ctx.temp_override(window=win, area=view, region=region)

    def click(name, label):
        image = shot(win, name)
        part = image[panel.y:panel.y + panel.height, panel.x:panel.x + panel.width]
        yield from gesture(win, find(part, label, panel.x, panel.y))

    with override():
        color = ctx.active_object.data.color_attributes.new('Live pick', 'FLOAT_COLOR', 'CORNER')
        color.data[0].color = (.25, .5, .75, 1)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        assert dock._show(win, view, dock.NORMAL_PAGE)
    yield from wait(16)
    assert panel.active_panel_category == dock.NORMAL_PAGE
    with override():
        obj = ctx.edit_object
        values, locks = normal_toolkit.read_normals(obj)
        assert not locks
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.index_update()
        first, second = list(next(iter(bm.verts)).link_loops)[:2]
        a, b = [(l.face.index, list(l.face.loops).index(l)) for l in (first, second)]
        away = (first.vert.co - first.face.calc_center_median()).normalized()
        toward = (second.face.calc_center_median() - second.vert.co).normalized()
        assert a[0] != b[0]
        assert face_corners.set_loops(ctx, {a})
    yield from wait()
    yield from click('lock-first', 'Lock Away from Face')
    with override():
        assert face_corners.selected_loops(ctx) == {a}
        normals, locks = normal_toolkit.read_normals(ctx.edit_object)
        assert locks == {a} and normals[a].dot(away) > .99999
        assert all(normals[k] == v for k, v in values.items() if k != a)
        assert face_corners.set_loops(ctx, {b})
    yield from wait()
    yield from click('lock-second', 'Lock Toward Face')
    with override():
        assert face_corners.selected_loops(ctx) == {b}
        normals, locks = normal_toolkit.read_normals(ctx.edit_object)
        assert locks == {a, b} and normals[b].dot(toward) > .99999 and normals[a].dot(away) > .99999
        assert all(normals[k] == v for k, v in values.items() if k not in {a, b})
    yield from click('release-second', 'Unlock Normals')
    with override():
        assert face_corners.selected_loops(ctx) == {b}
        normals, locks = normal_toolkit.read_normals(ctx.edit_object)
        assert locks == {a} and normals[b] == values[b] and normals[a].dot(away) > .99999
    x, y = region.x + region.width // 2, region.y + region.height // 2
    for key, value in (('MOUSEMOVE', 'NOTHING'), ('ESC', 'PRESS'), ('ESC', 'RELEASE')):
        win.event_simulate(type=key, value=value, x=x, y=y)
        yield from wait(3)
    with override():
        assert face_corners.selected_loops(ctx) is None
        mesh = ctx.edit_object.data
        assert mesh.color_attributes.active_color.name == 'Live pick'
        bm = bmesh.from_edit_mesh(mesh)
        layer = bm.loops.layers.float_color['Live pick']
        assert tuple(next(iter(bm.faces)).loops[0][layer]) == (.25, .5, .75, 1)
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    with override():
        normals, locks = normal_toolkit.read_normals(ctx.edit_object)
        assert locks == {a, b} and normals[b].dot(toward) > .99999 and normals[a].dot(away) > .99999
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from wait()
    with override():
        normals, locks = normal_toolkit.read_normals(ctx.edit_object)
        assert locks == {a} and normals[b] == values[b] and normals[a].dot(away) > .99999
        for action, length in [('SMALL', .05), ('MEDIUM', .15), ('LARGE', .4), ('OFF', None)]:
            assert bpy.ops.mesh.axismeld_normal_toolkit(action=action) == {'FINISHED'}
            overlay = ctx.space_data.overlay
            assert overlay.show_split_normals == bool(length)
            if length:
                assert not overlay.use_normals_constant_screen_size
                assert abs(overlay.normals_length - length) < 1e-6
    print('AXISMELD_NORMAL_TOOLKIT_EVENTS_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
