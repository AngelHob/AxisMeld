# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open the application menus with real events and compare a saved command on a disposable scene."""
import os
from pathlib import Path
import sys
import traceback

import bpy
import runpy
from axismeld import cad_catalog, cad_runtime, modeling_adapter
from bl_ui import space_axismeld_menubar as bar, space_axismeld_cad as cad

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_menu_palette_events import escape, find, gesture, shot, wait

assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert __debug__ and not bpy.app.online_access


profile = runpy.run_path(str(Path(__file__).with_name('axismeld_nurbs_proto.py')))['_profile']


def join_confirmation(win, override):
    """A non-history join consumes its sources only after confirmation in this view."""
    ctx = bpy.context
    with ctx.temp_override(**override):
        bpy.ops.object.select_all(action='DESELECT')
        pair = [profile(bpy, 'JoinGuide', 9) for _ in range(2)]
        names = [o.name for o in pair]
        for p in pair[1].data.splines[0].points:
            p.co.x += 3
        for obj in pair:
            obj.select_set(True)
        ctx.view_layer.objects.active = pair[0]
        ctx.view_layer.update()
        settings = ctx.scene.nproto_settings
        previous = settings.construction_history
        settings.construction_history = False
    try:
        for decision in ('cancel', 'stale', 'accept'):
            yield from wait()
            start = shot(win, 'join-start-' + decision)
            bottom = win.height - 26
            yield from gesture(win, find(start[bottom:], 'Curves', bottom=bottom))
            yield from gesture(win, find(shot(win, 'join-curves-' + decision), 'Join Curves'))
            popup = shot(win, 'join-confirm-' + decision)
            find(popup, 'History is off.')
            if decision == 'cancel':
                yield from escape(win)
            else:
                if decision == 'stale':
                    pair[1].select_set(False)
                for value in ('PRESS', 'RELEASE'):
                    win.event_simulate(type='RET', value=value)
                yield from wait(10)
            if decision != 'accept':
                assert all(name in ctx.scene.objects for name in names)
                pair[1].select_set(True)
                assert ctx.view_layer.objects.active == pair[0]
            else:
                assert not any(name in ctx.scene.objects for name in names)
                result = ctx.view_layer.objects.active
                assert result.type == 'CURVE' and len(result.data.splines) == 1
                print('NURBS_JOIN_CONFIRMED', result.name, flush=True)
    finally:
        settings.construction_history = previous


def suite():
    ctx = bpy.context
    win = ctx.window
    assert win.workspace.get('axismeld_maya_layout') and not bpy.data.filepath
    view = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in view.regions if r.type == 'WINDOW')
    override = dict(window=win, area=view, region=region)
    ctx.window_manager.axismeld_viewport_menus = 'MODELING'
    assert 'application.cad' not in bar._APPLICATION_SETS['MODELING']
    original = bar.build_workspace_menubar()

    def rows(nodes):
        for row in nodes:
            yield row
            yield from rows(row.get('children', ()))

    for row in rows(original['menus']):
        if row.get('command') in cad_catalog.REPLACEMENTS.keys() | cad_catalog.RETIRED:
            assert bar._NODES[row['id']]['command'] == row['command']
    with ctx.temp_override(**override):
        bpy.ops.object.select_all(action='DESELECT')
        guides = [profile(bpy, 'Guide', y) for y in (0, 2)]
        for guide in guides:
            guide.select_set(True)
        ctx.view_layer.objects.active = guides[0]
        ctx.view_layer.update()
    yield from wait(12)
    start = shot(win, 'status')
    bottom = win.height - 26
    for label in ('Curves', 'Surfaces'):
        anchor = find(start[bottom:], label, bottom=bottom)
        yield from gesture(win, anchor)
        menu = shot(win, label.lower())
        if label == 'Curves':
            find(menu, 'Draw CV Curve')
            find(menu, 'Draw EP Curve')
            yield from escape(win)
        else:
            find(menu, 'Loft with Rails')
            find(menu, 'Solid Booleans')
            find(menu, 'Blender Surfaces')
    assert not cad_runtime.available(), 'menu drawing loaded the kernel'
    # Loft is the first row after the From Curves heading. Restrict to rows
    # above the next action, whose English caption starts with the same word.
    x, y = find(menu, 'Loft with Rails')
    pos = find(menu[y+12:bottom], 'Loft', bottom=y+12)
    assert abs(pos[0] - x) < 55 and 12 < pos[1] - y < 38
    yield from gesture(win, pos)
    yield from wait(10)
    shot(win, 'surface-result')
    with ctx.temp_override(**override):
        first = ctx.active_object
        assert cad.active(ctx) and first.type == 'MESH' and first.get('nproto_brep')
        assert all(ob.type == 'CURVE' for ob in guides)
        bpy.ops.object.select_all(action='DESELECT')
        extra = [profile(bpy, 'Saved', y) for y in (3, 5)]
        for guide in extra:
            guide.select_set(True)
        ctx.view_layer.objects.active = extra[0]
        ctx.view_layer.update()
        assert modeling_adapter.run(ctx, 'surface.loft_linear') == {'FINISHED'}
        second = ctx.active_object
        assert second != first and second.type == 'MESH' and second.get('nproto_brep')
        assert not [obj for obj in ctx.scene.objects if obj.type == 'SURFACE']
        print('NURBS_REAL_LOFT', first.name, second.name, flush=True)
    yield from wait()
    ctx.preferences.view.language = 'zh_HANS'
    ctx.preferences.view.use_translate_interface = True
    yield from wait(10)
    translated = shot(win, 'status-zh')
    for title, filename in (('曲线', 'curves-zh'), ('曲面', 'surfaces-zh')):
        yield from gesture(win, find(translated[bottom:], title, bottom=bottom))
        shot(win, filename)
        yield from escape(win)
    ctx.preferences.view.language = 'en_US'
    yield from join_confirmation(win, override)
    print('AXISMELD_NURBS_MENU_EVENTS_PASS', flush=True)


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
