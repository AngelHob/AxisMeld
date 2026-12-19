# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Plain, ordered snapshots of native F-Curve keyframe points."""

from math import isfinite
from struct import Struct

COORDS = Struct('=6f')
FIELDS = ('interpolation', 'easing', 'type', 'handle_left_type', 'handle_right_type',
          'back', 'amplitude', 'period', 'select_control_point', 'select_left_handle',
          'select_right_handle')


class NonFiniteKey(ValueError):
    """A coordinate or easing parameter cannot be represented by a finite key."""


def point(p, styles):
    """Share identical style tuples within the caller's snapshot."""
    co, left, right = tuple(p.co), tuple(p.handle_left), tuple(p.handle_right)
    if not all(map(isfinite, co + left + right + (p.back, p.amplitude, p.period))):
        raise NonFiniteKey('Non-finite key or handle')
    style = tuple(getattr(p, name) for name in FIELDS)
    return COORDS.pack(*co, *left, *right), styles.setdefault(style, style)


def read(fc):
    """Capture just the control points, without retaining any RNA objects."""
    styles = {}
    return tuple(point(p, styles) for p in fc.keyframe_points)


def write(fc, records):
    """Restore an ordered sequence in place. Selection of the curve and rollback belong to the caller.

    Do not call fc.update() here, as it would recompute the supplied handles.
    """
    points = fc.keyframe_points
    if not records:
        points.clear()
        return
    if len(points) < len(records):
        points.add(len(records) - len(points))
    while len(points) > len(records):
        points.remove(points[-1], fast=True)
    for point, (raw, fields) in zip(points, records, strict=True):
        coords = COORDS.unpack(raw)
        co, left, right = coords[:2], coords[2:4], coords[4:]
        for name, value in zip(FIELDS, fields, strict=True):
            if getattr(point, name) != value:
                setattr(point, name, value)
        if tuple(point.co) != co:
            point.co = co
        if tuple(point.handle_left) != left:
            point.handle_left = left
        if tuple(point.handle_right) != right:
            point.handle_right = right
