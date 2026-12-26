# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#70: actual default shelf icon, stalled pointer, degenerate arc, and fresh queries on click."""
import json
import math
import os
from pathlib import Path
from statistics import median
from time import perf_counter

import bpy
from axismeld import shelf_config
from bl_ui import space_axismeld_shelf as shelf


def matrix(view, case, gaps, record, launch, send, wait):
    from axismeld_nurbs import draw, drawshapes, hints
    context = bpy.context
    out = Path(os.environ['AXISMELD_TEST_ARTIFACTS'])
    assert os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.data.filepath
    assert shelf.active(context) == 'Curves' and shelf._view_style == 'DEFAULT'
    cls = drawshapes._ShapeTool
    preview, point, hud = cls._preview, cls._point, hints.draw
    active, paints, probes = [], [], []
    sink = []
    expected = int(os.environ['AXISMELD_PREVIEW_PICKS'])
    tick = perf_counter
    win, region = view['window'], view['region']
    x, y = region.x + region.width//2, region.y + region.height//2
    buttons = [shelf_config.action(item) for item in shelf.pages()['Curves']]
    column = buttons.index('cad_draw_arc')
    assert context.preferences.system.ui_scale == 1.0, context.preferences.system.ui_scale
    icon = (67 + 34*column - 22*buttons[:column].count('|'), win.height-94)
    print('ARC_LAYOUT', buttons[:column + 1], flush=True)
    with context.temp_override(**view):
        assert bpy.ops.screen.screenshot(filepath=str(out / 'cad-icons.png')) == {'FINISHED'}
    print('ARC_PREVIEW_ICON', icon, column, flush=True)

    def count_point(tool, source, event):
        if active:
            active[-1]['picks'] += 1
        return point(tool, source, event)

    def monitor(tool, source, event):
        row = {'points': len(tool._pts), 'picks': 0, 'type': event.type}
        active.append(row)
        t = tick()
        try:
            return preview(tool, source, event)
        finally:
            row['ms'] = (tick()-t)*1000
            probes.append(active.pop())

    def status(*args, **kw):
        hud(*args, **kw)
        if not paints and hints.HUD['box'] and '3 points' in str(hints.HUD['spec']).lower():
            paints.append(tick())

    cls._preview, cls._point, hints.draw = monitor, count_point, status
    try:
        for index, route in enumerate(('icon', 'menu', 'icon')):
            case.update(route=route, repeat=index, key='cad_draw_arc')
            send('MOUSEMOVE', *icon if route == 'icon' else (x, y))
            yield from wait(4)
            paints.clear()
            gaps.clear()
            t = tick()
            if route == 'icon':
                send('LEFTMOUSE', *icon)
            else:
                with context.temp_override(**view):
                    assert launch('menu', 'cad_draw_arc', 'Curves') == {'FINISHED'}
            for _ in range(80):
                yield
                if paints:
                    break
            ids = [op.bl_idname for op in win.modal_operators]
            assert paints and 'NPROTO_OT_draw_arc' in ids, ids
            ov = draw.sketch_overlay
            send('MOUSEMOVE', x-150, y)
            yield
            first = tick()
            send('LEFTMOUSE', x-150, y)
            yield
            assert len(ov['cvs']) == 1
            first_ms = (tick()-first)*1000
            send('MOUSEMOVE', x+150, y)
            yield
            send('LEFTMOUSE', x+150, y)
            yield
            assert len(ov['cvs']) == 2
            # Revisit the endpoints and the collinear middle before reversing
            # direction and crossing the cube. A stale hit is visible in the path.
            coords = [(-150, 0), (150, 0), (-3, 0), (0, 0), (3, 0), (0, 1), (0, -1)]
            coords += [(n*7, round(96*math.sin(n/4))) for n in range(-15, 16)]
            coords += [(0, 115)]
            probes.clear()
            moves = []
            for dx, dy in coords:
                a = len(probes)
                send('MOUSEMOVE', x+dx, y+dy)
                yield
                rows = [r for r in probes[a:] if r['points'] == 2]
                assert rows and all(r['picks'] == expected for r in rows), (dx, dy, rows)
                shape = [[[round(float(c), 5) for c in p] for p in curve] for curve in ov['curves']]
                assert all(math.isfinite(c) for curve in shape for p in curve for c in p)
                moves.append([dx, dy, shape, ov['snap_label']])
            assert ov['curves']
            # Deliver the last leg in one event burst, then leave the pointer still.
            for i in range(36):
                send('MOUSEMOVE', x+i, y+60+i)
            send('MOUSEMOVE', x, y+115)
            yield from wait(12)
            assert len(ov['cvs']) == 2 and ov['curves']
            assert all(row['picks'] == expected for row in probes)
            timings = [r['ms'] for r in probes]
            response = {'hint_ms': (paints[0]-t)*1000, 'first_ms': first_ms,
                        'max_tick_ms': max(gaps), 'moves': len(timings),
                        'pick_calls': sum(p['picks'] for p in probes),
                        'median_ms': median(timings), 'peak_ms': max(timings)}
            record('preview012', **response)
            print('ARC_PREVIEW_RESULT', route, response, flush=True)
            sink.append({'route': route, 'moves': moves, 'timings': response})
            send('ESC' if index != 1 else 'LEFTMOUSE', x, y+115)
            yield from wait(5)
            assert all(op.bl_idname != 'NPROTO_OT_draw_arc' for op in win.modal_operators)
            if index == 1:
                with context.temp_override(**view):
                    result = context.active_object
                    assert result.type == 'CURVE' and len(context.scene.objects) == 2
                    spline, = result.data.splines
                    assert spline.type == 'NURBS'
                    sink[-1]['points'] = [list(p.co) for p in spline.points]
                    assert bpy.ops.ed.undo() == {'FINISHED'}
                yield from wait(5)
            with context.temp_override(**view):
                assert len(context.scene.objects) == 1 and context.active_object.type == 'MESH'
    finally:
        cls._preview, cls._point, hints.draw = preview, point, hud
    (out / 'preview012.json').write_text(json.dumps(sink), 'utf8')
    print('CAD_PREVIEW012_PASS', len(sink), flush=True)
