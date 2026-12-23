# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two fixed Deform option boxes. No host imports."""
from .modeling_schema import op


REMOVE = 'deform.shape_key_remove.options'
WIRE = 'deform.curve_target.options'
OPTIONS = {
    REMOVE: ('deform.shape_key_remove', 'maya.modeling.deform.blend_shape_c35452f3a4_1.remove',
             'RemoveBlendShape'),
    WIRE: ('deform.curve_target', 'maya.modeling.deform.wire_10bc1ffd33_1.add', 'AddWire'),
}
SPECS = tuple(
    op(key, title, 'Deform', 'object.axismeld_target_choice_options', requires='mesh', section=(section,),
       kwargs={'command': key}, invoke=True, replayable=False, maya=(OPTIONS[key][2] + 'Options',),
       difference=hint, source='scripts/modules/axismeld/target_choice_options.py')
    for key, title, section, hint in (
        (REMOVE, 'Remove One Shape Key', 'Shape Keys',
         'Choose one unlocked zero-influence relative key on a static local mesh. Keep the Basis.'),
        (WIRE, 'Choose Curve Deform Target', 'Targets and Binding',
         'Assign one selected curve to an existing Curve modifier. This replaces its previous target.'),
    )
)
