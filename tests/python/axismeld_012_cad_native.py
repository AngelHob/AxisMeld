# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""AM_CAD_MATRIX=native012, only through the disposable CAD window driver."""
from math import isfinite
import os
from time import perf_counter

import bpy
from axismeld_cad_matrix_events import fixture, state
from axismeld_menu_palette_events import find, shot


def matrix(view, case, gaps, record, launch, send, wait):
    ctx = bpy.context
    win, region = view['window'], view['region']
    x = region.x + region.width // 2
    y = region.y + region.height // 2
    chosen = set(os.environ.get('AM_CAD_ONLY', '').split(',')) - {''}
    # A key with @1 resumes the second observation after a recorded first.
    resumed = {k[:-2] for k in chosen if k.endswith('@1')}
    chosen = {k.removesuffix('@1') for k in chosen}
    completed = set()
    for kind in ('curve', 'surface'):
        page = kind.title() + 's'
        menu = 'VIEW3D_MT_' + kind + '_add'
        shapes = ('curve', 'circle')
        if kind == 'surface':
            shapes += ('surface', 'cylinder', 'sphere', 'torus')
        for shape in shapes:
            key = kind + '_' + shape
            if chosen and key not in chosen:
                continue
            op = kind.upper() + '_OT_primitive_nurbs_' + ('surface_' if kind == 'surface' else '') + shape + '_add'
            for repeat in range(int(key in resumed), 2):
                case.update(key=key, route=menu, repeat=repeat)
                with ctx.temp_override(**view):
                    fixture(key, page)
                    before = state()
                    names = sorted(ctx.scene.objects.keys())
                    assert bpy.ops.ed.undo_push(message='Native input ' + key) == {'FINISHED'}
                send('MOUSEMOVE', x, y)
                yield from wait(5)
                with ctx.temp_override(**view):
                    record('menu_open')
                    bpy.ops.wm.call_menu('INVOKE_DEFAULT', name=menu)
                yield from wait(6)
                screen = shot(win, f'{key}-{repeat}')
                left, bottom = max(0, x - 420), max(0, y - 380)
                # The highlighted row has a lighter background. At the default
                # threshold 'Nurbs Curve' matched 'Nurbs Circle' first. Start
                # at .45 to distinguish both labels on either background.
                crop = screen[bottom:y+380, left:x+420]
                point = find(crop / 3., 'Nurbs ' + shape.title(), left=left, bottom=bottom)
                send('MOUSEMOVE', *point)
                yield from wait(4)
                gaps.clear()
                record('dispatch', xy=point, **before)
                start = perf_counter()
                send('LEFTMOUSE', *point)
                for _ in range(50):
                    yield
                    if len(ctx.scene.objects) > before['objects']:
                        break
                elapsed = (perf_counter() - start) * 1000
                with ctx.temp_override(**view):
                    active = ctx.active_object
                    actual = ctx.window_manager.operators[-1].bl_idname
                    record('created', observed_ms=elapsed, operator=actual, **state())
                    assert actual == op, (actual, op)
                    assert active.type == kind.upper() and len(ctx.scene.objects) == 2
                    sp, = active.data.splines
                    assert sp.type == 'NURBS' and len(sp.points) >= 2
                    assert all(isfinite(value) for p in sp.points for value in p.co)
                    record('control_net', u=sp.point_count_u, v=sp.point_count_v)
                yield from wait(4)
                with ctx.temp_override(**view):
                    record('refresh', max_gap_ms=max(gaps), **state())
                    assert bpy.ops.ed.undo() == {'FINISHED'}
                yield from wait(4)
                with ctx.temp_override(**view):
                    assert names == sorted(ctx.scene.objects.keys()) and before == state()
                    record('restored')
            completed.add(key)
    assert completed == chosen if chosen else len(completed) == 8
    record('matrix_complete', routes=len(completed), failures=[])
