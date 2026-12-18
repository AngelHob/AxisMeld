# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Closed parametric solids on native Blender topology."""
from math import atan2, copysign, cos, hypot, sin, tau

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


def _waves(quarter, first, power, second, other_power):
    def signed(value, exponent):
        # Small powers amplify the floating-point residue at wave zeroes.
        return 0.0 if abs(value) < 1e-12 else copysign(abs(value) ** exponent, value)

    def wave(angle):
        return (signed(sin(first * angle), power) +
                (signed(cos(second * angle), other_power) if second else 0.0))

    return [wave(i * tau / (4 * quarter)) for i in range(4 * quarter)]


def spherical_harmonics(bm, op):
    """Bounded radial approximation with exactly one vertex at each pole."""
    h, v = op.horizontal_divisions, op.vertical_divisions
    horizontal = _waves(h, op.h_multiplier, op.horizontal_exponent,
                        op.h_multiplier_2, op.h_exponent_2)
    vertical = _waves(v, op.v_multiplier, op.vertical_exponent,
                      op.v_multiplier_2, op.v_exponent_2)
    bmesh.ops.create_uvsphere(bm, u_segments=4 * h, v_segments=2 * v, radius=1.0,
                              matrix=Matrix.Identity(4))
    for vertex in bm.verts:
        x, y, z = vertex.co
        j = round(atan2(z, hypot(x, y)) * (4 * v) / tau)
        if abs(j) == v:
            vertex.co = (0.0, 0.0, copysign(op.radius, j))
            continue
        i = round(atan2(y, x) * (4 * h) / tau)
        longitude = i * tau / (4 * h)
        latitude = j * tau / (4 * v)
        weight = cos(latitude)
        # Each pair lies in [-2, 2]. Keep a positive radius, including at troughs.
        radius = op.radius * (1.0 + 0.2 * weight * weight * (horizontal[i] + vertical[j]))
        vertex.co = (radius * weight * cos(longitude), radius * weight * sin(longitude),
                     radius * sin(latitude))
    return 4 * h * (2 * v - 1) + 2, 8 * h * v
