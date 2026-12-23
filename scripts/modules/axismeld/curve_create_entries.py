# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create > Curve Tools option boxes. Two menu rows share the legacy Curve Pen."""
from .modeling_schema import op


_ROWS = {
    'cv_curve_tool': ('CVCurveTool', 'curve.pen'),
    'bezier_curve_tool': ('CreateBezierCurveTool', 'curve.pen'),
    'pencil_curve_tool': ('PencilCurveTool', 'curve.draw'),
    'ep_curve_tool': ('EPCurveTool', 'curve.ep_curve'),
    'three_point_circular_arc': ('ThreePointArcTool', 'curve.three_point_arc'),
    'two_point_circular_arc': ('TwoPointArcTool', 'curve.two_point_arc'),
}

_LABELS = {
    'curve.pen': 'Curve Pen Settings',
    'curve.draw': 'Freehand Curve Settings',
    'curve.ep_curve': 'EP Curve Options',
    'curve.three_point_arc': 'Three Point Arc Options',
    'curve.two_point_arc': 'Two Point Arc Options',
}


def _spec(body, label):
    edit = body in {'curve.pen', 'curve.draw'}
    return op(body + '.options', label, 'Create', 'curve.axismeld_curve_create_options',
              modes=('EDIT_CURVE',) if edit else ('OBJECT',), section=('Curve Tools',),
              kwargs={'command': body + '.options'}, invoke=not edit, undo=False, replayable=False,
              maya=tuple(rtc + 'Options' for rtc, key in _ROWS.values() if key == body),
              difference=('Activate the native curve tool and show its settings in the sidebar.'
                          if edit else 'Adjust sampling for this curve, then place points in the original view.'),
              source='scripts/modules/axismeld/curve_create_options.py')


SPECS = tuple(_spec(body, label) for body, label in _LABELS.items())
CURVE_CREATE_OPTIONS = frozenset(body + '.options' for body in _LABELS)


def curve_create_option(reference, command):
    row = reference.get('id')
    prefix = 'maya.common.create.curve_tools.'
    if not isinstance(row, str) or not row.startswith(prefix):
        return None
    record = _ROWS.get(row[len(prefix):])
    if not record:
        return None
    rtc, body = record
    option = reference.get('options') or {}
    if (command == body and reference.get('maya_command') == rtc and
            option.get('id') == row + '.options' and option.get('maya_command') == rtc + 'Options'):
        return body + '.options'
    return None
