# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Disposable GUI session with --enable-event-simulate and AXISMELD_TEST_ARTIFACTS."""
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from mathutils import Vector
from axismeld import face_corners as fc


def suite():
    ctx = bpy.context
    output = Path(os.environ['AXISMELD_TEST_ARTIFACTS'])
    win = ctx.window_manager.windows[0]
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    view = next(r for r in area.regions if r.type == 'WINDOW')
    center = (view.width // 2, view.height // 2)

    def override():
        return ctx.temp_override(window=win, area=area, region=view)

    def event(key, value, point, **mods):
        win.event_simulate(type=key, value=value, x=view.x + round(point[0]), y=view.y + round(point[1]), **mods)

    def tap(key, point=center, **mods):
        event('MOUSEMOVE', 'NOTHING', point)
        event(key, 'PRESS', point, **mods)
        event(key, 'RELEASE', point, **mods)
        yield .2

    def capture(name):
        with ctx.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(output / (name + '.png'))) == {'FINISHED'}

    def geometry():
        bm = bmesh.from_edit_mesh(cube.data)
        return (tuple(tuple(v.co) for v in bm.verts), tuple(tuple(v.index for v in f.verts) for f in bm.faces),
                tuple(tuple(e.select for e in seq) for seq in (bm.verts, bm.edges, bm.faces)))

    with override():
        assert bpy.ops.object.select_all(action='SELECT') == {'FINISHED'}
        assert bpy.ops.object.delete() == {'FINISHED'}
        bpy.ops.mesh.primitive_cube_add()
        cube = ctx.active_object
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='VERT')
        bpy.ops.mesh.select_all(action='DESELECT')
        ctx.space_data.overlay.show_overlays = True
        ctx.space_data.shading.type = 'SOLID'
        ctx.space_data.shading.show_xray = False
        ctx.region_data.view_location = (0, 0, 0)
        ctx.region_data.view_distance = 7
        ctx.region_data.view_rotation = Vector((5, -6, 5)).to_track_quat('Z', 'Y')
        ctx.region_data.view_perspective = 'PERSP'
        area.tag_redraw()
    event('MOUSEMOVE', 'NOTHING', center)
    yield .45
    initial = geometry()
    capture('vertex-face-source')
    with override():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        from axismeld import modeling_adapter
        assert modeling_adapter.available(ctx, fc.PICK)[0]
        assert not modeling_adapter.available(ctx, fc.CONVERT)[0]
        assert modeling_adapter.run(ctx, fc.PICK) == {'RUNNING_MODAL'}
    yield .4
    assert fc._session and ctx.mode == 'EDIT_MESH' and geometry() == initial
    capture('vertex-face-direct')
    yield from tap('ESC')
    assert fc._session is None and ctx.mode == 'OBJECT' and ctx.active_object == cube
    with override():
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    yield .3
    assert geometry() == initial
    capture('vertex-face-restored')
    with override():
        assert fc.selected_loops(ctx) is None
        assert not fc.set_loops(ctx, ((-1, 0),)) and fc._session is None
        assert not fc.set_loops(ctx, ((0, 10),)) and fc._session is None
        assert fc.set_loops(ctx, ((0, 1), (1, 0)))
        assert fc.selected_loops(ctx) == frozenset({(0, 1), (1, 0)})
        assert not fc.set_loops(ctx, ((0, 3), (25, 0)))
        assert fc.selected_loops(ctx) == frozenset({(0, 1), (1, 0)})
        assert fc.set_loops(ctx, ())
        assert fc.selected_loops(ctx) == frozenset()
    yield from tap('ESC')
    assert fc._session is None and geometry() == initial
    for key, count in (('ESC', 0), ('ONE', 1), ('TWO', 2), ('THREE', 1)):
        with override():
            assert bpy.ops.mesh.axismeld_face_corners('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
        yield .35
        s = fc._session
        assert s and not s.failed and len(s.visible) == 12, getattr(s, 'visible', None)
        vertex = next(i for i in range(8) if sum(k[1] == i for k in s.visible) == 3)
        keys = sorted(k for k in s.visible if k[1] == vertex)
        point = s.visible[keys[0]]
        assert len({tuple(round(v) for v in s.visible[k][:2]) for k in keys}) == 3
        yield from tap('LEFTMOUSE', point)
        assert s.selected == {keys[0]} and not s.failed
        if key == 'ESC':
            event('MOUSEMOVE', 'NOTHING', s.visible[keys[1]])
            yield .25
            assert s.hover == keys[1]
            capture('vertex-face-visible')
            yield from tap('LEFTMOUSE', s.visible[keys[1]], shift=True)
            assert s.selected == set(keys[:2])
            yield from tap('LEFTMOUSE', point, ctrl=True)
            assert s.selected == {keys[1]}
            with override():
                ctx.space_data.shading.show_xray = True
                area.tag_redraw()
            yield .45
            assert len(s.visible) == 24 and not s.failed
            capture('vertex-face-xray')
            with override():
                ctx.space_data.shading.show_xray = False
                area.tag_redraw()
            yield .45
            assert len(s.visible) == 12 and not s.failed
        yield from tap(key)
        assert fc._session is None
        after = geometry()
        assert initial[:2] == after[:2]
        if key == 'ESC':
            assert after == initial
        else:
            domain = ('ONE', 'TWO', 'THREE').index(key)
            assert sum(after[2][domain]) == count, after
    print('AXISMELD_VERTEX_FACE_EVENTS_PASS', flush=True)


# Suppress the first-launch popup before WM draws its first frame.
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        sys.stdout.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
