# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two mixed superformula profiles on Blender's native closed sphere topology."""
from math import atan2, cos, hypot, isfinite, sin, tau

import bmesh
from mathutils import Matrix


# (frequencies, powers, blend, overall exponent), ordered horizontally then vertically.
_BASE = ((0, 0), (1, 1, 1, 1), 0.5, 1.0)
_PRESETS = {
    'BASE': (_BASE, _BASE),
    'PETALS': (((6, 0), (0.65, 0.65, 1, 1), 0.15, 0.85), _BASE),
    'FRUIT': (((8, 4), (1, 1, 3, 3), 0.2, 1.2), ((4, 0), (3, 3, 1, 1), 0.1, 1.0)),
    'BLEND': (((5, 10), (1.0, 0.7, 3, 3), 0.4, 1.0), ((8, 4), (1, 1, 3, 3), 0.4, 1.0)),
}


def set_preset(op, _context):
    op.ultra_mirror = False
    for axis, values in zip(('h', 'v'), _PRESETS[op.ultra_preset]):
        for name, value in zip(('frequency', 'powers', 'blend', 'overall'), values):
            setattr(op, f'ultra_{axis}_{name}', value)


def draw(op, context, text):
    layout = op.layout

    def field(row, prop, en, zh, index=-1):
        row.prop(op, prop, index=index, text=text(context, en, zh), translate=False)

    layout.label(text=text(context, 'Superformula approximation', '超公式近似'), translate=False)
    row = layout.row(align=True)
    for key, en, zh in (('BASE', 'Sphere', '球形'), ('PETALS', 'Petals', '花瓣'),
                        ('FRUIT', 'Fruit', '棱果'), ('BLEND', 'Blend', '双频')):
        row.prop_enum(op, 'ultra_preset', key, text=text(context, en, zh), translate=False)
    field(layout, 'radius', 'Pole Radius', '极点半径')
    row = layout.row(align=True)
    field(row, 'horizontal_divisions', 'H / Quadrant', '每象限水平分段')
    field(row, 'vertical_divisions', 'V / Quadrant', '每象限垂直分段')
    field(layout, 'ultra_mirror', 'Use Horizontal Profile for Vertical', '垂直沿用水平轮廓')
    for axis, en, zh in (('h', 'Horizontal', '水平'), ('v', 'Vertical', '垂直')):
        if axis == 'v' and op.ultra_mirror:
            break
        box = layout.box()
        box.label(text=text(context, en, zh), translate=False)
        prefix = f'ultra_{axis}_'
        for i in range(2):
            row = box.row(align=True)
            field(row, prefix + 'frequency', f'Mult. {i+1}', f'倍率 {i+1}', i)
            for j in (2*i, 2*i+1):
                field(row, prefix + 'powers', f'Exp. {j+1}', f'指数 {j+1}', j)
        row = box.row(align=True)
        field(row, prefix + 'blend', 'Mixer', '混合')
        field(row, prefix + 'overall', 'Overall Exponent', '总指数')


def _profile(op, axis, divisions, vertical):
    prefix = f'ultra_{axis}_'
    m, n = getattr(op, prefix + 'frequency')
    a, b, c, d = getattr(op, prefix + 'powers')
    mix = getattr(op, prefix + 'blend')
    power = getattr(op, prefix + 'overall')
    if (divisions < 2 or (mix < 1 and m > divisions) or (mix > 0 and n > divisions) or
            not 0 <= mix <= 1 or not all(0.25 <= x <= 4 for x in (a, b, c, d, power))):
        raise ValueError

    def wave(angle, frequency, p, q):
        t = angle * frequency / 4
        return abs(cos(t)) ** p + abs(sin(t)) ** q

    def radial(angle):
        value = (1 - mix) * wave(angle, m, a, b) + mix * wave(angle, n, c, d)
        return value ** (-1.0 / power)

    scale = radial(tau / 4) if vertical else 1.0
    extent = divisions if vertical else 2 * divisions
    profile = []
    for i in range(-extent, extent + 1):
        angle = tau * i / (4 * divisions)
        r = radial(angle) / scale
        if not 0.125 <= r <= 8:
            raise ValueError
        profile.append((r * cos(angle), r * sin(angle)))
    return profile


def build(bm, op):
    h, v, radius = op.horizontal_divisions, op.vertical_divisions, op.radius
    if not isfinite(radius) or radius <= 0:
        raise ValueError
    ring = _profile(op, 'h', h, False)
    arc = _profile(op, 'h' if op.ultra_mirror else 'v', v, True)
    bmesh.ops.create_uvsphere(bm, u_segments=4*h, v_segments=2*v, radius=1.0,
                              matrix=Matrix.Identity(4))
    occupied = set()
    for vertex in bm.verts:
        x, y, z = vertex.co
        latitude = round(atan2(z, hypot(x, y)) * (4 * v) / tau)
        if abs(latitude) == v:
            longitude = 0
            vertex.co = (0.0, 0.0, radius if latitude > 0 else -radius)
        else:
            longitude = (round(atan2(y, x) * (4 * h) / tau) + 2*h) % (4*h)
            u, w = ring[longitude]
            r, height = arc[latitude + v]
            vertex.co = (radius * r * u, radius * r * w, radius * height)
        occupied.add((latitude, longitude))
    count = 4 * h * (2 * v - 1) + 2
    if len(occupied) != count:
        raise ValueError
    return count, 8 * h * v
