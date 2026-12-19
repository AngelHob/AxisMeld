# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private window. An entire second shell must not disappear from the operation."""

from contextlib import ExitStack

import bpy
from axismeld_mesh_actions import cubes, edit, fixture, perform, stamp


def _mixed_shell(api):
    data = cubes(0, 6)
    key = 'mesh.bevel_region_boundary'
    op = bpy.ops.mesh.axismeld_bevel_region_boundary
    fixtures = ExitStack()
    try:
        with api['view']():
            # All six faces of A, only the top of B. The four edges on B used to pass.
            fixtures.enter_context(fixture(data, 'FACE', {*range(6), 7}))
            perform(key, None)
            before = stamp()
            assert op('INVOKE_DEFAULT', True, offset=0.08, segments=2) == {'RUNNING_MODAL'}
        yield from api['wait'](6)
        yield from api['tap']('RET', count=8)
        with api['view']():
            assert stamp() == before, 'Mixed selection partially beveled after confirmation'
    finally:
        with api['view']():
            fixtures.close()

    # A: top plus four walls, top has no direct rim. B: walls with two boundary rings.
    with api['view'](), fixture(data, 'FACE', {1, 2, 3, 4, 5, 8, 9, 10, 11}):
        assert op('EXEC_DEFAULT', True, offset=0.08, segments=2) == {'FINISHED'}
        bm = edit()
        assert all(e.is_manifold for e in bm.edges)
        bands = [f.calc_center_median().z for f in bm.faces if f.select]
        for z in (-1, 5, 7):
            assert sum(abs(h - z) < 0.2 for h in bands) >= 8, (z, bands)


def cases():
    return [('bevel_mixed_shell', _mixed_shell)]
