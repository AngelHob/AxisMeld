# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the factory layouts in one private window without building a simulation."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy
from axismeld import application_fx as fx, hotbox_runtime
from bl_ui import space_axismeld_workspaces as ws

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_menu_palette_events import shot, wait

assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.online_access and __debug__


def suite():
    ctx = bpy.context
    win = ctx.window
    assert win.workspace.get('axismeld_maya_layout')
    assert ctx.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    assert len(ws.PRESETS) == 18

    def view():
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        return ctx.temp_override(window=win, area=area, region=region)

    def state():
        return (win.scene.session_uid, win.scene.frame_current,
                tuple((o.session_uid, tuple(m.type for m in o.modifiers)) for o in win.scene.objects),
                len(bpy.data.node_groups), len(bpy.data.actions))

    def presets(rows):
        return [ws.WORKSPACE_ROWS[r['id']][1] for r in rows
                if ws.WORKSPACE_ROWS.get(r['id'], ('',))[0] == 'PRESET']

    def pages(screen):
        return sorted((s['type'], *(s.get(field, False) for field in
                       ('clip_mask', 'grease_pencil', 'image_paint', 'physics_page')))
                      for area in screen['areas'] for s in area['spaces'])

    with view():
        top = ws.window_items(ws.bar._NODES[ws.WORKSPACE_MENU]['children'])
        menus = json.loads(hotbox_runtime.snapshot(ctx))['menus']
        windows = next(m for g in menus for m in g['children'] if m['id'] == 'common.windows')
        rows = next(m for m in windows['children'] if m['id'] == ws.WORKSPACE_MENU)['children']
        assert presets(top) == list(ws.PRESETS) == presets(rows), (presets(top), presets(rows))
        cube = next(o for o in win.scene.objects if o.type == 'MESH')
        bpy.ops.object.select_all(action='DESELECT')
        win.view_layer.objects.active = cube
        cube.select_set(True)
    initial = state()
    for key in ws.PRESETS:
        with view():
            assert bpy.ops.workspace.axismeld_workspace_profile('EXEC_DEFAULT', False, action='PRESET',
                                                       target=key) == {'FINISHED'}, key
        yield from wait(12)
        for _ in range(60):
            if not ws._pending:
                break
            yield
        assert not ws._pending and ws._checked_preset(ctx) == key, (key, win.workspace.name)
        with view():
            data = ws._capture(ctx, win)
            actual = data['main']
            target = ws.preset(key, actual['width'], actual['height'], ctx.preferences.system.ui_scale)
            print('PRESET_014', key, data['menu'], data['shelf'], pages(actual), flush=True)
            if key != 'GENERAL':
                assert (data['menu'], data['shelf']) == (target['menu'], target['shelf'])
                assert pages(actual) == pages(target['main']), (key, pages(actual), pages(target['main']))
            if key in {'ANIMATION_2D', 'FULL_CANVAS_2D', 'STORYBOARDING'}:
                assert ctx.space_data.region_3d.view_perspective == 'ORTHO'
                viewport = next(a['spaces'][0] for a in actual['areas'] if a['spaces'][0]['type'] == 'VIEW_3D')
                assert viewport['views'][0]['axis'] == 1
            if key == 'MODELING':
                assert not any(a.ui_type == 'TIMELINE' for a in win.screen.areas)
                assert len({a.y for a in win.screen.areas}) == 1
                assert not win.workspace.get('axismeld_hidden_bars', 0)
            assert state() == initial
        shot(win, key)
        if key == 'FX':
            with view():
                area = next(a for a in win.screen.areas if a.type == 'PROPERTIES')
                space = area.spaces.active
                assert space.context == 'PHYSICS', space.context
                stamp, reason = fx.capture(ctx, 'fx.cloth')
                assert stamp, reason
                cube.select_set(False)
                op = bpy.ops.wm.axismeld_application_fx
                assert op(key='fx.cloth', stamp=stamp) == {'CANCELLED'}
                cube.select_set(True)
                assert op(key='fx.cloth', stamp=stamp) == {'FINISHED'}
                assert space.context == 'PHYSICS' and space.search_filter
            yield from wait(10)
            shot(win, 'FX-cloth')
            with view():
                for action, tab in (('fx.rigid_world', 'SCENE'), ('fx.particles', 'PARTICLES'),
                                    ('fx.physics', 'PHYSICS')):
                    stamp, reason = fx.capture(ctx, action)
                    assert stamp and op(key=action, stamp=stamp) == {'FINISHED'}, (action, reason)
                    assert space.context == tab
                assert not space.search_filter and state() == initial
    print('AXISMELD_WORKSPACE_014_PASS', flush=True)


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
