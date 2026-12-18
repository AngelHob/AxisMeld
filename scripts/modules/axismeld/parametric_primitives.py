# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Closed parametric solids on native Blender topology."""
from math import atan2, hypot, sin, tau

import bmesh
from mathutils import Matrix


def _profile(quarter, exponent):
    # Exact quadrant endpoints avoid raising tiny trigonometric residues to small powers.
    arc = [sin(tau * i / (4 * quarter)) ** exponent for i in range(quarter)] + [1.0]
    half = arc + arc[-2:0:-1]
    return half + [-value for value in half]


def super_ellipse(bm, op):
    h, v = op.horizontal_divisions, op.vertical_divisions
    vertical = _profile(v, op.vertical_exponent)
    horizontal = _profile(h, op.vertical_exponent if op.mirror_exponents else op.horizontal_exponent)
    bmesh.ops.create_uvsphere(bm, u_segments=4 * h, v_segments=2 * v, radius=1.0,
                              matrix=Matrix.Identity(4))
    # Recover integer meridians and parallels independently of BMesh element order.
    for vertex in bm.verts:
        x, y, z = vertex.co
        latitude = round(atan2(z, hypot(x, y)) * (4 * v) / tau)
        longitude = round(atan2(y, x) * (4 * h) / tau)
        radial = op.radius * vertical[latitude + v]
        vertex.co = (radial * horizontal[longitude + h],
                     radial * horizontal[longitude],
                     op.radius * vertical[latitude])
    return 4 * h * (2 * v - 1) + 2, 8 * h * v
