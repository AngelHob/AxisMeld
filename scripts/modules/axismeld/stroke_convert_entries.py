# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Modify > Convert. Only the local Grease Pencil equivalents are offered."""
from .modeling_schema import op


MESH = 'object.strokes_to_mesh'
CURVE = 'object.strokes_to_curves'
MODIFY_BOXES = {
    MESH: ('convert.paint_effects_to_polygons', 'PaintEffectsToPoly'),
    CURVE: ('convert.paint_effects_to_curves', 'PaintEffectsToCurve'),
}
LABELS = {
    MESH: 'Grease Pencil Strokes to Tube Mesh',
    CURVE: 'Grease Pencil Strokes to Poly Curve',
}
SPECS = tuple(
    op(key + ('.options' if options else ''), label + (' Options' if options else ''),
       'Modify', 'axismeld.stroke_convert', section=('Convert',), requires='object',
       kwargs={'target': 'MESH' if key == MESH else 'CURVE', 'show_options': options},
       maya=(MODIFY_BOXES[key][1] + ('Options' if options else ''),),
       invoke=options, replayable=False,
       difference=('Copy current-frame Grease Pencil polylines to ' +
                   ('a constant-radius tube mesh' if key == MESH else 'a 3D Poly curve') +
                   '. Keep the source. No materials, animation or Maya brush conversion. '
                   'The copy is excluded from renders.'),
       source='scripts/modules/axismeld/stroke_convert.py')
    for key, label in LABELS.items() for options in (False, True)
)
