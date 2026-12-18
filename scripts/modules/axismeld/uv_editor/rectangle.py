# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fit open UV shells to rectangles without changing their mesh or seam marks."""
from math import floor, sqrt

from mathutils import Vector

from . import translate as t
from .geometry import apply, maps, selected_shells
from .rect_surface import Patch, triangles_by_face


def _orient(patch, sides, width, height, aspect, axis):
    # Pick the closest quarter-turn keeping the existing winding.
    a, b, c, d = (patch.uv[side[0]] for side in sides)
    u, v = (b - a) + (c - d), (d - a) + (c - b)
    direct = u.x * aspect + patch.winding * v.y
    rotated = v.x * aspect - patch.winding * u.y
    swap = abs(rotated) > abs(direct)
    if axis != 'AUTO':
        swap = (width < height) == (axis == 'U')
    sign = -1 if (rotated if swap else direct) < 0 else 1
    return swap, sign, sign * patch.winding * (-1 if swap else 1)


def _rectangle(context, shell, fields, aspect, triangles):
    m = shell.mesh
    patch = Patch(context, shell, triangles)
    sides = patch.sides(context, m, fields.rect_corners)
    positions, width, height = patch.layout(context, sides, fields.rect_spacing == 'EVEN')
    swap, su, sv = _orient(patch, sides, width, height, aspect, fields.rect_axis)
    scale = sqrt(patch.area * aspect / (width * height))
    if swap:
        positions = {p: (v, u) for p, (u, v) in positions.items()}
        width, height = height, width
    local = {p: Vector(((x - width * .5) * scale * su / aspect, (y - height * .5) * scale * sv))
             for p, (x, y) in positions.items()}

    pinned = {p for l, p in patch.nodes.items() if l[m.layer].pin_uv}
    if pinned:
        first = min(pinned)
        offset = patch.uv[first] - local[first]
        if any((local[p] + offset - patch.uv[p]).length > 1e-6 for p in pinned):
            raise ValueError(t(context, 'Pinned UVs conflict with the rectangle', '固定点与矩形冲突，请调整或取消固定'))
    else:
        offset = shell.center.copy()
        # Keep the original UDIM when the result fits at its old density.
        low, high = shell.box
        for axis, radius in enumerate((.5 * width * scale / aspect, .5 * height * scale)):
            tile = floor(low[axis])
            if high[axis] <= tile + 1 and radius <= .5:
                offset[axis] = min(max(offset[axis], tile + radius), tile + 1 - radius)

    result = {p: patch.uv[p] if p in pinned else offset + xy for p, xy in local.items()}
    for a, b, c in patch.triangles:
        if patch.winding * (result[b] - result[a]).cross(result[c] - result[a]) <= 0:
            raise ValueError(t(context, 'A face would fold or collapse. Choose different corners or cut the shell',
                               '有面会翻转或压扁，请重新选取四角或切开 UV 壳'))
    return [(m, l, result[p]) for l, p in patch.nodes.items()]


def rectangularize(context, key, value):
    image = context.space_data.image
    aspect = 1.
    if image and all(image.size) and all(image.display_aspect):
        aspect = image.size[0] * image.display_aspect[0] / (image.size[1] * image.display_aspect[1])
    fields = context.window_manager.axismeld_uv_fields
    shells = selected_shells(context, maps(context))
    triangles = {m: triangles_by_face(m) for m in {s.mesh for s in shells}}
    return apply(context, (item for s in shells for item in _rectangle(context, s, fields, aspect, triangles[s.mesh])))


COMMANDS = {'rectangularize': rectangularize}
