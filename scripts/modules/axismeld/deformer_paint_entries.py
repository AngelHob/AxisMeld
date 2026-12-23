# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed Deform > Paint Weights declarations, independent of bpy."""

from .modeling_schema import op


# Maya row, runtime command, native mask, permitted modifier types (none for shape keys).
TARGETS = {
    'blend_shape': ('ArtPaintBlendShapeWeightsTool', 'Active Relative Shape Key', ()),
    'cluster': ('PaintClusterWeightsTool', 'Hook', ('HOOK',)),
    'delta_mush': ('PaintDeltaMushWeightsTool', 'Corrective Smooth', ('CORRECTIVE_SMOOTH',)),
    'proximity_wrap': ('PaintProximityWrapWeightsTool', 'Bound Mesh Deform', ('MESH_DEFORM',)),
    'lattice': ('PaintLatticeWeightsTool', 'Lattice', ('LATTICE',)),
    'shrinkwrap': ('PaintShrinkWrapWeightsTool', 'Shrinkwrap', ('SHRINKWRAP',)),
    'wire': ('PaintWireWeightsTool', 'Curve Deform', ('CURVE',)),
    'nonlinear': ('PaintNonlinearWeightsTool', 'Simple Deform or Wave', ('SIMPLE_DEFORM', 'WAVE')),
    'tension': ('PaintTensionWeightsTool', 'Edge Correction Blend', ()),
    'texture_deformer': ('PaintTextureDeformerWeightsTool', 'Texture Displace', ('DISPLACE',)),
}
OPTIONS = {
    'deform.paint_' + row + '.options': (
        'deform.paint_' + row, 'maya.modeling.deform.paint_weights.' + row, rtc)
    for row, (rtc, _, _) in TARGETS.items()
}
SPECS = tuple(
    op('deform.paint_' + row + ('.options' if options else ''),
       'Paint ' + label + ' Weights' + (' Options' if options else ''),
       'Deform', 'object.axismeld_deformer_paint', requires='mesh', section=('Paint Weights',),
       kwargs={'target': row, 'show_options': options}, invoke=True, replayable=False,
       maya=(rtc + ('Options' if options else ''),),
       difference='Paint one existing vertex group for ' + label + ' on a single local mesh' +
                  (' and open Tool Settings.' if options else '.'),
       source='scripts/modules/axismeld/deformer_paint.py')
    for row, (rtc, label, _) in TARGETS.items()
    for options in (False, True)
)
