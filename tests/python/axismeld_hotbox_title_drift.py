# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop: a small pointer drift must not dismiss a Space title menu."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('blender', 'output', 'fixtures'):
        p.add_argument('--'+key, type=Path, required=True)
    p.add_argument('--baseline', action='store_true')
    args = p.parse_args()
    if not __debug__ or sys.platform != 'win32':
        p.error('Windows with assertions required')
    exe, tests, script = (v.resolve(strict=True) for v in (args.blender, args.fixtures, Path(__file__)))
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    sys.path.insert(0, str(tests))
    from axismeld_monitor_runner import run_private, isolated_environment

    def sha(path):
        with path.open('rb') as stream:
            return file_digest(stream, 'sha256').hexdigest()

    root.mkdir(parents=True, exist_ok=False)
    mode = 'baseline' if args.baseline else 'candidate'
    env = isolated_environment(root)
    env.update(AXM_TITLE_FIXTURES=str(tests), AXM_TITLE_MODE=mode)
    command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--enable-event-simulate', '--window-border', '--window-geometry', '20', '20',
               '1920', '1017', '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    info = dict(binary=sha(exe), script=sha(script), mode=mode, passed=False, reproduced=False)
    try:
        info.update(run_private(command, env, log, timeout=100))
        text = log.read_text('utf8', errors='replace')
        print(text[-1600:])
        assert info['returncode'] == info['foreground'] == 0 and info['samples'] > 0
        assert info['binary'] == sha(exe) and info['script'] == sha(script)
        assert text.rstrip().endswith('Blender quit') and 'TITLE_DRIFT_OK '+mode in text.splitlines()
        assert not any(s in text for s in ('Traceback', 'BLI_assert', 'Not freed memory'))
        rows = [json.loads(s) for s in (root/'states.jsonl').read_bytes().splitlines()]
        row, = rows
        assert row['case'] == 'pixel' and row['wire'] is (not args.baseline)
        info['reproduced' if args.baseline else 'passed'] = True
    finally:
        (root/'result.json').write_text(json.dumps(info, indent=2), encoding='utf8')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import blf

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
MODE = os.environ['AXM_TITLE_MODE']
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT) and not bpy.app.online_access
assert not bpy.data.filepath and not bpy.app.background
sys.path.insert(0, os.environ['AXM_TITLE_FIXTURES'])
from axismeld_hotbox_geometry_fixture import primary_titles, native_page, native_fixture_surface


def wait(n=6):
    for _ in range(n):
        yield


def test():
    ctx = bpy.context
    prefs = ctx.preferences
    prefs.view.show_tooltips = False
    prefs.view.language = 'en_US'
    win, = ctx.window_manager.windows
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    preset = next(Path(p)/'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p)/'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(12)
    from axismeld import hotbox_runtime as runtime
    from axismeld.hotbox_catalog import default_catalog
    center = region.x+region.width//2, region.y+region.height//2
    assert prefs.system.ui_scale == 1 and prefs.inputs.drag_threshold_mouse >= 1
    blf.size(0, prefs.ui_styles[0].widget.points)
    title = primary_titles(default_catalog(), center, 1, lambda s: blf.dimensions(0,s)[0]+20)['Shading']
    x,y,w,h = title
    point = int(x+w/2), int(y+h/2)
    with ctx.temp_override(window=win, area=area, region=region):
        menus = json.loads(runtime.snapshot(ctx))['menus']
    children = next(n['children'] for group in menus for n in group['children'] if n['id']=='pane.shading')
    native_fixture_surface((0,0,win.width,win.height))
    indicator = any(n.get('indicator') for n in children)
    widths = {}
    for n in children:
        extra = 0 if n['kind']=='separator' else 20 + 20*indicator
        if n['kind'] != 'menu' and n['children']:
            extra += 24
        widths[n['label']] = max(widths.get(n['label'],0), blf.dimensions(0,n['label'])[0]+extra)
    page = native_page(title, [n['label'] for n in children], widths.__getitem__,
                       (region.x,region.y,region.width,region.height),
                       submenu_indices=[i for i,n in enumerate(children) if n['kind']=='menu'])
    wire = next(rect for n,rect in zip(children,page['items']) if n['id']=='maya.pane.shading.wireframe')
    dest = int(wire[0]+wire[2]/2), int(wire[1]+wire[3]/2)
    print('TITLE',title,point,dest,flush=True)

    def event(key, value, pos):
        print(key,value,pos,flush=True)
        win.event_simulate(type=key,value=value,x=pos[0],y=pos[1])
        yield from wait()

    observed = []
    dispatch = runtime.dispatch

    def record(context, command, **kwargs):
        result = dispatch(context, command, **kwargs)
        observed.append([command, sorted(result)])
        return result

    runtime.dispatch = record
    try:
        assert area.spaces.active.shading.type == 'SOLID'
        yield from event('MOUSEMOVE','NOTHING',center)
        yield from event('SPACE','PRESS',center)
        yield from wait(14)
        operators = [op.bl_idname for op in win.modal_operators]
        assert operators == ['VIEW3D_OT_axismeld_hotbox'], ('Space did not open the hotbox', operators)
        yield from event('MOUSEMOVE','NOTHING',point)
        yield from event('LEFTMOUSE','PRESS',point)
        end = (point[0]+1,point[1])
        assert x < end[0] < x+w and y < end[1] < y+h
        yield from event('MOUSEMOVE','NOTHING',end)
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT/'pressed.png')) == {'FINISHED'}
        yield from event('LEFTMOUSE','RELEASE',end)
        assert not observed and [op.bl_idname for op in win.modal_operators] == operators
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT/'released.png')) == {'FINISHED'}
        yield from event('MOUSEMOVE','NOTHING',dest)
        yield from event('LEFTMOUSE','PRESS',dest)
        yield from event('LEFTMOUSE','RELEASE',dest)
        yield from event('SPACE','RELEASE',dest)
        assert not win.modal_operators and not win.screen.is_animation_playing
        actual = area.spaces.active.shading.type
        row = dict(case='pixel', wire=actual=='WIREFRAME', calls=observed, shading=actual, point=point, end=end)
        print(row, flush=True)
        (ROOT/'states.jsonl').write_text(json.dumps(row)+'\n', encoding='utf8')
        assert observed == ([['view.wireframe',['FINISHED']]] if MODE=='candidate' else [])
        assert actual == ('WIREFRAME' if MODE=='candidate' else 'SOLID')
    finally:
        runtime.dispatch = dispatch
    print('TITLE_DRIFT_OK',MODE,flush=True)


bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
steps = test()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1)
