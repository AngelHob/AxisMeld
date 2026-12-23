# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check toolkit tabs, native folding and CAD mode transitions on the private desktop."""
import os
from pathlib import Path
import sys
import traceback

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_menu_palette_events import find, gesture, shot, wait

from axismeld import normal_toolkit
from bl_ui import space_axismeld_cad as cad
from bl_ui import space_axismeld_dock as dock

assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.online_access and __debug__


def suite():
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    ctx = bpy.context
    win = ctx.window
    view = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    space = view.spaces.active
    region = next(r for r in view.regions if r.type == 'WINDOW')
    panel = dock._sidebar(view)
    assert win.workspace.get('axismeld_maya_layout')
    assert not hasattr(bpy.types, 'VIEW3D_PT_axismeld_mode_tools')
    assert ctx.mode == 'OBJECT' and ctx.active_object.type == 'MESH'
    mesh = ctx.active_object.data
    shape = (len(mesh.vertices), len(mesh.edges), len(mesh.polygons))
    expected = {row[0] for row in normal_toolkit.GROUPS}
    assert len(expected) == 8
    seen = set()
    draw = normal_toolkit.draw

    def observe(layout, context, key):
        draw(layout, context, key)
        if context.area == view and context.region == panel:
            seen.add(key)

    def override():
        return ctx.temp_override(window=win, area=view, region=region)

    def switch(enabled):
        with override():
            assert bpy.ops.curve.axismeld_cad_mode(enable=enabled, source=cad._source(ctx)) == {'FINISHED'}
            assert cad.active(ctx) == enabled and dock.nurbs_available()
        yield from wait(12)

    def check(name, page, enabled):
        with override():
            assert cad.active(ctx) == enabled
            assert dock.VIEW3D_PT_axismeld_modeling.poll(ctx) != enabled
            assert dock.VIEW3D_PT_axismeld_normals.poll(ctx) != enabled
            if dock.nurbs_available() and not enabled:
                assert not bpy.types.VIEW3D_PT_nproto_curves.poll(ctx)
                assert not dock._show(win, view, dock.NURBS_PAGE)
            if enabled:
                assert not dock._show(win, view, dock.NORMAL_PAGE)
            assert not dock._pending, dock._pending
        assert panel.active_panel_category == page, (name, panel.active_panel_category, page)
        return shot(win, name)

    space.show_region_ui = True
    yield from wait(16)
    panel.active_panel_category = dock._MODELING
    yield from wait()
    check('modeling', dock._MODELING, False)
    yield from switch(True)
    check('cad', dock.NURBS_PAGE, True)
    yield from switch(False)
    check('returned', dock._MODELING, False)
    panel.active_panel_category = 'View'
    yield from switch(True)
    check('view', 'View', True)
    panel.active_panel_category = dock.NURBS_PAGE
    yield from wait()
    with override():
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    yield from wait(12)
    check('edit', dock._MODELING, False)
    normal_toolkit.draw = observe
    try:
        point = panel.x + panel.width - 10, panel.y + panel.height // 2
        yield from gesture(win, point, click=False)
        for key, value in (('LEFT_CTRL', 'PRESS'), ('TAB', 'PRESS'), ('TAB', 'RELEASE'), ('LEFT_CTRL', 'RELEASE')):
            win.event_simulate(type=key, value=value, ctrl=key == 'TAB' or value == 'PRESS', x=point[0], y=point[1])
            yield from wait(2)
        yield from wait(12)
        screen = check('normals', dock.NORMAL_PAGE, False)
        assert seen == expected, seen
        top = panel.y + panel.height
        point = find(screen[top-66:top, panel.x:panel.x+panel.width], 'Selection Tools', panel.x, top-66)
        yield from gesture(win, point)
        seen.clear()
        view.tag_redraw()
        yield from wait()
        check('folded', dock.NORMAL_PAGE, False)
        assert seen == expected - {'selection'}, (point, seen)
        yield from gesture(win, point)
        assert seen == expected, seen
    finally:
        normal_toolkit.draw = draw
    with override():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    yield from wait()
    space.show_region_ui = False
    yield from wait(15)
    for enabled in (True, False):
        yield from switch(enabled)
        assert not space.show_region_ui
    assert ctx.active_object.data == mesh and shape == (len(mesh.vertices), len(mesh.edges), len(mesh.polygons))
    print('AXISMELD_TOOLKIT_PAGES_PASS', flush=True)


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
