# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Start an isolated profile and route Ctrl-G to the native group. Capture the actual Outliner."""
import os
from pathlib import Path
import traceback

import bpy


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert not bpy.app.background and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
ctx = bpy.context
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False


def run():
    output = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
    assert output.is_relative_to(ROOT)
    win = ctx.window
    yield .6
    assert win.workspace.get('axismeld_maya_layout')
    assert not ctx.scene.objects and not ctx.scene.collection.children
    assert not ctx.scene.camera and not ctx.view_layer.objects.active
    area, = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    def event(key, value, **kw):
        win.event_simulate(type=key, value=value, x=region.x + region.width // 2,
                           y=region.y + region.height // 2, **kw)
        yield .09

    with override():
        assert bpy.ops.object.axismeld_m3_create(kind='LOCATOR') == {'FINISHED'}
        locator = ctx.active_object
        locator.name = 'Locator'
        locator.location = (-2.5, 0, 0)
        assert bpy.ops.object.axismeld_m3_create(kind='EMPTY_GROUP') == {'FINISHED'}
        empty = ctx.active_object
        empty.name = 'Empty Group'
        empty.location = (2.5, 0, 0)
        assert bpy.ops.mesh.primitive_cube_add(size=.55) == {'FINISHED'}
        cube = ctx.active_object
        ctx.region_data.view_perspective = 'ORTHO'
        ctx.region_data.view_rotation = (1, 0, 0, 0)
        ctx.region_data.view_distance = 10
        ctx.region_data.view_location = (0, 0, 0)
        overlay = ctx.space_data.overlay
        overlay.show_axis_x = overlay.show_axis_y = overlay.show_floor = overlay.show_cursor = False
        assert ctx.selected_objects == [cube]
        area.tag_redraw()
    yield .25
    yield from event('MOUSEMOVE', 'NOTHING')
    yield from event('LEFT_CTRL', 'PRESS', ctrl=True)
    yield from event('G', 'PRESS', ctrl=True)
    yield from event('G', 'RELEASE', ctrl=True)
    yield from event('LEFT_CTRL', 'RELEASE')
    yield .35
    with override():
        parent = ctx.active_object
        assert parent and parent.type == 'EMPTY' and parent.empty_display_type == 'GROUP', parent
        assert cube.parent == parent and empty.empty_display_type == 'GROUP'
        assert locator.empty_display_type == 'PLAIN_AXES'
        parent.name = 'With child'
        assert bpy.ops.wm.tool_set_by_id(name='builtin.move') == {'FINISHED'}
        assert bpy.types.UILayout.icon(parent) == bpy.types.UILayout.icon(empty)
        assert bpy.types.UILayout.icon(parent) != bpy.types.UILayout.icon(locator)
        print('Group/Locator icons', bpy.types.UILayout.icon(parent), bpy.types.UILayout.icon(locator))
        area.tag_redraw()
    yield .3
    with override():
        assert bpy.ops.screen.screenshot(filepath=str(output / 'groups.png')) == {'FINISHED'}
        assert not win.modal_operators
        print('AXISMELD_GROUP_EVENTS_PASS', flush=True)


steps = run()


def next_step():
    try:
        return next(steps)
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        os._exit(1)


bpy.app.timers.register(next_step, first_interval=.5)
