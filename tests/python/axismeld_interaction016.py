# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private factory window, en_US, 1600x950. CPU callbacks do not measure presentation."""
import json
import os
from pathlib import Path
import sys
from time import perf_counter
import traceback

import bpy
import gpu
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector
from bl_ui import space_axismeld_shelf as shelf

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_menu_palette_events import ART, find, pixels, shot, wait

ctx = bpy.context
assert __debug__ and bpy.app.factory_startup and not bpy.app.online_access and not bpy.data.filepath
modern = 'axismeld_maya_layout' in dir(bpy.ops.workspace)
legacy = getattr(bpy.ops, 'axismeld')
layout = bpy.ops.workspace.axismeld_maya_layout if modern else legacy.maya_layout
samples = {}


def suite():
    win = ctx.window
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(12)
    assert layout() == {'FINISHED'}
    yield from wait(24)
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    view = region.data
    space = area.spaces.active
    if win.view_layer.objects.active is None:
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0)) == {'FINISHED'}
        yield from wait(10)
    cube = win.view_layer.objects.active
    assert cube.type == 'MESH' and len(cube.data.vertices) == 8
    report = dict(size=[win.width, win.height], scale=ctx.preferences.system.ui_scale,
                  backend=gpu.platform.backend_type_get(), build=bpy.app.build_hash.decode(), samples=samples)

    def save():
        (ART/'interaction016.json').write_text(json.dumps(report, allow_nan=False, indent=2), 'utf8')

    def context():
        return ctx.temp_override(window=win, area=area, region=region)

    def send(point, kind='MOUSEMOVE', value='NOTHING'):
        win.event_simulate(type=kind, value=value, x=int(point[0]), y=int(point[1]))

    def stamp(stage, start, end):
        samples.setdefault(stage, []).append(round((end-start)*1000, 4))

    def click(point):
        send(point)
        yield from wait(5)
        send(point, 'LEFTMOUSE', 'PRESS')
        yield from wait(4)

    # Locate the actual buttons once, outside all timed sections.
    screen = shot(win, 'tabs')
    lo, hi = win.height-77, win.height-50
    buttons = {name: find(screen[lo:hi], name, bottom=lo)
               for name in ('Curves', 'Surfaces', 'Poly Modeling')}
    original = shelf.draw_items
    target = None
    frames = []

    def draw_items(layout, context, source):
        begin = perf_counter()
        result = original(layout, context, source)
        end = perf_counter()
        if target and not frames and shelf.active(context) == target:
            frames.append((begin, end))
        return result

    def await_frame(start, label):
        while not frames:
            assert perf_counter()-start < 3, (label, shelf.active(ctx), list(win.modal_operators))
            yield

    shelf.draw_items = draw_items
    try:
        for i in range(6):
            for name, point in buttons.items():
                yield from click(point)
                assert shelf.active(ctx) != name
                frames.clear()
                target = name
                start = perf_counter()
                send(point, 'LEFTMOUSE', 'RELEASE')
                yield from await_frame(start, name)
                target = None
                assert shelf.active(ctx) == name
                begin, end = frames[0]
                stamp('tab.'+name+'.release_layout', start, end)
                stamp('tab.'+name+'.items', begin, end)
                yield from wait(4)
    finally:
        shelf.draw_items = original
    save()
    selected = None

    def post():
        if (target and not frames and ctx.window == win and ctx.area == area and ctx.region == region
                and (selected is None or cube.select_get() == selected)):
            frames.append(perf_counter())

    handle = bpy.types.SpaceView3D.draw_handler_add(post, (), 'WINDOW', 'POST_PIXEL')
    try:
        send((region.x + region.width//2, region.y + region.height//2))
        yield from wait(10)
        for i in range(6):
            for action, axis in (('FRONT', (0,-1,0)), ('LEFT', (-1,0,0)), ('TOP', (0,0,1))):
                with context():
                    frames.clear()
                    target = 'view.'+action
                    op = bpy.ops.view3d.axismeld_view
                    start = perf_counter()
                    result = op('EXEC_DEFAULT', action=action)
                    returned = perf_counter()
                    assert result == {'FINISHED'}, (action, result)
                yield from await_frame(start, target)
                normal = view.view_rotation @ Vector((0,0,1))
                assert normal.dot(Vector(axis)) > .999 and view.view_perspective == 'ORTHO', (action, normal)
                stamp(target+'.call', start, returned)
                stamp(target+'.after_return', returned, frames[0])
                stamp(target+'.total', start, frames[0])
                target = None
                yield from wait(4)
        save()

        with context():
            space.show_gizmo = False
            space.axismeld_preselection = True
            space.overlay.show_overlays = True
            view.view_location = (0,0,0)
            view.view_distance = 7
            view.update()
            assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
            bpy.ops.object.select_all(action='DESELECT')
            area.tag_redraw()
        yield from wait(10)

        def point(x):
            q = location_3d_to_region_2d(region, view, Vector((x, .35, 1)))
            return region.x+round(q.x), region.y+round(q.y)

        inside, outside = point(.4), point(1.8)
        report['points'] = [inside, outside]
        send(outside)
        yield from wait(10)
        shot(win, 'outside')
        for i in range(6):
            for name, xy in [('hover.in', inside), ('hover.out', outside)]:
                selected = False
                target = name
                frames.clear()
                start = perf_counter()
                send(xy)
                yield from await_frame(start, name)
                stamp(name+'.draw', start, frames[0])
                target = None
                yield from wait(5)
                assert not cube.select_get() and not win.modal_operators
                if not i:
                    shot(win, name)
        # Restrict to the projected cube. This excludes status-line text and unrelated UI.
        q = location_3d_to_region_2d(region, view, Vector((-1, -1, 1)))
        p = location_3d_to_region_2d(region, view, Vector((1, 1, 1)))
        x0, x1 = region.x + round(q.x) - 8, region.x + round(p.x) + 8
        y0, y1 = region.y + round(q.y) - 8, region.y + round(p.y) + 8

        def crop(name):
            return pixels(ART / (name+'.png'))[y0:y1, x0:x1, :3].copy()

        outside_image = crop('outside')
        diff = {key: int((abs(crop(key)-outside_image).max(axis=2) > .05).sum())
                for key in ('hover.in', 'hover.out')}
        report['changed_pixels'] = diff
        save()
        assert diff['hover.in'] > diff['hover.out'] + 20, diff
        for i in range(6):
            for name, xy, expected in [('pick.hit', inside, True), ('pick.clear', outside, False)]:
                send(xy)
                yield from wait(5)
                selected = expected
                target = name
                frames.clear()
                start = perf_counter()
                send(xy, 'LEFTMOUSE', 'PRESS')
                send(xy, 'LEFTMOUSE', 'RELEASE')
                yield from await_frame(start, name)
                stamp(name+'.draw', start, frames[0])
                target = None
                yield from wait(6)
                assert cube.select_get() == expected and not win.modal_operators
        save()
    finally:
        bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
    print('AXISMELD_INTERACTION016_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .005
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.)
