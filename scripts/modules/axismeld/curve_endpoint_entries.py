# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Static Curve and Surface option identities. No Blender import at catalog time."""

from .modeling_schema import op

OPTIONS = {
    'curve.extrude.options': ('curve.extrude', 'maya.modeling.curves.extend.extend_curve', 'ExtendCurve'),
    'curve.detach.options': ('curve.detach', 'maya.modeling.curves.detach', 'DetachCurve'),
    'surface.detach.options': ('surface.detach', 'maya.modeling.surfaces.detach', 'DetachSurfaces'),
}

SPECS = tuple(
    op(body + '.options', title + ' Options', 'Surfaces' if action == 'SURFACE' else 'Curves',
       'curve.axismeld_curve_endpoint_options',
       modes=('EDIT_SURFACE',) if action == 'SURFACE' else ('EDIT_CURVE',),
       section=('Construct' if action == 'EXTEND' else 'Topology',),
       kwargs={'action': action}, invoke=True, replayable=False, maya=(OPTIONS[body + '.options'][2] + 'Options',),
       difference=hint, source='scripts/modules/axismeld/curve_endpoint_options.py')
    for body, action, title, hint in (
        ('curve.extrude', 'EXTEND', 'Extend End Control Edge',
         'Extend one selected Poly or NURBS endpoint along the last control edge by a world distance.'),
        ('curve.detach', 'CURVE', 'Detach Curve Segment',
         'Split an end segment into a spline or separate it to a new object. Shape may change.'),
        ('surface.detach', 'SURFACE', 'Detach Surface Strip',
         'Split an end strip of complete rows or columns in place or to a new object. Shape may change.'),
    )
)
