# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Desktop menu smoke. Never invoke the inventory indiscriminately."""
import os
from pathlib import Path
import sys
import traceback

import bpy
from axismeld import application_menu
from bl_ui import space_axismeld_menubar as bar, space_axismeld_application as app

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_menu_palette_events import escape, find, gesture, shot, wait

assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert __debug__ and not bpy.app.online_access


def suite():
    ctx = bpy.context
    win = ctx.window
    view = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in view.regions if r.type == 'WINDOW')
    override = dict(window=win, area=view, region=region)
    wm = ctx.window_manager
    orig = (win.scene, win.workspace, tuple(win.scene.objects), tuple(win.screen.areas), ctx.active_object)
    assert win.workspace.get('axismeld_maya_layout')
    for name, expected in [('RIGGING', 'Drivers'), ('ANIMATION', 'Drawing'), ('FX', 'Cache'),
                           ('RENDERING', 'Compositing'), ('MODELING', 'Surfaces')]:
        wm.axismeld_viewport_menus = name
        yield from wait()
        screen = shot(win, name.lower())
        bottom = win.height - 34
        find(screen[bottom:], expected)
        assert (win.scene, win.workspace, tuple(win.scene.objects), tuple(win.screen.areas), ctx.active_object) == orig
        print('DESKTOP_SET', name, flush=True)
    pos = find(screen[bottom:], 'Edit Mesh', bottom=bottom)
    yield from gesture(win, pos)
    screen = shot(win, 'edit-mesh')
    point = find(screen, 'Mesh Operations')
    yield from gesture(win, point, click=False)
    yield from wait(12)
    screen = shot(win, 'mesh-level2')
    label = app._entries('mesh')[0][0][:23]
    page = find(screen[:, point[0]:], label, left=point[0])
    yield from gesture(win, page, click=False)
    yield from wait(12)
    screen = shot(win, 'mesh-level3')
    find(screen, app._entries('mesh')[2][0])
    for _ in range(3):
        yield from escape(win)

    # Only use a reversible operation on a disposable cube. No native file,
    # network or add-on operation executes during the coverage test.
    call = bpy.ops.wm.axismeld_application_native
    with ctx.temp_override(**override):
        assert ctx.mode == 'OBJECT'
        topic = application_menu.TOPICS['mesh']
        stamp = app._stamp(app._source(ctx, topic))
        assert stamp and app._source(ctx, application_menu.TOPICS['compositor']) is None
        assert call(topic='mesh', key='mesh.select_all', stamp=stamp) == {'CANCELLED'}
        assert call(topic='mesh', key='object.delete', stamp=stamp) == {'CANCELLED'}
        assert call(topic='mesh', key='wm.quit_blender', stamp=stamp) == {'CANCELLED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        mesh = ctx.edit_object.data
        assert not mesh.total_vert_sel
        assert call(topic='mesh', key='mesh.select_all', stamp=stamp + '1') == {'CANCELLED'}
        assert not mesh.total_vert_sel
        assert call(topic='mesh', key='mesh.select_all', stamp=stamp) == {'FINISHED'}
        assert mesh.total_vert_sel == 8
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    print('AXISMELD_APPLICATION_MENU_EVENTS_PASS', flush=True)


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


bpy.app.timers.register(tick, first_interval=1.2)
