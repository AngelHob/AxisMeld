# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed Create > Volume Primitives entries, independent of bpy."""
from .modeling_schema import op


SHAPES = ('Sphere', 'Cube', 'Cone')
SPECS = tuple(
    op('object.volume_' + shape.lower(), 'Volume ' + shape + ' (Mesh)', 'Create',
       'object.axismeld_volume_primitive', kwargs={'shape': shape.upper()}, section=('Volume Primitives',),
       maya=('CreateVolume' + shape,), replayable=False,
       difference='Create a closed mesh with a uniform Volume Scatter material at the 3D cursor. '
                  'Use EEVEE or Cycles with lighting to see the fog. Solid view shows the boundary.',
       source='scripts/modules/axismeld/volume_primitives.py')
    for shape in SHAPES
)
