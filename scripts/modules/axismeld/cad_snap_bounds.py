# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Viewport bounds for the bundled sketch tools' immutable world-space targets."""


def register(snapping, stack):
    """Keep one projection per target, with the same guard band and near-plane fallback."""
    cls = snapping.MeshTarget
    stack.callback(setattr, cls, 'near', cls.near)

    def near(target, view, mouse):
        # A sketch captures its targets once. Both MeshTarget and SurfaceTarget
        # use this same box throughout the gesture. A new view is constructed
        # for each query, so compare projection values rather than identity.
        key = view.PM.tobytes(), view.half.tobytes(), snapping.SNAP_PX
        cached = getattr(target, '_axismeld_bounds', None)
        if cached is None or cached[0] != key:
            xy, _, visible = view.project(target.box)
            bounds = None
            if visible.all():
                left, bottom = xy.min(axis=0) - snapping.SNAP_PX
                right, top = xy.max(axis=0) + snapping.SNAP_PX
                bounds = left, bottom, right, top
            cached = target._axismeld_bounds = key, bounds
        if cached[1] is None:
            return True
        left, bottom, right, top = cached[1]
        return bool(left <= mouse[0] <= right and bottom <= mouse[1] <= top)

    cls.near = near

    from . import cad_snap_accel
    cad_snap_accel.register(snapping, stack)
