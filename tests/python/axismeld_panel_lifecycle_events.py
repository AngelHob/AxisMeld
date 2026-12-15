# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One isolated GUI step of axismeld_panel_lifecycle.py."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
MODE = os.environ['AXISMELD_LIFECYCLE_MODE']
ACTION = os.environ['AXISMELD_LIFECYCLE_ACTION']
PRESET = os.environ['AXISMELD_LIFECYCLE_PRESET']
BLEND = ROOT.parent / (MODE + '.blend')
FOCUS = MODE in ('focus', 'focus-hidden')
assert MODE in ('focus', 'focus-hidden', 'normal', 'maximize')
assert ROOT.name == MODE + '-' + ACTION
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background
if ACTION == 'save':
    assert not bpy.data.filepath and not BLEND.exists()
else:
    assert Path(bpy.data.filepath).resolve() == BLEND

bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.view.show_tooltips = False


def settle(count=12):
    for _ in range(count):
        yield


def region(area, kind='WINDOW'):
    return next(r for r in area.regions if r.type == kind)


def view_state(area):
    space = area.spaces.active
    rv = space.region_3d
    ui = region(area, 'UI')
    # show_region_tool_header only tracks the user's preference. Check the
    # actual drawn region too, including immediately after reloading a file.
    return {
        'header': space.show_region_header,
        'tool_header_preference': space.show_region_tool_header,
        'tool_header_visible': region(area, 'TOOL_HEADER').height > 1,
        'toolbar': space.show_region_toolbar, 'sidebar': space.show_region_ui,
        'shelf': space.show_region_asset_shelf, 'gizmos': space.show_gizmo_navigate,
        'text': space.overlay.show_text, 'stats': space.overlay.show_stats,
        'ui_width': ui.width if space.show_region_ui else None,
        'tab': ui.active_panel_category if space.show_region_ui else None,
        'distance': rv.view_distance, 'lens': space.lens, 'perspective': rv.view_perspective,
        'rotation': [round(v, 5) for v in rv.view_rotation], 'location': list(rv.view_location),
    }


def suite():
    win = bpy.context.window
    wm = bpy.context.window_manager
    if wm.keyconfigs.active.name != PRESET:
        path = next(Path(p) / (PRESET + '.py') for p in bpy.utils.preset_paths('keyconfig')
                    if (Path(p) / (PRESET + '.py')).exists())
        assert bpy.utils.keyconfig_set(str(path))
    yield from settle(14)
    assert wm.keyconfigs.active.name == PRESET

    def views():
        # Maximize/restore swaps areas, so always look them up afresh.
        return sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)

    def override():
        area = views()[0]
        return bpy.context.temp_override(window=win, area=area, region=region(area))

    def snapshot(label):
        assert wm.keyconfigs.active.name == PRESET
        record = {
            'workspace': win.workspace.name, 'screen': win.screen.name, 'full': win.screen.show_fullscreen,
            'mode': bpy.context.mode, 'object': win.view_layer.objects.active.name,
            'marker': win.scene.get('Lifecycle'), 'objects': sorted(o.name for o in win.scene.objects),
            'areas': sorted([a.type, a.x, a.y, a.width, a.height] for a in win.screen.areas),
            'views': [view_state(area) for area in views()],
        }
        (ROOT / (label + '.json')).write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (label + '.png'))) == {'FINISHED'}
        print('STATE', label, record['screen'], record['full'], [v['tab'] for v in record['views']], flush=True)
        return record

    def chord():
        if PRESET == 'Blender':
            mods = ('ctrl', 'alt') if FOCUS else ('ctrl',)
        else:
            mods = ('ctrl',) if FOCUS else ('shift',)
        r = region(views()[0])
        point = dict(x=r.x + r.width // 2, y=r.y + r.height // 2)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **point)
        yield from settle(3)
        held = {}
        for mod in mods:
            held[mod] = True
            win.event_simulate(type='LEFT_' + mod.upper(), value='PRESS', **point, **held)
        win.event_simulate(type='SPACE', value='PRESS', **point, **held)
        yield from settle(4)
        win.event_simulate(type='SPACE', value='RELEASE', **point, **held)
        for mod in reversed(mods):
            held[mod] = False
            win.event_simulate(type='LEFT_' + mod.upper(), value='RELEASE', **point, **held)
        yield from settle(14)
        assert not win.modal_operators and not win.screen.is_animation_playing

    def cancel_browser():
        with override():
            assert bpy.ops.wm.open_mainfile('INVOKE_DEFAULT', filepath=str(BLEND)) == {'RUNNING_MODAL'}
        yield from settle(20)
        target = next(w for w in wm.windows if w != win)
        area = next(a for a in target.screen.areas if a.type == 'FILE_BROWSER')
        r = region(area)
        point = dict(x=r.x + r.width // 2, y=r.y + r.height // 2)
        target.event_simulate(type='MOUSEMOVE', value='NOTHING', **point)
        yield from settle(3)
        target.event_simulate(type='ESC', value='PRESS', **point)
        yield from settle(15)
        assert list(wm.windows) == [win] and not win.modal_operators
        print('FILE_BROWSER_CANCELLED', flush=True)

    if ACTION == 'save':
        win.scene['Lifecycle'] = MODE
        with override():
            assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.52) == {'FINISHED'}
        yield from settle(15)
        assert len(views()) == 2
        for idx, area in enumerate(views()):
            with bpy.context.temp_override(window=win, area=area, region=region(area)):
                space = area.spaces.active
                if MODE == 'focus-hidden' and idx == 0:
                    space.show_region_tool_header = False
                space.show_region_ui = idx == 0
                space.show_region_toolbar = idx == 0
                space.overlay.show_stats = idx == 0
                space.show_gizmo_navigate = idx == 0
                space.overlay.show_text = idx == 0
                space.region_3d.view_distance = 9 + idx * 6
                space.region_3d.view_location = (.25, idx, .5)
                space.lens = 38 + idx * 25
        yield from settle(15)
        region(views()[0], 'UI').active_panel_category = 'Tool'
        views()[0].tag_redraw()
        yield from settle()
        normal = snapshot('normal')
        left, right = normal['views']
        assert not normal['full'] and left['tab'] == 'Tool' and not right['sidebar']
        assert left['tool_header_visible'] == left['tool_header_preference'] == (MODE != 'focus-hidden')
        if MODE != 'normal':
            yield from chord()
        entered = snapshot('entered')
        assert entered['full'] == (MODE != 'normal')
        if FOCUS:
            focused, = entered['views']
            assert focused['tool_header_preference'] == left['tool_header_preference']
            assert not any(focused[k] for k in ('header', 'tool_header_visible', 'toolbar', 'sidebar',
                                                'shelf', 'gizmos', 'text', 'stats'))
        elif MODE == 'maximize':
            assert entered['views'] == [left]
        assert not BLEND.exists()
        assert bpy.ops.wm.save_as_mainfile(filepath=str(BLEND), check_existing=False) == {'FINISHED'}
        yield from settle()
        assert snapshot('saved') == entered
    else:
        saved = ROOT.parent / (MODE + '-save')
        normal = json.loads((saved / 'normal.json').read_text(encoding='utf-8'))
        entered = json.loads((saved / 'entered.json').read_text(encoding='utf-8'))
        loaded = snapshot('loaded')
        assert loaded['marker'] == MODE
        if ACTION == 'browser':
            yield from cancel_browser()
            assert snapshot('after-browser') == loaded
        if ACTION != 'close':
            if MODE != 'normal':
                yield from chord()
            restored = snapshot('restored')
            assert not restored['full'] and len(views()) == 2
            assert restored == normal, [k for k in normal if normal[k] != restored[k]]
            print('RESTORED_OK', flush=True)
        # Even on the old regression, verify exit/restoration independently
        # and allow Blender to quit naturally. A missing PASS fails the runner.
        if loaded != entered:
            print('LOAD_MISMATCH', [k for k in entered if entered[k] != loaded[k]], flush=True)
            for idx, (before, after) in enumerate(zip(entered['views'], loaded['views'])):
                diff = {k: [before[k], after[k]] for k in before if before[k] != after[k]}
                print('VIEW_DIFF', idx, diff, flush=True)
            return
        print('LOAD_OK', flush=True)
    assert not bpy.data.is_dirty
    print('AXISMELD_LIFECYCLE_PASS', MODE, ACTION, flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
