# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check real UI paths for gestures, tool groups, native operation polls and normal tools."""
from pathlib import Path
import os
import sys
import traceback
import json

import bpy
from axismeld import application_menu, normal_corner_data as corners
from bl_ui import space_axismeld_menubar as bar, space_axismeld_application as app
from bl_ui.space_toolsystem_toolbar import VIEW3D_PT_tools_active as toolbar

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_menu_palette_events import ART, escape, find, gesture, shot, wait

assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert __debug__ and not bpy.app.online_access


def suite():
    ctx = bpy.context
    win = ctx.window
    view = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in view.regions if r.type == 'WINDOW')
    override = dict(window=win, area=view, region=region)
    assert win.workspace.get('axismeld_maya_layout')
    wm = ctx.window_manager
    wm.axismeld_viewport_menus = 'MODELING'
    yield from wait()

    def show(menu, name):
        with ctx.temp_override(**override):
            label = bar._MENU_NAMES.get(menu, menu)
            assert bpy.ops.wm.call_menu('INVOKE_DEFAULT', name=label) == {'INTERFACE'}
        yield from wait(10)
        return shot(win, name)

    with ctx.temp_override(**override):
        bindings = app._bindings(ctx)
        print('REGISTRY_GESTURES', dict(bindings), flush=True)
        assert bindings['context.component_hotbox'] and bindings['hotbox.open']
        assert bindings['view.orbit'] and bindings['time.virtual_slider']
        modes = {mode: app._tools(None, mode) for mode, _ in toolbar.tools_all() if mode}
        assert 'builtin.select_box' in modes['OBJECT'] and 'builtin.knife' in modes['EDIT_MESH']
        names = {mode: app._mode_name(mode) for mode in modes}
        assert len(set(names.values())) == len(modes)
        print('REGISTRY_TOOLS', [(k, names[k], len(v)) for k, v in modes.items()], flush=True)
        report = {}
        for key, topic in application_menu.TOPICS.items():
            source = app._source(ctx, topic)
            actions = app.directory().get(key, ())
            flags = {}
            if source:
                with app.runtime._override(source):
                    flags = {k: app._poll(k) for k in actions}
            report[key] = {'editor': source.area.ui_type if source and source.area else None,
                           'active': bool(source), 'commands': {k: flags.get(k) for k in actions}}
        (ART / 'native-availability.json').write_text(json.dumps(report, indent=2), encoding='utf8')
        assert report['mesh']['commands']['mesh.select_all'] is False
        assert report['compositor']['active'] is False
        assert 'builtin.select_box' in app._tools(ctx, 'OBJECT')
        object_stamp = app._stamp(app.runtime.resolve_source(ctx))
        assert bpy.ops.wm.axismeld_application_tool(key='builtin.knife', mode='EDIT_MESH',
                                                stamp=object_stamp) == {'CANCELLED'}
        center = (region.x + region.width // 2, region.y + region.height // 2)
    yield from gesture(win, center, click=False)
    screen = yield from show('application.gestures', 'gestures')
    find(screen, 'Component Menu')
    yield from escape(win)
    screen = yield from show('AXISMELD_MT_application_tools', 'tools')
    pos = find(screen, names['OBJECT'])
    yield from gesture(win, pos, click=False)
    yield from wait(10)
    screen = shot(win, 'object-tools')
    find(screen, 'Move')
    yield from escape(win)
    yield from escape(win)
    for menu in ('modeling.curves', 'modeling.surfaces', 'application.normals', 'application.normals.transfer'):
        yield from show(menu, menu)
        yield from escape(win)
    with ctx.temp_override(**override):
        obj = ctx.active_object
        assert obj.type == 'MESH' and not corners.read_normals(obj)[1]
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
    yield from wait(6)
    screen = yield from show('application.normals.fixed', 'fixed')
    pos = find(screen, '+X')
    yield from gesture(win, pos)
    values, selected = corners.read_normals(obj)
    assert len(selected) == 24 and all(v.x > .9999 for v in values.values())
    with ctx.temp_override(**override):
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    assert not corners.read_normals(ctx.active_object)[1]
    print('AXISMELD_APPLICATION_DETAILS_PASS', flush=True)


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


bpy.app.timers.register(tick, first_interval=1.1)
