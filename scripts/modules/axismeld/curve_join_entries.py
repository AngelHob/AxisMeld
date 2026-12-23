# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exact option-box identities for curve joins and curve generation."""

from .modeling_schema import op


_ROWS = (
    ('curve.attach_segments', 'attach', 'AttachCurve', 'Connect Endpoint Copies', 'Topology',
     'EDIT_CURVE', '', 'Join two copied open splines at selected endpoints with a local offset.'),
    ('surface.attach_segments', 'attach', 'AttachSurfaces', 'Connect Boundary Copies', 'Topology',
     'EDIT_SURFACE', '', 'Join two copied patches along selected outer U columns with a local offset.'),
    ('curve.fillet_segments', 'fillet', 'CurveFillet', 'Fillet Two Touching Segments', 'Construct',
     'OBJECT', 'two_objects', 'Set the radius and U resolution of a new Bézier arc. Keep both segments.'),
    ('curve.fit_bspline', 'fit_b_spline', 'FitBSpline', 'Fit B-spline', 'Edit',
     'OBJECT', 'object', 'Set local fit tolerance and U resolution of a new cubic NURBS curve. Keep the source.'),
)

OPTIONS = {}
_specs = []
for _body, _row, _rtc, _label, _section, _mode, _requires, _hint in _ROWS:
    _category = 'Surfaces' if _mode == 'EDIT_SURFACE' else 'Curves'
    _key = _body + '.options'
    OPTIONS[_key] = (_body, 'maya.modeling.' + _category.lower() + '.' + _row, _rtc)
    _specs.append(op(_key, _label + ' Options', _category, 'curve.axismeld_curve_join_options',
                     modes=(_mode,), section=(_section,), requires=_requires, kwargs={'action': _body},
                     invoke=True, replayable=False, maya=(_rtc + 'Options',), difference=_hint,
                     source='scripts/modules/axismeld/curve_join_options.py'))
SPECS = tuple(_specs)
