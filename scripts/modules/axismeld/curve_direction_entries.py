# SPDX-License-Identifier: GPL-2.0-or-later
"""Options beside the native direction, cyclic and patch commands."""

from .modeling_schema import op


_ROWS = (
    ('curve.reverse', 'reverse_direction', 'ReverseCurve', 'Reverse Curve',
     'Reverse a complete spline in place or reverse a copy in the same object.'),
    ('curve.open_close', 'open_close', 'OpenCloseCurve', 'Open/Close Curve',
     'Open or close one complete spline. Optionally keep the original in the same object.'),
    ('surface.reverse', 'reverse_direction', 'ReverseSurfaceDirection', 'Reverse Surface U',
     'Reverse U on a complete patch or on a copy in the same object.'),
    ('surface.choose_open_close', 'open_close', 'OpenCloseSurfaces', 'Open/Close Surface',
     'Open or close U or V on one complete patch. Optionally keep the original in the same object.'),
    ('surface.duplicate', 'duplicate_nurbs_patch', 'DuplicateNURBSPatches', 'Duplicate NURBS Patch',
     'Duplicate a complete patch in the same object with a local or world offset.'),
)

OPTIONS = {}
_specs = []
for _body, _row, _rtc, _title, _hint in _ROWS:
    _surface = _body.startswith('surface.')
    _category = 'Surfaces' if _surface else 'Curves'
    _key = _body + '.options'
    OPTIONS[_key] = (_body, 'maya.modeling.' + _category.lower() + '.' + _row, _rtc)
    _specs.append(op(_key, _title + ' Options', _category, 'curve.axismeld_curve_direction_options',
                     modes=('EDIT_SURFACE',) if _surface else ('EDIT_CURVE',),
                     section=('Control Points' if _body == 'surface.duplicate' else 'Topology',),
                     kwargs={'action': _body}, invoke=True, replayable=False, maya=(_rtc + 'Options',),
                     difference=_hint, source='scripts/modules/axismeld/curve_direction_options.py'))
SPECS = tuple(_specs)
