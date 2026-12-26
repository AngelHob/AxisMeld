# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""AM_CAD_MATRIX=fillet012. Compare the same two picks and radius sweep in a disposable GUI."""
from time import perf_counter
from unittest.mock import patch

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

from axismeld_nurbs import draw, fillet
from axismeld_cad_gestures import fixture, geometry, state


def matrix(view, case, gaps, record, launch, send, wait):
    ctx = bpy.context
    cls = fillet.NPROTO_OT_fillet_curves
    current, shape = cls._preview, cls._shape
    region = view['region']
    key = 'cad_fillet_curves'
    case.update(key=key, route='menu')
    runs = []

    def mouse(x, y):
        with ctx.temp_override(**view):
            p = location_3d_to_region_2d(region, ctx.region_data, Vector((x, y, 0)))
            assert p is not None
            return round(p.x) + region.x, round(p.y) + region.y

    for variant, preview, expected in (('before', current.__wrapped__, 2), ('after', current, 1)):
        observed, output, final, costs = [], [], [], []
        radii = []

        def counted(tool, context, event, *args, **kwargs):
            t = perf_counter()
            result = shape(tool, context, event, *args, **kwargs)
            if len(tool._picks) == 2:
                radius = result['radius'] if result is not None else None
                if kwargs.get('final') or args and args[0]:
                    final.append(radius)
                else:
                    radii.append(radius)
                    costs.append((perf_counter() - t) * 1000)
            return result

        def monitored(tool, context, event):
            first = len(radii)
            result = preview(tool, context, event)
            if len(tool._picks) == 2:
                values = radii[first:]
                assert len(values) == expected and len(set(values)) == 1, (variant, values)
                assert '_shape' not in vars(tool)
                observed.append((values[0], [[tuple(p) for p in line] for line in draw.sketch_overlay['curves']]))
            return result

        with patch.object(cls, '_shape', counted), patch.object(cls, '_preview', monitored):
            for confirm in (False, True):
                case.update(variant=variant, confirm=confirm)
                with ctx.temp_override(**view):
                    fixture(key, 'Curves')
                    ctx.region_data.view_rotation = (1, 0, 0, 0)
                    ctx.region_data.view_perspective = 'ORTHO'
                    ctx.region_data.view_location = (1.5, 1, 0)
                    ctx.region_data.view_distance = 6
                    ctx.area.tag_redraw()
                    assert bpy.ops.ed.undo_push(message='Fillet input') == {'FINISHED'}
                    original = state(), geometry()
                yield from wait(5)
                send('MOUSEMOVE', *mouse(.35, 0))
                yield from wait(3)
                gaps.clear()
                with ctx.temp_override(**view):
                    assert launch('menu', key, 'Curves') == {'FINISHED'}
                yield from wait(3)
                for point in ((.35, 0), (1, .8)):
                    send('MOUSEMOVE', *mouse(*point))
                    yield from wait(2)
                    send('LEFTMOUSE', *mouse(*point))
                    yield from wait(2)
                for xy in ((.6, .45), (-.8, 1.8), (.8, .3), (.3, .8), (.6, .45)):
                    n = len(observed)
                    send('MOUSEMOVE', *mouse(*xy))
                    yield from wait(2)
                    assert len(observed) > n, xy
                    output.append(observed[-1])
                assert output[-4] == (None, []) and output[-1][1], [p[0] for p in output]
                send('LEFTMOUSE' if confirm else 'ESC', *mouse(.6, .45))
                yield from wait(5)
                with ctx.temp_override(**view):
                    assert not ctx.window.modal_operators
                    if confirm:
                        assert ctx.active_object.type == 'CURVE' and geometry() != original[1]
                        controls = [[tuple(p.co) for p in s.points] for s in ctx.active_object.data.splines]
                        assert controls and controls[0]
                        assert bpy.ops.ed.undo() == {'FINISHED'}
                yield from wait(4)
                with ctx.temp_override(**view):
                    assert original == (state(), geometry())
                    record('restored', max_gap_ms=max(gaps))
        assert len(final) == 1 and final[0] is not None
        record('fillet_cost', calls=len(costs), previews=len(observed), shape_ms=sum(costs),
               longest_ms=max(costs), final_radius=final[0])
        runs.append((output, final, controls))
    assert runs[0] == runs[1], 'radius, preview lines or output changed'
    record('matrix_complete', routes=1, failures=[], matched_previews=10, matched_control_points=True)
