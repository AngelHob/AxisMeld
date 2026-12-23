# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Static menu identities for the three mesh-to-shape-key options."""

from .modeling_schema import op


BODY = 'deform.shape_key_join'
COMMAND = BODY + '.options'
OPTIONS = {COMMAND: (BODY, 'maya.modeling.deform.blend_shape', 'CreateBlendShape')}
ALIASES = {
    row: (BODY, row, rtc)
    for row, rtc in (
        ('maya.modeling.deform.morph', 'Morph'),
        ('maya.modeling.deform.blend_shape_c35452f3a4_1.add', 'AddBlendShape'),
    )
}
SPECS = (
    op(COMMAND, 'Selected Targets to Shape Keys Options', 'Deform', 'object.axismeld_shape_target_options',
       requires='two_mesh', section=('Shape Keys',), invoke=True, replayable=False,
       maya=('CreateBlendShapeOptions', 'MorphOptions', 'AddBlendShapeOptions'),
       difference='Copy original mesh coordinates to relative shape keys in local or world space. '
                  'Matching vertex order is required. Only the first new target starts with the chosen influence.',
       source='scripts/modules/axismeld/shape_target_options.py'),
)
