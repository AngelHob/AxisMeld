# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Original vector marks for the two compact UV tool rows."""
from bpy.app import icons

_cache = {}
_LIGHT = (224, 231, 235, 255)
_MINT = (106, 229, 178, 255)
_DARK = (33, 51, 56, 255)


def _make(key):
    coords, colors = bytearray(), bytearray()

    # Blender draws geometry icons on a double-size canvas anchored on
    # the left edge of the normal icon box. Keep toolbar marks inside it.
    scale = 5 if key in {'vertex', 'edge', 'face', 'uv', 'island'} else 4

    def polygon(color, a, b, *points):
        for c in points:
            for x, y in (a, b, c):
                coords.extend((x * scale, 128 + (y - 16) * scale))
                colors.extend(color)
            b = c

    def rect(color, x, y, w, h):
        polygon(color, (x, y), (x + w, y), (x + w, y + h), (x, y + h))

    def frame(color, x, y, size):
        for d in (0, size - 2):
            rect(color, x + d, y, 2, size)
            rect(color, x, y + d, size, 2)

    if key in {'vertex', 'uv'}:
        frame(_LIGHT, 5, 5, 22)
        for x in (3, 23):
            for y in (3, 23):
                rect(_MINT if key == 'vertex' else _LIGHT, x, y, 6, 6)
        if key == 'uv':
            polygon(_MINT, (10, 16), (16, 10), (22, 16), (16, 22))
    elif key == 'edge':
        polygon(_LIGHT, (1, 16), (16, 1), (31, 16), (16, 31))
        polygon(_DARK, (5, 16), (16, 5), (27, 16), (16, 27))
        polygon(_MINT, (13, 28), (18, 23), (27, 14), (31, 17), (17, 31))
    elif key == 'face':
        polygon(_LIGHT, (2, 22), (16, 15), (30, 22), (16, 30))
        polygon((162, 174, 185, 255), (2, 20), (2, 9), (15, 2), (15, 13))
        polygon(_MINT, (17, 2), (30, 9), (30, 20), (17, 13))
    elif key in {'island', 'shell_border', 'grid'}:
        frame(_LIGHT if key == 'grid' else _MINT, 2, 2, 28)
        steps = (10, 20) if key == 'grid' else (15,)
        for p in steps:
            rect(_LIGHT, p, 4, 2, 24)
            rect(_LIGHT, 4, p, 24, 2)
        if key == 'island':
            rect(_MINT, 5, 5, 9, 9)
            rect(_MINT, 18, 18, 9, 9)
    elif key in {'wire', 'shade', 'distortion'}:
        for x, y in ((3, 3), (16, 3), (16, 16)):
            if key != 'wire':
                rect(_MINT, x, y, 13, 13)
            frame(_LIGHT, x, y, 13)
        if key == 'distortion':
            polygon((245, 125, 106, 255), (5, 5), (27, 5), (27, 27))
    elif key == 'border':
        frame(_MINT, 2, 2, 28)
        frame(_LIGHT, 8, 8, 16)
        rect(_MINT, 12, 12, 8, 8)
    elif key == 'isolate':
        for p in (2, 23):
            for q in (2, 28):
                rect(_LIGHT, p, q, 7, 2)
                rect(_LIGHT, q, p, 2, 7)
        polygon(_MINT, (7, 16), (16, 7), (25, 16), (16, 25))
    else:
        return 0
    return icons.new_triangles((255, 255), bytes(coords), bytes(colors))


def get(key):
    if key not in _cache:
        _cache[key] = _make(key)
    return _cache[key]


def clear():
    for icon in _cache.values():
        if icon:
            icons.release(icon)
    _cache.clear()
