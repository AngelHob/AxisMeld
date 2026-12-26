# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Disposable GUI, --factory-startup --offline-mode --enable-event-simulate."""
import faulthandler
import json
import os
from pathlib import Path
import sys
from time import perf_counter
import traceback

import bpy
from axismeld import cad_commands, cad_runtime, menubar_runtime, shelf_config
from bl_ui import space_axismeld_cad as cad, space_axismeld_shelf as shelf


ctx = bpy.context
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
out = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and not bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
assert not bpy.data.filepath and out.is_relative_to(root)
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(root)
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False
out.mkdir(parents=True, exist_ok=True)
log = (out / 'cad.jsonl').open('x', encoding='utf8')
stacks = (out / 'stacks.txt').open('x', encoding='utf8')
start = perf_counter()
click = os.environ.get('AM_CAD_CLICK') == '1'
latency = os.environ.get('AM_CAD_LATENCY') == '1'
modern = 'axismeld_maya_layout' in dir(bpy.ops.workspace)
legacy = getattr(bpy.ops, 'axismeld')
shelf_action = bpy.ops.wm.axismeld_shelf_action if modern else legacy.shelf_action
maya_layout = bpy.ops.workspace.axismeld_maya_layout if modern else legacy.maya_layout
cad_mode = bpy.ops.curve.axismeld_cad_mode if modern else legacy.cad_mode
extra = int(os.environ.get('AM_CAD_MESHES', '0'))
assert 0 <= extra <= 2500
case = dict(meshes=1 + extra)
gaps = []
last_tick = None


def record(stage, **values):
    print(json.dumps(dict(case, stage=stage, ms=round((perf_counter() - start) * 1000, 3), **values)),
          file=log, flush=True)


def wait(n=1):
    for _ in range(n):
        yield


def send(kind, x, y):
    for value in (('NOTHING',) if kind == 'MOUSEMOVE' else ('PRESS', 'RELEASE')):
        ctx.window.event_simulate(type=kind, value=value, x=x, y=y)


def launch(route, key, page):
    token = menubar_runtime.source_token(ctx)
    assert token
    if route == 'menu':
        return bpy.ops.wm.axismeld_application_cad('INVOKE_DEFAULT', True, key=key, token=token)
    assert shelf.active(ctx) == page
    index = [shelf_config.action(item) for item in shelf.pages()[page]].index(key)
    if key not in cad_commands.ITEMS:
        from bl_ui import space_axismeld_layout as layout
        placement = layout._placement_command(ctx, key, index)
        return shelf_action(
            'INVOKE_DEFAULT', True, key=key, axismeld_shelf_key=key, axismeld_shelf_index=index,
            axismeld_shelf_revision=shelf._drag_token(page), axismeld_placement_source=token if placement else '')
    return shelf_action(
        'INVOKE_DEFAULT', True, key=key, axismeld_shelf_key=key, axismeld_shelf_index=index,
        axismeld_shelf_revision=shelf._drag_token(page), axismeld_handoff_source=token)


def click_target(win, route, repeat):
    from axismeld_menu_palette_events import find, gesture, shot
    screen = shot(win, f'{route}-{repeat}')
    bottom = win.height - 26
    if route == 'menu':
        title = find(screen[bottom:], 'Curves', bottom=bottom)
        yield from gesture(win, title)
        screen = shot(win, f'dropdown-{repeat}')
        # The menu overlaps the shelf. Restrict to the column under its title.
        left = max(0, title[0] - 30)
        low = max(0, bottom - 230)
        point = find(screen[low:bottom, left:left + 210], 'Draw Arc', left=left, bottom=low)
    else:
        strip = win.height - 145
        point = find(screen[strip:bottom], 'Draw Arc', bottom=strip)
    send('MOUSEMOVE', *point)
    yield from wait(3)
    return point


def arc(view):
    from axismeld_nurbs import hints, draw
    region = view['region']
    x, y = region.x + region.width // 2, region.y + region.height // 2
    dx, dy = min(145, region.width // 5), min(103, region.height // 5)
    original_draw = hints.draw
    drawn = []
    motion = []
    moving = False

    def post():
        if moving and not motion and ctx.area == view['area'] and ctx.region == region:
            motion.append(perf_counter())

    def observe(*args, **kwargs):
        t = perf_counter()
        original_draw(*args, **kwargs)
        if not drawn and hints.HUD['box'] and '3 points' in str(hints.HUD['spec']).lower():
            drawn.append(perf_counter())
            record('hint_drawn', draw_ms=(drawn[0] - t) * 1000)

    hints.draw = observe
    handle = bpy.types.SpaceView3D.draw_handler_add(post, (), 'WINDOW', 'POST_PIXEL') if latency else None
    try:
        for route in (('shelf',) if latency else ('shelf', 'menu')):
            for repeat in range(6 if latency else 2):
                case.update(route=route, repeat=repeat, key='cad_draw_arc')
                send('MOUSEMOVE', x, y)
                yield from wait(2)
                point = (yield from click_target(ctx.window, route, repeat)) if click else None
                if latency and point:
                    ctx.window.event_simulate(type='LEFTMOUSE', value='PRESS', x=point[0], y=point[1])
                    yield from wait(3)
                    assert all(o.bl_idname != 'NPROTO_OT_draw_arc' for o in ctx.window.modal_operators)
                drawn.clear()
                gaps.clear()
                with ctx.temp_override(**view):
                    assert len(ctx.scene.objects) == 1 + extra and ctx.active_object.type == 'MESH'
                    record('dispatch')
                    t = perf_counter()
                    if point:
                        if latency:
                            ctx.window.event_simulate(type='LEFTMOUSE', value='RELEASE', x=point[0], y=point[1])
                        else:
                            send('LEFTMOUSE', *point)
                            record('clicked', point=point)
                    else:
                        result = launch(route, case['key'], 'Curves')
                        returned = perf_counter()
                        if not latency:
                            record('return', result=sorted(result), invoke_ms=(returned - t) * 1000)
                        assert result == {'FINISHED'}
                for _ in range(100):
                    if drawn:
                        break
                    yield
                assert drawn and any(o.bl_idname == 'NPROTO_OT_draw_arc' for o in ctx.window.modal_operators)
                if latency:
                    record('arc_launch', clicked=bool(point), dispatch_hint_ms=(drawn[0] - t) * 1000,
                           invoke_ms=None if point else (returned - t) * 1000,
                           after_return_ms=None if point else (drawn[0] - returned) * 1000)
                record('move')
                send('MOUSEMOVE', x - dx, y)
                yield
                first = perf_counter()
                send('LEFTMOUSE', x - dx, y)
                yield
                ov = draw.sketch_overlay
                record('first', points=len(ov['cvs']), dispatch_to_hint_ms=(drawn[0] - t) * 1000,
                       hint_to_first_ms=(perf_counter() - drawn[0]) * 1000,
                       click_response_ms=(perf_counter() - first) * 1000)
                assert len(ov['cvs']) == 1
                send('MOUSEMOVE', x + dx, y)
                yield
                send('LEFTMOUSE', x + dx, y)
                yield
                assert len(ov['cvs']) == 2
                samples = []
                for j in range(1, 9):
                    moving = latency
                    motion.clear()
                    before = perf_counter()
                    send('MOUSEMOVE', x, y + dy * j // 8)
                    yield
                    if latency:
                        while not motion:
                            assert perf_counter() - before < 3
                            yield
                        moving = False
                        samples.append((motion[0] - before) * 1000)
                    else:
                        record('preview', vertices=sum(map(len, ov['curves'])))
                if latency:
                    record('arc_motion', samples=samples, vertices=sum(map(len, ov['curves'])))
                assert ov['curves']
                send('LEFTMOUSE' if repeat else 'ESC', x, y + dy)
                yield from wait(3)
                assert not any(o.bl_idname == 'NPROTO_OT_draw_arc' for o in ctx.window.modal_operators)
                with ctx.temp_override(**view):
                    obj = ctx.active_object
                    record('confirm' if repeat else 'cancel', objects=len(ctx.scene.objects),
                           active=obj.type, max_gap_ms=max(gaps))
                    if repeat:
                        assert obj.type == 'CURVE' and len(ctx.scene.objects) == 2 + extra
                        spline, = obj.data.splines
                        assert spline.type == 'NURBS'
                        record('geometry', points=[list(p.co) for p in spline.points])
                        assert bpy.ops.ed.undo() == {'FINISHED'}
                yield from wait(4)
                with ctx.temp_override(**view):
                    assert len(ctx.scene.objects) == 1 + extra and ctx.active_object.type == 'MESH'
                    record('restored')
    finally:
        hints.draw = original_draw
        if handle is not None:
            bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')


def suite():
    record('start', version=bpy.app.version_string)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    assert maya_layout() == {'FINISHED'}
    yield from wait(12)
    win = ctx.window
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    view = dict(window=win, area=area, region=region)
    if os.environ.get('AM_CAD_MATRIX') == 'cache012':
        # Requires an unused disposable program copy. Never clear an existing cache.
        from importlib.util import cache_from_source
        package = cad_runtime._ROOT
        assert not list(package.rglob('*.pyc')) and 'axismeld_nurbs' not in sys.modules
        task = cad_runtime._shelf_cache
        assert not task.attempted and not cad_runtime.available()
        with ctx.temp_override(**view):
            t = perf_counter()
            assert bpy.ops.wm.axismeld_shelf_tab(tab='Curves') == {'FINISHED'}
            elapsed = (perf_counter()-t)*1000
            assert task.process and task.attempted, (task.attempted, sys.dont_write_bytecode)
            first = task.process
            assert bpy.ops.wm.axismeld_shelf_tab(tab='Surfaces') == {'FINISHED'}
            assert task.process is first and shelf.active(ctx) == 'Surfaces'
        steps = 0
        gaps.clear()
        while task.process is not None:
            assert perf_counter() - t < 65
            steps += 1
            yield
        assert first.returncode == 0 and steps > 1 and not cad_runtime.available()
        assert 'axismeld_nurbs' not in sys.modules and not bpy.app.timers.is_registered(task.timer)
        py = list(package.rglob('*.py'))
        assert py and all(Path(cache_from_source(str(f))).read_bytes()[4:8] == b'\x03\x00\x00\x00' for f in py)
        assert shelf.active(ctx) == 'Surfaces'
        record('cache_ready', tabs_ms=elapsed, yield_count=steps, max_gap_ms=max(gaps), files=len(py))
        with ctx.temp_override(**view):
            t = perf_counter()
            assert cad_mode(source=cad._source(ctx), enable=True) == {'FINISHED'}
            assert cad_runtime.available(), cad_runtime.error()
            record('first_use', enable_ms=(perf_counter()-t)*1000)
        print('SHELF_CACHE_PASS', flush=True)
        return
    with ctx.temp_override(**view):
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete()
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        cube = ctx.active_object
        for index in range(extra):
            obj = bpy.data.objects.new('Nearby', cube.data)
            obj.scale = (.15, .15, .15)
            obj.location = (3 + index % 25, 3 + index // 25, 0)
            ctx.collection.objects.link(obj)
        ctx.view_layer.update()
        ctx.window_manager.axismeld_shelf = 'Curves'
        if click:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            ctx.window_manager.axismeld_viewport_menus = 'MODELING'
            ctx.preferences.view.language = 'en_US'
            shelf.pages()
            shelf._view_style = 'TEXT'  # In this process only. No file or preference writes.
            shelf._redraw(ctx)
        record('enter', width=region.width, height=region.height)
        def enter():
            return cad_mode(source=cad._source(ctx), enable=True)

        follow = os.environ.get('AM_CAD_GESTURE')
        if follow:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from axismeld_cad_gestures import profile, exercise
            profile(enter, record)
        else:
            before = perf_counter()
            assert enter() == {'FINISHED'}
            if latency:
                record('cad_mode', invoke_ms=(perf_counter() - before)*1000)
        assert cad_runtime.available(), cad_runtime.error()
        record('registered')
        assert bpy.ops.ed.undo_push(message='CAD Cube') == {'FINISHED'}
    yield from wait(8)
    if follow:
        yield from exercise(follow, view, case, gaps, record, launch, send, wait)
    elif os.environ.get('AM_CAD_MATRIX'):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        if os.environ['AM_CAD_MATRIX'] == 'preview012':
            from axismeld_012_cad_preview import matrix
        elif os.environ['AM_CAD_MATRIX'] == 'fillet012':
            from axismeld_012_cad_fillet import matrix
        elif os.environ['AM_CAD_MATRIX'] == 'offset012':
            from axismeld_012_cad_offset import matrix
        elif os.environ['AM_CAD_MATRIX'] == 'native012':
            from axismeld_012_cad_native import matrix
        elif os.environ['AM_CAD_MATRIX'] == 'shelf012':
            from functools import partial
            from axismeld_cad_inplace_events import matrix as inplace
            matrix = partial(inplace, route='shelf')
        elif os.environ['AM_CAD_MATRIX'] == 'inplace':
            from axismeld_cad_inplace_events import matrix
        else:
            from axismeld_cad_matrix_events import matrix
        yield from matrix(view, case, gaps, record, launch, send, wait)
    else:
        yield from arc(view)
    record('complete')
    print('AXISMELD_CAD_INTERACTION_PASS', flush=True)


steps = suite()


def timer():
    global last_tick
    try:
        tick = perf_counter()
        if last_tick is not None:
            gaps.append((tick - last_tick) * 1000)
        last_tick = tick
        faulthandler.dump_traceback_later(4, file=stacks)
        next(steps)
        return .01
    except StopIteration:
        faulthandler.cancel_dump_traceback_later()
        bpy.ops.wm.quit_blender()
    except Exception:
        record('failed', error=traceback.format_exc())
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(timer, first_interval=1)
