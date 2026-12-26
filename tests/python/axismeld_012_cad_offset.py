# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare the previous and current offset handles on an identical in-window drag."""
from time import perf_counter
from unittest.mock import patch
import os

import bpy
from axismeld_nurbs import draw, surfoffset
from axismeld_cad_gestures import exercise


def matrix(view, case, gaps, record, launch, send, wait):
    cls = surfoffset.NPROTO_OT_offset_on_surface
    current = cls.drag_handles
    original = current.__wrapped__
    arrow = surfoffset.arrow
    runs = []
    for name, handles in (('before', original), ('after', current)):
        samples = []
        costs = []
        restored = []

        def counted(*args):
            t = perf_counter()
            result = arrow(*args)
            costs.append(1000 * (perf_counter() - t))
            return result

        def observe(stage, **kw):
            if stage == 'drag':
                pv = draw.pick_overlay['preview']
                h = pv['handles'][0]
                samples.append(([line.tolist() for line in pv['lines']],
                                [h[k].tolist() for k in ('pos', 'base', 'dir', 'path')]))
            if stage == 'apply':
                samples.append([[tuple(p.co) for p in s.points] for s in bpy.context.active_object.data.splines])
            if stage == 'restored':
                restored.append(case['confirm'])
            record(stage, variant=name, **kw)

        with patch.dict(os.environ, AM_CAD_ONLY='offset_on_surface'), patch.object(
                cls, 'drag_handles', handles), patch.object(surfoffset, 'arrow', counted):
            yield from exercise('pick', view, case, gaps, observe, launch, send, wait)
        assert restored == [False, True] and len(samples) == 9
        record('offset_cost', variant=name, calls=len(costs), arrow_ms=sum(costs), max_arrow_ms=max(costs))
        runs.append((samples, len(costs)))
    assert runs[0][0] == runs[1][0], 'offset preview or committed controls changed'
    assert runs[0][1] > runs[1][1] > 0
    record('matrix_complete', routes=1, failures=[], matched_previews=8, matched_control_points=True)
